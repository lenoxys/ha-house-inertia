"""The diagnosis: discover the house, read the last 10 days, fit every room (ARX only) and build the model's cfg."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er

from . import data, discover, model

_LOGGER = logging.getLogger(__name__)
DAYS = 10
_LAST: dict = {}  # the last diagnosis: {"key": answers as json, "cfg": cfg} (save reuses it when the answers are the same)


def registries(hass: HomeAssistant) -> tuple[list, list, list, list]:
    """The registries as plain dicts (the shapes discover.py expects)."""
    areas = [{"area_id": a.id, "name": a.name} for a in ar.async_get(hass).async_list_areas()]
    devices = [{"id": d.id, "name": d.name, "name_by_user": d.name_by_user, "model": d.model, "area_id": d.area_id}
               for d in dr.async_get(hass).devices.values()]
    entities = [{"entity_id": e.entity_id, "device_id": e.device_id, "area_id": e.area_id, "name": e.name,
                 "original_name": e.original_name, "device_class": e.device_class,
                 "original_device_class": e.original_device_class, "disabled_by": e.disabled_by, "hidden_by": e.hidden_by}
                for e in er.async_get(hass).entities.values()]
    states = [{"entity_id": s.entity_id, "state": s.state, "attributes": dict(s.attributes)} for s in hass.states.async_all()]
    return areas, devices, entities, states


def labels(hass: HomeAssistant, lang: str) -> dict:
    """Readable names of the inputs of model.analyse: friendly names, and the global inputs."""
    out = {s.entity_id: s.name for s in hass.states.async_all()}
    return out | ({"central": "Radiateurs (circuit central)", "stove": "Poêle", "sun": "Soleil"} if lang == "fr"
                  else {"central": "Radiators (central circuit)", "stove": "Stove", "sun": "Sun"})


def _rooms(cfg: dict, answers: dict) -> None:
    """Rooms of kind off leave the zones; the thermometers the user chose win (also over finish())."""
    off = {n for n, k in (answers.get("kinds") or {}).items() if k == "off"}
    cfg["zones"] = [z for z in cfg["zones"] if z["name"] not in off]
    for z in cfg["zones"]:
        z["temp"] = (answers.get("temps") or {}).get(z["name"]) or z["temp"]
    if cfg.get("central") and cfg["central"].get("zone") in off:
        cfg["central"]["zone"] = None


async def async_build(hass: HomeAssistant, answers: dict, step_cb: Callable) -> tuple[dict, dict, float, dict]:
    """(cfg, columns, t0, info) from discovery, the last DAYS days and the answers. step_cb(value 0..1, label | None)."""
    step_cb(0.02, None)
    cfg, _ = discover.discover(*registries(hass))
    _rooms(cfg, answers)
    probe = (cfg["central"] or {}).get("probe")
    t0 = int(time.time() // 3600 * 3600) - DAYS * 86400
    n = DAYS * 24
    step_cb(0.05, None)
    cols = await data.async_series(hass, model.columns(cfg) | ({f"num:{probe}"} if probe else set()), t0, n)
    step_cb(0.3, None)
    info = discover.finish(cfg, cols.get(f"num:{probe}") if probe else None,
                           {z["name"]: cols.get(f"num:{z['temp']}", [None] * n) for z in cfg["zones"]})
    _rooms(cfg, answers)
    if cfg.get("buffer") and answers.get("buffer"):
        cfg["buffer"]["kw"] = float(answers["buffer"].get("kw", cfg["buffer"]["kw"]))
        cfg["buffer"]["litres"] = float(answers["buffer"].get("litres", cfg["buffer"]["litres"]))
    if (sch := answers.get("schedule")) and sch.get("enabled"):
        cfg["schedule"] = dict(sch)  # model.wake_hour and advice() read it
    if answers.get("cold") is not None:
        cfg["cold"] = float(answers["cold"])
    missing = model.columns(cfg) - cols.keys()  # finish() or the answers may have changed a thermometer or the stove probe
    if missing:
        cols.update(await data.async_series(hass, missing, t0, n))
    return cfg, cols, t0, info


async def async_cfg(hass: HomeAssistant, answers: dict) -> dict:
    """The cfg for these answers: the one of the last diagnosis when it was for the same answers, else a new one."""
    key = json.dumps(answers, sort_keys=True)
    if _LAST.get("key") == key:
        return _LAST["cfg"]
    return (await async_build(hass, answers, lambda *_: None))[0]


async def async_diagnose(hass: HomeAssistant, answers: dict, step_cb: Callable) -> dict:
    """Run the diagnosis; step_cb(value 0..1, label | None) may be called from the executor thread.

    Returns {rooms: [{name, tau, err24, quality, state, hours, needed, effects, none}], stove_hours}."""
    lang = "fr" if (hass.config.language or "en").startswith("fr") else "en"
    cfg, cols, t0, info = await async_build(hass, answers, step_cb)
    try:
        step_cb(0.35, None)
        reports = await hass.async_add_executor_job(  # ARX only: fast
            model.analyse, cols, cfg, t0, hass.config.latitude, hass.config.longitude, labels(hass, lang), False,
            lambda done, zone: step_cb(0.35 + 0.6 * done, zone))
    except Exception:  # noqa: BLE001 - the rooms are then listed without a fit
        _LOGGER.warning("House inertia: the diagnosis fit failed, rooms without it", exc_info=True)
        reports = {}
    try:
        st = (cfg["stove"] or {}).get("probe")
        heat = cols.get(f"heating:{cfg['central']['climate']}") if cfg["central"] else None
        stove_hours = int(sum(model.detect_stove(cols[f"num:{st}"], heat))) if st else None
    except Exception:  # noqa: BLE001
        stove_hours = None
    _LAST.update(key=json.dumps(answers, sort_keys=True), cfg=cfg)
    rooms = []
    for z in cfg["zones"]:
        r = reports.get(z["name"]) or {}
        rooms.append({"name": z["name"], "tau": r.get("tau"), "err24": r.get("err24"), "quality": r.get("quality"),
                      "state": r.get("state"), "hours": r.get("hours"), "needed": r.get("needed"),
                      "effects": r.get("effects", []), "none": r.get("none", [])})
    step_cb(1.0, None)
    return {"rooms": rooms, "stove_hours": stove_hours}
