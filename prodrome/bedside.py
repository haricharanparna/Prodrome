"""Plain sentences for the bedside screen: what changed, what to check when Prodrome is unsure, and when each sensor
last gave a good reading. They only describe records the gateway has already scored: nothing here changes a risk or a status.
"""
from .config import BASE_FEATURES, GROUPS, SQI_REJECT

GROUP = {f: g for g, fs in GROUPS.items() for f in fs if f in BASE_FEATURES}

# the vital signs a nurse would recognise: name, unit, decimals, change per hour that counts as rising or falling
PLAIN = [("hr", "Heart rate", "", 0, 2.0), ("resp_rate", "Breathing rate", "", 0, 1.0),
         ("spo2", "Oxygen level", " points", 0, 1.0), ("t_core", "Body temperature", " °C", 1, 0.2),
         ("t_periph", "Finger temperature", " °C", 1, 0.4)]
FAR = 1.5                # standard deviations from this patient's normal before we call it a change
WINDOW_H = 0.5           # average over half an hour, so that one odd reading doesn't decide the sentence
MAX_TREND_H = 12
MISSING_H = 0.25         # a sensor silent this long is asked about; a shorter gap is usually movement

SENSOR = {"pulse": ("pulse sensor", "Check the pulse sensor: snug on a clean finger, with the hand still."),
          "temp": ("temperature sensors", "Check the temperature sensors: flat against the skin and plugged in."),
          "breath": ("camera", "Check the camera: face and chest in view, lights on, nothing in the way.")}
UNSURE = {"poor signal quality": "The risk looks raised, but too much of the last hour's signal is poor or missing.",
          "model uncertain": "The risk looks raised, but the readings don't clearly match sepsis or this patient's normal.",
          "ensemble members disagree": "The risk looks raised, but the models inside Prodrome disagree with each other."}


def usable(rec, f):
    """The measured value, or None if it is missing or its sensor's signal was too poor to use."""
    v = rec["features"].get(f)
    if v is None or v != v or (rec.get("sqi") or {}).get(GROUP[f], 0) < SQI_REJECT:
        return None
    return float(v)


def _mean(recs, i, f, end, key=None):
    """Mean over the half hour up to `end`, looking back from record i. None without at least 3 readings."""
    out = []
    while i >= 0 and recs[i]["t_hours"] > end - WINDOW_H - 1e-6:
        if recs[i]["t_hours"] <= end + 1e-6:
            v = usable(recs[i], f)
            if v is not None:
                out.append(v if key is None else float((recs[i].get(key) or {}).get(f) or 0.0))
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


def what_changed(recs, i):
    """One sentence about record i: the vital sign furthest from this patient's normal, and where it is heading."""
    r = recs[i]
    if str(r["status"]).startswith("NO SIGNAL"):
        return "No sensor is giving a usable reading, so there is nothing new to compare."
    if r.get("risk") is None:
        return "Still learning this patient's normal."
    best = None
    for f, name, unit, d, tol in PLAIN:
        z = _mean(recs, i, f, r["t_hours"], "z")
        if z is not None and abs(z) >= FAR and (best is None or abs(z) > abs(best[0])):
            best = (z, f, name, unit, d, tol)
    if best is None:
        if all(_mean(recs, i, p[0], r["t_hours"]) is None for p in PLAIN):
            return "Too few good readings in the last half hour to say what changed."
        return "No main vital sign is far from this patient's normal."
    z, f, name, unit, d, tol = best
    where = "above" if z > 0 else "below"
    normal = (r.get("normal") or {}).get(f)
    by = None if normal is None else round((_mean(recs, i, f, r["t_hours"]) - normal) * (1 if z > 0 else -1), d)
    amount = "%.*f%s %s" % (d, by, unit, where) if by and by > 0 else "a little " + where if by is not None else where
    sign, hours = _trend(recs, i, f, tol)
    trend = "steady over the last hour" if not sign else "%s for %s" % (
        "rising" if sign > 0 else "falling", "1 hour" if hours == 1 else "%d hours" % hours)
    return "%s is %s this patient's normal and %s." % (name, amount, trend)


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
    hour = {g: _seen(recs, i, g, 1.0) for g in SENSOR}
    worst = min(SENSOR, key=lambda g: (_seen(recs, i, g, MISSING_H), hour[g]))
    if reason == "poor signal quality" or _seen(recs, i, worst, MISSING_H) == 0:
        if reason != "poor signal quality":
            why += " The %s isn't giving a good reading." % SENSOR[worst][0] if worst != "temp" \
                else " The temperature sensors aren't giving a good reading."
        return {"kind": "sensor", "sensor": worst, "why": why, "ask": SENSOR[worst][1]}
    return {"kind": "bp", "sensor": None, "why": why, "ask": "Take a blood pressure and type the top number."}


def annotate(recs):
    """Add the sentence and the check to each record once (a live bed's older records keep theirs)."""
    for i, r in enumerate(recs):
        if "changed" not in r:
            r["changed"] = what_changed(recs, i)
            r["check"] = check_one_thing(recs, i)
    return recs


def last_good(recs):
    """Minutes from each sensor's last usable reading to the newest record; None if it never gave one."""
    out = dict.fromkeys(SENSOR)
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
