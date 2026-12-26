"""Six real past ICU patients (Challenge 2019, validation list only), replayed hour by hour for the Ward.

The status comes from the newest model on this computer (prodrome/icu.py), or from version 1 if this computer only has that. Both were trained on other real
patients. On a computer without the model file it comes from NEWS2, and the page says so.

docs/REAL_WARD.md is the rule for picking them and for what may be shown. In short: a fixed seed picks 3 who got sepsis and
3 who didn't, the answer holds nothing from after the replay hour, and patient numbers never leave this file.
"""
import csv
import threading

import numpy as np

from . import demo_pack, icu, inputs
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
        pack = demo_pack.read(data_dir())                   # the six patients alone, brought from another computer
        if pack:
            return pack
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
TESTS = {"wbc": "white cells", "platelets": "platelets", "creatinine": "creatinine", "urea": "urea", "bilirubin": "bilirubin", "lactate": "lactate", "glucose": "glucose",
         "bicarbonate": "bicarbonate", "ph": "blood pH", "co2": "carbon dioxide", "haemoglobin": "haemoglobin", "potassium": "potassium", "fio2": "oxygen support",
         "ast": "the liver test AST", "alp": "the liver test ALP", "base": "base excess", "calcium": "calcium", "chloride": "chloride", "magnesium": "magnesium", "phosphate": "phosphate", "ptt": "clotting time",
         "haematocrit": "haematocrit", "sao2": "blood gas oxygen", "etco2": "breathed-out carbon dioxide", "bilirubin_direct": "direct bilirubin", "troponin": "troponin", "fibrinogen": "fibrinogen"}
CALLED = {**NAME, **TESTS}
LOW_HIGH = {"hr": ("slow heart rate", "fast heart rate"), "rr": ("slow breathing", "fast breathing"), "spo2": ("low oxygen", "low oxygen"),
            "temp": ("low temperature", "high temperature"), "sbp": ("low blood pressure", "high blood pressure")}
URGENT, SOON = 7, 5                                         # NEWS2: emergency response, urgent review
GAP = 2
# SEPSIS: it has begun, so there is nothing left to predict. NEWS2: Prodrome has no ALERT, but the hospital score says to look at this patient.
RANK = {"URGENT": 0, "SEPSIS": 1, "NEWS2": 2, "CHECK": 2, "SENSOR": 3, "OK": 4, "WAITING": 5, "ENDED": 6}
CATCH_H = 12                                                # an ALERT counts as a catch if it came 1 to 12 hours before sepsis, as in the results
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


def unwell(r, trouble=()):
    """NEWS2's own rule for a check: 5 points or more, or one reading that scores 3. A reading that can't be right doesn't count."""
    pts = {k: p for k, p in r["points"].items() if trouble == () or trouble.get(k) != "impossible"}
    return sum(pts.values()) + r["o2"] >= SOON or max(pts.values()) == 3


def judge(rows, stay, z, why, setting, reasons=False):
    """Prodrome's status in place of NEWS2's, hour by hour. z: {hour: risk on the log-odds scale}, why: {hour: named readings}.
    ALERT while the risk is at the alert level. `call` marks the hours a new ALERT is raised, as counted in the results."""
    policy, at, alerted, main = icu.Policy(setting), {k: stay["series"].get(k, ((), ())) for k in inputs.VITALS}, None, "hr"
    onset, calls = stay.get("onset_h"), []
    for r in rows:
        s, trouble, most = z.get(r["t"]), inputs.problems(at, r["t"]), max(r["points"], key=r["points"].get)
        over, call = policy.step(r["t"], s) if s is not None else (False, False)
        alerted = r["t"] if call else alerted
        calls += [r["t"]] if call else []
        here = r["held"].keys() - {k for k, v in r["held"].items() if v is None} | r.get("tests", {}).keys() | ({"sbp"} if "map" in r.get("tests", {}) else set())      # readings and blood tests that are still current
        named = [k for k in why.get(r["t"], ()) if k in here] if over and reasons else []
        old = [k for k in why.get(r["t"], ()) if k not in here and r["age"].get(k)] if over and reasons else []      # still behind the risk, but too old to show as current
        status = ("SEPSIS" if onset is not None and r["t"] >= onset else "URGENT" if over else "NEWS2" if unwell(r, trouble) else
                  "WAITING" if s is None and not z.keys() & set(range(r["t"])) else "SENSOR" if trouble else "OK")
        if status == "SEPSIS":
            r["onset"], r["before"] = onset, [h for h in calls if h < onset]
        if status == "SENSOR":
            main = next(iter(trouble))
        elif [k for k in named or old if k in VITALS]:
            main = next(k for k in named or old if k in VITALS)      # the line on the card is always a vital sign
        elif r["held"][main] is None or r["points"][most] > r["points"][main]:
            main = most if r["points"][most] else next((k for k in VITALS if r["held"][k] is not None), "hr")
        r.update(status=status, main=main, risk=None if s is None else icu.sigmoid(s), z=s, call=call, alerted=alerted, named=named, old=old, trouble=trouble,
                 reasons=reasons, level=icu.sigmoid(setting["threshold"]))
    return rows


def odd(r):
    k, v = r["main"], r["held"][r["main"]]
    return None if v is None or not r["points"][k] else LOW_HIGH[k][v > USUAL[k][1]]


def say(r):
    """One plain sentence: what to do, and the reading that matters most."""
    k, off = r["main"], odd(r)
    if r["status"] == "WAITING":
        return "Waiting for the first readings."
    if r["status"] == "SEPSIS":
        caught = [h for h in r["before"] if r["onset"] - h <= CATCH_H]
        n = int(r["onset"] - (caught or r["before"] or [0])[0])
        return "Sepsis began at hour %d. " % r["onset"] + ("Prodrome alerted %d hour%s earlier." % (n, "" if n == 1 else "s") if caught else
                "Prodrome missed it: its last ALERT was %d hours earlier, too early to count." % (r["onset"] - r["before"][-1]) if r["before"] else "Prodrome missed it.")
    if r["status"] == "NEWS2":
        top = max(r["points"], key=r["points"].get)
        return "Prodrome: no sepsis alert%s. %s: check this patient." % (" now" if r.get("alerted") else "", "NEWS2 is %d" % r["score"] if r["score"] >= SOON else
                "%s alone scores 3 in NEWS2" % NAME[top].capitalize())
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
    if "risk" in r and r["status"] == "URGENT" and r["named"][0] in TESTS:
        return "%s: %s raised the risk most." % (do, TESTS[r["named"][0]])
    if "risk" in r and r["status"] == "URGENT" and not off:
        return "%s: the risk comes mostly from %s." % (do, NAME[k])
    if r["status"] == "OK" and r.get("alerted"):
        return "Keep watching: there was an ALERT at hour %d." % r["alerted"]
    return "%s: %s." % (do, off) if off else do + "."


def why(r):
    parts = ["%s %d" % (NAME[k], p) for k, p in sorted(r["points"].items(), key=lambda x: -x[1]) if p] + (["extra oxygen 2"] if r["o2"] else [])
    text = "NEWS2 score %d%s." % (r["score"], ": " + ", ".join(parts) if parts else "")
    if r.get("risk") is not None:
        more = ""
        if r["status"] == "URGENT":
            more = " The readings that raised it most: %s." % " and ".join(CALLED[k] for k in r["named"]) if r["named"] else \
                " It rests on old readings: %s." % " and ".join(CALLED[k] for k in r["old"]) if r["old"] else \
                "" if r["reasons"] else " It gives no reasons, because they didn't pass our check."
        text = "Prodrome's risk is %.1f%%. It alerts from %.1f%%.%s %s" % (100 * round(r["risk"], 4), 100 * round(r["level"], 4), more, text)      # rounded as in the answer, so the page never shows two different risks
    if r["status"] == "SEPSIS":
        text += " Prodrome predicts sepsis before it begins, so it gives no risk after that." + (" ALERTs before it: hour%s %s." % (
            "" if len(r["before"]) == 1 else "s", ", ".join("%d" % h for h in r["before"])) if r["before"] else "")
    elif r["status"] == "NEWS2" and r.get("alerted"):
        text += " The last ALERT was at hour %d." % r["alerted"]
    elif "risk" in r and r["risk"] is None and r["status"] in ("OK", "NEWS2", "SENSOR"):
        text += " Prodrome has no risk for this hour, the last in the record."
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
                m = icu.for_past(model)
                for r, s, tests, (z, named, more) in zip(rows, stays, icu.tests_on_file(paths, m), icu.past_details(paths, m)):
                    for x in r:
                        x["tests"] = tests.get(x["t"], {})
                    for x in judge(r, s, z, named, m["setting"], m["reasons"]):
                        x["ai"] = more.get(x["t"]) if x["risk"] is not None and x["status"] != "SEPSIS" else None
            _beds[folder] = [{"bed": "Bed %d" % (i + 1), "age": s["age"], "sex": s["sex"], "onset": s["onset_h"], "hours": r, "path": p}      # the path never leaves this file
                             for i, (s, r, p) in enumerate(zip(stays, rows, paths))]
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
        news = [r["score"] for r in last]
        now.sort(key=lambda i: (rank[i], i if rank[i] > 2 else 0))      # a stable sort: the rest keep their places
        moved = True
        while moved:
            moved = False
            for k in range(len(now) - 1):
                a, b = now[k], now[k + 1]
                of, least = (score, gap) if rank[a] == 0 else (news, GAP)
                if rank[a] == rank[b] < 3 and of[b] >= of[a] + least:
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
                     "odd": odd(r), "say": "This patient's record ended at hour %d." % r["t"] if ended else say(r), "why": why(r), "now": r["held"], "age_h": r["age"],
                     "points": r["points"], "missing": r["missing"], "onset": b["onset"] if b["onset"] is not None and b["onset"] <= hour else None,
                     "t": [x["t"] for x in rows], "f": {k: [x["f"][k] for x in rows] for k in VITALS}, "scores": [x["score"] for x in rows]})
        if "risk" in r:
            beds[-1].update(word={"URGENT": "ALERT", "NEWS2": "CHECK PATIENT", "SEPSIS": "SEPSIS BEGAN"}.get(beds[-1]["status"]), risk=r["risk"], risks=[x["risk"] for x in rows], level=r["level"], tests=r.get("tests", {}), named=r["named"], ai=None if ended else r.get("ai"),
                            alerts=[x["t"] for x in rows if x["call"]], checks=[x["t"] for x, y in zip(rows, [None] + rows) if x["status"] == "NEWS2" and (y is None or y["status"] != "NEWS2")])
    model = icu.load() if beds and "risk" in beds[0] else None
    m = icu.for_past(model) if model else None
    ai = {"version": icu.version(m), "reads": icu.reads(m), "try": [k for k in TRY if k in icu.reads(m)]} if m else None
    return {"ai": ai, "hour": hour, "source": "Prodrome" if beds and "risk" in beds[0] else "NEWS2", "start": START_H, "end": HOURS, "usual": USUAL, "hold": HOLD_H, "beds": beds}


TRY = {"hr": (30, 200), "rr": (5, 50), "spo2": (70, 100), "temp": (33, 42),
       "wbc": (0.1, 60), "creatinine": (0.1, 15), "lactate": (0.2, 20), "platelets": (5, 1000)}      # what the page's sliders can ask for


def what_if(bed, hour, change):
    """The SI's answer if this hour's readings had been different. Nothing is saved, and the patient's record doesn't change."""
    model, b = icu.load(), next((b for b in _load() if b["bed"] == bed), None)
    if b is None or model is None or not 1 <= hour <= len(b["hours"]) or not b["hours"][hour - 1].get("ai"):
        raise ValueError("Prodrome has no risk for this patient at this hour.")
    m = icu.for_past(model)
    for k, v in change.items():
        if k not in TRY or k not in icu.reads(m) or not TRY[k][0] <= v <= TRY[k][1]:
            raise ValueError("The SI can't try that reading.")
    risk, votes = icu.what_if(b["path"], m, hour, change)
    return {"bed": bed, "hour": hour, "change": change, "risk": risk, "votes": votes, "level": b["hours"][hour - 1]["level"]}
