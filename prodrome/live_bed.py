"""The live bed on the laptop: vital signs from the Raspberry Pi (link.py), readings typed in by staff, and the model that fits them.

The rules are in VERSION2_PLAN.md, 9c:
  - A missing reading never counts as normal. There is a model for every combination, and "Oxygen not measured" or "Temperature
    not measured" stays beside any OK. Without a recent heart rate or breathing rate there is no risk at all.
  - A chest skin temperature isn't used until a thermometer reading has corrected it.
  - Typed oxygen counts for 2 hours and typed temperature for 8. Then the bed goes back to the model without it.
  - A change of model alone never ends an ALERT.
"""
import json
import math
import threading
import time
from pathlib import Path

import numpy as np

from . import icu, inputs as I, vault

SILENT_H = 0.25                                             # a sensor silent for this long needs a look
SLOT_H = 1 / 12                                             # one line on the page for every 5 minutes
CORRECT_H = 0.5                                             # the skin reading must be this close in time to the thermometer
KEEP_H = 72
USUAL = {"hr": [51, 90], "resp_rate": [12, 20], "spo2": [96, 100], "t_core": [36.1, 38.0]}       # scores 0 in NEWS2
PAGE = {"hr": "hr", "rr": "resp_rate", "spo2": "spo2", "temp": "t_core"}
SOURCES = {"hr": ("ppg", "ecg", "camera"), "rr": ("camera", "imu", "ppg"), "spo2": ("ppg",), "skin": ("t_core",)}
SAY = {"hr": ("Heart rate", 0), "rr": ("Breathing", 0), "spo2": ("Oxygen", 0), "temp": ("Temperature", 1)}
TYPED = {"spo2": "oxygen", "temp": "temperature"}
LOST = "NO SIGNAL - no recent heart rate or breathing"


class Refused(ValueError):
    """A typed reading that can't be right. The message is for the user."""


def model_for(have):
    """The model trained on exactly these readings. None without heart rate and breathing."""
    if not {"hr", "rr"} <= set(have):
        return None
    return {(False, False): "heart rate and breathing", (False, True): "heart rate, breathing and temperature",
            (True, False): "heart rate, breathing and oxygen", (True, True): icu.ALL_FOUR}["spo2" in have, "temp" in have]


class LiveBed:
    def __init__(self, path, models=None, clock=time.time):
        """path: where messages and typed readings are kept, so a restart of the laptop loses nothing."""
        self.path, self.models, self.clock, self.lock = Path(path), models, clock, threading.RLock()
        self._clear()
        if self.path.exists():                              # what was shown then is read back, not worked out again
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    m = json.loads(vault.unseal(line))
                    self._take(m, judge=False)
                    for r in m["shown"]:
                        self._add(r)
                    self.alert = m["alert"]
                except vault.Locked:
                    if not vault.on():
                        raise                               # never start an empty bed over records that can't be read
                    continue
                except (ValueError, KeyError, TypeError):
                    continue                                # a line cut short by a crash

    def _clear(self):
        self.at = {k: [] for k in ("hr", "rr", "spo2", "skin")}
        self.fresh = []
        self.typed, self.records, self.seen, self.sensors = [], [], {}, []
        self.start = self.rx = self.session = self.alert = None
        self.simulated, self.now, self.offset = False, 0.0, 0.0

    # ------------------------------------------------------------- what comes in
    def receive(self, m):
        """One checked message from the Raspberry Pi. The same reading sent twice counts once."""
        msg = {"rx": self.clock(), "session": str(m["session"])[:32], "now_s": float(m["now_s"]), "sensors": [str(s)[:12] for s in m["sensors"]][:8],
               "simulated": bool(m["simulated"]), "readings": [{k: None if r.get(k) is None else float(r[k]) for k in ("n", "t_s", "hr", "rr", "spo2", "skin")} for r in m["readings"]]}
        if any(r["n"] is None or r["t_s"] is None or not math.isfinite(r["t_s"]) or r["t_s"] > msg["now_s"] + 1 for r in msg["readings"]):
            raise ValueError("bad time")
        with self.lock:
            if self.start is not None and (msg["simulated"] != self.simulated or msg["rx"] - self.rx > KEEP_H * 3600):
                self._clear()                               # simulated and real readings never share a bed
                self.path.unlink()
            self._take(msg)
            self._keep(msg)

    def type_in(self, vital, value, minutes_ago=0.0):
        """Oxygen or temperature measured by staff."""
        if vital not in TYPED:
            raise Refused("Only oxygen or temperature can be typed in.")
        try:
            v, ago = float(value), float(minutes_ago)
        except (TypeError, ValueError):
            raise Refused("Type a number.")
        lo, hi = I.POSSIBLE[I.VITALS.index(vital)]
        if not lo <= v <= hi:
            raise Refused("%s must be between %g and %g." % (TYPED[vital].capitalize(), lo, hi))
        if not math.isfinite(ago) or ago < 0:
            raise Refused("The time can't be in the future.")
        if ago > 60 * I.HOLD_H[I.VITALS.index(vital)]:
            raise Refused("That reading is too old to count. Take a new one.")
        with self.lock:
            if self.start is None:
                raise Refused("There is no live bed yet.")
            msg = {"typed": vital, "value": v, "t": self.time_now() - ago / 60}
            msg["seen"] = self.time_now()
            self._take(msg)
            self._keep(msg)

    def _keep(self, msg):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(str(self.path), "a", encoding="utf-8") as f:
            f.write(vault.seal(json.dumps(dict(msg, shown=self.fresh, alert=self.alert))) + "\n")

    def time_now(self):
        """Hours on this bed's clock. A pretend Raspberry Pi runs faster than real time, so its own clock is used."""
        return self.now if self.simulated or self.rx is None else max(self.now, (self.clock() - self.start) / 3600)

    def _take(self, m, judge=True):
        self.fresh = []
        if "typed" in m:
            self.typed.append((m["t"], m["typed"], m["value"], self._skin_at(m["t"]) if m["typed"] == "temp" else None))
            self.now = max(self.now, m["seen"])
            return self._judge(self.now) if judge else None
        if self.start is None:
            first = min((r["t_s"] for r in m["readings"]), default=m["now_s"])
            self.start, self.offset, self.session = m["rx"] - (m["now_s"] - first), -first / 3600, m["session"]
        if m["session"] != self.session:                    # the Raspberry Pi restarted: its clock starts again
            self.session = m["session"]
            if m["simulated"]:
                self.offset = self.now + SLOT_H - min((r["t_s"] for r in m["readings"]), default=0) / 3600
        self.sensors, self.simulated, self.rx = m["sensors"], m["simulated"], m["rx"]
        due = None
        for r in sorted(m["readings"], key=lambda r: r["t_s"]):
            if r["n"] <= self.seen.get(m["session"], -1):
                continue
            self.seen[m["session"]] = r["n"]
            t = r["t_s"] / 3600 + self.offset if self.simulated else (m["rx"] - (m["now_s"] - r["t_s"]) - self.start) / 3600
            for k in self.at:
                self.at[k].append((t, float("nan") if r[k] is None else r[k]))
            if t >= self.now - 1e-9:
                if due is not None and int(t / SLOT_H + 0.01) != int(due / SLOT_H + 0.01) and judge:
                    self._judge(due)                        # many readings at once after lost Wi-Fi: one line per 5 minutes
                self.now = due = t
        if due is not None and judge:
            self._judge(due)
        for k in self.at:
            if self.at[k] and self.at[k][0][0] < self.now - KEEP_H - 24:
                self.at[k] = [x for x in self.at[k] if x[0] >= self.now - KEEP_H]

    # ------------------------------------------------------------- readings as the model gets them
    def _skin_at(self, t):
        near = [v for a, v in self.at["skin"] if abs(a - t) <= CORRECT_H and v == v]
        return float(np.median(near)) if near else None

    def _correction(self, now):
        """How much warmer the thermometer was than the chest skin, while that comparison is recent enough."""
        for t, k, v, skin in sorted(self.typed, reverse=True):
            if k == "temp" and skin is not None and 0 <= now - t <= I.HOLD_H[3]:
                return v - skin
        return None

    def readings(self, now):
        """{vital: (times, values)} up to now. Skin temperature only once a thermometer has corrected it."""
        out = {k: [(t, v) for t, v in self.at[k] if t <= now] for k in ("hr", "rr", "spo2")}
        fix = self._correction(now)
        out["temp"] = [] if fix is None else [(t, v + fix) for t, v in self.at["skin"] if t <= now]
        for t, k, v, _ in self.typed:
            if t <= now:
                out[k] = out[k] + [(t, v)]
        return {k: tuple(np.array(a, float) for a in zip(*sorted(v, key=lambda x: x[0]))) if v else (np.zeros(0), np.zeros(0)) for k, v in out.items()}

    def fitted(self, k):
        return any(s in self.sensors for s in SOURCES[k])

    def _judge(self, now):
        at, bundle = self.readings(now), self.models if self.models is not None else icu.load()
        if bundle and "live" not in bundle:                    # a remade file has only the model for past patients
            bundle = None
        W = I.window(at, [now])
        have = {}
        for k, (v, h) in enumerate(zip(I.VITALS, I.HOLD_H)):       # the exact age decides what counts; the value is the one the model gets
            t, x = I._clean(at, k)
            w = W[0, k, :h + 1][np.isfinite(W[0, k, :h + 1])]
            if len(w) and np.any((now - t <= h + 1e-9) & (t <= now) & np.isfinite(x)):
                have[v] = float(w[0])
        name, first = model_for(have), min((t[np.isfinite(v)][0] for t, v in at.values() if np.isfinite(v).any()), default=now)
        risk, over, why, trouble = None, False, [], self._trouble(at, now)
        if name and bundle and now - first >= 1 - 1e-6:
            risk, over = self._risk(bundle["live"][name], at, now, first)
            call = over and (self.alert is None)
            if over:
                self.alert = {"model": self.alert["model"] if self.alert else name, "t": now if call else self.alert["t"]}
            elif self.alert and self._ended(bundle, at, now, first, set(have)):
                self.alert = None
        if self.alert and name and bundle and bundle["live"][name]["reasons"] and over:
            m = bundle["live"][name]
            fall = {v: float(icu.live_score(m, W)[0] - icu.live_score(m, I.without(W, [v]))[0]) for v in have if v not in m["gone"]}
            why = I.named(fall)
        status = "ALERT" if self.alert else LOST if name is None and now - first >= 1 else "warming up" if risk is None and bundle else "NO SIGNAL - the risk model isn't on this computer" if not bundle else "ok"
        self._record(now, have, status, risk, name, why, trouble, bundle)

    def _risk(self, m, at, now, first):
        """-> (risk on the log-odds scale, at the alert level?). The hours in a row are counted back from this reading."""
        s = m["setting"]
        back = [now - k for k in range(s["hours_in_a_row"])] + ([now - 3] if s["rising"] else [])
        z = icu.live_score(m, I.window(at, back))
        n = s["hours_in_a_row"]
        over = back[-1] >= first and bool((z[:n] >= s["threshold"]).all()) and (not s["rising"] or z[0] > z[-1])
        return float(z[0]), over

    def _ended(self, bundle, at, now, first, have):
        """An ALERT ends when the model that raised it says so. If its readings have run out, it stays for the quiet time."""
        m = bundle["live"][self.alert["model"]]
        if set(I.VITALS) - set(m["gone"]) <= have:
            return not self._risk(m, at, now, first)[1]
        return now - self.alert["t"] >= m["setting"]["quiet_h"]

    def _trouble(self, at, now):
        out = {v: why for v, why in I.problems(at, now).items() if v in ("hr", "rr") or why != "missing"}
        for v in ("hr", "rr", "spo2", "skin"):
            good = [t for t, x in self.at[v] if x == x and t <= now]
            if self.fitted(v) and (not good or now - good[-1] >= SILENT_H - 1e-6) and now >= SILENT_H:
                out["temp" if v == "skin" else v] = "silent"
        return out

    # ------------------------------------------------------------- what the page shows
    def _record(self, now, have, status, risk, name, why, trouble, bundle):
        latest = {k: next((x for t, x in reversed(self.at[k]) if x == x and now - t < SILENT_H), None) for k in self.at}
        f = {"hr": latest["hr"], "resp_rate": latest["rr"], "spo2": latest["spo2"] if latest["spo2"] is not None else have.get("spo2"), "t_core": have.get("temp"),
             "none": [PAGE[v] for v in ("hr", "rr", "spo2", "temp") if v not in have and (v == "temp" or not self.fitted(v))], "how": "not measured"}
        if f["t_core"] is not None and latest["skin"] is not None and self._correction(now) is not None:
            f["t_core"] = latest["skin"] + self._correction(now)
        wrong = {"frozen": "%s hasn't changed for hours, so the sensor may be stuck.", "impossible": "The last %s reading can't be right."}
        stuck = [wrong[w] % (SAY[v][0] if w == "frozen" else SAY[v][0].lower()) for v, w in trouble.items() if w in wrong]
        for v, w in trouble.items():
            if w in wrong:
                f[PAGE[v]] = None                           # never shown as a current reading
        lacks = [SAY[v][0] + " not measured" for v in ("spo2", "temp") if v not in have]
        odd = []
        for v, (n, d) in SAY.items():
            x, (lo, hi) = have.get(v), USUAL[PAGE[v]]
            if x is not None and not lo <= round(x, d) <= hi:
                odd.append((I._points(np.array([[have.get(q, u) for q, u in zip(I.VITALS, I.USUAL)]]))[0][I.VITALS.index(v)], "%s %.*f%s, %s usual" % (n, d, x * 1.8 + 32 if v == "temp" else x, {"spo2": "%", "temp": " °F"}.get(v, ""), "above" if x > hi else "below")))
        first = max(odd)[1] if odd else "Readings in the usual range"
        said = {"hr": "heart rate", "rr": "breathing", "spo2": "oxygen", "temp": "temperature"}
        text = first + "."
        if status == "ALERT":
            text += " The readings that raised the risk most: %s." % " and ".join(said[v] for v in why) if why else ""
        rec = {"t": round(now, 4), "risk": None if risk is None else icu.sigmoid(risk), "status": status, "changed": " ".join([text] + [x + "." for x in lacks]), "short": first,
               "lacks": lacks, "stuck": " ".join(stuck), "check": None, "f": f, "sqi": {"pulse": float(latest["hr"] is not None), "breath": float(latest["rr"] is not None), "temp": float(latest["skin"] is not None)},
               "z": {}, "normal": USUAL, "cusum": None, "why": None, "prog": None, "model": name, "skin": latest["skin"], "trouble": trouble,
               "level": icu.sigmoid(bundle["live"][name]["setting"]["threshold"]) if name and bundle else None}
        self._add(rec)
        self.fresh.append(rec)

    def _add(self, rec):
        last, now, status = self.records[-1] if self.records else None, rec["t"], rec["status"]
        if last and int(last["t"] / SLOT_H + 0.01) == int(now / SLOT_H + 0.01):
            if last["status"] == "ALERT" and status != "ALERT":
                rec["status"] = "ALERT"
            self.records[-1] = rec
        else:
            self.records.append(rec)
        self.records = [r for r in self.records if r["t"] >= now - KEEP_H]

    def ages(self):
        """Minutes since each connected sensor's last good reading."""
        out = {}
        for g, ks in (("pulse", ("hr",)), ("breath", ("rr",)), ("temp", ("skin",))):
            if any(self.fitted(k) for k in ks):
                good = [t for k in ks for t, x in self.at[k] if x == x]
                out[g] = round((self.now - max(good)) * 60) if good else None
        return out

    def page(self):
        """The same shape as the other beds."""
        with self.lock:
            if not self.records:
                return None
            r, age = self.records[-1], max(0.0, self.clock() - self.rx)
            since = r["t"]
            for x in reversed(self.records):
                if x["status"].split(" ")[0] != r["status"].split(" ")[0]:
                    break
                since = x["t"]
            fix = self._correction(self.now)
            typed = [{"vital": k, "value": v, "minutes_ago": round((self.now - t) * 60)} for t, k, v, _ in self.typed if self.now - t <= I.HOLD_H[I.VITALS.index(k)]]
            info = {"live": True, "usual": True, "simulated": self.simulated, "onset_hours": None, "age": None, "sex": None, "skin_tone": None, "bmi": None, "source": None, "conditions": [], "medications": [],
                    "news2": [], "qsofa": [], "sirs": [], "observations": [], "copd": False, "started_at": self.start, "updated_at": self.rx, "last_good": self.ages(), "status_hours": r["t"] - since,
                    "sensors": self.sensors, "seconds_since_update": age, "stale": age > SILENT_H * 3600, "model": r["model"], "label": icu.LABEL, "typed": typed,
                    "skin": None if r["skin"] is None else round(r["skin"], 1), "skin_corrected": fix is not None}
            level = r["level"] or next((x["level"] for x in reversed(self.records) if x["level"]), 0.02)
            return {"records": list(self.records), "info": info, "policy": {"threshold": level, "sustain": 1, "refractory": 96, "max_spread": None}}
