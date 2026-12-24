"""Behind the research pages: background runs, saved experiments, the notebook, the log, system readings and reports.
Saved files hold simulated results and your own notes. They go to $PRODROME_LAB, or ~/prodrome-lab, never into the project."""
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
from collections import OrderedDict
from pathlib import Path

import numpy as np

from .. import server as app
from ..config import EPOCHS_PER_HOUR
from ..model import n_params
from . import datacheck, engine as E, experiments as X

CONTENT = json.loads((Path(__file__).parent / "content.json").read_text(encoding="utf-8"))
_lock = threading.RLock()
_work = threading.Lock()                                    # one heavy run at a time
_jobs, _kept = OrderedDict(), OrderedDict()


class Problem(ValueError):
    """Something the user can fix; the message is shown to them."""


class Stopped(Exception):
    pass


def folder():
    d = Path(os.environ.get("PRODROME_LAB") or Path.home() / "prodrome-lab")
    (d / "experiments").mkdir(parents=True, exist_ok=True)
    return d


def _write(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(app._clean(data), indent=1), encoding="utf-8")
    os.replace(str(tmp), str(path))


def log(what, detail="", level="info"):
    with _lock:
        with open(str(folder() / "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.time(), "what": what, "detail": str(detail)[:300], "level": level}) + "\n")


def read_log(n=100):
    p = folder() / "log.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out[::-1]


# ------------------------------------------------------------------ versions and settings of a run
def versions():
    import torch
    from ..gateway import model_id
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(app.ROOT), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout.decode().strip()
        changed = bool(subprocess.run(["git", "status", "--porcelain", "-uno"], cwd=str(app.ROOT), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout.strip())
    except (OSError, subprocess.SubprocessError):
        commit, changed = "", False
    return {"model": model_id(str(app.RESULTS)), "commit": commit or None, "uncommitted_changes": changed, "python": platform.python_version(), "numpy": np.__version__,
            "torch": torch.__version__, "data": "simulated patients (simulate.py)"}


def _pick(v, allowed, default):
    return v if v in allowed else default


def _list(v, allowed):
    return [k for k in allowed if isinstance(v, list) and k in v]


def clean_config(b, kind="compare"):
    n = lambda k, lo, hi, d: app._num(b, k, lo, hi, d)
    try:
        interval, horizon = int(b.get("interval") or 15), int(b.get("horizon") or 6)
    except (TypeError, ValueError):
        raise Problem("The interval and the horizon must be numbers.")
    f = b.get("faults") if isinstance(b.get("faults"), dict) else {}
    seed = int(n("seed", 0, 1e6, 7100))
    if seed in E.USED_SEEDS:
        raise Problem("Patient group %d was used for %s, so it can't be used as a test. Choose another number." % (seed, E.USED_SEEDS[seed]))
    return {"patients": int(n("patients", 20, 200, {"fairness": 120, "stress": 40}.get(kind, 60))), "hours": int(n("hours", 24, 72, 48)), "seed": seed,
            "interval": _pick(interval, (5, 15, 30), 15), "horizon": _pick(horizon, (2, 4, 6, 8, 12), 6), "kit": app._flag(b, "kit") if "kit" in b else True,
            "faults": {k: app._num(f, k, 0, 1, 0) for k in E.FAULTS if app._num(f, k, 0, 1, 0) > 0}, "dark_skin": n("dark_skin", 0, 1, .25),
            "variability": n("variability", .3, 3, 1), "age_mean": n("age_mean", 25, 85, 62), "sepsis_rate": n("sepsis_rate", .1, .9, .4), "boot": int(n("boot", 50, 1000, 300)),
            "models": _list(b.get("models"), X.MODELS) or ["prodrome", "news2"], "ablations": _list(b.get("ablations"), X.ABLATIONS), "stress": _list(b.get("stress"), E.FAULTS)}


def scenario(b):
    """The simulation page's form -> simulator settings."""
    hours = int(app._num(b, "hours", 16, 72, 36))
    ov = app.overrides_from(b, hours)
    kind = b.get("trajectory")
    if kind in ("rapid", "gradual", "subtle", "recovery", "intermittent"):
        ov["septic"] = True
        ov.setdefault("onset_hour", app._num(b, "onset_hour", 8, hours - 1, min(20, hours - 4)))
        if kind in ("rapid", "gradual"):
            ov["lead_h"] = 2.5 if kind == "rapid" else 12
        elif kind == "subtle":
            ov["severity"] = .5
        else:
            ov["course"] = kind
    elif kind in ("stable", "other"):
        ov["septic"] = False
        ov.pop("onset_hour", None)
        if kind == "other":
            ov["other_hour"] = app._num(b, "onset_hour", 8, hours - 1, min(20, hours - 4))
    f = b.get("faults") if isinstance(b.get("faults"), dict) else {}
    return hours, int(app._num(b, "seed", 0, 1e6, 7)), ov, {k: app._num(f, k, 0, 1, 0) for k in E.FAULTS if app._num(f, k, 0, 1, 0) > 0}


# ------------------------------------------------------------------ one simulated patient
def _patient(b):
    hours, seed, ov, faults = scenario(b)
    key = json.dumps([hours, seed, ov, faults], sort_keys=True)
    with _lock:
        if key not in _kept:
            st = app._load()
            _kept[key] = E.run_patient(st["ens"], st["policy"], hours, seed, ov, faults)
            while len(_kept) > 6:
                _kept.popitem(last=False)
        _kept.move_to_end(key)
        return _kept[key]


def simulate(b):
    recs, info, kept = _patient(b)
    st = app._load()
    mem = E.member_risks(st["ens"], kept["xs"])
    pad = [None] * (len(recs) - mem.shape[1])
    return {"records": app.slim_records(recs), "info": app.clinical(dict(info)), "policy": st["results"]["policy"], "members": [pad + m.tolist() for m in mem],
            "familiarity": pad + E.familiarity(kept["xs"]).tolist()}


def investigate(b):
    recs, _, kept = _patient(b)
    st = app._load()
    return E.investigate(st["ens"], st["policy"], kept, recs, app._num(b, "t", 0, 72, 24))


# ------------------------------------------------------------------ command center
def command(b):
    """Every bed at one moment, with its last 12 hours of risk and what needs attention."""
    at, seed = app._num(b, "at", 1, 30, 25.8334), int(app._num(b, "seed", 0, 1e6, 11))
    beds = []
    for w in app.ward({"seed": seed, "at": at})["beds"]:
        beds.append(_bed(w["bed"], app.simulate(w["params"]), at, dict(params=w["params"], age=w["age"], conditions=w["conditions"], live=False)))
    live = app.live()
    if live["info"]:
        j = _bed("Live bed", live, live["records"][-1]["t"], dict(params=None, age=None, conditions=[], live=True))
        j["stale"], j["updated_at"] = live["info"]["stale"], live["info"]["updated_at"]
        beds.append(j)
    return {"beds": beds, "at": at, "threshold": app._load()["policy"].threshold}


def _bed(name, run, at, more):
    recs = [r for r in run["records"] if r["t"] <= at + 1e-6]
    cur, ago = recs[-1], recs[max(0, len(recs) - 1 - 2 * EPOCHS_PER_HOUR)]
    ev, last = [], None
    for r in recs:
        k = r["status"].split(" ")[0]
        if k in ("ALERT", "REVIEW", "NO") and k != last:
            ev.append({"t": r["t"], "what": {"NO": "NO SIGNAL"}.get(k, k), "bed": name})
        last = k
    out = [f for f in app.VITALS if cur["normal"] and cur["normal"].get(f) and cur["f"].get(f) is not None and not cur["normal"][f][0] <= cur["f"][f] <= cur["normal"][f][1]]
    window = recs[-12:]
    missing = [f for f in app.VITALS if cur["f"].get(f) is None and f not in (cur["f"].get("none") or [])]
    status = "CHECK SENSOR" if cur["status"] == "ok" and missing else cur["status"]           # never plain OK with a reading missing, as on the ward
    return dict(more, bed=name, t=cur["t"], status=status, risk=cur["risk"], spread=cur["spread"], short=cur["short"], rising=(cur["risk"] or 0) - (ago["risk"] or 0),
                vitals={f: cur["f"].get(f) for f in app.VITALS}, normal=cur["normal"], outside=out, sqi=cur["sqi"], alerts=sum(e["what"] == "ALERT" for e in ev),
                reviews=sum(e["what"] == "REVIEW" for e in ev), missing=missing,
                available={f: float(np.mean([r["f"].get(f) is not None for r in window])) for f in app.VITALS}, events=ev[-12:], hours=cur["t"],
                risk_line=[[r["t"], r["risk"]] for r in recs if r["t"] >= at - 12 and r["risk"] is not None][::3],
                vital_line={f: [[r["t"], r["f"].get(f)] for r in recs if r["t"] >= at - 12][::6] for f in app.VITALS})


# ------------------------------------------------------------------ background runs
KINDS = {"compare": "Experiment", "fairness": "Fairness check", "stress": "Sensor stress test", "montecarlo": "Repeated runs", "drift": "Drift check", "benchmark": "Speed test",
         "reproduce": "Reproduction"}


def run(b):
    kind = b.get("kind")
    if kind not in KINDS:
        raise Problem("Unknown kind of run.")
    cfg, old = None, None
    if kind == "reproduce":
        old = load(b.get("id"))
        if old["kind"] not in ("compare", "fairness", "stress", "drift", "montecarlo"):
            raise Problem("This run can't be reproduced.")
        cfg = old["config"]
    elif kind != "benchmark":
        cfg = clean_config(b.get("config") or {}, kind)
        if kind == "montecarlo":
            cfg["scenario"] = {k: v for k, v in (b.get("scenario") or {}).items() if k in SCENARIO_KEYS}
    with _lock:
        if sum(j["state"] in ("waiting", "running") for j in _jobs.values()) >= 4:
            raise Problem("Four runs are already waiting. Let one finish first.")
        j = {"id": secrets.token_hex(4), "kind": kind, "name": str(b.get("name") or KINDS[kind])[:80], "state": "waiting", "part": 0.0, "message": "Waiting", "started": time.time(), "stop": False}
        _jobs[j["id"]] = j
        while len(_jobs) > 30:
            _jobs.popitem(last=False)
    words = {k: str(b.get(k) or "")[:600] for k in ("question", "hypothesis")}
    threading.Thread(target=_do, args=(j, cfg, words, old), daemon=True).start()
    return public(j)


SCENARIO_KEYS = ("age", "sex", "skin_tone", "trajectory", "scenario", "severity", "onset_hour", "hours", "source", "hypothermic", "resting_hr", "copd", "diabetes", "immunosuppressed",
                 "recent_surgery", "beta_blocker", "antipyretic", "steroids")


def _compute(kind, cfg, tick):
    st = app._load()
    ens, pol = st["ens"], st["policy"]
    if kind == "benchmark":
        return X.benchmark(ens, Path(app.RESULTS), tick)
    if kind == "montecarlo":
        hours, _, ov, _ = scenario(cfg["scenario"])
        return X.monte_carlo(ens, pol, dict(cfg, hours=hours), ov, tick)
    return {"compare": X.compare, "fairness": X.fairness, "stress": X.stress, "drift": X.drift}[kind](ens, pol, cfg, tick)


def _do(j, cfg, words, old):
    def tick(part, message):
        if j["stop"]:
            raise Stopped()
        j.update(part=round(float(part), 3), message=message)
    try:
        with _work:
            tick(0, "Starting")
            j.update(state="running", started=time.time())
            log(KINDS[j["kind"]] + " started", j["name"])
            res = _compute(old["kind"] if old else j["kind"], cfg, tick)
        took = time.time() - j["started"]
        if old:
            far = difference(old["results"], app._clean(res))
            with _lock:
                old = load(old["id"])
                old.setdefault("reproduced", []).append({"at": time.time(), "largest_difference": far, "same": far is not None and far < 1e-3, "versions": versions()})
                _write(_path(old["id"]), old)
            j["result"] = old["id"]
        else:
            e = dict(words, id=j["id"], kind=j["kind"], name=j["name"], created=time.time(), seconds=took, config=cfg, versions=versions(), results=res, notes="", history=[])
            _write(_path(j["id"]), e)
            j["result"] = j["id"]
        j.update(state="done", part=1.0, message="Done")
        log(KINDS[j["kind"]] + " finished", "%s, %.0f s" % (j["name"], took))
    except Stopped:
        j.update(state="stopped", message="Stopped")
        log(KINDS[j["kind"]] + " stopped", j["name"])
    except ValueError as e:
        j.update(state="failed", message=str(e))
        log(KINDS[j["kind"]] + " failed", e, "error")
    except Exception as e:
        traceback.print_exc()
        j.update(state="failed", message="Something went wrong; see the terminal running Prodrome.")
        log(KINDS[j["kind"]] + " failed", repr(e), "error")


def difference(a, b):
    """Largest difference between any two matching numbers, or None if the results have a different shape."""
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            return None
        d = [difference(a[k], b[k]) for k in a]
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return None
        d = [difference(x, y) for x, y in zip(a, b)]
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b))
    else:
        return 0.0 if a == b else None
    return None if None in d else max(d or [0.0])


def public(j):
    return {k: v for k, v in j.items() if k != "stop"}


def jobs(_b=None):
    with _lock:
        return {"jobs": [public(j) for j in reversed(_jobs.values())]}


def stop(b):
    j = _jobs.get(str(b.get("id")))
    if not j:
        raise Problem("No such run.")
    j["stop"] = True
    return public(j)


# ------------------------------------------------------------------ saved experiments
def _path(i):
    if not re.match(r"^[0-9a-f]{8}$", str(i or "")):
        raise Problem("No such experiment.")
    return folder() / "experiments" / (str(i) + ".json")


def load(i):
    p = _path(i)
    if not p.exists():
        raise Problem("No such experiment.")
    return json.loads(p.read_text(encoding="utf-8"))


def listing(_b=None):
    out = []
    for p in (folder() / "experiments").glob("*.json"):
        try:
            e = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        m = e["results"].get("models") if e["kind"] == "compare" else None
        out.append({"id": e["id"], "kind": e["kind"], "name": e["name"], "created": e["created"], "seconds": e.get("seconds"), "question": e.get("question"), "config": e["config"],
                    "auroc": m["prodrome"]["metrics"]["auroc"] if m else None, "model": e["versions"]["model"], "reproduced": (e.get("reproduced") or [None])[-1]})
    return {"experiments": sorted(out, key=lambda e: -e["created"]), "folder": str(folder())}


def edit(b):
    """Only the words can be changed. Results and settings can't, and each change is kept in the history."""
    with _lock:
        e = load(b.get("id"))
        for k, n in (("name", 80), ("question", 600), ("hypothesis", 600), ("notes", 4000)):
            if k in b and str(b[k])[:n] != e.get(k):
                e.setdefault("history", []).append({"at": time.time(), "field": k, "before": e.get(k)})
                e[k] = str(b[k])[:n]
        _write(_path(e["id"]), e)
    return e


def delete(b):
    with _lock:
        e = load(b.get("id"))
        _path(e["id"]).unlink()
    log("Experiment deleted", e["name"])
    return {"ok": True}


def delete_all(b):
    if b.get("confirm") != "delete":
        raise Problem("Type delete to confirm.")
    with _lock:
        n = 0
        for p in list((folder() / "experiments").glob("*.json")) + [folder() / "notebook.json", folder() / "log.jsonl"]:
            if p.exists():
                p.unlink()
                n += 1
    return {"deleted": n}


# ------------------------------------------------------------------ notebook
NOTE = ("title", "question", "hypothesis", "experiment", "observations", "unexpected", "negative", "challenges", "lessons", "next")


def notes(_b=None):
    p = folder() / "notebook.json"
    return {"entries": json.loads(p.read_text(encoding="utf-8")) if p.exists() else []}


def note(b):
    with _lock:
        all_ = notes()["entries"]
        old = next((n for n in all_ if n["id"] == b.get("id")), None)
        n = old or {"id": secrets.token_hex(4), "created": time.time()}
        n.update({k: str(b.get(k) or "")[:3000] for k in NOTE}, changed=time.time())
        if not any(n[k].strip() for k in NOTE):
            raise Problem("Write something first.")
        if old is None:
            all_.insert(0, n)
        _write(folder() / "notebook.json", all_)
    return n


def note_delete(b):
    with _lock:
        _write(folder() / "notebook.json", [n for n in notes()["entries"] if n["id"] != b.get("id")])
    return {"ok": True}


# ------------------------------------------------------------------ this computer and the sensors
SENSORS = [{"key": "t_core", "name": "TMP117", "part": "SparkFun SEN-15805", "reads": "Skin temperature", "address": "0x48"},
           {"key": "imu", "name": "LIS3DH", "part": "Adafruit LIS3DH", "reads": "Movement", "address": "0x18"},
           {"key": "camera", "name": "Camera", "part": "USB webcam", "reads": "Heart rate, breathing and movement", "address": "USB"},
           {"key": "ppg", "name": "MAX30101", "part": "SparkFun SEN-15219", "reads": "Pulse and oxygen", "address": "0x55"}]


def system(_b=None):
    st = app.status()
    d = shutil.disk_usage(str(folder()))
    out = {"machine": platform.machine(), "system": platform.system() + " " + platform.release(), "cores": os.cpu_count(), "is_jetson": Path("/etc/nv_tegra_release").exists(),
           "cpu": None, "memory_used": None, "memory_total": None, "process_mb": None, "temperature": None, "power_mw": None, "disk_free_gb": d.free / 1e9, "disk_total_gb": d.total / 1e9,
           "app": st, "versions": versions(), "lab_folder": str(folder()), "events": read_log(40), "jobs": jobs()["jobs"][:5]}
    try:
        import psutil
        m = psutil.virtual_memory()
        out.update(cpu=psutil.cpu_percent(.2), memory_used=(m.total - m.available) / 1e9, memory_total=m.total / 1e9, process_mb=psutil.Process().memory_info().rss / 1e6)
    except ImportError:
        try:                                                # the Jetson, without extra packages
            m = dict((k.strip(), float(v.split()[0]) / 1e6) for k, v in (r.split(":") for r in open("/proc/meminfo")))
            out.update(memory_total=m["MemTotal"], memory_used=m["MemTotal"] - m["MemAvailable"], cpu=min(100.0, 100 * os.getloadavg()[0] / os.cpu_count()))
        except (OSError, KeyError, ValueError):
            pass
    zones = []
    for z in Path("/sys/class/thermal").glob("thermal_zone*/temp") if sys.platform.startswith("linux") else []:
        try:
            zones.append(int(z.read_text()) / 1000.0)
        except (OSError, ValueError):
            pass
    if zones:
        out["temperature"] = max(zones)
    live = app.live()
    on, rec = st["sensors"], live["records"][-1] if live["records"] else None
    out["sensors"] = [dict(s, state="no live bed" if not live["info"] else "connected" if s["key"] in (on or []) else "not fitted") for s in SENSORS]
    out["live"] = {"on": st["live"], "age_s": st["live_age_s"], "simulated": bool(live["info"] and live["info"]["simulated"]), "quality": rec and rec["sqi"], "last_good": live["info"] and live["info"]["last_good"]}
    return out


def overview(_b=None):
    st = app._load()
    R, ens = st["results"], st["ens"]
    return {"content": CONTENT, "models": X.MODELS, "ablations": X.ABLATIONS, "faults": E.FAULTS, "metrics": X.METRICS, "kinds": KINDS, "used_seeds": E.USED_SEEDS, "versions": versions(),
            "network": {"members": len(ens.members), "parameters": [n_params(m) for m in ens.members], "inputs": E.GROUPS, "labels": app.LABEL, "calibration": [ens.a, ens.b],
                        "conformal": ens.q, "support": ens.group_support}, "policy": R["policy"], "saved": {"site_a": R["test_siteA"], "site_b": R["external_siteB"], "ablations": R["ablations_AUROC"],
                        "edge": R["edge"], "config": R["config"]}, "datasets_here": app.records.available()}


def check(b):
    try:
        cols, rows = datacheck.read_table(str(b.get("text") or ""), "json" if b.get("format") == "json" else "csv")
        return datacheck.check(cols, rows, b.get("mapping") if isinstance(b.get("mapping"), dict) else None, b.get("time_unit") or "hours")
    except ValueError as e:
        raise Problem(str(e))


# ------------------------------------------------------------------ reports (Markdown)
def _ci(v, pct=False):
    if not v or v[0] is None:
        return "not enough data"
    f = (lambda x: "%.0f%%" % (100 * x)) if pct else (lambda x: "%.3f" % x)
    return f(v[0]) + (" (%s to %s)" % (f(v[1]), f(v[2])) if v[1] is not None else "")


def _rows(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in r) + " |" for r in rows] + [""]


def _p(v, d=2):
    return "not measured" if v is None else ("%." + str(d) + "f") % v


METRIC = {"auroc": "AUROC", "auprc": "AUPRC", "fpr": "false-positive rate", "fnr": "false-negative rate", "ece": "calibration error", "review_share": "time on REVIEW", "coverage": "share of time sure",
          "pulse_seen": "usable pulse readings"}


def experiment_report(e):
    r = e["results"]
    L = ["# " + e["name"], "", "**Simulated patients only. These results say nothing about real patients.**", ""]
    for k in ("question", "hypothesis", "notes"):
        if e.get(k):
            L += ["**%s:** %s" % (k.capitalize(), e[k]), ""]
    if e["kind"] == "compare":
        n = r["counts"]
        L += ["%d patients, %d with sepsis, %d scored moments. Brackets are 95%% intervals from redrawing whole patients." % (n["patients"], n["septic"], n["windows"]), "", "## Models", ""]
        for title, g in (("", r["models"]), ("## With one ingredient removed\n\nThe networks were not trained again, so this shows what they rely on, not how a new model would do.\n", r["ablations"])):
            if g:
                L += ([title] if title else []) + _rows(["Method", "AUROC", "AUPRC", "Sensitivity", "Specificity", "Prodrome's AUROC minus this"], [
                    [m["label"]] + [_ci(m["metrics"][k]) for k in ("auroc", "auprc", "sensitivity", "specificity")] + [_ci(m.get("vs_prodrome")) if m.get("vs_prodrome") else ""] for m in g.values()])
        a = r["alerts"]["with_review"]
        L += ["## Alerts", "", "Prodrome's own alert rules: %s of sepsis patients caught, %s false alarms and %s REVIEWs per patient per day." % (
            "none" if a["patients_detected"] is None else "%.0f%%" % (100 * a["patients_detected"]), _p(a["false_alarms_per_patient_day"]), _p(a["reviews_per_patient_day"])), ""]
    elif e["kind"] == "fairness":
        L += ["%d comparisons were made, so about %.0f would look clear by luck alone." % (r["comparisons"], .05 * r["comparisons"]), "", "## Groups", ""] + _rows(
            ["Group", "Patients", "With sepsis", "AUROC", "Sensitivity", "Specificity", "Prodrome was sure"],
            [[g["kind"] + ": " + g["group"], g["patients"], g["septic"]] + [_ci(g["metrics"][k]) if g.get("metrics") else "" for k in ("auroc", "sensitivity", "specificity", "coverage")] for g in r["rows"]])
        L += ["## Gaps flagged", ""] + (["- %s, %s, %s: %s against everyone else, %d patients" % (f["kind"], f["group"], METRIC.get(f["metric"], f["metric"]), _ci(f["gap"]), f["patients"]) for f in r["flags"]] or ["None were clear. That doesn't show the system is fair."]) + [
            "", "## Trying to close gaps", ""] + _rows(["Method", "Sensitivity gap", "Specificity gap", "Sensitivity", "Specificity"], [[i["label"]] + ["%.2f" % i[k] for k in ("gap_sensitivity", "gap_specificity", "sensitivity", "specificity")] for i in r["interventions"]])
    elif e["kind"] == "stress":
        for f, rows in r["faults"].items():
            L += ["## " + r["names"][f], ""] + _rows(["Level", "AUROC", "Caught", "False alarms per day", "REVIEWs per day", "Not sure"],
                                                    [["%.0f%%" % (100 * q["level"]), _ci(q["auroc"]), _p(q["patients_detected"]), _p(q["false_alarms_per_patient_day"]), _p(q["reviews_per_patient_day"]), _p(q["unsure"])] for q in rows])
    elif e["kind"] == "drift":
        L += [r["advice"], ""] + _rows(["Input", "PSI", "Change", "Missing before", "Missing now"], [[q["name"], _p(q["psi"]), q["severity"] or "unknown", _p(q["missing_before"]), _p(q["missing_now"])] for q in r["rows"]])
    elif e["kind"] == "benchmark":
        L += _rows(["Version", "Time for one answer (ms)", "Size (MB)", "Average change in risk"], [[q["name"], _p(q.get("ms"), 1), _p(q.get("size_mb")), _p(q.get("difference"), 4)] for q in r["rows"]])
    else:
        a = r["alerts"]
        L += ["%d simulated versions of one scenario. An ALERT came in %.0f%% of them." % (r["patients"], 100 * r["any_alert"]), ""]
    L += ["## How to repeat it", "", "Settings and versions:", "", "```", json.dumps({"kind": e["kind"], "config": e["config"], "versions": e["versions"]}, indent=1), "```", ""]
    for q in e.get("reproduced") or []:
        L.append("Run again on %s: %s." % (time.strftime("%d %B %Y", time.localtime(q["at"])), "same result" if q["same"] else "the results differ"))
    return "\n".join(L)


def model_card():
    st = app._load()
    R, P = st["results"], st["results"]["test_siteA"]["Prodrome"]
    v = versions()
    return "\n".join(["# Model card: Prodrome", "", "**Research prototype. Not a medical device.**", "", "- **What it is:** %d small transformers (%s parameters each) whose answers are averaged." % (len(st["ens"].members), format(n_params(st["ens"].members[0]), ",")),
        "- **What it estimates:** the chance that sepsis starts within 6 hours.", "- **Trained on:** %d simulated patients. No real patients." % R["config"]["patients"], "- **Model fingerprint:** `%s`" % v["model"], "- **Code version:** `%s`" % v["commit"], "",
        "## Results on simulated patients", ""] + _rows(["", "Prodrome", "NEWS2"], [[n, _p(P[k]), _p(R["test_siteA"]["NEWS2"][k])] for n, k in (("AUROC", "AUROC"), ("Sepsis patients caught (share)", "patients_detected"),
        ("False alarms per patient per day", "false_alarms_per_patient_day"), ("REVIEWs per patient per day", "reviews_per_patient_day"))]) + ["## Limits", ""] + ["- " + t for t in CONTENT["limits"]] + ["", "## Not for", "", "- Diagnosis, treatment decisions or medicines.", "- Any decision about a real person.", ""])


def safety_report():
    S = CONTENT["safety"]
    L = ["# Safety report", "", "**Research prototype. Not a medical device. A person always decides.**", ""]
    for s in S:
        L += ["## " + s["title"], ""] + _rows(["Measure", "State", "How"], [[i["what"], i["state"], i["how"]] for i in s["items"]])
    return "\n".join(L + ["## Known ways it can fail", ""] + ["- " + t for t in CONTENT["failures"]] + ["", "## Still to prove", ""] + ["- " + t for t in CONTENT["to_validate"]] + [""])


def hardware_report():
    s = system()
    b = next((e for e in listing()["experiments"] if e["kind"] == "benchmark"), None)
    L = ["# Hardware report", "", "This computer: %s, %s, %d cores.%s" % (s["system"], s["machine"], s["cores"], "" if s["is_jetson"] else " **It isn't the Jetson.**"), "", "## Sensors", ""] + _rows(
        ["Sensor", "Reads", "Address", "State"], [[q["name"], q["reads"], q["address"], q["state"]] for q in s["sensors"]])
    if s["live"]["simulated"]:
        L += ["The live bed is a simulation, so these are not real sensor readings.", ""]
    return "\n".join(L) + ("\n" + experiment_report(load(b["id"])).replace("# ", "## ", 1) if b else "\nNo speed test has been run yet.\n")


def innovation_report():
    N = CONTENT["novelty"]
    ref = {r["id"]: r for r in CONTENT["references"]}
    L = ["# What is new, and what isn't", "", N["summary"], "", "**Why it matters:** " + N["need"], "", "**Research question:** " + N["question"], "", "**Hypothesis:** " + N["hypothesis"], "", "## Compared with other work", ""] + _rows(
        ["Ability", "Existing work", "Prodrome", "Is it new?"], [[m["what"], m["others"] + " " + " ".join("[%s]" % ref[i]["short"] for i in m["refs"]), m["prodrome"], m["new"]] for m in N["matrix"]])
    L += ["## Methods", ""]
    for m in CONTENT["methods"]:
        L += ["### " + m["name"], ""] + ["- **%s:** %s" % (k, m[f]) for k, f in (("What it does", "does"), ("Why we chose it", "why"), ("How it works", "how"), ("Uses", "uses"), ("Gives", "gives"), ("Why SI is needed", "need"), ("Alternatives", "alternatives"), ("How we check it", "checked"), ("Limits", "limits"))] + [""]
    return "\n".join(L + ["## References", ""] + ["- %s. %s https://doi.org/%s" % (r["short"], r["title"], r["doi"]) for r in CONTENT["references"]] + [""])


def dataset_report():
    here = app.records.available()
    return "\n".join(["# Datasets", "", "No real patient data is saved in the project or sent anywhere.", ""] + _rows(["Dataset", "What it holds", "Patients", "Licence", "Used for", "Limits"], [
        [d["name"], d["holds"], d["patients"], d["licence"], d["used"], d["limits"]] for d in CONTENT["datasets"]]) + ["On this computer: " + (", ".join(k for k, v in here.items() if v) or "none") + "."])


def notebook_report():
    names = {"question": "Question", "hypothesis": "Hypothesis", "experiment": "Experiment", "observations": "What happened", "unexpected": "Unexpected", "negative": "What didn't work", "challenges": "Difficulties", "lessons": "Lessons", "next": "Next"}
    L = ["# Research notebook", ""]
    for n in notes()["entries"]:
        L += ["## " + (n["title"] or "Untitled"), "", time.strftime("%d %B %Y, %H:%M", time.localtime(n["created"])), ""] + [x for k, t in names.items() if n.get(k) for x in ("**%s:** %s" % (t, n[k]), "")]
    return "\n".join(L)


def _file(path, missing):
    p = Path(app.ROOT) / path
    return p.read_text(encoding="utf-8") if p.exists() else missing


REPORTS = {"model_card": ("Model card", model_card), "safety": ("Safety report", safety_report), "innovation": ("What is new, methods and references", innovation_report), "hardware": ("Hardware report", hardware_report),
           "datasets": ("Dataset report", dataset_report), "notebook": ("Research notebook", notebook_report),
           "real": ("Real-patient validation (simple model)", lambda: _file("results_real_validation/report.md", "The report isn't in this copy of the project.")),
           "fairness_saved": ("Saved fairness audit", lambda: _file("results/fairness.md", "No saved audit.")), "bidmc": ("Pulse and breathing check on real recordings", lambda: _file("results_bidmc/report.md", "No saved report."))}


def report(b):
    if b.get("id"):
        e = load(b["id"])
        return {"title": e["name"], "markdown": experiment_report(e)}
    if b.get("kind") not in REPORTS:
        raise Problem("Unknown report.")
    name, f = REPORTS[b["kind"]]
    return {"title": name, "markdown": f()}


ROUTES = {"get overview": overview, "get jobs": jobs, "get experiments": listing, "get experiment": lambda b: load(b.get("id")), "get system": system, "get notes": notes, "get log": lambda b: {"events": read_log(300)},
          "get report": report, "get reports": lambda b: {"reports": [{"kind": k, "name": n} for k, (n, _) in REPORTS.items()]},
          "post run": run, "post stop": stop, "post edit": edit, "post delete": delete, "post delete_all": delete_all, "post note": note, "post note_delete": note_delete,
          "post simulate": simulate, "post investigate": investigate, "post command": command, "post check": check}


def handle(name, body):
    if name not in ROUTES:
        raise Problem("There is no such request.")
    return ROUTES[name](body)
