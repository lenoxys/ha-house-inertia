"""Read-only check on a real Home Assistant: discovery, fit of every zone, and a held-out projection.

Usage: uv run -q --with websockets python scripts/check_real.py path/to/.env [days] [held_out_days]
TEMP_<zone>=<entity> overrides a zone's thermometer. The .env holds HASS_URL and HASS_TOKEN. Only reads (registries, states, history over the websocket), never writes.
The held-out test fits on the days before the last held_out_days (default 2), projects them with the measured
outdoor temperature as the forecast, and counts how often the measure stays in the +-1 sigma band.
"""

import asyncio
import json
import os
import sys
import time
from datetime import datetime

import websockets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "custom_components", "house_inertia"))
import discover as D  # noqa: E402
import model as M  # noqa: E402

LAT = LON = None  # from the Home Assistant configuration


def value(kind, s, a):
    """As data._value (kept in step by hand: data.py needs Home Assistant)."""
    if s in (None, "unknown", "unavailable"):
        return None
    try:
        return {"num": lambda: float(s), "kw": lambda: float(s) / (1000 if a.get("unit_of_measurement") in ("W", "VA") else 1),
                "heating": lambda: float(a.get("hvac_action") == "heating"), "on": lambda: float(s == "on"),
                "cloud": lambda: float(a["cloud_coverage"]), "setpoint": lambda: float(a["temperature"])}[kind]()
    except (KeyError, TypeError, ValueError):
        return None


class HA:
    def __init__(self, env):
        self.env, self.id = env, 0

    async def __aenter__(self):
        url = self.env["HASS_URL"].rstrip("/").replace("http", "ws", 1) + "/api/websocket"
        self.ws = await websockets.connect(url, max_size=None)
        await self.ws.recv()
        await self.ws.send(json.dumps({"type": "auth", "access_token": self.env["HASS_TOKEN"]}))
        await self.ws.recv()
        return self

    async def __aexit__(self, *a):
        await self.ws.close()

    async def call(self, msg):
        self.id += 1
        await self.ws.send(json.dumps({"id": self.id, **msg}))
        while True:
            r = json.loads(await self.ws.recv())
            if r.get("id") == self.id:
                return r["result"]

    async def series(self, keys, t0, n):
        if not keys:
            return {}
        ids = sorted({k.split(":", 1)[1] for k in keys})
        h = await self.call({"type": "history/history_during_period", "start_time": datetime.fromtimestamp(t0).astimezone().isoformat(),
                             "end_time": datetime.fromtimestamp(t0 + n * 3600).astimezone().isoformat(), "entity_ids": ids,
                             "minimal_response": False, "no_attributes": False, "significant_changes_only": False})
        out = {}
        for k in keys:
            kind, e = k.split(":", 1)
            out[k] = M.means([(r.get("lu") or r.get("lc"), value(kind, r.get("s"), r.get("a") or {})) for r in h.get(e, [])], t0, n)
        return out


def fmt(rep):
    if rep["tau"] is None:
        return f"{rep['state']} ({rep['hours']}/{rep['needed']} h)"
    e = rep["err"]
    eff = ", ".join(f"{x['label']} {x['k']:+.2f} K/h" + (f" (t {x['t']:+.0f})" if x["t"] is not None else "")
                    + (f" {x['kw']} kW" if x.get("kw") is not None else "") for x in rep["effects"])
    return (f"{rep['state']} {rep.get('kind')} tau {rep['tau']} h (fast {rep['tau_fast']}, rel SE {rep['tau_rel_se']}) {rep['hours']} h, "
            f"err24 arx {rep.get('err24_arx')} grey {rep.get('err24_grey')}, ua {rep.get('ua')} W/K, quality {rep['quality']}, "
            f"stove {rep['stove']}, err 1/6/24/48 h {e[0]}/{e[5]}/{e[23]}/{e[47]} K{' held-out' if rep['held_out'] else ' in-sample'}\n"
            f"    {eff}\n    no effect: {', '.join(x['label'] for x in rep['none']) or '-'}")


async def main():
    env = dict(line.strip().split("=", 1) for line in open(sys.argv[1]) if "=" in line)
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    held = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    end = time.time() // 3600 * 3600
    t0, n = end - days * 86400, days * 24
    async with HA(env) as ha:
        global LAT, LON
        conf = await ha.call({"type": "get_config"})
        LAT, LON = conf["latitude"], conf["longitude"]
        regs = [await ha.call({"type": t}) for t in ("config/area_registry/list", "config/device_registry/list", "config/entity_registry/list", "get_states")]
        cfg, questions = D.discover(*regs)
        probe = (cfg.get("central") or {}).get("probe")
        cols = await ha.series(M.columns(cfg) | ({f"num:{probe}"} if probe else set()), t0, n)
        info = D.finish(cfg, cols.get(f"num:{probe}"), {z["name"]: cols[f"num:{z['temp']}"] for z in cfg["zones"]})
        for z in cfg["zones"]:  # TEMP_<zone name>=<entity> overrides a thermometer, to compare
            z["temp"] = os.environ.get(f"TEMP_{z['name']}", z["temp"])
        cols |= await ha.series(M.columns(cfg) - cols.keys(), t0, n)
    labels = {s["entity_id"]: s["attributes"].get("friendly_name", s["entity_id"]) for s in regs[3]}
    labels |= {"central": "Radiateurs (central)", "stove": "Poêle", "sun": "Soleil"}
    print(f"{days} days. outdoor {cfg['outdoor']}, weather {cfg['weather']}, central {cfg['central']}, stove {cfg['stove']}")
    print(f"probe -> {info['zone']} {({k: round(v, 2) for k, v in info['devs'].items()})}; questions {questions}")
    g = M.globals_(cols, cfg, t0, M.H, LAT, LON)
    print(f"stove hours detected {sum(g['stove'] or [])}, central heating hours {sum(v or 0 for v in g['central'] or []):.0f}")
    started = time.time()
    reports = M.analyse(cols, cfg, t0, LAT, LON, labels)
    print(f"analyse {time.time() - started:.0f} s")
    for z in cfg["zones"]:
        print(f"\n{z['name']} ({z['temp']}, sources {list(z['sources'])}): {fmt(reports[z['name']])}")
    house = reports.get("_house")
    if house:
        print("\nhouse", json.dumps({k: v for k, v in house.items() if k != "model"}))
        heat = M.house_heat(g, cols, cfg, house["model"], 14 * 24)
        for d in range(14):  # the evenings: stove (unknown heat) kW per hour 16 h - 1 h
            day = t0 + (n // 24 - 14 + d) * 86400
            hrs = [(time.localtime(day + h * 3600).tm_hour, heat[d * 24 + h]) for h in range(24)]
            ev = [f"{hh}h {v:.1f}" for hh, v in hrs if v is not None and (hh >= 16 or hh <= 1)]
            print(" ", time.strftime("%a %d %b", time.localtime(day)), " ".join(ev))

    # held-out: fit before the last `held` days, project them with the measured outdoor and clouds as the forecast
    cut = n - held * 24
    train = {k: v[:cut] for k, v in cols.items()}
    reps = M.analyse(train, cfg, t0, LAT, LON, labels)
    fc = [{"t": t0 + k * 3600, "out": cols[M._outdoor_key(cfg)][k], "cloud": (cols.get(f"cloud:{cfg['weather']}") or [None] * n)[k]} for k in range(cut, n)]
    pr = M.project(train, cfg, t0, reps, fc, LAT, LON, steps=min(M.HORIZON, n - cut))
    print(f"\nheld-out {held} days (fit on {days - held} days, projected with measured outdoor):")
    for name, p in pr["zones"].items():
        meas = cols[f"num:{next(z['temp'] for z in cfg['zones'] if z['name'] == name)}"][cut:]
        pairs = [(a, b, u) for a, b, u in zip(p["temp"][1:], meas, p["unc"]) if b is not None and u]
        if not pairs:
            continue
        inside = sum(1 for a, b, u in pairs if abs(a - b) <= u) / len(pairs)
        rmse = (sum((a - b) ** 2 for a, b, _ in pairs) / len(pairs)) ** 0.5
        sd = (reps[name].get("model") or {}).get("sd")
        band2 = f", in model band {sum(1 for (a, b, _), s in zip(pairs, sd) if abs(a - b) <= s) / len(pairs):.0%}" if sd else ""
        print(f"  {name}: {reps[name].get('kind')} rmse {rmse:.2f} K over {len(pairs)} h, in band {inside:.0%}{band2}, thermostat on {p['main']}")

    # the house what-if on the held-out hours with the circuit as it really ran: free-run error of the house model
    hm = (reps.get("_house") or {}).get("model")
    if hm:
        gt, gall = M.globals_(train, cfg, t0, M.H, LAT, LON), M.globals_(cols, cfg, t0, M.H, LAT, LON)
        z, x0 = M._house_start(gt, train, cfg, hm)
        meas = M.house_series(gall, cols, cfg)["temp"][cut:]
        hot = [f for f, fr in zip(gt["flow"][-168:], gt["central"][-168:]) if f is not None and fr and fr > 0.5]
        fut = {"ts": pr["ts"], "out": [v if v is not None else 5.0 for v in cols[M._outdoor_key(cfg)][cut:]], "sun": gall["sun"][cut:],
               "flow": sorted(hot)[len(hot) // 2] if hot else 35.0,
               "habit": {nm: [(gall["grid"][cut + j] or 0.0) if nm == "grid" else 0.0 for j in range(n - cut)]
                         for nm in hm["names"] if nm not in ("central", "sun")}}
        temps, _ = M.house_whatif(z, x0, hm, fut, [v or 0.0 for v in gall["central"][cut:]], 99.0)
        pairs = [(a, b) for a, b in zip(temps, meas) if b is not None]
        err = [abs(a - b) for a, b in pairs]
        print(f"  house what-if with the real circuit: mean abs error {sum(err) / len(err):.2f} K, at 12/24/48 h "
              f"{err[11]:.2f}/{err[23]:.2f}/{err[-1]:.2f} K")
    adv = M.advice(cols, cfg, t0, reports, M.project(cols, cfg, t0, reports, [], LAT, LON), LAT, LON,
                   lambda t: time.localtime(t).tm_hour, 7.5, 17.0)
    hm_ = lambda t: time.strftime("%a %H:%M", time.localtime(t)) if t else "-"  # noqa: E731
    print(f"\nadvice: target {adv.get('target')} at {hm_(adv.get('wake'))}, restart {hm_(adv.get('restart'))} "
          f"(without the stove {hm_(adv.get('restart_nostove'))}), wake temp {adv.get('wake_temp')}, holds until "
          f"{hm_(adv.get('holds_until'))}, stove saves {adv.get('stove_kwh')} kWh")
    for name, a in adv["zones"].items():
        print(f"  {name}: min {a.get('min')} at {hm_(a.get('at'))}, cold {a.get('cold')}, back in {a.get('back_h')} h, tau {a['tau']}"
              + (f", preheat {hm_(a['preheat'])} ({a['lead_h']} h) for {a['comfort']} at {hm_(a['start'])}" if a.get("preheat") else ""))
    print("buffer", cfg.get("buffer"), "grid", cfg.get("grid"), "schedules", {z["name"]: z.get("schedule") for z in cfg["zones"] if z.get("schedule")})


if __name__ == "__main__":
    asyncio.run(main())
