"""Solar power (PV, balcony power plant) from devices on your network: OpenDTU, Fronius or Shelly.

Data: power (W the panels deliver now), producing, percent (power of the peak setting), energy_today
and energy_total (kWh), _history (power every 10 minutes, for the graph) and, from Fronius only,
grid (W, + = import, - = export), load (W the house uses) and battery (% charge, with a battery).
"""

from __future__ import annotations

import base64
import time
from datetime import date
from typing import Any, ClassVar, Literal

from pydantic import Field, PrivateAttr, SecretStr

from dotstage.services import pick

PATHS = {"opendtu": "/api/livedata/status", "fronius": "/solar_api/v1/GetPowerFlowRealtimeData.fcgi",
         "shelly": "/rpc/Shelly.GetStatus", "shelly_gen1": "/status"}
# Gen2+ components that measure power: power, then energy counters in Wh (consumed, returned)
SHELLY_METERS = (("switch:0.apower", "switch:0.aenergy.total", "switch:0.ret_aenergy.total"),
                 ("pm1:0.apower", "pm1:0.aenergy.total", "pm1:0.ret_aenergy.total"),
                 ("em1:0.act_power", "em1data:0.total_act_energy", "em1data:0.total_act_ret_energy"),
                 ("em:0.total_act_power", "emdata:0.total_act", "emdata:0.total_act_ret"))
HISTORY_STEP, HISTORY_POINTS = 600, 72  # 12 hours in 10-minute steps


def num(value: Any) -> float | None:
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def kwh(field: Any) -> float | None:
    """OpenDTU value {"v": 512, "u": "Wh"} -> kWh."""
    v = num(pick(field, "v"))
    return v / 1000 if v is not None and pick(field, "u") == "Wh" else v


def opendtu(answer: Any) -> dict[str, Any]:
    """/api/livedata/status -> power, energy_today, energy_total."""
    power = num(pick(answer, "total.Power.v"))
    if power is None:
        raise ValueError("unexpected answer from OpenDTU: no total power")
    return {"power": power, "energy_today": kwh(pick(answer, "total.YieldDay")),
            "energy_total": kwh(pick(answer, "total.YieldTotal"))}


def fronius(answer: Any) -> dict[str, Any]:
    """GetPowerFlowRealtimeData -> power, energies, grid, load, battery (Wh values -> kWh)."""
    site, inverters = pick(answer, "Body.Data.Site"), pick(answer, "Body.Data.Inverters")
    if not isinstance(site, dict):
        raise ValueError("unexpected answer from Fronius: no site data")  # noqa: TRY004 - bad answer
    inverters = list(inverters.values()) if isinstance(inverters, dict) else []
    # GEN24 leaves the site's energy counters empty, its inverters still count the total
    total = num(site.get("E_Total"))
    if total is None and inverters and all(num(i.get("E_Total")) is not None for i in inverters):
        total = sum(i["E_Total"] for i in inverters)
    today, load = num(site.get("E_Day")), num(site.get("P_Load"))  # load is negative: power used
    return {"power": num(site.get("P_PV")) or 0.0, "energy_today": today and today / 1000,
            "energy_total": total and total / 1000, "grid": num(site.get("P_Grid")),
            "load": None if load is None else -load,
            "battery": next((num(i["SOC"]) for i in inverters if num(i.get("SOC")) is not None), None)}


def shelly(status: Any) -> dict[str, Any]:
    """Gen2+ /rpc/Shelly.GetStatus -> power and energy_total of its first meter."""
    for power_path, *counters in SHELLY_METERS:
        power = num(pick(status, power_path))
        if power is not None:
            # shortcut: an inverter's output counts as consumed or returned depending on the wiring,
            # the larger counter wins; fine unless the plug also measures a big consumer.
            total = max(num(pick(status, c)) or 0.0 for c in counters)
            return {"power": abs(power), "energy_total": total / 1000 if total else None}
    raise ValueError("no power meter found in the Shelly's status")


def shelly_gen1(status: Any) -> dict[str, Any]:
    """Gen1 /status (plug, 1PM: meters in watt-minutes; EM, 3EM: emeters in Wh) -> power, energy_total."""
    # shortcut: first channel only; add a channel setting if someone measures the inverter on another
    if (power := num(pick(status, "meters.0.power"))) is not None:
        total = (num(pick(status, "meters.0.total")) or 0) / 60
    elif (power := num(pick(status, "emeters.0.power"))) is not None:
        total = max(num(pick(status, "emeters.0.total")) or 0, num(pick(status, "emeters.0.total_returned")) or 0)
    else:
        raise ValueError("no power meter found in the Shelly's status")
    return {"power": abs(power), "energy_total": total / 1000 if total else None}


PARSERS = {"opendtu": opendtu, "fronius": fronius, "shelly": shelly, "shelly_gen1": shelly_gen1}


def setup(api) -> None:
    @api.register_service("solar")
    class SolarService(api.Service):
        """OpenDTU, Fronius or Shelly: power, energy_today, energy_total, grid, load, battery, see the module docstring."""

        help: ClassVar = {
            "en": 'Shows what your solar panels or balcony power plant deliver, read directly from the '
              'device on your network, no cloud.\n\n- **Source:** `opendtu` for '
              '[OpenDTU](https://www.opendtu.solar) (Hoymiles micro inverters), `fronius` for '
              'Fronius inverters ([Solar API](https://www.fronius.com/en/solar-energy/installers-partners/'
              'technical-data/all-products/system-monitoring/open-interfaces/fronius-solar-api-json-) '
              'must be on: web interface → Communication → Solar API), `shelly` for a Shelly '
              'Plus/Pro/Gen3/Gen4 plug, PM or EM measuring the inverter, `shelly_gen1` for the older '
              'Shelly Plug S, 1PM, EM and 3EM.\n- **Address:** e.g. `http://192.168.1.50`.\n- '
              '**User and password:** only if the device asks for one: OpenDTU (user `admin`) when '
              'read-only access is off, Shelly Gen1 with restricted login. Shelly Gen2+ with a '
              'password is not supported.\n- **Peak:** watts your system delivers at most, e.g. '
              '800 for a balcony power plant.\n\nValues: `{solar.power}` (W), `{solar.producing}`, '
              '`{solar.percent}` (of the peak), `{solar.energy_today}` and `{solar.energy_total}` '
              '(kWh) and, from Fronius only, `{solar.grid}` (W, + = from the grid, - = feeding '
              'in), `{solar.load}` (W the house uses) and `{solar.battery}` (%). A Shelly or '
              'Fronius GEN24 has no daily counter: today counts from midnight or from Dotstage\'s start. SMA inverters '
              '(Modbus/Speedwire) and AhoyDTU are not supported; AhoyDTU can send to the **MQTT** '
              'service. Templates: **Solar power** and **Sun power now**; with the playlist '
              'condition `solar.producing` **is set** they only show while the sun delivers.',
            "de": 'Zeigt, was deine Solaranlage oder dein Balkonkraftwerk liefert, direkt vom Gerät '
              'in deinem Netz, ohne Cloud.\n\n- **Quelle:** `opendtu` für '
              '[OpenDTU](https://www.opendtu.solar) (Hoymiles-Mikrowechselrichter), `fronius` für '
              'Fronius-Wechselrichter ([Solar API](https://www.fronius.com/de/solarenergie/installateure-partner/'
              'technische-daten/alle-produkte/anlagen-monitoring/offene-schnittstellen/fronius-solar-api-json-) '
              'muss an sein: Weboberfläche → Kommunikation → Solar API), `shelly` für einen Shelly '
              'Plus/Pro/Gen3/Gen4 Plug, PM oder EM, der den Wechselrichter misst, `shelly_gen1` für '
              'die älteren Shelly Plug S, 1PM, EM und 3EM.\n- **Adresse:** z. B. '
              '`http://192.168.1.50`.\n- **Benutzer und Passwort:** nur, wenn das Gerät danach '
              'fragt: OpenDTU (Benutzer `admin`), wenn der Nur-Lese-Zugriff aus ist, Shelly Gen1 '
              'mit Login-Schutz. Shelly Gen2+ mit Passwort wird nicht unterstützt.\n- **Spitze:** '
              'Watt, die deine Anlage höchstens liefert, z. B. 800 für ein Balkonkraftwerk.\n\n'
              'Werte: `{solar.power}` (W), `{solar.producing}`, `{solar.percent}` (der Spitze), '
              '`{solar.energy_today}` und `{solar.energy_total}` (kWh) und, nur von Fronius, '
              '`{solar.grid}` (W, + = aus dem Netz, - = Einspeisung), `{solar.load}` (W, die das '
              'Haus braucht) und `{solar.battery}` (%). Ein Shelly oder Fronius GEN24 hat '
              'keinen Tageszähler: heute '
              'zählt ab Mitternacht oder ab dem Start von Dotstage. SMA-Wechselrichter '
              '(Modbus/Speedwire) und AhoyDTU werden nicht unterstützt; AhoyDTU kann an den '
              '**MQTT**-Dienst senden. Vorlagen: **Solarstrom** und **Sonnenstrom jetzt**; mit der '
              'Playlist-Bedingung `solar.producing` **ist gesetzt** erscheinen sie nur, solange die '
              'Sonne liefert.',
        }

        source: Literal["opendtu", "fronius", "shelly", "shelly_gen1"] = "opendtu"
        address: str = Field("http://192.168.1.50", pattern=r"^https?://\S+$", description="e.g. http://192.168.1.50")
        user: str = Field("", description="OpenDTU, Shelly Gen1: only if it asks for a login")
        password: SecretStr = SecretStr("")
        peak: int = Field(800, ge=1, description="W your system delivers at most, for {solar.percent}")
        interval: float = Field(30, ge=5)

        _history: list[int] = PrivateAttr(default_factory=list)
        _slot: int = PrivateAttr(0)
        _day: tuple[date, float] | None = PrivateAttr(None)  # day and the energy_total it counts from
        _total: float = PrivateAttr(0.0)  # energy_total at the last reading

        async def fetch(self) -> dict[str, Any]:
            headers = {}
            if self.user:
                pair = f"{self.user}:{self.password.get_secret_value()}".encode()
                headers["Authorization"] = f"Basic {base64.b64encode(pair).decode()}"
            out = PARSERS[self.source](await api.get_json(self.address.rstrip("/") + PATHS[self.source], headers))
            total = out["energy_total"]
            if out.get("energy_today") is None and total is not None:
                # shortcut: kept in memory, after a restart today counts from then; store it if users mind
                today = date.today()
                if self._day is None or self._day[0] != today:
                    # the last reading of yesterday, so a display that is off over night costs nothing
                    seen = self._day is not None and (today - self._day[0]).days == 1
                    self._day = (today, self._total if seen else total)
                self._total = total
                out["energy_today"] = max(0.0, total - self._day[1])  # 0 after a counter reset
            power = round(out["power"])
            # shortcut: the latest reading of each 10 minutes, lost on restart; gaps while off are skipped
            slot = int(time.time() // HISTORY_STEP)
            if slot == self._slot:
                self._history = self._history[:-1]
            self._history, self._slot = [*self._history, power][-HISTORY_POINTS:], slot
            out.update(power=power, producing=power > 0, percent=min(100, round(100 * power / self.peak)),
                       _history=self._history)
            # kWh with 2 decimals, the rest whole; missing values are left out and show "--"
            return {k: round(v, 2 if k.startswith("energy") else None) if isinstance(v, float) else v
                    for k, v in out.items() if v is not None}
