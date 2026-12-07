# Wizard and pilot: the contract between backend, pure logic and frontend

Shared by the three work streams of 0.4. Change it only together with every side.

## Saved answers (`entry.data["answers"]`), written by `house_inertia/wizard/save`

```json
{
  "energies": ["wood", "elec", "oil", "gas", "solar"],
  "kinds": {"<room name>": "living|bedroom|office|bath|off"},
  "temps": {"<room name>": "sensor.x"},
  "serve": {"rad|floor|duct|split|erad|fire": ["<room name>", "..."]},
  "feed": {"<emitter>": {"<energy>": "main|backup"}},
  "buffer": {"kw": 25.0, "litres": 1000.0},
  "schedule": {"enabled": true, "weekday": ["05:30", "21:00"], "weekend": ["06:00", "22:00"]},
  "cold": 17.0,
  "away": "alarm_control_panel.x",
  "presets": {"comfort|reduced|away|vacation": {"climate.x": "home", "select.y": "comfort"}},
  "piloted": ["climate.x", "select.y"],
  "solar_first": true,
  "burner_guard": {"enabled": true, "min_on": 20, "min_off": 20},
  "price": {"value": 1.05, "unit": "eur_l_oil|eur_kwh|eur_kg_pellets"}
}
```

`entry.data["cfg"]` stays the model's configuration (zones, central, stove, buffer, grid, weather, outdoor…) as
today; `save` rebuilds it from discovery + answers. `entry.data["setup_done"]` is true once saved.
`pilot_mode` (`off|simulation|active`) is an entity, not an answer; default `simulation`. `active` is not delivered
in 0.4 (the service call exists behind a constant `ALLOW_ACTIVE = False`).

## Websocket commands (admin), all under `house_inertia/wizard/`

| type | in | out |
|---|---|---|
| `discover` | – | `{setup_done, answers \| null, rooms:[{name, area, temp, probes:[{entity, label, value, recommended}], kind}], energies:{wood, elec, oil, gas, solar: label \| null}, climates:[{entity, name, area, presets:[..], central:bool}], selects:[{entity, name, options:[..]}], alarms:[{entity, name}], buffer:{kw, litres} \| null, burner, meter, collector, weather}` (entity ids or null) |
| `diagnose` | `{answers}` | `{started: true}` (background task, one at a time) |
| `diagnose_status` | – | `{done, progress 0..1, step, error \| null, result \| null}`; `result = {rooms:[{name, tau, err24, quality, state, hours, needed, effects, none}], stove_hours}` |
| `meter_profile` | `{days: 21}` | `stats.meter_profile` output + `{entity}` or `null` without a meter |
| `burner_stats` | `{days: 14}` | `stats.burner_runs` output + `{entity}` or `null` |
| `solar_days` | `{days: 15}` | `stats.solar_days` output + `{entity}` or `null` |
| `replay` | – | `{before_kwh, after_kwh, range_pct:[lo, hi], wake_held}` or `null` when not computable |
| `save` | `{answers}` | `{ok: true}` then the entry reloads |

## Pure functions (no Home Assistant import; tests as `assert` in `if __name__ == "__main__"`)

`stats.py`
- `meter_profile(points, local, jump=150.0) -> {weekday:[24], weekend:[24], suggest:{weekday:["HH:MM","HH:MM"], weekend:[...]}, confidence: 0..1}`
  `points`: `[(ts, value)]` of a power meter (W or VA); `local(ts) -> (hour, is_weekend)`. Counts jumps ≥ `jump`
  between consecutive samples per hour, median over days. Must not take the first rise alone (automatic loads).
- `burner_runs(changes, local_date, short=15) -> {starts, median_min, short, short_threshold, runs_by_day:{date:[min]}}`
  `changes`: `[(ts, on: bool)]`.
- `solar_days(points, local_date, threshold=50.0) -> {days:[{date, max}], sunny, threshold}`.

`pilot.py`
- `guess_presets(climates, selects) -> {situation: {entity: preset}}` by name (home/comfort, sleep/eco/intermediate, away/ecological, vacation).
- `decide(now, answers, ctx) -> {situation, presets:{entity: preset}, reasons:[str], held:[entity]}`
  `ctx = {local_hour: float, weekend: bool, alarm: str | None, preheat_at: float | None, burner_on: bool,
  burner_changed: float | None, sunny_today: bool, collector: float | None, manual_until: {entity: ts}}`.
  Rules: schedule range (+ preheat lead) ⇒ comfort, else reduced; alarm `armed_away` ⇒ away, `armed_vacation` ⇒
  vacation; solar first (sunny day, morning, house holding ⇒ stay reduced until the collectors work); burner guard
  (no switch to reduced while the burner runs for less than `min_on`; no new comfort demand within `min_off` after a
  stop, unless the room is under `cold`); manual change ⇒ entity held until `manual_until`.

`model.py`
- `wake_hour(answers_or_cfg, weekend: bool) -> float` (hours) from the schedule, fallback `cfg["wake"]`.
- `advice()` uses the internal schedule (`cfg["schedule"]`) for comfort blocks when a zone has no schedule helper.

## Frontend

`frontend/wizard.js` defines `<house-inertia-wizard>` (property `hass`), served at
`/house_inertia_static/wizard.js`. The panel (`frontend/house-inertia.js`) imports it and shows it full page when
`discover().setup_done` is false or on *Reconfigure*. Wide layout: a step rail on the left, the question in the
middle, a live preview on the right; one column under 900 px. Design reference: `docs/mockup/parcours.html`.
