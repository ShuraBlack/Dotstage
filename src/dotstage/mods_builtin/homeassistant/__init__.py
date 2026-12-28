"""Home Assistant: states of chosen entities via the REST API (GET /api/states/<entity_id>) with a
long-lived access token.

Data per entity: <id>.<entity_id> (numeric states as int/float so playlist conditions can compare
them, others like "on" as text), plus <id>.<entity_id>.unit and <id>.<entity_id>.name
(friendly_name) when Home Assistant has them. <id>.failed = entities it does not know (only then).
"""

from __future__ import annotations

import re
from typing import Any, ClassVar
from urllib.error import HTTPError

from pydantic import Field, SecretStr, field_validator

# entity ids go into the URL: only domain.object_id of lowercase letters, digits and underscores
ENTITY_ID = re.compile(r"[a-z0-9_]+\.[a-z0-9_]+")
NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")


def parse_state(value: Any) -> Any:
    """'21.5' -> 21.5, '3' -> 3; 'on', 'unavailable' and other texts stay as they are."""
    if isinstance(value, str) and NUMBER.fullmatch(value):
        return float(value) if "." in value else int(value)
    return value


def entity_values(entity_id: str, state: Any) -> dict[str, Any]:
    """One /api/states/<entity_id> answer -> its data keys (without the service id)."""
    if not isinstance(state, dict):
        return {}
    attrs = state.get("attributes") if isinstance(state.get("attributes"), dict) else {}
    out = {entity_id: parse_state(state.get("state"))}
    if attrs.get("unit_of_measurement"):
        out[f"{entity_id}.unit"] = str(attrs["unit_of_measurement"])
    if attrs.get("friendly_name"):
        out[f"{entity_id}.name"] = str(attrs["friendly_name"])
    return out


def setup(api) -> None:
    @api.register_service("homeassistant")
    class HomeAssistantService(api.Service):
        """States of the listed entities: <entity_id> (number or text), <entity_id>.unit and
        <entity_id>.name, e.g. {homeassistant.sensor.outdoor_temperature}."""

        help: ClassVar = {
            "en": 'Shows states of your [Home Assistant](https://www.home-assistant.io) entities.\n\n'
              '- **Address:** e.g. `http://homeassistant.local:8123`.\n- **Token:** in Home '
              'Assistant open your profile → **Security** → **Long-lived access tokens** → '
              '**Create token**.\n- **Entities:** one id per line, e.g. `sensor.outdoor_temperature` or '
              '`light.living_room`; the ids are under Settings → Devices & services → '
              '**Entities**.\n\nValues: `{homeassistant.sensor.outdoor_temperature}` (numbers can be '
              'formatted, e.g. `:.1f`), `….unit` and `….name`. The template **Home Assistant** uses '
              'example ids: adjust them in the scene editor.',
            "de": 'Zeigt Zustände deiner [Home Assistant](https://www.home-assistant.io)-Entitäten.'
              '\n\n- **Adresse:** z. B. `http://homeassistant.local:8123`.\n- **Token:** in Home '
              'Assistant im Profil → **Sicherheit** → **Langlebige Zugangstoken** → **Token '
              'erstellen**.\n- **Entitäten:** eine ID pro Zeile, z. B. `sensor.outdoor_temperature` oder '
              '`light.living_room`; die IDs stehen unter Einstellungen → Geräte & Dienste → '
              '**Entitäten**.\n\nWerte: `{homeassistant.sensor.outdoor_temperature}` (Zahlen lassen '
              'sich formatieren, z. B. `:.1f`), `….unit` und `….name`. Die Vorlage **Home '
              'Assistant** nutzt Beispiel-IDs: im Szenen-Editor anpassen.',
        }

        base_url: str = Field("http://homeassistant.local:8123", pattern=r"^https?://\S+$",
                              description="address of Home Assistant")
        token: SecretStr = Field(SecretStr(""), description="long-lived access token")
        verify_tls: bool = Field(True, description="off for a self-signed certificate (https only)")
        entities: list[str] = Field(default_factory=list, description="one per line, e.g. sensor.outdoor_temperature")
        interval: float = Field(30, ge=5)

        @field_validator("entities")
        @classmethod
        def _check(cls, value: list[str]) -> list[str]:
            out = [e.strip() for e in value]
            for e in out:
                if not ENTITY_ID.fullmatch(e):
                    raise ValueError(f"not an entity id like sensor.outdoor_temperature: {e!r}")
            return out

        async def fetch(self) -> dict[str, Any]:
            headers = {"Authorization": f"Bearer {self.token.get_secret_value()}"}
            base = self.base_url.rstrip("/")

            out: dict[str, Any] = {}
            unknown = []
            # one small request per entity: /api/states of a big installation can exceed the size limit.
            # One after the other: all at once, a hanging Home Assistant took the threads of every other service
            for entity_id in self.entities:
                try:
                    state = await api.get_json(f"{base}/api/states/{entity_id}", headers, verify=self.verify_tls)
                except HTTPError as e:
                    if e.code != 404:
                        raise ValueError(f"{entity_id}: {e}") from e
                    unknown.append(entity_id)
                    if len(unknown) == len(self.entities):
                        raise ValueError(f"{unknown[0]}: {e}") from e
                    api.log.warning("%s: Home Assistant has no %s", self.id, entity_id)  # renamed or removed there
                    continue
                out.update(entity_values(entity_id, state))
            return out | ({"failed": ", ".join(unknown)} if unknown else {})
