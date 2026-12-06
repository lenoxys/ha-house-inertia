"""The panel's payload (websocket house_inertia/zones), without Home Assistant: -24 h .. +48 h every 15 min.

Past from 15-min recorder means (index i = the 15 min ending at ts[i]), future from the hourly projection of model.py
(hour k is taken at its middle), interpolated; the projection starts from the last measured value. Events are points.
"""

from __future__ import annotations

import math

try:
    from . import model as M
except ImportError:  # run as a script for the self-check
    import model as M

STEP = 900
PAST, FUTURE = 96, 192  # steps before and after now
WORDS = {
    "fr": {"stove": "Poêle", "heat": "Chauffage central", "sun": "Grand soleil", "on": "marche", "off": "arrêt"},
    "en": {"stove": "Stove", "heat": "Central heating", "sun": "Strong sun", "on": "on", "off": "off"},
}


def _interp(points: list[tuple[float, float | None]], t: float) -> float | None:
    """Linear interpolation in sorted (t, value) points, None outside them or next to an unknown value."""
    for (ta, va), (tb, vb) in zip(points, points[1:]):
        if ta <= t <= tb:
            if va is None or vb is None:
                return None
            return va + (vb - va) * (t - ta) / (tb - ta) if tb > ta else va
    return None


def _edges(ts: list[float], values: list, thr: float, future_from: float, label, kind: str) -> list[dict]:
    """Point events where a series crosses thr (on: rises to it, off: falls under it)."""
    out, prev = [], None
    for t, v in zip(ts, values):
        if v is None:
            continue
        on = v >= thr
        if prev is not None and on != prev:
            out.append({"t": t, "type": kind, "on": on, "label": label(on) if callable(label) else label, "future": t > future_from})
        prev = on
    return out


def _r(v, nd=2):
    return None if v is None else round(v, nd)


def payload(cfg: dict, cols_q: dict, now: float, t0_h: float, cols_h: dict, reports: dict, proj: dict,
            lat: float, lon: float, lang: str = "en", labels: dict | None = None) -> dict:
    """cols_q: 15-min columns (model.columns(cfg)) of PAST + 1 steps, value i = the 15 min ending at ts[i]."""
    w, labels = WORDS["fr" if lang.startswith("fr") else "en"], labels or {}
    start = now - PAST * STEP
    n = PAST + FUTURE + 1
    ts = [start + i * STEP for i in range(n)]
    fut_ts = ts[PAST + 1:]
    n_h = len(next(iter(cols_h.values())))
    hour_mid = [t + M.H / 2 for t in proj["ts"]]  # the hourly projection, hour k at its middle

    def future(values: list | None) -> list:
        if not values:
            return [None] * FUTURE
        pts = list(zip(hour_mid, values))
        return [_interp(pts, min(t, hour_mid[-1])) if t >= hour_mid[0] else values[0] for t in fut_ts]

    def held(values: list | None) -> list:  # a step function per projected hour (setpoints)
        if not values:
            return [None] * FUTURE
        return [values[min(max(int((t - proj["ts"][0]) // M.H), 0), len(values) - 1)] for t in fut_ts]

    # stove: hourly detection (needs the hour-to-hour rise) mapped on the 15-min grid
    g_h = M.globals_(cols_h, cfg, t0_h, M.H, lat, lon)
    stove_h = g_h["stove"]
    stove_q = None
    if stove_h:
        # the current hour is not detected yet: it keeps the last detected one
        stove_q = [stove_h[min(k, n_h - 1)] if (k := int((t - STEP / 2 - t0_h) // M.H)) >= 0 else None for t in ts[:PAST + 1]]
    g = M.globals_(cols_q, cfg, ts[0] - STEP, STEP, lat, lon, stove_q)
    out = [_r(v, 1) for v in g["out"]] + [_r(v, 1) for v in future(proj["out"])]
    sun = [_r(v) for v in g["sun"]] + [_r(v) for v in future(proj["sun"])]

    events = _edges(ts, sun, 0.5, now, w["sun"], "sun")
    if stove_h:
        events += _edges([t0_h + k * M.H for k in range(n_h)][-24:], stove_h[-24:], 0.5, now, w["stove"], "stove")
        events += _edges(proj["ts"], proj["stove"] or [], 0.5, now, w["stove"], "stove")
    if g["central"]:
        heat = lambda on: f"{w['heat']} : {w['on' if on else 'off']}"  # noqa: E731
        events += _edges(ts[:PAST + 1] + proj["ts"], g["central"] + (proj["central"] or []), 0.5, now, heat, "heat")

    temps_q = {z["name"]: cols_q[f"num:{z['temp']}"] for z in cfg["zones"]}
    zones = []
    # reliable rooms first, the ones not reliable yet (quality C) last
    for zone in sorted(cfg["zones"], key=lambda zz: (reports.get(zz["name"]) or {}).get("quality") not in ("A", "B")):
        name, rep = zone["name"], reports.get(zone["name"]) or {}
        p = proj["zones"].get(name) or {}
        temp = temps_q[name]
        now_t = next((v for v in reversed(temp[-4:]) if v is not None), None)
        m = rep.get("model")
        teq_past = [None] * (PAST + 1)
        if m and rep.get("quality") != "C":
            z = M.zone_series(g, cols_q, zone, {nb: v for nb, v in temps_q.items() if nb != name})
            M._sun_shape(z, g, lon)
            teq_past = [M.equilibrium(m, z, i, t) if t is not None else None for i, t in enumerate(temp)]
        proj_f = [None] * FUTURE
        if p.get("temp") and now_t is not None:
            pts = [(now, now_t)] + [(t, v) for t, v in zip(hour_mid, p["temp"][1:]) if t > now]
            proj_f = [_interp(pts, min(t, pts[-1][0])) for t in fut_ts]
        unc = [None] * FUTURE
        if p.get("unc"):
            base = t0_h + n_h * M.H - M.H / 2  # the last measured hour, the projection's start
            pts = [(base, 0.0)] + [(base + (h + 1) * M.H, e) for h, e in enumerate(p["unc"])]
            unc = [_interp(pts, min(t, pts[-1][0])) for t in fut_ts]
        setp = cols_q.get(f"setpoint:{zone.get('setpoint')}") if zone.get("setpoint") else None
        set_all = (list(setp) if setp else [None] * (PAST + 1)) + held(p.get("set"))
        main = p.get("main")
        heat_past = [None] * (PAST + 1)
        if main == "central":
            heat_past = g["central"]
        elif main:
            col = cols_q.get(main) or [None] * (PAST + 1)
            top = M._p95(cols_h.get(main, [])) if main.startswith("kw:") else 1.0
            heat_past = [None if v is None else min(v / top, 1.0) if top else 0.0 for v in col]
        zev = []
        prev = None
        for t, v in zip(ts, set_all):
            if v is not None and prev is not None and abs(v - prev) >= 0.25:
                fmt = (lambda x: f"{x:g}".replace(".", ",")) if lang.startswith("fr") else (lambda x: f"{x:g}")
                zev.append({"t": t, "type": "setpoint", "on": v > prev, "label": f"{fmt(prev)} → {fmt(v)} °C", "future": t > now})
            prev = v if v is not None else prev
        for e, kind in zone.get("sources", {}).items():
            col = cols_q.get(f"{kind}:{e}") or []
            thr = 0.1 * M._p95(cols_h.get(f"{kind}:{e}", [])) if kind == "kw" else 0.5
            lab = labels.get(e, e)
            zev += _edges(ts[:len(col)], col, thr or 0.05, now, lambda on, lab=lab: f"{lab} : {w['on' if on else 'off']}", "heat")
        for e in zone.get("openings", []):
            col = cols_q.get(f"on:{e}") or []
            zev += _edges(ts[:len(col)], col, 0.5, now, labels.get(e, e), "open")
        fit = {k: rep.get(k) for k in ("state", "tau", "tau_fast", "hours", "needed", "err24", "quality", "held_out", "stove")}
        fit["effects"] = [{"label": e["label"], "kind": e["kind"], "k": e["k"]} for e in rep.get("effects", [])]
        fit["none"] = [{"label": e["label"], "kind": e["kind"]} for e in rep.get("none", [])]
        zones.append({
            "name": name, "ref": 19,
            "temp": [_r(v) for v in temp] + [None] * FUTURE,
            "proj": [None] * PAST + [_r(now_t)] + [_r(v) for v in proj_f],
            "unc": [None] * PAST + [0.0] + [_r(v) for v in unc],
            "teq": [_r(v) for v in teq_past] + ([_r(v) for v in future(p.get("teq"))] if rep.get("quality") != "C" else [None] * FUTURE),
            "set": [_r(v, 1) for v in set_all],
            "heat": [_r(v) for v in heat_past] + [_r(v) for v in future(p.get("heat"))],
            "fit": fit, "events": zev,
        })
    heat = proj.get("heat_kw")  # the house's stove and other unknown heat (kW), hourly: held over each hour
    heat_kw = [None] * n
    if heat:
        by = {int(t // M.H): v for t, v in zip(heat["ts"], heat["kw"])}
        heat_kw = [_r(by.get(int((t - STEP / 2) // M.H)), 1) for t in ts]
    return {"now": now, "start": start, "step": STEP, "n": n, "now_index": PAST, "out": out, "sun": sun,
            "events": events, "zones": zones, "heat_kw": heat_kw,
            # the circuit-heated house as a whole: energy balance over the fit window
            # (hidden while its time constant sits on the fit's bound: not identified yet)
            "house": {k: v for k, v in h.items() if k in ("ua", "c", "tau", "hours", "kwh", "zones", "kw", "loss_k_per_h_10k")}
            if (h := reports.get("_house")) and h.get("tau") and h["tau"] < 500 else None}


if __name__ == "__main__":
    import json

    # 20 days of a free-floating room plus a heated one, then the payload: shapes and a few values
    t0, n_h = 1_765_000_800.0, 20 * 24
    out_h = [5 + 4 * math.sin(2 * math.pi * (k % 24 - 9) / 24) for k in range(n_h)]
    temp, t = [], 19.0
    for k in range(n_h):
        t += (out_h[k] - t) / 40 + (0.6 if k % 24 in (18, 19) else 0) + 0.25
        temp.append(t)
    cols_h = {"num:sensor.out": out_h, "num:sensor.room": temp, "setpoint:climate.room": [19.0 if k % 24 < 12 else 20.0 for k in range(n_h)],
              "on:binary_sensor.door": [1.0 if k % 50 == 0 else 0.0 for k in range(n_h)]}
    cfg = {"outdoor": "sensor.out", "weather": None, "central": None, "stove": {"probe": "sensor.room"},
           "zones": [{"name": "Room", "temp": "sensor.room", "setpoint": "climate.room", "sources": {}, "openings": ["binary_sensor.door"]}]}
    reps = M.analyse(cols_h, cfg, t0, 47.2, -1.55)
    pr = M.project(cols_h, cfg, t0, reps, [], 47.2, -1.55, hour_of=lambda ts: int(ts // 3600) % 24)
    now = t0 + n_h * M.H + 600
    q = {k: [v[-1]] * (PAST + 1) for k, v in cols_h.items()}
    q["setpoint:climate.room"] = [19.0] * 50 + [20.5] * (PAST + 1 - 50)
    p = payload(cfg, q, now, t0, cols_h, reps, pr, 47.2, -1.55, "fr", {"binary_sensor.door": "Porte"})
    z = p["zones"][0]
    assert p["n"] == len(p["out"]) == len(p["sun"]) == len(z["temp"]) == len(z["proj"]) == len(z["teq"]) == len(z["set"]) == 289
    assert z["proj"][PAST] == z["temp"][PAST] and z["proj"][PAST + 1] is not None and z["temp"][PAST + 1] is None, z["proj"][PAST:PAST + 3]
    assert any(e["type"] == "setpoint" and e["label"] == "19 → 20,5 °C" and not e["future"] for e in z["events"]), z["events"]
    assert all(isinstance(e["t"], float) for e in p["events"] + z["events"])
    assert z["unc"][PAST] == 0 and None not in z["unc"][PAST:], z["unc"][PAST:PAST + 4]
    json.dumps(p)
    print("ok", z["fit"]["state"], z["fit"]["tau"], len(p["events"]), "global events,", len(z["events"]), "zone events")
