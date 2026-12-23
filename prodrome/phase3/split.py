"""Who may be used for what in Phase 3 (PHASE3_PLAN.md, 2). Patient lists stay outside Git; split.json holds checksums.

  python -m prodrome.phase3.split --root <challenge2019 folder> --used <used_patients_c2019_run.csv>

Writes <root>/phase3_split/{train,val,final_test}.txt. Running it again with the same inputs gives the same lists, and
stops if they don't match the committed checksums. It uses only what decides who is eligible (length of stay, first
vital sign, onset), never a vital sign's value. read_part() is the only way in for Phase 3 code.
"""
import argparse
import collections
import csv
import datetime
import hashlib
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

SEED = 20261222
# Septic patients wanted per hospital (PHASE3_PLAN.md, 2). The other patients are drawn in the same proportion, so each
# part keeps its hospital's sepsis rate. The rest, and every patient used before, go to training.
FINAL_SEPTIC = {"A": 300, "B": 230}
VAL_SEPTIC = {"A": 150, "B": 80}
PARTS = ("train", "val", "final_test")
FOLDER = "phase3_split"
CHECKSUMS = Path(__file__).with_name("split.json")
MAX_HOURS = 72


def checksum(ids):
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def describe(path):
    """-> (id, hospital, status, first hour, last hour, hash of the file). Status: septic (onset inside the observed
    record), late, never, or excluded (DATA_RULES.md, 3)."""
    from ..datasets.build import _first_vital, eligible
    from ..datasets.challenge2019 import read_stay
    st = read_stay(path)
    name, hosp = os.path.splitext(os.path.basename(path))[0], os.path.basename(os.path.dirname(path))[-1]
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    if st is None or not eligible(st, st["onset_h"], MAX_HOURS):
        return name, hosp, "excluded", 0.0, 0.0, digest
    end, onset = min(st["hours"], MAX_HOURS), st["onset_h"]
    status = "never" if onset is None else "septic" if onset <= end else "late"
    return name, hosp, status, _first_vital(st["series"]), end if onset is None else min(end, onset), digest


def survey(root, workers=4):
    files = [str(p) for h in "AB" for p in sorted(Path(root, "training_set" + h).glob("p*.psv"))]
    if workers < 2:
        return [describe(f) for f in files]
    with ProcessPoolExecutor(workers) as ex:
        return list(ex.map(describe, files, chunksize=500))


def make_split(rows, used, seed=SEED, final_septic=FINAL_SEPTIC, val_septic=VAL_SEPTIC):
    """{part: ids}. Drawn separately per hospital and status, so each part has its hospital's sepsis rate."""
    parts = {p: [] for p in PARTS}
    rng = np.random.default_rng(seed)
    for hosp in "AB":
        n_septic = sum(r[1] == hosp and r[2] == "septic" for r in rows)
        for status in ("septic", "late", "never"):
            ids = sorted(r[0] for r in rows if r[1] == hosp and r[2] == status)
            new = [i for i in ids if i not in used]
            n_all = len(ids)
            new = [new[k] for k in rng.permutation(len(new))]
            nf, nv = (int(round(want[hosp] * n_all / max(n_septic, 1))) for want in (final_septic, val_septic))
            if nf + nv > len(new):
                raise SystemExit("not enough unused patients at hospital %s (%s)" % (hosp, status))
            parts["final_test"] += new[:nf]
            parts["val"] += new[nf:nf + nv]
            parts["train"] += new[nf + nv:] + [i for i in ids if i in used]
    return {k: sorted(v) for k, v in parts.items()}


def counts(rows, parts):
    where = {i: p for p, ids in parts.items() for i in ids}
    c = collections.Counter((where[r[0]], r[1], r[2]) for r in rows if r[0] in where)
    return {p: {h: {s: c[p, h, s] for s in ("septic", "late", "never")} for h in "AB"} for p in PARTS}


def read_ids(root, part):
    p = Path(root, FOLDER, part + ".txt")
    if not p.exists():
        raise SystemExit("no patient lists in %s: run python -m prodrome.phase3.split first" % p.parent)
    return p.read_text().split()


def check(root, part):
    """The ids of one part, after checking them against the committed checksum."""
    ids = read_ids(root, part)
    if checksum(ids) != json.loads(Path(CHECKSUMS).read_text())["parts"][part]["sha256"]:
        raise SystemExit("the %s list has changed since the plan was fixed (split.json)" % part)
    return ids


def read_part(root, part, open_final_test=False):
    """Ids of one part. The final test needs open_final_test=True, and every opening is written to a log."""
    if part not in PARTS:
        raise ValueError(part)
    if part == "final_test":
        if open_final_test is not True:
            raise PermissionError("the final test set is locked. It is opened once, after every choice is fixed "
                                  "(PHASE3_PLAN.md): --open-final-test")
        with open(Path(root, FOLDER, "final_test_opened.log"), "a") as f:
            f.write(datetime.datetime.now().isoformat() + "\n")
    return check(root, part)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--used", required=True, help="CSV with the patients of the early results_c2019 run (column id)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--write-checksums", action="store_true", help="fix a new split (before any training only)")
    a = ap.parse_args(argv)
    with open(a.used, newline="") as f:
        used = {r["id"] for r in csv.DictReader(f)}
    rows = survey(a.root, a.workers)
    same = [k for k, n in collections.Counter(r[5] for r in rows).items() if n > 1]
    parts = make_split(rows, used)
    if used & set(parts["final_test"]):
        raise SystemExit("used patients in the final test")
    c = counts(rows, parts)
    info = {"seed": SEED, "used_patients": {"n": len(used), "sha256": checksum(used)},
            "eligible": sum(r[2] != "excluded" for r in rows), "excluded": sum(r[2] == "excluded" for r in rows),
            "identical_files": len(same),
            "parts": {p: {"n": len(ids), "sha256": checksum(ids), "counts": c[p]} for p, ids in parts.items()}}
    if a.write_checksums:
        CHECKSUMS.write_text(json.dumps(info, indent=1) + "\n")
    elif json.loads(CHECKSUMS.read_text())["parts"] != info["parts"]:
        raise SystemExit("this split doesn't match the committed checksums (split.json): different data or used list")
    out = Path(a.root, FOLDER)
    out.mkdir(exist_ok=True)
    for p, ids in parts.items():
        (out / (p + ".txt")).write_text("\n".join(ids) + "\n")
    with open(out / "survey.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "hospital", "status", "first_h", "last_h"])
        w.writerows(r[:5] for r in rows)
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
