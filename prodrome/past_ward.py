"""Six real past ICU patients (Challenge 2019, validation list only), replayed hour by hour for the Ward.

The status comes from version 1 of the simple model (prodrome/icu.py), trained on other real patients. On a computer without the
model file it comes from NEWS2, and the page says so.

docs/REAL_WARD.md is the rule for picking them and for what may be shown. In short: a fixed seed picks 3 who got sepsis and
3 who didn't, the answer holds nothing from after the replay hour, and patient numbers never leave this file.
"""
import csv
import threading

import numpy as np

from . import icu, inputs
from .records import HOURS, Unavailable, data_dir
from .scores import news2

SEED = 20261224
START_H = 12                                                # the replay opens here
MIN_ONSET_H, MIN_HOURS = 12, 24


def pick(rows, val):
    """-> six rows in bed order. `rows` is the split's survey (id, hospital, status, last_h: the onset hour if septic), `val` the validation ids."""
    val, rng = set(val), np.random.default_rng(SEED)
    out = []
    for status, least in (("septic", MIN_ONSET_H), ("never", MIN_HOURS)):
        group = sorted((r for r in rows if r["id"] in val and r["status"] == status and float(r["last_h"]) >= least), key=lambda r: r["id"])
        if len(group) < 3:
            raise Unavailable("There aren't enough validation patients to pick from.")
        out += [group[i] for i in rng.permutation(len(group))[:3]]
    return [out[i] for i in rng.permutation(6)]


def chosen():
    """The six patients on this computer. Raises Unavailable if the dataset or its checked lists are missing."""
    from .phase3.split import FOLDER, check
    root = data_dir() / "challenge2019"
    if not (root / "training_setA").is_dir():
        raise Unavailable("Challenge 2019, the dataset with the real patients, isn't on this computer.")
    try:
        parts = {p: set(check(root, p)) for p in ("train", "val", "final_test")}
    except SystemExit as e:                                 # no lists, or they don't match the committed checksums
        raise Unavailable("Challenge 2019 is locked: %s" % e)
    if parts["val"] & (parts["train"] | parts["final_test"]):
        raise Unavailable("Challenge 2019 is locked: the patient lists overlap.")
    with open(str(root / FOLDER / "survey.csv"), newline="") as f:
        return root, pick(list(csv.DictReader(f)), parts["val"])


VITALS = ("hr", "rr", "spo2", "temp", "sbp")
HOLD_H = {"hr": 2, "rr": 2, "spo2": 2, "temp": 8, "sbp": 4}      # after this many hours without a new reading, it counts as missing
USUAL = {"hr": (51, 90), "rr": (12, 20), "spo2": (96, 100), "temp": (36.1, 38.0), "sbp": (111, 219)}      # scores 0 in NEWS2
NAME = {"hr": "heart rate", "rr": "breathing", "spo2": "oxygen", "temp": "temperature", "sbp": "blood pressure"}
LOW_HIGH = {"hr": ("slow heart rate", "fast heart rate"), "rr": ("slow breathing", "fast breathing"), "spo2": ("low oxygen", "low oxygen"),
            "temp": ("low temperature", "high temperature"), "sbp": ("low blood pressure", "high blood pressure")}
URGENT, SOON = 7, 5                                         # NEWS2: emergency response, urgent review
GAP = 2
RANK = {"URGENT": 0, "CHECK": 1, "SENSOR": 2, "OK": 3, "WAITING": 4, "ENDED": 5}
_NORMAL = {"hr": 75.0, "rr": 16.0, "spo2": 98.0, "temp": 37.0, "sbp": 120.0, "gcs": 15.0}
_lock = threading.Lock()
_beds = {}                                                  # {data folder: six patients}, each hour worked out from the past only


def points(k, v):
    """NEWS2 points for one reading alone. A missing reading scores nothing."""
    return 0 if v is None else int(news2({n: np.array([v if n == k else x]) for n, x in _NORMAL.items()})[0])


def follow(stay):
    """One patient's hours, oldest first. Each hour uses only readings up to it, so cutting the record short changes nothing before the cut."""
    s = stay["series"]
    at = {k: {int(t): float(v) for t, v in zip(*s[k]) if np.isfinite(v)} for k in VITALS + ("fio2",) if k in s}
    last, main, out, begun = {}, "hr", [], False
    for t in range(1, int(min(stay["hours"], HOURS)) + 1):
        new = {k: at.get(k, {}).get(t) for k in VITALS}
        last.update({k: (t, v) for k, v in new.items() if v is not None})
        begun = begun or bool(last)
        if t in at.get("fio2", {}):
            f = at["fio2"][t]
            last["fio2"] = (t, f * 100 if f <= 1 else f)
        held = {k: last[k][1] if k in last and t - last[k][0] <= HOLD_H[k] else None for k in VITALS}
        pts = {k: points(k, v) for k, v in held.items()}
        o2 = 2 if "fio2" in last and t - last["fio2"][0] <= 4 and last["fio2"][1] > 21.5 else 0
        score, missing = sum(pts.values()) + o2, [k for k in VITALS if held[k] is None]
        status = ("WAITING" if not begun else "URGENT" if score >= URGENT else "CHECK" if score >= SOON or max(pts.values()) == 3
                  else "SENSOR" if missing else "OK")
        if status == "SENSOR":
            main = missing[0]
        elif held[main] is None or max(pts.values()) > pts[main]:      # stay with the same reading until another one matters more
            main = max(VITALS, key=lambda k: (pts[k], held[k] is not None))
        out.append({"t": t, "f": new, "held": held, "age": {k: t - last[k][0] if k in last else None for k in VITALS},
                    "points": pts, "o2": o2, "score": score, "missing": missing, "status": status, "main": main})
    return out


def judge(rows, stay, z, why, setting, reasons=False):
    """Prodrome's status in place of NEWS2's, hour by hour. z: {hour: risk on the log-odds scale}, why: {hour: named readings}.
    ALERT while the risk is at the alert level. `call` marks the hours a new ALERT is raised, as counted in the results."""
    policy, at, alerted, main = icu.Policy(setting), {k: stay["series"].get(k, ((), ())) for k in inputs.VITALS}, None, "hr"
    for r in rows:
        s, trouble, most = z.get(r["t"]), inputs.problems(at, r["t"]), max(r["points"], key=r["points"].get)
        over, call = policy.step(r["t"], s) if s is not None else (False, False)
        alerted = r["t"] if call else alerted
        named = [k for k in why.get(r["t"], ()) if r["held"][k] is not None] if over and reasons else []
        old = [k for k in why.get(r["t"], ()) if r["held"][k] is None and r["age"].get(k)] if over and reasons else []      # still behind the risk, but too old to show as current
        status = "URGENT" if over else "WAITING" if s is None else "SENSOR" if trouble else "OK"
        if status == "SENSOR":
            main = next(iter(trouble))
        elif named or old:
            main = (named or old)[0]
        elif r["held"][main] is None or r["points"][most] > r["points"][main]:
            main = most if r["points"][most] else next((k for k in VITALS if r["held"][k] is not None), "hr")
        r.update(status=status, main=main, risk=None if s is None else icu.sigmoid(s), z=s, call=call, alerted=alerted, named=named, old=old, trouble=trouble,
                 reasons=reasons, level=icu.sigmoid(setting["threshold"]))
    return rows


def say(r):
    """One plain sentence: what to do, and the reading that matters most."""
    k, v = r["main"], r["held"][r["main"]]
    odd = None if v is None or not r["points"][k] else LOW_HIGH[k][v > USUAL[k][1]]
    if r["status"] == "WAITING":
        return "Waiting for the first readings."
    if r["status"] == "SENSOR":
        a, wrong = r["age"][k], r.get("trouble", {}).get(k)
        if wrong == "impossible":
            return "The last %s reading can't be right." % NAME[k]
        if wrong == "frozen":
            return "The %s hasn't changed for hours, so it may be stuck." % NAME[k]
        return "No %s recorded %s." % (NAME[k], "yet" if a is None else "for %d hours" % a)      # an old record: there is no sensor to check
    do = {"URGENT": "Get a clinician now", "CHECK": "Ask a clinician to check soon", "OK": "Keep watching"}[r["status"]]
    if "risk" in r and r["status"] == "URGENT" and not r["named"] and r["old"]:
        a = int(r["age"][k])
        return "%s: the risk is high, but the last %s reading is %d hour%s old." % (do, NAME[k], a, "" if a == 1 else "s")
    if "risk" in r and r["status"] == "URGENT" and not r["named"]:
        return do + ": the risk is high."
    if "risk" in r and r["status"] == "URGENT" and not odd:
        return "%s: the risk comes mostly from %s." % (do, NAME[k])
    if r["status"] == "OK" and r.get("alerted"):
        return "Keep watching: there was an ALERT at hour %d." % r["alerted"]
    return "%s: %s." % (do, odd) if odd else do + "."


def why(r):
    parts = ["%s %d" % (NAME[k], p) for k, p in sorted(r["points"].items(), key=lambda x: -x[1]) if p] + (["extra oxygen 2"] if r["o2"] else [])
    text = "NEWS2 score %d%s." % (r["score"], ": " + ", ".join(parts) if parts else "")
    if r.get("risk") is not None:
        more = ""
        if r["status"] == "URGENT":
            more = " The readings that raised it most: %s." % " and ".join(NAME[k] for k in r["named"]) if r["named"] else \
                " It rests on old readings: %s." % " and ".join(NAME[k] for k in r["old"]) if r["old"] else \
                "" if r["reasons"] else " It gives no reasons, because they didn't pass our check."
        text = "Prodrome's risk is %.1f%%. It alerts from %.1f%%.%s %s" % (100 * r["risk"], 100 * r["level"], more, text)
    return text + (" Not counted, no recent reading: %s." % ", ".join(NAME[k] for k in r["missing"]) if r["missing"] else "")


def _load():
    folder = str(data_dir())
    with _lock:
        if folder not in _beds:
            from .datasets.challenge2019 import read_stay
            root, six = chosen()
            paths = [root / ("training_set" + r["hospital"]) / (r["id"] + ".psv") for r in six]
            stays, model = [read_stay(str(p)) for p in paths], icu.load()
            rows = [follow(s) for s in stays]
            if model:
                m = model["past"]
                rows = [judge(r, s, *icu.past_scores(p, m), m["setting"], m["reasons"]) for r, s, p in zip(rows, stays, paths)]
            _beds[folder] = [{"bed": "Bed %d" % (i + 1), "age": s["age"], "sex": s["sex"], "onset": s["onset_h"], "hours": r}
                             for i, (s, r) in enumerate(zip(stays, rows))]
        return _beds[folder]


def status_at(b, hour):
    return "ENDED" if hour > len(b["hours"]) else b["hours"][hour - 1]["status"]


def order(beds, hour):
    """Bed numbers, most urgent status first. Among URGENT or CHECK SOON beds, one overtakes another only if its score is
    GAP points higher (or its risk clearly higher), so nearly equal beds don't swap places every hour. Other beds stay in bed order."""
    now = list(range(len(beds)))
    for h in range(1, hour + 1):
        rank = [RANK[status_at(b, h)] for b in beds]
        last = [b["hours"][min(h, len(b["hours"])) - 1] for b in beds]
        ours = any("risk" in r for r in last)
        score, gap = [r["z"] if r.get("z") is not None else -99 for r in last] if ours else [r["score"] for r in last], icu.WORSE if ours else GAP
        now.sort(key=lambda i: (rank[i], i if rank[i] > 1 else 0))      # a stable sort: the rest keep their places
        moved = True
        while moved:
            moved = False
            for k in range(len(now) - 1):
                a, b = now[k], now[k + 1]
                if rank[a] == rank[b] < 2 and score[b] >= score[a] + gap:
                    now[k], now[k + 1], moved = b, a, True
    return now


def state(hour):
    """The ward at one hour. Nothing recorded later is in the answer, and neither is a sepsis onset that hasn't happened yet."""
    hour, beds = int(min(max(hour, 1), HOURS)), []
    six = _load()
    for b in (six[i] for i in order(six, hour)):
        rows = b["hours"][:hour]
        r, ended = rows[-1], hour > len(b["hours"])
        beds.append({"bed": b["bed"], "age": b["age"], "sex": b["sex"], "status": "ENDED" if ended else r["status"], "score": r["score"], "main": r["main"],
                     "say": "This patient's record ended at hour %d." % r["t"] if ended else say(r), "why": why(r), "now": r["held"], "age_h": r["age"],
                     "points": r["points"], "missing": r["missing"], "onset": b["onset"] if b["onset"] is not None and b["onset"] <= hour else None,
                     "t": [x["t"] for x in rows], "f": {k: [x["f"][k] for x in rows] for k in VITALS}, "scores": [x["score"] for x in rows]})
        if "risk" in r:
            beds[-1].update(word={"URGENT": "ALERT"}.get(beds[-1]["status"]), risk=r["risk"], risks=[x["risk"] for x in rows], level=r["level"], named=r["named"],
                            alerts=[x["t"] for x in rows if x["call"]])
    return {"hour": hour, "source": "Prodrome" if beds and "risk" in beds[0] else "NEWS2", "start": START_H, "end": HOURS, "usual": USUAL, "hold": HOLD_H, "beds": beds}
