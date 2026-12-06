"""Stochastic grey-box model of a zone (Bacher & Madsen 2011 TiTe-like, Rouchier 2018), without Home Assistant.

States: Ti (air and light interior), Tm (heavy mass), Qu (unknown heat in kW: stove, people, cooking; random walk).
    Ci dTi = (Him (Tm - Ti) + UA (To - Ti) + sum g_j u_j + Qu) dt + si dw
    Cm dTm = Him (Ti - Tm) dt
    dQu    = sq dw,          y = Ti + e,  e ~ N(0, se^2)
Hours, kWh/K, kW/K, kW. u_j are inputs in kW (gain fixed, e.g. 1 for a measured electric heater, or the circuit's
kW/K from the buffer balance) or proxies whose gain is fitted (sun, a room's share of the circuit). Parameters by
maximum likelihood (Kalman filter innovations), Nelder-Mead on log-parameters. Without any fixed-gain input the
scale is free: Ci is fixed at 1 and only time constants mean something.
ponytail: every gain enters the air node (a floor heats the mass first); per-step exact discretisation of a
state-dependent input (circuit x (flow - Ti)) replaced by the measured room temperature; the process noise is
Brownian (Qu's step is wider in the stove hours).
"""

from __future__ import annotations

import math

BUFFER_KWH_K = 1.163  # kWh per K of a 1000 L buffer (mean of its probes)
HUBER = 3.0  # innovations beyond 3 sigma count linearly (robust likelihood) and open Qu's wide step
BURNER_KW = 25.0  # single-stage oil burner, fuel input Hi (De Dietrich SFC 1025 FF): all of it goes to the buffer


# --- small matrices -----------------------------------------------------------------------------------------------

def _mm(a, b):
    return [[sum(x * y for x, y in zip(r, c)) for c in zip(*b)] for r in a]


def _expm(a):
    """exp(a) by scaling and squaring a Taylor series (small, well-scaled matrices)."""
    n = len(a)
    norm = max(sum(abs(v) for v in r) for r in a)
    s = max(0, int(math.ceil(math.log2(norm / 0.25))) if norm > 0.25 else 0)
    a = [[v / 2 ** s for v in r] for r in a]
    out = [[float(i == j) for j in range(n)] for i in range(n)]
    term = [r[:] for r in out]
    for k in range(1, 12):
        term = [[v / k for v in r] for r in _mm(term, a)]
        out = [[x + y for x, y in zip(r, t)] for r, t in zip(out, term)]
    for _ in range(s):
        out = _mm(out, out)
    return out


def discretise(p: dict, gains: list[float], dt: float = 1.0):
    """The model over one hour with inputs held (To then u_j): x[k+1] = Ad x[k] + Bd u[k], and the hour's MEAN room
    temperature (what the recorder gives) y[k] = c x[k] + d u[k] (d: the air's quick answer within the hour).
    Qd by Van Loan. ponytail: the noise inside the hour mean is left to se."""
    ci, cm, him, ua = p["ci"], p["cm"], p["him"], p["ua"]
    a = [[-(him + ua) / ci, him / ci, 1 / ci], [him / cm, -him / cm, 0.0], [0.0, 0.0, 0.0]]
    b = [[ua / ci] + [g / ci for g in gains], [0.0] * (1 + len(gains)), [0.0] * (1 + len(gains))]
    eye = lambda i: [float(i == j) for j in range(3)]  # noqa: E731
    big = [a[i] + eye(i) + [0.0] * 3 for i in range(3)] + [[0.0] * 6 + eye(i) for i in range(3)] + [[0.0] * 9 for _ in range(3)]
    e = _expm([[v * dt for v in r] for r in big])
    ad, phi1, phi2 = [r[:3] for r in e[:3]], [r[3:6] for r in e[:3]], [r[6:] for r in e[:3]]
    bd = _mm(phi1, b)
    c = [v / dt for v in phi1[0]]
    d = [v / dt for v in _mm(phi2, b)[0]]
    q = [[p["si"] ** 2, 0, 0], [0, 1e-8, 0], [0, 0, p["sq"] ** 2]]
    vl = _expm([[v * dt for v in r] for r in
                [[-x for x in a[i]] + q[i] for i in range(3)] + [[0.0] * 3 + [a[j][i] for j in range(3)] for i in range(3)]])
    f22t = [[vl[3 + j][3 + i] for j in range(3)] for i in range(3)]  # (F22)^T
    qd = _mm(f22t, [r[3:] for r in vl[:3]])
    qd = [[(qd[i][j] + qd[j][i]) / 2 for j in range(3)] for i in range(3)]
    return ad, bd, qd, c, d


def io_form(p: dict, gains: list[float]) -> dict:
    """The same model as a difference equation on the hour means, Qu taken as an input held over the hour:
    y[k+1] = tr y[k] - det y[k-1] + lead.u[k+1] + mid.u[k] + lag.u[k-1], u = [To, u_j.., Qu] (transfer function of
    the two thermal nodes: no state to carry, so it simulates from two measured hours like the ARX)."""
    ad, bd, _, c, d = discretise(p, gains)
    a = [r[:2] for r in ad[:2]]
    cols = [[bd[0][j], bd[1][j]] for j in range(len(d))] + [[ad[0][2], ad[1][2]]]
    dd = d + [c[2]]
    tr, det = a[0][0] + a[1][1], a[0][0] * a[1][1] - a[0][1] * a[1][0]
    m = [[a[0][0] - tr, a[0][1]], [a[1][0], a[1][1] - tr]]
    lead, mid, lag = [], [], []
    for bj, dj in zip(cols, dd):
        lead.append(dj)
        mid.append(c[0] * bj[0] + c[1] * bj[1] - dj * tr)
        lag.append(sum(c[i] * (m[i][0] * bj[0] + m[i][1] * bj[1]) for i in (0, 1)) + dj * det)
    return {"tr": tr, "det": det, "lead": lead, "mid": mid, "lag": lag}


# --- Kalman filter ------------------------------------------------------------------------------------------------

def kalman(p: dict, gains: list[float], y: list, u: list[list[float]], keep: bool = False, wide: list | None = None):
    """Negative log-likelihood of the hour means y (None = no measure) given the hour inputs u[k] = [To, u_1..];
    with keep, also the filtered states [Ti, Tm, Qu, unknown heat suspected] at the start of each hour and their
    covariances. wide[k]: an
    hour when the stove may burn: Qu's random walk then has the larger step sw (a fire starts within the hour) and
    the hour does not count in the likelihood (its misfit would bend the thermal parameters)."""
    ad, bd, qd, c, d = discretise(p, gains)
    qw = qd[2][2] - p["sq"] ** 2 + p.get("sw", p["sq"]) ** 2
    r = p["se"] ** 2
    (a00, a01, a02), (a10, a11, a12) = ad[0], ad[1]  # third row is (0, 0, 1): Qu is a random walk
    (q00, q01, q02), (_, q11, q12), (_, _, q22) = qd
    c0, c1, c2 = c
    n = len(y)
    b0 = [sum(v * w for v, w in zip(bd[0], uk)) for uk in u]
    b1 = [sum(v * w for v, w in zip(bd[1], uk)) for uk in u]
    du = [sum(v * w for v, w in zip(d, uk)) for uk in u]
    x0 = x1 = next(v for v in y if v is not None)
    x2 = 0.0
    p00, p01, p02, p11, p12, p22 = 1.0, 0.0, 0.0, 4.0, 0.0, 1.0  # symmetric covariance
    nll, cnt, xs, ps, jump = 0.0, 0, [], [], False
    log = math.log
    for k in range(n):
        yk = y[k]
        if yk is not None:  # update with the hour's mean: h = c
            h0, h1, h2 = p00 * c0 + p01 * c1 + p02 * c2, p01 * c0 + p11 * c1 + p12 * c2, p02 * c0 + p12 * c1 + p22 * c2
            s = c0 * h0 + c1 * h1 + c2 * h2 + r
            e = yk - (c0 * x0 + c1 * x1 + c2 * x2 + du[k])
            g0, g1, g2 = h0 / s, h1 / s, h2 / s
            x0, x1, x2 = x0 + g0 * e, x1 + g1 * e, x2 + g2 * e
            p00, p01, p02, p11, p12, p22 = (p00 - g0 * h0, p01 - g0 * h1, p02 - g0 * h2,
                                            p11 - g1 * h1, p12 - g1 * h2, p22 - g2 * h2)
            z2 = e * e / s
            jump = z2 > HUBER * HUBER  # a fire the detection missed, a door: Qu may jump next hour, scored linearly
            if not (wide and wide[k]):  # the stove hours are filtered through but not scored (Annex 58 masking)
                nll += log(s) + (2 * HUBER * math.sqrt(z2) - HUBER * HUBER if jump else z2)
                cnt += 1
        if keep:
            xs.append([x0, x1, x2, bool(jump or wide and wide[k])])
            ps.append([[p00, p01, p02], [p01, p11, p12], [p02, p12, p22]])
        x0, x1 = a00 * x0 + a01 * x1 + a02 * x2 + b0[k], a10 * x0 + a11 * x1 + a12 * x2 + b1[k]  # predict
        # A P A' + Q with A = [[a00 a01 a02] [a10 a11 a12] [0 0 1]]
        r0 = (a00 * p00 + a01 * p01 + a02 * p02, a00 * p01 + a01 * p11 + a02 * p12, a00 * p02 + a01 * p12 + a02 * p22)
        r1 = (a10 * p00 + a11 * p01 + a12 * p02, a10 * p01 + a11 * p11 + a12 * p12, a10 * p02 + a11 * p12 + a12 * p22)
        p00, p01, p02 = (r0[0] * a00 + r0[1] * a01 + r0[2] * a02 + q00, r0[0] * a10 + r0[1] * a11 + r0[2] * a12 + q01,
                         r0[2] + q02)
        p11, p12, p22 = r1[0] * a10 + r1[1] * a11 + r1[2] * a12 + q11, r1[2] + q12, p22 + (qw if jump or wide and wide[k] else q22)
    return (nll / max(cnt, 1), xs, ps) if keep else nll / max(cnt, 1)


def mspe(p: dict, gains: list[float], y: list, u: list[list[float]], flag: list[bool], horizon: int = 24,
         every: int = 3, quiet: int = 6) -> float:
    """Mean squared free-run error of the hour means up to `horizon` hours from the Kalman-filtered room and mass
    of every `every`-th hour, Qu = 0, each run starting `quiet` hours after a flagged hour (stove, unexplained jump:
    fixed beforehand, so that the fit cannot flag its way out) and stopping at the next one: the long-horizon error of a forecast, which the one-step likelihood weighs too little when the
    model misses something within the hour (a thermostat's cycles)."""
    _, xs, _ = kalman(p, gains, y, u, keep=True, wide=flag)
    ad, bd, _, c, d = discretise(p, gains)
    n, acc, cnt = len(y), 0.0, 0
    for s in range(quiet, n - 1, every):
        if any(flag[s - quiet:s + 1]):
            continue
        x = xs[s][:2]
        for k in range(s, min(s + 1 + horizon, n)):
            if flag[k]:
                break
            if y[k] is not None and k > s:
                e = y[k] - c[0] * x[0] - c[1] * x[1] - sum(dj * v for dj, v in zip(d, u[k]))
                acc, cnt = acc + e * e, cnt + 1
            x = [ad[i][0] * x[0] + ad[i][1] * x[1] + sum(b * v for b, v in zip(bd[i], u[k])) for i in (0, 1)]
    return acc / max(cnt, 1)


def taus(p: dict) -> tuple[float, float]:
    """Slow and fast time constants (h) of the two thermal nodes."""
    a11, a12, a21, a22 = -(p["him"] + p["ua"]) / p["ci"], p["him"] / p["ci"], p["him"] / p["cm"], -p["him"] / p["cm"]
    tr, det = a11 + a22, a11 * a22 - a12 * a21
    d = math.sqrt(max(tr * tr / 4 - det, 0))
    return -1 / (tr / 2 + d), -1 / (tr / 2 - d)


def forecast_sd(p: dict, gains: list[float], p0: list[list[float]], steps: int) -> list[float]:
    """1-sigma error of a free run at horizons 1..steps from the filtered covariance p0."""
    ad, _, qd, c, _ = discretise(p, gains)
    pp = [r[:] for r in p0]
    out = []
    for _ in range(steps):
        pp = [[v + q for v, q in zip(r, qr)] for r, qr in zip(_mm(_mm(ad, pp), [list(x) for x in zip(*ad)]), qd)]
        out.append(math.sqrt(sum(c[i] * pp[i][j] * c[j] for i in range(3) for j in range(3)) + p["se"] ** 2))
    return out


# --- fit ----------------------------------------------------------------------------------------------------------

def nelder_mead(f, x0: list[float], step: float = 0.5, iters: int = 1500, tol: float = 1e-7) -> tuple[list[float], float]:
    n = len(x0)
    pts = [x0[:]] + [[v + (step if i == j else 0) for j, v in enumerate(x0)] for i in range(n)]
    vals = [f(p) for p in pts]
    for _ in range(iters):
        order = sorted(range(n + 1), key=lambda i: vals[i])
        pts, vals = [pts[i] for i in order], [vals[i] for i in order]
        if abs(vals[-1] - vals[0]) < tol * (abs(vals[0]) + 1e-9):
            break
        c = [sum(p[j] for p in pts[:-1]) / n for j in range(n)]
        refl = [c[j] + (c[j] - pts[-1][j]) for j in range(n)]
        fr = f(refl)
        if fr < vals[0]:
            exp = [c[j] + 2 * (c[j] - pts[-1][j]) for j in range(n)]
            fe = f(exp)
            pts[-1], vals[-1] = (exp, fe) if fe < fr else (refl, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = refl, fr
        else:
            con = [c[j] + 0.5 * (pts[-1][j] - c[j]) for j in range(n)]
            fc = f(con)
            if fc < vals[-1]:
                pts[-1], vals[-1] = con, fc
            else:
                pts = [pts[0]] + [[pts[0][j] + 0.5 * (p[j] - pts[0][j]) for j in range(n)] for p in pts[1:]]
                vals = [vals[0]] + [f(p) for p in pts[1:]]
    i = min(range(n + 1), key=lambda i: vals[i])
    return pts[i], vals[i]


PHYS = ("ci", "cm", "him", "ua", "si", "se")  # sq fixed: a free Qu outside the stove hours takes every misfit


def fit(y: list, u: list[list[float]], fixed: list[float | None], tau0: float = 40.0, start: dict | None = None,
        wide: list | None = None) -> dict:
    """ML fit. fixed[j]: the gain of input j (kW per unit), None = fitted. start: a previous fit's {"p", "gains"} to
    begin from (a refit on more data). Returns the parameters, gains, nll."""
    anchored = any(g is not None for g in fixed)
    p0 = dict(start["p"]) if start else {"ci": 1.0, "cm": 8.0, "him": 1.0, "ua": 9.0 / tau0, "si": 0.05, "sq": 0.1,
                                         "se": 0.05, "sw": 3.0}
    free = [k for k in PHYS if anchored or k != "ci"]
    nfit = [j for j, g in enumerate(fixed) if g is None]

    def unpack(x):
        p = dict(p0)
        p.update({k: math.exp(v) for k, v in zip(free, x)})
        gains = list(fixed)
        for j, v in zip(nfit, x[len(free):]):
            gains[j] = math.exp(v)
        return p, gains

    def cost(x):
        if any(abs(v) > 12 for v in x):
            return 1e9
        p, gains = unpack(x)
        # physical box: a mass that is not a fixed-temperature reservoir (a regulated room looks like one), a mass
        # heavier than the air, and a slow time constant under 1000 h
        if not p["ci"] <= p["cm"] <= 100 * p["ci"] or taus(p)[0] > 1000:
            return 1e9
        try:
            return kalman(p, gains, y, u, wide=wide)
        except (OverflowError, ValueError, ZeroDivisionError):
            return 1e9

    g0 = [abs(start["gains"][j]) if start else 0.2 for j in nfit]
    x0 = [math.log(p0[k]) for k in free] + [math.log(max(v, 1e-4)) for v in g0]
    if start:
        x, val = nelder_mead(cost, x0, step=0.2, iters=600)
    else:
        x, val = nelder_mead(cost, x0)
        x, val = nelder_mead(cost, x, step=0.2)  # a restart: Nelder-Mead stalls in long valleys
    p, gains = unpack(x)
    # stage 2: the thermal parameters and the fitted gains on the 24 h free-run error, noise and flags kept
    _, xs, _ = kalman(p, gains, y, u, keep=True, wide=wide)
    flag = [x[3] for x in xs]
    free2 = [k for k in ("ci", "cm", "him", "ua") if anchored or k != "ci"]

    def unpack2(x2):
        q = dict(p)
        q.update({k: math.exp(v) for k, v in zip(free2, x2)})
        gs = list(fixed)
        for j, v in zip(nfit, x2[len(free2):]):
            gs[j] = math.exp(v)
        return q, gs

    def cost2(x2):
        if any(abs(v) > 12 for v in x2):
            return 1e9
        q, gs = unpack2(x2)
        if not q["ci"] <= q["cm"] <= 100 * q["ci"] or taus(q)[0] > 1000:
            return 1e9
        try:
            return mspe(q, gs, y, u, flag)
        except (OverflowError, ValueError, ZeroDivisionError):
            return 1e9

    x2 = [math.log(p[k]) for k in free2] + [math.log(max(gains[j], 1e-4)) for j in nfit]
    x2, val2 = nelder_mead(cost2, x2, step=0.3, iters=800 if start else 1500)
    p, gains = unpack2(x2)
    return {"p": p, "gains": gains, "nll": val, "mspe": val2, "anchored": anchored, "taus": taus(p), "flag": flag}


def buffer_gain(mean: list, burner: list, circuit: list, solar: list) -> dict | None:
    """kW/K of the circuit proxy (fraction x (flow - room)) from the buffer's hourly energy balance:
    C dTbuf = 25 kW x burner - K x circuit + S x solar proxy - (hot water + losses), least squares (centred).
    Hot water draws and losses are a constant (their mean); draws are noise around it.
    ponytail: hot water as a constant; an hour-of-day profile if the residuals repeat daily."""
    rows = []
    for k in range(len(mean) - 1):
        vals = [mean[k], mean[k + 1], burner[k], burner[k + 1], circuit[k], circuit[k + 1], solar[k], solar[k + 1]]
        if None in vals:
            continue
        de = BUFFER_KWH_K * (mean[k + 1] - mean[k]) - BURNER_KW * (burner[k] + burner[k + 1]) / 2
        rows.append(([(circuit[k] + circuit[k + 1]) / 2, (solar[k] + solar[k + 1]) / 2, 1.0], de))
    if len(rows) < 72 or sum(x[0] for x, _ in rows) <= 0:
        return None
    ata = [[sum(x[i] * x[j] for x, _ in rows) for j in range(3)] for i in range(3)]
    aty = [sum(x[i] * v for x, v in rows) for i in range(3)]
    for i in range(3):
        ata[i][i] += 1e-9
    beta = _gauss(ata, aty)
    if beta[0] >= 0:  # the circuit does not visibly drain the buffer
        return None
    return {"k": -beta[0], "solar": beta[1], "draw": -beta[2], "rows": len(rows)}


def _gauss(a, b):
    n = len(a)
    m = [r[:] + [v] for r, v in zip(a, b)]
    for c in range(n):
        piv = max(range(c, n), key=lambda r: abs(m[r][c]))
        m[c], m[piv] = m[piv], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                m[r] = [x - f * y for x, y in zip(m[r], m[c])]
    return [m[i][n] / m[i][i] for i in range(n)]


if __name__ == "__main__":
    import random

    random.seed(2)
    # a two-node room driven by known kW, the sun and an unknown evening stove: the fit finds tau and the stove
    p = {"ci": 1.0, "cm": 9.0, "him": 2.0, "ua": 0.25, "si": 0.0, "sq": 0.0, "se": 0.0}
    true = taus(p)[0]
    ta = tm = 19.0
    y, u = [], []
    for k in range(30 * 24):
        h = k % 24
        o = 4 + 4 * math.sin(2 * math.pi * (h - 9) / 24)
        heat = 3.0 if ta < (20 if 6 <= h < 22 else 18) and not 18 <= h < 23 else 0.0
        stove = 6.0 if 18 <= h < 23 else 0.0
        s = max(0.0, math.sin(math.pi * (h - 8) / 9)) if 8 <= h < 17 else 0.0
        u.append([o, heat, s])
        acc = 0.0
        for _ in range(12):  # 5 min steps, hour means recorded like the recorder's
            ta, tm = ta + (2 * (tm - ta) + 0.25 * (o - ta) + heat + stove + 1.5 * s) / 12, tm + 2 * (ta - tm) / 9 / 12
            acc += ta / 12
        y.append(acc + random.gauss(0, 0.03))
    wide = [17 <= k % 24 or k % 24 < 2 for k in range(len(y))]  # the stove evenings (detected + a few hours)
    f = fit(y, u, [1.0, None], wide=wide)
    tau = f["taus"][0]
    _, xs, _ = kalman(f["p"], f["gains"], y, u, keep=True, wide=wide)
    eve = sum(x[2] for k, x in enumerate(xs) if 19 <= k % 24 < 23) / sum(1 for k in range(len(xs)) if 19 <= k % 24 < 23)
    print(f"tau {tau:.1f} (true {true:.1f}) ua {f['p']['ua']:.3f} sun {f['gains'][1]:.2f} stove ~{eve:.1f} kW", f["p"])
    assert abs(tau / true - 1) < 0.15, tau
    assert 4 < eve < 8, eve
    assert abs(_expm([[0.0, 1.0], [0.0, 0.0]])[0][1] - 1) < 1e-9
