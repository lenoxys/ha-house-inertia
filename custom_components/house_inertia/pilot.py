"""The pilot's decision, without Home Assistant: which situation the house is in and which preset each piloted
thermostat gets. It only decides; calling the services is done elsewhere. The checks are at the bottom."""
from __future__ import annotations

# the preset names tried, in order, for each situation (lower case)
PREFER = {"comfort": ("home", "comfort"), "reduced": ("sleep", "eco", "intermediate"),
          "away": ("away", "ecological", "eco"), "vacation": ("vacation", "ecological", "eco")}
COLLECTOR_WORKS = 50.0  # °C: the solar collector is working above this (same as the sunny-day threshold)
NOON = 12.0  # h: the solar-first rule only holds the morning


def guess_presets(climates: list, selects: list) -> dict:
    """`{situation: {entity: preset}}` by name for the climates (`presets`) and selects (`options`); an entity with no
    known name for a situation is left out of it."""
    out = {s: {} for s in PREFER}
    for e, names in [(c["entity"], c.get("presets") or []) for c in climates] + \
                    [(s["entity"], s.get("options") or []) for s in selects]:
        low = {str(n).lower(): n for n in names}
        for sit, prefs in PREFER.items():
            hit = next((low[p] for p in prefs if p in low), None)
            if hit is not None:
                out[sit][e] = hit
    return out


def _hm(v) -> float:
    h, m = str(v).split(":")
    return int(h) + int(m) / 60


def decide(now: float, answers: dict, ctx: dict) -> dict:
    """`{situation, presets, reasons, held}` for `now` (a timestamp, in seconds like `burner_changed` and
    `manual_until`). Optional ctx keys: `last` (the previous situation) and `cold_room` (a room is under the cold
    threshold). Without `last` the burner's minimum run only holds within an hour after the comfort range ends."""
    why = []
    sch = answers.get("schedule") or {}
    h, we = ctx["local_hour"], ctx.get("weekend", False)
    alarm = ctx.get("alarm")
    sit = None
    if alarm == "armed_vacation":
        sit, _ = "vacation", why.append("Alarm armed in vacation mode")
    elif alarm == "armed_away":
        sit, _ = "away", why.append("Alarm armed away")
    else:
        rng = sch.get("weekend" if we else "weekday")
        if not sch.get("enabled") or not rng:
            sit, _ = "comfort", why.append("No schedule: comfort")
        else:
            s, e = _hm(rng[0]), _hm(rng[1])
            pre = ctx.get("preheat_at")
            if pre is not None and pre < s:
                s = pre
            if s <= h < e:
                sit = "comfort"
                why.append("Preheat before the comfort range" if pre is not None and h < _hm(rng[0])
                           else "In the comfort range")
            else:
                sit = "reduced"
                why.append("Outside the comfort range")
            if sit == "comfort" and answers.get("solar_first") and ctx.get("sunny_today") and h < NOON:
                col = ctx.get("collector")
                if col is None or col < COLLECTOR_WORKS:
                    sit = "reduced"
                    why.append("Sunny day: reduced until the collectors work")
            g = answers.get("burner_guard") or {}
            if g.get("enabled"):
                mins = None if ctx.get("burner_changed") is None else (now - ctx["burner_changed"]) / 60
                last = ctx.get("last") or ("comfort" if sit == "reduced" and e <= h < e + 1 else None)
                if sit == "reduced" and last == "comfort" and ctx.get("burner_on") and mins is not None \
                        and mins < g.get("min_on", 20):
                    sit = "comfort"
                    why.append(f"Burner running for {mins:.0f} min: kept in comfort until {g.get('min_on', 20)} min")
                elif sit == "comfort" and not ctx.get("burner_on") and mins is not None and mins < g.get("min_off", 20) \
                        and not ctx.get("cold_room") and last != "comfort":
                    sit = "reduced"
                    why.append(f"Burner stopped {mins:.0f} min ago: no new demand before {g.get('min_off', 20)} min")
    piloted = answers.get("piloted") or []
    held = [e for e in piloted if (ctx.get("manual_until") or {}).get(e, 0) > now]
    if held:
        why.append("Changed by hand, left alone: " + ", ".join(held))
    table = (answers.get("presets") or {}).get(sit) or {}
    return {"situation": sit, "presets": {e: table[e] for e in piloted if e in table and e not in held},
            "reasons": why, "held": held}


if __name__ == "__main__":
    g = guess_presets(
        [{"entity": "climate.rad", "presets": ["home", "away", "sleep", "vacation", "going_to_sleep", "none"]},
         {"entity": "climate.ok", "presets": ["comfort", "eco"]}],
        [{"entity": "select.eco", "options": ["off", "comfort", "intermediate", "ecological"]}])
    assert g == {"comfort": {"climate.rad": "home", "climate.ok": "comfort", "select.eco": "comfort"},
                 "reduced": {"climate.rad": "sleep", "climate.ok": "eco", "select.eco": "intermediate"},
                 "away": {"climate.rad": "away", "climate.ok": "eco", "select.eco": "ecological"},
                 "vacation": {"climate.rad": "vacation", "climate.ok": "eco", "select.eco": "ecological"}}, g

    ents = ["climate.rad", "climate.ok", "select.eco"]
    A = {"schedule": {"enabled": True, "weekday": ["05:30", "21:00"], "weekend": ["06:00", "22:00"]},
         "presets": g, "piloted": ents, "solar_first": True, "burner_guard": {"enabled": True, "min_on": 20, "min_off": 20}}
    NOW = 1_000_000.0
    C = {"local_hour": 12.0, "weekend": False, "alarm": None, "preheat_at": None, "burner_on": False,
         "burner_changed": None, "sunny_today": False, "collector": None, "manual_until": {}}
    d = lambda a=A, **kw: decide(NOW, a, {**C, **kw})  # noqa: E731

    r = d()
    assert r["situation"] == "comfort" and r["presets"] == g["comfort"] and r["held"] == [] and r["reasons"], r
    r = d(local_hour=23.0)
    assert r["situation"] == "reduced" and r["presets"] == g["reduced"], r
    # weekend hours: 05:45 is reduced on a weekend, comfort on a weekday; 21:30 the other way round
    assert d(local_hour=5.75, weekend=True)["situation"] == "reduced" and d(local_hour=5.75)["situation"] == "comfort"
    assert d(local_hour=21.5, weekend=True)["situation"] == "comfort" and d(local_hour=21.5)["situation"] == "reduced"
    # a preheat lead moves the comfort earlier
    assert d(local_hour=4.0)["situation"] == "reduced"
    r = d(local_hour=4.0, preheat_at=3.5)
    assert r["situation"] == "comfort" and "Preheat" in r["reasons"][0], r
    assert d(local_hour=3.0, preheat_at=3.5)["situation"] == "reduced"
    # the alarm wins
    r = d(alarm="armed_away")
    assert r["situation"] == "away" and r["presets"]["select.eco"] == "ecological", r
    r = d(alarm="armed_vacation", local_hour=3.0)
    assert r["situation"] == "vacation" and r["presets"]["climate.rad"] == "vacation", r
    assert d(alarm="disarmed")["situation"] == "comfort"
    # solar first: a sunny morning stays reduced until the collectors work, never in the afternoon or without the option
    r = d(local_hour=8.0, sunny_today=True, collector=20.0)
    assert r["situation"] == "reduced" and "Sunny" in r["reasons"][-1], r
    assert d(local_hour=8.0, sunny_today=True, collector=None)["situation"] == "reduced"
    assert d(local_hour=8.0, sunny_today=True, collector=70.0)["situation"] == "comfort"
    assert d(local_hour=8.0, sunny_today=False, collector=20.0)["situation"] == "comfort"
    assert d(local_hour=14.0, sunny_today=True, collector=20.0)["situation"] == "comfort"
    assert d(dict(A, solar_first=False), local_hour=8.0, sunny_today=True, collector=20.0)["situation"] == "comfort"
    # burner guard: running for 5 min when the range ends keeps comfort; for 30 min lets it go
    r = d(local_hour=21.2, burner_on=True, burner_changed=NOW - 5 * 60)
    assert r["situation"] == "comfort" and "Burner running" in r["reasons"][-1], r
    assert d(local_hour=21.2, burner_on=True, burner_changed=NOW - 30 * 60)["situation"] == "reduced"
    assert d(local_hour=21.2, burner_on=True, burner_changed=NOW - 5 * 60, last="comfort")["situation"] == "comfort"
    assert d(local_hour=3.0, burner_on=True, burner_changed=NOW - 5 * 60)["situation"] == "reduced"  # hot water at night
    assert d(local_hour=3.0, burner_on=True, burner_changed=NOW - 5 * 60, last="reduced")["situation"] == "reduced"
    # stopped 5 min ago: a new comfort demand waits, unless a room is cold, a comfort already in place, or guard off
    r = d(local_hour=6.0, burner_on=False, burner_changed=NOW - 5 * 60, last="reduced")
    assert r["situation"] == "reduced" and "stopped" in r["reasons"][-1], r
    assert d(local_hour=6.0, burner_on=False, burner_changed=NOW - 5 * 60, last="reduced", cold_room=True)["situation"] == "comfort"
    assert d(local_hour=6.0, burner_on=False, burner_changed=NOW - 5 * 60, last="comfort")["situation"] == "comfort"
    assert d(local_hour=6.0, burner_on=False, burner_changed=NOW - 25 * 60, last="reduced")["situation"] == "comfort"
    assert d(dict(A, burner_guard={"enabled": False}), local_hour=6.0, burner_on=False,
             burner_changed=NOW - 5 * 60, last="reduced")["situation"] == "comfort"
    # manual hold: only until its time, only for piloted entities
    r = d(manual_until={"climate.rad": NOW + 3600, "select.eco": NOW - 1, "sensor.x": NOW + 5})
    assert r["held"] == ["climate.rad"] and set(r["presets"]) == {"climate.ok", "select.eco"}, r
    assert d(dict(A, piloted=["climate.ok"]))["presets"] == {"climate.ok": "comfort"}
    assert d(dict(A, piloted=[]))["presets"] == {}
    print("ok")
