"""Sensors of the advice: the circuit's restart, the stove's saving, the house's inertia, and per room its inertia,
its minimum expected before the wake-up and the hours until it is back at its setpoint. A room not reliable yet
(quality C) reads unavailable rather than a wrong number."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SIGNAL, _lang
from .config_flow import DOMAIN

NAMES = {
    "fr": {"restart": "Relance conseillée", "stove": "Poêle : chaleur de circuit évitée", "house": "Inertie maison",
           "tau": "{z} inertie", "min": "{z} minimum prévu", "back": "{z} retour à la consigne", "cold": "{z} froid prévu"},
    "en": {"restart": "Advised restart", "stove": "Stove: circuit heat saved", "house": "House inertia",
           "tau": "{z} inertia", "min": "{z} expected minimum", "back": "{z} back to setpoint", "cold": "{z} cold expected"},
}


def _ts(v: float | None) -> datetime | None:
    return None if v is None else datetime.fromtimestamp(v, timezone.utc)


class Base:
    """Mixin of the sensors and binary sensors: reads entry.runtime_data on each projection; value(rt) is None when nothing reliable is known."""

    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, key: str, name: str, zone: str | None = None) -> None:
        self._entry, self._zone = entry, zone
        self._attr_unique_id = f"{entry.entry_id}_{zone or 'house'}_{key}"
        self._attr_name = name

    @property
    def rt(self):
        return self._entry.runtime_data

    @property
    def zadv(self) -> dict | None:
        return (self.rt.advice.get("zones") or {}).get(self._zone)

    @property
    def available(self) -> bool:
        return self.native_value is not None

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL, self.async_write_ha_state))


class Restart(Base, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:radiator"

    @property
    def native_value(self):
        return _ts(self.rt.advice.get("restart"))

    @property
    def extra_state_attributes(self):
        a = self.rt.advice
        return {"wake": _ts(a.get("wake")), "wake_temperature": a.get("wake_temp"), "target": a.get("target"),
                "restart_without_stove": _ts(a.get("restart_nostove")), "holds_until": _ts(a.get("holds_until"))}


class Stove(Base, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:fireplace"

    @property
    def native_value(self):
        return self.rt.advice.get("stove_kwh")


class House(Base, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_icon = "mdi:home-thermometer-outline"

    @property
    def native_value(self):
        h = self.rt.reports.get("_house") or {}
        return h.get("tau") if h.get("tau") and h["tau"] < 500 else None

    @property
    def extra_state_attributes(self):
        h = self.rt.reports.get("_house") or {}
        return {"loss_w_per_k": h.get("ua"), "capacity_kwh_per_k": h.get("c"), "kwh": h.get("kwh"), "hours": h.get("hours")}


class Tau(Base, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_icon = "mdi:timer-sand"

    @property
    def native_value(self):
        r = self.rt.reports.get(self._zone) or {}
        return r.get("tau") if r.get("quality") in ("A", "B") else None


class Minimum(Base, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    @property
    def native_value(self):
        return (self.zadv or {}).get("min")

    @property
    def extra_state_attributes(self):
        return {"at": _ts((self.zadv or {}).get("at"))}


class Back(Base, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_icon = "mdi:thermometer-check"

    @property
    def native_value(self):
        return (self.zadv or {}).get("back_h")


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    w = NAMES[_lang(hass)]
    ents: list[Base] = [Restart(entry, "restart", w["restart"]), Stove(entry, "stove", w["stove"]),
                        House(entry, "tau", w["house"])]
    for z in entry.runtime_data.cfg["zones"]:
        n = z["name"]
        ents += [Tau(entry, "tau", w["tau"].format(z=n), n), Minimum(entry, "min", w["min"].format(z=n), n),
                 Back(entry, "back", w["back"].format(z=n), n)]
    add(ents)
