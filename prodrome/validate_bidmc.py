"""Check Prodrome's pulse-rate and breathing-rate extraction on real hospital recordings.

Data: BIDMC PPG and Respiration Dataset (Pimentel et al., IEEE TBME 2017; PhysioNet, ODC-BY licence):
53 adult ICU patients, 8 minutes each, finger PPG + chest impedance at 125 Hz, plus the bedside
monitor's own 1 Hz numbers (pulse rate, breathing rate).

For each 60 s window we compare:
  pulse rate    Prodrome (PPG beat intervals)        vs monitor PULSE
  breath rate   Prodrome from PPG alone              vs monitor RESP (from chest impedance)
  breath rate   Prodrome from the chest trace        vs monitor RESP (sanity check of breath_from_trace)
and report mean absolute error, Bland-Altman bias and 95% limits, and how often the quality gate keeps
the estimate. Usage: python -m prodrome.validate_bidmc [data/bidmc] [--out results_bidmc]
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .signals import _band, ppg_quality, ppg_beat_intervals, ppg_resp_rate, ppg_resp_rate_fused, breath_from_trace

FS = 125
WIN_S = 60
PPG_SQI_MIN = 0.8          # same spirit as the live pipeline: drop windows whose pulse shape is inconsistent
RESP_CONF_MIN = 0.3


def load(root, rec):
    s = pd.read_csv(root / f"bidmc_{rec}_Signals.csv")
    n = pd.read_csv(root / f"bidmc_{rec}_Numerics.csv")
    s.columns, n.columns = s.columns.str.strip(), n.columns.str.strip()
    return s, n


def windows(root):
    rows = []
    for f in sorted(root.glob("bidmc_*_Signals.csv")):
        rec = f.name.split("_")[1]
        if not (root / f"bidmc_{rec}_Numerics.csv").exists():
            continue
        s, n = load(root, rec)
        ppg, resp = s["PLETH"].to_numpy(float), s["RESP"].to_numpy(float)
        for k in range(0, len(ppg) // (FS * WIN_S)):
            a, b = k * FS * WIN_S, (k + 1) * FS * WIN_S
            ref = n[(n["Time [s]"] >= a / FS) & (n["Time [s]"] < b / FS)]
            row = {"record": rec, "window": k,
                   "pulse_ref": float(ref["PULSE"].median()), "resp_ref": float(ref["RESP"].median())}
            p, r = ppg[a:b], resp[a:b]
            if np.isnan(p).any() or np.isnan(r).any():
                continue
            sqi, f = ppg_quality(p, FS)
            rr = ppg_beat_intervals(f, FS)
            row["sqi"] = sqi
            row["pulse"] = float(60000 / np.median(rr)) if len(rr) else np.nan
            br, conf = ppg_resp_rate(f, FS)
            row["resp_ppg"], row["resp_ppg_conf"] = (br if br is not None else np.nan), conf
            br, conf = ppg_resp_rate_fused(f, FS)
            row["resp_fused"], row["resp_fused_conf"] = (br if br is not None else np.nan), conf
            row["resp_chest"], row["resp_chest_reg"] = breath_from_trace(r, FS)
            rows.append(row)
    return pd.DataFrame(rows)


def agree(est, ref, keep):
    m = keep & np.isfinite(est) & np.isfinite(ref)
    d = (est - ref)[m]
    if len(d) == 0:
        return {"kept": 0.0, "n": 0}
    return {"n": int(m.sum()), "kept": float(m.sum() / np.isfinite(ref).sum()),
            "mae": float(np.abs(d).mean()), "bias": float(d.mean()),
            "loa_low": float(d.mean() - 1.96 * d.std()), "loa_high": float(d.mean() + 1.96 * d.std())}


def summarise(df):
    ok = df["sqi"] >= PPG_SQI_MIN
    out = {
        "pulse_all": agree(df.pulse, df.pulse_ref, np.ones(len(df), bool)),
        "pulse_quality_ok": agree(df.pulse, df.pulse_ref, ok),
        "resp_ppg_all": agree(df.resp_ppg, df.resp_ref, np.ones(len(df), bool)),
        "resp_ppg_confident": agree(df.resp_ppg, df.resp_ref, ok & (df.resp_ppg_conf >= RESP_CONF_MIN)),
        "resp_fused_all": agree(df.resp_fused, df.resp_ref, np.ones(len(df), bool)),
        "resp_fused_even_records": agree(df.resp_fused, df.resp_ref, df.record.astype(int) % 2 == 0),
        "resp_chest_all": agree(df.resp_chest, df.resp_ref, np.ones(len(df), bool)),
    }
    for k, within, est, ref in (("pulse_quality_ok", 5, "pulse", "pulse_ref"), ("resp_ppg_confident", 3, "resp_ppg", "resp_ref"),
                                ("resp_fused_all", 3, "resp_fused", "resp_ref"),
                                ("resp_fused_even_records", 3, "resp_fused", "resp_ref")):
        m = np.isfinite(df[est]) & np.isfinite(df[ref])
        if k == "pulse_quality_ok":
            m &= ok
        if k == "resp_ppg_confident":
            m &= ok & (df.resp_ppg_conf >= RESP_CONF_MIN)
        if k == "resp_fused_even_records":
            m &= df.record.astype(int) % 2 == 0
        out[k]["within_%d" % within] = float((np.abs(df[est] - df[ref])[m] <= within).mean()) if m.any() else None
    return out


def report(S, df):
    unit = {"pulse": "bpm", "resp": "breaths/min"}
    s = ("# Prodrome on real hospital recordings (BIDMC)\n\n"
         f"> {df.record.nunique()} ICU patients, {len(df)} one-minute windows. Reference = the bedside monitor's "
         "own numbers (pulse from its oximeter, breathing from chest impedance). Data: BIDMC PPG and Respiration "
         "Dataset (Pimentel et al., IEEE TBME 2017), PhysioNet, ODC-BY licence.\n\n"
         "| What | Windows used | Kept | Mean abs. error | Bias | 95% limits of agreement | Within 5 bpm / 3 br/min |\n"
         "|---|---|---|---|---|---|---|\n")
    names = {"pulse_all": "Pulse rate, every window", "pulse_quality_ok": "Pulse rate, quality gate passed",
             "resp_ppg_all": "Breathing from PPG, every window", "resp_ppg_confident": "Breathing from PPG, confident only",
             "resp_fused_all": "Breathing from PPG, fused method (new)",
             "resp_fused_even_records": "Breathing from PPG, fused, even-numbered patients only (fair test)",
             "resp_chest_all": "Breathing from chest trace"}
    for k, name in names.items():
        a = S[k]
        if not a.get("n"):
            s += f"| {name} | 0 | - | - | - | - | - |\n"
            continue
        u = unit["pulse" if k.startswith("pulse") else "resp"]
        w = a.get("within_5", a.get("within_3"))
        s += (f"| {name} | {a['n']} | {a['kept']:.0%} | {a['mae']:.1f} {u} | {a['bias']:+.1f} | "
              f"{a['loa_low']:+.1f} to {a['loa_high']:+.1f} | {'-' if w is None else f'{w:.0%}'} |\n")
    s += ("\nNotes: the monitor's breathing rate is itself an estimate from chest impedance, not a hand count, "
          "so part of the disagreement is the reference's. The fused method's 12/min floor was chosen on odd-numbered "
          "patients; the even-numbered row is the fair test. Windows where the monitor reported no value are skipped.\n")
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("root", nargs="?", default="data/bidmc")
    ap.add_argument("--out", default="results_bidmc")
    a = ap.parse_args()
    df = windows(Path(a.root))
    if df.empty:
        raise SystemExit(f"No BIDMC files found in {a.root}")
    S = summarise(df)
    out = Path(a.out)
    out.mkdir(exist_ok=True)
    (out / "results.json").write_text(json.dumps(S, indent=2))
    (out / "report.md").write_text(report(S, df), encoding="utf-8")
    print(report(S, df))


if __name__ == "__main__":
    main()
