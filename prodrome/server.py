"""Local Prodrome app server (standard library only).

  python -m prodrome.server            # then open http://127.0.0.1:8765

Serves ui/index.html and a small JSON API. Listens on localhost only. Details entered in the form
are used for one simulation and never written to disk.
"""
import json
import math
import threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import numpy as np
import torch

from .gateway import load_ensemble, demo_stream, LABEL, UNITS
from .alerting import AlertPolicy
from .scores import news2, qsofa, sirs, shock_index
from .simulate import SOURCES, CONDITIONS, MEDS
from .config import FEATURES, GROUPS, EPOCHS_PER_HOUR, DERIVED

ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path("results") if Path("results/results.json").exists() else ROOT / "results"
UI = Path(__file__).resolve().parent / "ui" / "index.html"
torch.set_num_threads(4)
_lock = threading.Lock()
_state = {}


def _clean(o):
    """JSON-safe: numpy -> python, NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) or math.isinf(f) else round(f, 4)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    return o


def _load():
    if "ens" not in _state:
        if not (RESULTS / "results.json").exists() or not (RESULTS / "prodrome_ensemble.pt").exists():
            raise SystemExit("No trained model found. Run first:  python run_experiment.py --quick")
        res = json.loads((RESULTS / "results.json").read_text())
        _state["results"] = res
        _state["ens"] = load_ensemble(RESULTS / "prodrome_ensemble.pt")
        _state["policy"] = AlertPolicy(**{k: (np.inf if v is None else v) for k, v in res["policy"].items()})
    return _state


def _num(d, k, lo, hi, default):
    try:
        v = float(d.get(k, default))
    except (TypeError, ValueError):
        v = default
    return min(max(v, lo), hi)


def overrides_from(body, hours):
    """Form fields -> simulator overrides, with every value clamped to a sensible range."""
    ov = {"age": _num(body, "age", 18, 100, 60),
          "sex": 1 if body.get("sex") == "M" else 0,
          "skin_tone": int(_num(body, "skin_tone", 1, 6, 3)),
          "septic": body.get("scenario", "sepsis") == "sepsis",
          "severity": _num(body, "severity", 0.5, 1.1, 0.8)}
    for k in CONDITIONS + MEDS:
        ov[k] = bool(body.get(k))
    if body.get("resting_hr") not in (None, ""):
        ov["resting_hr"] = _num(body, "resting_hr", 40, 120, 75)
    if body.get("height_cm") not in (None, ""):
        ov["height_cm"] = _num(body, "height_cm", 120, 220, 170)
    if body.get("weight_kg") not in (None, ""):
        ov["weight_kg"] = _num(body, "weight_kg", 30, 250, 75)
    if body.get("hypothermic"):
        ov["hypothermic"] = True
    if body.get("source") in SOURCES:
        ov["source"] = body["source"]
    if ov["septic"]:
        ov["onset_hour"] = _num(body, "onset_hour", 8, hours - 1, min(20, hours - 4))
    return ov


def clinical(info):
    """Ward observations at each spot check + blood tests, with the scores computed from them."""
    w = {k: np.array(v) for k, v in info.pop("ward").items()}
    copd = "copd" in info["conditions"]
    info["news2"] = news2(w, copd=copd).tolist()
    info["qsofa"] = qsofa(w).tolist()
    info["sirs"] = sirs(w).tolist()
    n = len(w["hr"])
    obs = []
    for i in range(0, n, 4 * EPOCHS_PER_HOUR):
        o = {"t": i / EPOCHS_PER_HOUR, "hr": float(w["hr"][i]), "rr": float(w["rr"][i]), "sbp": float(w["sbp"][i]),
             "spo2": float(w["spo2"][i]), "temp": float(w["temp"][i]), "avpu": "A" if w["gcs"][i] >= 15 else "V",
             "o2": bool(w["o2"][i]), "shock_index": float(shock_index(w)[i]),
             "news2": int(info["news2"][i]), "qsofa": int(info["qsofa"][i]), "sirs": int(info["sirs"][i])}
        if i % (12 * EPOCHS_PER_HOUR) == 0:
            o["lactate"], o["wbc"] = float(w["lactate"][i]), float(w["wbc"][i])
        obs.append(o)
    info["observations"] = obs
    info["copd"] = copd
    return info


def simulate(body):
    st = _load()
    hours = int(_num(body, "hours", 16, 72, 36))
    ov = overrides_from(body, hours)
    seed = int(_num(body, "seed", 0, 1e6, 7))
    with _lock:
        recs, info = demo_stream(st["ens"], st["policy"], hours=hours, seed=seed, overrides=ov,
                                 raw=body.get("mode") == "raw")
    info = clinical(info)
    return {"records": slim_records(recs), "info": info, "policy": st["results"]["policy"]}


def slim_records(recs):
    return [{"t": r["t_hours"], "risk": r.get("risk"), "spread": r.get("spread"), "status": r["status"],
             "f": r["features"], "sqi": r["sqi"], "z": r["z"], "cusum": r["cusum"],
             "why": r.get("explanation"), "prog": r.get("progression")} for r in recs]


LIVE = Path("recordings") / "gateway.jsonl"


def live(_body=None):
    """Records written by the Jetson recorder/receiver with --sink model (recordings/gateway.jsonl)."""
    st = _load()
    if not LIVE.exists():
        return {"records": [], "info": None, "policy": st["results"]["policy"]}
    recs = []
    with open(LIVE, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    recs.append(json.loads(line))
                except ValueError:
                    pass                                    # a line still being written
    # a new recording session restarts the epoch counter: keep only the latest session
    starts = [i for i, r in enumerate(recs) if r.get("epoch") == 0]
    if starts:
        recs = recs[starts[-1]:]
    info = {"live": True, "onset_hours": None, "age": None, "sex": None, "skin_tone": None, "bmi": None,
            "source": None, "conditions": [], "medications": [], "news2": [], "qsofa": [], "sirs": [],
            "observations": [], "copd": False,
            "started_at": recs[0].get("received_at") if recs else None,
            "updated_at": recs[-1].get("received_at") if recs else None}
    return {"records": slim_records(recs), "info": info, "policy": st["results"]["policy"]}


WARD_NAMES = ["Bed 1", "Bed 2", "Bed 3", "Bed 4", "Bed 5", "Bed 6"]


def ward(body):
    """A simulated six-bed ward: a mix of patients, some developing sepsis, all at the same moment."""
    st = _load()
    seed = int(_num(body, "seed", 0, 1e6, 11))
    hours = int(_num(body, "hours", 16, 48, 30))
    rng = np.random.default_rng(seed)
    beds = []
    for i, name in enumerate(WARD_NAMES):
        p = {"age": int(rng.integers(25, 92)), "sex": "M" if rng.random() < 0.5 else "F",
             "skin_tone": int(rng.integers(1, 7)), "scenario": "sepsis" if rng.random() < 0.5 else "control",
             "onset_hour": float(rng.uniform(hours * 0.5, hours - 2)), "severity": float(rng.uniform(0.6, 1.0)),
             "source": SOURCES[int(rng.integers(0, 4))], "hours": hours, "seed": int(seed * 100 + i), "mode": "fast"}
        for k, pr in (("copd", .15), ("diabetes", .3), ("immunosuppressed", .1), ("recent_surgery", .3),
                      ("beta_blocker", .15), ("antipyretic", .2), ("steroids", .08)):
            p[k] = bool(rng.random() < pr)
        ov = overrides_from(p, hours)
        with _lock:
            recs, info = demo_stream(st["ens"], st["policy"], hours=hours, seed=p["seed"], overrides=ov, raw=False)
        info = clinical(info)
        risk = [r.get("risk") for r in recs]
        cur = recs[-1]
        first = next((r["t_hours"] for r in recs if r["status"] == "ALERT"), None)
        beds.append({"bed": name, "params": p, "status": cur["status"], "risk": cur.get("risk"),
                     "spread": cur.get("spread"), "risk_trace": risk[::3], "first_alert": first,
                     "vitals": {k: cur["features"].get(k) for k in ("hr", "resp_rate", "spo2", "t_core")},
                     "news2": info["news2"][-1], "age": info["age"], "sex": info["sex"],
                     "conditions": info["conditions"], "hours": hours})
    return {"beds": beds}


def meta():
    st = _load()
    fpath = RESULTS / "fairness.json"
    fair = json.loads(fpath.read_text()) if fpath.exists() else None     # re-read: audit may finish later
    return {"results": st["results"], "labels": LABEL, "units": UNITS, "features": FEATURES, "groups": GROUPS,
            "derived": DERIVED,
            "fairness": fair}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(_clean(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            return self._send(200, UI.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/meta":
            return self._send(200, meta())
        if self.path == "/api/live":
            return self._send(200, live())
        self._send(404, {"error": "not found"})

    def do_POST(self):
        routes = {"/api/simulate": simulate, "/api/ward": ward}
        if self.path not in routes:
            return self._send(404, {"error": "not found"})
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(min(n, 10000)) or b"{}")
            self._send(200, routes[self.path](body))
        except Exception as e:                      # report errors to the UI instead of dropping the connection
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def log_message(self, fmt, *args):
        pass


def main(argv=None):
    """prodrome-app [--port 8765] [--results results] [--host 127.0.0.1]"""
    import argparse
    global RESULTS, LIVE
    ap = argparse.ArgumentParser(description="Prodrome local web app")
    ap.add_argument("port", nargs="?", type=int, default=8765)
    ap.add_argument("--port", dest="port_opt", type=int)
    ap.add_argument("--results", help="folder with results.json and the trained model")
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this computer only (default)")
    ap.add_argument("--live", help="gateway.jsonl to show as the live bed (default recordings/gateway.jsonl)")
    a = ap.parse_args(argv)
    if a.results:
        RESULTS = Path(a.results)
    if a.live:
        LIVE = Path(a.live)
    port = a.port_opt or a.port
    _load()
    srv = ThreadingHTTPServer((a.host, port), Handler)
    print(f"Prodrome app running at http://{a.host}:{port}  (Ctrl+C to stop)", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
