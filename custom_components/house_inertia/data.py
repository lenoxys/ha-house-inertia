"""Home Assistant glue: recorder -> hourly / 15-min grids, the rolling hourly store, the weather forecast."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .model import means

_LOGGER = logging.getLogger(__name__)
KEEP_DAYS = 120
HOUR = 3600
UNAVAILABLE = (None, "unknown", "unavailable")


def _value(kind: str, state: str | None, attrs: dict) -> float | None:
    """One recorded state as the number of its column kind, None when unknown."""
    if state in UNAVAILABLE:
        return None
    try:
        if kind == "num":
            return float(state)
        if kind == "kw":  # W (or VA: a meter's apparent power) sensors are the common case, kW ones are kept as is
            return float(state) / (1000 if attrs.get("unit_of_measurement") in ("W", "VA") else 1)
        if kind == "heating":
            return float(attrs.get("hvac_action") == "heating")
        if kind == "on":
            return float(state == "on")
        if kind == "cloud":
            return float(attrs["cloud_coverage"])
        if kind == "setpoint":
            return float(attrs["temperature"])
    except (KeyError, TypeError, ValueError):
        pass  # attribute absent (hvac_mode off...) or not a number
    return None


async def async_series(hass: HomeAssistant, keys: Iterable[str], t0: float, n: int, step: int = HOUR) -> dict[str, list]:
    """The n time-weighted means of each column key over [t0, t0 + n * step), with one recorder query."""
    keys = list(keys)
    if "recorder" not in hass.config.components:
        return {k: [None] * n for k in keys}
    from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415 (optional)

    entities = sorted({k.split(":", 1)[1] for k in keys})

    def read() -> dict:
        return history.get_significant_states(
            hass, dt_util.utc_from_timestamp(t0), dt_util.utc_from_timestamp(t0 + n * step), entities,
            include_start_time_state=True, significant_changes_only=False, minimal_response=False, no_attributes=False,
        )

    states = await get_instance(hass).async_add_executor_job(read)
    out = {}
    for key in keys:
        kind, entity = key.split(":", 1)
        # last_updated, not last_changed: an hvac_action change leaves the state (and last_changed) untouched
        changes = [(s.last_updated.timestamp(), _value(kind, s.state, s.attributes)) for s in states.get(entity, [])]
        out[key] = means(changes, t0, n, step)
    return out


def _merge(old_t0: float, old_cols: dict, new_t0: float, new_cols: dict, now_hour: float) -> tuple[float, dict]:
    """Overlay new hourly columns on the stored ones (new wins), padded with None, trimmed to the last KEEP_DAYS."""
    ends = [t + len(next(iter(c.values()))) * HOUR for t, c in ((old_t0, old_cols), (new_t0, new_cols)) if c]
    starts = [t for t, c in ((old_t0, old_cols), (new_t0, new_cols)) if c]
    if not ends:
        return now_hour, {}
    start = max(min(starts), now_hour - KEEP_DAYS * 86400)
    n = max(int((max(ends) - start) // HOUR), 0)
    out = {}
    for key in set(old_cols) | set(new_cols):
        col = [None] * n
        for t, src in ((old_t0, old_cols.get(key)), (new_t0, new_cols.get(key))):
            for i, v in enumerate(src or ()):
                j = int((t - start) // HOUR) + i
                if 0 <= j < n:
                    col[j] = v
        out[key] = col
    return start, out


class HourStore:
    """Hourly columns kept in a helpers.storage.Store, rolling KEEP_DAYS."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.store = Store(hass, 1, f"house_inertia.{entry_id}")

    async def async_update(self, keys: set[str]) -> tuple[float, dict[str, list]]:
        """Bring the store up to the last full hour; return (t0, columns) for exactly `keys`."""
        now_hour = time.time() // HOUR * HOUR
        saved = await self.store.async_load() or {}
        t0, cols = saved.get("t0", now_hour), {k: v for k, v in saved.get("cols", {}).items() if k in keys}
        keep = KEEP_DAYS
        if "recorder" in self.hass.config.components:
            from homeassistant.components.recorder import get_instance  # noqa: PLC0415 (optional)

            keep = min(KEEP_DAYS, get_instance(self.hass).keep_days)
        full = now_hour - keep * 86400
        known = [k for k in keys if k in cols]
        tail = max(full, t0 + len(cols[known[0]]) * HOUR - 24 * HOUR) if known else now_hour
        # new keys (first run, entity added by the options flow) read the whole window; the others only the tail,
        # the last stored hours may have been written before they were complete
        for subset, since in ((sorted(keys - set(known)), full), (known, tail)):
            if subset and since < now_hour:
                new = await async_series(self.hass, subset, since, int((now_hour - since) // HOUR))
                new = {k: [None if v is None else round(v, 3) for v in col] for k, col in new.items()}
                t0, cols = _merge(t0, cols, since, new, now_hour)
        await self.store.async_save({"t0": t0, "cols": cols})
        n = len(next(iter(cols.values()), []))
        return t0, {k: cols.get(k, [None] * n) for k in keys}


async def async_forecast(hass: HomeAssistant, weather_entity: str) -> list[dict]:
    """Hourly forecast as [{"t", "out", "cloud"}], [] on any error."""
    try:
        res = await hass.services.async_call(
            "weather", "get_forecasts", {"entity_id": weather_entity, "type": "hourly"}, blocking=True, return_response=True
        )
        out = []
        for f in res[weather_entity]["forecast"]:
            when, temp = dt_util.parse_datetime(f["datetime"]), f.get("temperature")
            if when and temp is not None:
                out.append({"t": when.timestamp(), "out": float(temp), "cloud": f.get("cloud_coverage")})
        return out
    except Exception:  # noqa: BLE001 (a missing or failing forecast must not stop the analysis)
        _LOGGER.debug("No forecast from %s", weather_entity, exc_info=True)
        return []
