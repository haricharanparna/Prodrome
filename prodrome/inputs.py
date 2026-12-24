"""Version 2's inputs (VERSION2_PLAN.md, 2 and 5): one code path for training, past patients and live beds.

Readings are {"hr": (hours, values), "rr": ..., "spo2": ..., "temp": ...}, with times in hours on any clock. `now` is on the
same clock. Only readings up to `now` are ever used. Looking back goes in one-hour steps (the median of each hour), so hourly
records and a sensor every 5 minutes go through exactly the same lines.
"""
import numpy as np

from .scores import news2

VITALS = ("hr", "rr", "spo2", "temp")
NAME = {"hr": "heart rate", "rr": "breathing", "spo2": "oxygen", "temp": "temperature"}
USUAL = np.array([80.0, 16.0, 98.0, 37.0])                      # stands in for a missing reading. Scores 0 in NEWS2
HOLD_H = (2, 2, 2, 8)                                           # a reading counts for this many hours
POSSIBLE = ((20, 300), (3, 80), (50, 100), (25, 45))
BACK = 12                                                       # hours looked back
STEPS = BACK + max(HOLD_H) + 1
FROZEN_N, FROZEN_H = 6, 1.0                                     # the same heart rate this often, over at least this long
GROUPS = {"base": ["hr", "rr", "spo2", "temp"],
          "change": ["%s_change_%d" % (v, h) for h in (3, 6, 12) for v in VITALS],
          "variation": ["%s_%s" % (v, k) for k in ("sd", "range") for v in VITALS],
          "combined": ["rise_together_3", "rise_together_6", "both_high", "rr_per_spo2", "hr_beyond_fever", "points", "points_max"],
          "person": ["age", "sex"],
          "since_last": ["%s_hours_since" % v for v in VITALS]}
COLUMNS = [c for g in GROUPS.values() for c in g]
NEVER_USED = "since_last"                                       # tested and reported only: our sensors can't provide it the same way


def columns(groups):
    return [COLUMNS.index(c) for g in GROUPS if g in groups for c in GROUPS[g]]


def _clean(readings, k):
    t, v = (np.asarray(a, float) for a in readings.get(VITALS[k], ((), ())))
    ok = np.isfinite(v) & np.isfinite(t)
    return t[ok], v[ok]


def window(readings, nows):
    """-> (len(nows), vital signs, STEPS): the median reading in each hour back from now. NaN where there is none."""
    nows = np.atleast_1d(np.asarray(nows, float))
    out = np.full((len(nows), len(VITALS), STEPS), np.nan, np.float32)
    for k, (lo, hi) in enumerate(POSSIBLE):
        t, v = _clean(readings, k)
        ok = (v >= lo) & (v <= hi)
        t, v = t[ok], v[ok]
        if not len(t):
            continue
        back = nows[:, None] - t[None]
        n, i = np.nonzero((back >= 0) & (back < STEPS))
        s = back[n, i].astype(int)
        cell = n * STEPS + s
        order = np.lexsort((v[i], cell))
        cell, val = cell[order], v[i][order]
        first = np.flatnonzero(np.r_[True, cell[1:] != cell[:-1]]) if len(cell) else np.zeros(0, int)
        size = np.diff(np.r_[first, len(cell)])
        out[cell[first] // STEPS, k, cell[first] % STEPS] = (val[first + (size - 1) // 2] + val[first + size // 2]) / 2
    return out


def _latest(W, back):
    """The value that counted `back` hours ago, and which rows have one."""
    out = np.empty(W.shape[:2])
    for k, hold in enumerate(HOLD_H):
        part = W[:, k, back:back + hold + 1]
        there = np.isfinite(part)
        i = there.argmax(1)
        out[:, k] = np.where(there.any(1), part[np.arange(len(W)), i], np.nan)
    return out


def _points(x):
    normal = {"hr": USUAL[0], "rr": USUAL[1], "spo2": USUAL[2], "temp": USUAL[3], "sbp": 120.0, "gcs": 15.0}
    return np.stack([news2({n: x[:, k] if n == v else np.full(len(x), q) for n, q in normal.items()}) for k, v in enumerate(VITALS)], 1).astype(float)


def from_window(W, age=np.nan, sex=0):
    """-> (rows, COLUMNS). Everything the model sees comes from here."""
    now = _latest(W, 0)
    x = np.where(np.isfinite(now), now, USUAL)
    ch = {h: np.nan_to_num(now - _latest(W, h)) for h in (3, 6, 12)}
    seen = W[:, :, :BACK + 1]
    there = np.isfinite(seen)
    n = there.sum(2)
    z = np.where(there, seen, 0).astype(float)
    mean = z.sum(2) / np.maximum(n, 1)
    sd = np.sqrt((np.where(there, seen - mean[..., None], 0) ** 2).sum(2) / np.maximum(n - 1, 1))
    span = np.where(there, seen, -np.inf).max(2) - np.where(there, seen, np.inf).min(2)
    few = n < 3
    hr, rr, o2, temp = x.T
    pts = _points(x)
    since = np.where(np.isfinite(W).any(2), np.isfinite(W).argmax(2), STEPS)
    age = np.full(len(W), 60.0 if age is None or not np.isfinite(age) else float(age))
    return np.column_stack([
        x, ch[3], ch[6], ch[12], np.where(few, 0, sd), np.where(few, 0, span),
        np.minimum(ch[3][:, 0] / 10, ch[3][:, 1] / 4), np.minimum(ch[6][:, 0] / 10, ch[6][:, 1] / 4),
        np.minimum((hr - 90) / 10, (rr - 20) / 4), rr / o2, hr - USUAL[0] - 10 * (temp - USUAL[3]), pts.sum(1), pts.max(1),
        age, np.full(len(W), float(sex or 0)), since]).astype(np.float32)


def inputs(readings, nows, age=np.nan, sex=0):
    return from_window(window(readings, nows), age, sex)


def problems(readings, now):
    """Why an OK can't be trusted right now -> {"hr": "missing" | "impossible" | "frozen", ...}. Empty if all is well.
    Temperature is left out when it is only missing: it is taken a few times a day."""
    out = {}
    for k, name in enumerate(VITALS):
        t, v = _clean(readings, k)
        past = t <= now                                         # a time in the future is a wrong clock: not used
        t, v = t[past], v[past]
        o = np.argsort(t, kind="stable")
        t, v = t[o], v[o]
        lo, hi = POSSIBLE[k]
        good = (v >= lo) & (v <= hi)
        if len(v) and not good[-1] and now - t[-1] <= HOLD_H[k]:
            out[name] = "impossible"
        elif name != "temp" and (not good.any() or now - t[good][-1] > HOLD_H[k]):
            out[name] = "missing"
        elif name == "hr" and len(v) >= FROZEN_N:
            same = len(v) - (np.flatnonzero(v != v[-1])[-1] + 1 if (v != v[-1]).any() else 0)
            if same >= FROZEN_N and t[-1] - t[-same] >= FROZEN_H:
                out[name] = "frozen"
    return out


def status(zone, trouble):
    """zone: "OK", "REVIEW" or "ALERT" from the risk. A calm OK needs good readings."""
    return "NO RECENT READING" if zone == "OK" and trouble else zone


class LiveReadings:
    """A live bed: readings arrive one by one, in any order."""

    def __init__(self, age=np.nan, sex=0):
        self.age, self.sex, self.at = age, sex, {v: ([], []) for v in VITALS}

    def add(self, vital, hour, value):
        t, v = self.at[vital]
        t.append(float(hour))
        v.append(float("nan") if value is None else float(value))

    def inputs(self, now):
        return inputs(self.at, [now], self.age, self.sex)[0]

    def problems(self, now):
        return problems(self.at, now)


# ------------------------------------------------------------------ explanations
def without(W, vitals):
    """The same patient with these vital signs at their usual value all along."""
    W = W.copy()
    W[:, [VITALS.index(v) for v in vitals]] = np.nan
    return W


def named(drops):
    """drops: {vital: fall in risk when it is made usual} -> the 2 or 3 that raised the risk most, largest first."""
    top = [v for v in sorted(drops, key=drops.get, reverse=True) if drops[v] > 0]
    return top[:3] if len(top) > 2 and drops[top[2]] >= drops[top[0]] / 2 else top[:2]


def explain(score, W, age=np.nan, sex=0):
    """score: inputs -> risk on the log-odds scale. -> per row, the vital signs that raised it."""
    full = score(from_window(W, age, sex))
    fall = {v: full - score(from_window(without(W, [v]), age, sex)) for v in VITALS}
    return [named({v: float(fall[v][i]) for v in VITALS}) for i in range(len(W))]
