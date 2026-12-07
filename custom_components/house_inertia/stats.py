"""Pure statistics for the wizard: the household's daily rhythm from a power meter, the burner's runs, sunny days.
No Home Assistant import; the checks are at the bottom."""
from __future__ import annotations

from statistics import median

DEFAULT_RANGE = ["06:30", "22:00"]


def _hhmm(h: float) -> str:
    return f"{int(h):02d}:{30 if h % 1 else 0:02d}"


def suggest_range(profile: list) -> tuple[list[str], float]:
    """(["HH:MM", "HH:MM"], confidence 0..1) from a 24-hour profile of jump counts. The start is the first hour of two
    in a row above 27 % of the smoothed peak (automatic loads in the small hours stay under it), the end the hour
    after the last one above 15 %. ponytail: both fractions tuned on one real meter, make them a setting if needed."""
    peak = max(profile)
    if peak <= 0:
        return list(DEFAULT_RANGE), 0.0
    sm = [(profile[h - 1] + 2 * profile[h] + profile[(h + 1) % 24]) / 4 for h in range(24)]
    top = max(sm)
    start = next((h for h in range(24) if sm[h] >= 0.27 * top and sm[(h + 1) % 24] >= 0.27 * top), None)
    end = max((h for h in range(24) if sm[h] >= 0.15 * top), default=None)
    if start is None or end is None or end < start:
        return list(DEFAULT_RANGE), 0.0
    s = start + (0.5 if profile[start] < profile[(start + 1) % 24] else 0.0)
    act = [profile[h] for h in range(start, end + 1)]
    night = [profile[h] for h in range(24) if not start <= h <= end]
    a, n = sum(act) / len(act), sum(night) / len(night) if night else 0.0
    return [_hhmm(s), _hhmm(end + 1)], (a - n) / (a + n) if a + n else 0.0


def meter_profile(points: list, local, jump: float = 150.0) -> dict:
    """Jumps of at least `jump` between consecutive samples, per local hour, median over the days, for weekdays and
    weekends. `local(ts) -> (hour, is_weekend)`; points are `[(ts, value)]`."""
    counts: dict = {}  # (day, hour) -> jumps; every day with a sample is there, even with none
    days = {False: set(), True: set()}
    prev = None
    for ts, v in points:
        if v is None:
            continue
        h, we = local(ts)
        day = round((ts / 3600 - h) / 24)  # ponytail: the local midnight index, off by the minutes of the hour
        days[we].add(day)
        if prev is not None and abs(v - prev) >= jump:
            counts[(day, h)] = counts.get((day, h), 0) + 1
        prev = v
    out = {}
    for name, we in (("weekday", False), ("weekend", True)):
        out[name] = [median([counts.get((d, h), 0) for d in days[we]] or [0]) for h in range(24)]
    out["suggest"], conf = {}, []
    for name in ("weekday", "weekend"):
        out["suggest"][name], c = suggest_range(out[name])
        conf.append(c)
    n = len(days[False]) + len(days[True])
    out["confidence"] = round(max(0.0, min(1.0, min(conf) * min(1.0, n / 14))), 2)
    return out


def burner_runs(changes: list, local_date, short: int = 15) -> dict:
    """The burner's runs from its on/off changes: `starts`, `median_min`, how many runs last `short` minutes or less,
    and the run lengths per local date of their start. An unfinished run is not counted."""
    runs, since = [], None
    for ts, on in changes:
        if on and since is None:
            since = ts
        elif not on and since is not None:
            runs.append((since, (ts - since) / 60))
            since = None
    mins = [m for _, m in runs]
    by_day: dict = {}
    for t, m in runs:
        by_day.setdefault(local_date(t), []).append(round(m, 1))
    return {"starts": len(runs), "median_min": round(median(mins), 1) if mins else 0.0,
            "short": sum(1 for m in mins if m <= short), "short_threshold": short, "runs_by_day": by_day}


def solar_days(points: list, local_date, threshold: float = 50.0) -> dict:
    """The collector's daily maximum per local date and how many days reach `threshold`."""
    top: dict = {}
    for ts, v in points:
        if v is not None:
            d = local_date(ts)
            top[d] = max(top.get(d, v), v)
    days = [{"date": d, "max": round(m, 1)} for d, m in sorted(top.items())]
    return {"days": days, "sunny": sum(1 for d in days if d["max"] >= threshold), "threshold": threshold}


if __name__ == "__main__":
    # the two real profiles (jumps >= 150 VA, median over 21 days)
    wd = [0, 0, 0, 1, 3, 2, 3, 2, 4, 4, 2, 4, 10, 10, 5, 4, 13, 2, 0, 1, 2, 1, 0, 0]
    we = [0, 0, 0, 0, 0, 4, 6, 7, 10, 12, 7, 10, 12, 16, 20, 8, 5, 4, 1, 1, 6, 4, 1, 0]
    (s, e), c = suggest_range(wd)
    assert "05:00" <= s <= "06:00" and "20:30" <= e <= "22:00" and c > 0.4, (s, e, c)
    print("weekday", s, e, round(c, 2))
    (s, e), c = suggest_range(we)
    assert "05:00" <= s <= "06:30" and "21:00" <= e <= "22:30" and c > 0.4, (s, e, c)
    print("weekend", s, e, round(c, 2))
    assert suggest_range([0] * 24) == (DEFAULT_RANGE, 0.0)

    # a synthetic meter: 3 weeks from a Monday 00:00 (ts 0 is a Thursday, so shift: day index d is a weekend if
    # (d + 3) % 7 >= 5); 07:00-21:00 the load toggles by 300 W every 20 minutes, a 100 W blip at 04:00 does not count
    local = lambda ts: (int(ts // 3600) % 24, (int(ts // 86400) + 3) % 7 >= 5)  # noqa: E731
    pts = []
    for d in range(21):
        for m in range(0, 1440, 10):
            h = m / 60
            v = 100 + (300 if 7 <= h < 21 and (m // 20) % 2 else 0) + (100 if 4 <= h < 4.2 else 0)
            pts.append((d * 86400 + m * 60, v))
    mp = meter_profile(pts, local)
    assert mp["weekday"][12] >= 2 and mp["weekday"][4] == 0 and mp["weekday"][2] == 0, mp["weekday"]
    assert mp["suggest"]["weekday"] == ["07:00", "21:00"] or mp["suggest"]["weekday"][0] in ("06:30", "07:00"), mp["suggest"]
    assert mp["suggest"]["weekday"][1] in ("21:00", "22:00") and mp["confidence"] > 0.5, mp
    assert meter_profile([], local)["suggest"]["weekday"] == DEFAULT_RANGE

    date = lambda ts: int(ts // 86400)  # noqa: E731
    ch = [(0, True), (600, False), (3600, True), (3700, True), (3600 + 40 * 60, False), (90000, True), (90000 + 900, False),
          (200000, True)]
    br = burner_runs(ch, date)
    assert br["starts"] == 3 and br["median_min"] == 15.0 and br["short"] == 2 and br["short_threshold"] == 15, br
    assert br["runs_by_day"] == {0: [10.0, 40.0], 1: [15.0]}, br
    assert burner_runs([], date)["median_min"] == 0.0
    sd = solar_days([(0, 10), (100, 80), (200, None), (86400, 30), (86500, 50)], date)
    assert sd == {"days": [{"date": 0, "max": 80}, {"date": 1, "max": 50}], "sunny": 2, "threshold": 50.0}, sd
    print("ok")
