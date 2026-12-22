"""Combine cohorts from several hospitals into one training cohort (multi-site training).

  python -m prodrome.datasets.merge --out data/multi.npz data/c2019_A.npz:2500 data/eicu_demo_hourly.npz:0.7 \
      --rest data/eicu_rest.npz

Each input is path[:n] where n is a stay count (>= 1) or a fraction (< 1), drawn at random (fixed seed).
--rest saves the stays NOT taken from the last input, for testing on unseen patients of that hospital.
meta["source_db"] records each stay's origin.
"""
import argparse

import numpy as np

from . import load_cohort_file, save_cohort
from ..simulate import Cohort


def take(c, idx, src):
    sub = lambda d: {k: np.asarray(v)[idx] for k, v in d.items()}
    meta = {"source_db": np.full(len(idx), src)}
    for k, v in c.meta.items():
        v = np.asarray(v)
        if v.ndim and len(v) == c.n_patients:
            meta[k] = v[idx]
    return Cohort(c.X[idx], c.sqi[idx], c.y[idx], c.onset[idx], sub(c.ward), sub(c.demo), src, meta)


def concat(parts, site):
    cat = lambda get: {k: np.concatenate([get(p)[k] for p in parts]) for k in get(parts[0])
                       if all(k in get(p) for p in parts)}
    return Cohort(np.concatenate([p.X for p in parts]), np.concatenate([p.sqi for p in parts]),
                  np.concatenate([p.y for p in parts]), np.concatenate([p.onset for p in parts]),
                  cat(lambda p: p.ward), cat(lambda p: p.demo), site, cat(lambda p: p.meta))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--rest", help="save the unused stays of the last input here")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    rng = np.random.default_rng(a.seed)
    parts, rest = [], None
    for spec in a.inputs:
        path, _, n = spec.partition(":")
        c = load_cohort_file(path)
        perm = rng.permutation(c.n_patients)
        k = c.n_patients if not n else (int(float(n) * c.n_patients) if float(n) < 1 else min(int(n), c.n_patients))
        src = path.replace("\\", "/").split("/")[-1].removesuffix(".npz")
        parts.append(take(c, np.sort(perm[:k]), src))
        rest = (c, np.sort(perm[k:]), src)
        print("%s: %d of %d stays (%d septic)" % (src, k, c.n_patients, int((parts[-1].onset >= 0).sum())))
    m = concat(parts, "multi")
    save_cohort(m, a.out)
    print("saved %s: %d stays, %d septic" % (a.out, m.n_patients, int((m.onset >= 0).sum())))
    if a.rest and rest and len(rest[1]):
        r = take(*rest)
        save_cohort(r, a.rest)
        print("saved %s: %d unseen stays, %d septic" % (a.rest, r.n_patients, int((r.onset >= 0).sum())))


if __name__ == "__main__":
    main()
