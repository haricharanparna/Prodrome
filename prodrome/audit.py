"""Fairness audit of the trained Prodrome model on a fresh, demographically balanced cohort.

  python run_fairness.py            # ~5 min CPU -> results/fairness.json, results/fairness.md

Also re-runs the audit with the PPG (optical) sensor removed, to test whether any skin-tone gap
comes from the optical channel. Uses the model and alert policy from results/ unchanged.
"""
import argparse, json, time
from pathlib import Path
import numpy as np
import torch

from prodrome.simulate import simulate_cohort
from prodrome.gateway import load_ensemble
from prodrome.alerting import AlertPolicy
from prodrome.model import observed_fraction
from prodrome.fairness import (audit, findings, LABELS, GROUPINGS, sensor_audit,
                               camera_only_cohort, SKIN_GROUPS)
from prodrome.config import GROUP_NAMES
from prodrome.train import seqs

torch.set_num_threads(4)
OUT = Path("results")


def run(ens, policy, cohort, xs, y, idx, drop_group=None):
    drop = None
    if drop_group is not None:
        drop = torch.zeros(len(y), len(GROUP_NAMES) + 1, dtype=torch.bool)
        drop[:, GROUP_NAMES.index(drop_group)] = True
    from prodrome.model import skin_band
    groups = [skin_band(t) for t in cohort.demo["skin_tone"][idx[:, 0]]]
    r = ens.predict(xs, drop=drop, quality=observed_fraction(xs), groups=groups)
    status = policy.apply(idx, r["risk"], r["spread"], r["abstain"])
    return r["risk"], status, r["abstain"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--patients", type=int, default=450)
    ap.add_argument("--hours", type=int, default=48)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--seed", type=int, default=2024)
    ap.add_argument("--sensor-seeds", type=int, default=8, help="repeats per skin tone x heart rate x movement")
    a = ap.parse_args()
    t0 = time.time()
    log = lambda m: print(f"[{time.time() - t0:5.0f}s] {m}", flush=True)

    res = json.loads((OUT / "results.json").read_text())
    ens = load_ensemble(OUT / "prodrome_ensemble.pt")
    policy = AlertPolicy(**{k: (np.inf if v is None else v) for k, v in res["policy"].items()})

    # balanced evaluation cohort: half darker skin (V-VI), wide age range, 30% septic
    C = simulate_cohort(a.patients, a.hours, seed=a.seed, dark_skin_frac=0.5, age_mean=60)
    xs, y, idx = seqs(C, np.arange(C.n_patients), 1)
    y = y.numpy()
    log(f"evaluation cohort: {C.n_patients} patients, {(C.onset >= 0).sum()} septic, {len(y)} windows")

    p, status, abstain = run(ens, policy, C, xs, y, idx)
    full = audit(C, idx, status, abstain, y, p, n_boot=a.boot)
    log("audit: full model")

    p2, status2, abstain2 = run(ens, policy, C, xs, y, idx, drop_group="pulse")
    no_ppg = {"skin tone": audit(C, idx, status2, abstain2, y, p2, n_boot=a.boot)["skin tone"]}
    log("audit: pulse board off, no camera heart rate")

    # optical sensors measured directly, per skin tone (camera heart rate + pulse board)
    sens = sensor_audit(seeds=a.sensor_seeds, log=log)
    log("sensor-level audit done")

    # pulse board off, heart rate from the camera only (availability/accuracy per skin tone from above)
    Cc = camera_only_cohort(C, sens["per_tone"], seed=a.seed)
    xs3, y3, idx3 = seqs(Cc, np.arange(Cc.n_patients), 1)
    p3, status3, abstain3 = run(ens, policy, Cc, xs3, y3.numpy(), idx3)
    cam_only = {"skin tone": audit(Cc, idx3, status3, abstain3, y3.numpy(), p3, n_boot=a.boot)["skin tone"]}
    log("audit: pulse board off, camera heart rate only")

    out = {"config": vars(a), "policy": res["policy"], "full": full, "without_ppg": no_ppg,
           "camera_only": cam_only, "sensor": sens,
           "findings": findings(full), "findings_without_ppg": findings(no_ppg),
           "findings_camera_only": findings(cam_only), "findings_sensor": sensor_findings(sens)}
    (OUT / "fairness.json").write_text(json.dumps(out, indent=2))
    (OUT / "fairness.md").write_text(report(out))
    log("wrote results/fairness.json and results/fairness.md")
    for f in out["findings_sensor"]:
        print(f"  SENSOR {f['group']:7s} vs I-II  {f['label']:40s} {f['diff']:+.3f}  [{f['lo']:+.3f}, {f['hi']:+.3f}]")
    for f in out["findings"]:
        print(f"  {'WORSE' if f['worse'] else 'diff '} {f['grouping']:9s} {f['group']:7s} vs {f['reference']:7s} "
              f"{LABELS[f['metric']]:38s} {f['diff']:+.3f}  [{f['lo']:+.3f}, {f['hi']:+.3f}]")


SENSOR_LABELS = {"camera_kept": "Camera heart rate passes quality check",
                 "camera_within5_when_kept": "Kept camera readings within 5 bpm",
                 "camera_mae_when_kept": "Camera error when kept (bpm)",
                 "camera_wrong_but_kept": "Wrong (>=10 bpm) camera reading kept",
                 "pulse_kept": "Pulse board passes quality check",
                 "spo2_bias": "SpO2 bias, pulse board (measured - true)"}
SENSOR_BETTER = {"camera_kept": True, "camera_within5_when_kept": True, "camera_mae_when_kept": False,
                 "camera_wrong_but_kept": False, "pulse_kept": True, "spo2_bias": None}


def sensor_findings(sens, n_boot=2000, seed=1):
    """Differences vs skin I-II; flagged when the 95% interval (bootstrap of the two estimates) excludes 0."""
    out = []
    ref = sens["by_skin"]["I-II"]
    for g in ("III-IV", "V-VI"):
        for k, lab in SENSOR_LABELS.items():
            a, b = sens["by_skin"][g][k], ref[k]
            if a["est"] is None or b["est"] is None or a["lo"] is None:
                continue
            # normal approximation from each group's bootstrap interval
            sa, sb = (a["hi"] - a["lo"]) / 3.92, (b["hi"] - b["lo"]) / 3.92
            d = a["est"] - b["est"]
            se = (sa ** 2 + sb ** 2) ** 0.5
            lo, hi = d - 1.96 * se, d + 1.96 * se
            if lo > 0 or hi < 0:
                hb = SENSOR_BETTER[k]
                out.append({"group": g, "metric": k, "label": lab, "diff": d, "lo": lo, "hi": hi,
                            "worse": None if hb is None else bool(d < 0 if hb else d > 0)})
    return out


def _ci(m, d=2, pct=False):
    if m["est"] is None:
        return "-"
    f = (lambda v: f"{100 * v:.0f}%") if pct else (lambda v: f"{v:.{d}f}")
    return f"{f(m['est'])} ({f(m['lo'])}-{f(m['hi'])})" if m["lo"] is not None else f(m["est"])


PCT = {"detection", "flagged", "abstain_rate", "ppg_rejected"}


def report(R):
    s = "# Prodrome fairness audit\n\n"
    s += ("> **Simulated data.** The simulator was built with known skin-tone effects on the optical sensor "
          "(lower PPG signal quality and SpO2 over-reading on darker skin, as reported for real pulse oximeters). "
          "This audit shows the method works and catches such effects. The sizes of the gaps say nothing about real "
          "patients until it is re-run on MIMIC/eICU and on the volunteer recordings.\n\n")
    s += (f"Evaluation cohort: {R['config']['patients']} new simulated patients (half skin type V-VI), "
          f"{R['config']['hours']} h each. Model and alert policy unchanged from training. "
          f"95% bootstrap intervals over patients ({R['config']['boot']} resamples). "
          "A gap is flagged only when its interval excludes zero.\n\n")
    s += "## Significant gaps\n\n"
    if not R["findings"]:
        s += "None: every group difference's 95% interval includes zero.\n\n"
    else:
        s += "| Group | vs | Metric | Difference (95% CI) | Direction |\n|---|---|---|---|---|\n"
        for f in R["findings"]:
            pct = f["metric"] in PCT
            fm = (lambda v: f"{100 * v:+.0f} pts") if pct else (lambda v: f"{v:+.2f}")
            s += (f"| {f['group']} ({f['grouping']}) | {f['reference']} | {LABELS[f['metric']]} | "
                  f"{fm(f['diff'])} ({fm(f['lo'])} to {fm(f['hi'])}) | "
                  f"{'worse' if f['worse'] else 'better' if f['worse'] is False else 'n/a'} |\n")
        s += "\n"
    cols = ["detection", "hours_warning", "false_alarms_day", "abstain_rate", "auroc", "ece", "ppg_rejected", "spo2_bias"]
    for gname, a in R["full"].items():
        s += f"## By {gname} (reference: {a['reference']})\n\n| Group | n (septic) | " + " | ".join(LABELS[c] for c in cols) + " |\n|" + "---|" * (len(cols) + 2) + "\n"
        for g, m in a["groups"].items():
            s += f"| {g} | {m['n_patients']} ({m['n_septic']}) | " + " | ".join(_ci(m[c], 3 if c in ('auroc', 'ece') else 2, c in PCT) for c in cols) + " |\n"
        s += "\n"
    s += "## Does the optical sensor cause the skin-tone gap?\n\nSame patients, PPG sensor removed from the model input:\n\n"
    s += "| Skin tone | Detection (with PPG) | Detection (no PPG) | AUROC (with PPG) | AUROC (no PPG) | False alarms/day (with) | (no PPG) |\n|---|---|---|---|---|---|---|\n"
    for g in GROUPINGS["skin tone"]:
        w, n = R["full"]["skin tone"]["groups"][g], R["without_ppg"]["skin tone"]["groups"][g]
        s += (f"| {g} | {_ci(w['detection'], pct=True)} | {_ci(n['detection'], pct=True)} | {_ci(w['auroc'], 3)} | "
              f"{_ci(n['auroc'], 3)} | {_ci(w['false_alarms_day'])} | {_ci(n['false_alarms_day'])} |\n")
    s += "\nSignificant skin-tone gaps without PPG: " + (
        ", ".join(f"{LABELS[f['metric']]} ({f['group']})" for f in R["findings_without_ppg"]) or "none") + ".\n\n"
    # ---- camera heart rate
    S = R["sensor"]
    pc = lambda m: "-" if m["est"] is None else f"{100 * m['est']:.0f}% ({100 * m['lo']:.0f}-{100 * m['hi']:.0f})"
    nm = lambda m, d=1: "-" if m["est"] is None else f"{m['est']:.{d}f} ({m['lo']:.{d}f}-{m['hi']:.{d}f})"
    s += ("## Camera heart rate (rPPG) and pulse board, measured on raw signals\n\n"
          f"Simulated windows: 6 skin types x heart rates {S['config']['hrs']} x movement {S['config']['motions']} "
          f"x {S['config']['seeds']} repeats. 'Kept' = passed the quality check (score >= 0.5).\n\n"
          "| Skin tone | Camera HR kept | Kept within 5 bpm | Error when kept (bpm) | Wrong (>=10 bpm) but kept | Pulse board kept | SpO2 bias |\n"
          "|---|---|---|---|---|---|---|\n")
    for g in SKIN_GROUPS:
        b = S["by_skin"][g]
        s += (f"| {g} | {pc(b['camera_kept'])} | {pc(b['camera_within5_when_kept'])} | {nm(b['camera_mae_when_kept'])} | "
              f"{pc(b['camera_wrong_but_kept'])} | {pc(b['pulse_kept'])} | {nm(b['spo2_bias'], 2)} |\n")
    s += "\nCamera heart rate kept, by movement:\n\n| Skin tone | " + " | ".join(
        f"movement {m}" for m in S["config"]["motions"]) + " |\n|---|" + "---|" * len(S["config"]["motions"]) + "\n"
    for g in SKIN_GROUPS:
        s += f"| {g} | " + " | ".join(f"{100 * S['by_skin_motion'][f'{g}|{m}']['camera_kept']:.0f}%"
                                      for m in S["config"]["motions"]) + " |\n"
    s += "\nSignificant sensor gaps vs I-II: " + ("; ".join(
        f"{f['label']} {f['group']} {f['diff']:+.2f} ({f['lo']:+.2f} to {f['hi']:+.2f})" for f in R["findings_sensor"]) or "none") + ".\n\n"
    s += ("## Pulse board off: does camera heart rate keep Prodrome working for everyone?\n\n"
          "Same patients. All pulse-board measures removed; heart rate from the camera only, available and "
          "accurate per skin tone and movement as measured above.\n\n"
          "| Skin tone | Detected: all sensors | Detected: pulse off, no camera | Detected: pulse off + camera HR | "
          "AUROC: all | AUROC: pulse off | AUROC: + camera HR | False alarms/day: + camera HR |\n|---|---|---|---|---|---|---|---|\n")
    for g in GROUPINGS["skin tone"]:
        w, n, c = (R[k]["skin tone"]["groups"][g] for k in ("full", "without_ppg", "camera_only"))
        s += (f"| {g} | {_ci(w['detection'], pct=True)} | {_ci(n['detection'], pct=True)} | {_ci(c['detection'], pct=True)} | "
              f"{_ci(w['auroc'], 3)} | {_ci(n['auroc'], 3)} | {_ci(c['auroc'], 3)} | {_ci(c['false_alarms_day'])} |\n")
    s += "\nSignificant skin-tone gaps with camera heart rate only: " + (
        ", ".join(f"{LABELS[f['metric']]} ({f['group']})" for f in R["findings_camera_only"]) or "none") + ".\n\n"
    s += ("## What to do with this\n\n"
          "- Report these tables in the proposal as a core result, not an appendix.\n"
          "- Re-run `python run_fairness.py` after MIMIC/eICU training; for real data, replace Fitzpatrick type "
          "with recorded race/ethnicity and, where available, measured skin tone.\n"
          "- In the volunteer study, compare patch SpO2 with a reference by skin type (the SpO2 bias column).\n"
          "- Options if a gap is real: weight PPG by its measured quality, lean more on ECG/temperature for "
          "affected patients, calibrate per group, or collect more data from under-represented groups. "
          "Re-audit after any change.\n")
    return s


if __name__ == "__main__":
    main()
