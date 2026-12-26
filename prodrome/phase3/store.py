"""Phase 3 model inputs, built and read in pieces so nothing needs the whole dataset in memory.

One row per patient and hour, at the moment that hour's values become known (DATA_RULES.md, 2). Within the hour before
it nothing changes in hourly data, so the 12-step window is stored as two steps (before, now) without losing anything;
expand() gives the model its full window back. Building again skips the pieces that already exist.
"""
import os
from pathlib import Path

import numpy as np
import torch

from ..config import BASE_FEATURES, EPOCHS_PER_HOUR as H, GROUPS, GROUP_NAMES, SEQ_LEN
from ..datasets.build import assemble
from ..datasets.challenge2019 import read_stay
from ..evaluate import eval_onset
from ..model import H_LONG, HIST_DIM, build_inputs, make_sequences, progression_targets
from ..scores import SCORES
from .split import MAX_HOURS, read_part

# The personal baseline variants compared (PHASE3_PLAN.md, 3). All are fixed before any training.
ARMS = {"current": {}, "wide": {"freeze_z": 4.0}, "open6": {"free_h": 6}, "off": {"use_personal": False}}
PIECE = 300                                                     # patients per piece
VITALS = [BASE_FEATURES.index(f) for f in ("hr", "spo2", "resp_rate", "t_core")]     # all the dataset records
WIDTHS = [(g, 3 * len(GROUPS[g])) for g in GROUP_NAMES] + [("glob", 2)]
STEP = sum(w for _, w in WIDTHS)
N_FEATURES = 2 * STEP + H_LONG * HIST_DIM


def compact(xs):
    win = np.concatenate([xs[g].numpy() for g, _ in WIDTHS], -1)
    if not (win[:, :-1] == win[:, :1]).all():
        raise ValueError("values change within the hour: these are not hourly data")
    return np.concatenate([win[:, -2], win[:, -1], xs["hist"].numpy().reshape(len(win), -1)], 1).astype(np.float32)


def expand(x):
    """(B, N_FEATURES) tensor -> the model's inputs."""
    before, now = x[:, :STEP], x[:, STEP:2 * STEP]
    win = torch.cat([before[:, None].expand(-1, SEQ_LEN - 1, -1), now[:, None]], 1)
    xs = dict(zip([g for g, _ in WIDTHS], torch.split(win, [w for _, w in WIDTHS], -1)))
    xs["hist"] = x[:, 2 * STEP:].reshape(len(x), H_LONG, HIST_DIM)
    return xs


def _save(path, write):
    """Write to a temporary name first, so a crash never leaves half a file."""
    tmp = str(path) + ".tmp"
    with open(tmp, "wb") as f:
        write(f)
    os.replace(tmp, path)


def make_piece(paths, arms=ARMS, without=(), usual=None, change=None):
    """-> (index arrays, {arm: features}) for a list of .psv files. without: vital signs to erase first.
    usual: {vital sign: value} to put in place of its every reading, at the same times.
    change: {vital sign: (hour, value)} to put in place of that one hour's reading (the page's "try it")."""
    stays = [read_stay(p) for p in paths]
    for s in stays if change else ():
        for k, (hour, value) in change.items():
            t, v = (np.asarray(a, float) for a in s["series"].get(k, ((), ())))
            t, v = np.append(t[t.astype(int) != hour], float(hour)), np.append(v[t.astype(int) != hour], float(value))
            s["series"] = dict(s["series"], **{k: (t[np.argsort(t)], v[np.argsort(t)])})
    for s in stays if without else ():
        s["series"] = {k: x for k, x in s["series"].items() if k not in without}
    for s in stays if usual else ():
        s["series"] = {k: (x[0], np.where(np.isfinite(np.asarray(x[1], float)), usual[k], np.nan)) if k in usual else x for k, x in s["series"].items()}
    c = assemble(stays, max_hours=MAX_HOURS, site="challenge2019")
    if c.n_patients != len(paths):
        raise SystemExit("some patients in the list are not eligible any more: the data rules have changed")
    hosp = np.array([os.path.basename(os.path.dirname(p))[-1] for p in paths])
    ends = np.array([np.flatnonzero(row >= 0).max() for row in c.y])
    prog = progression_targets(c.onset, c.y.shape[1], ends)
    X, index = {}, None
    for arm, kw in arms.items():
        pg, gl, r1h = build_inputs(c, **kw)
        xs, y, idx, pr = make_sequences(pg, gl, c.y, H, min_t=H + 1, r1h=r1h, prog=prog)
        X[arm] = compact(xs)
        if index is None:
            p, t = idx[:, 0], idx[:, 1]
            on = eval_onset(c)
            index = {"pid": p, "hour": t // H, "y": y.numpy().astype(np.int8), "prog": pr.numpy().astype(np.int8),
                     "quality": np.isfinite(c.X[p, t][:, VITALS]).mean(1).astype(np.float32),
                     "onset": np.where(on >= 0, on // H, on), "hosp": hosp, "id": c.meta["stay_ids"]}
            index["sbp"] = _this_hour(stays, "sbp")[p, t // H]
            for name, f in SCORES.items():
                index[name] = np.asarray(f(c.ward))[p, t].astype(np.float32)
    return index, X


def _this_hour(stays, name):
    """(patients, hours): the value in that hour's own row, NaN if it wasn't recorded then. Never carried forward."""
    out = np.full((len(stays), MAX_HOURS + 1), np.nan, np.float32)
    for p, st in enumerate(stays):
        t, v = (np.asarray(a, float) for a in st["series"].get(name, ((), ())))
        ok = (t >= 0) & (t <= MAX_HOURS)
        out[p, t[ok].astype(int)] = v[ok]
    return out


def shuffled(ids):
    """In a fixed random order, so every piece is a mix of both hospitals."""
    return [ids[k] for k in np.random.default_rng(0).permutation(len(ids))]


def build(root, out, part, arms=ARMS, open_final_test=False, max_pieces=None, log=print, ids=None):
    """ids: only these patients (the trial run); they must belong to an unlocked part."""
    if ids is None:
        ids = shuffled(read_part(root, part, open_final_test))
    d = Path(out, part)
    d.mkdir(parents=True, exist_ok=True)
    pieces = [ids[k:k + PIECE] for k in range(0, len(ids), PIECE)][:max_pieces]
    where = {i: h for h in "AB" for i in _names(root, h)}
    for k, group in enumerate(pieces):
        need = {a: kw for a, kw in arms.items() if not (d / ("%s_%03d.npy" % (a, k))).exists()}
        if not need and (d / ("index_%03d.npz" % k)).exists():
            continue
        paths = [str(Path(root, "training_set" + where[i], i + ".psv")) for i in group]
        index, X = make_piece(paths, need or {"off": ARMS["off"]})
        for a in need:
            _save(d / ("%s_%03d.npy" % (a, k)), lambda f, a=a: np.save(f, X[a]))
        _save(d / ("index_%03d.npz" % k), lambda f: np.savez_compressed(f, **index))
        log("%s: piece %d of %d" % (part, k + 1, len(pieces)))


def _names(root, hosp):
    d = Path(root, "training_set" + hosp)
    return [f[:-4] for f in os.listdir(d) if f.endswith(".psv")] if d.exists() else []


class Store:
    """One part of the built data. rows: per patient-hour arrays; patients: per patient. Features load on request."""

    def __init__(self, out, part):
        self.dir = Path(out, part)
        files = sorted(self.dir.glob("index_*.npz"))
        if not files:
            raise SystemExit("nothing built in %s" % self.dir)
        parts = []
        for f in files:
            with np.load(f) as z:
                parts.append({k: z[k] for k in z.files})
        first = np.cumsum([0] + [len(p["onset"]) for p in parts])
        for p, o in zip(parts, first):
            p["pid"] = p["pid"] + o
        self.patients = {k: np.concatenate([p[k] for p in parts]) for k in ("onset", "hosp", "id")}
        self.rows = {k: np.concatenate([p[k] for p in parts]) for k in parts[0] if k not in self.patients}
        self.start = np.cumsum([0] + [len(p["y"]) for p in parts])
        self.n_pieces = len(parts)

    def features(self, arm, k):
        return np.load(self.dir / ("%s_%03d.npy" % (arm, k)))

    def people(self, sites):
        """Which patients a training set uses. AB_small: as many as hospital A alone, drawn from both."""
        hosp = self.patients["hosp"]
        if sites == "AB_small":
            keep = np.zeros(len(hosp), bool)
            keep[np.random.default_rng(1).choice(len(hosp), int((hosp == "A").sum()), replace=False)] = True
            return keep
        return np.isin(hosp, list(sites))
