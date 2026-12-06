"""Read-only check of the model on a real Home Assistant: fits each room on the recorded days and prints the result.

Usage: python scripts/check_real.py path/to/.env [days]
The .env holds HASS_URL and HASS_TOKEN. Only reads (history over the websocket), never writes.
"""

import asyncio
import json
import math
import os
import sys
import time
from datetime import datetime

import websockets

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "custom_components", "house_inertia"))
import model as M  # noqa: E402

OUT, FLOW, CENTRAL = "sensor.okofen_aussentemperatur_ist", "sensor.okofen_hk_0_vorlauftemp_ist", "climate.okofen_circuit_de_chauffage_1"
STOVE, FLOOR, WEATHER = "number.okofen_circuit_de_chauffage_1_decalage_de_la_consigne_telecommande", "sensor.sejour_thermostat_puissance_3", "weather.forecast_home"
ZONES = {
    "Salon (sonde ÖkoFEN)": ("sensor.okofen_hk_0_raumtemp_ist", []),
    "Salon (Aqara)": ("sensor.salon_climate_sensor_salon_temperature", []),
    "Séjour": ("sensor.sejour_thermostat_temperature", ["binary_sensor.ajax_sejour_toilette_porte"]),
    "Suite parentale": ("sensor.suite_parentale_thermometre_parentale_temperature", []),
    "Bureau": ("sensor.bureau_sonde_temperature_temperature", ["binary_sensor.ajax_sejour_bureau_porte"]),
    "Chambre bas": ("sensor.chambre_bas_chambre_bas_temperature", []),
    "Chambre bleue (tête)": ("sensor.radiateur_temperature_7", []),
}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


async def history(env, ids, start, end):
    url = env["HASS_URL"].rstrip("/").replace("http", "ws", 1) + "/api/websocket"
    async with websockets.connect(url, max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": env["HASS_TOKEN"]}))
        await ws.recv()
        await ws.send(json.dumps({"id": 1, "type": "history/history_during_period", "start_time": datetime.fromtimestamp(start).astimezone().isoformat(),
                                  "end_time": datetime.fromtimestamp(end).astimezone().isoformat(), "entity_ids": ids,
                                  "minimal_response": False, "no_attributes": False, "significant_changes_only": False}))
        return json.loads(await ws.recv())["result"]


def changes(rows, value):
    out = []
    for r in rows:
        t = r.get("lu") or r.get("lc")
        out.append((t, value(r.get("s"), r.get("a") or {})))
    return out


def main():
    env = dict(line.strip().split("=", 1) for line in open(sys.argv[1]) if "=" in line)
    days = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    end = time.time() // 3600 * 3600
    start = end - days * 86400
    n = days * 24
    ids = [OUT, FLOW, CENTRAL, STOVE, FLOOR, WEATHER] + [z[0] for z in ZONES.values()] + [d for z in ZONES.values() for d in z[1]]
    h = asyncio.run(history(env, ids, start - 86400, end))
    s = lambda e, f=lambda v, a: num(v): M.means(changes(h.get(e, []), f), start, n)  # noqa: E731
    out, flow = s(OUT), s(FLOW)
    central = s(CENTRAL, lambda v, a: None if v in ("unavailable", "unknown") else float(a.get("hvac_action") == "heating"))
    probe = s("sensor.okofen_hk_0_raumtemp_ist")
    # the stove from the probe in its room: a fast rise the circuit does not explain, kept while it goes on rising
    stove = [0.0] * n
    for k in range(n - 1):
        if None in (probe[k], probe[k + 1], central[k]):
            continue
        rise = probe[k + 1] - probe[k]
        stove[k] = float(rise >= 0.8 and central[k] < 0.5 or k and stove[k - 1] and rise >= 0.2)
    floor = s(FLOOR, lambda v, a: None if num(v) is None else num(v) / 1000)
    cloud = s(WEATHER, lambda v, a: num(a.get("cloud_coverage")))
    lat, lon = float(os.environ.get("LAT", 47.2)), float(os.environ.get("LON", -1.55))
    ts = [start + k * 3600 for k in range(n)]
    sun = [sum(M.sun(t + m * 600, lat, lon, c) for m in range(6)) / 6 if c is not None else M.sun(t + 1800, lat, lon, 50) for t, c in zip(ts, cloud)]
    print(f"{days} days, stove hours {sum(1 for v in stove if v)}, central heating hours {sum(v or 0 for v in central):.0f}, floor kWh {sum(v or 0 for v in floor):.0f}")
    for name, (temp_id, doors) in ZONES.items():
        temp = s(temp_id)
        rad = [None if c is None or f is None or t is None else c * max(f - t, 0) for c, f, t in zip(central, flow, temp)]
        inputs = {"radiateurs": rad, "poêle": stove, "plancher": floor, "soleil": sun}
        for i, d in enumerate(doors):
            inputs[f"porte{i}"] = s(d, lambda v, a: None if v in ("unavailable", "unknown") else float(v == "on"))
        m = M.fit(temp, out, inputs, frozenset(k for k in inputs if k.startswith("porte")))
        if m["state"] != "ready":
            print(f"\n{name}: {m}")
            continue
        used = {k: v for k, v in inputs.items() if k in m["gains"]}
        bt = M.backtest(m, temp, out, used, list(range(0, n - 25, 6)))
        eff = ", ".join(f"{k} {g:+.2f} (t {m['t'][k]:+.0f})" for k, g in m["gains"].items())
        print(f"\n{name}: tau {m['tau']} h, {m['hours']} h, d0 {m['d0']:+.1f}, sigma {m['sigma']} K/h, erreur 6 h {bt[5]} / 12 h {bt[11]} / 24 h {bt[23]} K")
        print(f"  {eff}   | sans effet : {m['none']}")


if __name__ == "__main__":
    main()
