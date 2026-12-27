"""Volunteer study analysis: how well do Prodrome's sensors agree with reference devices?

Inputs
  features.jsonl (in the recordings folder)   written while recording with:  prodrome-record --sink features --sink record
  reference.csv               one row per reference reading you note down (or export):
      time         ISO time "2026-03-01 14:05:30" or Unix seconds (same clock as the Raspberry Pi)
      participant  any ID (no names)
      skin_tone    Fitzpatrick 1-6
      phase        e.g. rest, sit, stand, walk, arm, rest2
      ref_hr, ref_spo2, ref_rr, ref_temp   any you measured (leave blank otherwise)
  prodrome-study --template reference.csv   writes an empty template with these columns.

Output (study/ folder): study_report.md, study.json, and Bland-Altman plots if matplotlib is installed.
For each measure: bias, limits of agreement (bias +/- 1.96 SD), mean absolute error, share within a
clinical tolerance, and how often the sensor passed its quality check - overall, by skin tone and by phase.
"""
import argparse
import csv
import json
import os
import time
from datetime import datetime

import numpy as np

from . import vault

# (prodrome feature, reference column, tolerance, unit, quality key)
PAIRS = [("hr", "ref_hr", 5.0, "bpm", "ppg"), ("hr_camera", "ref_hr", 5.0, "bpm", "camera_hr"),
         ("spo2", "ref_spo2", 2.0, "%", "ppg"), ("resp_rate", "ref_rr", 3.0, "/min", "breath"),
         ("t_core", "ref_temp", 0.3, "°C", "temp")]
LABEL = {"hr": "Heart rate (pulse board)", "hr_camera": "Heart rate (camera)", "spo2": "SpO2 (pulse board)",
         "resp_rate": "Breathing rate", "t_core": "Core temperature"}
SKIN = {"I-II": (1, 2), "III-IV": (3, 4), "V-VI": (5, 6)}
COLUMNS = ["time", "participant", "skin_tone", "phase", "ref_hr", "ref_spo2", "ref_rr", "ref_temp"]


def _t(v):
    v = str(v).strip()
    try:
        return float(v)
    except ValueError:
        pass
    # datetime.fromisoformat needs Python 3.7; this file also supports 3.6, so parse the usual forms by hand
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M",
                "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S.%f"):
        try:
            return datetime.strptime(v, fmt).timestamp()
        except ValueError:
            continue
    raise ValueError("time %r: use 'YYYY-MM-DD HH:MM:SS' or Unix seconds" % v)


def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return np.nan


def load_reference(path):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r in rows:
        r["time"] = _t(r["time"])
        r["skin_tone"] = int(float(r.get("skin_tone") or 0))
        for c in ("ref_hr", "ref_spo2", "ref_rr", "ref_temp"):
            r[c] = _f(r.get(c))
    return rows


def load_features(path):
    out = []
    with open(path) as fh:
        for line in fh:
            if line.strip():
                out.append(json.loads(vault.unseal(line)))
    return out


def breath_quality(sqi):
    return max(sqi.get(k, 0) or 0 for k in ("camera", "imu", "ppg_resp"))


def match(features, reference, tolerance_s=60):
    """Pair each 30 s window with the nearest reference reading within tolerance_s."""
    times = np.array([r["time"] for r in reference])
    pairs = []
    for w in features:
        if len(times) == 0:
            break
        i = int(np.argmin(np.abs(times - w["t"])))
        if abs(times[i] - w["t"]) <= tolerance_s:
            pairs.append((w, reference[i]))
    return pairs


def bland_altman(dev, ref, tol):
    d = np.asarray(dev, float) - np.asarray(ref, float)
    ok = np.isfinite(d)
    d = d[ok]
    if len(d) < 2:
        return {"n": int(len(d))}
    bias, sd = float(d.mean()), float(d.std(ddof=1))
    return {"n": int(len(d)), "bias": bias, "sd": sd, "loa_low": bias - 1.96 * sd, "loa_high": bias + 1.96 * sd,
            "mae": float(np.abs(d).mean()), "within_tol": float((np.abs(d) <= tol).mean())}


def analyse(pairs):
    res = {}
    for feat, refc, tol, unit, qkey in PAIRS:
        rows = [(w, r) for w, r in pairs if np.isfinite(r[refc])]
        if not rows:
            continue

        def stats(sel):
            q = [(breath_quality(w["sqi"]) if qkey == "breath" else (w["sqi"].get(qkey) or 0)) for w, _ in sel]
            kept = [(w, r) for (w, r), qq in zip(sel, q) if qq >= 0.5 and w["features"].get(feat) is not None]
            out = bland_altman([w["features"][feat] for w, _ in kept], [r[refc] for _, r in kept], tol)
            out["usable"] = float(np.mean(np.array(q) >= 0.5)) if q else None
            return out

        entry = {"unit": unit, "tolerance": tol, "all": stats(rows), "by_skin": {}, "by_phase": {}}
        for g, (lo, hi) in SKIN.items():
            sel = [(w, r) for w, r in rows if lo <= r["skin_tone"] <= hi]
            if sel:
                entry["by_skin"][g] = stats(sel)
        for ph in sorted({r["phase"] for _, r in rows}):
            entry["by_phase"][ph] = stats([(w, r) for w, r in rows if r["phase"] == ph])
        res[feat] = entry
    return res


def _cell(s, key, fmt="%.2f"):
    v = s.get(key)
    return "-" if v is None else (fmt % v)


def report(res, n_pairs, participants):
    s = "# Prodrome volunteer study: sensor agreement\n\n"
    s += (f"{n_pairs} matched 30 s windows from {participants} participants. Agreement is computed on readings "
          "that passed the quality check; 'usable' is how often that happened. Limits of agreement = bias ± 1.96 SD.\n\n")
    for feat, e in res.items():
        s += f"## {LABEL.get(feat, feat)} ({e['unit']}, tolerance ±{e['tolerance']:g})\n\n"
        s += "| Group | n | Usable | Bias | Limits of agreement | MAE | Within tolerance |\n|---|---|---|---|---|---|---|\n"
        groups = [("All", e["all"])] + [("Skin " + g, v) for g, v in e["by_skin"].items()] + \
                 [("Phase: " + p, v) for p, v in e["by_phase"].items()]
        for name, st in groups:
            loa = "-" if "loa_low" not in st else "%.2f to %.2f" % (st["loa_low"], st["loa_high"])
            usable = "-" if st.get("usable") is None else "%.0f%%" % (100 * st["usable"])
            within = "-" if st.get("within_tol") is None else "%.0f%%" % (100 * st["within_tol"])
            s += (f"| {name} | {st.get('n', 0)} | {usable} | {_cell(st, 'bias')} | "
                  f"{loa} | {_cell(st, 'mae')} | {within} |\n")
        s += "\n"
    return s


def plots(res, pairs, outdir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return []
    files = []
    for feat, refc, tol, unit, qkey in PAIRS:
        if feat not in res:
            continue
        pts = [(w["features"][feat], r[refc], r["skin_tone"]) for w, r in pairs
               if np.isfinite(r[refc]) and w["features"].get(feat) is not None]
        if len(pts) < 2:
            continue
        dev, ref, tone = map(np.asarray, zip(*pts))
        mean, diff = (dev + ref) / 2, dev - ref
        a = res[feat]["all"]
        fig, ax = plt.subplots(figsize=(6, 4))
        sc = ax.scatter(mean, diff, c=tone, cmap="copper_r", vmin=1, vmax=6, s=14)
        for y, ls in ((a.get("bias"), "-"), (a.get("loa_low"), "--"), (a.get("loa_high"), "--")):
            if y is not None:
                ax.axhline(y, ls=ls, color="grey")
        ax.set_xlabel(f"Mean of Prodrome and reference ({unit})")
        ax.set_ylabel(f"Prodrome - reference ({unit})")
        ax.set_title(LABEL.get(feat, feat))
        fig.colorbar(sc, label="Skin type (Fitzpatrick)")
        fig.tight_layout()
        f = os.path.join(outdir, f"bland_altman_{feat}.png")
        fig.savefig(f, dpi=130)
        plt.close(fig)
        files.append(f)
    return files


def main(argv=None):
    from .config import recordings_dir
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--features", default=os.path.join(recordings_dir(), "features.jsonl"))
    ap.add_argument("--reference", default="reference.csv")
    ap.add_argument("--out", default="study")
    ap.add_argument("--tolerance-s", type=float, default=60, help="max time gap when matching readings")
    ap.add_argument("--template", metavar="CSV", help="write an empty reference template and exit")
    a = ap.parse_args(argv)
    if a.template:
        with open(a.template, "w", newline="") as fh:
            csv.writer(fh).writerow(COLUMNS)
        print("wrote template", a.template)
        return
    ref = load_reference(a.reference)
    feats = load_features(a.features)
    pairs = match(feats, ref, a.tolerance_s)
    res = analyse(pairs)
    os.makedirs(a.out, exist_ok=True)
    n_part = len({r["participant"] for _, r in pairs})
    with open(os.path.join(a.out, "study.json"), "w") as fh:
        json.dump({"created": time.strftime("%Y-%m-%d %H:%M"), "pairs": len(pairs), "participants": n_part,
                   "results": res}, fh, indent=2)
    with open(os.path.join(a.out, "study_report.md"), "w", encoding="utf-8") as fh:
        fh.write(report(res, len(pairs), n_part))
    figs = plots(res, pairs, a.out)
    print("matched %d windows from %d participants -> %s/study_report.md%s"
          % (len(pairs), n_part, a.out, " (+ %d plots)" % len(figs) if figs else ""))


if __name__ == "__main__":
    main()
