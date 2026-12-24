"""What happens to each 30 s window once it is recorded: shared by the wired Jetson recorder
(jetson_sensors) and the Bluetooth receiver (receiver).

  record    save the raw window (.npz) + one line of metadata (index.jsonl)
  features  print vitals and per-sensor quality (numpy/scipy only, no PyTorch)
  send      vital signs only, over an encrypted link to the laptop, which runs the AI (link.py)
  model     full gateway: personal baseline, risk, "I don't know", alert policy (needs PyTorch)

The model output also writes gateway.jsonl to the recordings folder (config.recordings_dir), which the dashboard's live mode reads.
Python 3.6 compatible.
"""
import hashlib
import io
import json
import os
import re
import sys
import time

import numpy as np

from . import protocol as P, vault
from .config import BASE_FEATURES, EPOCH_MIN, GROUPS, SQI_REJECT, group_quality, recordings_dir

RAW_KEYS = ("ecg", "ppg_ir", "ppg_red", "acc", "t_core", "t_periph", "chest", "face_rgb")


def log(msg):
    print(time.strftime("%H:%M:%S ") + msg, file=sys.stderr, flush=True)


def fmt(v, d):
    return "--" if v is None or not np.isfinite(v) else ("%." + str(d) + "f") % v


def plain(o):
    """JSON-safe copy: numpy -> Python, NaN/inf -> None."""
    if isinstance(o, dict):
        return {str(k): plain(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [plain(v) for v in o]
    if isinstance(o, (np.floating, float)):
        return None if not np.isfinite(o) else float(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return plain(o.tolist())
    return o


class RecordSink:
    """Saves every raw window (for the volunteer study and for replaying later)."""

    def __init__(self, outdir):
        self.outdir = outdir
        os.makedirs(outdir, exist_ok=True)
        self.index = open(os.path.join(outdir, "index.jsonl"), "a")
        self.n = 0

    def __call__(self, win):
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(win["received_at"]))
        name = "win-%s-%04d.npz" % (stamp, self.n)
        arrays = {k: np.asarray(win[k]) for k in RAW_KEYS if win.get(k) is not None}
        if vault.on():
            mem = io.BytesIO()
            np.savez_compressed(mem, **arrays)
            name += ".sealed"
            with open(os.path.join(self.outdir, name), "wb") as f:
                f.write(vault.seal_bytes(mem.getvalue()))
        else:
            np.savez_compressed(os.path.join(self.outdir, name), **arrays)
        meta = {"file": name, "received_at": win["received_at"], "lost_packets": win.get("lost_packets", 0),
                "missing": win.get("missing", []), "channel_loss": win.get("channel_loss", {}),
                "closed_by": win.get("closed_by"), "status": plain(win.get("status")),
                "chest_fs": win.get("chest_fs"), "face_fs": win.get("face_fs"),
                "cam_activity": plain(win.get("cam_activity")), "face_seen": plain(win.get("face_seen"))}
        self.index.write(vault.seal(json.dumps(meta)) + "\n")
        self.index.flush()
        self.n += 1


class FeatureSink:
    """Vitals + per-sensor quality, no PyTorch needed."""

    def __init__(self, out=None):
        from .signals import extract_features
        self.extract = extract_features
        self.out = open(out, "a") if out else None

    def __call__(self, win):
        feats, sqi = self.extract(win)
        pen = P.quality_penalty(win) if "channel_loss" in win else {}
        sqi = {k: round(v * pen.get(k, 1.0), 2) for k, v in sqi.items()}
        bat = (win.get("status") or {}).get("battery_pct")
        src = lambda k: "(%s)" % feats[k] if feats.get(k) else ""
        log("window  HR %s%s  RR %s%s  SpO2 %s  T %s/%s  quality %s  lost %d%s" % (
            fmt(feats.get("hr"), 0), src("hr_source"), fmt(feats.get("resp_rate"), 0), src("resp_source"),
            fmt(feats.get("spo2"), 0), fmt(feats.get("t_core"), 1), fmt(feats.get("t_periph"), 1), sqi,
            win.get("lost_packets", 0), "" if bat is None else "  battery %d%%" % bat))
        if self.out:
            self.out.write(vault.seal(json.dumps({"t": win["received_at"], "features": plain(feats), "sqi": sqi,
                                                  "lost_packets": win.get("lost_packets", 0)})) + "\n")
            self.out.flush()


class EpochAggregator:
    """Turns windows recorded every `period_s` seconds into the 5-minute epochs the model was trained on.

    The model saw one 30 s window per epoch in training, so each sensor group takes its best-quality
    window of the epoch (latest on ties) rather than an average, which would look unnaturally smooth.
    add() returns the epochs that are now complete: usually none or one; epochs with no recording at
    all come back empty, so the model's clock keeps matching the real one."""

    MAX_GAP = 12 * 60 // EPOCH_MIN                       # longer than the model's memory: start again

    def __init__(self, period_s, epoch_s=EPOCH_MIN * 60):
        self.period, self.len = float(period_s), float(epoch_s)
        self.reset()

    def reset(self):
        self.t0, self.k, self.items = None, 0, []

    def add(self, feats, sqi, t):
        """-> (restart, [(features, quality), ...])"""
        done, restart = [], False
        if self.t0 is not None and (t < self.t0 + self.k * self.len - self.period
                                    or t - (self.t0 + self.k * self.len) > self.MAX_GAP * self.len):
            self.reset()                                 # clock moved back, or a very long pause
            restart = True
        if self.t0 is None:
            self.t0 = t
        while t >= self.t0 + (self.k + 1) * self.len:
            done.append(self._close())
        if t >= self.t0 + self.k * self.len:             # else: that epoch is already closed
            self.items.append((dict(feats), group_quality(sqi)))
            if t + self.period >= self.t0 + (self.k + 1) * self.len:      # last window of this epoch
                done.append(self._close())
        return restart, done

    def _close(self):
        feats, q = {}, {}
        for g in ("pulse", "temp", "breath"):
            best = None
            for f, s in self.items:
                if best is None or s.get(g, 0) >= best[1].get(g, 0):
                    best = (f, s)
            q[g] = float(best[1].get(g, 0)) if best else 0.0
            if best:
                feats.update({k: best[0][k] for k in GROUPS[g] if k in best[0]})
        self.items = []
        self.k += 1
        return feats, q


def chain(prev, rec):
    """Hash of a record together with the hash of the one before it, so a later change to the file can be found."""
    return hashlib.sha256((prev + json.dumps(rec, sort_keys=True)).encode("utf-8")).hexdigest()


def verify_chain(path):
    """-> {"ok", "lines", "bad_line", "older"}; older = lines from before records were linked."""
    prev, n, older = "", 0, 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.endswith("\n"):
                break                                       # still being written
            n += 1
            try:
                r = json.loads(vault.unseal(line))
                h = r.pop("chain", None)
            except (ValueError, AttributeError):
                return {"ok": False, "lines": n, "bad_line": n, "older": older}
            if h is None and not prev:
                older += 1
                continue
            if h != chain(prev, r):
                return {"ok": False, "lines": n, "bad_line": n, "older": older}
            prev = h
    return {"ok": True, "lines": n, "bad_line": None, "older": older}


LOST_WINDOWS = 2      # windows in a row without any usable reading (30 s each) before the bed shows NO SIGNAL


class ModelSink:
    """Full gateway: baseline, risk, abstention, alert policy. Needs PyTorch + results/ from training.
    `patient` (optional) carries details such as skin_tone, used for group-calibrated uncertainty.
    period_s: seconds between windows if they come faster than one per 5-minute epoch (continuous
    recording); None = every window is one epoch. In between epochs, "partial" lines keep the
    dashboard's vital signs fresh while risk and status stay those of the last full epoch."""

    def __init__(self, results_dir="results", out=None, patient=None, period_s=None, simulated=False, sensors=None):
        from .gateway import Gateway, load_ensemble, load_policy, NO_SIGNAL      # imports torch
        self.no_signal, self.bad = NO_SIGNAL, 0
        ens, policy = load_ensemble(os.path.join(results_dir, "prodrome_ensemble.pt")), load_policy(results_dir, sensors)
        self.policy = policy.to_dict()
        self.new_gateway = lambda: Gateway(ens, policy, patient=patient)
        self.gw = self.new_gateway()
        self.agg = EpochAggregator(period_s) if period_s and period_s < EPOCH_MIN * 60 else None
        self.last = None
        self.sensors = sorted(sensors) if sensors else None      # what was connected at the start (bedside.not_fitted)
        self.simulated = simulated                       # simulated patch: the dashboard must say so
        self.request = out + ".reset" if out else None          # written by the dashboard (server.reset_baseline)
        if self.request and os.path.exists(self.request):
            os.remove(self.request)                             # meant for an earlier recording
        self.was_reset, self.prev = False, ""
        if out:
            from .access import last_line
            last = last_line(out)
            if last:
                try:
                    self.prev = json.loads(vault.unseal(last)).get("chain") or ""
                except vault.Locked:
                    raise
                except (ValueError, AttributeError):
                    pass                                        # a half-written last line: the check will point at it
        self.out = open(out, "a") if out else None

    def _check_reset(self):
        """A baseline restart asked for on the dashboard. Never while the bed is on ALERT or REVIEW."""
        if not self.request or not os.path.exists(self.request):
            return
        os.remove(self.request)
        now = (self.last or {}).get("status", "")
        if now.startswith(("ALERT", "REVIEW")):
            log("baseline restart refused: the bed is on %s" % now.split(" ")[0])
            return
        self.gw.reset_baseline()
        self.last, self.was_reset = None, True
        log("baseline restarted")

    def __call__(self, win):
        self._check_reset()
        t = win.get("received_at", time.time())
        if self.agg is None:
            self.last = self.gw.ingest_window(win)
            return self._emit(self.last, t)
        from .signals import extract_features
        feats, sqi = extract_features(win)
        pen = P.quality_penalty(win) if "channel_loss" in win else {}
        sqi = {k: v * pen.get(k, 1.0) for k, v in sqi.items()}
        q = group_quality(sqi)
        usable = any(q.get(g, 0) >= SQI_REJECT and any(feats.get(k) is not None and np.isfinite(feats[k]) for k in GROUPS[g])
                     for g in ("pulse", "temp", "breath"))
        self.bad = 0 if usable else self.bad + 1
        restart, epochs = self.agg.add(feats, sqi, t)
        if restart:
            self.gw, self.last = self.new_gateway(), None
        for f, q in epochs:
            self.last = self.gw.ingest_features(f, q)
            self._emit(self.last, t)
        if not epochs:
            self._write_partial(feats, q, t)

    def _write_partial(self, feats, q, t):
        if not self.out:
            return
        last = self.last or {"status": "warming up", "risk": None, "z": {}, "cusum": 0.0}
        rec = {k: last.get(k) for k in ("status", "risk", "spread", "z", "normal", "cusum", "explanation", "progression")}
        shown = {k: v for k, v in feats.items() if k not in BASE_FEATURES
                 or any(k in GROUPS[g] and q.get(g, 0) >= SQI_REJECT for g in ("pulse", "temp", "breath"))}
        rec.update(partial=True, epoch=self.gw.epoch, t_hours=self.gw.epoch * EPOCH_MIN / 60.0,
                   features=shown, sqi=q, received_at=t)
        self._write(rec)

    def _write(self, rec):
        # Don't wait for the 5-minute epoch to end: a lost bed must not look fine. ALERT and REVIEW stay.
        if self.bad >= LOST_WINDOWS and rec["status"] in ("ok", "warming up"):
            rec["status"] = self.no_signal
        if self.sensors:
            rec["sensors"], rec["policy"] = self.sensors, self.policy      # the dashboard shows the settings in use
        if self.simulated:
            rec["simulated"] = True
        if self.was_reset:
            rec["baseline_reset"], self.was_reset = True, False
        rec = plain(rec)
        rec["chain"] = self.prev = chain(self.prev, rec)
        self.out.write(vault.seal(json.dumps(rec)) + "\n")
        self.out.flush()

    def _emit(self, rec, t):
        rec["received_at"] = t
        risk = rec.get("risk")
        extra = rec.get("progression", {}).get("summary", "")
        log("gateway %-10s risk %s  %s %s" % ("[%s]" % rec["status"].split(" ")[0], fmt(risk, 2),
                                              "" if rec["status"] in ("ok", "warming up") else rec["status"], extra))
        if self.out:
            self._write(rec)


def bed_file(bed=None):
    if bed and not re.match(r"^[A-Za-z0-9_-]{1,30}$", bed):
        raise ValueError("a bed name can have only letters, digits, - and _ (30 at most)")
    return "gateway-%s.jsonl" % bed if bed else "gateway.jsonl"


def build_outputs(chosen, outdir=None, results="results", patient=None, period_s=None,
                  simulated=False, sensors=None, bed=None, laptop=None, pair=None):
    """bed: name of an extra live bed; its records go to gateway-NAME.jsonl. laptop: (address, port) for "send"; pair: the file with the pairing code.
    sensors: names of the connected sensors (jetson_sensors.Station.present), so the dashboard knows what is fitted."""
    chosen, outdir = chosen or ["features"], outdir or recordings_dir()
    if "record" in chosen or "model" in chosen:
        os.makedirs(outdir, exist_ok=True)
        log("saving to %s" % os.path.abspath(outdir))
    sinks = []
    for s in chosen:
        if s == "record":
            sinks.append(RecordSink(outdir))
        elif s == "features":
            sinks.append(FeatureSink(os.path.join(outdir, "features.jsonl") if "record" in chosen else None))
        elif s == "send":
            from . import link
            if not laptop:
                raise SystemExit("--sink send needs --laptop ADDRESS")
            sinks.append(link.SendSink(laptop[0], laptop[1], *link.read_pair(pair or link.pair_file()), sensors=sensors, simulated=simulated, log=log))
        elif s == "model":
            sinks.append(ModelSink(results, os.path.join(outdir, bed_file(bed)), patient=patient,
                                   period_s=period_s, simulated=simulated, sensors=sensors))
        else:
            raise ValueError("unknown output %r" % s)
    return sinks


def send(sinks, win):
    """Hand one window to every output. One failing output never stops the others (or recording)."""
    for s in sinks:
        try:
            s(win)
        except Exception as e:
            log("output %s failed: %s: %s" % (type(s).__name__, type(e).__name__, e))
