"""End-to-end Prodrome experiment on simulated data.

  python run_experiment.py --quick      # ~3-5 min on a laptop CPU
  python run_experiment.py              # larger cohort, 3-member ensemble

Writes results/results.json, results/report.md and results/prodrome_ensemble.pt.
When MIMIC/eICU access arrives, replace `load_cohort` with a loader that returns a Cohort.
"""
import argparse, json, time
from pathlib import Path
import numpy as np
import torch

from prodrome.simulate import simulate_cohort
from prodrome.model import (build_inputs, make_sequences, train_ensemble, train_model, ProdromeEnsemble,
                            observed_fraction, group_attribution, distill_student, n_params, predict_logits)
from prodrome.scores import SCORES
from prodrome.evaluate import threshold_at_spec
from prodrome.config import GROUP_NAMES
from prodrome.alerting import AlertPolicy, tune_policy, policy_metrics
from prodrome.evaluate import epoch_metrics, ece, subgroups

torch.set_num_threads(4)
OUT = Path("results")


def load_cohort(args):
    a = simulate_cohort(args.patients, args.hours, seed=args.seed, site="A")
    # "external site": older, more darker-skinned patients, noisier monitoring
    b = simulate_cohort(args.patients // 3, args.hours, seed=args.seed + 99, site="B",
                        age_mean=70, dark_skin_frac=0.45, noise_scale=1.3)
    return a, b


def seqs(cohort, ix, stride, use_personal=True, cache={}):
    key = (id(cohort), use_personal)
    if key not in cache:
        cache[key] = build_inputs(cohort, use_personal)
    pg, gl = cache[key]
    xs, y, idx = make_sequences({k: v[ix] for k, v in pg.items()}, gl[ix], cohort.y[ix], stride)
    idx[:, 0] = np.asarray(ix)[idx[:, 0]]           # back to cohort patient ids
    return xs, y, idx


def ward_scores(cohort, idx):
    out = {}
    for n, f in SCORES.items():
        s = f(cohort.ward, copd=cohort.demo["copd"][:, None]) if n == "NEWS2" else f(cohort.ward)
        out[n] = s[idx[:, 0], idx[:, 1]].astype(float)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--patients", type=int, default=None)
    ap.add_argument("--hours", type=int, default=48)
    ap.add_argument("--members", type=int, default=None)
    ap.add_argument("--epochs", type=int, default=None)
    ap.add_argument("--alpha", type=float, default=0.2, help="conformal error level; higher = abstain less")
    ap.add_argument("--spec", type=float, default=0.95, help="alert threshold set at this specificity on validation")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-fa", type=float, default=0.3, help="false alarms per patient-day allowed when tuning")
    ap.add_argument("--max-reviews", type=float, default=0.5, help="'please review' flags per patient-day allowed")
    args = ap.parse_args()
    args.patients = args.patients or (240 if args.quick else 600)
    args.members = args.members or (2 if args.quick else 3)
    args.epochs = args.epochs or (3 if args.quick else 5)
    stride = 6 if args.quick else 3
    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    log = lambda m: print(f"[{time.time() - t0:6.0f}s] {m}", flush=True)

    A, B = load_cohort(args)
    rng = np.random.default_rng(args.seed)
    perm = rng.permutation(A.n_patients)                    # split BY PATIENT
    n_tr, n_va = int(0.6 * len(perm)), int(0.2 * len(perm))
    tr, va, te = perm[:n_tr], perm[n_tr:n_tr + n_va], perm[n_tr + n_va:]
    log(f"cohort A {A.n_patients} pts ({(A.onset >= 0).sum()} septic), external B {B.n_patients} pts")

    xtr, ytr, _ = seqs(A, tr, stride)
    xva, yva, iva = seqs(A, va, 1)
    xte, yte, ite = seqs(A, te, 1)
    xb, yb, ib = seqs(B, np.arange(B.n_patients), 1)
    log(f"train windows {len(ytr)}; training {args.members}-member ensemble x {args.epochs} epochs")

    ens = train_ensemble(xtr, ytr, n_members=args.members, epochs=args.epochs, verbose=True)
    ens.calibrate(xva, yva.numpy(), alpha=args.alpha)
    # plain Python floats only, so older NumPy/PyTorch (Jetson Nano) can load the checkpoint
    torch.save({"state_dicts": [m.state_dict() for m in ens.members], "a": float(ens.a), "b": float(ens.b),
                "q": {int(k): float(v) for k, v in ens.q.items()}, "alpha": float(args.alpha)},
               OUT / "prodrome_ensemble.pt", _use_new_zipfile_serialization=True)
    log("trained + calibrated")

    rv = ens.predict(xva, quality=observed_fraction(xva))
    policy, val_m = tune_policy(iva, rv["risk"], rv["spread"], rv["abstain"], yva.numpy(), A.onset,
                                args.max_fa, args.max_reviews)
    thr = policy.threshold
    results = {"config": vars(args), "threshold": thr, "policy": policy.to_dict(), "policy_validation": val_m}
    log(f"alert policy tuned on validation: {policy.to_dict()}")

    def evaluate(name, cohort, xs, y, idx):
        q = observed_fraction(xs)
        r = ens.predict(xs, quality=q)
        y = y.numpy()
        status = policy.apply(idx, r["risk"], r["spread"], r["abstain"])
        res = {"Prodrome": epoch_metrics(y, r["risk"], thr) | policy_metrics(idx, status, y, cohort.onset)}
        res["Prodrome"]["ECE"] = ece(y, r["risk"])
        no_abs = AlertPolicy(thr, policy.sustain, np.inf, policy.refractory)
        res["Prodrome, no abstention"] = epoch_metrics(y, r["risk"], thr) | policy_metrics(
            idx, no_abs.apply(idx, r["risk"], r["spread"], np.zeros(len(y), bool)), y, cohort.onset)
        res["Prodrome, threshold only"] = epoch_metrics(y, r["risk"], thr) | policy_metrics(
            idx, AlertPolicy(thr, 1).apply(idx, r["risk"], r["spread"], np.zeros(len(y), bool)), y, cohort.onset)
        zeros = np.zeros(len(y))
        for sname, s in ward_scores(cohort, idx).items():
            vs = ward_scores(A, iva)[sname]
            # ward score alerts at the score level giving the target specificity on validation
            sthr = threshold_at_spec(yva.numpy(), vs, args.spec) + 1e-9
            pol = AlertPolicy(sthr, 1)
            res[sname] = epoch_metrics(y, s, sthr) | policy_metrics(idx, pol.apply(idx, s, zeros, zeros), y, cohort.onset)
        return res, r, q, status

    results["test_siteA"], r_te, q_te, s_te = evaluate("A", A, xte, yte, ite)
    results["external_siteB"], r_b, q_b, s_b = evaluate("B", B, xb, yb, ib)
    log("evaluated site A test + external site B")

    # ablations: remove each sensor group at inference (trained with modality dropout)
    abl = {}
    from sklearn.metrics import roc_auc_score
    G = len(GROUP_NAMES) + 1
    for i, g in enumerate(GROUP_NAMES):
        drop = torch.zeros(len(yte), G, dtype=torch.bool)
        drop[:, i] = True
        abl[f"without {g}"] = roc_auc_score(yte.numpy(), ens.raw(xte, drop)[0])
    abl["full model"] = roc_auc_score(yte.numpy(), r_te["risk"])
    # personal baseline: retrain one member without personal-baseline inputs (vs one member with)
    one = train_model(xtr, ytr, epochs=args.epochs, seed=0)
    xtr_np, ytr_np, _ = seqs(A, tr, stride, use_personal=False)
    xte_np, _, _ = seqs(A, te, 1, use_personal=False)
    no_pb = train_model(xtr_np, ytr_np, epochs=args.epochs, seed=0)
    abl["single member, with personal baseline"] = roc_auc_score(yte.numpy(), predict_logits(one, xte))
    abl["single member, no personal baseline"] = roc_auc_score(yte.numpy(), predict_logits(no_pb, xte_np))
    results["ablations_AUROC"] = abl
    log("ablations done")

    # fairness on site A test + site B pooled
    def fair(cohort, y, r, idx, status, q):
        rows = {}
        for name, m in subgroups(cohort.demo, idx).items():
            if m.sum() < 50:
                continue
            rows[name] = {"n_patients": int(len(np.unique(idx[m, 0]))), "AUROC": epoch_metrics(y[m], r["risk"][m], thr)["AUROC"]} \
                | policy_metrics(idx[m], status[m], y[m], cohort.onset) | {"signal_observed": float(q[m].mean())}
        return rows
    results["fairness_siteA"] = fair(A, yte.numpy(), r_te, ite, s_te, q_te)
    results["fairness_siteB"] = fair(B, yb.numpy(), r_b, ib, s_b, q_b)

    # explanation sample: mean attribution on true-positive alerts
    att = group_attribution(ens, xte)
    tp = (r_te["risk"] >= thr) & (yte.numpy() == 1)
    results["mean_attribution_true_alerts"] = {g: float(v[tp].mean()) for g, v in att.items()}

    # edge: distilled student
    student = distill_student(ens, xtr, epochs=args.epochs)
    s_auc = roc_auc_score(yte.numpy(), predict_logits(student, xte))
    x1 = {k: v[:1] for k, v in xte.items()}
    def latency(models):
        with torch.no_grad():
            for m in models: m(x1)
            t = time.perf_counter()
            for _ in range(50):
                for m in models: m(x1)
        return (time.perf_counter() - t) / 50 * 1000
    results["edge"] = {
        "ensemble_params": sum(n_params(m) for m in ens.members), "ensemble_AUROC": abl["full model"],
        "ensemble_latency_ms_cpu": latency(ens.members),
        "student_params": n_params(student), "student_AUROC": s_auc,
        "student_latency_ms_cpu": latency([student]),
        "note": "Laptop CPU latency. Jetson numbers need TensorRT conversion on the device."}
    torch.save(student.state_dict(), OUT / "prodrome_student.pt")
    log("distilled student")

    (OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))
    (OUT / "report.md").write_text(render_report(results))
    log(f"wrote {OUT / 'report.md'}")


def _table(rows, cols):
    head = "| | " + " | ".join(cols) + " |\n|" + "---|" * (len(cols) + 1) + "\n"
    fmt = lambda v: f"{v:.3f}" if isinstance(v, float) else str(v)
    return head + "".join(f"| {k} | " + " | ".join(fmt(r.get(c, "")) for c in cols) + " |\n" for k, r in rows.items())


def render_report(R):
    cols = ["AUROC", "patients_detected", "patients_flagged_alert_or_review", "median_hours_warning",
            "median_hours_first_flag", "false_alarms_per_patient_day", "reviews_per_patient_day",
            "alert_precision", "review_precision"]
    fcols = ["n_patients", "AUROC", "patients_detected", "patients_flagged_alert_or_review",
             "false_alarms_per_patient_day", "reviews_per_patient_day", "alert_precision", "signal_observed"]
    p = R["policy"]
    s = "# Prodrome - simulated-data results\n\n"
    s += ("> **All numbers come from SIMULATED patients.** They test that the software works end to end. "
          "They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). "
          "Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).\n\n")
    s += (f"**Alert policy** (tuned on validation patients only): risk >= {p['threshold']:.3f} for {p['sustain']} "
          f"consecutive 5-min epochs; if ensemble spread > {p['max_spread'] if p['max_spread'] is None else round(p['max_spread'], 3)}, "
          f"conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for "
          f"{p['refractory'] * 5 / 60:.0f} h. Detection = ALERT in the 12 h before onset. "
          "False alarms = new ALERTs on never-septic patients.\n\n")
    for key, title in [("test_siteA", "Held-out patients, site A"), ("external_siteB", "External site B (shifted population)")]:
        s += f"## {title}\n\n" + _table(R[key], cols) + f"\nCalibration ECE {R[key]['Prodrome']['ECE']:.3f}.\n\n"
    s += "## Ablations (test AUROC)\n\n| variant | AUROC |\n|---|---|\n" + "".join(
        f"| {k} | {v:.3f} |\n" for k, v in R["ablations_AUROC"].items())
    s += "\n## Fairness audit - site A\n\n" + _table(R["fairness_siteA"], fcols)
    s += "\n## Fairness audit - site B\n\n" + _table(R["fairness_siteB"], fcols)
    s += "\n## Which sensors drove true alerts (mean risk drop when removed)\n\n" + "".join(
        f"- {g}: {v:+.3f}\n" for g, v in R["mean_attribution_true_alerts"].items())
    e = R["edge"]
    s += (f"\n## Edge model\n\nEnsemble: {e['ensemble_params']:,} params, AUROC {e['ensemble_AUROC']:.3f}, "
          f"{e['ensemble_latency_ms_cpu']:.1f} ms/inference (CPU).  \nStudent: {e['student_params']:,} params, "
          f"AUROC {e['student_AUROC']:.3f}, {e['student_latency_ms_cpu']:.1f} ms/inference (CPU).  \n{e['note']}\n")
    return s


if __name__ == "__main__":
    main()
