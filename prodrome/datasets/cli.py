"""Build a Prodrome cohort file from open ICU data. No account needed; DATA_RULES.md says how it is treated.

Challenge 2019 (hospital A to train, hospital B as the external site):
  prodrome-mimic --source challenge2019 --root data/challenge2019 --sets A --out data/c2019_A.npz
  prodrome-mimic --source challenge2019 --root data/challenge2019 --sets B --out data/c2019_B.npz
  prodrome-train --data data/c2019_A.npz --external data/c2019_B.npz

The open demos, for testing only. eICU labels use antibiotics only where no culture is recorded (--abx-only):
  prodrome-mimic --source eicu  --root data/eicu-crd-demo --abx-only --out data/eicu_demo.npz
  prodrome-mimic --source mimic --root data/mimic-iv-demo --out data/mimic_demo.npz

Keep the data/ folder out of git (it is in .gitignore): it holds patient-level records.
"""
import argparse
import os

from . import save_cohort
from .build import assemble


LABEL_RULE = {
    "challenge2019": "the dataset's own Sepsis-3 labels",
    "mimic": "Sepsis-3 with Challenge 2019 time windows (antibiotic + culture). Same hospital as Challenge 2019 "
             "hospital A, so not independent; patients may overlap",
    "eicu": "Sepsis-3 with Challenge 2019 time windows (antibiotic + culture; eICU records few cultures)",
    "eicu_abx": "Sepsis-3 with Challenge 2019 time windows, but ANTIBIOTICS ONLY where no culture is recorded: "
                "the first antibiotic counts as suspected infection, a weaker label"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hourly", action="store_true",
                    help="average measurements per hour before building (match hourly training data)")
    ap.add_argument("--abx-only", action="store_true",
                    help="eICU: antibiotic alone marks suspected infection when no culture is recorded")
    ap.add_argument("--source", choices=["mimic", "eicu", "challenge2019"], required=True)
    ap.add_argument("--root", required=True, help="folder with the downloaded database files")
    ap.add_argument("--out", required=True, help="output .npz (keep it private)")
    ap.add_argument("--max-stays", type=int, help="limit for a first test run")
    ap.add_argument("--max-hours", type=int, default=72)
    ap.add_argument("--sets", default="AB", help="challenge2019 only: which hospitals (A, B or AB)")
    a = ap.parse_args(argv)
    if a.source == "mimic":
        from .mimic import load_mimic_iv
        stays = load_mimic_iv(a.root, a.max_stays, a.max_hours)
    elif a.source == "challenge2019":
        from .challenge2019 import load_challenge
        stays = load_challenge(a.root, a.sets, a.max_stays)
    else:
        from .eicu import load_eicu
        stays = load_eicu(a.root, a.max_stays, abx_only=a.abx_only)
    if a.hourly:
        from .build import to_hourly
        stays = to_hourly(stays)
    c = assemble(stays, max_hours=a.max_hours, site=a.source)
    c.meta["label_rule"] = LABEL_RULE["eicu_abx" if a.source == "eicu" and a.abx_only else a.source]
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    save_cohort(c, a.out)
    from ..evaluate import eval_onset, LATE
    n_sep, n_late = int((c.onset >= 0).sum()), int((eval_onset(c) == LATE).sum())
    print("saved %s: %d stays, %d with Sepsis-3 onset (%.1f%%; %d of them after the observed record), "
          "%d label windows\nlabels: %s"
          % (a.out, c.n_patients, n_sep, 100 * n_sep / max(c.n_patients, 1), n_late, int((c.y >= 0).sum()),
             c.meta["label_rule"]))


if __name__ == "__main__":
    main()
