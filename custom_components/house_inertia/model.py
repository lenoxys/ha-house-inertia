"""The thermal model of a room, without Home Assistant.

Second-order linear model (ARX(2), IEA EBC Annex 58 ST3b section 4.2), one step = 1 h, inputs held over the hour:
    T[k+1] - T[k] = a (T_out - T[k]) + r (T[k] - T[k-1]) + sum b_i u_i[k] + sum b'_i u_i[k-1] + d
Poles of z^2 - (1 - a + r) z + r: the larger gives the slow time constant tau = -1 / ln(p), the other the fast one
(the air). Equilibrium (no inertia): T_eq = T_out + (sum (b_i + b'_i) u_i + d) / a.
Fitted by least squares on every usable hour (holding hours and stove evenings are rows like the others), inputs
kept only if they act (F-test on both lags, and the right sign), then refined on the free-run error (output error,
Levenberg-Marquardt). Uncertainty = free-run error per horizon on held-out days.
Inputs: global (central circuit = heating fraction x (flow - room), stove, sun) + the zone's own sources and openings,
and for a poorly explained room the neighbour that helps most, as (T_neighbour - T).
ponytail: OLS start then output error; an instrumental-variable pass or a Kalman (stochastic) fit if the error stays high.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
import time
from statistics import median

H = 3600
MIN_DAYS, MIN_HOURS = 14, 72  # "ready" after 14 days (tau of 50-100 h needs several tau), a first fit after 72 h
HOLDOUT = 7 * 24  # held-out hours for the honest error, when there are at least 21 days
JUMP = 3.0  # K/h: a sensor jump or an outage, not heat
MIN_ACTIVE = 10  # hours an input must be on to be tested
F_CRIT = 3.0  # F(2, large N) at p = 0.05: both lags of an input together
HORIZON = 48
LOOK = 3  # hours the emulated thermostat looks ahead


# --- series -------------------------------------------------------------------------------------------------------

def means(changes: list[tuple[float, float | None]], t0: float, n: int, step: float = H) -> list[float | None]:
    """Time-weighted mean of a stepwise signal over n steps from t0. changes: (time, value) sorted, the value holds
    until the next change; None (unavailable) holds too and makes the step None if it covers more than half of it."""
    out, i, cur = [], 0, None
    while i < len(changes) and changes[i][0] <= t0:
        cur = changes[i][1]
        i += 1
    for k in range(n):
        a, b = t0 + k * step, t0 + (k + 1) * step
        acc = known = 0.0
        t = a
        while True:
            nxt = changes[i][0] if i < len(changes) and changes[i][0] < b else b
            if cur is not None:
                acc += cur * (nxt - t)
                known += nxt - t
            t = nxt
            if t >= b:
                break
            cur = changes[i][1]
            i += 1
        out.append(acc / known if known > step / 2 else None)
    return out


def sun_elevation(ts: float, lat: float, lon: float) -> float:
    """Sun elevation in degrees (NOAA approximation, about 0.5 degree)."""
    d = datetime.fromtimestamp(ts, timezone.utc)
    g = 2 * math.pi / 365 * (d.timetuple().tm_yday - 1 + (d.hour - 12) / 24)
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    ha = math.radians((d.hour * 60 + d.minute + d.second / 60 + eqt + 4 * lon) / 4 - 180)
    la = math.radians(lat)
    return math.degrees(math.asin(math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(ha)))


def sun(ts: float, lat: float, lon: float, cloud: float | None) -> float:
    """0..1: clear-sky sun height x cloud attenuation (Kasten-Czeplak), cloud in % (50 when unknown)."""
    s = max(0.0, math.sin(math.radians(sun_elevation(ts, lat, lon))))
    return s * (1 - 0.75 * ((50 if cloud is None else cloud) / 100) ** 3.4)


def sun_series(t0: float, n: int, step: float, lat: float, lon: float, cloud: list) -> list[float]:
    """Mean sun proxy over each step (6 samples)."""
    return [sum(sun(t0 + k * step + (m + 0.5) * step / 6, lat, lon, cloud[k]) for m in range(6)) / 6 for k in range(n)]


def detect_stove(probe: list, central: list | None, start: float = 0.8, keep: float = 0.2) -> list[float]:
    """Hourly 0/1: the probe of the stove's room rises >= start K/h while the central circuit does not heat (fraction
    < 0.5), and the stove stays on while the room keeps rising >= keep K/h. The remote offset of the controller is no
    stove signal (active without fire, reset while burning)."""
    out = [0.0] * len(probe)
    for k in range(len(probe) - 1):
        c = central[k] if central else 0.0
        if None in (probe[k], probe[k + 1], c):
            continue
        rise = probe[k + 1] - probe[k]
        out[k] = float(rise >= start and c < 0.5 or bool(k and out[k - 1] and rise >= keep))
    return out


def hour_profile(ts: list[float], values: list, hour_of, days: int = 14, fn=None) -> list:
    """Per local hour over the last days: mean (or fn, e.g. median) of the known values, None for an empty hour."""
    by: list[list[float]] = [[] for _ in range(24)]
    for t, v in list(zip(ts, values))[-days * 24:]:
        if v is not None:
            by[hour_of(t)].append(v)
    return [(fn or (lambda v: sum(v) / len(v)))(v) if v else None for v in by]


# --- least squares ------------------------------------------------------------------------------------------------

def _solve(a: list[list[float]], b: list[float]) -> tuple[list[float], list[list[float]]]:
    """x of a.x = b and the inverse of a (Gauss-Jordan, partial pivoting)."""
    n = len(a)
    m = [row[:] + [b[i]] + [float(i == j) for j in range(n)] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[p] = m[p], m[c]
        piv = m[c][c] or 1e-12
        m[c] = [v / piv for v in m[c]]
        for r in range(n):
            if r != c and m[r][c]:
                f = m[r][c]
                m[r] = [v - f * w for v, w in zip(m[r], m[c])]
    return [m[i][n] for i in range(n)], [m[i][n + 1:] for i in range(n)]


def _lsq(xs: list[list[float]], ys: list[float]) -> dict:
    """Coefficients, covariance, residuals, residual sum of squares."""
    p = len(xs[0])
    ata = [[0.0] * p for _ in range(p)]
    aty = [0.0] * p
    for x, y in zip(xs, ys):
        for i in range(p):
            xi = x[i]
            if xi:
                aty[i] += xi * y
                row = ata[i]
                for j in range(i, p):
                    row[j] += xi * x[j]
    for i in range(p):
        ata[i][i] += 1e-6
        for j in range(i):
            ata[i][j] = ata[j][i]
    beta, inv = _solve(ata, aty)
    res = [y - sum(c * v for c, v in zip(beta, x)) for x, y in zip(xs, ys)]
    rss = sum(r * r for r in res)
    s2 = rss / max(len(ys) - p, 1)
    return {"beta": beta, "cov": [[v * s2 for v in row] for row in inv], "res": res, "rss": rss, "sigma": math.sqrt(s2)}


# --- the zone -----------------------------------------------------------------------------------------------------
# A zone's series: temp, out, U (name -> list) and R (name -> (list, clamp)): an input with R acts as
# U[k] * (R[k] - T[k]) computed with the simulated T (central circuit: fraction x (flow - room), clamped at 0;
# neighbour: 1 x (T_neighbour - T)).

def _u(z: dict, name: str, k: int, t: float) -> float | None:
    u = z["U"][name][k]
    if u is None or name not in z["R"]:
        return u
    ref, clamp = z["R"][name]
    if ref[k] is None:
        return None
    return u * (max(ref[k] - t, 0.0) if clamp else ref[k] - t)


def _x(z: dict, names: list[str], k: int, t: float, tp: float) -> list[float] | None:
    """The regressors of hour k with the room at t (and tp an hour before), None if something is unknown."""
    o = z["out"][k]
    now = [_u(z, n, k, t) for n in names]
    before = [_u(z, n, k - 1, tp) for n in names]
    if o is None or None in now or None in before:
        return None
    return [o - t, t - tp, *now, *before, 1.0]


def _taus(a: float, r: float) -> tuple[float, float] | None:
    """Slow and fast time constants (h) from the poles of z^2 - (1 - a + r) z + r, None when not a stable,
    non-oscillating pair."""
    if a < 1e-4:  # no loss to the outside (tau of years): rounding makes the poles look stable
        return None
    b = 1 - a + r
    disc = b * b - 4 * r
    if disc < 0:
        return None
    p1, p2 = (b + math.sqrt(disc)) / 2, (b - math.sqrt(disc)) / 2
    if not 0 < p1 < 1 or not -1 < p2 < 1:
        return None
    return -1 / math.log(p1), (-1 / math.log(p2) if p2 > 0 else 0.0)


def _mask(stove: list, n: int) -> list[bool]:
    """Burning hours and the 6 h after."""
    return [any(stove[j] for j in range(max(0, k - 6), k + 1)) for k in range(n)]


def _rows(z: dict, names: list[str], lo: int, hi: int) -> list[int]:
    t = z["temp"]
    return [k for k in range(max(lo, 1), min(hi, len(t)) - 1)
            if None not in (t[k - 1], t[k], t[k + 1]) and abs(t[k + 1] - t[k]) < JUMP and abs(t[k] - t[k - 1]) < JUMP
            and not (z["mask"] and z["mask"][k]) and _x(z, names, k, t[k], t[k - 1]) is not None]


def _ols(z: dict, names: list[str], rows: list[int]) -> dict:
    """Least squares; an instant coefficient of the wrong sign is fixed at 0 (only the lag acts). A thermostat
    switches the heat on when the room is cooling: within the hour that looks like heat that cools."""
    t = z["temp"]
    xs, ys = [_x(z, names, k, t[k], t[k - 1]) for k in rows], [t[k + 1] - t[k] for k in rows]
    zero: set[int] = set()
    while True:
        keep = [i for i in range(len(xs[0])) if i not in zero]
        f = _lsq([[x[i] for i in keep] for x in xs], ys)
        beta, cov = [0.0] * len(xs[0]), [[0.0] * len(xs[0]) for _ in xs[0]]
        for a, i in enumerate(keep):
            beta[i] = f["beta"][a]
            for b, j in enumerate(keep):
                cov[i][j] = f["cov"][a][b]
        f["beta"], f["cov"] = beta, cov
        wrong = {2 + i for i, nm in enumerate(names) if z["sign"].get(nm, 1) * beta[2 + i] < 0} - zero
        if not wrong:
            break
        zero |= wrong
    f["names"], f["n"] = list(names), len(rows)
    f["bic"] = len(rows) * math.log(max(f["rss"], 1e-9) / len(rows)) + len(f["beta"]) * math.log(len(rows))
    return f


def _sum_t(f: dict, i: int, sign: int) -> float:
    """t statistic of b + b' of input i (its total effect), signed so that the expected direction is positive."""
    p = len(f["names"])
    a, b = 2 + i, 2 + p + i
    var = f["cov"][a][a] + f["cov"][b][b] + 2 * f["cov"][a][b]
    return sign * (f["beta"][a] + f["beta"][b]) / math.sqrt(var) if var > 0 else 0.0


def _select(z: dict, names: list[str], rows: list[int]) -> tuple[dict, dict]:
    """Backward elimination: an input stays if both its lags together matter (F-test) and its total effect has the
    expected sign (heat warms, an opening cools). Returns the fit and the dropped inputs with their t."""
    dropped = {}
    while True:
        full = _ols(z, names, rows)
        if not names:
            return full, dropped
        dof = max(full["n"] - len(full["beta"]), 1)
        scores = {}
        for i, n in enumerate(names):
            ts = _sum_t(full, i, z["sign"].get(n, 1))
            sub = _ols(z, [m for m in names if m != n], rows)
            fstat = (sub["rss"] - full["rss"]) / 2 / (full["rss"] / dof) if full["rss"] > 0 else 99
            scores[n] = (ts >= 2 and fstat >= F_CRIT, fstat if ts > 0 else -1, ts)
        bad = [n for n, s in scores.items() if not s[0]]
        if not bad:
            return full, dropped
        worst = min(bad, key=lambda n: scores[n][1])
        dropped[worst] = round(scores[worst][2], 1)
        names = [n for n in names if n != worst]


def _model(f: dict) -> dict:
    return {"names": f["names"], "beta": [round(v, 6) for v in f["beta"]]}


def _step(m: dict, z: dict, k: int, t: float, tp: float) -> float | None:
    x = _x(z, m["names"], k, t, tp)
    return None if x is None else t + sum(c * v for c, v in zip(m["beta"], x))


def simulate(m: dict, z: dict, k0: int, steps: int) -> list[float] | None:
    """Free run from the measured hours k0 - 1 and k0: the temperatures of hours k0 + 1 .. k0 + steps."""
    t, tp = z["temp"][k0], z["temp"][k0 - 1]
    if t is None or tp is None:
        return None
    out = []
    for k in range(k0, k0 + steps):
        nxt = _step(m, z, k, t, tp)
        if nxt is None or abs(nxt) > 100:
            return None
        out.append(nxt)
        tp, t = t, nxt
    return out


def _starts(z: dict, lo: int, hi: int, every: int, steps: int) -> list[int]:
    return [k for k in range(max(lo, 1), hi - steps, every) if z["temp"][k] is not None and z["temp"][k - 1] is not None]


def backtest(m: dict, z: dict, starts: list[int], steps: int = HORIZON) -> list[float | None]:
    """Root mean square free-run error at each horizon 1..steps from the given start hours."""
    errs: list[list[float]] = [[] for _ in range(steps)]
    t = z["temp"]
    for s in starts:
        sim = simulate(m, z, s, steps)
        if sim is None:
            continue
        for h, v in enumerate(sim):
            if t[s + 1 + h] is not None:
                errs[h].append(v - t[s + 1 + h])
    return [math.sqrt(sum(e * e for e in v) / len(v)) if v else None for v in errs]


def _refine(m: dict, z: dict, starts: list[int], steps: int = HORIZON, iters: int = 20) -> dict:
    """Output-error refinement: Levenberg-Marquardt on the free-run error from the OLS solution (finite differences).
    Only windows that run to the end are used, so the residual vector keeps its length."""
    t = z["temp"]
    starts = [s for s in starts if simulate(m, z, s, steps) is not None]

    p_in = len(m["names"])
    signs = [z["sign"].get(nm, 1) for nm in m["names"]]

    def resid(beta):
        # stable, and heat that warms: instant coefficient and total effect of the expected sign
        if not _taus(beta[0], beta[1]) or any(sg * beta[2 + i] < 0 or sg * (beta[2 + i] + beta[2 + p_in + i]) < 0
                                              for i, sg in enumerate(signs)):
            return None
        mm, out = {"names": m["names"], "beta": beta}, []
        for s in starts:
            sim = simulate(mm, z, s, steps)
            if sim is None:
                return None
            out += [v - t[s + 1 + h] for h, v in enumerate(sim) if t[s + 1 + h] is not None]
        return out

    beta = list(m["beta"])
    r = resid(beta)
    if not r:
        return m
    cost, lam, p = sum(v * v for v in r), 1e-2, len(beta)
    for _ in range(iters):
        jac = []
        for j in range(p):
            if beta[j] == 0:  # fixed at 0 by the sign rule
                jac.append([0.0] * len(r))
                continue
            eps = 1e-4 * max(abs(beta[j]), 1e-2)
            rj = resid([v + (eps if i == j else 0) for i, v in enumerate(beta)])
            if rj is None:
                return {"names": m["names"], "beta": [round(v, 6) for v in beta]}
            jac.append([(a - b) / eps for a, b in zip(rj, r)])
        jtj = [[sum(a * b for a, b in zip(jac[i], jac[j])) for j in range(p)] for i in range(p)]
        jtr = [sum(a * b for a, b in zip(jac[i], r)) for i in range(p)]
        while lam < 1e6:
            delta, _ = _solve([[v * (1 + lam) if i == j else v for j, v in enumerate(row)] for i, row in enumerate(jtj)], [-v for v in jtr])
            new = [b + d for b, d in zip(beta, delta)]
            rn = resid(new)
            if rn is not None and sum(v * v for v in rn) < cost:
                beta, r, cost, lam = new, rn, sum(v * v for v in rn), lam / 3
                break
            lam *= 4
        else:
            break
    return {"names": m["names"], "beta": [round(v, 6) for v in beta]}


def _acf_flags(f: dict, rows: list[int]) -> tuple[float, float]:
    """Share of lags 1..48 of the one-step residuals outside +-1.96/sqrt(N), and the 24 h autocorrelation."""
    res = dict(zip(rows, f["res"]))
    mean = sum(res.values()) / len(res)
    var = sum((v - mean) ** 2 for v in res.values()) / len(res) or 1e-12
    acf = {}
    for lag in range(1, 49):
        pairs = [(res[k] - mean) * (res[k + lag] - mean) for k in rows if k + lag in res]
        acf[lag] = sum(pairs) / len(res) / var if pairs else 0.0
    lim = 1.96 / math.sqrt(len(res))
    return sum(1 for v in acf.values() if abs(v) > lim) / 48, acf[24]


def equilibrium(m: dict, z: dict, k: int, t: float) -> float | None:
    """The room's equilibrium at hour k with the room at t (inputs relative to the room use t)."""
    p, b = len(m["names"]), m["beta"]
    o = z["out"][k]
    us = [_u(z, n, k, t) for n in m["names"]]
    if o is None or None in us or b[0] <= 0:
        return None
    return o + (sum((b[2 + i] + b[2 + p + i]) * u for i, u in enumerate(us)) + b[-1]) / b[0]


# --- analysis of a house ------------------------------------------------------------------------------------------

def _outdoor_key(cfg: dict) -> str:
    # without an outdoor sensor the weather entity's temperature attribute (read like a setpoint attribute)
    return f"num:{cfg['outdoor']}" if cfg.get("outdoor") else f"setpoint:{cfg['weather']}"


def columns(cfg: dict) -> set[str]:
    """Every column key the analysis reads (see the contract: "<kind>:<entity_id>")."""
    keys = {_outdoor_key(cfg)}
    if cfg.get("weather"):
        keys.add(f"cloud:{cfg['weather']}")
    if c := cfg.get("central"):
        keys |= {f"heating:{c['climate']}", f"num:{c['flow']}"}
    if s := cfg.get("stove"):
        keys.add(f"num:{s['probe']}" if "probe" in s else f"on:{s['entity']}")
    for zone in cfg["zones"]:
        keys.add(f"num:{zone['temp']}")
        if zone.get("setpoint"):
            keys.add(f"setpoint:{zone['setpoint']}")
        keys |= {f"{kind}:{e}" for e, kind in zone.get("sources", {}).items()}
        keys |= {f"on:{e}" for e in zone.get("openings", [])}
    return keys


def _p95(values: list) -> float:
    v = sorted(x for x in values if x)
    return v[int(0.95 * (len(v) - 1))] if v else 0.0


def globals_(cols: dict, cfg: dict, t0: float, step: float, lat: float, lon: float, stove: list | None = None) -> dict:
    """Series shared by the zones: out, central circuit (hvac_action heating fraction, acting as fraction x
    (flow - room)), stove, sun, ts.
    ponytail: the flow stays hot for hours after hvac_action stops; a flow-only input ((flow - 20) / (hot - 20)) fitted
    no better on 10 days of real data (Salon err 24 h 0.64 vs 0.59 K): try it again with more data."""
    n = len(next(iter(cols.values())))
    c = cfg.get("central")
    frac = cols[f"heating:{c['climate']}"] if c else None
    s = cfg.get("stove")
    if stove is None and s:
        stove = detect_stove(cols[f"num:{s['probe']}"], frac) if "probe" in s else cols[f"on:{s['entity']}"]
    cloud = cols.get(f"cloud:{cfg.get('weather')}") or [None] * n
    return {"n": n, "ts": [t0 + k * step for k in range(n)], "out": cols[_outdoor_key(cfg)], "central": frac,
            "flow": cols[f"num:{c['flow']}"] if c else None, "stove": stove, "sun": sun_series(t0, n, step, lat, lon, cloud)}


def zone_series(g: dict, cols: dict, zone: dict, temps: dict | None = None) -> dict:
    """The series of one zone: temp, out, U, R, sign (+1 heat, -1 opening, 0 free) and kind of each input.
    Only the zone's own sources: another zone's source would look significant by confounding."""
    z = {"temp": cols[f"num:{zone['temp']}"], "out": g["out"], "U": {}, "R": {}, "sign": {}, "kind": {}, "mask": None}
    if g["central"]:
        z["U"]["central"], z["R"]["central"], z["kind"]["central"] = g["central"], (g["flow"], True), "central"
    if g["stove"]:
        z["U"]["stove"], z["kind"]["stove"] = g["stove"], "stove"
    z["U"]["sun"], z["kind"]["sun"] = g["sun"], "sun"
    for e, kind in zone.get("sources", {}).items():
        z["U"][f"{kind}:{e}"], z["kind"][f"{kind}:{e}"] = cols[f"{kind}:{e}"], "source"
    for e in zone.get("openings", []):
        z["U"][f"on:{e}"], z["kind"][f"on:{e}"], z["sign"][f"on:{e}"] = cols[f"on:{e}"], "opening", -1
    for name, temp in (temps or {}).items():  # candidate neighbours
        z["U"][f"nb:{name}"], z["R"][f"nb:{name}"], z["kind"][f"nb:{name}"] = [1.0] * len(temp), (temp, False), "neighbour"
    return z


def _sun_shape(z: dict, g: dict, lon: float) -> None:
    """Sun x sin / cos of the solar hour: windows facing east or west (tried when the residuals repeat every 24 h)."""
    for name, fn in (("sun_s", math.sin), ("sun_c", math.cos)):
        z["U"][name] = [s * fn(2 * math.pi * ((t / H) % 24 + lon / 15) / 24) for s, t in zip(g["sun"], g["ts"])]
        z["kind"][name], z["sign"][name] = "sun_shape", 0


def _fit_zone(z: dict, lo: int, hi: int, neighbours: list[str]) -> dict | None:
    """Structure + coefficients on hours [lo, hi): stove as input or masked (the better by backtest), then the sun
    shape and a neighbour when they help."""
    base = [n for n in z["U"] if z["kind"][n] not in ("neighbour", "sun_shape")
            and sum(1 for k in range(lo, hi) if z["U"][n][k]) >= MIN_ACTIVE]
    best = None
    for mask in ((False, True) if "stove" in base else (False,)):
        z["mask"] = _mask(z["U"]["stove"], len(z["temp"])) if mask else None
        names = [n for n in base if not (mask and n == "stove")]
        rows = _rows(z, names, lo, hi)
        if len(rows) < MIN_HOURS:
            continue
        f, dropped = _select(z, names, rows)
        # once more without the hours over 4 sigma (a door left open, a sensor glitch)
        keep = [k for k, r in zip(rows, f["res"]) if abs(r) <= 4 * f["sigma"]]
        if len(keep) != len(rows):
            rows, f = keep, _ols(z, f["names"], keep)
        share, acf24 = _acf_flags(f, rows)
        if abs(acf24) > 1.96 / math.sqrt(len(rows)) and "sun" in f["names"]:
            ext = _ols(z, f["names"] + ["sun_s", "sun_c"], rows)
            if ext["bic"] < f["bic"]:
                f = ext
                share, acf24 = _acf_flags(f, rows)
        starts = _starts(z, lo, hi, 6, HORIZON)
        if not _taus(f["beta"][0], f["beta"][1]):
            cand = {"ok": False, "f": f, "dropped": dropped, "rows": rows, "mask": mask, "err": [None] * HORIZON}
        else:
            m = _model(f)
            err = backtest(m, z, starts)
            if err[23] is not None and err[23] >= 0.5:
                # poorly explained: the neighbour that lowers BIC most, kept if it warms (or cools) the room as expected
                tried = []
                for nb in neighbours:
                    names2 = f["names"] + [f"nb:{nb}"]
                    rows2 = [k for k in rows if _x(z, names2, k, z["temp"][k], z["temp"][k - 1]) is not None]
                    if len(rows2) >= 0.9 * len(rows):
                        f2, f1 = _ols(z, names2, rows2), _ols(z, f["names"], rows2)
                        if f2["bic"] < f1["bic"] and _sum_t(f2, len(names2) - 1, 1) >= 2 and _taus(f2["beta"][0], f2["beta"][1]):
                            tried.append((f2["bic"] - f1["bic"], f2, rows2))
                if tried:  # selection again with the neighbour: another input may lose its effect to it
                    _, f2, rows2 = min(tried, key=lambda x: x[0])
                    f2, more = _select(z, f2["names"], rows2)
                    e2 = backtest(_model(f2), z, starts)
                    if e2[23] is not None and e2[23] < err[23] and _taus(f2["beta"][0], f2["beta"][1]):
                        f, rows, m, err, dropped = f2, rows2, _model(f2), e2, dropped | more
            m2 = _refine(m, z, starts[::2])
            e2 = backtest(m2, z, starts)
            if e2[23] is not None and e2[23] <= err[23] and _taus(m2["beta"][0], m2["beta"][1]):
                m, err = m2, e2
            cand = {"ok": True, "f": f, "m": m, "dropped": dropped, "rows": rows, "mask": mask, "err": err,
                    "share": share, "acf24": acf24}
        if best is None or cand["ok"] and (not best["ok"] or (cand["err"][23] or 9) < (best["err"][23] or 9)):
            best = cand
    z["mask"] = None
    return best


def analyse(cols: dict, cfg: dict, t0: float, lat: float, lon: float, labels: dict | None = None) -> dict:
    """The fit of every zone from hourly columns starting at t0. See the contract for the report."""
    labels = labels or {}
    label = lambda nm: labels.get(nm.split(":", 1)[-1], nm.split(":", 1)[-1])  # noqa: E731
    g = globals_(cols, cfg, t0, H, lat, lon)
    n = g["n"]
    temps = {zz["name"]: cols[f"num:{zz['temp']}"] for zz in cfg["zones"]}
    reports = {}
    for zone in cfg["zones"]:
        others = {nm: v for nm, v in temps.items() if nm != zone["name"]}
        z = zone_series(g, cols, zone, others)
        _sun_shape(z, g, lon)
        usable = len(_rows(z, [], 0, n))
        rep = reports[zone["name"]] = {
            "state": "learning", "hours": usable, "needed": MIN_DAYS * 24, "tau": None, "tau_fast": None,
            "err": [None] * HORIZON, "err24": None, "quality": None, "effects": [], "none": [], "model": None}
        if usable < MIN_HOURS:
            continue
        held = usable >= (MIN_DAYS + 7) * 24  # enough to keep the last 7 days out for an honest error
        fit = _fit_zone(z, 0, n - HOLDOUT if held else n, list(others))
        if fit is None:
            continue
        names = fit["f"]["names"]
        rep["none"] = [{"name": nm, "label": label(nm), "kind": z["kind"][nm]} for nm in z["U"]
                       if z["kind"][nm] not in ("neighbour", "sun_shape") and nm not in names
                       and not (fit["mask"] and nm == "stove")]
        if not fit["ok"]:
            rep["state"] = "unidentifiable"
            continue
        m, err = fit["m"], fit["err"]
        if held:  # the same structure refitted on every hour for the projection; its error on the held-out week
            z["mask"] = _mask(z["U"]["stove"], n) if fit["mask"] else None
            mm = _model(_ols(z, names, _rows(z, names, 0, n)))
            if _taus(mm["beta"][0], mm["beta"][1]):
                m = _refine(mm, z, _starts(z, 0, n, 12, HORIZON))
            z["mask"] = None
            held_err = backtest(m, z, _starts(z, n - HOLDOUT, n, 2, HORIZON))
            err = held_err if held_err[23] is not None else err
        # sqrt(h) where a horizon has no window
        last = next(((h, e) for h, e in reversed(list(enumerate(err))) if e is not None), None)
        err = [e if e is not None else (last[1] * math.sqrt((h + 1) / (last[0] + 1)) if last else None) for h, e in enumerate(err)]
        tau, tau_fast = _taus(m["beta"][0], m["beta"][1])
        # relative standard error of tau (delta method on a and r, OLS covariance)
        cov, b = fit["f"]["cov"], fit["f"]["beta"]
        t_ols = _taus(b[0], b[1])[0]
        da = ((_taus(b[0] * 1.001, b[1]) or (t_ols,))[0] - t_ols) / (b[0] * 0.001)
        dr = ((_taus(b[0], b[1] + 1e-4) or (t_ols,))[0] - t_ols) / 1e-4
        rel = math.sqrt(max(da * da * cov[0][0] + dr * dr * cov[1][1] + 2 * da * dr * cov[0][1], 0)) / t_ols
        e24 = err[23]
        white = fit["share"] <= 0.1 and abs(fit["acf24"]) <= 1.96 / math.sqrt(len(fit["rows"]))
        quality = "C" if tau > 300 or rel > 0.5 or e24 is None or e24 >= 1 else "A" if white and e24 < 0.5 else "B"
        p, bb = len(names), m["beta"]
        effects = []
        for i, nm in enumerate(names):
            if z["kind"][nm] == "sun_shape":
                continue
            # K/h the room gains from a typical "full" input (95th percentile of the hours it is on; a neighbour 1 K
            # warmer). The equilibrium gain (/ a) reads absurd for a slow room (+200 K for a stove that never stops).
            typical = 1.0 if z["kind"][nm] == "neighbour" else _p95([_u(z, nm, k, z["temp"][k]) for k in fit["rows"]])
            effects.append({"name": nm, "label": nm[3:] if nm.startswith("nb:") else label(nm), "kind": z["kind"][nm],
                            "k": round((bb[2 + i] + bb[2 + p + i]) * typical, 2),
                            "t": round(_sum_t(fit["f"], i, z["sign"].get(nm, 1)), 1)})
        rep.update({
            "state": "ready" if usable >= MIN_DAYS * 24 else "learning",
            "hours": len(fit["rows"]), "tau": round(tau, 1), "tau_fast": round(tau_fast, 1), "tau_rel_se": round(rel, 2),
            "sigma": round(fit["f"]["sigma"], 3), "err": [None if e is None else round(e, 3) for e in err],
            "err24": None if e24 is None else round(e24, 2), "quality": quality, "held_out": held,
            "stove": "masked" if fit["mask"] else "input", "effects": effects, "model": m})
    return reports


# --- projection ---------------------------------------------------------------------------------------------------

def project(cols: dict, cfg: dict, t0: float, reports: dict, forecast: list[dict], lat: float, lon: float,
            hour_of=lambda ts: time.localtime(ts).tm_hour, steps: int = HORIZON) -> dict:
    """The next `steps` hours of every zone from the end of the hourly columns (hour t0 + n h on).
    Outdoor and clouds from the forecast (else the last value), the stove and the other sources from their habits
    (mean per local hour), the setpoint from the median at the same hour over 7 days, the zone's main heat source as
    an emulated thermostat bounded by its usual maximum. The central circuit is the thermostat of its own zone,
    projected first, and acts as such on the others. Returns {"ts", "out", "sun", "stove", "central",
    "zones": {name: {"temp" (steps + 1, the last measured hour first), "teq", "set", "heat" (0..1), "unc", "main"}}}."""
    g = globals_(cols, cfg, t0, H, lat, lon)
    n, ts = g["n"], g["ts"]
    fts = [t0 + (n + k) * H for k in range(steps)]
    fc = sorted((f for f in forecast if f.get("out") is not None), key=lambda f: f["t"])

    def at(t, key, default):
        known = [f for f in fc if f.get(key) is not None]
        before = [f for f in known if f["t"] <= t + H / 2]
        return (before or known or [{key: default}])[-1 if before else 0][key]

    last_out = next((v for v in reversed(g["out"]) if v is not None), 5.0)
    out_f = [at(t, "out", last_out) for t in fts]
    sun_f = [sum(sun(t + (m + 0.5) * H / 6, lat, lon, at(t, "cloud", None)) for m in range(6)) / 6 for t in fts]

    def habit(values, days=14):
        prof = hour_profile(ts, values, hour_of, days)
        return [prof[hour_of(t)] or 0.0 for t in fts]

    stove_f = habit(g["stove"]) if g["stove"] else None
    c = cfg.get("central") or {}
    frac_f = habit(g["central"], 7) if c else None
    flow_f = None
    if c:  # the usual flow temperature when the circuit heats
        hot = [f for f, fr in list(zip(g["flow"], g["central"]))[-7 * 24:] if f is not None and fr and fr > 0.5]
        flow_f = [median(hot) if hot else next((v for v in reversed(g["flow"]) if v is not None), 35.0)] * steps
    temps = {zz["name"]: cols[f"num:{zz['temp']}"] for zz in cfg["zones"]}
    has_nb = lambda zz: any(e["kind"] == "neighbour" for e in (reports.get(zz["name"]) or {}).get("effects", []))  # noqa: E731
    order = sorted(cfg["zones"], key=lambda zz: (zz["name"] != c.get("zone"), has_nb(zz)))
    result = {"ts": fts, "out": out_f, "sun": sun_f, "stove": stove_f, "central": frac_f, "zones": {}}
    for zone in order:
        name, rep = zone["name"], reports.get(zone["name"]) or {}
        m = rep.get("model")
        if not m or not _taus(m["beta"][0], m["beta"][1]):
            continue
        setp = cols.get(f"setpoint:{zone['setpoint']}") if zone.get("setpoint") else None
        prof = hour_profile(ts, [v if v is not None and v >= 10 else None for v in setp], hour_of, 7, median) if setp else None
        set_f = [prof[hour_of(t)] if prof else None for t in fts]  # a setpoint under 10 is the circuit off
        nb_f = {}
        for nm in m["names"]:
            if nm.startswith("nb:"):
                done = result["zones"].get(nm[3:])
                nb_f[nm[3:]] = done["temp"][1:] if done and len(done["temp"]) > steps else \
                    [next((v for v in reversed(temps[nm[3:]]) if v is not None), None)] * steps
        ext = lambda a, b: None if a is None else list(a) + list(b)  # noqa: E731
        gz = dict(g, out=ext(g["out"], out_f), sun=ext(g["sun"], sun_f), stove=ext(g["stove"], stove_f or []),
                  central=ext(g["central"], frac_f or []), flow=ext(g["flow"], flow_f or []), ts=ts + fts)
        fcols = {f"num:{zone['temp']}": cols[f"num:{zone['temp']}"] + [None] * steps}
        for e, kind in zone.get("sources", {}).items():
            fcols[f"{kind}:{e}"] = cols[f"{kind}:{e}"] + habit(cols[f"{kind}:{e}"], 7)
        for e in zone.get("openings", []):
            fcols[f"on:{e}"] = cols[f"on:{e}"] + [0.0] * steps
        z = zone_series(gz, fcols, zone, {nb: temps[nb] + v for nb, v in nb_f.items()})
        _sun_shape(z, gz, lon)
        if rep.get("stove") == "masked":
            z["U"]["stove"] = [0.0] * (n + steps)  # the model learnt without the stove: it cannot foresee it
        # the thermostat acts on the zone's main heat source (largest effect); the central circuit only for its zone
        heats = [e["name"] for e in sorted(rep["effects"], key=lambda e: (-(e["kind"] == "central"), -e["k"]))
                 if e["kind"] == "source" or e["kind"] == "central" and name == c.get("zone")]
        heat = heats[0] if heats and any(v is not None for v in set_f) else None
        if heat == "central" or (heat or "").startswith(("heating:", "on:")):
            umax = 1.0
        else:
            umax = _p95(z["U"][heat]) if heat else 0.0
        if heat:
            z["U"][heat] = list(z["U"][heat])  # emulated values overwrite the habits
        t, tp = z["temp"][n - 1], z["temp"][n - 2]
        if t is None or tp is None:
            continue
        temps_f, teqs, used = [t], [], []
        known = [v for v in set_f if v is not None]
        floor = min(min(known), t) if known else None
        last = n + steps - 1
        for k in range(n - 1, last):
            if heat:
                target = set_f[k - n + 1]

                def ahead(u):  # the room LOOK hours on with u held (the response of a heavy room is slow)
                    a, b = t, tp
                    for j in range(k, min(k + LOOK, last)):
                        z["U"][heat][j] = u
                        a, b = _step(m, z, j, a, b), a
                        if a is None:
                            return None
                    return a
                lo_, hi_ = (ahead(0.0), ahead(umax)) if target is not None and umax else (None, None)
                u = 0.0 if lo_ is None or hi_ is None or hi_ <= lo_ else min(max((target - lo_) / (hi_ - lo_), 0), 1) * umax
                for j in range(k, min(k + LOOK, last)):
                    z["U"][heat][j] = u
            nxt = _step(m, z, k, t, tp)
            if nxt is None:
                break
            if not heat and floor is not None:
                # a setpoint but no heat source the fit could see (a thermostatic valve that is always a little
                # open...): the room is regulated anyway, it does not cool below where it is now (or its setpoint)
                # ponytail: a crude floor; a modelled valve opening would replace it
                nxt = max(nxt, floor)
            teqs.append(equilibrium(m, z, k + 1, nxt))
            used.append(z["U"][heat][k] / umax if heat and umax else 0.0)
            tp, t = t, nxt
            temps_f.append(nxt)
        if heat == "central" and frac_f is not None:
            frac_f[:len(used)] = used
        result["zones"][name] = {"temp": temps_f, "teq": teqs, "set": set_f, "heat": used,
                                 "unc": (rep.get("err") or [None] * steps)[:steps], "main": heat}
    return result


if __name__ == "__main__":
    import random

    random.seed(1)
    # the sun: Nantes, 21 June, highest of the day ~ 90 - 47.22 + 23.44
    noon = max(sun_elevation(datetime(2026, 6, 21, 10, tzinfo=timezone.utc).timestamp() + mn * 60, 47.22, -1.55) for mn in range(240))
    assert abs(noon - 66.2) < 0.5, noon
    assert means([(0, 1.0), (1800, 3.0)], 0, 1) == [2.0]
    assert means([(0, 1.0), (900, None)], 0, 1) == [None]
    assert detect_stove([18, 19, 19.5, 19.6, 19.6], [0, 0, 0, 0, 0]) == [1.0, 1.0, 0.0, 0.0, 0.0]

    # 30 winter days of a two-node room (air + heavy mass, slow tau ~ (ca + cm) / ua ~ 39 h). The central circuit
    # (flow 45 - out) is a thermostat for 20 by day and 18 at night, the stove burns 18-23 h, the sun warms at noon,
    # a floor (kW) heats the mass at night. Sensor noise 0.03 K.
    n = 30 * 24
    ca, cm, hm, ua = 1.0, 9.0, 2.0, 0.25  # kWh/K, kWh/K, kW/K, kW/K
    ta = tm = 19.0
    T, OUT, FRAC, FLOW, FLOOR = [], [], [], [], []
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    for k in range(n):
        h = k % 24
        o = 4 + 4 * math.sin(2 * math.pi * (h - 9) / 24) + 3 * math.sin(k / 80)
        st = 1.0 if 18 <= h < 23 else 0.0
        fl = 45 - o
        sp = 20.0 if 6 <= h < 22 else 18.0
        fkw = 1.0 if 2 <= h < 6 else 0.0
        s = sun(t0 + k * H + 1800, 47.2, -1.55, 30)
        acc_t = acc_f = 0.0
        for _ in range(12):  # 5 min sub-steps, an on/off thermostat; the hour means are recorded, like the recorder's
            fr = 0.0 if st else float(ta < sp)
            q = fr * 0.4 * max(fl - ta, 0) + st * 6.0 + s * 1.5
            ta, tm = ta + (hm * (tm - ta) + ua * (o - ta) + q) / ca / 12, tm + (hm * (ta - tm) + fkw * 1.0) / cm / 12
            acc_t, acc_f = acc_t + ta / 12, acc_f + fr / 12
        T.append(acc_t), OUT.append(o), FRAC.append(acc_f), FLOW.append(acc_f * fl + (1 - acc_f) * acc_t), FLOOR.append(fkw)
    T = [v + random.gauss(0, 0.03) for v in T]
    cols = {"num:sensor.out": OUT, "heating:climate.c": FRAC, "num:sensor.flow": FLOW, "num:sensor.probe": T,
            "cloud:weather.w": [30] * n, "kw:sensor.floor": FLOOR, "num:sensor.other": [v + random.gauss(0, 0.3) for v in OUT],
            "setpoint:climate.c": [20.0 if 6 <= k % 24 < 22 else 18.0 for k in range(n)]}
    cfg = {"outdoor": "sensor.out", "weather": "weather.w", "stove": {"probe": "sensor.probe"},
           "central": {"climate": "climate.c", "flow": "sensor.flow", "zone": "Room"},
           "zones": [{"name": "Room", "temp": "sensor.probe", "setpoint": "climate.c", "sources": {"sensor.floor": "kw"}, "openings": []},
                     {"name": "Other", "temp": "sensor.other", "setpoint": None, "sources": {}, "openings": []}]}
    assert columns(cfg) == set(cols), columns(cfg) ^ set(cols)
    g = globals_(cols, cfg, t0, H, 47.2, -1.55)
    assert 30 <= sum(g["stove"]) <= 30 * 6, sum(g["stove"])
    rep = analyse(cols, cfg, t0, 47.2, -1.55)["Room"]
    assert rep["state"] == "ready" and rep["held_out"], rep
    assert 25 <= rep["tau"] <= 60, rep["tau"]
    assert "central" in {e["kind"] for e in rep["effects"]}, rep["effects"]
    assert rep["err24"] < 0.8, rep["err24"]
    print(rep["err"][:6], rep["err24"], rep["effects"], rep["stove"])
    pr = project(cols, cfg, t0, {"Room": rep}, [], 47.2, -1.55, hour_of=lambda ts: int(ts // H) % 24)
    room = pr["zones"]["Room"]
    assert len(room["temp"]) == HORIZON + 1 and room["main"] == "central", room
    # by day, away from the stove evenings, the emulated thermostat holds about 20
    day = [v for v, t in zip(room["temp"][1:], pr["ts"]) if 9 <= int(t // H) % 24 < 17]
    assert all(abs(v - 20) < 0.6 for v in day), day
    few = {k: v[:60] for k, v in cols.items()}
    assert analyse(few, cfg, t0, 47.2, -1.55)["Room"]["state"] == "learning"
    print("ok tau", rep["tau"], "fast", rep["tau_fast"], "err24", rep["err24"], rep["quality"], "stove", rep["stove"],
          {e["label"]: e["k"] for e in rep["effects"]}, "none", [e["label"] for e in rep["none"]])
