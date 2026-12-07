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

try:
    from . import greybox as G
except ImportError:  # run as a script for the self-check
    import greybox as G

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


def detect_stove(probe: list, central: list | None, start: float = 0.8, keep: float = 0.2, both: bool = False) -> list[float]:
    """Hourly 0/1: the probe of the stove's room rises >= start K/h while the central circuit does not heat (fraction
    < 0.5), and the stove stays on while the room keeps rising >= keep K/h. The remote offset of the controller is no
    stove signal (active without fire, reset while burning)."""
    out = [0.0] * len(probe)
    for k in range(len(probe) - 1):
        c = central[k] if central else 0.0
        if both and central and central[k + 1] is not None and c is not None:
            c = (c + central[k + 1]) / 2  # the circuit over both hours of the rise: no morning warm-up taken for a fire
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


def _mask(stove: list, n: int, after: int = 6) -> list[bool]:
    """Burning hours and the 6 h after."""
    return [any(stove[j] for j in range(max(0, k - after), k + 1)) for k in range(n)]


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


def _gu(m: dict, z: dict, j: int, t: float) -> list[float] | None:
    """Grey-box inputs [To, u_1.., Qu] of hour j (the unknown heat from its hour-of-day habit, UTC hours)."""
    j = min(j, len(z["out"]) - 1)
    us = [_u(z, n, j, t) for n in m["names"]]
    o = z["out"][j]
    return None if o is None or None in us else [o, *us, m["qu"][int(z["ts"][j] // H) % 24]]


def _gstep(m: dict, z: dict, k: int, t: float, tp: float) -> float | None:
    """One hour of the grey-box model in its difference-equation form (greybox.io_form) from the room at k - 1, k."""
    us = [_gu(m, z, j, tt) for j, tt in ((k + 1, t), (k, t), (k - 1, tp))]
    if None in us:
        return None
    io = m["io"]
    return io["tr"] * t - io["det"] * tp + sum(sum(c * v for c, v in zip(io[w], u)) for w, u in zip(("lead", "mid", "lag"), us))


def _ok(m: dict | None) -> bool:
    return bool(m) and ("io" in m or _taus(m["beta"][0], m["beta"][1]) is not None)


def _step(m: dict, z: dict, k: int, t: float, tp: float) -> float | None:
    if "io" in m:
        return _gstep(m, z, k, t, tp)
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
    if "io" in m:
        u = _gu(m, z, k, t)
        return None if u is None else u[0] + (sum(g * v for g, v in zip(m["g"], u[1:-1])) + u[-1]) / m["p"]["ua"]
    p, b = len(m["names"]), m["beta"]
    o = z["out"][k]
    us = [_u(z, n, k, t) for n in m["names"]]
    if o is None or None in us or b[0] <= 0:
        return None
    return o + (sum((b[2 + i] + b[2 + p + i]) * u for i, u in enumerate(us)) + b[-1]) / b[0]


# --- grey box (stochastic two-node model, greybox.py) --------------------------------------------------------------

STOVE_AFTER = 9  # h: the detection stops once the room stops rising, a fire burns on (3-6 h)
GREY_DAYS = 28  # the Kalman fit's window: tau of 50-100 h needs several tau, and each likelihood is a full pass


def _gdata(z: dict, names: list[str], lo: int, hi: int) -> tuple[list, list, list]:
    """y, the inputs [To, sign x u_j] of hours [lo, hi) (relative inputs with the measured room, gaps held) and the
    hours the stove may burn (detected + STOVE_AFTER)."""
    y, rows, last, t = [], [], None, None
    for k in range(lo, hi):
        t = z["temp"][k] if z["temp"][k] is not None else t
        tk, tn = z["temp"][k], z["temp"][k + 1] if k + 1 < len(z["temp"]) else None
        y.append(None if tk is None or tn is not None and abs(tn - tk) >= JUMP else tk)  # a sensor jump: no measure
        row = [z["out"][k]] + [None if t is None else _u(z, n, k, t) for n in names]
        row = [v if v is None else (v * z["sign"].get(n, 1) if i else v) for i, (v, n) in enumerate(zip(row, ["out"] + names))]
        last = [v if v is not None else (last[i] if last else 0.0) for i, v in enumerate(row)]
        rows.append(last)
    st = z.get("stove2") or z["U"].get("stove")
    wide = _mask(st, hi, STOVE_AFTER)[lo:hi] if st else None
    return y, rows, wide


def _gfixed(z: dict, n: str, central_kw: float | None) -> float | None:
    """Known gain (kW per unit) of an input: 1 for a metered heater or the house's electricity, the buffer's circuit
    gain for the house."""
    if n.startswith("kw:") or n == "grid":  # electricity used in the house ends as heat in it
        return 1.0  # ponytail: the grid's share outside the zone (garage, pool pump) counts as heat
    return central_kw if n == "central" else None


def _grey(z: dict, lo: int, hi: int, central_kw: float | None = None, names: list[str] | None = None,
          x0: dict | None = None) -> dict | None:
    """Kalman / maximum-likelihood fit of the zone on hours [lo, hi) (the last GREY_DAYS). The model dict carries
    what _gstep, equilibrium and the payload need; Qu's hour-of-day habit stands for the unknown heat ahead."""
    lo = max(lo, hi - GREY_DAYS * 24)
    if names is None:
        # the stove is not an input: Qu takes it, free to jump in the stove hours (its detection lags and stops early)
        names = [n for n in z["U"] if z["kind"][n] in ("central", "sun", "source", "opening", "grid")
                 and sum(1 for k in range(lo, hi) if z["U"][n][k]) >= MIN_ACTIVE]
    y, u, wide = _gdata(z, names, lo, hi)
    if sum(v is not None for v in y) < MIN_HOURS:
        return None
    fixed = [_gfixed(z, n, central_kw) for n in names]
    f = G.fit(y, u, fixed, start=x0, wide=wide)
    p, gains = f["p"], f["gains"]
    _, xs, ps = G.kalman(p, gains, y, u, keep=True, wide=wide)
    qu = hour_profile(z["ts"][lo:hi], [x[2] for x in xs], lambda t: int(t // H) % 24, GREY_DAYS)
    signed = [gn * z["sign"].get(n, 1) for gn, n in zip(gains, names)]
    return {"names": names, "g": signed, "gains": gains, "p": p, "anchored": f["anchored"], "nll": f["nll"],
            "qu": [v or 0.0 for v in qu], "sd": G.forecast_sd(p, gains, ps[-1], HORIZON),
            "io": G.io_form(p, signed), "lo": lo, "xs": [x[2] for x in xs], "flag": [x[3] for x in xs]}


def _house_zones(cfg: dict) -> list[dict]:
    """The zones the central circuit heats: its own zone and the rooms with a radiator valve.
    ponytail: a valve means the circuit's radiators; a zone list in the options if a house breaks the rule."""
    c = (cfg.get("central") or {}).get("zone")
    return [zz for zz in cfg["zones"] if zz["name"] == c or "heating" in zz.get("sources", {}).values()]


def house_series(g: dict, cols: dict, cfg: dict) -> dict | None:
    """The whole circuit-heated house as one zone: mean of its rooms (each as its offset to its own mean, so a missing
    room does not jump the mean), inputs the circuit, the stove, the sun and the unmetered electricity."""
    zs = [cols[f"num:{zz['temp']}"] for zz in _house_zones(cfg)]
    if len(zs) < 1 or not g.get("central"):
        return None
    mean = [sum(v for v in s if v is not None) / max(sum(v is not None for v in s), 1) for s in zs]
    base = sum(mean) / len(mean)
    temp = []
    for k in range(g["n"]):
        dev = [s[k] - m for s, m in zip(zs, mean) if s[k] is not None]
        temp.append(base + sum(dev) / len(dev) if len(dev) * 2 >= len(zs) else None)
    own = {e: kind for zz in _house_zones(cfg) for e, kind in zz.get("sources", {}).items() if kind == "kw"}
    z = zone_series(g, {"num:house": temp} | {f"kw:{e}": cols[f"kw:{e}"] for e in own}, {"temp": "house", "sources": own})
    if g.get("grid"):
        z["U"]["grid"], z["kind"]["grid"] = g["grid"], "grid"
    return z


def _house(g: dict, cols: dict, cfg: dict, lo: int, hi: int) -> dict | None:
    """Energy balance of the house: the circuit's kW/K from the buffer, then the grey box with that gain fixed.
    Reports UA, C, tau, the sun's aperture and the energies over the fit window (kWh)."""
    z = house_series(g, cols, cfg)
    if z is None:
        return None
    buf = None
    if g.get("buffer"):
        circ = [None if None in (f, fl, t) else f * max(fl - t, 0) for f, fl, t in zip(g["central"], g["flow"], z["temp"])]
        buf = G.buffer_gain(g["buffer"], g["burner_kw"], circ, g["solar"], g["buffer_kwh_k"])
    m = _grey(z, lo, hi, buf["k"] if buf else None)
    if m is None:
        return None
    p, lo = m["p"], m["lo"]
    names, gains = m["names"], m["g"]
    rng = range(lo, hi)

    def kwh(series, gain=1.0):
        return round(gain * sum(series[k] or 0.0 for k in rng), 1)

    gain = dict(zip(names, gains))
    fire = dict(zip(rng, _mask(m["flag"], len(m["flag"]), 3)))  # detected or unexplained jumps, 3 h on
    qu = dict(zip(rng, m["xs"]))
    loss = sum(p["ua"] * (z["temp"][k] - z["out"][k]) for k in rng if z["temp"][k] is not None and z["out"][k] is not None)
    e = {"loss": round(loss, 1), "oil": kwh(g["burner_kw"]) if g.get("burner_kw") else None,
         "circuit": kwh([_u(z, "central", k, z["temp"][k] or 20) for k in range(g["n"])], gain.get("central", 0)),
         "grid": kwh(g["grid"], gain.get("grid", 0)) if g.get("grid") else None, "sun": kwh(g["sun"], gain.get("sun", 0)),
         "stove": round(sum(qu[k] for k in rng if fire[k]), 1), "other": round(sum(qu[k] for k in rng if not fire[k]), 1)}
    tau, fast = G.taus(p)
    m.pop("flag")
    return {"ua": round(p["ua"] * 1000), "ci": round(p["ci"], 2), "cm": round(p["cm"], 1), "c": round(p["ci"] + p["cm"], 1),
            "tau": round(tau, 1), "tau_fast": round(fast, 2), "gains": {n: round(v, 3) for n, v in gain.items()},
            # comparable without any power known (RoomMind's way): K/h lost at 10 K from outdoors
            "loss_k_per_h_10k": round(10 / tau, 2), "kw": bool(buf or g.get("grid")),
            "buffer": buf and {k: round(v, 3) for k, v in buf.items()}, "hours": hi - lo, "kwh": e,
            "zones": [zz["name"] for zz in _house_zones(cfg)], "model": {k: v for k, v in m.items() if k != "xs"}}


def house_heat(g: dict, cols: dict, cfg: dict, m: dict, hours: int = 7 * 24) -> list[float | None]:
    """The stove and other unknown heat (kW) of the last hours: the filtered Qu."""
    z = house_series(g, cols, cfg)
    if z is None:
        return [None] * hours
    lo = max(0, g["n"] - hours)
    y, u, wide = _gdata(z, m["names"], lo, g["n"])
    _, xs, _ = G.kalman(m["p"], m["gains"], y, u, keep=True, wide=wide)
    out = [max(x[2], 0.0) for x in xs]
    return [None] * (hours - len(out)) + out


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
        if zone.get("schedule"):
            keys.add(f"on:{zone['schedule']}")
    if b := cfg.get("buffer"):
        keys |= {f"on:{b['burner']}"} | {f"num:{e}" for e in b["probes"] + [b.get("pump"), b.get("collector")] if e}
    if cfg.get("grid"):
        keys.add(f"kw:{cfg['grid']}")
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
    g = {"n": n, "ts": [t0 + k * step for k in range(n)], "out": cols[_outdoor_key(cfg)], "central": frac,
         "flow": cols[f"num:{c['flow']}"] if c else None, "stove": stove, "sun": sun_series(t0, n, step, lat, lon, cloud)}
    # the grey box's stove hours (masked from its likelihood): stricter on the circuit, so that the morning warm-ups,
    # which tell the most about the inertia, stay in. ponytail: the ARX keeps the older detection (better on the Salon)
    g["stove2"] = detect_stove(cols[f"num:{s['probe']}"], frac, both=True) if s and "probe" in s else stove
    if (b := cfg.get("buffer")) and all(f"num:{e}" in cols for e in b["probes"]):
        probes = [cols[f"num:{e}"] for e in b["probes"]]
        g["burner_kw"] = [None if v is None else v * b["kw"] for v in cols[f"on:{b['burner']}"]]
        g["buffer"] = [None if None in v else sum(v) / len(v) for v in zip(*probes)]
        g["buffer_kwh_k"] = float(b.get("litres", 1000.0)) * G.WATER_KWH_K_L
        pump, coll, bot = (cols.get(f"num:{e}") if e else None for e in (b.get("pump"), b.get("collector"), b.get("bottom")))
        # solar proxy: pump % x (collector - buffer bottom)
        g["solar"] = [None if None in (p, c, t) else p / 100 * max(c - t, 0) for p, c, t in zip(pump, coll, bot)] \
            if pump and coll and bot else [0.0] * n
    if cfg.get("grid"):  # the house's electricity less the zones' own metered heaters: appliances, unmetered heaters
        own = [cols[f"kw:{e}"] for zz in cfg["zones"] for e, kind in zz.get("sources", {}).items() if kind == "kw"]
        g["grid"] = [None if v is None else max(v - sum(o[k] or 0 for o in own), 0.0) for k, v in enumerate(cols[f"kw:{cfg['grid']}"])]
    return g


def zone_series(g: dict, cols: dict, zone: dict, temps: dict | None = None) -> dict:
    """The series of one zone: temp, out, U, R, sign (+1 heat, -1 opening, 0 free) and kind of each input.
    Only the zone's own sources: another zone's source would look significant by confounding."""
    z = {"temp": cols[f"num:{zone['temp']}"], "out": g["out"], "U": {}, "R": {}, "sign": {}, "kind": {}, "mask": None,
         "ts": g["ts"], "stove2": g.get("stove2")}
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


def analyse(cols: dict, cfg: dict, t0: float, lat: float, lon: float, labels: dict | None = None, grey: bool = True,
            progress=None) -> dict:
    """The fit of every zone from hourly columns starting at t0. See the contract for the report. With grey, a
    Kalman grey box competes with the ARX per zone (the lower 24 h free-run error on the held-out week wins) and
    reports["_house"] is the energy balance of the circuit-heated house."""
    labels = labels or {}
    label = lambda nm: labels.get(nm.split(":", 1)[-1], nm.split(":", 1)[-1])  # noqa: E731
    g = globals_(cols, cfg, t0, H, lat, lon)
    n = g["n"]
    temps = {zz["name"]: cols[f"num:{zz['temp']}"] for zz in cfg["zones"]}
    reports = {}
    for i, zone in enumerate(cfg["zones"]):
        if progress:  # (done fraction, zone name) for a progress bar
            progress(i / (len(cfg["zones"]) + grey), zone["name"])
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
            "stove": "masked" if fit["mask"] else "input", "effects": effects, "model": m, "kind": "arx"})
        if grey:
            _pick_grey(rep, z, fit, n, held, label)
    if grey:
        if progress:
            progress(len(cfg["zones"]) / (len(cfg["zones"]) + 1), "_house")
        reports["_house"] = _house(g, cols, cfg, 0, n)
    return reports


def _pick_grey(rep: dict, z: dict, fit: dict, n: int, held: bool, label) -> None:
    """Fit the grey box on the same hours as the ARX, compare both on the same free runs (held-out week when there is
    one) and keep the grey box when its 24 h error is lower; refitted then on every hour, warm-started."""
    hi = n - HOLDOUT if held else n
    gm = _grey(z, 0, hi)
    if gm is None:
        return
    starts = _starts(z, n - HOLDOUT, n, 2, HORIZON) if held else _starts(z, 0, hi, 6, HORIZON)
    e_arx, e_grey = backtest(fit["m"], z, starts), backtest(gm, z, starts)
    rep["err24_arx"], rep["err24_grey"] = (None if e[23] is None else round(e[23], 2) for e in (e_arx, e_grey))
    if e_grey[23] is None or e_arx[23] is not None and e_grey[23] >= e_arx[23]:
        return
    if held:
        gm = _grey(z, 0, n, names=gm["names"], x0=gm) or gm
    gm.pop("xs"), gm.pop("flag")
    p = gm["p"]
    tau, fast = G.taus(p)
    err = [e if e is not None else s for e, s in zip(e_grey, gm["sd"])]
    e24 = err[23]
    effects = []
    rows = range(gm["lo"], n)
    for nm, gn in zip(gm["names"], gm["g"]):
        typical = _p95([abs(_u(z, nm, k, z["temp"][k]) or 0) for k in rows if z["temp"][k] is not None])
        # K/h of the whole zone (air + mass) at a typical full input; kW when the model has a measured anchor
        effects.append({"name": nm, "label": label(nm), "kind": z["kind"][nm], "k": round(gn * typical / (p["ci"] + p["cm"]), 3),
                        "t": None, "kw": round(gn * typical, 2) if gm["anchored"] else None})
    rep.update({"kind": "grey", "tau": round(tau, 1), "tau_fast": round(fast, 1), "tau_rel_se": None, "sigma": round(p["se"], 3),
                "err": [round(e, 3) for e in err], "err24": round(e24, 2), "stove": "input", "effects": effects,
                "quality": "C" if tau > 300 or e24 >= 1 else "A" if e24 < 0.5 else "B", "model": gm,
                "ua": round(p["ua"] * 1000) if gm["anchored"] else None,
                "none": [x for x in rep["none"] if x["name"] not in gm["names"]]})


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
    hm = (reports.get("_house") or {}).get("model")
    if hm:  # the stove and other unknown heat of the house (kW): filtered over the last day, habit ahead
        result["heat_kw"] = {"ts": ts[-24:] + fts, "kw": house_heat(g, cols, cfg, hm, 24)
                             + [max(hm["qu"][int(t // H) % 24], 0.0) for t in fts]}
    for zone in order:
        name, rep = zone["name"], reports.get(zone["name"]) or {}
        m = rep.get("model")
        if not _ok(m):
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


# --- what if: the house's tonight and tomorrow morning under a schedule of the circuit, with or without the stove ---

EVENING = 21  # h: the evening setback starts. ponytail: the usual program's hour, an option if a house differs


def _house_start(g: dict, cols: dict, cfg: dict, m: dict) -> tuple[dict, list[float]]:
    """The house series and its state [Ti, Tm, Qu] at the start of the first hour after the data (filtered on 7 days)."""
    z = house_series(g, cols, cfg)
    lo = max(m["lo"], g["n"] - 7 * 24)
    y, u, wide = _gdata(z, m["names"], lo, g["n"])
    _, xs, _ = G.kalman(m["p"], m["gains"], y, u, keep=True, wide=wide)
    ad, bd, _, _, _ = G.discretise(m["p"], m["gains"])
    x = xs[-1][:3]
    return z, [sum(a * v for a, v in zip(ad[i], x)) + sum(b * v for b, v in zip(bd[i], u[-1])) for i in range(3)]


def house_whatif(z: dict, x0: list[float], m: dict, fut: dict, caps: list[float], target: float,
                 stove: bool = True) -> tuple[list[float], list[float]]:
    """The house's hour means and the circuit's kWh over fut's hours. The circuit is a thermostat to `target` bounded
    by caps[j] (0 off, 1 free, a part of the hour); the unknown heat follows its hour-of-day habit, without the stove
    capped at its usual level (the median hour). fut: ts, out, sun, flow, habit (input name -> hourly list)."""
    ad, bd, _, c, d = G.discretise(m["p"], m["gains"])
    names, gains = m["names"], m["gains"]
    base = median(m["qu"])
    x, temps, kwh = list(x0), [], []
    for j, t in enumerate(fut["ts"]):
        q = m["qu"][int(t // H) % 24]
        x[2] = max(q if stove else min(q, base), 0.0)

        def row(frac):
            r = [fut["out"][j]]
            for nm in names:
                if nm == "central":
                    r.append(frac * max(fut["flow"] - x[0], 0.0))
                elif nm == "sun":
                    r.append(fut["sun"][j])
                else:
                    r.append(fut["habit"].get(nm, [0.0] * len(fut["ts"]))[j])
            return r

        def mean(r):
            return sum(a * v for a, v in zip(c, x)) + sum(a * v for a, v in zip(d, r))

        frac = 0.0
        if "central" in names and caps[j] > 0:
            y0, y1 = mean(row(0.0)), mean(row(1.0))
            frac = min(max((target - y0) / (y1 - y0), 0.0), caps[j]) if y1 > y0 else 0.0
        r = row(frac)
        temps.append(mean(r))
        kwh.append(gains[names.index("central")] * r[1 + names.index("central")] if "central" in names else 0.0)
        x = [sum(a * v for a, v in zip(ad[i], x)) + sum(b * v for b, v in zip(bd[i], r)) for i in range(3)]
    return temps, kwh


PREHEAT_MAX = 6.0  # h: never start a room's heating earlier than this before its comfort block


def comfort_block(set_f: list, on_f: list | None = None) -> tuple[int, int | None, float] | None:
    """The next comfort block in the projected hours: (start index, index where the block before it ended or None,
    comfort °C). From a schedule helper's on/off habit when there is one, else from the setpoint's steps (a rise of at
    least 0.5 K starts a block, like an eco 18 -> comfort 20 schedule). None without a block ahead."""
    known = [v for v in set_f if v is not None]
    if on_f is not None:
        comfort = [bool(v and v >= 0.5) for v in on_f]
        temp = max([v for v, c in zip(set_f, comfort) if c and v is not None] or known or [None])
    else:
        if not known or max(known) - min(known) < 0.5:
            return None
        temp = max(known)
        comfort = [v is not None and v >= temp - 0.25 for v in set_f]
    start = next((j for j in range(1, len(comfort)) if comfort[j] and not comfort[j - 1]), None)
    if start is None or temp is None:
        return None
    end = max((j for j in range(1, start) if comfort[j - 1] and not comfort[j]), default=None)
    return start, end, temp


def _hm(v) -> float:
    """"HH:MM" or "HH:MM:SS" (a time selector) -> hours."""
    h, m = str(v).split(":")[:2]
    return int(h) + int(m) / 60


def wake_hour(cfg: dict, weekend: bool) -> float:
    """The wake-up hour (h): the internal schedule's start for this day type, else `cfg["wake"]` (default 07:30)."""
    sch = cfg.get("schedule") or {}
    if sch.get("enabled") and len(sch.get("weekend" if weekend else "weekday") or []) == 2:
        return _hm(sch["weekend" if weekend else "weekday"][0])
    return _hm(cfg.get("wake", "07:30"))


def advice(cols: dict, cfg: dict, t0: float, reports: dict, pr: dict, lat: float, lon: float, hour_of,
           wake: float = 7.5, cold: float = 17.0, weekday_of=None) -> dict:
    """What the inertia says for tonight: the latest restart of the circuit that keeps the usual temperature at the
    wake-up hour (with and without the stove), the circuit's kWh the stove saves, and per reliable room its minimum
    before the wake-up, whether it falls under `cold`, and the hours until it is back within 0.5 K of its setpoint."""
    fts, out = pr["ts"], {"zones": {}}
    n_h = len(next(iter(cols.values())))
    hts = [t0 + k * H for k in range(n_h)]
    zones = {zz["name"]: zz for zz in cfg["zones"]}
    weekday_of = weekday_of or (lambda ts: time.gmtime(ts).tm_wday)
    own = cfg.get("schedule") or {}

    def block(name: str, zp: dict):
        sch = zones.get(name, {}).get("schedule")
        on = None
        if sch and f"on:{sch}" in cols:
            prof = hour_profile(hts, cols[f"on:{sch}"], hour_of, 7)  # ponytail: a daily habit of a weekly schedule
            on = [prof[hour_of(t)] for t in fts]
        elif not sch and own.get("enabled"):
            # the internal schedule; ponytail: judged at the middle of each forecast hour
            def at(t):
                s, e = own["weekend" if weekday_of(t) >= 5 else "weekday"]
                return 1.0 if _hm(s) <= hour_of(t) + 0.5 < _hm(e) else 0.0
            on = [at(t) for t in fts]
        return comfort_block(zp["set"], on)

    c = (cfg.get("central") or {}).get("zone")
    cb = block(c, pr["zones"][c]) if c in pr["zones"] else None
    # the house's target hour: the central room's next comfort block, else the wake-up hour
    w = cb[0] if cb else next((j for j, t in enumerate(fts) if hour_of(t) == int(wake)), None)
    wh = hour_of(fts[w]) if w is not None else int(wake)
    for name, zp in pr["zones"].items():
        rep = reports.get(name) or {}
        if rep.get("quality") not in ("A", "B"):
            continue
        out["zones"][name] = zadv = {"tau": rep.get("tau")}
        blk = block(name, zp)
        k = next((e["k"] for e in rep.get("effects", []) if e["name"] == zp.get("main")), None)
        if blk and k and k > 0 and name != c:
            # the heat the room lacks at the block's start with its setpoint held low until then, made up at the main
            # source's full rate. ponytail: linear warm-up, the losses while heating ignored (a few % of a short lead)
            s0 = blk[0]
            before = zp["temp"][s0]
            lead = min(max((blk[2] - before) / k, 0.0), PREHEAT_MAX) if before is not None else None
            if lead is not None:
                zadv.update({"start": fts[s0], "comfort": round(blk[2], 1), "lead_h": round(lead, 2),
                             "preheat": fts[s0] - lead * H})
        if w is None:
            continue
        night = [(v, t) for v, t in zip(zp["temp"][1:w + 2], fts) if v is not None]
        lo_ = min(night) if night else (None, None)
        back = next((j for j, (v, s) in enumerate(zip(zp["temp"], [zp["set"][0]] + list(zp["set"])))
                     if s is not None and v is not None and abs(v - s) <= 0.5), None) if any(zp["set"]) else None
        zadv.update({"min": lo_[0] and round(lo_[0], 1), "at": lo_[1], "cold": lo_[0] is not None and lo_[0] < cold,
                     "back_h": back})
    h = reports.get("_house") or {}
    m = h.get("model")
    if not m or not h.get("tau") or h["tau"] >= 500 or w is None or "central" not in m["names"]:
        return out
    g = globals_(cols, cfg, t0, H, lat, lon)
    if house_series(g, cols, cfg) is None:  # no room left on the circuit (options changed since the fit)
        return out
    z, x0 = _house_start(g, cols, cfg, m)
    ts = g["ts"]
    hist = [v for v, t in zip(z["temp"][-7 * 24:], ts[-7 * 24:]) if v is not None and hour_of(t) == wh]
    if not hist:
        return out
    target = median(hist)
    hot = [f for f, fr in list(zip(g["flow"], g["central"]))[-7 * 24:] if f is not None and fr and fr > 0.5]
    fut = {"ts": fts[:w + 1], "out": pr["out"], "sun": pr["sun"], "flow": median(hot) if hot else 35.0,
           "habit": {nm: [(hour_profile(ts, z["U"][nm], hour_of, 7)[hour_of(t)] or 0.0) for t in fts[:w + 1]]
                     for nm in m["names"] if nm not in ("central", "sun")}}
    eve = cb[1] if cb and cb[1] is not None else max([j for j in range(w) if hour_of(fts[j]) == EVENING] or [0])

    def run(r: float, stove: bool):  # off from the evening to r (hours after fts[0], quarter hours)
        caps = [1.0 if j < eve or j >= r else 0.0 if j + 1 <= r else (j + 1 - r) for j in range(w + 1)]
        return house_whatif(z, x0, m, fut, caps, target, stove)

    res = {}
    for stove in (True, False):
        best = eve
        for q in range(eve * 4, w * 4 + 1):  # the latest restart that still makes the wake-up hour
            if run(q / 4, stove)[0][w] >= target - 0.2:
                best = q / 4
        temps, kwh = run(best, stove)
        res[stove] = (best, temps, kwh)
    (r1, t1, k1), (r0, t0_, k0) = res[True], res[False]
    holds = next((fts[j] for j in range(eve, w + 1) if run(w + 1, True)[0][j] < target - 0.5), None)
    out.update({"target": round(target, 1), "wake": fts[w], "restart": fts[0] + r1 * H, "restart_nostove": fts[0] + r0 * H,
                "wake_temp": round(t1[w], 1), "holds_until": holds, "stove_kwh": round(sum(k0) - sum(k1), 1)})
    return out


if __name__ == "__main__":
    import random

    random.seed(1)
    # the sun: Nantes, 21 June, highest of the day ~ 90 - 47.22 + 23.44
    noon = max(sun_elevation(datetime(2026, 6, 21, 10, tzinfo=timezone.utc).timestamp() + mn * 60, 47.22, -1.55) for mn in range(240))
    assert abs(noon - 66.2) < 0.5, noon
    assert means([(0, 1.0), (1800, 3.0)], 0, 1) == [2.0]
    assert means([(0, 1.0), (900, None)], 0, 1) == [None]
    assert detect_stove([18, 19, 19.5, 19.6, 19.6], [0, 0, 0, 0, 0]) == [1.0, 1.0, 0.0, 0.0, 0.0]

    # 30 winter days of a two-node room (air + heavy mass, slow tau 44 h). The central circuit (flow 45 - out) is a
    # thermostat for 20 by day and 18 at night, drawn from a 1000 L buffer that a 25 kW burner keeps at 50-60 with hot
    # water draws morning and evening; the stove burns most evenings (3-6 h, 5-8 kW) and stops the circuit (the -2 K
    # offset), the sun warms at noon, an electric heater (kW) at night, appliances give 0.3 kW. Noise 0.03 K.
    # The flow probe stays warm when the pump stops (in the boiler room, like the real one).
    n = 30 * 24
    ca, cm, hm, ua = 3.0, 7.0, 1.0, 0.25  # kWh/K, kWh/K, kW/K, kW/K: air + furniture, walls; taus 45 h and 1.9 h
    ta = tm = 19.0
    tb, burn = 55.0, False
    T, OUT, FRAC, FLOW, FLOOR, BUF, BURN, GRID, STOVE = [], [], [], [], [], [], [], [], []
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp()
    fire = {}
    for d in range(31):
        fire[d] = (random.random() < 0.75, 17 + random.randint(0, 2), random.randint(3, 6), random.uniform(5, 8))
    for k in range(n):
        h = k % 24
        o = 4 + 4 * math.sin(2 * math.pi * (h - 9) / 24) + 3 * math.sin(k / 80)
        lit, start, dur, kw = fire[k // 24]
        st = 1.0 if lit and start <= h < start + dur else 0.0
        fl = 45 - o
        sp = 20.0 if 6 <= h < 22 else 18.0
        fkw = 1.0 if 2 <= h < 6 else 0.0
        draw = 6.0 if h in (7, 20) else 0.1  # kW: hot water draws, losses
        s = sun(t0 + k * H + 1800, 47.2, -1.55, 30)
        acc_t = acc_f = acc_b = acc_tb = 0.0
        for _ in range(12):  # 5 min sub-steps, on/off thermostat and burner; hour means recorded, like the recorder's
            fr = 0.0 if st else float(ta < sp)
            qc = fr * 0.4 * max(fl - ta, 0)
            burn = tb < 50 or (burn and tb < 60)
            tb += (25.0 * burn - qc - draw) / (1000 * G.WATER_KWH_K_L) / 12
            q = qc + st * kw + s * 1.5 + 0.3
            ta, tm = ta + (hm * (tm - ta) + ua * (o - ta) + q + fkw) / ca / 12, tm + hm * (ta - tm) / cm / 12
            acc_t, acc_f, acc_b, acc_tb = acc_t + ta / 12, acc_f + fr / 12, acc_b + burn / 12, acc_tb + tb / 12
        T.append(acc_t), OUT.append(o), FRAC.append(acc_f), FLOW.append(fl if acc_f else 30.0), FLOOR.append(fkw)
        BUF.append(acc_tb), BURN.append(acc_b), GRID.append(fkw + 0.3 + random.gauss(0, 0.05)), STOVE.append(st * kw)
    T = [v + random.gauss(0, 0.03) for v in T]
    cols = {"num:sensor.out": OUT, "heating:climate.c": FRAC, "num:sensor.flow": FLOW, "num:sensor.probe": T,
            "cloud:weather.w": [30] * n, "kw:sensor.floor": FLOOR, "num:sensor.other": [v + random.gauss(0, 0.3) for v in OUT],
            "setpoint:climate.c": [20.0 if 6 <= k % 24 < 22 else 18.0 for k in range(n)], "on:binary_sensor.burner": BURN,
            "num:sensor.pu_top": [v + 3 for v in BUF], "num:sensor.pu_bottom": [v - 3 for v in BUF], "kw:sensor.papp": GRID}
    cfg = {"outdoor": "sensor.out", "weather": "weather.w", "stove": {"probe": "sensor.probe"},
           "central": {"climate": "climate.c", "flow": "sensor.flow", "zone": "Room"},
           "buffer": {"burner": "binary_sensor.burner", "kw": 25.0, "probes": ["sensor.pu_top", "sensor.pu_bottom"]},
           "grid": "sensor.papp",
           "zones": [{"name": "Room", "temp": "sensor.probe", "setpoint": "climate.c", "sources": {"sensor.floor": "kw"}, "openings": []},
                     {"name": "Other", "temp": "sensor.other", "setpoint": None, "sources": {}, "openings": []}]}
    true_tau = G.taus({"ci": ca, "cm": cm, "him": hm, "ua": ua})[0]
    assert columns(cfg) == set(cols), columns(cfg) ^ set(cols)
    g = globals_(cols, cfg, t0, H, 47.2, -1.55)
    assert 30 <= sum(g["stove"]) <= 30 * 6, sum(g["stove"])
    started = time.time()
    steps = []
    reps = analyse(cols, cfg, t0, 47.2, -1.55, progress=lambda f, z: steps.append((f, z)))
    assert [z for _, z in steps] == [z["name"] for z in cfg["zones"]] + ["_house"] and steps[0][0] == 0 and steps[-1][0] < 1, steps  # the bar moves forward
    rep, house = reps["Room"], reps["_house"]
    print(f"analyse {time.time() - started:.0f} s; true tau {true_tau:.1f}; Room {rep['kind']} tau {rep['tau']} err24 "
          f"arx {rep.get('err24_arx')} grey {rep.get('err24_grey')}; house", {k: v for k, v in house.items() if k != "model"})
    assert rep["state"] == "ready" and rep["held_out"], rep
    assert abs(house["tau"] / true_tau - 1) < 0.15, house["tau"]
    assert abs(house["buffer"]["k"] / 0.4 - 1) < 0.15, house["buffer"]
    assert abs(house["ua"] / 250 - 1) < 0.2, house["ua"]
    unknown = house["kwh"]["stove"] + house["kwh"]["other"]  # the stove is the only unknown heat here
    assert abs(unknown / sum(STOVE[house["model"]["lo"]:]) - 1) < 0.25, (house["kwh"], sum(STOVE))
    assert "central" in {e["kind"] for e in rep["effects"]}, rep["effects"]
    assert rep["err24"] < 1.0, rep["err24"]  # random stove evenings the forecast cannot know
    print(rep["err"][:6], rep["err24"], rep["effects"], rep["stove"])
    pr = project(cols, cfg, t0, reps, [], 47.2, -1.55, hour_of=lambda ts: int(ts // H) % 24)
    assert len(pr["heat_kw"]["kw"]) == 24 + HORIZON, pr["heat_kw"]
    room = pr["zones"]["Room"]
    assert len(room["temp"]) == HORIZON + 1 and room["main"] == "central", room
    # by day, away from the stove evenings, the emulated thermostat holds about 20
    day = [v for v, t in zip(room["temp"][1:], pr["ts"]) if 9 <= int(t // H) % 24 < 17]
    assert all(abs(v - 20) < 0.6 for v in day), day
    adv = advice(cols, cfg, t0, reps, pr, 47.2, -1.55, lambda ts: int(ts // H) % 24)
    print("advice", {k: v for k, v in adv.items() if k != "zones"}, adv["zones"])
    assert adv["restart"] <= adv["restart_nostove"] or adv["stove_kwh"] >= 0, adv
    assert adv["stove_kwh"] > 0 and abs(adv["wake_temp"] - adv["target"]) <= 0.3, adv
    assert adv["wake"] - 24 * H < adv["restart"] <= adv["wake"], adv
    assert comfort_block([18, 18, 20, 20, 18, 18, 20], None) == (2, None, 20)
    assert comfort_block([20, 18, 18, 20], None) == (3, 1, 20)
    assert comfort_block([19.5] * 5, None) is None
    assert comfort_block([18, 18, 18, 20], [0, 0, 1, 1]) == (2, None, 20)
    sched = {"enabled": True, "weekday": ["05:30", "21:00"], "weekend": ["06:00", "22:00"]}
    assert wake_hour({"schedule": sched}, False) == 5.5 and wake_hour({"schedule": sched}, True) == 6.0
    assert wake_hour({}, False) == 7.5 and wake_hour({"wake": "06:15", "schedule": {"enabled": False}}, True) == 6.25
    # the internal schedule gives the comfort block of a room without a helper: a Monday, setpoint flat 19
    cfg3 = dict(cfg, schedule=sched, central=dict(cfg["central"], zone=None))
    mon = lambda ts: 0  # noqa: E731
    adv3 = advice(cols, cfg3, t0, reps, pr, 47.2, -1.55, lambda ts: int(ts // H) % 24, weekday_of=mon)["zones"]["Room"]
    assert int(adv3["start"] // H) % 24 == 5, adv3  # 05:30 starts the block in the hour 5 slot
    # the comfort step of a room that is not the central circuit's: its heating starts ahead of it
    cfg2 = dict(cfg, central=dict(cfg["central"], zone=None))
    room2 = advice(cols, cfg2, t0, reps, pr, 47.2, -1.55, lambda ts: int(ts // H) % 24)["zones"]["Room"]
    print("preheat", room2)
    assert 0 < room2["lead_h"] <= PREHEAT_MAX and room2["comfort"] == 20.0 and room2["preheat"] < room2["start"], room2
    # a fit saved as JSON (restart) projects and advises the same
    import json
    reps_j = json.loads(json.dumps(reps))
    pr_j = project(cols, cfg, t0, reps_j, [], 47.2, -1.55, hour_of=lambda ts: int(ts // H) % 24)
    assert pr_j["zones"]["Room"]["temp"] == room["temp"], "saved fit projects differently"
    assert advice(cols, cfg, t0, reps_j, pr_j, 47.2, -1.55, lambda ts: int(ts // H) % 24)["restart"] == adv["restart"]
    few = {k: v[:60] for k, v in cols.items()}
    assert analyse(few, cfg, t0, 47.2, -1.55, grey=False)["Room"]["state"] == "learning"
    print("ok tau", rep["tau"], "fast", rep["tau_fast"], "err24", rep["err24"], rep["quality"], "stove", rep["stove"],
          {e["label"]: e["k"] for e in rep["effects"]}, "none", [e["label"] for e in rep["none"]])
