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

from .. import access, server as app, vault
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
    tmp.write_text(vault.seal(json.dumps(app._clean(data), indent=1)), encoding="utf-8")
    os.replace(str(tmp), str(path))


def _read(path):
    return json.loads(vault.unseal(path.read_text(encoding="utf-8")))


def seal_old():
    """Encrypt files that were saved before encryption was turned on."""
    with _lock:
        d = folder()
        for p in list((d / "experiments").glob("*.json")) + [d / "notebook.json", d / "retention.json"]:
            if p.exists() and not vault.sealed(p.read_text(encoding="utf-8")):
                _write(p, _read(p))
        with access._lock:
            for p in (d / "log.jsonl", d / "access.jsonl"):
                if p.exists():
                    lines = p.read_text(encoding="utf-8").splitlines()
                    if any(x.strip() and not vault.sealed(x) for x in lines):
                        tmp = p.with_suffix(".tmp")
                        tmp.write_text("".join((x if vault.sealed(x) else vault.seal(x)) + "\n" for x in lines if x.strip()), encoding="utf-8")
                        os.replace(str(tmp), str(p))


def log(what, detail="", level="info"):
    with _lock:
        with open(str(folder() / "log.jsonl"), "a", encoding="utf-8") as f:
            f.write(vault.seal(json.dumps({"at": time.time(), "what": what, "detail": str(detail)[:300], "level": level})) + "\n")


def read_log(n=100):
    p = folder() / "log.jsonl"
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-n:]:
        try:
            out.append(json.loads(vault.unseal(line)))
        except vault.Locked:
            raise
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
            "torch": torch.__version__, "data": "practice patients, made by computer (simulate.py)"}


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
    return {"patients": int(n("patients", 20, 200, {"fairness": 120, "stress": 40, "retrain": 80}.get(kind, 60))), "hours": int(n("hours", 24, 72, 48)), "seed": seed,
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
    again = app._num(b, "reset_hour", 1, hours - 2, 0) if b.get("reset_hour") not in (None, "", 0) else None
    key = json.dumps([hours, seed, ov, faults, again], sort_keys=True)
    with _lock:
        if key not in _kept:
            st = app._load()
            _kept[key] = E.run_patient(st["ens"], st["policy"], hours, seed, ov, faults, again)
            while len(_kept) > 6:
                _kept.popitem(last=False)
        _kept.move_to_end(key)
        return _kept[key]


def simulate(b):
    recs, info, kept = _patient(b)
    st = app._load()
    mem, at = E.member_risks(st["ens"], kept["xs"]), {round(float(t), 4): i for i, t in enumerate(kept["t"])}
    line = lambda v: [float(v[at[round(r["t_hours"], 4)]]) if round(r["t_hours"], 4) in at else None for r in recs]      # nothing while the baseline is being learned
    return {"records": app.slim_records(recs), "info": app.clinical(dict(info)), "policy": st["results"]["policy"], "members": [line(m) for m in mem],
            "familiarity": line(E.familiarity(kept["xs"]))}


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
    for name in app.live_beds():
        live = app.live({"bed": name})
        if live["info"]:
            j = _bed("Live bed " + name if name else "Live bed", live, live["records"][-1]["t"], dict(params=None, age=None, conditions=[], live=True, key=name))
            j["stale"], j["updated_at"], j["simulated"] = live["info"]["stale"], live["info"]["updated_at"], live["info"]["simulated"]
            beds.append(j)
            d = _drift(name)
            j["drift"] = [r["name"] for r in d["rows"] if r["flag"]] if d else []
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
                available={f: float(np.mean([r["f"].get(f) is not None for r in window])) for f in app.VITALS}, events=ev, hours=cur["t"],
                risk_line=[[r["t"], r["risk"]] for r in recs if r["t"] >= at - 12 and r["risk"] is not None][::3],
                vital_line={f: [[r["t"], r["f"].get(f)] for r in recs if r["t"] >= at - 12][::6] for f in app.VITALS})


# ------------------------------------------------------------------ background runs
KINDS = {"compare": "Experiment", "fairness": "Fairness check", "stress": "Sensor stress test", "montecarlo": "Repeated runs", "drift": "Drift check", "benchmark": "Speed test", "retrain": "Trained again without it", "train": "New model",
         "reproduce": "Reproduction"}


def run(b):
    kind = b.get("kind")
    if kind not in KINDS:
        raise Problem("Unknown kind of run.")
    cfg, old = None, None
    if kind == "reproduce":
        old = load(b.get("id"))
        if old["kind"] not in ("compare", "fairness", "stress", "drift", "montecarlo", "retrain"):
            raise Problem("This run can't be reproduced.")
        cfg = old["config"]
    elif kind == "train":
        cfg = {"size": "full" if (b.get("config") or {}).get("size") == "full" else "quick"}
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


def _train(cfg, tick):
    """Train a whole new model with prodrome-train in its own process, and save it as a version. The app keeps its present model."""
    from ..gateway import model_id
    out = _models() / ("new-" + secrets.token_hex(4))
    out.mkdir()
    cmd = [sys.executable, "-u", "-m", "prodrome.train", "--out", str(out)] + ([] if cfg["size"] == "full" else ["--quick"])
    p = subprocess.Popen(cmd, cwd=str(app.ROOT), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONIOENCODING="utf8"))
    lines = []
    threading.Thread(target=lambda: lines.extend(x.decode("utf-8", "replace").strip() for x in p.stdout), daemon=True).start()
    steps = (("cohort A", .02, "Preparing patients"), ("train windows", .05, "Training the networks"), ("trained + calibrated", .5, "Tuning the alert rules"), ("evaluated site A", .6, "Training each version with one part removed"),
             ("ablations done", .9, "Training the small network"), ("distilled", .97, "Writing the results"))
    try:
        while p.poll() is None:
            part, text = .01, "Starting"
            for word, at, message in steps:
                if any(word in x for x in lines):
                    part, text = at, message
            epochs = sum(": loss" in x for x in lines)
            tick(min(part + .025 * epochs, .49) if part == .05 else part, text)
            time.sleep(.5)
        if p.returncode or not all((out / f).exists() for f in NEEDED):
            log("Training failed", " / ".join(lines[-3:]), "error")
            raise ValueError("Training stopped with an error: " + (lines[-1] if lines else "no message"))
        i, r = model_id(str(out)), json.loads((out / "results.json").read_text())
        _write(out / "about.json", {"note": "Trained in the Lab, " + cfg["size"], "saved": time.time()})
        if (_models() / i).exists():
            shutil.rmtree(str(out))
        else:
            os.replace(str(out), str(_models() / i))
        return {"model": i, "size": cfg["size"], "log": lines[-40:], "in_use": model_id(str(app.RESULTS)), "policy": r["policy"],
                "rows": [{"label": n, "test": r["test_siteA"][k], "other": r["external_siteB"][k]} for k, n in (("Prodrome", "New model"), ("NEWS2", "NEWS2"))],
                "current": app._load()["results"]["test_siteA"]["Prodrome"]["AUROC"], "ablations": r["ablations_AUROC"]}
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        if out.exists():                                    # stopped or failed: only this run's own unfinished folder
            shutil.rmtree(str(out), ignore_errors=True)


def _compute(kind, cfg, tick):
    if kind == "train":
        return _train(cfg, tick)
    st = app._load()
    ens, pol = st["ens"], st["policy"]
    if kind == "benchmark":
        return X.benchmark(ens, Path(app.RESULTS), tick)
    if kind == "montecarlo":
        hours, _, ov, _ = scenario(cfg["scenario"])
        return X.monte_carlo(ens, pol, dict(cfg, hours=hours), ov, tick)
    return {"compare": X.compare, "fairness": X.fairness, "stress": X.stress, "drift": X.drift, "retrain": X.retrain}[kind](ens, pol, cfg, tick)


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
    return _read(p)


def listing(_b=None):
    out = []
    for p in (folder() / "experiments").glob("*.json"):
        try:
            e = _read(p)
        except vault.Locked:
            raise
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
    return {"entries": _read(p) if p.exists() else []}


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


def power(root="/sys"):
    """Milliwatts the computer is using, from a board's own power chip; None if it has none.
    The Raspberry Pi 3 has none, so use a USB power meter there."""
    for pattern, scale in (("bus/i2c/drivers/ina3221x/*/iio*/in_power0_input", 1.0), ("bus/i2c/drivers/ina3221x/*/iio:device*/in_power0_input", 1.0),
                           ("class/hwmon/hwmon*/power1_input", 1e-3)):
        for p in sorted(Path(root).glob(pattern)) if Path(root).exists() else []:
            try:
                return int(p.read_text()) * scale
            except (OSError, ValueError):
                continue
    return None


def is_pi(file="/proc/device-tree/model"):
    try:
        return "Raspberry Pi" in Path(file).read_text(errors="replace")
    except OSError:
        return False


def system(_b=None):
    st = app.status()
    d = shutil.disk_usage(str(folder()))
    out = {"machine": platform.machine(), "battery": None, "system": platform.system() + " " + platform.release(), "cores": os.cpu_count(), "is_pi": is_pi(),
           "cpu": None, "memory_used": None, "memory_total": None, "process_mb": None, "temperature": None, "power_mw": None, "disk_free_gb": d.free / 1e9, "disk_total_gb": d.total / 1e9,
           "app": st, "versions": versions(), "lab_folder": str(folder()), "events": read_log(40), "jobs": jobs()["jobs"][:5]}
    try:
        import psutil
        m = psutil.virtual_memory()
        out.update(cpu=psutil.cpu_percent(.2), memory_used=(m.total - m.available) / 1e9, memory_total=m.total / 1e9, process_mb=psutil.Process().memory_info().rss / 1e6)
        bat = psutil.sensors_battery()
        out["battery"] = bat and {"percent": bat.percent, "plugged": bat.power_plugged}
    except ImportError:
        try:                                                # the Raspberry Pi, without extra packages
            m = dict((k.strip(), float(v.split()[0]) / 1e6) for k, v in (r.split(":") for r in open("/proc/meminfo")))
            out.update(memory_total=m["MemTotal"], memory_used=m["MemTotal"] - m["MemAvailable"], cpu=min(100.0, 100 * os.getloadavg()[0] / os.cpu_count()))
        except (OSError, KeyError, ValueError):
            pass
    out["power_mw"] = power()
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
        cols, rows = _table(b)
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
    L = ["# " + e["name"], "", "**Practice patients made by computer. These results say nothing about real patients.**", ""]
    if e.get("restored"):
        L += ["Restored from a backup file. Repeat the experiment to check its results.", ""]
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
        L += ["%d comparisons were made, so about %.0f would look clear even if the groups were the same." % (r["comparisons"], .05 * r["comparisons"]), "", "## Groups", ""] + _rows(
            ["Group", "Patients", "With sepsis", "AUROC", "Sensitivity", "Specificity", "Prodrome was sure"],
            [[g["kind"] + ": " + g["group"], g["patients"], g["septic"]] + [_ci(g["metrics"][k]) if g.get("metrics") else "" for k in ("auroc", "sensitivity", "specificity", "coverage")] for g in r["rows"]])
        L += ["## Gaps flagged", ""] + (["- %s, %s, %s: %s against everyone else, %d patients" % (f["kind"], f["group"], METRIC.get(f["metric"], f["metric"]), _ci(f["gap"]), f["patients"]) for f in r["flags"]] or ["None were clear. That doesn't show the system is fair."]) + [
            "", "## Trying to close gaps", ""] + _rows(["Method", "Sensitivity gap", "Specificity gap", "Sensitivity", "Specificity"], [[i["label"]] + ["%.2f" % i[k] for k in ("gap_sensitivity", "gap_specificity", "sensitivity", "specificity")] for i in r["interventions"]])
        if r.get("sensor_sets"):
            L += ["", "## With different sensors", ""] + _rows(["Sensors", "Skin tone", "Patients", "AUROC", "Sensitivity"], [[s["label"], g["group"], g["patients"], _ci(g["auroc"]), _ci(g["sensitivity"])] for s in r["sensor_sets"] for g in s["groups"]])
    elif e["kind"] == "retrain":
        L += ["Each row is %d small network(s) trained from the start on %d practice patients and tested on %d others." % (r["networks"], r["trained_on"], r["patients"]), ""] + _rows(
            ["Trained", "AUROC", "Sensitivity", "Full version's AUROC minus this"], [[m["label"], _ci(m["auroc"]), _ci(m["sensitivity"]), _ci(m["full_minus_this"]) if m["full_minus_this"] else ""] for m in r["rows"]])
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
        L += ["%d practice versions of one scenario. An ALERT came in %.0f%% of them." % (r["patients"], 100 * r["any_alert"]), ""]
    L += ["## How to repeat it", "", "Settings and versions:", "", "```", json.dumps({"kind": e["kind"], "config": e["config"], "versions": e["versions"]}, indent=1), "```", ""]
    for q in e.get("reproduced") or []:
        L.append("Run again on %s: %s." % (time.strftime("%d %B %Y", time.localtime(q["at"])), "same result" if q["same"] else "the results differ"))
    return "\n".join(L)


def model_card():
    st = app._load()
    R, P = st["results"], st["results"]["test_siteA"]["Prodrome"]
    v = versions()
    return "\n".join(["# Model card: the networks", "", "**Research prototype. Not a medical device.**", "", "- **What it is:** %d small transformers (%s parameters each) whose answers are averaged." % (len(st["ens"].members), format(n_params(st["ens"].members[0]), ",")),
        "- **What it estimates:** the chance that sepsis starts within 6 hours.", "- **Trained on:** %d practice patients. No real patients." % R["config"]["patients"], "- **Model fingerprint:** `%s`" % v["model"], "- **Code version:** `%s`" % v["commit"], "",
        "## Results on practice patients", ""] + _rows(["", "Prodrome", "NEWS2"], [[n, _p(P[k]), _p(R["test_siteA"]["NEWS2"][k])] for n, k in (("AUROC", "AUROC"), ("Sepsis patients caught (share)", "patients_detected"),
        ("False alarms per patient per day", "false_alarms_per_patient_day"), ("REVIEWs per patient per day", "reviews_per_patient_day"))]) + ["## Limits", ""] + ["- " + t for t in CONTENT["limits"]] + ["", "## Not for", "", "- Diagnosis, treatment decisions or medicines.", "- Any decision about a real person.", ""])


def _real():
    """Saved totals: the final test (phase3/last.py), with the validation results beside it as `before`. Without a final test, validation alone. No patient is in them."""
    read = lambda d, n: json.loads((Path(app.ROOT) / d / n).read_text(encoding="utf-8"))
    d, model = "results_v2_validation", "Version 1"
    for k in (4, 3):
        try:
            if read("results_v%d_validation" % k, "validation.json")["kept"]:
                d, model = "results_v%d_validation" % k, "Version %d" % k
                break
        except OSError:
            pass
    try:
        c, l = read(d, "curves.json"), read(d, "luck_all.json")
    except OSError:
        raise Problem("The real-patient results aren't in this copy of the project.")
    out = {}
    for n in ("swap_A", "swap_B", "setup_A", "setup_B", "eicu", "eicu2"):                 # hospitals it didn't learn from (OUTSIDE_PLAN.md)
        try:
            out[n] = read("results_outside_hospitals", n + ".json")
        except OSError:
            pass
    try:                                                                                  # the published scores on the same validation patients. The final test compared NEWS2 only
        h = read("results_real_validation", "results.json")["held_out"]["A and B"]
        scores = {"septic": h["septic"], "methods": {n: {"caught": q["detected"], "calls_per_day": q["workload_per_day"]["value"], "auroc": q["auroc"]}
                                                     for n, q in h["methods"].items() if n in ("NEWS2", "qSOFA", "SIRS")}}
    except OSError:
        scores = None
    old = {"curves": c, "luck": l["validation"], "model": model, "outside": out, "scores": scores, "final": None}
    try:
        f, c2, l2 = (read("results_final", n + ".json") for n in ("final", "curves", "luck_all"))
    except OSError:
        return old
    keep = ("answer", "differences", "by_hospital", "median_warning_h", "marks", "patients", "septic", "date")
    return dict(old, curves=c2, luck=l2["final_test"], final={k: f[k] for k in keep}, before={"luck": old["luck"], "curves": {k: c[k] for k in ("patients", "septic", "ranking", "groups")}})


def real(_b=None):
    r = _real()
    return dict(r, say=beyond_say(r))


def beyond_say(r):
    """Version 1 or 3 against the usual NEWS2 at the same workload, beyond luck, in one sentence that follows the numbers."""
    m, V = r["luck"]["NEWS2"], r["model"]
    a, b, d = m[V], m["NEWS2 at 5 or more"], m.get("%s minus NEWS2 at 5 or more" % V, {}).get("beyond_luck")
    how = "no better than" if a["beyond_luck"]["value"] <= b["beyond_luck"]["value"] else "clearly ahead of" if d and d["ci95"][0] > 0 else "ahead of, but not clearly,"
    return "At NEWS2's workload, %s alarms on %.0f%% of patients and NEWS2 on %.0f%%. After taking away false alarms, it is %s the usual NEWS2 there (%.0f%% against %.0f%%)." % (
        V.lower(), 100 * a["any_alarm"]["all patients"]["value"], 100 * b["any_alarm"]["all patients"]["value"], how, 100 * a["beyond_luck"]["value"], 100 * b["beyond_luck"]["value"])


def model_card_real():
    """The model behind the real past patients on the Ward."""
    r = _real()
    c, l, V, new, last = r["curves"], r["luck"], r["model"], r["model"] != "Version 1", r["final"]
    pc = lambda q: "%.0f%% (%.0f to %.0f)" % tuple(100 * x for x in [q["value"]] + q["ci95"])
    row = lambda name, m: [name, pc(m["caught"]), pc(m["same_hours_without_sepsis"]), pc(m["beyond_luck"]), "%.2f" % m["calls_per_day"]]
    head = ["", "Caught", "False alarms, same hours", "Caught minus false alarms", "Calls per patient per day"]
    k = c["ranking"]
    return "\n".join(["# Model card: %s" % V.lower(), "", "**Research prototype. Not a medical device.** Used for the real past patients on the Ward.", "",
        "- **What it is:** gradient boosting, five models averaged. It is not a neural network.", "- **What it estimates:** the chance that sepsis starts within 6 hours, once an hour.",
        "- **Uses:** " + ("heart rate, breathing, oxygen, temperature, blood pressure, %d blood tests and oxygen settings, how they changed, and age. A missing reading counts as usual." % (25 if V == "Version 4" else 12) if new else "heart rate, breathing, oxygen and temperature, how they changed, and whether each was just taken."), "- **Trained on:** 16,890 past ICU patients from two US hospitals (PhysioNet Challenge 2019).",
        "- **When it alerts:** about 0.5 calls per patient per day, then 8 quiet hours. Chosen on training patients only.", "- **No personal baseline and no REVIEW.** Both were tested on real records and didn't help.", "",
        "## Results on %s %s patients, %d with sepsis" % (format(c["patients"], ","), "final test" if last else "validation", c["septic"]), "",
        "These patients were locked until every choice was fixed, and were used once. The main answer: %s." % last["answer"] if last else "These are not final results. The final test is not opened yet.", "",
        "AUROC %.2f (%.2f to %.2f). NEWS2: %.2f (%.2f to %.2f)." % tuple([k[V]["auroc"]["value"]] + k[V]["auroc"]["ci95"] + [k["NEWS2"]["auroc"]["value"]] + k["NEWS2"]["auroc"]["ci95"]), ""]
        + _rows(head, [row(V + ", about 0.5 calls", l["0.5"][V]), row("NEWS2 tuned the same way", l["0.5"]["NEWS2 tuned"]), row(V + " at NEWS2's workload", l["NEWS2"][V]), row("NEWS2 at 5 or more", l["NEWS2"]["NEWS2 at 5 or more"])])
        + [beyond_say(r), "", "## By age and sex", ""]
        + _rows(["Group", "Patients", "With sepsis", "AUROC", "Caught", "Same hours, no sepsis"], [[g["group"], g["patients"], g["septic"], "%.2f" % g["auroc"][V]["value"], pc(g["alerts"][V]["caught"]), pc(g["alerts"][V]["same_hours_without_sepsis"])] for g in c["groups"] if "auroc" in g])
        + ["Skin tone and race aren't in these records, so fairness for them is unknown.", "", "## Limits", "", "- Hourly records from intensive care, not our sensors or a normal ward.", "- At a hospital it didn't learn from it does less well, and its alert level must be set again." if new else "- At a hospital it had never seen, it had no clear AUROC lead over NEWS2.",
           "- %.0f%% of sepsis patients got no ALERT in the 12 hours before." % (100 - 100 * l["0.5"][V]["caught"]["value"]), "- No clinician has reviewed it.", "", "## Not for", "", "- Diagnosis, treatment decisions or any use on a real person.", ""])


def backup(_b=None):
    """Every saved experiment, the notebook and the settings for keeping files, in one download."""
    return {"what": "Prodrome research backup", "made": time.time(), "versions": versions(), "experiments": [load(e["id"]) for e in listing()["experiments"]], "notes": notes()["entries"], "retention": {k: retention()[k] for k in ("experiments", "live")}}



def _plain(v):
    """Results hold numbers and short labels. Markup in them would mean the file was changed by hand."""
    if isinstance(v, dict):
        return all(_plain(k) and _plain(x) for k, x in v.items())
    if isinstance(v, list):
        return all(_plain(x) for x in v)
    return not (isinstance(v, str) and "<" in v)


def _when(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < time.time() + 86400


def restore(b):
    """Put a backup back. The whole file is checked before anything is written, and nothing already here is replaced.
    A result could have been changed in the file, so every restored experiment says that it was restored."""
    es, ns, bad = b.get("experiments"), b.get("notes"), Problem("This isn't a Prodrome backup, or it is damaged. Nothing was changed.")
    if b.get("what") != "Prodrome research backup" or not isinstance(es, list) or not isinstance(ns, list):
        raise bad
    for e in es:
        if not (isinstance(e, dict) and re.match(r"^[0-9a-f]{8}$", str(e.get("id"))) and e.get("kind") in KINDS and isinstance(e.get("name"), str) and _when(e.get("created"))
                and (e.get("config", 0) is None or isinstance(e.get("config"), dict)) and all(isinstance(e.get(k), dict) for k in ("versions", "results")) and "model" in e["versions"] and _plain([e[k] for k in ("config", "versions", "results")])):
            raise bad
        try:
            experiment_report(e)                            # every page that shows it reads the same parts
        except Exception:
            raise bad from None
    if not all(isinstance(n, dict) and re.match(r"^[0-9a-f]{8}$", str(n.get("id"))) and _when(n.get("created")) and all(isinstance(n.get(k), str) for k in NOTE) for n in ns):
        raise bad
    with _lock:
        new = [e for e in {e["id"]: e for e in es}.values() if not _path(e["id"]).exists()]
        for e in new:
            _write(_path(e["id"]), dict(e, restored=time.time()))
        old = notes()["entries"]
        have = {n["id"] for n in old}
        more = [dict({k: n[k][:3000] for k in NOTE}, id=n["id"], created=n["created"], changed=n["changed"] if _when(n.get("changed")) else n["created"]) for n in {n["id"]: n for n in ns}.values() if n["id"] not in have]
        if more:
            _write(folder() / "notebook.json", sorted(old + more, key=lambda n: -n["created"]))
    log("Backup restored", "%d experiments, %d notes" % (len(new), len(more)))
    return {"experiments": len(new), "notes": len(more), "already_here": len(es) + len(ns) - len(new) - len(more)}


def safety_report():
    S = CONTENT["safety"]
    L = ["# Safety report", "", "**Research prototype. Not a medical device. A person always decides.**", ""]
    for s in S:
        L += ["## " + s["title"], ""] + _rows(["Measure", "State", "How"], [[i["what"], i["state"], i["how"]] for i in s["items"]])
    return "\n".join(L + ["## Known ways it can fail", ""] + ["- " + t for t in CONTENT["failures"]] + ["", "## Still to prove", ""] + ["- " + t for t in CONTENT["to_validate"]] + [""])


def hardware_report():
    s = system()
    b = next((e for e in listing()["experiments"] if e["kind"] == "benchmark"), None)
    L = ["# Hardware report", "", "This computer: %s, %s, %d cores.%s" % (s["system"], s["machine"], s["cores"], "" if s["is_pi"] else " **It isn't the Raspberry Pi.**"), "", "## Sensors", ""] + _rows(
        ["Sensor", "Reads", "Address", "State"], [[q["name"], q["reads"], q["address"], q["state"]] for q in s["sensors"]])
    if s["live"]["simulated"]:
        L += ["This is a demo live bed, so these are not real sensor readings.", ""]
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


REPORTS = {"model_card_real": ("Model card: the model used for real past patients", model_card_real), "model_card": ("Model card: the networks, practice patients only", model_card), "safety": ("Safety report", safety_report), "innovation": ("What is new, methods and references", innovation_report), "hardware": ("Hardware report", hardware_report),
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


# ------------------------------------------------------------------ live beds: baseline restart, drift, linked records
def baseline_reset(b):
    return app.reset_baseline(str(b.get("bed") or ""))


def live_beds(_b=None):
    out = []
    for name in app.live_beds():
        j = app.live({"bed": name})
        i = j["info"]
        out.append({"key": name, "name": "Live bed " + name if name else "Live bed", "on": bool(i and not i["stale"]), "simulated": bool(i and i["simulated"]),
                    "hours": j["records"][-1]["t"] if i else 0})
    return {"beds": out}


_drifts = {}                                                # live bed -> (when checked, result or None)


def _drift(name):
    """The last drift check of a live bed, repeated at most every 10 minutes. None = not enough readings yet."""
    at, d = _drifts.get(name, (0, None))
    if time.time() - at > 600:
        try:
            d = live_drift({"bed": name})
        except Problem:
            d = None
        _drifts[name] = (time.time(), d)
    return d


def watch_live():
    """Runs by itself every 10 minutes. It only writes to the log and shows a note; the model never changes."""
    for name in app.live_beds():
        before = [r["name"] for r in (_drifts.get(name, (0, None))[1] or {"rows": []})["rows"] if r["flag"]]
        d = _drift(name)
        now = [r["name"] for r in d["rows"] if r["flag"]] if d else []
        if now and now != before:
            log("Live bed %s looks unusual" % (name or "1"), ", ".join(now))


def live_drift(b):
    """One live bed against the simulated patients the networks learned from. One person always differs from a group."""
    j = app.live({"bed": str(b.get("bed") or "")})
    recs = [r for r in j["records"] if r["risk"] is not None or r["status"] != "warming up"]
    if len(recs) < 72:
        raise Problem("This needs at least 6 hours of readings from the bed. It has %.1f." % (len(j["records"]) / 12.0))
    return dict(X.live_drift([r["f"] for r in recs], j["info"]["sensors"]), hours=len(recs) / 12.0, simulated=j["info"]["simulated"])


def live_check(b):
    """Has the saved record of a live bed been changed since it was written?"""
    from ..outputs import verify_chain
    if app._bed is not None and not b.get("bed"):
        raise Problem("This check isn't available for a bed paired with --receive.")
    path = app.live_file(str(b.get("bed") or ""))[1]
    if not path.exists():
        raise Problem("This bed has no saved records.")
    return verify_chain(str(path))


# ------------------------------------------------------------------ model versions
def _models():
    d = folder() / "models"
    d.mkdir(exist_ok=True)
    return d


NEEDED = ("results.json", "prodrome_ensemble.pt")
_home_results = [None]                                      # the model Prodrome started with


def models(_b=None):
    from ..gateway import model_id
    now, out = model_id(str(app.RESULTS)), []
    for p in sorted(_models().iterdir()):
        if all((p / f).exists() for f in NEEDED):
            i = _read(p / "about.json") if (p / "about.json").exists() else {}
            out.append({"id": p.name, "note": i.get("note", ""), "saved": i.get("saved"), "in_use": p.name == now, "auroc": json.loads((p / "results.json").read_text())["test_siteA"]["Prodrome"]["AUROC"]})
    return {"in_use": now, "saved": any(m["in_use"] for m in out), "models": out, "started_with": _home_results[0] in (None, app.RESULTS)}


def model_save(b):
    from ..gateway import model_id
    i = model_id(str(app.RESULTS))
    d = _models() / i
    d.mkdir(exist_ok=True)
    for f in NEEDED + ("prodrome_student.pt", "kit_policy.json", "fairness.json"):
        if (Path(app.RESULTS) / f).exists() and Path(app.RESULTS) != d:
            shutil.copy2(str(Path(app.RESULTS) / f), str(d / f))
    _write(d / "about.json", {"note": str(b.get("note") or "")[:200], "saved": time.time()})
    log("Model version saved", i)
    return models()


def model_use(b):
    """Switch the app to a saved version until Prodrome restarts. A live recorder keeps the model it started with."""
    from ..gateway import load_ensemble, model_id
    i = str(b.get("id") or "")
    if i == "start":
        d = _home_results[0] or app.RESULTS
    elif re.match(r"^[0-9a-f]{16}$", i) and (_models() / i / NEEDED[1]).exists():
        d = _models() / i
        if model_id(str(d)) != i:
            raise Problem("This saved version was changed after it was saved, so it won't be used.")
    else:
        raise Problem("There is no such version.")
    if not _work.acquire(False):
        raise Problem("A run is using the model. Wait for it to finish.")
    try:
        ens = load_ensemble(str(Path(d) / NEEDED[1]))       # opens before anything is switched
        res = json.loads((Path(d) / NEEDED[0]).read_text())
        pol = app.AlertPolicy(**{k: (np.inf if v is None else v) for k, v in res["policy"].items()})
        with _lock, app._lock:
            _home_results[0] = _home_results[0] or app.RESULTS
            app.RESULTS = Path(d)
            app._state.update(ens=ens, results=res, policy=pol)
            app._cache.clear()
            _kept.clear()
    finally:
        _work.release()
    log("Model version changed", model_id(str(d)))
    return models()


# ------------------------------------------------------------------ keeping and deleting
KEEP = (0, 7, 30, 90, 365)


def _old(cfg):
    now, out = time.time(), []
    past = lambda p, days: days and now - p.stat().st_mtime > days * 86400
    out += [p for p in (folder() / "experiments").glob("*.json") if past(p, cfg["experiments"])]
    live = [app.live_file(n)[1] for n in app.live_beds()]
    if app._bed is not None and app._bed.path.exists():
        live.append(app._bed.path)
    return out + [p for p in live if past(p, cfg["live"])]


def retention(_b=None):
    p = folder() / "retention.json"
    c = _read(p) if p.exists() else {}
    c = {k: c.get(k) if c.get(k) in KEEP else 0 for k in ("experiments", "live")}
    return dict(c, choices=KEEP)


def set_retention(b):
    c = {k: int(app._num(b, k, 0, 365, 0)) for k in ("experiments", "live")}
    if not all(v in KEEP for v in c.values()):
        raise Problem("Choose one of the listed times.")
    n = len(_old(c))
    if b.get("confirm") is not True:
        return {"would_delete": n}
    _write(folder() / "retention.json", c)
    return {"deleted": expire()}


def expire():
    """Delete what is older than the chosen time. Does nothing unless someone chose a time."""
    with _lock:
        gone = _old(retention())
        for p in gone:
            try:
                p.unlink()
            except OSError as e:                            # still open in another program: tried again later
                log("Couldn't delete an old file", e, "error")
    if gone:
        log("Old files deleted", "%d files" % len(gone))
    return len(gone)


def security(user=None):
    a = access.accounts()
    out = {"accounts": len(a), "me": user, "roles": access.ROLE_TEXT, "encrypted": vault.on(), "https": bool(app._state.get("https")), "network": bool(app._state.get("network")),
           "record": access.verify(), "retention": retention(), "models": models(), "live": live_beds()["beds"]}
    if access.may(user, "admin"):
        out["can_add_first"] = not app._state.get("network")
        out["people"] = [{"name": n, "role": d["role"]} for n, d in sorted(a.items())]
        out["entries"] = access.entries()[-200:][::-1]
    return out


def account(b, user=None):
    """Add, change or remove an account from the page. The very first one only on this computer, so a stranger can't claim it."""
    if not access.on() and app._state.get("network"):
        raise Problem("Make the first account on the computer itself: prodrome-access add NAME --role admin")
    by, name = user["name"] if user else "this computer", str(b.get("name") or "")
    try:
        if b.get("remove"):
            if user and name == user["name"]:
                raise ValueError("You can't remove your own account.")
            access.remove(name, by)
        else:
            access.add(name, str(b.get("password") or ""), b.get("role"), by)
    except ValueError as e:
        raise Problem(str(e))
    return {"ok": True}


# ------------------------------------------------------------------ your own table
def _table(b):
    if b.get("format") == "parquet":
        return datacheck.read_parquet(str(b.get("text") or ""))
    return datacheck.read_table(str(b.get("text") or ""), "json" if b.get("format") == "json" else "csv")


def evaluate(b):
    try:
        cols, rows = _table(b)
        return datacheck.evaluate(cols, rows, b.get("mapping") if isinstance(b.get("mapping"), dict) else None, b.get("time_unit") or "hours")
    except ValueError as e:
        raise Problem(str(e))


# what each request needs; everything else only looks
NEEDS = dict({"post " + k: "research" for k in ("run", "stop", "edit", "delete", "note", "note_delete", "evaluate", "restore")}, **{"post baseline_reset": "care", "get backup": "research"})
NEEDS.update({"post " + k: "admin" for k in ("delete_all", "retention", "model_save", "model_use", "account")})
SAID = {"get backup": "saved a backup", "post restore": "restored a backup", "post run": "started a run", "post stop": "stopped a run", "post edit": "edited an experiment", "post delete": "deleted an experiment", "post note": "wrote in the notebook",
        "post note_delete": "deleted a notebook entry", "post evaluate": "tested models on a table", "post baseline_reset": "asked for a baseline restart", "post delete_all": "deleted all saved research",
        "post retention": "changed how long files are kept", "post model_save": "saved a model version", "post model_use": "changed the model in use"}

ROUTES = {"get overview": overview, "get jobs": jobs, "get experiments": listing, "get experiment": lambda b: load(b.get("id")), "get system": system, "get notes": notes, "get log": lambda b: {"events": read_log(300)},
          "get real": real, "get backup": backup, "post restore": restore, "get report": report, "get reports": lambda b: {"reports": [{"kind": k, "name": n} for k, (n, _) in REPORTS.items()]},
          "post run": run, "post stop": stop, "post edit": edit, "post delete": delete, "post delete_all": delete_all, "post note": note, "post note_delete": note_delete,
          "post simulate": simulate, "post investigate": investigate, "post command": command, "post check": check,
          "get live_beds": live_beds, "get live_drift": live_drift, "get live_check": live_check, "post baseline_reset": baseline_reset, "post evaluate": evaluate,
          "post model_save": model_save, "post model_use": model_use, "post retention": set_retention, "post account": account}


def handle(name, body, user=None):
    """user: the signed-in person, or None when no accounts are set up."""
    if name == "get security":
        return security(user)
    if name not in ROUTES:
        raise Problem("There is no such request.")
    who = user["name"] if user else "this computer"
    if not access.may(user, NEEDS.get(name)):
        access.record(who, "refused", name[5:])
        raise PermissionError("Sign in again first: this screen was unused for a while." if user.get("idle") else "Your role (%s) can't do this." % user["role"])
    if name == "post run" and body.get("kind") == "train" and not access.may(user, "admin"):
        raise PermissionError("Only an admin can train a new model.")
    out = account(body, user) if name == "post account" else ROUTES[name](body)
    if name in SAID and not (isinstance(out, dict) and "would_delete" in out):
        access.record(who, SAID[name], body.get("id") or body.get("bed") or body.get("name") or body.get("title") or "")
    return out
