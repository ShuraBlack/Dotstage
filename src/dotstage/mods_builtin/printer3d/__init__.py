"""3D printer progress from OctoPrint or Klipper (Moonraker).

Data: state (idle, printing, paused, done, error), printing (true while printing, for playlist
conditions), progress (0-100), file, time_left ("1h05m", "" when unknown), hotend and bed
(current temperature in °C, "--" when the printer is not connected).
"""

from __future__ import annotations

import asyncio
from typing import Any, ClassVar, Literal
from urllib.error import HTTPError

from pydantic import Field, SecretStr

from dotstage.services import pick

MOONRAKER_STATES = {"standby": "idle", "printing": "printing", "paused": "paused", "complete": "done",
                    "cancelled": "idle", "error": "error"}


def time_left(seconds: Any) -> str:
    if not isinstance(seconds, int | float) or seconds < 0:
        return ""
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def temp(value: Any) -> Any:
    return round(value, 1) if isinstance(value, int | float) else "--"


def result(state: str, progress: Any, file: Any, left: Any, hotend: Any, bed: Any) -> dict[str, Any]:
    progress = progress if isinstance(progress, int | float) else 0
    return {"state": state, "printing": state == "printing", "progress": round(max(0, min(100, progress))),
            "file": str(file or ""), "time_left": time_left(left) if state in ("printing", "paused") else "",
            "hotend": temp(hotend), "bed": temp(bed)}


def octoprint_state(text: str, completion: Any) -> str:
    """OctoPrint's state text ("Printing from SD", "Offline after error", ...) -> state."""
    text = text.lower()
    if "error" in text:
        return "error"
    if text.startswith(("paus", "resum")):
        return "paused"
    if text.startswith(("printing", "starting", "finishing", "cancelling")):
        return "printing"
    return "done" if text.startswith("operational") and completion == 100 else "idle"


def octoprint(job: Any, printer: Any) -> dict[str, Any]:
    """/api/job + /api/printer (None when the printer is not connected) -> data keys."""
    completion = pick(job, "progress.completion")
    return result(octoprint_state(str(pick(job, "state") or ""), completion), completion,
                  pick(job, "job.file.display") or pick(job, "job.file.name"),
                  pick(job, "progress.printTimeLeft"),
                  pick(printer, "temperature.tool0.actual"), pick(printer, "temperature.bed.actual"))


def moonraker(answer: Any) -> dict[str, Any]:
    """/printer/objects/query?print_stats&display_status&extruder&heater_bed -> data keys."""
    status = pick(answer, "result.status")
    if pick(status, "print_stats") is None:
        raise ValueError("unexpected answer from Moonraker: no printer status")
    progress = pick(status, "display_status.progress")
    progress = progress if isinstance(progress, int | float) else 0
    duration = pick(status, "print_stats.print_duration")
    # same estimate as Mainsail/Fluidd ("file" based): elapsed time scaled by progress
    left = duration / progress - duration if isinstance(duration, int | float) and progress > 0 else None
    return result(MOONRAKER_STATES.get(str(pick(status, "print_stats.state")), "idle"), progress * 100,
                  pick(status, "print_stats.filename"), left,
                  pick(status, "extruder.temperature"), pick(status, "heater_bed.temperature"))


def setup(api) -> None:
    @api.register_service("printer3d")
    class Printer3dService(api.Service):
        """OctoPrint or Moonraker: state, printing, progress, file, time_left, hotend, bed."""

        help: ClassVar = {
            "en": 'Shows the print progress of your 3D printer from [OctoPrint](https://octoprint.org) '
              'or Klipper via [Moonraker](https://moonraker.readthedocs.io) (Mainsail, Fluidd).\n\n'
              '- **Software:** `octoprint` or `moonraker`.\n- **Address:** e.g. '
              '`http://octopi.local` or `http://192.168.1.50:7125` (Moonraker\'s port).\n- **API '
              'key:** OctoPrint: Settings → **Application Keys** (or the global API key). Moonraker: '
              'only needed if it requires sign-in (`moonraker.conf` → `[authorization]`; create a '
              'key with `/access/api_key`).\n\nValues: `{printer3d.state}` (idle, printing, '
              'paused, done, error), `{printer3d.printing}`, `{printer3d.progress}` (0-100), '
              '`{printer3d.file}`, `{printer3d.time_left}` (e.g. 1h05m), `{printer3d.hotend}` and '
              '`{printer3d.bed}` (°C). Give the service the ID `printer3d` to use the template '
              '**3D printer**; with the playlist condition `printer3d.printing` **is set** it only '
              'shows while printing.',
            "de": 'Zeigt den Druckfortschritt deines 3D-Druckers aus [OctoPrint](https://octoprint.org) '
              'oder Klipper über [Moonraker](https://moonraker.readthedocs.io) (Mainsail, '
              'Fluidd).\n\n- **Software:** `octoprint` oder `moonraker`.\n- **Adresse:** z. B. '
              '`http://octopi.local` oder `http://192.168.1.50:7125` (Port von Moonraker).\n- '
              '**API-Key:** OctoPrint: Einstellungen → **Application Keys** (oder der globale '
              'API-Key). Moonraker: nur nötig, wenn es eine Anmeldung verlangt (`moonraker.conf` → '
              '`[authorization]`; Key über `/access/api_key` erzeugen).\n\nWerte: '
              '`{printer3d.state}` (idle, printing, paused, done, error), `{printer3d.printing}`, '
              '`{printer3d.progress}` (0-100), `{printer3d.file}`, `{printer3d.time_left}` (z. B. '
              '1h05m), `{printer3d.hotend}` und `{printer3d.bed}` (°C). Mit der ID `printer3d` '
              'passt die Vorlage **3D-Drucker**; mit der Playlist-Bedingung `printer3d.printing` '
              '**ist gesetzt** erscheint sie nur während des Drucks.',
        }

        software: Literal["octoprint", "moonraker"] = "octoprint"
        address: str = Field("http://octopi.local", pattern=r"^https?://\S+$", description="e.g. http://octopi.local")
        printer_key: SecretStr = Field(SecretStr(""), description="OctoPrint: required, Moonraker: optional")
        verify_tls: bool = Field(True, description="off for a self-signed certificate (https only)")
        interval: float = Field(15, ge=5)

        async def fetch(self) -> dict[str, Any]:
            base, key = self.address.rstrip("/"), self.printer_key.get_secret_value()
            headers = {"X-Api-Key": key} if key else {}
            if self.software == "moonraker":
                return moonraker(await api.get_json(
                    f"{base}/printer/objects/query?print_stats&display_status&extruder&heater_bed", headers,
                    verify=self.verify_tls))

            async def printer() -> Any:
                try:
                    return await api.get_json(f"{base}/api/printer", headers, verify=self.verify_tls)
                except HTTPError as e:  # 409: printer not connected, the job info still works
                    if e.code != 409:
                        raise
                    return None

            job, state = await asyncio.gather(api.get_json(f"{base}/api/job", headers, verify=self.verify_tls), printer())
            return octoprint(job, state)
