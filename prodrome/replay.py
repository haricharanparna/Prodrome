"""Six real past ICU patients (Challenge 2019, validation list only), replayed hour by hour for the Ward.

docs/REAL_WARD.md is the rule for picking them and for what may be shown. In short: a fixed seed picks 3 who got sepsis and
3 who didn't, the answer holds nothing from after the replay hour, and patient numbers never leave this file.
"""
import csv

import numpy as np

from .records import HOURS, Unavailable, data_dir

SEED = 20261224
START_H = 12                                                # the replay opens here
MIN_ONSET_H, MIN_HOURS = 12, 24


def pick(rows, val):
    """-> six rows in bed order. `rows` is the split's survey (id, hospital, status, last_h: the onset hour if septic), `val` the validation ids."""
    val, rng = set(val), np.random.default_rng(SEED)
    out = []
    for status, least in (("septic", MIN_ONSET_H), ("never", MIN_HOURS)):
        group = sorted((r for r in rows if r["id"] in val and r["status"] == status and float(r["last_h"]) >= least), key=lambda r: r["id"])
        if len(group) < 3:
            raise Unavailable("There aren't enough validation patients to pick from.")
        out += [group[i] for i in rng.permutation(len(group))[:3]]
    return [out[i] for i in rng.permutation(6)]


def chosen():
    """The six patients on this computer. Raises Unavailable if the dataset or its checked lists are missing."""
    from .phase3.split import FOLDER, check
    root = data_dir() / "challenge2019"
    if not (root / "training_setA").is_dir():
        raise Unavailable("Challenge 2019, the dataset with the real patients, isn't on this computer.")
    try:
        parts = {p: set(check(root, p)) for p in ("train", "val", "final_test")}
    except SystemExit as e:                                 # no lists, or they don't match the committed checksums
        raise Unavailable("Challenge 2019 is locked: %s" % e)
    if parts["val"] & (parts["train"] | parts["final_test"]):
        raise Unavailable("Challenge 2019 is locked: the patient lists overlap.")
    with open(str(root / FOLDER / "survey.csv"), newline="") as f:
        return root, pick(list(csv.DictReader(f)), parts["val"])
