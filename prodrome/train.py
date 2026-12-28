"""End-to-end Prodrome experiment on simulated data.

  python tools/run_experiment.py --quick      # ~3-5 min on a laptop CPU
  python tools/run_experiment.py              # larger cohort, 3-member ensemble

Writes results/results.json, results/report.md and results/prodrome_ensemble.pt.
Real data: --data and --external take cohort files made by prodrome-mimic from open datasets (DATA_RULES.md).
"""
import argparse, json, time
from pathlib import Path
import numpy as np
import torch

from prodrome.simulate import simulate_cohort
from prodrome.model import (build_inputs, make_sequences, train_ensemble, train_model, progression_targets,
                            skin_band, PROG_LABELS,
                            observed_fraction, group_attribution, distill_student, n_params, predict_logits)
from prodrome.scores import SCORES
from prodrome.evaluate import threshold_at_spec
from prodrome.config import GROUP_NAMES
from prodrome.alerting import AlertPolicy, tune_policy, policy_metrics
from prodrome.evaluate import epoch_metrics, ece, subgroups, eval_onset, split_people, fingerprint, subjects

torch.set_num_threads(4)
OUT = Path("results")


def load_cohort(args):
    """Simulated cohorts by default. With --data (from prodrome-mimic) train on real data; --external
    gives a second database/site for external testing, otherwise a quarter of --data is held out."""
    if getattr(args, "data", None):
        from prodrome.datasets import load_cohort_file
        a = _cap(load_cohort_file(args.data), getattr(args, "max_patients", None), args.seed)
        if getattr(args, "external", None):
            nb = getattr(args, "max_external", None) or getattr(args, "max_patients", None)
            b = _cap(load_cohort_file(args.external), nb, args.seed + 7)
            if "subject_ids" in a.meta and "subject_ids" in b.meta:
                both = set(subjects(a)) & set(subjects(b))
                if both:
                    raise SystemExit("%d people are in both --data and --external: that would leak" % len(both))
            return a, b
        keep, out = split_people(a, (0.75, 0.25), np.random.default_rng(args.seed + 1))
        return a.subset(keep), a.subset(out)
    a = simulate_cohort(args.patients, args.hours, seed=args.seed, site="A")
    # "external site": older, more darker-skinned patients, noisier monitoring
    b = simulate_cohort(args.patients // 3, args.hours, seed=args.seed + 99, site="B",
                        age_mean=70, dark_skin_frac=0.45, noise_scale=1.3)
    return a, b


def external_title(site):
    """Report heading for the second cohort. MIMIC-IV comes from the same hospital as Challenge 2019 hospital A."""
    if site == "mimic":
        return ("MIMIC-IV demo: NOT an independent hospital (same hospital as Challenge 2019 hospital A; "
                "patients may overlap)")
    return "External site B (shifted population)"


def check_split(saved, now, data):
    """A saved model may only be re-evaluated on the split it was trained with. Returns the id to keep."""
    if saved is None and data:
        raise SystemExit("this model doesn't record who it was trained on, so --reuse-model could test it on its own "
                         "training patients. Retrain it.")
    if saved is not None and saved != now:
        raise SystemExit("--reuse-model: the people in training and validation have changed since this model was "
                         "trained (different data, --seed or --max-patients). Retrain, or use the original settings.")
    return saved


def _cap(cohort, n, seed):
    """Random subset of n patients (same prevalence on average), so large real cohorts fit in memory/time."""
    if not n or cohort.n_patients <= n:
        return cohort
    return cohort.subset(np.sort(np.random.default_rng(seed).choice(cohort.n_patients, n, replace=False)))


def seqs(cohort, ix, stride, use_personal=True, prog=False, cache={}):
    """Windows for patients `ix`. Returns xs, y, idx (and progression labels if prog=True)."""
    key = (id(cohort), use_personal)
    if key not in cache:
        ends = np.array([np.where(row >= 0)[0].max() if (row >= 0).any() else 0 for row in cohort.y])
        cache[key] = build_inputs(cohort, use_personal) + (progression_targets(cohort.onset, cohort.y.shape[1], ends),)
    pg, gl, r1h, pl = cache[key]
    ix = np.asarray(ix)
    xs, y, idx, pr = make_sequences({k: v[ix] for k, v in pg.items()}, gl[ix], cohort.y[ix], stride,
                                    r1h=r1h[ix], prog=pl[ix])
    idx[:, 0] = ix[idx[:, 0]]                       # back to cohort patient ids
    return (xs, y, idx, pr) if prog else (xs, y, idx)


def bands(cohort, idx):
    return [skin_band(t) for t in cohort.demo["skin_tone"][idx[:, 0]]]


def progression_metrics(probs, prog_true, idx, onset):
    """How well the model says WHEN onset will happen.
      horizon_auroc   for 2, 6 and 12 h: does P(onset within h) separate windows where onset really
                      comes within h from all others (all windows; censored ones left out)
      ece_6h          calibration of P(onset within 6 h)
      timing (septic windows in the 24 h before onset, using 'if onset happens within 24 h, when?'):
        band_accuracy, band_within_one, median_time_error_h (|predicted median time - true time|)"""
    from sklearn.metrics import roc_auc_score
    from prodrome.model import conditional_timing, PROG_EDGES
    from prodrome.evaluate import ece
    tgt = prog_true.numpy()
    cdf = np.cumsum(probs, 1)[:, :len(PROG_EDGES)]
    out = {"horizon_auroc": {}}
    for h in (2, 6, 12):
        k = PROG_EDGES.index(h)
        ok = tgt[:, k] >= 0
        if len(np.unique(tgt[ok, k])) == 2:
            out["horizon_auroc"]["%dh" % h] = float(roc_auc_score(tgt[ok, k], cdf[ok, k]))
    k6 = PROG_EDGES.index(6)
    ok6 = tgt[:, k6] >= 0
    out["ece_6h"] = float(ece(tgt[ok6, k6].astype(float), cdf[ok6, k6]))
    hours = np.where(onset[idx[:, 0]] >= 0, (onset[idx[:, 0]] - idx[:, 1]) / 12.0, np.inf)
    near = hours <= PROG_EDGES[-1]
    if near.any():
        true_band = np.searchsorted(PROG_EDGES, hours[near], side="left")
        cond = [conditional_timing(pp) for pp in probs[near]]
        k = np.array([c[0].argmax() for c in cond])
        med = np.array([c[1] if c[1] is not None else 12.0 for c in cond], float)
        out.update({"band_accuracy": float((k == true_band).mean()),
                    "band_within_one": float((np.abs(k - true_band) <= 1).mean()),
                    "median_time_error_h": float(np.median(np.abs(med - hours[near]))),
                    "chance_band_accuracy": float(np.bincount(true_band, minlength=5).max() / len(true_band)),
                    "n_windows": int(near.sum())})
    return out


def coverage_by_band(r, y, bands_):
    """Conformal coverage (true class inside the prediction set) and abstention per skin band."""
    out = {}
    b = np.asarray(bands_, dtype=object)
    covered = np.where(y == 1, r["pred_set"] != "neg", r["pred_set"] != "pos")
    for g in ("I-II", "III-IV", "V-VI"):
        m = b == g
        if m.any():
            out[g] = {"coverage": float(covered[m].mean()), "abstain": float(r["abstain"][m].mean()),
                      "coverage_septic": float(covered[m & (y == 1)].mean()) if (m & (y == 1)).any() else None}
    return out


def ward_scores(cohort, idx):
    out = {}
    for n, f in SCORES.items():
        s = f(cohort.ward, copd=cohort.demo["copd"][:, None]) if n == "NEWS2" else f(cohort.ward)
        out[n] = s[idx[:, 0], idx[:, 1]].astype(float)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Train and evaluate Prodrome (simulated or real data)")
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
    ap.add_argument("--pretrain", type=int, default=None, help="self-supervised pretraining epochs (0 = off)")
    ap.add_argument("--data", help="real cohort .npz from prodrome-mimic (default: simulated patients)")
    ap.add_argument("--reuse-model", action="store_true",
                    help="skip training: recalibrate and re-evaluate results/prodrome_ensemble.pt (minutes, not 15+); "
                         "keeps the previous ablations and edge numbers")
    ap.add_argument("--min-group-patients", type=int, default=20,
                    help="septic (and non-septic) validation patients a skin-tone group needs for its own "
                         "'I don't know' thresholds; fewer -> shared thresholds")
    ap.add_argument("--external", help="second real cohort .npz for external testing")
    ap.add_argument("--max-patients", type=int, help="real data: random subset of this many stays per cohort")
    ap.add_argument("--max-external", type=int, help="real data: cap for the external cohort (default: --max-patients)")
    ap.add_argument("--out", default="results", help="folder for the model, results.json and report.md")
    args = ap.parse_args(argv)
    global OUT
    OUT = Path(args.out)
    args.pretrain = args.pretrain if args.pretrain is not None else (1 if args.quick else 2)
    args.patients = args.patients or (240 if args.quick else 600)
    args.members = args.members or (2 if args.quick else 3)
    args.epochs = args.epochs or (3 if args.quick else 5)
    stride = 6 if args.quick else 3
    OUT.mkdir(exist_ok=True)
    t0 = time.time()
    log = lambda m: print(f"[{time.time() - t0:6.0f}s] {m}", flush=True)

    A, B = load_cohort(args)
    rng = np.random.default_rng(args.seed)
    tr, va, te = split_people(A, (0.6, 0.2, 0.2), rng)      # split BY PERSON
    split_id = fingerprint(A, tr, va)
    log(f"cohort A {A.n_patients} pts ({(A.onset >= 0).sum()} septic), external B {B.n_patients} pts")

    xtr, ytr, _, ptr = seqs(A, tr, stride, prog=True)
    xva, yva, iva, pva = seqs(A, va, 1, prog=True)
    xte, yte, ite, pte = seqs(A, te, 1, prog=True)
    xb, yb, ib, pb = seqs(B, np.arange(B.n_patients), 1, prog=True)
    log(f"train windows {len(ytr)}; {args.pretrain} pretraining epoch(s), then {args.members}-member "
        f"ensemble x {args.epochs} epochs (risk + progression)")

    if args.reuse_model:
        from prodrome.gateway import load_ensemble
        ens = load_ensemble(OUT / "prodrome_ensemble.pt")
        old_id = check_split(getattr(ens, "split_id", None), split_id, args.data)
        split_id = old_id or split_id
        log("reusing the saved model (no training)")
    else:
        ens = train_ensemble(xtr, ytr, n_members=args.members, epochs=args.epochs, verbose=True, prog=ptr,
                             pretrain_epochs=args.pretrain)
    ens.calibrate_progression(xva, pva.numpy())
    ens.calibrate(xva, yva.numpy(), alpha=args.alpha, groups=bands(A, iva), patients=iva[:, 0],
                  min_patients=args.min_group_patients)
    # plain Python floats only, so older NumPy/PyTorch (NVIDIA board) can load the checkpoint
    torch.save({"state_dicts": [m.state_dict() for m in ens.members], "a": float(ens.a), "b": float(ens.b),
                "q": {g: {int(c): float(v) for c, v in qq.items()} for g, qq in ens.q.items()},
                "alpha": float(args.alpha), "arch": {"d": 32, "layers": 2, "history": True},
                "prog_cal": ens.prog_cal, "split_id": split_id},
               OUT / "prodrome_ensemble.pt", _use_new_zipfile_serialization=True)
    log("trained + calibrated; own thresholds for: %s; support %s"
        % (", ".join(g for g in ens.q if g != "all") or "no group (shared thresholds)", ens.group_support))

    rv = ens.predict(xva, quality=observed_fraction(xva), groups=bands(A, iva))
    policy, val_m = tune_policy(iva, rv["risk"], rv["spread"], rv["abstain"], yva.numpy(), eval_onset(A),
                                args.max_fa, args.max_reviews)
    thr = policy.threshold
    results = {"config": vars(args), "threshold": thr, "policy": policy.to_dict(), "policy_validation": val_m,
               "conformal_groups": ens.group_support, "split_id": split_id, "external_source": str(B.site),
               "labels": {"A": A.meta.get("label_rule"), "B": B.meta.get("label_rule")}}
    log(f"alert policy tuned on validation: {policy.to_dict()}")

    def evaluate(name, cohort, xs, y, idx, prog=None):
        q = observed_fraction(xs)
        onset = eval_onset(cohort)                          # the same rule for every method below
        r = ens.predict(xs, quality=q, groups=bands(cohort, idx), progression=True)
        y = y.numpy()
        status = policy.apply(idx, r["risk"], r["spread"], r["abstain"])
        res = {"Prodrome": epoch_metrics(y, r["risk"], thr) | policy_metrics(idx, status, y, onset)}
        res["Prodrome"]["ECE"] = ece(y, r["risk"])
        no_abs = AlertPolicy(thr, policy.sustain, np.inf, policy.refractory)
        res["Prodrome, no abstention"] = epoch_metrics(y, r["risk"], thr) | policy_metrics(
            idx, no_abs.apply(idx, r["risk"], r["spread"], np.zeros(len(y), bool)), y, onset)
        res["Prodrome, threshold only"] = epoch_metrics(y, r["risk"], thr) | policy_metrics(
            idx, AlertPolicy(thr, 1).apply(idx, r["risk"], r["spread"], np.zeros(len(y), bool)), y, onset)
        zeros = np.zeros(len(y))
        for sname, s in ward_scores(cohort, idx).items():
            vs = ward_scores(A, iva)[sname]
            # ward score alerts at the score level giving the target specificity on validation
            sthr = threshold_at_spec(yva.numpy(), vs, args.spec) + 1e-9
            pol = AlertPolicy(sthr, 1)
            res[sname] = epoch_metrics(y, s, sthr) | policy_metrics(idx, pol.apply(idx, s, zeros, zeros), y, onset)
        if prog is not None:
            res["_progression"] = progression_metrics(r["progression"], prog, idx, cohort.onset)
        pooled = ens.predict(xs, quality=q)
        res["_uncertainty_by_skin"] = {"group_calibrated": coverage_by_band(r, y, bands(cohort, idx)),
                                       "pooled": coverage_by_band(pooled, y, bands(cohort, idx))}
        return res, r, q, status

    results["test_siteA"], r_te, q_te, s_te = evaluate("A", A, xte, yte, ite, pte)
    results["external_siteB"], r_b, q_b, s_b = evaluate("B", B, xb, yb, ib, pb)
    for site in ("test_siteA", "external_siteB"):
        results[site.replace("test_", "progression_").replace("external_", "progression_")] = results[site].pop("_progression")
        results[site.replace("test_", "uncertainty_").replace("external_", "uncertainty_")] = results[site].pop("_uncertainty_by_skin")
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
    prev = json.loads((OUT / "results.json").read_text()) if args.reuse_model and (OUT / "results.json").exists() else {}
    if args.reuse_model:                                     # keep the single-member comparisons from the last full run
        abl.update({k: v for k, v in prev.get("ablations_AUROC", {}).items() if k.startswith("single member")})
    else:
        train_single_member_ablations(abl, A, tr, te, xtr, ytr, ptr, xte, yte, stride, args)
    results["ablations_AUROC"] = abl
    log("ablations done")
    finish(results, ens, A, B, xtr, xte, yte, yb, r_te, r_b, ite, ib, s_te, s_b, q_te, q_b, thr, abl, args, prev, log)


def train_single_member_ablations(abl, A, tr, te, xtr, ytr, ptr, xte, yte, stride, args):
    """Single members, each with one ingredient removed. All else is equal: the same data, seed, training length and
    self-supervised pretraining as an ensemble member (DATA_RULES.md, 6). Variants whose inputs or network differ
    get their own pretraining of the same length."""
    from sklearn.metrics import roc_auc_score
    from prodrome.model import pretrain
    pre = lambda xs, **kw: pretrain(xs, epochs=args.pretrain, **kw) if args.pretrain else None
    base = pre(xtr)
    one = train_model(xtr, ytr, epochs=args.epochs, seed=0, prog=ptr, init=base)
    xtr_np, ytr_np, _ = seqs(A, tr, stride, use_personal=False)
    xte_np, _, _ = seqs(A, te, 1, use_personal=False)
    no_pb = train_model(xtr_np, ytr_np, epochs=args.epochs, seed=0, prog=ptr, init=pre(xtr_np))
    no_hist = train_model(xtr, ytr, epochs=args.epochs, seed=0, prog=ptr, history=False, init=pre(xtr, history=False))
    no_prog = train_model(xtr, ytr, epochs=args.epochs, seed=0, init=base)
    abl["single member"] = roc_auc_score(yte.numpy(), predict_logits(one, xte))
    abl["single member, no personal baseline"] = roc_auc_score(yte.numpy(), predict_logits(no_pb, xte_np))
    abl["single member, no long memory (1 h only)"] = roc_auc_score(yte.numpy(), predict_logits(no_hist, xte))
    abl["single member, no progression head"] = roc_auc_score(yte.numpy(), predict_logits(no_prog, xte))
    if args.pretrain:
        no_pre = train_model(xtr, ytr, epochs=args.epochs, seed=0, prog=ptr)
        abl["single member, no self-supervised pretraining"] = roc_auc_score(yte.numpy(), predict_logits(no_pre, xte))


def finish(results, ens, A, B, xtr, xte, yte, yb, r_te, r_b, ite, ib, s_te, s_b, q_te, q_b, thr, abl, args, prev, log):
    from sklearn.metrics import roc_auc_score
    # fairness on site A test + site B pooled
    def fair(cohort, y, r, idx, status, q):
        rows = {}
        for name, m in subgroups(cohort.demo, idx).items():
            if m.sum() < 50:
                continue
            rows[name] = {"n_patients": int(len(np.unique(idx[m, 0]))), "AUROC": epoch_metrics(y[m], r["risk"][m], thr)["AUROC"]} \
                | policy_metrics(idx[m], status[m], y[m], eval_onset(cohort)) | {"signal_observed": float(q[m].mean())}
        return rows
    results["fairness_siteA"] = fair(A, yte.numpy(), r_te, ite, s_te, q_te)
    results["fairness_siteB"] = fair(B, yb.numpy(), r_b, ib, s_b, q_b)

    # explanation sample: mean attribution on true-positive alerts
    att = group_attribution(ens, xte)
    tp = (r_te["risk"] >= thr) & (yte.numpy() == 1)
    results["mean_attribution_true_alerts"] = {g: float(v[tp].mean()) for g, v in att.items()}

    # edge: distilled student (kept from the last full run when reusing the model)
    if args.reuse_model and prev.get("edge"):
        results["edge"] = dict(prev["edge"], ensemble_AUROC=abl["full model"])
        (OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))
        (OUT / "report.md").write_text(render_report(results))
        log(f"wrote {OUT / 'report.md'}")
        return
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
        "note": "Laptop CPU latency. NVIDIA board numbers need TensorRT conversion on the device."}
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
    data = R["config"].get("data")
    if data:
        s = "# Prodrome - real-data results\n\n"
        s += (f"> **Real, de-identified ICU records** (`{data}`; external site `{R['config'].get('external')}`). "
              "The model sees charted vitals only (no raw waveforms). Label: sepsis onset within 6 h. "
              f"Sepsis labels: {R['config']['data']}: {(R.get('labels') or {}).get('A') or 'not recorded'}; "
              f"external: {(R.get('labels') or {}).get('B') or 'not recorded'}. "
              "Challenge 2019: Reyna et al., Crit Care Med 2020, ODbL licence. "
              "This is a research result, not a clinical validation. "
              "Baselines use the same hourly measurements.\n\n")
    else:
        s = "# Prodrome - simulated-data results\n\n"
        s += ("> **All numbers come from SIMULATED patients.** They test that the software works end to end. "
              "They say nothing about clinical performance. Label: sepsis onset within 6 h (simulated Sepsis-3-like onset). "
              "Baselines use 4-hourly ward spot checks and 12-hourly blood tests (SIRS includes WBC; NEWS2 includes oxygen and Scale 2 for COPD).\n\n")
    s += (f"**Alert policy** (tuned on validation patients only): risk >= {p['threshold']:.3f} for {p['sustain']} "
          f"consecutive 5-min epochs; if ensemble spread > {p['max_spread'] if p['max_spread'] is None else round(p['max_spread'], 3)}, "
          f"conformal set ambiguous, or signal poor, raise REVIEW instead of ALERT; no repeat alarm for "
          f"{p['refractory'] * 5 / 60:.0f} h. Detection = ALERT in the 12 h before onset. "
          "False alarms = new ALERTs on never-septic patients. Patients whose onset came after the observed record "
          "are left out of both, for every method (DATA_RULES.md, 3).\n\n")
    for key, title in [("test_siteA", "Held-out patients, site A"), ("external_siteB", external_title(R.get("external_source")))]:
        s += f"## {title}\n\n" + _table(R[key], cols) + f"\nCalibration ECE {R[key]['Prodrome']['ECE']:.3f}. " \
            f"Septic patients: {R[key]['Prodrome'].get('septic_patients', '?')}; late onsets left out: " \
            f"{R[key]['Prodrome'].get('late_onset_patients', '?')}.\n\n"
    s += ("## Progression estimate (when onset is likely)\n\n"
          f"Bands: {', '.join(PROG_LABELS)}. Septic patients, windows before onset.\n\n"
          "Survival model: P(onset within 2/4/6/12/24 h), non-decreasing, censored where the record ends, then "
          "calibrated per horizon on validation patients. Timing columns answer 'if onset happens within 24 h, when?' "
          "for septic windows in the 24 h before onset (chance = always guessing the commonest band).\n\n"
          "| Site | AUROC onset <2 h | AUROC <6 h | AUROC <12 h | Calibration error, 6 h | Band correct | "
          "Within one band | Median time error | Windows |\n|---|---|---|---|---|---|---|---|---|\n")
    for k, name in (("progression_siteA", "A (held-out)"), ("progression_siteB", "B (external)")):
        m = R.get(k) or {}
        if m:
            ha = m.get("horizon_auroc", {})
            g = lambda key: "-" if key not in ha else f"{ha[key]:.3f}"
            s += (f"| {name} | {g('2h')} | {g('6h')} | {g('12h')} | {m['ece_6h']:.3f} | {m['band_accuracy']:.0%} | "
                  f"{m['band_within_one']:.0%} | {m['median_time_error_h']:.1f} h (chance {m['chance_band_accuracy']:.0%} band) | "
                  f"{m['n_windows']} |\n")
    s += ("\n## Is \"I don't know\" equally reliable for every skin tone?\n\n"
          f"Target coverage {1 - R['config']['alpha']:.0%} (true answer inside the model's prediction set). "
          "Pooled thresholds vs thresholds calibrated per skin-tone group.\n\n"
          + "".join(f"- {g}: {v['septic_patients']} septic / {v['other_patients']} other validation patients -> "
                    f"{'own thresholds' if v['own_thresholds'] else 'shared thresholds (not enough patients)'}\n"
                    for g, v in (R.get("conformal_groups") or {}).items()) + "\n"
          "| Site | Skin tone | Coverage, pooled | Coverage, per group | Abstain, pooled | Abstain, per group |\n|---|---|---|---|---|---|\n")
    for k, name in (("uncertainty_siteA", "A"), ("uncertainty_siteB", "B")):
        u = R.get(k) or {}
        for g in ("I-II", "III-IV", "V-VI"):
            if g in u.get("pooled", {}):
                a_, b_ = u["pooled"][g], u["group_calibrated"][g]
                s += f"| {name} | {g} | {a_['coverage']:.1%} | {b_['coverage']:.1%} | {a_['abstain']:.1%} | {b_['abstain']:.1%} |\n"
    if not any((R.get(k) or {}).get("pooled") for k in ("uncertainty_siteA", "uncertainty_siteB")):
        s += "| - | not recorded in this dataset | - | - | - | - |\n"
    s += "\n"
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
