"""Guided diagnosis: discover the house, test it on the last 10 days, confirm."""

from __future__ import annotations

import asyncio
import logging

import time
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar, device_registry as dr, entity_registry as er, selector

from . import data, discover, model

DOMAIN = "house_inertia"
DAYS = 10

MIN_EFFECT = 0.05  # K/h

# The few words of the report (the form texts live in strings.json / translations).
_LOGGER = logging.getLogger(__name__)

WORDS = {
    "fr": {
        "title": "Inertie maison", "probe": "sonde", "err": "erreur 24 h", "learning": "apprentissage {h}/{n} h",
        "unid": "non identifiable", "q": {"A": "bonne", "B": "moyenne", "C": "pas encore fiable"},
        "heats": "chauffe cette pièce", "none": "aucun effet mesuré", "outdoor": "Extérieur", "weather": "Météo",
        "no_outdoor": "aucune sonde extérieure, la météo la remplace", "central": "Circuit central",
        "central_zone": "sonde de pièce proche de {zone}", "stove": "Poêle", "stove_hours": "{h} h détectées",
        "stove_entity": "signal {e}", "none_found": "aucun", "temp": "Thermomètre", "stove_field": "Signal du poêle",
        "detection": "Détection par les données", "failed": "calcul impossible",
        "nbr": "influence de la pièce voisine", "dropped": "écartée : sa sonde lit {t} °C en médiane, pas une pièce chauffée",
    },
    "en": {
        "title": "House inertia", "probe": "probe", "err": "24 h error", "learning": "learning {h}/{n} h",
        "unid": "not identifiable", "q": {"A": "good", "B": "fair", "C": "not reliable yet"},
        "heats": "heats this room", "none": "no measured effect", "outdoor": "Outdoor", "weather": "Weather",
        "no_outdoor": "no outdoor sensor, the weather replaces it", "central": "Central circuit",
        "central_zone": "room probe closest to {zone}", "stove": "Stove", "stove_hours": "{h} h detected",
        "stove_entity": "signal {e}", "none_found": "none", "temp": "Thermometer", "stove_field": "Stove signal",
        "detection": "Detection from the data", "failed": "calculation failed",
        "nbr": "influence of the neighbour room", "dropped": "left out: its sensor reads {t} °C median, not a heated room",
    },
}


def _registries(hass: HomeAssistant) -> tuple[list, list, list, list]:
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


def _f(x: float | None, nd: int, lang: str) -> str:
    return "?" if x is None else f"{x:.{nd}f}".replace(".", "," if lang == "fr" else ".")


def _report(cfg: dict, reports: dict, info: dict, cols: dict, lang: str) -> str:
    w = WORDS[lang]
    blocks = []
    for z in cfg["zones"]:
        r = reports.get(z["name"]) or {}
        head = f"**{z['name']}** — {w['probe']} {z['temp']}"
        if r.get("tau") is not None:  # a first fit exists (from 72 h), "ready" after 14 days
            head += f" · τ {_f(r.get('tau'), 0, lang)} h · {w['err']} {_f(r.get('err24'), 1, lang)} K ({w['q'].get(r.get('quality'), '?')})"
        if r.get("state") == "learning":
            head += " · " + w["learning"].format(h=r.get("hours", 0), n=r.get("needed", 72))
        elif r.get("state") == "unidentifiable":
            head += " · " + w["unid"]
        lines = [head]
        eff = [e for e in r.get("effects", []) if abs(e["k"]) >= MIN_EFFECT]  # under 0.05 K/h: no effect worth a word
        lines += [f"- {'↔ ' + w['nbr'] if e['kind'] == 'neighbour' else '✓ ' + w['heats']} : {e['label']} "
                  f"{_f(e['k'], 1, lang) if e['k'] < 0 else '+' + _f(e['k'], 1, lang)} K/h" for e in eff]
        lines += [f"- ✗ {w['none']} : {e['label']}" for e in r.get("none", []) + [e for e in r.get("effects", []) if e not in eff]]
        blocks.append("\n".join(lines))
    for name, med in (info.get("dropped") or {}).items():
        blocks.append(f"**{name}** — " + w["dropped"].format(t=_f(med, 0, lang)))
    c = cfg["central"]
    stove = cfg["stove"] or {}
    if "entity" in stove:
        stove_txt = w["stove_entity"].format(e=stove["entity"])
    elif stove.get("probe"):
        stove_txt = f"{w['probe']} {stove['probe']} · " + w["stove_hours"].format(h=info.get("stove_hours", "?"))
    else:
        stove_txt = w["none_found"]
    blocks.append("\n".join([
        f"- {w['outdoor']} : {cfg['outdoor'] or w['no_outdoor']}",
        f"- {w['weather']} : {cfg['weather'] or w['none_found']}",
        f"- {w['central']} : " + (f"{c['climate']} ({c['flow']})"
                                   + (" · " + w["central_zone"].format(zone=c["zone"]) if c["zone"] else "") if c else w["none_found"]),
        f"- {w['stove']} : {stove_txt}",
    ]))
    return "\n\n".join(blocks)


class _Diagnosis:
    """Shared by the config flow and the options flow: run the diagnosis, show it, take the answers."""

    hass: HomeAssistant
    _cfg: dict
    _questions: list
    _report_md: str
    _lang: str

    _task: asyncio.Task | None = None
    _error: str | None = None
    _now: str = "…"

    def _step(self, value: float, label: str | None = None) -> None:
        """Move the progress ring (0..1) and, when the step changes, its text; callable from the executor thread."""
        value = round(min(max(value, 0.0), 1.0), 2)

        def apply() -> None:
            if hasattr(self, "async_update_progress"):  # HA 2024.8+
                self.async_update_progress(value)
            if label is not None and label != self._now:
                self._now = label
                if self._task is not None and not self._task.done():  # new placeholders: HA tells the dialog to reload
                    flows = self.hass.config_entries.options if isinstance(self, OptionsFlow) else self.hass.config_entries.flow
                    self.hass.async_create_task(flows.async_configure(self.flow_id))

        self.hass.loop.call_soon_threadsafe(apply)

    async def _progress(self, step_id: str) -> ConfigFlowResult:
        """The diagnosis as a background task behind a progress bar (a reverse proxy may cut a request after 60-90 s,
        and the diagnosis reads 10 days of history and fits every room). A failure ends with its own message."""
        if self._task is None:
            self._task = self.hass.async_create_task(self._diagnose())
        if not self._task.done():
            return self.async_show_progress(  # type: ignore[attr-defined]
                step_id=step_id, progress_action="diagnose", progress_task=self._task,
                description_placeholders={"step": self._now})
        if (err := self._task.exception()) is not None:  # the task stays: a late refresh lands here again, not on the form
            _LOGGER.error("House inertia diagnosis failed", exc_info=err)
            self._error = f"{type(err).__name__}: {err}"
            return self.async_show_progress_done(next_step_id="failed")  # type: ignore[attr-defined]
        return self.async_show_progress_done(next_step_id="confirm")  # type: ignore[attr-defined]

    async def async_step_failed(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_abort(reason="failed", description_placeholders={"error": self._error or "?"})  # type: ignore[attr-defined]

    def _checked_form(self) -> ConfigFlowResult:
        if not self._cfg["zones"]:
            return self.async_abort(reason="no_zone")  # type: ignore[attr-defined]
        if not self._cfg["outdoor"] and not self._cfg["weather"]:
            return self.async_abort(reason="no_outdoor")  # type: ignore[attr-defined]
        return self._confirm_form()

    async def _diagnose(self) -> None:
        hass = self.hass
        lang = "fr" if hass.config.language.startswith("fr") else "en"
        self._step(0.02, "📖 …")
        cfg, self._questions = discover.discover(*_registries(hass))
        probe = (cfg["central"] or {}).get("probe")
        t0 = int(time.time() // 3600 * 3600) - DAYS * 86400
        n = DAYS * 24
        want = model.columns(cfg) | ({f"num:{probe}"} if probe else set())
        self._step(0.05, "📖 10 × 24 h")
        cols = await data.async_series(hass, want, t0, n)
        self._step(0.3, "🔎")
        zone_series = {z["name"]: cols.get(f"num:{z['temp']}", [None] * n) for z in cfg["zones"]}
        info = discover.finish(cfg, cols.get(f"num:{probe}") if probe else None, zone_series)
        asked = {q["key"] for q in info["questions"]}
        kept = {z["name"] for z in cfg["zones"]}
        self._questions = [q for q in self._questions if q["key"] not in asked and (q["key"] == "stove" or q["key"][5:] in kept)] \
            + info["questions"]
        # finish() may have changed the thermometer, setpoint or stove probe: fetch only what is missing
        missing = model.columns(cfg) - cols.keys()
        if missing:
            cols.update(await data.async_series(hass, missing, t0, n))
        try:
            self._step(0.35)
            reports = await hass.async_add_executor_job(  # ARX only: fast
                model.analyse, cols, cfg, t0, hass.config.latitude, hass.config.longitude, labels(hass, lang), False,
                lambda done, zone: self._step(0.35 + 0.6 * done, f"🏠 {zone} ({round(done * len(cfg['zones'])) + 1}/{len(cfg['zones'])})"))
        except Exception as err:  # noqa: BLE001 - the report is informative, never block the setup on it
            _LOGGER.warning("House inertia: the diagnosis fit failed, report without it", exc_info=True)
            reports = {}
            info["failed"] = f"{type(err).__name__}: {err}"
        try:
            st = (cfg["stove"] or {}).get("probe")
            heat = cols.get(f"heating:{cfg['central']['climate']}") if cfg["central"] else None
            info["stove_hours"] = int(sum(model.detect_stove(cols[f"num:{st}"], heat))) if st else "?"
        except Exception:  # noqa: BLE001
            info["stove_hours"] = "?"
        self._cfg = cfg
        self._report_md = _report(cfg, reports, info, cols, lang) + (f"\n\n⚠ {WORDS[lang]['failed']} ({info['failed']})" if info.get("failed") else "")
        self._lang = lang

    def _label(self, entity_id: str) -> str:
        st = self.hass.states.get(entity_id)
        return f"{st.name} ({entity_id})" if st else entity_id

    def _field(self, key: str) -> str:
        """Form field name of a question (the key itself for the stove, a labelled one for a thermometer)."""
        if key in ("stove", "grid"):
            return key
        return f"🌡 {key[5:]}"  # a room's name has no translation key: a language-free label fits any UI language

    def _confirm_form(self, errors: dict[str, str] | None = None) -> ConfigFlowResult:
        names = [z["name"] for z in self._cfg["zones"]]
        schema: dict = {vol.Required("zones", default=names): selector.SelectSelector(
            selector.SelectSelectorConfig(options=names, multiple=True, mode=selector.SelectSelectorMode.LIST))}
        for q in self._questions:
            if q["key"] == "stove":
                opts = [{"value": "detection", "label": WORDS[self._lang]["detection"]}] + [
                    {"value": e, "label": self._label(e)} for e in q["options"][1:]]
            else:
                opts = [{"value": e, "label": self._label(e)} for e in q["options"]]
            schema[vol.Required(self._field(q["key"]), default=q["default"])] = selector.SelectSelector(
                selector.SelectSelectorConfig(options=opts, mode=selector.SelectSelectorMode.DROPDOWN))
        prev = self.config_entry.data if isinstance(self, OptionsFlow) else {}
        if self._cfg.get("buffer"):  # the buffer's balance needs the burner's power and the buffer's volume
            pb = prev.get("buffer") or {}
            schema[vol.Required("burner_kw", default=pb.get("kw", 25.0))] = selector.NumberSelector(
                selector.NumberSelectorConfig(min=2, max=500, step=0.5, unit_of_measurement="kW", mode=selector.NumberSelectorMode.BOX))
            schema[vol.Required("buffer_litres", default=pb.get("litres", 1000.0))] = selector.NumberSelector(
                selector.NumberSelectorConfig(min=50, max=20000, step=50, unit_of_measurement="L", mode=selector.NumberSelectorMode.BOX))
        schema[vol.Required("wake", default=prev.get("wake", "07:30:00"))] = selector.TimeSelector()
        schema[vol.Required("cold", default=prev.get("cold", 17.0))] = selector.NumberSelector(
            selector.NumberSelectorConfig(min=10, max=22, step=0.5, unit_of_measurement="°C", mode=selector.NumberSelectorMode.BOX))
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="confirm", data_schema=vol.Schema(schema), errors=errors or {},
            description_placeholders={"report": self._report_md})

    def _final_cfg(self, user_input: dict) -> dict:
        cfg = self._cfg
        cfg = discover.apply_answers(cfg, {q["key"]: user_input[self._field(q["key"])] for q in self._questions})
        keep = set(user_input["zones"])
        cfg["zones"] = [z for z in cfg["zones"] if z["name"] in keep]
        if cfg["central"] and cfg["central"]["zone"] not in keep:
            cfg["central"]["zone"] = None
        cfg["wake"], cfg["cold"] = user_input["wake"], float(user_input["cold"])
        if cfg.get("buffer"):
            cfg["buffer"]["kw"], cfg["buffer"]["litres"] = float(user_input["burner_kw"]), float(user_input["buffer_litres"])
        return cfg


class HouseInertiaConfigFlow(_Diagnosis, ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return HouseInertiaOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")
        if user_input is None and self._task is None:  # nothing to fill: the submit button starts the diagnosis
            return self.async_show_form(step_id="user")
        return await self._progress("user")

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._checked_form()
        if not user_input["zones"]:
            return self._confirm_form({"zones": "no_zone"})
        return self.async_create_entry(title=WORDS[self._lang]["title"], data=self._final_cfg(user_input))


class HouseInertiaOptionsFlow(_Diagnosis, OptionsFlow):
    """Run the diagnosis again and replace the configuration (stored in entry.data, then reload)."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None and self._task is None:
            return self.async_show_form(step_id="init")
        return await self._progress("init")

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            return self._checked_form()
        if not user_input["zones"]:
            return self._confirm_form({"zones": "no_zone"})
        self.hass.config_entries.async_update_entry(self.config_entry, data=self._final_cfg(user_input))
        await self.hass.config_entries.async_reload(self.config_entry.entry_id)
        return self.async_create_entry(data={})
