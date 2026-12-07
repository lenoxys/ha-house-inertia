"""Websocket commands of the setup assistant (the panel's full page wizard); the contract is docs/dev/wizard-api.md."""

from __future__ import annotations

import logging
import time

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from . import diagnose, discover, pilot, stats
from .config_flow import DOMAIN

_LOGGER = logging.getLogger(__name__)
P = f"{DOMAIN}/wizard"
ENERGIES = ["wood", "elec", "oil", "gas", "solar"]
KINDS = ["living", "bedroom", "office", "bath", "off"]
EMITTERS = ["rad", "floor", "duct", "split", "erad", "fire"]
SITUATIONS = ["comfort", "reduced", "away", "vacation"]
HHMM = vol.Match(r"^([01]\d|2[0-3]):[0-5]\d$")
RANGE = vol.All([HHMM], vol.Length(min=2, max=2))
ANSWERS = vol.Schema({
    vol.Required("energies"): [vol.In(ENERGIES)],
    vol.Optional("kinds", default={}): {str: vol.In(KINDS)},
    vol.Optional("temps", default={}): {str: str},
    vol.Optional("serve", default={}): {vol.In(EMITTERS): [str]},
    vol.Optional("feed", default={}): {str: {vol.In(ENERGIES): vol.In(["main", "backup"])}},
    vol.Optional("buffer"): vol.Schema({vol.Required("kw"): vol.Coerce(float), vol.Required("litres"): vol.Coerce(float)}),
    vol.Optional("schedule"): vol.Schema({vol.Required("enabled"): bool, vol.Required("weekday"): RANGE,
                                          vol.Required("weekend"): RANGE}),
    vol.Optional("cold", default=17.0): vol.All(vol.Coerce(float), vol.Range(min=5, max=25)),
    vol.Optional("away"): vol.Any(None, str),
    vol.Optional("presets", default={}): {vol.In(SITUATIONS): {str: str}},
    vol.Optional("piloted", default=[]): [str],
    vol.Optional("solar_first", default=False): bool,
    vol.Optional("burner_guard"): vol.Schema({vol.Required("enabled"): bool, vol.Required("min_on"): vol.Coerce(float),
                                              vol.Required("min_off"): vol.Coerce(float)}),
    vol.Optional("price"): vol.Schema({vol.Required("value"): vol.Coerce(float),
                                       vol.Required("unit"): vol.In(["eur_l_oil", "eur_kwh", "eur_kg_pellets"])}),
}, extra=vol.REMOVE_EXTRA)

KIND_WORDS = {"bedroom": "chambre bedroom suite", "office": "bureau office", "bath": "bain bathroom sdb douche",
              "off": "garage cave cellier buanderie grenier"}


def _state(hass: HomeAssistant) -> dict:
    return hass.data.setdefault(f"{DOMAIN}_wizard", {"task": None, "diag": {}})


def _entry(hass: HomeAssistant):
    return next(iter(hass.config_entries.async_entries(DOMAIN)), None)


def _name(hass: HomeAssistant, entity_id: str | None) -> str | None:
    st = hass.states.get(entity_id) if entity_id else None
    return st.name if st else entity_id


def _kind(name: str) -> str:
    text = discover._norm(name)
    return next((k for k, w in KIND_WORDS.items() if discover._has(text, w)), "living")


def _discover(hass: HomeAssistant, entry) -> dict:
    areas, devices, entities, states = diagnose.registries(hass)
    cfg, questions = discover.discover(areas, devices, entities, states)
    answers = (entry.data.get("answers") if entry else None) or {}
    area_name = {a["area_id"]: a["name"] for a in areas}
    dev = {d["id"]: d for d in devices}
    ent = {e["entity_id"]: e for e in entities}
    st = {s["entity_id"]: s for s in states}

    def area_of(eid: str) -> str | None:
        e = ent.get(eid) or {}
        return e.get("area_id") or (dev.get(e.get("device_id")) or {}).get("area_id")

    def is_probe(eid: str, s: dict) -> bool:
        e = ent.get(eid) or {}
        a = s["attributes"]
        return (eid.startswith("sensor.") and not e.get("disabled_by") and not e.get("hidden_by")
                and (a.get("device_class") or e.get("device_class") or e.get("original_device_class")) == "temperature"
                and a.get("unit_of_measurement") == "°C" and discover._num(s) is not None
                and not discover._has(discover._norm(eid, a.get("friendly_name")), discover.TECHNICAL + " " + discover.OUTDOOR_SENSOR))

    rooms = []
    for z in cfg["zones"]:
        probes = [{"entity": eid, "label": s["attributes"].get("friendly_name") or eid, "value": discover._num(s),
                   "recommended": eid == z["temp"]}
                  for eid, s in st.items() if is_probe(eid, s) and area_of(eid) == z["area"]]
        probes.sort(key=lambda p: (not p["recommended"], p["entity"]))
        rooms.append({"name": z["name"], "area": area_name.get(z["area"], z["name"]),
                      "temp": (answers.get("temps") or {}).get(z["name"]) or z["temp"], "probes": probes,
                      "kind": (answers.get("kinds") or {}).get(z["name"]) or _kind(z["name"])})
    buf = cfg.get("buffer")
    stoves = next((q["options"][1:] for q in questions if q["key"] == "stove"), [])
    energies = {"wood": _name(hass, stoves[0]) if stoves else None,
                "elec": _name(hass, cfg["grid"]) if cfg.get("grid") else None,
                "oil": _name(hass, buf["burner"]) if buf else None, "gas": None,
                "solar": _name(hass, buf["collector"]) if buf and buf.get("collector") else None}
    climates = [{"entity": s.entity_id, "name": s.name, "area": area_name.get(area_of(s.entity_id)),
                 "presets": list(s.attributes.get("preset_modes") or []),
                 "central": s.entity_id == (cfg.get("central") or {}).get("climate")} for s in hass.states.async_all("climate")]
    selects = [{"entity": s.entity_id, "name": s.name, "options": list(s.attributes.get("options") or [])}
               for s in hass.states.async_all("select")
               if s.attributes.get("options") and any(w.startswith("eco") for w in discover._norm(s.entity_id, s.name).split())]
    return {"setup_done": bool(entry and entry.data.get("setup_done")), "answers": answers or None, "rooms": rooms,
            "energies": energies, "climates": climates, "selects": selects,
            "alarms": [{"entity": s.entity_id, "name": s.name} for s in hass.states.async_all("alarm_control_panel")],
            "buffer": {"kw": buf["kw"], "litres": buf["litres"]} if buf else None,
            "burner": buf["burner"] if buf else None, "meter": cfg.get("grid"),
            "collector": buf.get("collector") if buf else None, "weather": cfg.get("weather"),
            "preset_guess": pilot.guess_presets(climates, selects)}


async def _raw(hass: HomeAssistant, entity_id: str, days: int, binary: bool = False) -> list[tuple[float, float | bool]]:
    """The recorded states of an entity over `days` days as [(ts, value)] (W for a kW meter, on/off for a binary one)."""
    if "recorder" not in hass.config.components:
        return []
    from homeassistant.components.recorder import get_instance, history  # noqa: PLC0415 (optional)

    now = time.time()

    def read() -> list:
        return history.get_significant_states(
            hass, dt_util.utc_from_timestamp(now - days * 86400), dt_util.utc_from_timestamp(now), [entity_id],
            include_start_time_state=True, significant_changes_only=False, minimal_response=False, no_attributes=False,
        ).get(entity_id, [])

    out = []
    for s in await get_instance(hass).async_add_executor_job(read):
        if s.state in ("unknown", "unavailable"):
            continue
        if binary:
            out.append((s.last_updated.timestamp(), s.state == "on"))
            continue
        try:
            out.append((s.last_updated.timestamp(), float(s.state) * (1000 if s.attributes.get("unit_of_measurement") == "kW" else 1)))
        except ValueError:
            pass
    return out


def _local(ts: float) -> tuple[int, bool]:
    t = dt_util.as_local(dt_util.utc_from_timestamp(ts))
    return t.hour, t.weekday() >= 5


def _local_date(ts: float) -> str:
    return dt_util.as_local(dt_util.utc_from_timestamp(ts)).date().isoformat()


def _find(hass: HomeAssistant, key: str) -> str | None:
    """The meter, burner or collector of the house (discovery, as `discover` reports them)."""
    return _discover(hass, _entry(hass))[key]


@websocket_api.websocket_command({vol.Required("type"): f"{P}/discover"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_discover(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    connection.send_result(msg["id"], _discover(hass, _entry(hass)))


@websocket_api.websocket_command({vol.Required("type"): f"{P}/diagnose", vol.Required("answers"): ANSWERS})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_diagnose(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Start the diagnosis in the background (one at a time); diagnose_status follows it."""
    st = _state(hass)
    if st["task"] is not None and not st["task"].done():
        connection.send_error(msg["id"], "busy", "A diagnosis is already running")
        return
    diag = st["diag"] = {"progress": 0.0, "step": None, "error": None, "result": None}

    def step(value: float, label: str | None = None) -> None:  # also called from the executor thread
        diag["progress"] = round(min(max(value, diag["progress"]), 1.0), 2)
        diag["step"] = label or diag["step"]

    async def run() -> None:
        try:
            diag["result"] = await diagnose.async_diagnose(hass, msg["answers"], step)
        except Exception as err:  # noqa: BLE001 - reported to the panel
            _LOGGER.exception("House inertia diagnosis failed")
            diag["error"] = f"{type(err).__name__}: {err}"

    st["task"] = hass.async_create_background_task(run(), "house_inertia diagnosis")
    connection.send_result(msg["id"], {"started": True})


@websocket_api.websocket_command({vol.Required("type"): f"{P}/diagnose_status"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_diagnose_status(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    d, task = _state(hass)["diag"], _state(hass)["task"]
    done = bool(d) and task is not None and task.done()
    connection.send_result(msg["id"], {"done": done, "progress": 1.0 if done and not d["error"] else d.get("progress", 0.0),
                                       "step": d.get("step"), "error": d.get("error"), "result": d.get("result")})


@websocket_api.websocket_command({vol.Required("type"): f"{P}/meter_profile", vol.Optional("days", default=21): vol.All(int, vol.Range(min=1, max=60))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_meter_profile(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entity = _find(hass, "meter")
    out = {**stats.meter_profile(await _raw(hass, entity, msg["days"]), _local), "entity": entity} if entity else None
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): f"{P}/burner_stats", vol.Optional("days", default=14): vol.All(int, vol.Range(min=1, max=60))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_burner_stats(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entity = _find(hass, "burner")
    out = {**stats.burner_runs(await _raw(hass, entity, msg["days"], True), _local_date), "entity": entity} if entity else None
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): f"{P}/solar_days", vol.Optional("days", default=15): vol.All(int, vol.Range(min=1, max=60))})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_solar_days(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    entity = _find(hass, "collector")
    out = {**stats.solar_days(await _raw(hass, entity, msg["days"]), _local_date), "entity": entity} if entity else None
    connection.send_result(msg["id"], out)


@websocket_api.websocket_command({vol.Required("type"): f"{P}/replay"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_replay(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """The saving of the advised restart against the circuit left free, as a range. ponytail: not computed yet (null),
    the 10-day what-if needs model.house_whatif rerun per night; the panel then shows no figure."""
    connection.send_result(msg["id"], None)


@websocket_api.websocket_command({vol.Required("type"): f"{P}/save", vol.Required("answers"): ANSWERS})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_save(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict) -> None:
    """Validate, rebuild the model's cfg from discovery and the answers, store both, then reload the entry."""
    entry = _entry(hass)
    if entry is None:
        connection.send_error(msg["id"], "not_loaded", "House inertia is not set up")
        return
    answers = msg["answers"]
    try:
        cfg = await diagnose.async_cfg(hass, answers)
    except Exception as err:  # noqa: BLE001
        _LOGGER.exception("House inertia: the configuration could not be built")
        connection.send_error(msg["id"], "failed", f"{type(err).__name__}: {err}")
        return
    if not cfg["zones"]:
        connection.send_error(msg["id"], "no_zone", "No room with a thermometer or a thermostat is left")
        return
    if not cfg["outdoor"] and not cfg["weather"]:
        connection.send_error(msg["id"], "no_outdoor", "No outdoor temperature sensor and no weather entity")
        return
    hass.config_entries.async_update_entry(entry, data={"cfg": cfg, "setup_done": True, "answers": answers})
    hass.config_entries.async_schedule_reload(entry.entry_id)
    connection.send_result(msg["id"], {"ok": True})


COMMANDS = [ws_discover, ws_diagnose, ws_diagnose_status, ws_meter_profile, ws_burner_stats, ws_solar_days, ws_replay, ws_save]
