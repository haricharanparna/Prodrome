"""Alert settings for a bed with fewer sensors: a camera and one chest temperature sensor, with no pulse board, ECG or
finger temperature sensor.

The normal settings (results.json) were tuned with every sensor. With fewer, the model's risk stays lower, so those settings
miss more sepsis. This tunes new ones on one group of simulated patients, tests them on other groups, and saves both to
results/kit_policy.json. gateway.load_policy uses that file only for beds with this sensor set and only with the model it was
tuned for, so run this again after training:

  python -m prodrome.kit_policy
"""
import argparse
import json
import os

import numpy as np

from .alerting import policy_metrics, tune_policy
from .gateway import KIT_POLICY, load_ensemble, load_policy, model_id

KEYS = ("septic_patients", "patients_detected", "patients_flagged_alert_or_review", "median_hours_warning",
        "false_alarms_per_patient_day", "reviews_per_patient_day")


def scores(ens, results, seed, n):
    """Risk scores of one simulated group as this sensor set would see it."""
    from .config import BASE_FEATURES
    from .evaluate import eval_onset
    from .fairness import camera_only_cohort
    from .model import observed_fraction, skin_band
    from .simulate import simulate_cohort
    from .train import seqs
    with open(os.path.join(results, "fairness.json")) as f:
        per_tone = json.load(f)["sensor"]["per_tone"]
    c = camera_only_cohort(simulate_cohort(n, 48, seed=seed, dark_skin_frac=0.5, age_mean=60), per_tone, seed)
    for k in ("t_periph", "t_gradient"):
        c.X[..., BASE_FEATURES.index(k)] = np.nan
    xs, y, idx = seqs(c, np.arange(n), 1, cache={})
    tone = c.demo["skin_tone"][idx[:, 0]]
    r = ens.predict(xs, quality=observed_fraction(xs), groups=[skin_band(t) for t in tone])
    return {"idx": idx, "risk": r["risk"], "spread": r["spread"], "unsure": r["abstain"], "y": y.numpy(),
            "onset": eval_onset(c), "tone": tone}


def outcome(policy, d, rows=None):
    m = slice(None) if rows is None else rows
    st = policy.apply(d["idx"][m], d["risk"][m], d["spread"][m], d["unsure"][m])
    r = policy_metrics(d["idx"][m], st, d["y"][m], d["onset"])
    return {k: round(float(r[k]), 3) for k in KEYS}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", default="results")
    ap.add_argument("--patients", type=int, default=130, help="simulated patients per group")
    ap.add_argument("--tune-seed", type=int, default=611)
    ap.add_argument("--test-seeds", type=int, nargs="+", default=[501, 502])
    a = ap.parse_args(argv)
    if a.tune_seed in a.test_seeds:
        ap.error("the test groups must be different from the tuning group")
    ens, normal = load_ensemble(os.path.join(a.results, "prodrome_ensemble.pt")), load_policy(a.results)
    d = scores(ens, a.results, a.tune_seed, a.patients)
    kit, _ = tune_policy(d["idx"], d["risk"], d["spread"], d["unsure"], d["y"], d["onset"])
    print("tuned on simulated group %d: %s" % (a.tune_seed, kit), flush=True)
    test = []
    for s in a.test_seeds:
        d = scores(ens, a.results, s, a.patients)
        row = {"seed": s, "normal_settings": outcome(normal, d), "kit_settings": outcome(kit, d),
               "kit_settings_by_skin_tone": {n: outcome(kit, d, (d["tone"] >= lo) & (d["tone"] <= hi))
                                             for n, lo, hi in (("I-II", 1, 2), ("III-IV", 3, 4), ("V-VI", 5, 6))}}
        test.append(row)
        print(json.dumps(row, indent=1), flush=True)
    out = {"sensors": "camera and chest temperature; no pulse board, ECG or finger temperature", "data": "simulated patients only",
           "model": model_id(a.results), "policy": kit.to_dict(), "tuned_on_seed": a.tune_seed, "patients_per_group": a.patients, "test": test}
    with open(os.path.join(a.results, KIT_POLICY), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
