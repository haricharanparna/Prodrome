"""Local Prodrome app server (standard library only).

  python -m prodrome.server            # then open http://127.0.0.1:8765

Serves the page in ui/ and a small JSON API. Listens on localhost only by default. With --host 0.0.0.0
other devices on the network can connect, but only with the access key printed at start-up (traffic is
not encrypted, so use a trusted network). Details entered in the form are never written to disk.
"""
import hmac
import json
import math
import re
import secrets
import socket
import sys
import threading
import time
import traceback
from collections import OrderedDict
from http.cookies import SimpleCookie, CookieError
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from socketserver import ThreadingMixIn
from urllib.parse import urlsplit, parse_qs

import numpy as np
import torch

from . import past_ward, records
from . import link, live_bed
from .bedside import GROUP, annotate, last_good, normal_ranges, not_fitted, status_hours, usable
from .gateway import load_ensemble, demo_stream, LABEL, UNITS
from .alerting import AlertPolicy
from .scores import news2, qsofa, sirs, shock_index
from .simulate import SOURCES, CONDITIONS, MEDS
from .config import FEATURES, GROUPS, EPOCHS_PER_HOUR, DERIVED, recordings_dir

ROOT = Path(__file__).resolve().parent.parent
RESULTS = Path("results") if Path("results/results.json").exists() else ROOT / "results"
UI = Path(__file__).resolve().parent / "ui"
PAGES = {"/": ("home/index.html", "text/html"),                              # the story; built from web/, served without Node
         "/home/home.js": ("home/home.js", "text/javascript"), "/home/home.css": ("home/home.css", "text/css"),
         "/home/hand.bin": ("home/hand.bin", "application/octet-stream"), "/home/hand-phone.bin": ("home/hand-phone.bin", "application/octet-stream"),
         "/home/hand-solid.bin": ("home/hand-solid.bin", "application/octet-stream"),
         "/app": ("index.html", "text/html"), "/index.html": ("index.html", "text/html"),
         "/app.css": ("app.css", "text/css"), "/app.js": ("app.js", "text/javascript"), "/replay.js": ("replay.js", "text/javascript"), "/tools.js": ("tools.js", "text/javascript")}
PAGES.update({"/fonts/" + f: ("fonts/" + f, "font/woff2") for f in ("IBMPlexSans-Regular.woff2", "IBMPlexSans-SemiBold.woff2", "Archivo-Variable.woff2")})
VITALS = ("hr", "resp_rate", "spo2", "t_core")
STARTED = time.time()
torch.set_num_threads(4)
_lock = threading.Lock()                    # one simulation at a time (it also guards _state and _cache)
_state = {}
_cache = OrderedDict()                      # recent simulations, so opening a ward bed is instant
CACHE_SIZE = 16
MAX_BODY = 10000
LINGER_S = 5.0                              # how long to keep reading a refused request, so its answer arrives


class BadRequest(ValueError):
    """The request itself is wrong: reported to the browser as HTTP 400."""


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
    if math.isnan(v):
        v = default
    return min(max(v, lo), hi)


def _flag(d, k):
    """Checkbox value; the text "false" or "0" counts as unticked."""
    v = d.get(k)
    return v.strip().lower() not in ("", "0", "false", "no", "off") if isinstance(v, str) else bool(v)


def overrides_from(body, hours):
    """Form fields -> simulator overrides, with every value clamped to a sensible range."""
    ov = {"age": _num(body, "age", 18, 100, 60),
          "sex": 1 if body.get("sex") == "M" else 0,
          "skin_tone": int(_num(body, "skin_tone", 1, 6, 3)),
          "septic": body.get("scenario", "sepsis") == "sepsis",
          "severity": _num(body, "severity", 0.5, 1.1, 0.8)}
    for k in CONDITIONS + MEDS:
        ov[k] = _flag(body, k)
    if body.get("resting_hr") not in (None, ""):
        ov["resting_hr"] = _num(body, "resting_hr", 40, 120, 75)
    if body.get("height_cm") not in (None, ""):
        ov["height_cm"] = _num(body, "height_cm", 120, 220, 170)
    if body.get("weight_kg") not in (None, ""):
        ov["weight_kg"] = _num(body, "weight_kg", 30, 250, 75)
    if _flag(body, "hypothermic"):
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


def _run(hours, seed, ov, raw):
    """(records, info) for one simulated patient, from the cache if it was run recently. Read-only."""
    key = json.dumps([hours, seed, raw, ov], sort_keys=True)
    with _lock:
        st = _load()
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        recs, info = demo_stream(st["ens"], st["policy"], hours=hours, seed=seed, overrides=ov, raw=raw)
        info["last_good"], info["status_hours"] = last_good(recs), status_hours(recs)
        _cache[key] = (slim_records(recs), clinical(info))
        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)
        return _cache[key]


def simulate(body):
    st = _load()
    hours = int(_num(body, "hours", 16, 72, 36))
    ov = overrides_from(body, hours)
    seed = int(_num(body, "seed", 0, 1e6, 7))
    recs, info = _run(hours, seed, ov, body.get("mode") == "raw")
    return {"records": recs, "info": info, "policy": st["results"]["policy"]}


def _shown(r):
    """Values to show: a reading whose signal was too poor to use counts as no reading, as it does for the model."""
    out = {f: usable(r, f) if f in GROUP else v for f, v in r["features"].items()}
    none = not_fitted(r)
    if none:
        out["none"] = none                                  # vital signs this bed has no sensor for
    return out


def slim_records(recs):
    return [{"t": r["t_hours"], "risk": r.get("risk"), "spread": r.get("spread"), "status": r["status"],
             "changed": r["changed"], "short": r["short"], "check": r["check"], "f": _shown(r), "sqi": r["sqi"], "z": r["z"], "normal": normal_ranges(r), "cusum": r["cusum"],
             "why": r.get("explanation"), "prog": r.get("progression")} for r in annotate(recs)]


LIVE = Path(recordings_dir()) / "gateway.jsonl"


class LiveReader:
    """Follows gateway.jsonl, reading only what was added since last time.
    Keeps the latest recording session: full 5-minute epochs, plus the newest in-between reading."""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset(None)

    def reset(self, path):
        self.path, self.file_id, self.pos, self.recs, self.partial, self.gaps = path, None, 0, [], None, []

    def read(self, path):
        with self.lock:
            try:
                st = path.stat()
            except OSError:
                self.reset(path)
                return []
            if path != self.path or st.st_ino != self.file_id or st.st_size < self.pos:
                self.reset(path)                            # new, replaced or shortened file
                self.file_id = st.st_ino
            with open(str(path), "rb") as fh:
                fh.seek(self.pos)
                for line in fh:
                    if not line.endswith(b"\n"):
                        break                               # still being written: read it next time
                    self.pos += len(line)
                    try:
                        r = json.loads(line.decode("utf-8"))
                    except ValueError:
                        continue
                    if isinstance(r, dict) and "t_hours" in r:
                        self._add(r)
            return self.recs + ([self.partial] if self.partial else [])

    def _add(self, r):
        prev = self.partial or (self.recs[-1] if self.recs else None)
        restarted = r.get("epoch") == 0 and self.recs
        if prev and not restarted and r.get("received_at") and prev.get("received_at"):
            self.gaps = (self.gaps + [r["received_at"] - prev["received_at"]])[-20:]
        if restarted:                                       # a new session restarts the epoch counter
            self.recs, self.gaps = [], []
        if r.get("partial"):
            self.partial = r
        else:
            self.partial = None
            self.recs.append(r)

    def stale_after(self):
        """Seconds without data before the feed counts as lost: three usual intervals, 90 s to 15 min."""
        g = sorted(x for x in self.gaps if x > 0)
        return min(max(3 * g[len(g) // 2], 90.0), 900.0) if g else 900.0


_live = LiveReader()
_bed = None                                                 # live_bed.LiveBed, with --receive: the Jetson sends vital signs, this laptop runs the AI


def live(_body=None):
    """Records written by the Jetson recorder/receiver with --sink model (gateway.jsonl in the recordings folder)."""
    st = _load()
    if _bed is not None:
        return _bed.page() or {"records": [], "info": None, "policy": st["results"]["policy"]}
    recs = _live.read(LIVE)
    if not recs:
        return {"records": [], "info": None, "policy": st["results"]["policy"]}
    updated = recs[-1].get("received_at")
    age = max(0.0, time.time() - updated) if updated else None
    info = {"live": True, "simulated": bool(recs[-1].get("simulated")), "onset_hours": None, "age": None, "sex": None, "skin_tone": None, "bmi": None,
            "source": None, "conditions": [], "medications": [], "news2": [], "qsofa": [], "sirs": [],
            "observations": [], "copd": False, "started_at": recs[0].get("received_at"), "updated_at": updated,
            "last_good": last_good(recs), "status_hours": status_hours(recs), "sensors": recs[-1].get("sensors"),
            "seconds_since_update": age, "stale": age is None or age > _live.stale_after()}
    return {"records": slim_records(recs), "info": info, "policy": recs[-1].get("policy") or st["results"]["policy"]}


WARD_NAMES = ["Bed 1", "Bed 2", "Bed 3", "Bed 4", "Bed 5", "Bed 6"]


def ward(body):
    """A simulated six-bed ward: a mix of patients, some developing sepsis, all at the same moment.
    `at` is that moment in hours; without it, the latest reading."""
    seed = int(_num(body, "seed", 0, 1e6, 11))
    hours = int(_num(body, "hours", 16, 48, 30))
    at = _num(body, "at", 1, hours, hours)
    rng = np.random.default_rng(seed)
    beds = []
    for i, name in enumerate(WARD_NAMES):
        p = {"age": int(rng.integers(25, 92)), "sex": "M" if rng.random() < 0.5 else "F",
             "skin_tone": int(rng.integers(1, 7)), "scenario": "sepsis" if rng.random() < 0.5 else "control",
             "onset_hour": round(float(rng.uniform(hours * 0.5, hours - 2)), 4),       # as sent to the browser
             "severity": round(float(rng.uniform(0.6, 1.0)), 4),
             "source": SOURCES[int(rng.integers(0, 4))], "hours": hours, "seed": int(seed * 100 + i), "mode": "fast"}
        for k, pr in (("copd", .15), ("diabetes", .3), ("immunosuppressed", .1), ("recent_surgery", .3),
                      ("beta_blocker", .15), ("antipyretic", .2), ("steroids", .08)):
            p[k] = bool(rng.random() < pr)
        ov = overrides_from(p, hours)
        recs, info = _run(hours, p["seed"], ov, False)
        recs = [r for r in recs if r["t"] <= at + 1e-6]
        cur = recs[-1]
        first = next((r["t"] for r in recs if r["status"] == "ALERT"), None)
        raw = [{"t_hours": r["t"], "status": r["status"], "features": r["f"], "sqi": r["sqi"]} for r in recs]
        last12 = [r for r in recs if r["t"] >= cur["t"] - 12 - 1e-6]
        beds.append({"bed": name, "params": p, "t": cur["t"], "status": cur["status"], "risk": cur.get("risk"),
                     "spread": cur.get("spread"), "changed": cur["changed"], "short": cur["short"], "check": cur["check"],
                     "last_good": last_good(raw), "status_hours": status_hours(raw), "first_alert": first,
                     "trace": [{"t": r["t"], "f": {k: r["f"].get(k) for k in VITALS},
                                "normal": r["normal"] and {k: r["normal"][k] for k in VITALS}} for r in last12],
                     "vitals": {k: cur["f"].get(k) for k in VITALS}, "normal": cur["normal"],
                     "news2": info["news2"][len(recs) - 1], "age": info["age"], "sex": info["sex"],
                     "conditions": info["conditions"], "hours": hours})
    return {"beds": beds}


def evidence(path=None):
    """The real-patient result shown on Evidence: group counts only, and only once the team has marked the file approved."""
    path = path or ROOT / "results_final" / "evidence.json"
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) and found.get("approved") is True else None


def meta():
    st = _load()
    fpath = RESULTS / "fairness.json"
    fair = json.loads(fpath.read_text()) if fpath.exists() else None     # re-read: audit may finish later
    return {"results": st["results"], "evidence": evidence(), "labels": LABEL, "units": UNITS, "features": FEATURES, "groups": GROUPS,
            "derived": DERIVED,
            "fairness": fair}


def health():
    """Quick check for scripts: is the model loaded?"""
    st = _load()
    return {"ok": True, "members": len(st["ens"].members)}


def status():
    """What is running and connected, for the Settings tab."""
    st, j = _load(), live()
    info = j["info"]
    return {"uptime_s": time.time() - STARTED, "members": len(st["ens"].members),
            "trained_on": "hospital records" if st["results"].get("config", {}).get("data") else "simulated patients",
            "live": "none" if not info else "stale" if info["stale"] else "on",
            "sensors": info["sensors"] if info else None, "live_age_s": info["seconds_since_update"] if info else None, "records": records.available(),
            "network": bool(_state.get("network"))}


def typed(body):
    """Oxygen or temperature measured by staff, for the live bed: {vital, value, minutes_ago}."""
    if _bed is None:
        raise BadRequest("There is no live bed.")
    try:
        _bed.type_in(body.get("vital"), body.get("value"), body.get("minutes_ago") or 0)
    except live_bed.Refused as e:
        raise BadRequest(str(e))
    return live()


def record_list(q):
    """Real ICU records this computer has: ?source=c2019|eicu &outcome= &hospital= &page="""
    try:
        return records.listing(q.get("source", "c2019"), q.get("outcome", ""), q.get("hospital", ""), int(_num(q, "page", 0, 1e6, 0)))
    except records.Unavailable as e:
        return {"unavailable": str(e), "records": []}


def record_one(q):
    try:
        return records.record(q.get("source", "c2019"), q.get("id", ""))
    except records.Unavailable as e:
        raise BadRequest(str(e))
    except KeyError:
        raise BadRequest("no such record, or it isn't one this app may open")


def replay_at(q):
    """Six real past patients at one hour: ?hour=. Nothing later than that hour is sent."""
    try:
        return past_ward.state(_num(q, "hour", 1, records.HOURS, past_ward.START_H))
    except records.Unavailable as e:
        return {"unavailable": str(e), "beds": []}


class Handler(BaseHTTPRequestHandler):
    timeout = 30                                            # drop connections that stall
    GET = {"/api/meta": meta, "/api/live": live, "/api/health": health, "/api/status": status}
    QUERY = {"/api/records": record_list, "/api/record": record_one, "/api/replay": replay_at}     # these take ?name=value
    POST = {"/api/simulate": simulate, "/api/ward": ward, "/api/typed": typed}

    def _send(self, code, body, ctype="application/json", headers=()):
        data = body if isinstance(body, bytes) else json.dumps(_clean(body)).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _allowed(self, url):
        """Refuse other websites, and other devices without the key. Sends the refusal itself."""
        key = getattr(self.server, "key", None)
        host = self.headers.get("Host", "")
        origin = self.headers.get("Origin")
        try:
            name, origin_host = urlsplit("//" + host).hostname, urlsplit(origin or "").netloc
        except ValueError:                                  # e.g. "Host: ["
            self._send(400, {"error": "bad Host or Origin header"})
            return False
        if key is None and name not in ("127.0.0.1", "localhost", "::1"):
            self._send(403, {"error": "open the app at http://localhost"})      # DNS rebinding
            return False
        if origin and origin_host != host:
            self._send(403, {"error": "requests from other websites are not allowed"})
            return False
        if key is None:
            return True
        given = parse_qs(url.query).get("key", [""])[0]
        if given and hmac.compare_digest(given.encode(), key.encode()):
            self._send(303, b"", headers=[("Location", "/"), ("Set-Cookie",
                       "prodrome_key=%s; HttpOnly; SameSite=Strict; Path=/" % key)])
            return False
        try:
            c = SimpleCookie(self.headers.get("Cookie", "")).get("prodrome_key")
        except CookieError:
            c = None
        if c and hmac.compare_digest(c.value.encode(), key.encode()):
            return True
        self._send(401, b"Access key needed. Open the full link printed where Prodrome was started.",
                   "text/plain; charset=utf-8")
        return False

    def _answer(self, fn, *args):
        try:
            code, out = 200, fn(*args)
        except BadRequest as e:
            code, out = 400, {"error": str(e)}
        except Exception:                                   # details go to the terminal, not the browser
            traceback.print_exc()
            code, out = 500, {"error": "something went wrong; see the terminal running Prodrome"}
        self._send(code, out)

    def do_GET(self):
        url = urlsplit(self.path)
        if not self._allowed(url):
            return
        if url.path in PAGES:
            name, ctype = PAGES[url.path]
            return self._send(200, (UI / name).read_bytes(), ctype + "; charset=utf-8")
        if url.path in self.GET:
            return self._answer(self.GET[url.path])
        if url.path in self.QUERY:
            return self._answer(self.QUERY[url.path], {k: v[0] for k, v in parse_qs(url.query).items()})
        self._send(404, {"error": "not found"})

    do_HEAD = do_GET

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_BODY:
            raise BadRequest("the request is too large or has a bad length")
        try:
            raw = self.rfile.read(n)
            self.taken = n
            body = json.loads(raw.decode("utf-8") or "{}")
        except ValueError:
            raise BadRequest("the request is not valid JSON")
        if not isinstance(body, dict):
            raise BadRequest("the request must be a JSON object")
        return body

    def do_POST(self):
        self.taken = 0
        try:
            self._post()
        finally:
            self._drain()

    def _drain(self):
        """Read what is left of a request that was refused before its end. Closing with unread data resets the
        connection, and the browser then loses the answer that was already sent."""
        try:
            left = int(self.headers.get("Content-Length") or 0) - self.taken
        except ValueError:
            left = -1
        if left == 0 and not self.headers.get("Transfer-Encoding"):
            return
        self.close_connection = True
        end = time.monotonic() + LINGER_S
        try:
            self.connection.shutdown(socket.SHUT_WR)        # the answer is complete; the browser may stop sending
            while time.monotonic() < end:
                self.connection.settimeout(max(0.05, end - time.monotonic()))
                if not self.rfile.read1(65536):
                    break
        except OSError:                                     # already gone, or too slow
            pass

    def _post(self):
        url = urlsplit(self.path)
        if not self._allowed(url):
            return
        if url.path not in self.POST:
            return self._send(404, {"error": "not found"})
        self._answer(lambda: self.POST[url.path](self._body()))

    def log_message(self, fmt, *args):
        pass


class Server(ThreadingMixIn, HTTPServer):                   # ThreadingHTTPServer needs Python 3.7; the Jetson has 3.6
    daemon_threads = True
    key = None

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], OSError):      # a browser closing early is not an error
            traceback.print_exc()


def main(argv=None):
    """prodrome-app [--port 8765] [--results results] [--host 127.0.0.1] [--key KEY] [--live [FILE]]"""
    import argparse
    global RESULTS, LIVE, _bed
    ap = argparse.ArgumentParser(description="Prodrome local web app")
    ap.add_argument("port", nargs="?", type=int, default=8765)
    ap.add_argument("--port", dest="port_opt", type=int)
    ap.add_argument("--results", help="folder with results.json and the trained model")
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 = this computer only (default)")
    ap.add_argument("--key", help="access key for other devices (default: a new random one each start)")
    ap.add_argument("--live", nargs="?", const=str(LIVE), default=str(LIVE),
                    help="gateway.jsonl to show as the live bed (default %(default)s)")
    ap.add_argument("--receive", nargs="?", const=str(link.PORT), metavar="[ADDRESS:]PORT",
                    help="live bed: receive vital signs from the Jetson over an encrypted link (default port %d)" % link.PORT)
    a = ap.parse_args(argv)
    if a.key is not None and not re.match(r"^[A-Za-z0-9_-]{8,}$", a.key):       # it travels in a link and a cookie
        ap.error("--key needs at least 8 characters, using only letters, digits, - and _")
    if a.results:
        RESULTS = Path(a.results)
    if a.live:
        LIVE = Path(a.live)
    port = a.port_opt or a.port
    _load()
    try:
        srv = Server((a.host, port), Handler)
    except OSError as e:
        raise SystemExit("Can't use port %d (%s). Is Prodrome already running? Try: prodrome-app --port %d"
                         % (port, e.strerror or e, port + 1))
    if a.receive:
        folder, (host, _, rport) = Path(recordings_dir()), a.receive.rpartition(":")
        if not rport.isdigit():
            ap.error("--receive takes a port, or ADDRESS:PORT")
        _bed = live_bed.LiveBed(folder / "live_bed.jsonl")
        try:
            _, code = link.receiver(_bed, str(folder), host=host or "0.0.0.0", port=int(rport))
        except OSError as e:
            raise SystemExit("Can't use port %d for the Jetson (%s)." % (int(rport), e.strerror or e))
        print("Live bed: waiting for the Jetson on port %s. On the Jetson, save this pairing code in ~/.prodrome-pair (keep it private):\n  %s"
              % (rport, code), flush=True)
    if a.host in ("127.0.0.1", "localhost", "::1"):
        print("Prodrome app running at http://localhost:%d  (Ctrl+C to stop)" % port, flush=True)
    else:
        _state["network"] = True
        srv.key = a.key or secrets.token_urlsafe(9)
        shown = "THIS-DEVICE-ADDRESS" if a.host == "0.0.0.0" else a.host
        print("Prodrome app running for other devices. Open this link (it contains the access key):\n"
              "  http://%s:%d/?key=%s\nThe connection is not encrypted: use a trusted network. Ctrl+C to stop."
              % (shown, port, srv.key), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("stopped")


if __name__ == "__main__":
    main()
