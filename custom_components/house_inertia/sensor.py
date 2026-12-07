"""Sensors of the advice: the circuit's restart, the stove's saving, the house's inertia, and per room its inertia,
its minimum expected before the wake-up and the hours until it is back at its setpoint. A room not reliable yet
(quality C) reads unknown rather than a wrong number."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import SIGNAL



def _ts(v: float | None) -> datetime | None:
    return None if v is None else datetime.fromtimestamp(v, timezone.utc)


class Base:
    """Mixin of the sensors and binary sensors: reads entry.runtime_data on each projection; value(rt) is None when nothing reliable is known."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry: ConfigEntry, key: str, zone: str | None = None) -> None:
        self._entry, self._zone = entry, zone
        self._attr_unique_id = f"{entry.entry_id}_{zone or 'house'}_{key}"
        # names from the translations (entity.<platform>.<key>), the room as a placeholder
        self._attr_translation_key = f"zone_{key}" if zone else key
        if zone:
            self._attr_translation_placeholders = {"zone": zone}

    @property
    def rt(self):
        return self._entry.runtime_data

    @property
    def zadv(self) -> dict | None:
        return (self.rt.advice.get("zones") or {}).get(self._zone)

    @property
    def available(self) -> bool:
        # always available: a room not learnt yet reads "unknown" (no value), not "unavailable" (that means broken,
        # and Home Assistant's integration health counts it as a problem)
        return True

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
        kw = h.get("kw")  # without a known power (no buffer, no grid meter) only the K/h figure means something
        return {"loss_k_per_h_10k": h.get("loss_k_per_h_10k"), "loss_w_per_k": h.get("ua") if kw else None,
                "capacity_kwh_per_k": h.get("c") if kw else None, "kwh": h.get("kwh") if kw else None, "hours": h.get("hours")}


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


class Pilot(Base, SensorEntity):
    """The pilot's latest decision: the situation, with the presets it would set (simulation) and why."""

    _attr_icon = "mdi:robot-outline"

    @property
    def native_value(self):
        return (self.rt.pilot or {}).get("situation")

    @property
    def extra_state_attributes(self):
        p = self.rt.pilot or {}
        return {"situation": p.get("situation"), "presets": p.get("presets"), "reasons": p.get("reasons"),
                "held": p.get("held"), "mode": self.rt.pilot_mode, "at": _ts(p.get("at"))}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, add: AddEntitiesCallback) -> None:
    ents: list[Base] = [Restart(entry, "restart"), Stove(entry, "stove"), House(entry, "tau"), Pilot(entry, "pilot")]
    for z in entry.runtime_data.cfg["zones"]:
        n = z["name"]
        ents += [Tau(entry, "tau", n), Minimum(entry, "min", n), Back(entry, "back", n)]
    add(ents)
