"""Replay tool for hypothesis H8: does Prodrome warn before a (simulated) deterioration on REAL sensor noise?

A healthy volunteer cannot develop sepsis, so we do the next best thing:
  1. Take the volunteer's resting recording (~/prodrome-recordings/features.jsonl, one line per 30 s window).
  2. Stretch it into a long "baseline" stay by redrawing the real windows in short consecutive blocks
     (block bootstrap). Every value the model sees is a real measurement with real noise and real
     signal-quality scores; only their order is reshuffled.
  3. Add a sepsis-like trend from the simulator: the difference between a septic and a well run of the same
     simulated person (heart and breathing rate rising, temperature changing, ...), starting at a random hour.
  4. Run the full gateway (personal baseline, model, uncertainty, alert policy) on the modified stay
     AND on unmodified stays, then measure warning time and false alarms.

  prodrome-replay ~/prodrome-recordings/features.jsonl --results results_c2019 --trials 20 --out replay/P01

H8 passes when most injected stays get an ALERT at least 2 h before onset and the unmodified stays have
fewer than 0.5 false alarms per day. This shows the pipeline copes with real sensor noise; it is NOT evidence
of detecting real sepsis (see docs/EXPERIMENT.md, "What this can and cannot show").
"""
import argparse
import json
import os
from datetime import datetime

import numpy as np

from . import vault
from .config import BASE_FEATURES, EPOCH_MIN, EPOCHS_PER_HOUR

QUALITY_KEYS = ("pulse", "temp", "breath")


# ------------------------------------------------------------------------------------- input
def _time(v):
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip()
    try:
        return float(v)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M"):
        try:
            return datetime.strptime(v, fmt).timestamp()
        except ValueError:
            continue
    raise ValueError("time %r: use 'YYYY-MM-DD HH:MM:SS' or Unix seconds" % v)


def load_windows(path, t_from=None, t_to=None):
    """features.jsonl -> list of (features dict, quality dict), optionally limited to a time range
    (e.g. just the 'rest' phase). Windows with no usable vital sign are skipped."""
    lo = _time(t_from) if t_from is not None else -np.inf
    hi = _time(t_to) if t_to is not None else np.inf
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(vault.unseal(line))
            t = float(r.get("t", 0))
            if not (lo <= t <= hi):
                continue
            feats = {k: float(v) for k, v in (r.get("features") or {}).items()
                     if k in BASE_FEATURES and v is not None and np.isfinite(float(v))}
            if not any(k in feats for k in ("hr", "resp_rate", "t_core")):
                continue
            out.append((feats, {k: float(v) for k, v in (r.get("sqi") or {}).items()}))
    return out


# ------------------------------------------------------------------------------------- building stays
def bootstrap_stay(windows, n_epochs, rng, block=6):
    """Redraw real windows in consecutive blocks until n_epochs epochs (one window per 5-min epoch)."""
    n = len(windows)
    idx = []
    while len(idx) < n_epochs:
        start = int(rng.integers(0, n))
        idx += [(start + k) % n for k in range(min(block, n))]
    return [windows[i] for i in idx[:n_epochs]]


def _smooth(x, w):
    """Centred rolling median along time, ignoring NaN; removes simulator noise, keeps the trend."""
    out = np.full_like(x, np.nan)
    h = w // 2
    for t in range(len(x)):
        seg = x[max(0, t - h):t + h + 1]
        if np.isfinite(seg).any():
            out[t] = np.nanmedian(seg, axis=0) if seg.ndim == 1 else np.nanmedian(seg, axis=0)
    return out


def deterioration(hours, onset_h, severity, seed, source=None, hypothermic=False):
    """Sepsis-like change per epoch and feature: septic run minus well run of the same simulated person,
    smoothed over an hour so only the trend is added (the noise comes from the real recording)."""
    from .simulate import simulate_cohort
    ov = {"onset_hour": onset_h, "severity": severity, "hypothermic": hypothermic}
    if source:
        ov["source"] = source
    sick = simulate_cohort(1, hours, seed=seed, overrides=dict(ov, septic=True))
    well = simulate_cohort(1, hours, seed=seed, overrides=dict(ov, septic=False))
    d = np.zeros((sick.X.shape[1], len(BASE_FEATURES)))
    for j in range(len(BASE_FEATURES)):
        a = _smooth(sick.X[0, :, j], EPOCHS_PER_HOUR)
        b = _smooth(well.X[0, :, j], EPOCHS_PER_HOUR)
        d[:, j] = np.nan_to_num(a - b)
    onset_epoch = int(sick.onset[0]) if sick.onset[0] >= 0 else int(onset_h * EPOCHS_PER_HOUR)
    d[:max(0, onset_epoch - 12 * EPOCHS_PER_HOUR)] = 0.0        # nothing before the prodrome can start
    return d, onset_epoch * EPOCH_MIN / 60


def inject(stay, delta):
    """Add the trend to the features that were really measured (missing stays missing)."""
    out = []
    for t, (feats, sqi) in enumerate(stay):
        f = dict(feats)
        for j, name in enumerate(BASE_FEATURES):
            if name in f and t < len(delta):
                f[name] = f[name] + float(delta[t, j])
        out.append((f, sqi))
    return out


# ------------------------------------------------------------------------------------- running the model
def run_gateway(ensemble, policy, stay, skin_tone=None):
    from .gateway import Gateway
    gw = Gateway(ensemble, policy, defer=True, patient={"skin_tone": skin_tone})
    recs = [gw.ingest_features(f, q) for f, q in stay]
    gw.finalize()
    return recs


def alert_starts(recs):
    """Hours at which a new ALERT episode starts (ongoing ALERTs are not counted twice)."""
    starts, prev = [], False
    for r in recs:
        on = str(r.get("status", "")).startswith("ALERT")
        if on and not prev:
            starts.append(r["t_hours"])
        prev = on
    return starts


def review_hours(recs):
    return [r["t_hours"] for r in recs if str(r.get("status", "")).startswith("REVIEW")]


def score_trial(recs, onset_h, window_h=12):
    """Warning time = onset minus the first ALERT that starts within window_h before onset (or up to 2 h after).
    Earlier ALERTs count as false alarms."""
    starts = alert_starts(recs)
    hits = [t for t in starts if onset_h - window_h <= t <= onset_h + 2]
    early = [t for t in starts if t < onset_h - window_h]
    first = min(hits) if hits else None
    rev = [t for t in review_hours(recs) if onset_h - window_h <= t <= onset_h + 2]
    return {"onset_h": round(onset_h, 2), "first_alert_h": first,
            "warning_h": None if first is None else round(onset_h - first, 2),
            "first_review_h": min(rev) if rev else None, "false_alarms_before": len(early)}


# ------------------------------------------------------------------------------------- experiment
def replay(windows, ensemble, policy, trials=20, controls=5, hours=24, seed=0, skin_tone=None, log=print):
    if len(windows) < 6:
        raise ValueError("need at least 6 usable windows (3 minutes of recording); got %d" % len(windows))
    rng = np.random.default_rng(seed)
    n_epochs = hours * EPOCHS_PER_HOUR
    out = {"trials": [], "controls": []}
    for k in range(controls):
        stay = bootstrap_stay(windows, n_epochs, rng)
        recs = run_gateway(ensemble, policy, stay, skin_tone)
        fa = len(alert_starts(recs))
        out["controls"].append({"false_alarms": fa, "reviews": len(review_hours(recs)), "days": hours / 24})
        log("control %d/%d: %d false alarm(s) in %d h" % (k + 1, controls, fa, hours))
    for k in range(trials):
        onset = float(rng.uniform(10, hours - 3))                 # leave time to learn the person's normal
        sev = float(rng.uniform(0.6, 1.05))
        hypo = bool(rng.random() < 0.15)
        delta, onset_h = deterioration(hours, onset, sev, seed=seed * 1000 + k, hypothermic=hypo)
        stay = inject(bootstrap_stay(windows, n_epochs, rng), delta)
        res = score_trial(run_gateway(ensemble, policy, stay, skin_tone), onset_h)
        res.update(severity=round(sev, 2), hypothermic=hypo)
        out["trials"].append(res)
        log("trial %d/%d: onset %.1f h, severity %.2f -> %s" % (
            k + 1, trials, onset_h, sev, "warned %.1f h early" % res["warning_h"] if res["warning_h"] is not None
            else "no alert in time"))
    out["summary"] = summarise(out)
    return out


def summarise(out):
    tr, ct = out["trials"], out["controls"]
    warn = [t["warning_h"] for t in tr if t["warning_h"] is not None]
    days = sum(c["days"] for c in ct)
    s = {"trials": len(tr), "detected": len(warn), "detected_share": len(warn) / max(len(tr), 1),
         "warned_2h_share": sum(w >= 2 for w in warn) / max(len(tr), 1),
         "median_warning_h": float(np.median(warn)) if warn else None,
         "flagged_review_or_alert_share": sum(t["warning_h"] is not None or t["first_review_h"] is not None
                                              for t in tr) / max(len(tr), 1),
         "false_alarms_per_day": sum(c["false_alarms"] for c in ct) / days if days else None,
         "reviews_per_day": sum(c["reviews"] for c in ct) / days if days else None}
    s["H8_pass"] = bool(s["warned_2h_share"] > 0.5 and (s["false_alarms_per_day"] or 0) < 0.5)
    return s


def report(out, source, n_windows, results_dir):
    s = out["summary"]
    f = lambda v, d=1: "-" if v is None else ("%.*f" % (d, v))
    lines = ["# Replay test (H8): simulated deterioration on real sensor noise", "",
             "> Source: `%s` (%d usable windows). Model: `%s`. Each stay is %s h of the volunteer's real windows,"
             " redrawn in short blocks; a simulated sepsis trend is added from a random onset hour. This tests the"
             " pipeline on real noise. It is **not** evidence of detecting real sepsis."
             % (os.path.basename(source), n_windows, results_dir, f(out.get("hours"), 0)), "",
             "| Measure | Result | H8 target |", "|---|---|---|",
             "| Stays warned at least 2 h before onset | %s%% (%d of %d) | more than 50%% |"
             % (f(100 * s["warned_2h_share"], 0), round(s["warned_2h_share"] * s["trials"]), s["trials"]),
             "| Stays with any ALERT in time | %s%% | |" % f(100 * s["detected_share"], 0),
             "| Stays flagged by ALERT or REVIEW | %s%% | |" % f(100 * s["flagged_review_or_alert_share"], 0),
             "| Median warning time | %s h | |" % f(s["median_warning_h"]),
             "| False alarms per day, unmodified stays | %s | under 0.5 |" % f(s["false_alarms_per_day"], 2),
             "| REVIEW epochs per day, unmodified stays | %s | |" % f(s["reviews_per_day"], 1), "",
             "**H8: %s**" % ("PASS" if s["H8_pass"] else "NOT MET"), "",
             "## Every injected stay", "", "| # | Onset (h) | Severity | Temperature | First ALERT (h) | Warning (h) | First REVIEW (h) |",
             "|---|---|---|---|---|---|---|"]
    for i, t in enumerate(out["trials"], 1):
        lines.append("| %d | %s | %s | %s | %s | %s | %s |" % (i, f(t["onset_h"]), f(t["severity"], 2),
                     "falls" if t["hypothermic"] else "rises", f(t["first_alert_h"]), f(t["warning_h"]),
                     f(t["first_review_h"])))
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="H8 replay: simulated deterioration on a volunteer's real recording.")
    ap.add_argument("features", help="features.jsonl from prodrome-record --sink features --sink record")
    ap.add_argument("--results", default="results", help="trained model folder (e.g. results_c2019)")
    ap.add_argument("--from", dest="t_from", help="only use windows from this time (Unix or 'YYYY-MM-DD HH:MM:SS')")
    ap.add_argument("--to", dest="t_to", help="only use windows up to this time")
    ap.add_argument("--trials", type=int, default=20, help="stays with an injected deterioration")
    ap.add_argument("--controls", type=int, default=5, help="unmodified stays, for false alarms")
    ap.add_argument("--hours", type=int, default=24, help="length of each replayed stay")
    ap.add_argument("--skin-tone", type=int, choices=range(1, 7), help="Fitzpatrick type, for per-group uncertainty")
    ap.add_argument("--sensors", nargs="+", choices=["camera", "t_core", "t_periph", "imu", "ppg", "ecg"],
                    help="what the recording was made with, so the live bed's alert settings are used")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="replay", help="folder for replay.json and replay_report.md")
    a = ap.parse_args(argv)
    from .gateway import load_ensemble, load_policy
    wins = load_windows(a.features, a.t_from, a.t_to)
    print("%d usable windows from %s" % (len(wins), a.features))
    ens = load_ensemble(os.path.join(a.results, "prodrome_ensemble.pt"))
    pol = load_policy(a.results, a.sensors)
    out = replay(wins, ens, pol, a.trials, a.controls, a.hours, a.seed, a.skin_tone)
    out["hours"] = a.hours
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "replay.json"), "w") as f:
        json.dump(out, f, indent=2)
    md = report(out, a.features, len(wins), a.results)
    with open(os.path.join(a.out, "replay_report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
