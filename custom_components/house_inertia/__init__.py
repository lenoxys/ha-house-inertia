"""House inertia: the thermal inertia of each room, learnt from the recorder, and a 48 h projection in a panel.

Hourly rows are kept in a rolling 120-day store (past the recorder's retention); the fit runs at start and nightly,
the projection every 30 min and when the panel opens if older than 5 min.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from pathlib import Path
import time

import voluptuous as vol

from homeassistant.components import panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.helpers.event import async_track_point_in_time, async_track_time_change, async_track_time_interval
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import data, model, panel, pilot, wizard
from .config_flow import DOMAIN
from .diagnose import labels

_LOGGER = logging.getLogger(__name__)
STATIC_URL = f"/{DOMAIN}_static/house-inertia.js"
WIZARD_URL = f"/{DOMAIN}_static/wizard.js"
ALLOW_ACTIVE = False  # the pilot's `active` mode sends the presets only when this is True (not delivered in 0.4)
PILOT_EVERY = timedelta(minutes=5)
PILOT_KEEP = 7 * 86400  # s: the decision log kept
FRESH = 300  # s: a payload younger than this is sent as is when the panel opens
FIT_MAX_AGE = 26 * 3600  # s: a saved fit younger than this is used at start (the nightly fit renews it)
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SWITCH, Platform.SELECT]
SIGNAL = f"{DOMAIN}_update"  # sent after each projection: the entities read the new advice


@dataclass
class Runtime:
    cfg: dict
    store: data.HourStore
    t0: float = 0.0
    cols: dict = field(default_factory=dict)
    reports: dict = field(default_factory=dict)
    payload: dict | None = None
    advice: dict = field(default_factory=dict)
    built: float = 0.0
    project: Callable[[], Awaitable[None]] | None = None
    preheat_on: set = field(default_factory=set)  # rooms whose preheat switch is on
    timers: dict = field(default_factory=dict)  # room -> cancel of its pending preheat
    applied: dict = field(default_factory=dict)  # room -> the last preheat sent {at, temperature}
    reschedule: Callable[[], None] | None = None
    error: dict | None = None  # the last failed fit or projection {stage, message, at}, cleared by a success
    refit: Callable[[], Awaitable[None]] | None = None
    progress: dict | None = None  # while a fit runs without a payload yet: {step, done 0..1, zone}
    ready: bool = False  # the assistant has been saved: only then is there a model to fit
    answers: dict | None = None
    pilot_mode: str = "simulation"  # off | simulation | active (the select entity)
    pilot: dict | None = None  # the latest decision {at, situation, presets, reasons, held}
    pilot_log: list = field(default_factory=list)  # the last 7 days' decisions, when they changed


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    cfg = entry.data.get("cfg")
    rt = entry.runtime_data = Runtime(cfg or {}, data.HourStore(hass, entry.entry_id))
    rt.ready, rt.answers = bool(entry.data.get("setup_done") and cfg and cfg.get("zones")), entry.data.get("answers")
    await _async_register_panel(hass)
    if not rt.ready:  # the panel's assistant comes first: nothing to fit, no timers, no entities
        return True
    # the last fit, kept so that a restart shows the panel and the entities at once instead of refitting (minutes)
    fits = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.fit")

    def step(name: str, done: float, zone: str | None = None) -> None:  # also called from the executor thread
        rt.progress = {"step": name, "done": round(done, 2), "zone": zone}

    async def fit(_now=None) -> None:
        try:
            step("history", 0.02)
            rt.t0, rt.cols = await rt.store.async_update(model.columns(rt.cfg))
            if rt.cols:
                rt.reports = await hass.async_add_executor_job(
                    model.analyse, rt.cols, rt.cfg, rt.t0, hass.config.latitude, hass.config.longitude, labels(hass, _lang(hass)),
                    True, lambda f, z: step("house" if z == "_house" else "fit", 0.1 + 0.85 * f, None if z == "_house" else z))
                await fits.async_save({"at": time.time(), "cfg": rt.cfg, "reports": rt.reports})
            step("projection", 0.96)
            await project()
        except Exception as err:  # noqa: BLE001 - a failed night must not stop the next one
            _LOGGER.exception("House inertia fit failed")
            rt.error = {"stage": "fit", "message": f"{type(err).__name__}: {err}", "at": time.time()}
        finally:
            rt.progress = None

    async def start() -> None:
        """At start: the saved fit when it is recent and for the same configuration, else a new fit."""
        saved = await fits.async_load() or {}
        if saved.get("cfg") == rt.cfg and time.time() - saved.get("at", 0) < FIT_MAX_AGE:
            try:
                rt.t0, rt.cols = await rt.store.async_update(model.columns(rt.cfg))
                rt.reports = saved["reports"]
                await project()
                if rt.payload is not None:
                    return
            except Exception:  # noqa: BLE001 - an unreadable saved fit: fit again
                _LOGGER.warning("House inertia: saved fit unusable, fitting again", exc_info=True)
        await fit()

    async def project(_now=None) -> None:
        if not rt.reports:
            return
        try:
            rt.payload = await _async_payload(hass, rt)
            rt.advice = rt.payload.get("advice") or {}
            rt.built = time.time()
            rt.error = None
            reschedule()
            async_dispatcher_send(hass, SIGNAL)
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("House inertia projection failed")
            rt.error = {"stage": "projection", "message": f"{type(err).__name__}: {err}", "at": time.time()}

    @callback
    def reschedule() -> None:
        """One timer per room whose switch is on: at its advised preheat, set its thermostat to the comfort setpoint.
        Never the central circuit's thermostat (its setpoint is not a restart), never a room not reliable yet (no
        advice), never earlier than model.PREHEAT_MAX before the block (the advice is bounded)."""
        for cancel in rt.timers.values():
            cancel()
        rt.timers.clear()
        central = (rt.cfg.get("central") or {}).get("climate")
        now = time.time()
        for z in rt.cfg["zones"]:
            a = (rt.advice.get("zones") or {}).get(z["name"]) or {}
            clim, at = z.get("setpoint"), a.get("preheat")
            if z["name"] not in rt.preheat_on or not clim or clim == central or at is None or at <= now:
                continue

            async def fire(_now, name=z["name"], clim=clim, temp=a["comfort"]) -> None:
                rt.timers.pop(name, None)
                st = hass.states.get(clim)
                if st and (st.attributes.get("temperature") or 0) >= temp:
                    return  # already there (the schedule, or someone, was first)
                await hass.services.async_call("climate", "set_temperature", {"entity_id": clim, "temperature": temp})
                rt.applied[name] = {"at": time.time(), "temperature": temp}
                async_dispatcher_send(hass, SIGNAL)

            rt.timers[z["name"]] = async_track_point_in_time(hass, fire, dt_util.utc_from_timestamp(at))

    rt.project, rt.reschedule, rt.refit = project, reschedule, fit
    entry.async_on_unload(lambda: [c() for c in rt.timers.values()])
    entry.async_on_unload(async_track_time_change(hass, fit, hour=3, minute=30, second=0))
    entry.async_on_unload(async_track_time_interval(hass, project, timedelta(minutes=30)))
    pilot_store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.pilot")
    rt.pilot_log = (await pilot_store.async_load() or {}).get("log", [])

    async def pilot_tick(_now=None) -> None:
        await _async_pilot(hass, rt, pilot_store)

    entry.async_on_unload(async_track_time_interval(hass, pilot_tick, PILOT_EVERY))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, start(), "house_inertia start")
    entry.async_create_background_task(hass, pilot_tick(), "house_inertia pilot")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not entry.runtime_data.ready:
        return True
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 stored the cfg as the entry's data: it becomes data["cfg"], the assistant counts as done."""
    if entry.version == 1:
        hass.config_entries.async_update_entry(entry, data={"cfg": dict(entry.data), "setup_done": True, "answers": None}, version=2)
    return True


def _hour(ts: float) -> float:
    t = dt_util.as_local(dt_util.utc_from_timestamp(ts))
    return t.hour + t.minute / 60


def _pilot_ctx(hass: HomeAssistant, rt: Runtime, now: float) -> dict:
    """What pilot.decide reads, from the states (hours are local hours of the day)."""
    cfg, a = rt.cfg, rt.answers or {}
    local = dt_util.as_local(dt_util.utc_from_timestamp(now))

    def num(eid: str | None) -> float | None:
        try:
            return float(hass.states.get(eid or "").state)
        except (AttributeError, ValueError):
            return None

    burner = hass.states.get((cfg.get("buffer") or {}).get("burner") or "")
    wx = hass.states.get(cfg.get("weather") or "")
    collector = num((cfg.get("buffer") or {}).get("collector"))
    restart = rt.advice.get("restart")
    alarm = hass.states.get(a.get("away") or "")
    return {"local_hour": _hour(now), "weekend": local.weekday() >= 5,
            "alarm": alarm.state if alarm else None,
            "preheat_at": None if not restart or restart < now else _hour(restart),
            "burner_on": bool(burner and burner.state == "on"),
            "burner_changed": burner.last_changed.timestamp() if burner else None,
            "sunny_today": bool((wx and wx.state in ("sunny", "partlycloudy")) or (collector or 0) >= 50),
            "collector": collector, "manual_until": {},  # ponytail: manual changes are not detected yet
            "last": (rt.pilot or {}).get("situation"),
            "cold_room": any((v := num(z.get("temp"))) is not None and v < float(a.get("cold", cfg.get("cold", 17.0)))
                             for z in cfg.get("zones", []))}


async def _async_pilot(hass: HomeAssistant, rt: Runtime, store: Store) -> None:
    """Every PILOT_EVERY: the pilot's decision. `simulation` only logs it; `active` sends the presets once ALLOW_ACTIVE."""
    if rt.pilot_mode == "off" or not rt.answers:
        return
    try:
        now = time.time()
        d = pilot.decide(now, rt.answers, _pilot_ctx(hass, rt, now))
        rt.pilot = {"at": now, **d}
        last = rt.pilot_log[-1] if rt.pilot_log else None
        if not last or (last["situation"], last["presets"]) != (d["situation"], d["presets"]):
            rt.pilot_log = [e for e in rt.pilot_log if now - e["at"] < PILOT_KEEP] + [rt.pilot]
            await store.async_save({"log": rt.pilot_log})
        if rt.pilot_mode == "active" and ALLOW_ACTIVE:
            for eid, preset in d["presets"].items():
                if eid in d.get("held", []) or (rt.answers.get("piloted") and eid not in rt.answers["piloted"]):
                    continue
                domain = eid.split(".")[0]
                await hass.services.async_call(
                    domain, "set_preset_mode" if domain == "climate" else "select_option",
                    {"entity_id": eid, "preset_mode" if domain == "climate" else "option": preset})
        async_dispatcher_send(hass, SIGNAL)
    except Exception:  # noqa: BLE001 - a failed tick must not stop the next one
        _LOGGER.exception("House inertia pilot failed")


def _lang(hass: HomeAssistant) -> str:
    return "fr" if (hass.config.language or "en").startswith("fr") else "en"


async def _async_payload(hass: HomeAssistant, rt: Runtime) -> dict:
    """The hourly columns brought to the last full hour, the forecast, the projection, then the 15-min past."""
    cfg, lat, lon = rt.cfg, hass.config.latitude, hass.config.longitude
    hour = time.time() // model.H * model.H
    keys = model.columns(cfg)
    n_h = int((hour - rt.t0) // model.H)
    stored = len(next(iter(rt.cols.values()), []))
    if n_h > stored:  # hours since the last fit, straight from the recorder
        new = await data.async_series(hass, keys, rt.t0 + stored * model.H, n_h - stored)
        rt.cols = {k: rt.cols.get(k, [None] * stored) + new[k] for k in keys}
    forecast = await data.async_forecast(hass, cfg["weather"]) if cfg.get("weather") else []
    tz = dt_util.get_default_time_zone()
    hour_of = lambda ts: dt_util.utc_from_timestamp(ts).astimezone(tz).hour  # noqa: E731
    proj = await hass.async_add_executor_job(model.project, rt.cols, cfg, rt.t0, rt.reports, forecast, lat, lon, hour_of)
    now = time.time() // panel.STEP * panel.STEP
    cols_q = await data.async_series(hass, keys, now - (panel.PAST + 1) * panel.STEP, panel.PAST + 1, panel.STEP)
    wake = model.wake_hour(cfg, dt_util.as_local(dt_util.utc_from_timestamp(time.time() + 86400)).weekday() >= 5)
    adv = await hass.async_add_executor_job(model.advice, rt.cols, cfg, rt.t0, rt.reports, proj, lat, lon, hour_of,
                                            wake, float(cfg.get("cold", 17.0)),
                                            lambda ts: dt_util.as_local(dt_util.utc_from_timestamp(ts)).weekday())
    out = await hass.async_add_executor_job(
        panel.payload, cfg, cols_q, now, rt.t0, rt.cols, rt.reports, proj, lat, lon, _lang(hass), labels(hass, _lang(hass)))
    return out | {"advice": adv}


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/zones"})
@websocket_api.async_response
async def ws_zones(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The panel's payload; rebuilt first when older than FRESH."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    if not entries:
        connection.send_error(msg["id"], "not_loaded", "House inertia is not loaded")
        return
    rt: Runtime = entries[0].runtime_data
    if not rt.ready:
        connection.send_error(msg["id"], "not_configured", "The setup assistant has not been completed")
        return
    if time.time() - rt.built > FRESH:
        await rt.project()
    if rt.payload is None:
        if rt.error and rt.progress is None:  # it failed: say so instead of an endless "loading"
            connection.send_result(msg["id"], {"error": rt.error})
            return
        # the first fit is running: where it is, for the panel's progress bar
        connection.send_result(msg["id"], {"computing": rt.progress or {"step": "start", "done": 0.0, "zone": None}})
        return
    # the last computation failed but an older payload exists: shown, with the error on top
    connection.send_result(msg["id"], rt.payload | ({"error": rt.error} if rt.error else {}))


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/retry"})
@websocket_api.async_response
async def ws_retry(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The panel's "Retry" after a failure: a new fit in the background (the panel polls its progress)."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    rt = entries[0].runtime_data if entries else None
    if not rt or not rt.refit:
        connection.send_error(msg["id"], "not_ready", "House inertia is not ready")
        return
    rt.error, rt.progress = None, {"step": "start", "done": 0.0, "zone": None}
    entries[0].async_create_background_task(hass, rt.refit(), "house_inertia retry")
    connection.send_result(msg["id"], {"started": True})


async def _async_register_panel(hass: HomeAssistant) -> None:
    """Websocket command, static file and sidebar panel, once per Home Assistant run."""
    if hass.data.get(DOMAIN):
        return
    hass.data[DOMAIN] = True
    websocket_api.async_register_command(hass, ws_zones)
    websocket_api.async_register_command(hass, ws_retry)
    for command in wizard.COMMANDS:
        websocket_api.async_register_command(hass, command)
    front = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([  # wizard.js is registered even when missing
        StaticPathConfig(STATIC_URL, str(front / "house-inertia.js"), False),
        StaticPathConfig(WIZARD_URL, str(front / "wizard.js"), False)])
    version = (await async_get_integration(hass, DOMAIN)).version
    await panel_custom.async_register_panel(
        hass, webcomponent_name="house-inertia-panel", frontend_url_path="house-inertia",
        module_url=f"{STATIC_URL}?v={version}", sidebar_title="Inertie" if _lang(hass) == "fr" else "Inertia",
        sidebar_icon="mdi:home-thermometer-outline", require_admin=False, config={})
