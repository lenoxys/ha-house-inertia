"""The thermal model of a room, without Home Assistant.

One node: the room tends to its equilibrium T_eq with the time constant tau (hours).
    T[k+1] - T[k] = alpha * (T_out - T) + sum(b_i * u_i) + d          (step of 1 h, inputs held over the hour)
    tau = -1 / ln(1 - alpha)      T_eq = T_out + sum(g_i * u_i) + d0      g_i = b_i / alpha, d0 = d / alpha
Fitted by least squares on every hour: holding hours at the setpoint and wood stove evenings are rows like the
others, the stove being one more input. Inputs are hour means: kW, a fraction of the hour (heating, stove, open),
heating fraction x (flow - room) for radiators, or the sun proxy.
ponytail: one node; a heavy house shows the fast air mode, add an air + mass node if the backtest error grows
faster than linearly with the horizon.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from statistics import median

MIN_HOURS = 72
JUMP = 3.0  # K/h: a sensor jump or an outage, not heat
MIN_ACTIVE = 10  # hours an input must be on to get a gain


# --- series -------------------------------------------------------------------------------------------------------

def means(changes: list[tuple[float, float | None]], t0: float, n: int, step: float = 3600) -> list[float | None]:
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
    """0..1: clear-sky sun height x cloud attenuation (Kasten-Czeplak), cloud in %."""
    s = max(0.0, math.sin(math.radians(sun_elevation(ts, lat, lon))))
    return s * (1 - 0.75 * ((cloud or 0) / 100) ** 3.4)


# --- fit ----------------------------------------------------------------------------------------------------------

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


def _lsq(xs: list[list[float]], ys: list[float]) -> tuple[list[float], list[float], float]:
    """Coefficients, their standard errors, residual sigma."""
    p = len(xs[0])
    ata = [[sum(x[i] * x[j] for x in xs) + (1e-6 if i == j else 0) for j in range(p)] for i in range(p)]
    aty = [sum(x[i] * y for x, y in zip(xs, ys)) for i in range(p)]
    beta, inv = _solve(ata, aty)
    res = [y - sum(c * v for c, v in zip(beta, x)) for x, y in zip(xs, ys)]
    s2 = sum(r * r for r in res) / max(len(ys) - p, 1)
    return beta, [math.sqrt(max(inv[i][i] * s2, 0)) for i in range(p)], math.sqrt(s2)


def fit(temp: list, out: list, inputs: dict[str, list], cooling: frozenset = frozenset()) -> dict:
    """The room's model from hourly series of the same length (None where unknown).
    Inputs that do not act on the room are dropped one by one, the least significant first: a heat source must
    warm it (t >= 2), an input of ``cooling`` (an opening) must cool it (t <= -2). They are listed in ``none``."""
    rows = []
    for k in range(len(temp) - 1):
        vals = [temp[k], temp[k + 1], out[k], *(u[k] for u in inputs.values())]
        if None not in vals and abs(temp[k + 1] - temp[k]) < JUMP:
            rows.append(k)
    base = {"state": "learning", "hours": len(rows), "needed": MIN_HOURS}
    if len(rows) < MIN_HOURS:
        return base
    names = [n for n, u in inputs.items() if sum(1 for k in rows if u[k] and u[k] > 0) >= MIN_ACTIVE]
    none = {n: None for n in inputs if n not in names}  # never on: no data
    while True:
        use = rows
        for _ in range(2):  # once more without the hours over 4 sigma (a door left open, a sensor glitch)
            xs = [[out[k] - temp[k], *(inputs[n][k] for n in names), 1.0] for k in use]
            ys = [temp[k + 1] - temp[k] for k in use]
            beta, se, sigma = _lsq(xs, ys)
            keep = [k for k, x, y in zip(use, xs, ys) if abs(y - sum(c * v for c, v in zip(beta, x))) <= 4 * sigma]
            if len(keep) == len(use):
                break
            use = keep
        ts = {n: (beta[i + 1] / se[i + 1] if se[i + 1] else 0) * (-1 if n in cooling else 1) for i, n in enumerate(names)}
        weak = min(ts, key=ts.get, default=None)
        if weak is None or ts[weak] >= 2:
            break
        none[weak] = round(ts[weak], 1)
        names.remove(weak)
    alpha = beta[0]
    if not 0 < alpha < 1 or not 2 <= -1 / math.log(1 - alpha) <= 500:
        return base | {"state": "unidentifiable", "alpha": round(alpha, 4), "none": none}
    return {
        "state": "ready", "hours": len(use), "needed": MIN_HOURS,
        "tau": round(-1 / math.log(1 - alpha), 1),
        "gains": {n: round(beta[i + 1] / alpha, 3) for i, n in enumerate(names)},
        "t": {n: round(beta[i + 1] / se[i + 1], 1) for i, n in enumerate(names)},
        "none": none,
        "d0": round(beta[-1] / alpha, 2),
        "sigma": round(sigma, 3),
    }


# --- simulation ---------------------------------------------------------------------------------------------------

def equilibrium(m: dict, out: float, u: dict[str, float]) -> float:
    return out + m["d0"] + sum(g * (u.get(n) or 0) for n, g in m["gains"].items())


def step(m: dict, temp: float, teq: float, dt: float = 1.0) -> float:
    return teq + (temp - teq) * math.exp(-dt / m["tau"])


def simulate(m: dict, t0: float, out: list, inputs: dict[str, list], dt: float = 1.0) -> list[float]:
    """Free run from t0 with known inputs: one temperature per step, t0 first."""
    temps = [t0]
    for k in range(len(out)):
        temps.append(step(m, temps[-1], equilibrium(m, out[k], {n: u[k] for n, u in inputs.items()}), dt))
    return temps


def backtest(m: dict, temp: list, out: list, inputs: dict[str, list], starts: list[int], horizon: int = 24) -> list[float]:
    """Root mean square error at each horizon (hours) of free runs from the given hour indexes."""
    errs: list[list[float]] = [[] for _ in range(horizon)]
    for s in starts:
        if s + horizon >= len(temp) or temp[s] is None:
            continue
        span = range(s, s + horizon)
        if any(out[k] is None or any(u[k] is None for u in inputs.values()) for k in span):
            continue
        sim = simulate(m, temp[s], out[s:s + horizon], {n: u[s:s + horizon] for n, u in inputs.items()})
        for h in range(horizon):
            if temp[s + h + 1] is not None:
                errs[h].append(sim[h + 1] - temp[s + h + 1])
    return [round(math.sqrt(sum(e * e for e in v) / len(v)), 3) if v else None for v in errs]


def project(m: dict, t0: float, out: list, inputs: dict[str, list], target: list | None = None,
            heat: str | None = None, umax: float = 0.0, dt: float = 0.25, flow: list | None = None) -> tuple[list, list, list]:
    """Future run: temperatures (t0 first), equilibria and the heat input used, one per step of dt hours.
    With a target and a heat input, a thermostat: each step it takes the input that lands the room on the target,
    within [0, umax]. For radiators (flow given) the input is a fraction x (flow - room), umax a fraction."""
    temps, teqs, used = [t0], [], []
    a = 1 - math.exp(-dt / m["tau"])
    g = m["gains"].get(heat or "", 0)
    for k in range(len(out)):
        u = {n: v[k] for n, v in inputs.items()}
        t = temps[-1]
        if heat and g > 0 and target and target[k] is not None:
            u[heat] = 0
            free = equilibrium(m, out[k], u)
            need = ((target[k] - t) / a - (free - t)) / g  # input that ends the step on the target
            scale = max(flow[k] - t, 0.1) if flow else 1
            u[heat] = min(max(need / scale, 0), umax) * scale
        teq = equilibrium(m, out[k], u)
        temps.append(step(m, t, teq, dt))
        teqs.append(teq)
        used.append(u.get(heat, 0) if heat else 0)
    return temps, teqs, used


def hour_profile(ts: list[float], values: list, tz_offset: callable, days: int = 14) -> list[float]:
    """Mean of a 0..1 input per local hour over the last days (the stove's habits)."""
    by: list[list[float]] = [[] for _ in range(24)]
    for t, v in list(zip(ts, values))[-days * 24:]:
        if v is not None:
            by[tz_offset(t)].append(v)
    return [sum(v) / len(v) if v else 0.0 for v in by]


def same_hour_median(ts: list[float], values: list, local_hour: callable, days: int = 7, low: float = 10) -> list:
    """Median per local hour over the last days, ignoring values under low (a setpoint of 8 = circuit off)."""
    by: list[list[float]] = [[] for _ in range(24)]
    for t, v in list(zip(ts, values))[-days * 24:]:
        if v is not None and v >= low:
            by[local_hour(t)].append(v)
    return [median(v) if v else None for v in by]


if __name__ == "__main__":
    import random

    random.seed(1)
    # the sun: Nantes, 21 June, highest of the day ~ 90 - 47.22 + 23.44
    noon = max(sun_elevation(datetime(2026, 6, 21, 10, tzinfo=timezone.utc).timestamp() + m * 60, 47.22, -1.55) for m in range(240))
    assert abs(noon - 66.2) < 0.5, noon
    assert means([(0, 1.0), (1800, 3.0)], 0, 1) == [2.0]
    assert means([(0, 1.0), (900, None)], 0, 1) == [None]

    # 30 winter days, tau 40 h: radiators hold 20 by day and 18 at night (mostly holding hours), the stove every
    # evening 18-23 h worth +3 K, sun worth +2 K; the radiators' input is fraction x (flow - room), gain 0.6 K per K
    TAU, G_RAD, G_STOVE, G_SUN, D0 = 40.0, 0.6, 3.0, 2.0, 1.0
    truth = {"tau": TAU, "gains": {"rad": G_RAD, "stove": G_STOVE, "sun": G_SUN}, "d0": D0}
    n, temp, out, rad, stove, sunv = 30 * 24, [19.0], [], [], [], []
    for k in range(n):
        h = k % 24
        o = 4 + 4 * math.sin(2 * math.pi * (h - 9) / 24) + 3 * math.sin(k / 80)
        s = max(0.0, math.sin(math.pi * (h - 8) / 9)) if 8 <= h <= 17 else 0.0
        st = 1.0 if 18 <= h < 23 else 0.0
        sp = 20.0 if 6 <= h < 22 else 18.0
        flow = 45 - o
        t = temp[-1]
        free = equilibrium(truth, o, {"stove": st, "sun": s})
        a = 1 - math.exp(-1 / TAU)
        need = ((sp - t) / a - (free - t)) / G_RAD
        r = min(max(need / (flow - t), 0), 1) * (flow - t)
        out.append(o), rad.append(r), stove.append(st), sunv.append(s)
        temp.append(step(truth, t, equilibrium(truth, o, {"rad": r, "stove": st, "sun": s})) + random.gauss(0, 0.05))
    inputs = {"rad": rad, "stove": stove, "sun": sunv}
    f = fit(temp[:n], out, inputs)
    assert f["state"] == "ready", f
    assert abs(f["tau"] / TAU - 1) < 0.15, f
    for k, v in truth["gains"].items():
        assert abs(f["gains"][k] / v - 1) < 0.2, (k, f)
    noise = {**inputs, "other": [random.random() for _ in range(n)]}
    assert "other" in fit(temp[:n], out, noise)["none"]
    bt = backtest(f, temp[:n], out, inputs, list(range(0, n - 25, 24)))
    assert bt[-1] < 0.5, bt
    # the thermostat holds 20 from 19 with the stove off and no sun
    q = 16
    pt, _, used = project(f, 19.0, [5.0] * q * 8, {"stove": [0] * q * 8, "sun": [0] * q * 8}, [20.0] * q * 8,
                          heat="rad", umax=1.0, flow=[50.0] * q * 8)
    assert abs(pt[-1] - 20) < 0.3 and max(used) > 0, (pt[-1], max(used))
    assert fit(temp[:50], out[:50], {k: v[:50] for k, v in inputs.items()})["state"] == "learning"
    print("ok", f, "rmse 24 h", bt[-1])
