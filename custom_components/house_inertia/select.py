"""The pilot's mode: off, simulation (decides and logs, sends nothing, the default) or active."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from . import SIGNAL
from .sensor import Base

MODES = ["off", "simulation", "active"]


class PilotMode(Base, SelectEntity, RestoreEntity):
    _attr_icon = "mdi:robot-outline"
    _attr_options = MODES

    @property
    def available(self) -> bool:
        return True

    @property
    def current_option(self) -> str:
        return self.rt.pilot_mode

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) and last.state in MODES:
            self.rt.pilot_mode = last.state

    async def async_select_option(self, option: str) -> None:
        self.rt.pilot_mode = option
        self.async_write_ha_state()
        async_dispatcher_send(self.hass, SIGNAL)  # the pilot sensor shows the mode


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    add([PilotMode(entry, "pilot_mode")])
