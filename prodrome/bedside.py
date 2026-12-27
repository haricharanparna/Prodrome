"""Plain sentences for the bedside screen: what changed, what to check when Prodrome is unsure, and when each sensor
last gave a good reading. They only describe records the gateway has already scored: nothing here changes a risk or a status.
"""
import math

from .config import BASE_FEATURES, GROUPS, SQI_REJECT

GROUP = {f: g for g, fs in GROUPS.items() for f in fs if f in BASE_FEATURES}

# the four vital signs on the monitor: name, unit, decimals shown, change per hour that counts as rising or falling
PLAIN = [("hr", "Heart rate", "", 0, 2.0), ("resp_rate", "Breathing", "", 0, 1.0),
         ("spo2", "Oxygen", " points", 0, 1.0), ("t_core", "Temperature", " \u00b0F", 1, 0.2)]
RANGE_SD = 2.0           # this patient's normal range is their own mean +/- this many standard deviations
WINDOW_H = 0.5           # trends compare half-hour averages, so that one odd reading doesn't decide them
MAX_TREND_H = 12
MISSING_H = 0.25         # a sensor silent this long is asked about; a shorter gap is usually movement

SENSOR = {"pulse": ("pulse sensor", "Check the pulse sensor: snug on a clean finger, with the hand still."),
          "temp": ("temperature sensors", "Check the temperature sensors: flat against the skin and plugged in."),
          "breath": ("camera", "Check the camera: face and chest in view, lights on, nothing in the way."),
          "motion": ("motion sensor", "Check the motion sensor: flat on the chest and plugged in.")}
# Which connected sensors can give each vital sign. A live recording lists what was connected when it started.
SOURCES = {"hr": ("ppg", "ecg", "camera"), "spo2": ("ppg",), "resp_rate": ("camera", "imu", "ppg"), "t_core": ("t_core",)}
UNSURE = {"poor signal quality": "The risk looks raised, but too much of the last hour's signal is poor or missing.",
          "model uncertain": "The risk looks raised, but the readings don't clearly match sepsis or this patient's normal.",
          "ensemble members disagree": "The risk looks raised, but the models inside Prodrome disagree with each other."}


def usable(rec, f):
    """The measured value, or None if it is missing or its sensor's signal was too poor to use."""
    v = rec["features"].get(f)
    if v is None or v != v or (rec.get("sqi") or {}).get(GROUP[f], 0) < SQI_REJECT:
        return None
    return float(v)


def not_fitted(rec):
    """Vital signs this bed has no sensor for, so nobody is told to check one it doesn't have. A sensor that was connected and
    then failed is not in here. Empty for simulated beds and older recordings, which don't list their sensors."""
    s = rec.get("sensors")
    return [f for f in SOURCES if not any(x in s for x in SOURCES[f])] if s else []


def _asks(rec):
    """{sensor group: which entry of SENSOR to ask about}, for the groups this bed has a sensor for."""
    s, none = rec.get("sensors"), not_fitted(rec)
    out = {g: g for g in SENSOR if any(f not in none for f in SOURCES if GROUP[f] == g)}
    if s and "pulse" in out and "ppg" not in s and "ecg" not in s:
        out["pulse"] = "breath"                             # heart rate comes from the camera here
    if s and "breath" in out and "camera" not in s:
        out["breath"] = "motion" if "imu" in s else "pulse"
    return out


def _mean(recs, i, f, end):
    """Mean over the half hour up to `end`, looking back from record i. None without at least 3 readings."""
    out = []
    while i >= 0 and recs[i]["t_hours"] > end - WINDOW_H - 1e-6:
        if recs[i]["t_hours"] <= end + 1e-6:
            v = usable(recs[i], f)
            if v is not None:
                out.append(v)
        i -= 1
    return sum(out) / len(out) if len(out) >= 3 else None


def _trend(recs, i, f, tol):
    """(+1 rising, -1 falling, 0 steady; for how many whole hours)."""
    t, now, sign, hours = recs[i]["t_hours"], _mean(recs, i, f, recs[i]["t_hours"]), 0, 0
    for k in range(1, MAX_TREND_H + 1):
        before = _mean(recs, i, f, t - k)
        if before is None or abs(now - before) < tol:
            break
        s = 1 if now > before else -1
        if sign and s != sign:
            break
        sign, hours, now = s, k, before
    return sign, hours


def shown(v, d):
    """The number as the page prints it: rounded half up to d decimals, like JavaScript's toFixed."""
    return math.floor(v * 10 ** d + 0.5) / 10 ** d


def normal_range(mean, sd, f):
    """[low, high] of this patient's normal for one vital sign, or None.

    The only definition of "normal" in the app: the sentence, the box around a number and the shaded band all use it.
    Rounded inward to the decimals shown, so a number called outside is never printed inside its own range."""
    if mean is None or sd is None or not sd > 0:
        return None
    k = 10 ** next(p[3] for p in PLAIN if p[0] == f)
    lo = math.ceil((mean - RANGE_SD * sd) * k - 1e-6) / k
    hi = math.floor((mean + RANGE_SD * sd) * k + 1e-6) / k
    if f == "spo2":
        hi = min(100.0, hi)
    return [lo, hi] if hi > lo else None


def normal_ranges(rec):
    """{vital: [low, high]} for a record. None if it stores no normal, as in older recordings."""
    mean, sd = rec.get("normal"), rec.get("sd")
    if not (mean and sd):
        return None
    none = not_fitted(rec)                                  # no sensor, so no normal was ever learned
    return {p[0]: None if p[0] in none else normal_range(mean.get(p[0]), sd.get(p[0]), p[0]) for p in PLAIN}


def points(f, x):
    """NEWS2 points (scale 1) for one vital sign: how far it is from normal for anyone, 0 to 3."""
    edges, pts = {"hr": ((40, 50, 90, 110, 130), (3, 1, 0, 1, 2, 3)), "resp_rate": ((8, 11, 20, 24), (3, 1, 0, 2, 3)),
                  "spo2": ((91, 93, 95), (3, 2, 1, 0)), "t_core": ((35.0, 36.0, 38.0, 39.0), (3, 1, 0, 1, 2))}[f]
    return pts[sum(x > e for e in edges)]


def outside(rec):
    """Vital signs outside this patient's normal now, furthest first: [(entry of PLAIN, distance past the range)].
    The distance is negative below the range. It is measured from the edge of the range, on the numbers as shown.
    Furthest = most NEWS2 points, then most standard deviations past the range. On deviations alone, a breathing rate of 32
    and an oxygen of 94% come out about equal, though the first is much further from normal for anyone."""
    rng, sd, out = normal_ranges(rec) or {}, rec.get("sd") or {}, []
    for p in PLAIN:
        f, d = p[0], p[3]
        v, r = usable(rec, f), rng.get(f)
        if v is None or r is None:
            continue
        x = shown(v, d)
        by = x - r[1] if x > r[1] else x - r[0] if x < r[0] else 0
        if by:
            out.append(((points(f, x), abs(by) / sd[f]), p, round(by, d)))
    return [(p, by) for _, p, by in sorted(out, key=lambda o: o[0], reverse=True)]


def _amount(p, by):
    return "%.*f%s %s" % (p[3], abs(by) * (1.8 if p[0] == "t_core" else 1), p[2][:-1] if p[2] == " points" and abs(by) == 1 else p[2], "above" if by > 0 else "below")


def what_changed(recs, i):
    """(sentence, short line) about record i: the vital sign furthest outside this patient's normal, and its trend."""
    r = recs[i]
    if str(r["status"]).startswith("NO SIGNAL"):
        return "No sensor is giving a usable reading, so there is nothing new to compare.", "No usable readings"
    if r.get("risk") is None:
        return "Still learning this patient's normal.", "Still learning normal"
    if not normal_ranges(r):
        return "This recording has no normal range to compare with.", "No normal range"
    if all(usable(r, p[0]) is None for p in PLAIN):
        return "There is no good reading right now.", "No good reading right now"
    out = outside(r)
    if not out:
        none = not_fitted(r)
        gone = [p[1].lower() for p in PLAIN if usable(r, p[0]) is None and p[0] not in none]
        if gone:
            names = " or ".join([", ".join(gone[:-1]), gone[-1]] if len(gone) > 1 else gone)
            return "There is no %s reading right now. The rest are within this patient's normal." % names, "No %s reading" % names
        return "No reading is outside this patient's normal.", "Readings within normal"
    p, by = out[0]
    f, name, _, _, tol = p
    sentence = "%s is %s this patient's normal" % (name, _amount(p, by))
    if _mean(recs, i, f, r["t_hours"]) is not None:
        sign, hours = _trend(recs, i, f, tol)
        sentence += " and steady over the last hour" if not sign else " and %s for %s" % (
            "rising" if sign > 0 else "falling", "1 hour" if hours == 1 else "%d hours" % hours)
    return sentence + ".", "%s %s normal" % (name, _amount(p, by))


def _seen(recs, i, g, hours):
    """Share of the records in the last `hours` that have a usable reading from sensor group g."""
    t, n, ok = recs[i]["t_hours"], 0, 0
    while i >= 0 and recs[i]["t_hours"] > t - hours - 1e-6:
        n += 1
        ok += any(usable(recs[i], f) is not None for f in GROUPS[g])
        i -= 1
    return ok / float(n)


def check_one_thing(recs, i):
    """For a REVIEW: why Prodrome is unsure, and the one quick check that would help. None for any other status."""
    status = str(recs[i]["status"])
    if not status.startswith("REVIEW"):
        return None
    reason = status[status.rfind("(") + 1:].rstrip(")") if "(" in status else ""
    why = UNSURE.get(reason, "The risk looks raised, but Prodrome isn't sure.")
    asks = _asks(recs[i])
    hour = {g: _seen(recs, i, g, 1.0) for g in asks}
    worst = min(asks, key=lambda g: (_seen(recs, i, g, MISSING_H), hour[g]))
    if reason == "poor signal quality" or _seen(recs, i, worst, MISSING_H) == 0:
        worst = asks[worst]
        if reason != "poor signal quality":
            why += " The %s isn't giving a good reading." % SENSOR[worst][0] if worst != "temp" \
                else " The temperature sensors aren't giving a good reading."
        return {"kind": "sensor", "sensor": worst, "why": why, "ask": SENSOR[worst][1]}
    return {"kind": "bp", "sensor": None, "why": why, "ask": "Take a blood pressure and type the top number."}


def annotate(recs):
    """Add the sentence, its short form and the check to each record once (a live bed's older records keep theirs)."""
    for i, r in enumerate(recs):
        if "changed" not in r:
            r["changed"], r["short"] = what_changed(recs, i)
            r["check"] = check_one_thing(recs, i)
    return recs


def last_good(recs):
    """Minutes from each sensor's last usable reading to the newest record; None if it never gave one.
    Sensors this bed doesn't have are left out."""
    out = dict.fromkeys(_asks(recs[-1]))
    for r in reversed(recs):
        for g in out:
            if out[g] is None and any(usable(r, f) is not None for f in GROUPS[g]):
                out[g] = round((recs[-1]["t_hours"] - r["t_hours"]) * 60)
        if None not in out.values():
            break
    return out


def status_hours(recs):
    """How long the newest record's kind of status (its first word) has lasted, in hours."""
    first = str(recs[-1]["status"]).split(" ")[0]
    since = recs[-1]["t_hours"]
    for r in reversed(recs):
        if str(r["status"]).split(" ")[0] != first:
            break
        since = r["t_hours"]
    return recs[-1]["t_hours"] - since
