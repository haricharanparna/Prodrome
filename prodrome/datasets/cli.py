"""Build a Prodrome cohort file from MIMIC-IV or eICU, then train on it.

  prodrome-mimic --source mimic --root /data/mimic-iv-3.1 --out data/mimic.npz [--max-stays 2000]
  prodrome-mimic --source eicu  --root /data/eicu-crd-2.0  --out data/eicu.npz
  prodrome-train --data data/mimic.npz --external data/eicu.npz

Keep the data/ folder out of git (it is in .gitignore): PhysioNet's agreement forbids sharing it.
"""
import argparse
import os

from . import save_cohort
from .build import assemble


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["mimic", "eicu"], required=True)
    ap.add_argument("--root", required=True, help="folder with the downloaded database files")
    ap.add_argument("--out", required=True, help="output .npz (keep it private)")
    ap.add_argument("--max-stays", type=int, help="limit for a first test run")
    ap.add_argument("--max-hours", type=int, default=72)
    a = ap.parse_args(argv)
    if a.source == "mimic":
        from .mimic import load_mimic_iv
        stays = load_mimic_iv(a.root, a.max_stays, a.max_hours)
    else:
        from .eicu import load_eicu
        stays = load_eicu(a.root, a.max_stays)
    c = assemble(stays, max_hours=a.max_hours, site=a.source)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    save_cohort(c, a.out)
    n_sep = int((c.onset >= 0).sum())
    print("saved %s: %d stays, %d with Sepsis-3 onset (%.1f%%), %d label windows"
          % (a.out, c.n_patients, n_sep, 100 * n_sep / max(c.n_patients, 1), int((c.y >= 0).sum())))


if __name__ == "__main__":
    main()
