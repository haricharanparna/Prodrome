"""Look over a vital-signs table before anyone uses it: columns, units, gaps, repeats and impossible values.
The table is read in memory, never saved, and never given a Prodrome risk."""
import csv
import io
import json

import numpy as np

LIMITS = {"hr": (20, 300), "resp_rate": (3, 80), "spo2": (50, 100), "temp": (25, 45), "sbp": (30, 300), "lactate": (0, 40), "wbc": (0, 500)}
NAMES = {"patient": ("patient", "patient_id", "id", "pid", "subject", "subject_id", "stay_id", "patientunitstayid"),
         "time": ("time", "t", "hour", "hours", "iculos", "timestamp", "charttime", "observationoffset", "t_hours"),
         "hr": ("hr", "heart_rate", "heartrate", "pulse", "heart rate"), "resp_rate": ("rr", "resp", "resp_rate", "respiration", "respiratory_rate", "breathing"),
         "spo2": ("spo2", "o2sat", "sao2", "oxygen", "saturation"), "temp": ("temp", "temperature", "t_core", "temp_c"), "sbp": ("sbp", "systolic", "systolic_bp"),
         "lactate": ("lactate",), "wbc": ("wbc",), "label": ("sepsislabel", "sepsis", "label", "outcome")}
MAX_ROWS = 200000


def read_table(text, kind="csv"):
    """-> (column names, list of rows as dicts). Raises ValueError with a message for the user."""
    if kind == "json":
        try:
            d = json.loads(text)
        except ValueError:
            raise ValueError("This isn't valid JSON.")
        if isinstance(d, dict) and d and all(isinstance(v, list) for v in d.values()):
            if len({len(v) for v in d.values()}) != 1:
                raise ValueError("The JSON columns have different lengths.")
            d = [dict(zip(d, r)) for r in zip(*d.values())]
        if not isinstance(d, list) or not d or not all(isinstance(r, dict) for r in d):
            raise ValueError("Use a JSON list of rows, or an object of equal-length columns.")
        cols = list(dict.fromkeys(k for r in d for k in r))
        return cols, d[:MAX_ROWS]
    head = text[:4000].splitlines()[0] if text.strip() else ""
    if not head:
        raise ValueError("The file is empty.")
    sep = max(",;\t|", key=head.count)
    rd = csv.DictReader(io.StringIO(text), delimiter=sep)
    if not rd.fieldnames or len(rd.fieldnames) < 2:
        raise ValueError("Only one column was found. Use a CSV file with a header row.")
    if len(set(rd.fieldnames)) != len(rd.fieldnames):
        raise ValueError("Two columns have the same name.")
    return [f for f in rd.fieldnames], [r for _, r in zip(range(MAX_ROWS), rd)]


def guess(cols):
    low = {c.strip().lower(): c for c in cols}
    return {k: next((low[n] for n in names if n in low), None) for k, names in NAMES.items()}


def _number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def _time(v):
    x = _number(v)
    if np.isfinite(x):
        return x
    from datetime import datetime
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return (datetime.strptime(str(v).strip()[:19], f) - datetime(1970, 1, 1)).total_seconds() / 3600
        except ValueError:
            pass
    return np.nan


def check(cols, rows, mapping=None, time_unit="hours"):
    """The quality report. mapping: {our name: their column}; missing names are guessed."""
    m = guess(cols)
    m.update({k: (v if v in cols else None) for k, v in (mapping or {}).items() if k in NAMES})
    n = len(rows)
    out = {"rows": n, "columns": cols, "mapping": m, "problems": [], "variables": [], "preview": [[str(r.get(c, ""))[:40] for c in cols[:12]] for r in rows[:6]],
           "cut": n >= MAX_ROWS}
    if not n:
        out["problems"].append("There are no rows.")
        return out
    who = np.array([str(r.get(m["patient"], "")).strip() if m["patient"] else "1" for r in rows])
    div = {"hours": 1.0, "minutes": 60.0, "seconds": 3600.0}.get(time_unit, 1.0)
    t = np.array([_time(r.get(m["time"])) for r in rows]) if m["time"] else np.full(n, np.nan)
    dated = m["time"] and np.isfinite(t).any() and not np.isfinite([_number(r.get(m["time"])) for r in rows[:50]]).any()
    t = t if dated else t / div
    if not m["patient"]:
        out["problems"].append("No patient column: every row is treated as one person.")
    elif (who == "").any():
        out["problems"].append("%d rows have no patient." % (who == "").sum())
    if not m["time"]:
        out["problems"].append("No time column: gaps and order can't be checked.")
    elif np.isnan(t).any():
        out["problems"].append("%d rows have a time that can't be read." % np.isnan(t).sum())
    back, gaps, dup = 0, [], 0
    for p in np.unique(who):
        q = t[who == p]
        q = q[np.isfinite(q)]
        back += int((np.diff(q) < 0).sum())
        dup += len(q) - len(np.unique(q))
        gaps.extend(np.diff(np.unique(q)).tolist())
    if back:
        out["problems"].append("Time runs backwards %d times." % back)
    if dup:
        out["problems"].append("%d rows repeat a time for the same patient." % dup)
    whole = [tuple(str(r.get(c)) for c in cols) for r in rows]
    same = n - len(set(whole))
    if same:
        out["problems"].append("%d rows are exact copies." % same)
    out.update(patients=int(len(np.unique(who))), interval_h=float(np.median(gaps)) if gaps else None, longest_gap_h=float(max(gaps)) if gaps else None)
    done = []
    for k, (lo, hi) in LIMITS.items():
        if not m[k]:
            continue
        v = np.array([_number(r.get(m[k])) for r in rows])
        ok = np.isfinite(v)
        text = sum(1 for r, o in zip(rows, ok) if not o and str(r.get(m[k]) or "").strip().lower() not in ("", "nan", "none", "null", "na"))
        med, note = float(np.median(v[ok])) if ok.any() else None, None
        if k == "temp" and med is not None and med > 60:
            note = "Looks like Fahrenheit. Prodrome uses Celsius."
        elif k == "spo2" and med is not None and med <= 1.0:
            note = "Looks like a fraction. Prodrome uses percent."
        bad = int(((v < lo) | (v > hi))[ok].sum()) if ok.any() else 0
        far = 0
        if ok.sum() > 20:
            a, b = np.quantile(v[ok], [.25, .75])
            far = int(((v[ok] < a - 3 * (b - a)) | (v[ok] > b + 3 * (b - a))).sum())
        row = {"name": k, "column": m[k], "complete": float(ok.mean()), "median": med, "low": float(v[ok].min()) if ok.any() else None, "high": float(v[ok].max()) if ok.any() else None,
               "impossible": bad, "outliers": far, "not_numbers": text, "note": note, "strip": [float(x.mean()) for x in np.array_split(ok, min(40, n))]}
        out["variables"].append(row)
        done.append(row["complete"])
        if note:
            out["problems"].append("%s: %s" % (m[k], note))
        elif bad:
            out["problems"].append("%s has %d impossible values." % (m[k], bad))
    if not done:
        out["problems"].append("No vital signs were recognised. Match the columns by hand.")
    out["completeness"] = float(np.mean(done)) if done else 0.0
    if m["label"]:
        y = np.array([_number(r.get(m["label"])) for r in rows])
        out["septic_patients"] = int(sum((y[who == p] == 1).any() for p in np.unique(who)))
    return out


def read_file(path):
    """For the command line: .csv, .json or .parquet (needs pandas and pyarrow)."""
    if str(path).endswith(".parquet"):
        import pandas as pd
        d = pd.read_parquet(path)
        return [str(c) for c in d.columns], d.head(MAX_ROWS).astype(object).where(d.notna(), None).to_dict("records")
    with open(str(path), encoding="utf-8-sig") as f:
        return read_table(f.read(), "json" if str(path).endswith(".json") else "csv")
