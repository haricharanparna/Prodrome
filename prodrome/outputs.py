"""What happens to each 30 s window once it is recorded: shared by the wired Jetson recorder
(jetson_sensors) and the Bluetooth receiver (receiver).

  record    save the raw window (.npz) + one line of metadata (index.jsonl)
  features  print vitals and per-sensor quality (numpy/scipy only, no PyTorch)
  model     full gateway: personal baseline, risk, "I don't know", alert policy (needs PyTorch)

The model output also writes recordings/gateway.jsonl, which the dashboard's live mode reads.
Python 3.6 compatible.
"""
import json
import os
import sys
import time

import numpy as np

from . import protocol as P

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
        np.savez_compressed(os.path.join(self.outdir, name), **arrays)
        meta = {"file": name, "received_at": win["received_at"], "lost_packets": win.get("lost_packets", 0),
                "missing": win.get("missing", []), "channel_loss": win.get("channel_loss", {}),
                "closed_by": win.get("closed_by"), "status": plain(win.get("status")),
                "chest_fs": win.get("chest_fs"), "face_fs": win.get("face_fs"),
                "cam_activity": plain(win.get("cam_activity")), "face_seen": plain(win.get("face_seen"))}
        self.index.write(json.dumps(meta) + "\n")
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
            self.out.write(json.dumps({"t": win["received_at"], "features": plain(feats), "sqi": sqi,
                                       "lost_packets": win.get("lost_packets", 0)}) + "\n")
            self.out.flush()


class ModelSink:
    """Full gateway: baseline, risk, abstention, alert policy. Needs PyTorch + results/ from training.
    `patient` (optional) carries details such as skin_tone, used for group-calibrated uncertainty."""

    def __init__(self, results_dir="results", out=None, patient=None):
        from .gateway import Gateway, load_ensemble, load_policy      # imports torch
        self.gw = Gateway(load_ensemble(os.path.join(results_dir, "prodrome_ensemble.pt")),
                          load_policy(results_dir), patient=patient)
        self.out = open(out, "a") if out else None

    def __call__(self, win):
        rec = self.gw.ingest_window(win)
        rec["received_at"] = win.get("received_at", time.time())
        risk = rec.get("risk")
        extra = rec.get("progression", {}).get("summary", "")
        log("gateway %-10s risk %s  %s %s" % ("[%s]" % rec["status"].split(" ")[0], fmt(risk, 2),
                                              "" if rec["status"] in ("ok", "warming up") else rec["status"], extra))
        if self.out:
            self.out.write(json.dumps(plain(rec)) + "\n")
            self.out.flush()


def build_outputs(chosen, outdir="recordings", results="results", patient=None):
    chosen = chosen or ["features"]
    if "record" in chosen or "model" in chosen:
        os.makedirs(outdir, exist_ok=True)
    sinks = []
    for s in chosen:
        if s == "record":
            sinks.append(RecordSink(outdir))
        elif s == "features":
            sinks.append(FeatureSink(os.path.join(outdir, "features.jsonl") if "record" in chosen else None))
        elif s == "model":
            sinks.append(ModelSink(results, os.path.join(outdir, "gateway.jsonl"), patient=patient))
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
