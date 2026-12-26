"""Real, de-identified ICU records for the dashboard, read from open datasets on this computer. Nothing is copied or saved.

  <data folder>/challenge2019/   PhysioNet/CinC Challenge 2019: one value per hour. Only Phase 3 training patients.
  <data folder>/eicu_demo/       eICU demo: vital signs every 5 minutes

The data folder is $PRODROME_DATA, ~/prodrome-local/data/raw, or this project's own data folder (git-ignored), whichever is there first. These records show vital signs, blood tests, sepsis onset and
the ward scores. They show no Prodrome risk: the app's model was trained on simulated patients (DATA_RULES.md, 1).
"""
import csv
import os
import threading
from pathlib import Path

import numpy as np

from .scores import news2, qsofa, sirs

PROJECT_DATA = Path(__file__).resolve().parent.parent / "data"
HOURS = 72                                                  # same window as DATA_RULES.md, 3
PAGE = 12
VITALS = ("hr", "rr", "spo2", "temp", "sbp", "map")
LABS = ("lactate", "wbc", "platelets", "creatinine", "bilirubin")
SOURCES = {"c2019": "Challenge 2019", "eicu": "eICU demo"}
OUTCOMES = ("septic", "late", "never")
EICU_STAYS = 5000                                           # all of the demo (about 2,500); the first read takes several seconds

_locks = {s: threading.Lock() for s in SOURCES}             # one each, so a slow first read never holds up the other dataset
_early = threading.Event()
_cache = {}                                                 # {(folder, source): {id: row}}


class Unavailable(Exception):
    """This dataset isn't on this computer, or can't be used safely. The message is for the user."""


def data_dir():
    if os.environ.get("PRODROME_DATA"):
        return Path(os.environ["PRODROME_DATA"])
    usual = Path.home() / "prodrome-local" / "data" / "raw"
    only_a_pack = not usual.is_dir() or all(f.name == "ward_pack" for f in usual.iterdir())      # a demo pack never hides the full dataset
    return PROJECT_DATA if only_a_pack and (PROJECT_DATA / "challenge2019").is_dir() else usual


def _eicu_dir(folder):
    return next((folder / n for n in ("eicu_demo", "eicu-demo") if (folder / n).is_dir()), folder / "eicu_demo")


def _challenge(root):
    """Training patients only. The final test patients stay locked, so without the checked lists nothing is shown."""
    from .phase3.split import FOLDER, check
    if not (root / "training_setA").is_dir():
        raise Unavailable("Challenge 2019 isn't on this computer.")
    try:
        train, locked = set(check(root, "train")), set(check(root, "final_test"))
    except SystemExit as e:                                 # no lists, or they don't match the committed checksums
        raise Unavailable("Challenge 2019 is locked: %s" % e)
    if train & locked:
        raise Unavailable("Challenge 2019 is locked: a final test patient is in the training list.")
    with open(str(root / FOLDER / "survey.csv"), newline="") as f:
        return {r["id"]: {"id": r["id"], "hospital": r["hospital"], "outcome": r["status"]}
                for r in csv.DictReader(f) if r["id"] in train and r["status"] in OUTCOMES}


def _eicu(root):
    found = sorted(root.glob("**/vitalPeriodic.csv.gz")) if root.is_dir() else []
    if not found:
        raise Unavailable("The eICU demo isn't on this computer.")
    try:
        from .datasets.eicu import load_eicu
        stays = load_eicu(str(found[0].parent), EICU_STAYS, log=lambda *_: None, abx_only=True)
    except ImportError:
        raise Unavailable("Reading the eICU demo needs pandas: pip install pandas")
    from .datasets.build import _onset_hour, eligible
    rows = {}
    for st in stays:
        onset = _onset_hour(st, HOURS)
        if eligible(st, onset, HOURS):
            outcome = "never" if onset is None else "septic" if onset <= min(st["hours"], HOURS) else "late"
            rows[str(st["id"])] = {"id": str(st["id"]), "hospital": None, "outcome": outcome, "stay": dict(st, onset_h=onset)}
    return rows


def _rows(source):
    if source not in SOURCES:
        raise Unavailable("Unknown dataset.")
    folder = data_dir()
    with _locks[source]:
        key = (str(folder), source)
        if key not in _cache:
            _cache[key] = _challenge(folder / "challenge2019") if source == "c2019" else _eicu(_eicu_dir(folder))
        return _cache[key]


def read_ahead(source):
    """Read the other dataset in the background, once, so switching to it doesn't wait. Any error shows when it is opened."""
    def go():
        for other in SOURCES:
            if other != source and available()[other]:
                try:
                    _rows(other)
                except Exception:
                    pass
    if not _early.is_set():
        _early.set()
        threading.Thread(target=go, daemon=True).start()


def available():
    """Which datasets this computer has, without loading them."""
    d = data_dir()
    return {"c2019": (d / "challenge2019" / "training_setA").is_dir(), "eicu": _eicu_dir(d).is_dir()}


def listing(source="c2019", outcome="", hospital="", page=0):
    """One page of patients, in a fixed mixed order (so page 1 isn't just the first hospital)."""
    rows = _rows(source)
    counts = {o: sum(r["outcome"] == o for r in rows.values()) for o in OUTCOMES}
    ids = sorted(i for i, r in rows.items() if outcome in ("", r["outcome"]) and hospital in ("", r["hospital"]))
    ids = [ids[k] for k in np.random.default_rng(1).permutation(len(ids))]
    page = max(0, min(int(page), max(0, (len(ids) - 1) // PAGE)))
    out = []
    for i in ids[page * PAGE:(page + 1) * PAGE]:
        s = _stay(source, i)
        hr = s["series"].get("hr", ([], []))[1]
        out.append({"id": i, "hospital": rows[i]["hospital"], "outcome": rows[i]["outcome"], "age": s["age"], "sex": s["sex"],
                    "hours": s["hours"], "onset": s["onset_h"], "readings": int(sum(len(v[0]) for v in s["series"].values())),
                    "hr": [float(x) for x in np.asarray(hr, float)[::max(1, len(hr) // 40)]]})
    return {"source": source, "name": SOURCES[source], "counts": counts, "total": len(ids), "page": page,
            "pages": max(1, -(-len(ids) // PAGE)), "records": out}


def _stay(source, i):
    row = _rows(source).get(i)
    if row is None:                                         # unknown, or a patient this app may not open
        raise KeyError(i)
    if source == "eicu":
        return row["stay"]
    from .datasets.challenge2019 import read_stay
    return read_stay(str(data_dir() / "challenge2019" / ("training_set" + row["hospital"]) / (i + ".psv")))


def _scores(series, end):
    """Ward scores each hour, from values up to 4 hours old (blood tests 24). None when fewer than 3 of the 5 vital signs are
    known; any other missing value counts as normal, as in PHASE3_PLAN.md, 3."""
    from .datasets.build import NORMAL, _fio2_pct, sample
    grid = np.arange(1, int(end) + 1, dtype=float)
    raw = {k: sample(series, k, grid, 4.0) for k in ("hr", "rr", "sbp", "spo2", "temp")}
    w = {k: np.where(np.isfinite(v), v, NORMAL[k]) for k, v in raw.items()}
    gcs = sample(series, "gcs", grid, 12.0)
    w["gcs"] = np.where(np.isfinite(gcs), gcs, 15)
    w["wbc"] = sample(series, "wbc", grid, 24.0)
    w["o2"] = np.nan_to_num(_fio2_pct(sample(series, "fio2", grid, 4.0))) > 21.5
    known = sum(np.isfinite(v).astype(int) for v in raw.values()) >= 3
    return [{"t": float(t), "news2": int(n), "qsofa": int(q), "sirs": int(s)}
            for t, n, q, s, k in zip(grid, news2(w), qsofa(w), sirs(w), known) if k]


def record(source, i):
    s = _stay(source, i)
    end = min(s["hours"], HOURS)
    series = {}
    for k in VITALS + LABS:
        if k in s["series"]:
            pts = sorted((float(t), float(v)) for t, v in zip(*s["series"][k]) if 0 <= t <= end and np.isfinite(v))
            if pts:
                series[k] = pts
    onset = s["onset_h"] if s["onset_h"] is not None and s["onset_h"] <= end else None
    scores = _scores(s["series"], end)
    first = next((x["t"] for x in scores if x["news2"] >= 5), None)
    return {"source": source, "name": SOURCES[source], "id": i, "hospital": _rows(source)[i]["hospital"],
            "outcome": _rows(source)[i]["outcome"], "age": s["age"], "sex": s["sex"], "hours": end, "onset": onset,
            "series": series, "scores": scores, "first_news2": first}
