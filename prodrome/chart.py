"""Version 3's inputs (VERSION3_PLAN.md): the vital signs, blood pressure and blood tests in a hospital record. Not for the sensor kit.

rows(path) reads one Challenge 2019 file. features(rows, hours) gives one line of numbers per hour, from values already known at that hour.
"""
import numpy as np

VITALS = {"HR": "Heart rate", "Resp": "Breathing", "O2Sat": "Oxygen", "Temp": "Temperature", "SBP": "Systolic pressure", "MAP": "Mean pressure", "DBP": "Diastolic pressure"}
TESTS = {"WBC": "White cells", "Platelets": "Platelets", "Creatinine": "Creatinine", "BUN": "Urea", "Bilirubin_total": "Bilirubin", "Lactate": "Lactate",
         "Glucose": "Glucose", "HCO3": "Bicarbonate", "pH": "pH", "PaCO2": "Carbon dioxide", "Hgb": "Haemoglobin", "Potassium": "Potassium", "FiO2": "Inspired oxygen"}
RANGE = {"HR": (20, 300), "Resp": (3, 80), "O2Sat": (50, 100), "Temp": (25, 45), "SBP": (30, 300), "MAP": (20, 250), "DBP": (10, 200)}      # outside: never used
FRESH_V, FRESH_T, BACK = 8, 24, 12
PARTS = ("now", "change3", "change6", "change12", "low", "high", "mean")
COLUMNS = [v + " " + p for v in VITALS for p in PARTS] + ["HR/SBP", "HR/O2Sat", "age"] + [t + " " + p for t in TESTS for p in ("now", "change")]
P = [i for i, c in enumerate(COLUMNS) if c.split(" ")[0] not in TESTS]
L = list(range(len(COLUMNS)))
KEYS = {"hr": ("HR",), "rr": ("Resp",), "spo2": ("O2Sat",), "temp": ("Temp",), "sbp": ("SBP", "MAP", "DBP"), "wbc": ("WBC",), "platelets": ("Platelets",),
        "creatinine": ("Creatinine",), "urea": ("BUN",), "bilirubin": ("Bilirubin_total",), "lactate": ("Lactate",), "glucose": ("Glucose",),
        "bicarbonate": ("HCO3",), "ph": ("pH",), "co2": ("PaCO2",), "haemoglobin": ("Hgb",), "potassium": ("Potassium",), "fio2": ("FiO2",)}
READS = {k: [i for i, c in enumerate(COLUMNS) if c.split(" ")[0] in cols] for k, cols in KEYS.items()}      # the columns of each reading. ratios() follows them

# Which way each reading may move the risk (VERSION3_PLAN.md, Changes, set S): 1 = higher is worse, -1 = lower is worse, 0 = the model decides.
WORSE = {"HR": 1, "Resp": 1, "HR/SBP": 1, "HR/O2Sat": 1, "Lactate": 1, "Creatinine": 1, "BUN": 1, "Bilirubin_total": 1, "FiO2": 1,
         "O2Sat": -1, "SBP": -1, "MAP": -1, "DBP": -1, "Platelets": -1, "HCO3": -1, "pH": -1}
WAYS = [WORSE.get(c.split(" ")[0], 0) for c in COLUMNS]
TEST_WAYS = [w if c.split(" ")[0] in TESTS else 0 for w, c in zip(WAYS, COLUMNS)]      # set T: the blood tests only


def rows(path):
    """-> {column: values by hour since ICU admission (index = ICULOS)}, and the age."""
    with open(path, encoding="utf-8") as f:
        head = f.readline().strip().split("|")
        a = np.array([[np.nan if v in ("NaN", "") else float(v) for v in ln.strip().split("|")] for ln in f if ln.strip()])
    t = a[:, head.index("ICULOS")].astype(int)
    out = {}
    for c in (*VITALS, *TESTS):
        x = np.full(t.max() + 1, np.nan)
        x[t] = a[:, head.index(c)]
        if c in RANGE:
            x[(x < RANGE[c][0]) | (x > RANGE[c][1])] = np.nan
        out[c] = x
    return out, a[0, head.index("Age")]


def _held(x, limit):
    """The latest value at each hour, and the hour it was taken. Older than `limit` hours: missing."""
    n = np.arange(len(x))
    at = np.maximum.accumulate(np.where(np.isfinite(x), n, -1))
    v = np.where(at >= 0, x[np.maximum(at, 0)], np.nan)
    return np.where(n - at <= limit, v, np.nan), at


def features(chart, age, hours):
    hours = np.asarray(hours, int)
    n = int(hours.max()) + 1
    fit = lambda x: np.concatenate([x, np.full(n - len(x), np.nan)]) if len(x) < n else x[:n]
    out, now = [], {}
    pad = np.full(BACK, np.nan)
    with np.errstate(all="ignore"):
        for c in VITALS:
            x = fit(chart[c])
            v, _ = _held(x, FRESH_V)
            now[c] = v
            old = np.concatenate([pad, v])
            win = np.lib.stride_tricks.sliding_window_view(np.concatenate([pad[1:], x]), BACK)
            seen = np.isfinite(win).any(1)
            low = np.where(seen, np.where(np.isfinite(win), win, np.inf).min(1), np.nan)
            high = np.where(seen, np.where(np.isfinite(win), win, -np.inf).max(1), np.nan)
            out += [v, *(v - old[BACK - k:BACK - k + n] for k in (3, 6, 12)), low, high, np.nansum(win, 1) / np.isfinite(win).sum(1)]
        out += [now["HR"] / now["SBP"], now["HR"] / now["O2Sat"], np.full(n, float(age))]
        for c in TESTS:
            x = fit(chart[c])
            v, at = _held(x, FRESH_T)
            before = np.full(n, np.nan)
            k = np.flatnonzero(np.isfinite(x))
            for i, j in zip(k[:-1], k[1:]):
                before[j:] = x[i]
            out += [v, v - before]
    return np.stack(out, 1)[hours].astype(np.float32)


def ratios(X):
    """The two divided numbers again, after a reading in X was changed."""
    hr, sbp, o2 = (X[:, COLUMNS.index(c + " now")] for c in ("HR", "SBP", "O2Sat"))
    X[:, COLUMNS.index("HR/SBP")], X[:, COLUMNS.index("HR/O2Sat")] = hr / sbp, hr / o2
    return X


def without(X, usual, names):
    """The same hours as if these readings had been usual all along. usual: one value for every column."""
    X = np.array(X)
    for n in names:
        X[:, READS[n]] = usual[READS[n]]
    return ratios(X) if names else X


def results(chart, hours, tests=None):
    """The blood tests on file at each hour: {hour: {name: (value, hours old, the one before)}}. Older than a day: left out, as in the model."""
    out = {int(h): {} for h in hours}
    for k, c, fresh in [(k, c, FRESH_T) for k, c in (tests or {k: c[0] for k, c in KEYS.items() if c[0] in TESTS}).items()] + [("map", "MAP", FRESH_V)]:      # some records hold only the mean pressure
        at = np.flatnonzero(np.isfinite(chart[c]))
        for h in out:
            i = np.searchsorted(at, h, "right") - 1
            if i >= 0 and h - at[i] <= fresh:
                out[h][k] = (float(chart[c][at[i]]), int(h - at[i]), float(chart[c][at[i - 1]]) if i else None)
    return out


def fill(X, usual):
    """Missing readings get the usual value, so the model isn't told that something wasn't measured."""
    return np.where(np.isfinite(X), X, usual).astype(np.float32)


def usual_values(X, cols=tuple(L)):
    """Medians of the training patients, for the columns in X. A change is 0 when it isn't known."""
    m = np.nanmedian(X, 0)
    m[["change" in COLUMNS[i] for i in cols]] = 0
    return m.astype(np.float32)


def named(falls, most=4, share=1 / 3):
    """falls: {reading: fall in risk when it is made usual} -> the readings an ALERT names, largest first (VERSION3_PLAN.md, Changes)."""
    top = [k for k in sorted(falls, key=falls.get, reverse=True) if falls[k] > 0][:most]
    return [k for i, k in enumerate(top) if i < 2 or falls[k] >= share * falls[top[0]]]


class Average:
    """One voting model of version 4: several kinds of trees, averaged. Each reads the first `cols` inputs."""

    def __init__(self, models, cols):
        self.models, self.cols = models, cols

    def decision_function(self, X):
        return np.mean([m.decision_function(X[:, :c]) for m, c in zip(self.models, self.cols)], 0)
