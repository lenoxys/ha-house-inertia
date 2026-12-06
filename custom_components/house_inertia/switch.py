"""Per room with a thermostat: preheat, off by default. On, the room's thermostat gets its comfort setpoint at the
advised time before its next comfort block (see __init__.reschedule)."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .sensor import Base


class Preheat(Base, SwitchEntity, RestoreEntity):
    _attr_icon = "mdi:radiator"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self._zone in self.rt.preheat_on

    @property
    def extra_state_attributes(self):
        a, last = self.zadv or {}, self.rt.applied.get(self._zone) or {}
        ts = lambda v: v and datetime.fromtimestamp(v, timezone.utc)  # noqa: E731
        return {"next_preheat": ts(a.get("preheat")), "comfort_block": ts(a.get("start")), "comfort": a.get("comfort"),
                "lead_h": a.get("lead_h"), "last_preheat": ts(last.get("at")), "last_temperature": last.get("temperature")}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state == "on":
            self.rt.preheat_on.add(self._zone)
            if self.rt.reschedule:
                self.rt.reschedule()

    async def _set(self, on: bool) -> None:
        (self.rt.preheat_on.add if on else self.rt.preheat_on.discard)(self._zone)
        if self.rt.reschedule:
            self.rt.reschedule()
        self.async_write_ha_state()

    async def async_turn_on(self, **kwargs) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set(False)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    central = (entry.runtime_data.cfg.get("central") or {}).get("climate")
    add([Preheat(entry, "preheat", z["name"]) for z in entry.runtime_data.cfg["zones"]
         if z.get("setpoint") and z["setpoint"] != central])
