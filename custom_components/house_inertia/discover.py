"""Find zones, thermometers and heat sources in Home Assistant's registries.

Pure Python (no HA import) so it can be tested on dumps. Inputs are plain lists of dicts shaped like the websocket
results of config/area_registry/list, config/device_registry/list, config/entity_registry/list and get_states.
"""

from __future__ import annotations

import re
import unicodedata


def _norm(*parts: str | None) -> str:
    """Lower-case, accent-free words joined by single spaces (for token matching)."""
    s = unicodedata.normalize("NFKD", " ".join(p for p in parts if p).lower())
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c))).split())


def _has(text: str, words: str) -> bool:
    return any(w in text.split() for w in words.split())


OUTSIDE_AREA = "jardin garden piscine pool exterieur outdoor terrasse"
TECHNICAL = ("boiler chaudiere buffer ballon tank flow depart vorlauf ruecklauf retour solar solaire collecteur "
             "water eau cpu battery batterie spa ups soil")
SIDE = "wc toilette toilettes toilet"          # a toilet probe is not the room's temperature
OUTDOOR_SENSOR = "outdoor exterieur exterieure aussen aussentemperatur outside"
STOVE = "poele stove cheminee fireplace insert"
OPENING = {"door", "window", "opening", "garage_door"}
HEATER = "chauffage heater radiateur"
BUFFER = "tampon buffer puffer pufferspeicher accumulateur accumulator"  # a buffer tank's device
SOLAR = "solaire solar"                                                  # a solar circuit's device
TANK = "ballon speicher tank storage"                                    # its probe in the tank
COLLECTOR = "capteurs capteur collector kollektor kollektortemp"
PUMP = "pompe pump pumpe"
BURNER = "bruleur burner brenner"
CASCADE = "cascade kaskade"
SETPOINT_WORDS = "consigne soll setpoint target"
GRID = "grid reseau linky papp tic ticmeter import maison house total apparente apparent"


def _num(state: dict | None) -> float | None:
    try:
        return float(state["state"])
    except (TypeError, ValueError, KeyError):
        return None


def discover(areas: list[dict], devices: list[dict], entities: list[dict], states: list[dict]) -> tuple[dict, list[dict]]:
    """Return (cfg, questions). cfg["central"] carries a temporary "probe" key, see finish()."""
    dev = {d["id"]: d for d in devices}
    st = {s["entity_id"]: s for s in states}
    ents = [e for e in entities if not e.get("disabled_by") and not e.get("hidden_by")]

    def area_of(e: dict) -> str | None:
        return e.get("area_id") or (dev.get(e.get("device_id")) or {}).get("area_id")

    def words(e: dict) -> str:
        d = dev.get(e.get("device_id")) or {}
        return _norm(e["entity_id"], e.get("name") or e.get("original_name"), d.get("name_by_user") or d.get("name"))

    def dclass(e: dict) -> str | None:
        return (st.get(e["entity_id"], {}).get("attributes", {}).get("device_class")
                or e.get("device_class") or e.get("original_device_class"))

    def attrs(e: dict) -> dict:
        return st.get(e["entity_id"], {}).get("attributes", {})

    def dom(e: dict) -> str:
        return e["entity_id"].split(".")[0]

    def is_trv(e: dict) -> bool:
        d = dev.get(e.get("device_id")) or {}
        return bool(re.search(r"radiateur|radiator|trv", _norm(e["entity_id"], d.get("model"), d.get("name"))))

    def temp_sensor(e: dict) -> bool:
        return (dom(e) == "sensor" and dclass(e) == "temperature" and attrs(e).get("unit_of_measurement") == "°C"
                and _num(st.get(e["entity_id"])) is not None)

    # ---- zones: areas with a usable thermometer or a climate
    zones, questions = [], []
    for a in sorted(areas, key=lambda a: a["name"]):
        if _has(_norm(a["area_id"], a["name"]), OUTSIDE_AREA):
            continue
        mine = [e for e in ents if area_of(e) == a["area_id"]]
        temps = [e for e in mine if temp_sensor(e) and not _has(words(e), TECHNICAL + " " + OUTDOOR_SENSOR)]
        climates = [e for e in mine if dom(e) == "climate" and not _has(words(e), SIDE)]
        if not temps and not climates:
            continue

        def score(e: dict) -> int:
            w, s = words(e), 0
            if re.fullmatch(r"-?\d+\.\d*[1-9]\d*", st[e["entity_id"]]["state"]):
                s += 3                                    # decimals (Ajax reports whole degrees)
            if is_trv(e):
                s -= 2                                    # sits on the hot radiator
            if _has(w, "sonde thermometre thermometer") or "climate sensor" in w:
                s += 2
            if _has(w, SIDE):
                s -= 3
            return s

        ranked = sorted(temps, key=lambda e: (-score(e), e["entity_id"]))
        name = a["name"]
        if len(ranked) > 1:  # the user may pick another thermometer, the best one preselected
            questions.append({"key": f"temp:{name}", "options": [e["entity_id"] for e in ranked], "default": ranked[0]["entity_id"]})
        sources: dict[str, str] = {}
        for c in climates:
            power = [p for p in mine if dom(p) == "sensor" and p.get("device_id") == c.get("device_id") and c.get("device_id")
                     and dclass(p) == "power" and attrs(p).get("unit_of_measurement") in ("W", "kW")]
            if power:
                sources[power[0]["entity_id"]] = "kw"
            else:
                sources[c["entity_id"]] = "heating"
        for s in mine:
            if dom(s) == "switch" and _has(words(s), HEATER) and not _has(words(s), "securite enfant child lock verrou"):
                sources[s["entity_id"]] = "on"
        zones.append({
            "name": name, "area": a["area_id"],
            "temp": ranked[0]["entity_id"] if ranked else None,
            "setpoint": climates[0]["entity_id"] if climates else None,
            "sources": sources,
            "openings": [e["entity_id"] for e in mine if dom(e) == "binary_sensor" and dclass(e) in OPENING
                         and not _has(words(e), SIDE)],
            # a schedule helper of the room (in its area, or named after it): its on hours are the comfort blocks
            "schedule": next((e["entity_id"] for e in ents if dom(e) == "schedule" and (
                area_of(e) == a["area_id"] or _norm(a["name"]) in words(e))), None),
        })
    zones = [z for z in zones if z["temp"]]

    # ---- central circuit: area-less climate whose device has a flow temperature sensor
    central = None
    for c in ents:
        if dom(c) != "climate" or area_of(c) or not c.get("device_id"):
            continue
        same = [e for e in ents if e.get("device_id") == c["device_id"] and temp_sensor(e)]
        flow = [e for e in same if re.search(r"vorlauf|depart|flow", words(e)) and not _has(words(e), "soll setpoint target")]
        if flow:
            probe = [e for e in same if re.search(r"raumtemp|room", words(e)) and not _has(words(e), "soll setpoint target")]
            central = {"climate": c["entity_id"], "flow": flow[0]["entity_id"], "zone": None,
                       "probe": probe[0]["entity_id"] if probe else None}
            break

    # ---- outdoor sensor, weather, stove entity
    outs = sorted((e for e in ents if temp_sensor(e) and _has(words(e), OUTDOOR_SENSOR)),
                  key=lambda e: (bool(area_of(e)), e["entity_id"]))  # ponytail: first, not oldest history
    wx = sorted((e for e in ents if dom(e) == "weather" and int(attrs(e).get("supported_features", 0)) & 2
                 and attrs(e).get("cloud_coverage") is not None),
                key=lambda e: (-int(attrs(e)["supported_features"]), e["entity_id"]))
    stoves = [e["entity_id"] for e in ents if dom(e) in ("input_boolean", "switch", "binary_sensor", "sensor")
              and _has(words(e), STOVE) and st.get(e["entity_id"], {}).get("state") in ("on", "off")]
    if stoves:
        questions.append({"key": "stove", "options": ["detection", *stoves], "default": "detection"})

    # ---- energy: a buffer tank (its device's probes), the burner that charges it, a solar circuit, the grid meter.
    # Matched on device and entity names in several languages, not on one brand's entity ids.
    def device_ents(words_: str) -> list[list[dict]]:
        ds = sorted({e.get("device_id") for e in ents if e.get("device_id") and _has(_norm(
            (dev.get(e["device_id"]) or {}).get("name_by_user") or (dev.get(e["device_id"]) or {}).get("name")), words_)})
        return [[e for e in ents if e.get("device_id") == d] for d in ds]

    def measured(es: list[dict], words_: str | None = None) -> list[str]:
        return [e["entity_id"] for e in es if temp_sensor(e) and not _has(words(e), SETPOINT_WORDS)
                and (words_ is None or _has(words(e), words_))]

    tanks = [measured(es) for es in device_ents(BUFFER)]
    probes = next((p for p in tanks if len(p) >= 2), [])
    solar = next(iter(device_ents(SOLAR)), [])  # ponytail: the first solar circuit is the one charging the buffer
    bottom = next(iter(measured(solar, TANK)), None)
    pump = next((e["entity_id"] for e in solar if dom(e) == "sensor" and _has(words(e), PUMP)
                 and _num(st.get(e["entity_id"])) is not None), None)
    collector = next(iter(measured(solar, COLLECTOR)), None)
    burner = next((e["entity_id"] for e in ents if dom(e) == "binary_sensor" and _has(words(e), BURNER)
                   and not _has(words(e), CASCADE)), None)
    buffer = {"burner": burner, "kw": 25.0, "litres": 1000.0, "probes": probes + ([bottom] if bottom else []),
              "bottom": bottom, "pump": pump, "collector": collector} if burner and len(probes) >= 2 else None
    grids = sorted((e for e in ents if dom(e) == "sensor" and not area_of(e) and _has(words(e), GRID)
                    and (dclass(e) in ("power", "apparent_power") or attrs(e).get("unit_of_measurement") in ("W", "kW", "VA"))
                    and _num(st.get(e["entity_id"])) is not None),
                   key=lambda e: -_num(st[e["entity_id"]]) * (1000 if attrs(e).get("unit_of_measurement") == "kW" else 1))
    grid = grids[0]["entity_id"] if grids else None
    if len(grids) > 1:
        questions.append({"key": "grid", "options": [e["entity_id"] for e in grids], "default": grid})

    cfg = {"outdoor": outs[0]["entity_id"] if outs else None, "weather": wx[0]["entity_id"] if wx else None,
           "central": central, "stove": None, "zones": zones, "buffer": buffer, "grid": grid}
    return cfg, questions


def apply_answers(cfg: dict, answers: dict) -> dict:
    """Apply the answers {question key: value} to cfg (keys as in the questions)."""
    for k, v in answers.items():
        if k.startswith("temp:"):
            for z in cfg["zones"]:
                if z["name"] == k[5:]:
                    z["temp"] = v
        elif k == "grid":
            cfg["grid"] = v
        elif k == "stove" and v != "detection":
            cfg["stove"] = {"entity": v}
    return cfg


def _hp(s: list, w: int = 12) -> list:
    """Series minus its centred moving mean (+-w h): keeps the spikes (stove), drops the slow trend."""
    out = []
    for i, v in enumerate(s):
        near = [x for x in s[max(0, i - w): i + w + 1] if x is not None]
        out.append(None if v is None else v - sum(near) / len(near))
    return out


def _corr(a: list, b: list) -> float:
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    if len(pairs) < 24:
        return -1.0
    n = len(pairs)
    ma, mb = sum(p[0] for p in pairs) / n, sum(p[1] for p in pairs) / n
    sa = sum((p[0] - ma) ** 2 for p in pairs)
    sb = sum((p[1] - mb) ** 2 for p in pairs)
    return sum((p[0] - ma) * (p[1] - mb) for p in pairs) / (sa * sb) ** 0.5 if sa and sb else -1.0


def closest_zone(probe: list, zones: dict[str, list], max_lag: int = 6) -> tuple[str | None, dict[str, float]]:
    """The zone whose thermometer follows the probe best, and each zone's correlation.

    Hourly series, trend removed, correlation of the changes. The zone may trail the probe by up to max_lag hours:
    battery sensors report late (the real Salon sensor trails the ÖkoFEN probe by ~5 h) and a level difference
    alone cannot tell the rooms apart.
    """
    p = _hp(probe)
    scores = {n: max(_corr(p[: len(p) - lag], _hp(s)[lag:]) for lag in range(max_lag + 1)) for n, s in zones.items()}
    best = max(scores, key=scores.get) if scores else None
    return (best if best and scores[best] > 0.3 else None), scores


def _responsive(series: dict[str, list]) -> str | None:
    """Series whose hour-to-hour changes are the largest (a stove shows up there)."""
    def spread(s: list) -> float:
        d = [abs(b - a) for a, b in zip(s, s[1:]) if a is not None and b is not None]
        return sum(d) / len(d) if d else 0.0
    return max(series, key=lambda n: spread(series[n])) if series else None


def finish(cfg: dict, probe_series: list | None, zone_series: dict[str, list]) -> dict:
    """Use the history: give the ÖkoFEN-like room probe to its closest zone and default the stove signal.

    zone_series: zone name -> hourly series of its thermometer. Returns {"zone", "devs", "stove_probe"} for the report.
    """
    central = cfg["central"]
    probe = central.pop("probe", None) if central else None
    # a thermometer that does not read like a heated room (garage by the boiler, a sensor on a pipe) is left out
    dropped = {}
    for z in list(cfg["zones"]):
        vals = sorted(v for v in zone_series.get(z["name"], []) if v is not None)
        if vals and not 5 <= vals[len(vals) // 2] <= 28:
            dropped[z["name"]] = round(vals[len(vals) // 2], 1)
            cfg["zones"].remove(z)
            zone_series = {k: v for k, v in zone_series.items() if k != z["name"]}
    zone, devs = closest_zone(probe_series, zone_series) if probe and probe_series else (None, {})
    questions = []
    if zone:
        z = next(z for z in cfg["zones"] if z["name"] == zone)
        central["zone"] = zone
        z["setpoint"] = z["setpoint"] or central["climate"]
        # the probe replaces a whole-degree thermometer; a decimal one stays (on real data the ÖkoFEN probe, by the
        # stove, fits worse: 24 h error 1.0 K vs 0.4 K), the probe offered as the other choice
        if z["temp"] != probe:
            keep = zone_series_has_decimals(zone_series[zone])
            questions.append({"key": f"temp:{zone}", "options": [z["temp"], probe] if keep else [probe, z["temp"]],
                              "default": z["temp"] if keep else probe})
            z["temp"] = z["temp"] if keep else probe
    if cfg["stove"] is None:
        sp = probe if probe else None
        if not sp:
            best = _responsive(zone_series)
            sp = next((z["temp"] for z in cfg["zones"] if z["name"] == best), None)
        cfg["stove"] = {"probe": sp} if sp else None
    return {"zone": zone, "devs": devs, "stove_probe": cfg["stove"] and cfg["stove"].get("probe"), "dropped": dropped,
            "questions": questions}


def zone_series_has_decimals(s: list) -> bool:
    return any(v is not None and abs(v - round(v)) > 0.05 for v in s)


if __name__ == "__main__":
    A = [{"area_id": a, "name": n} for a, n in (("salon", "Salon"), ("bureau", "Bureau"), ("jardin", "Jardin"), ("cave", "Cave"))]
    D = [{"id": "trv", "area_id": "salon", "name": "Radiator Thermostat", "model": "Radiator W600"},
         {"id": "ajx", "area_id": "salon", "name": "Ajax Salon"},
         {"id": "cs", "area_id": "bureau", "name": "Climate Sensor"},
         {"id": "aj2", "area_id": "bureau", "name": "Ajax Bureau A"}, {"id": "aj3", "area_id": "bureau", "name": "Ajax Bureau B"},
         {"id": "okf", "area_id": None, "name": "OkoFEN"}, {"id": "fl", "area_id": "bureau", "name": "Floor"},
         {"id": "buf", "area_id": None, "name": "Buffer tank"}, {"id": "boil", "area_id": None, "name": "Boiler"},
         {"id": "sol", "area_id": None, "name": "Solar circuit"}, {"id": "meter", "area_id": None, "name": "House meter"}]

    def E(eid, dev=None, area=None, dc=None):
        return {"entity_id": eid, "device_id": dev, "area_id": area, "original_device_class": dc,
                "name": None, "original_name": None, "disabled_by": None, "hidden_by": None}

    def S(eid, state, **a):
        return {"entity_id": eid, "state": state, "attributes": a}
    T = {"device_class": "temperature", "unit_of_measurement": "°C"}
    ents = [E("sensor.salon_trv_temperature", "trv", dc="temperature"), E("climate.salon_trv", "trv"),
            E("sensor.salon_ajax_temperature", "ajx", dc="temperature"),
            E("sensor.bureau_sonde_temperature", "cs", dc="temperature"),
            E("sensor.bureau_a_temperature", "aj2", dc="temperature"), E("sensor.bureau_b_temperature", "aj3", dc="temperature"),
            E("sensor.bureau_floor_temperature", "fl", dc="temperature"), E("sensor.bureau_floor_power", "fl", dc="power"),
            E("climate.bureau_floor", "fl"), E("binary_sensor.bureau_window", None, "bureau", "window"),
            E("sensor.jardin_temperature", None, "jardin", "temperature"),
            E("sensor.okofen_aussentemperatur_ist", "okf", dc="temperature"), E("climate.okofen_hk1", "okf"),
            E("sensor.okofen_vorlauftemp_ist", "okf", dc="temperature"), E("sensor.okofen_raumtemp_ist", "okf", dc="temperature"),
            E("weather.home"), E("input_boolean.poele_prevu"),
            E("sensor.tank_top", "buf", dc="temperature"), E("sensor.tank_bottom", "buf", dc="temperature"),
            E("sensor.tank_top_target", "buf", dc="temperature"), E("binary_sensor.boiler_burner", "boil"),
            E("sensor.solar_tank", "sol", dc="temperature"), E("sensor.solar_collector", "sol", dc="temperature"),
            E("sensor.solar_pump", "sol"), E("sensor.grid_power", "meter", dc="power"), E("schedule.bureau_confort")]
    sts = [S("sensor.salon_trv_temperature", "21.5", **T), S("climate.salon_trv", "heat"),
           S("sensor.salon_ajax_temperature", "19", **T), S("sensor.bureau_sonde_temperature", "18.47", **T),
           S("sensor.bureau_a_temperature", "17.5", **T), S("sensor.bureau_b_temperature", "17.5", **T),
           S("sensor.bureau_floor_temperature", "17.5", **T), S("sensor.bureau_floor_power", "1200", device_class="power", unit_of_measurement="W"),
           S("climate.bureau_floor", "heat"), S("binary_sensor.bureau_window", "off", device_class="window"),
           S("sensor.jardin_temperature", "5.5", **T), S("sensor.okofen_aussentemperatur_ist", "3.6", **T),
           S("climate.okofen_hk1", "heat"), S("sensor.okofen_vorlauftemp_ist", "45.2", **T),
           S("sensor.okofen_raumtemp_ist", "20.4", **T), S("weather.home", "cloudy", supported_features=3, cloud_coverage=50),
           S("input_boolean.poele_prevu", "off"), S("sensor.tank_top", "62.0", **T), S("sensor.tank_bottom", "41.5", **T),
           S("sensor.tank_top_target", "65", **T), S("binary_sensor.boiler_burner", "off"), S("sensor.solar_tank", "40.1", **T),
           S("sensor.solar_collector", "12.3", **T), S("sensor.solar_pump", "0"),
           S("sensor.grid_power", "1460", device_class="power", unit_of_measurement="W")]
    cfg, q = discover(A, D, ents, sts)
    z = {z["name"]: z for z in cfg["zones"]}
    assert set(z) == {"Salon", "Bureau"}, z                                    # garden and empty area dropped
    assert z["Salon"]["temp"] == "sensor.salon_trv_temperature"                # decimal 21.5 (+3-2) beats Ajax whole degrees (0)
    assert z["Bureau"]["temp"] == "sensor.bureau_sonde_temperature"            # decimals + "sonde"
    assert z["Bureau"]["sources"] == {"sensor.bureau_floor_power": "kw"} and z["Salon"]["sources"] == {"climate.salon_trv": "heating"}
    assert z["Bureau"]["openings"] == ["binary_sensor.bureau_window"]
    assert cfg["central"] == {"climate": "climate.okofen_hk1", "flow": "sensor.okofen_vorlauftemp_ist", "zone": None,
                              "probe": "sensor.okofen_raumtemp_ist"}
    assert cfg["outdoor"] == "sensor.okofen_aussentemperatur_ist" and cfg["weather"] == "weather.home"
    assert cfg["buffer"] == {"burner": "binary_sensor.boiler_burner", "kw": 25.0, "litres": 1000.0, "bottom": "sensor.solar_tank",
                             "probes": ["sensor.tank_top", "sensor.tank_bottom", "sensor.solar_tank"],
                             "pump": "sensor.solar_pump", "collector": "sensor.solar_collector"}, cfg["buffer"]
    assert cfg["grid"] == "sensor.grid_power", cfg["grid"]
    assert z["Bureau"]["schedule"] == "schedule.bureau_confort" and z["Salon"]["schedule"] is None
    assert {x["key"] for x in q} >= {"stove"} and all(x["default"] == z[x["key"][5:]]["temp"] for x in q if x["key"] != "stove"), q
    # a tie between two good thermometers asks
    ents2 = [e for e in ents if e["entity_id"] != "sensor.bureau_sonde_temperature"]
    _, q2 = discover(A, D, ents2, sts)
    assert any(x["key"] == "temp:Bureau" and len(x["options"]) >= 2 for x in q2), q2
    # closest zone and finish()
    import math
    probe = [20 + (4 if i % 17 < 3 else 0) + math.sin(i / 9) for i in range(96)]
    series = {"Salon": [None] * 2 + [p + 1.5 for p in probe[:-2]], "Bureau": [18 + math.cos(i / 3) for i in range(96)]}
    assert closest_zone(probe, series)[0] == "Salon"
    info = finish(cfg, probe, series)
    assert cfg["central"]["zone"] == "Salon" and "probe" not in cfg["central"] and cfg["stove"] == {"probe": "sensor.okofen_raumtemp_ist"}
    assert z["Salon"]["setpoint"] == "climate.salon_trv"
    assert info["questions"][0]["key"] == "temp:Salon" and info["questions"][0]["default"] == z["Salon"]["temp"]
    assert "sensor.okofen_raumtemp_ist" in info["questions"][0]["options"]
    junk = {"zones": [{"name": "Garage", "temp": "g", "setpoint": None}], "central": None, "stove": {"entity": "x"}}
    assert finish(junk, None, {"Garage": [35.0] * 48})["dropped"] == {"Garage": 35.0} and junk["zones"] == []
    print("discover self-check ok")
