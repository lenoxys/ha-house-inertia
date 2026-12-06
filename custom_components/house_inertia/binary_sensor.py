"""Per room: on when its expected minimum before the wake-up is under the cold threshold (reliable rooms only)."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import _lang
from .sensor import NAMES, Base


class Cold(Base, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.COLD

    @property
    def native_value(self):  # Base.available reads it
        return (self.zadv or {}).get("cold")

    @property
    def is_on(self) -> bool | None:
        return self.native_value

    @property
    def extra_state_attributes(self):
        z = self.zadv or {}
        return {"minimum": z.get("min"), "threshold": float(self.rt.cfg.get("cold", 17.0))}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    w = NAMES[_lang(hass)]
    add([Cold(entry, "cold", w["cold"].format(z=z["name"]), z["name"]) for z in entry.runtime_data.cfg["zones"]])
