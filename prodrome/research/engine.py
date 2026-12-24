"""Shared pieces: simulated groups with sensor faults, batch scoring, and a close look at one prediction."""
import itertools
import threading

import numpy as np
import torch

from ..alerting import AlertPolicy
from ..config import BASE_FEATURES, EPOCHS_PER_HOUR, GROUPS, GROUP_NAMES, HORIZON_H, POP_PRIOR, plausible
from ..evaluate import eval_onset
from ..gateway import LABEL, NOT_IN_KIT, Gateway
from ..model import H_LONG, build_inputs, make_sequences, observed_fraction, skin_band
from ..simulate import simulate_cohort

# Simulated groups already used to train or tune the model (train.py, kit_policy.py) or the comparison models below.
TRAIN_SEED, VAL_SEED, REF_SEED = 7001, 7002, 7003
USED_SEEDS = {0: "training the networks", 99: "the second test hospital", 611: "tuning the kit settings", TRAIN_SEED: "training the comparison models",
              VAL_SEED: "choosing thresholds", REF_SEED: "the reference group for unfamiliar inputs"}
SENSOR_COLS = {g: [BASE_FEATURES.index(f) for f in GROUPS[g]] for g in ("pulse", "temp", "breath")}
FAULTS = {"missing": "Random missing readings", "intermittent": "Readings drop out for an hour at a time", "disconnected": "Pulse board disconnected part-way",
          "noise": "Measurement noise", "motion": "Movement spoils the pulse signal", "drift": "Temperature sensor drifts upwards",
          "delay": "Readings arrive late", "poor": "Poor signal quality", "implausible": "Impossible readings"}
PLAYERS = GROUP_NAMES + ["history", "drift"]
PLAYER_NAME = {"pulse": "Pulse and oxygen", "temp": "Temperature", "breath": "Breathing and movement", "derived": "Trends", "history": "Earlier hours", "drift": "Slow drift score"}


def apply_faults(X, sqi, faults, seed=0):
    """Copies of (P, T, F) readings and (P, T, 3) quality with sensor faults added. faults: {name: level 0 to 1}.
    The simulated truth (onset, labels) is never touched or passed on."""
    X, sqi = X.copy(), sqi.copy()
    rng = np.random.default_rng(seed + 555)
    P, T, _ = X.shape
    col = BASE_FEATURES.index
    for name, level in sorted((faults or {}).items()):
        if name not in FAULTS:
            raise ValueError("unknown sensor fault: %s" % name)
        level = float(min(max(level, 0), 1))
        if level == 0:
            continue
        if name == "missing":
            for cols in SENSOR_COLS.values():
                gone = rng.random((P, T)) < level
                for c in cols:
                    X[..., c][gone] = np.nan
        elif name == "intermittent":
            block = rng.random((P, T // EPOCHS_PER_HOUR + 1)) < level
            gone = np.repeat(block, EPOCHS_PER_HOUR, 1)[:, :T]
            X[gone] = np.nan
        elif name == "disconnected":
            X[:, int((1 - level) * T):, SENSOR_COLS["pulse"]] = np.nan
        elif name == "noise":
            sd = np.array([POP_PRIOR[f][1] for f in BASE_FEATURES])
            X += rng.normal(0, 1, X.shape) * sd * 1.5 * level
        elif name == "motion":
            moving = rng.random((P, T)) < level
            X[..., col("activity")] = np.where(moving, X[..., col("activity")] + 0.3, X[..., col("activity")])
            for c in SENSOR_COLS["pulse"]:
                X[..., c][moving] = np.nan
        elif name == "drift":
            rise = np.linspace(0, 2 * level, T)
            X[..., col("t_core")] += rise
            X[..., col("t_gradient")] += rise
        elif name == "delay":
            k = int(round(level * EPOCHS_PER_HOUR))
            if k:
                X[:, k:] = X[:, :-k].copy()
                X[:, :k] = np.nan
        elif name == "poor":
            sqi *= 1 - level
            for i, cols in enumerate(SENSOR_COLS.values()):
                for c in cols:
                    X[..., c][sqi[..., i] < 0.5] = np.nan
        elif name == "implausible":
            hit = rng.random((P, T)) < 0.3 * level
            for f, v in (("hr", 400.0), ("spo2", 5.0), ("resp_rate", 150.0), ("t_core", 60.0)):
                X[..., col(f)][hit] = v
    return plausible(X), sqi


def cohort(seed, patients, hours=48, faults=None, kit=False, overrides=None, **kw):
    c = simulate_cohort(patients, hours, seed=seed, overrides=overrides, **kw)
    c.X, c.sqi = apply_faults(c.X, c.sqi, faults, seed)
    if kit:                                                 # the demo ward's sensors: no finger temperature
        for f in NOT_IN_KIT:
            c.X[..., BASE_FEATURES.index(f)] = np.nan
    return c


def relabel(c, horizon):
    """1 = sepsis starts within `horizon` hours; -1 = already started (left out)."""
    T = c.X.shape[1]
    y = np.zeros((c.n_patients, T), int)
    for p in np.where(c.onset >= 0)[0]:
        y[p, max(0, c.onset[p] - int(horizon * EPOCHS_PER_HOUR)):c.onset[p]] = 1
        y[p, c.onset[p]:] = -1
    return y


def windows(c, stride=3, horizon=HORIZON_H, personal=True):
    y = c.y if horizon == HORIZON_H else relabel(c, horizon)
    pg, gl, r1h = build_inputs(c, personal)
    xs, yy, idx = make_sequences(pg, gl, y, stride, r1h=r1h)
    return xs, yy.numpy().astype(int), idx


def variant(xs, name):
    """Inputs with one ingredient taken away. The networks are not retrained."""
    n, G = xs["glob"].shape[0], len(GROUP_NAMES) + 1
    drop = torch.zeros(n, G, dtype=torch.bool)
    xs = dict(xs)
    if name.startswith("no_") and name[3:] in GROUP_NAMES:
        drop[:, GROUP_NAMES.index(name[3:])] = True
    elif name.startswith("only_"):
        drop[:, :-1] = True
        drop[:, GROUP_NAMES.index(name[5:])] = False
    elif name in ("no_history", "latest_only"):
        xs["hist"] = torch.zeros_like(xs["hist"])
    if name == "latest_only":
        for g in GROUP_NAMES + ["glob"]:
            xs[g] = xs[g][:, -1:].expand(-1, xs[g].shape[1], -1).contiguous()
    return xs, drop


def member_risks(ens, xs, drop=None):
    """(members, windows): each network's own risk on the ensemble's calibrated scale."""
    from ..model import predict_logits
    return np.stack([ens.prob_from_logit(predict_logits(m, xs, drop)) for m in ens.members])


def scaled(policy, stride):
    """The same alert rules when only every `stride`-th epoch is scored."""
    return AlertPolicy(policy.threshold, max(1, int(round(policy.sustain / float(stride)))), policy.max_spread, max(1, int(round(policy.refractory / float(stride)))))


# ------------------------------------------------------------------ unfamiliar inputs
_ref, _ref_lock = {}, threading.Lock()


def _flat(xs):
    """Latest personal z of every feature, plus drift: what the "unfamiliar input" check looks at."""
    z = [xs[g][:, -1, len(GROUPS[g]):2 * len(GROUPS[g])] for g in GROUP_NAMES]
    pop = [xs[g][:, -1, :len(GROUPS[g])] for g in GROUP_NAMES]
    return torch.cat(z + pop + [xs["glob"][:, -1]], 1).numpy().astype(float)


def familiarity(xs, kit=True):
    """Percent of reference windows that are less unusual than each window (Mahalanobis distance to simulated patients like
    those the networks learned from). 99 or more = unlike the training data."""
    with _ref_lock:
        if kit not in _ref:
            r, _, _ = windows(cohort(REF_SEED, 80, kit=kit), 6)
            A = _flat(r)
            mu = A.mean(0)
            inv = np.linalg.pinv(np.cov(A.T) + 1e-3 * np.eye(A.shape[1]))
            _ref[kit] = (mu, inv, np.sort(np.einsum("ij,jk,ik->i", A - mu, inv, A - mu)))
    mu, inv, d0 = _ref[kit]
    d = _flat(xs) - mu
    return 100.0 * np.searchsorted(d0, np.einsum("ij,jk,ik->i", d, inv, d)) / len(d0)


# ------------------------------------------------------------------ one patient, kept whole for inspection
def run_patient(ens, policy, hours, seed, overrides=None, faults=None, reset_hour=None):
    """One simulated patient through the bedside gateway. Returns (records, info, kept) with kept = the exact model inputs."""
    from ..config import EPOCH_MIN
    from ..simulate import CONDITIONS, MEDS, SOURCES
    c = simulate_cohort(1, hours, seed=seed, overrides=dict(overrides or {}))
    X, sqi = apply_faults(c.X, c.sqi, faults, seed)
    tone = int(c.demo["skin_tone"][0])
    gw = Gateway(ens, policy, defer=True, patient={"skin_tone": tone})
    recs = []
    for t in range(X.shape[1]):
        if reset_hour is not None and t == int(reset_hour * EPOCHS_PER_HOUR):
            gw.reset_baseline()
        recs.append(gw.ingest_features({f: float(X[0, t, i]) for i, f in enumerate(BASE_FEATURES) if f not in NOT_IN_KIT and np.isfinite(X[0, t, i])},
                                       dict(zip(("pulse", "temp", "breath"), sqi[0, t].astype(float)))))
    kept = {"t": np.array([r[0]["t_hours"] for r in gw.pending]), "xs": {k: torch.cat([r[1][k] for r in gw.pending]) for k in gw.pending[0][1]},
            "band": gw.band}
    gw.finalize()
    src = int(c.demo["source"][0])
    info = {"onset_hours": float(c.onset[0] * EPOCH_MIN / 60.0) if c.onset[0] >= 0 else None, "age": float(c.demo["age"][0]), "sex": int(c.demo["sex"][0]),
            "skin_tone": tone, "bmi": float(c.demo["bmi"][0]), "source": SOURCES[src] if src >= 0 else None,
            "conditions": [k for k in CONDITIONS if c.demo[k][0]], "medications": [k for k in MEDS if c.demo[k][0]],
            "ward": {k: np.asarray(v[0]).tolist() for k, v in c.ward.items()}}
    return recs, info, kept


def shapley(value, players):
    """Exact Shapley values of a set function given as {frozenset: number}."""
    from math import factorial
    n, out = len(players), {}
    for p in players:
        rest = [q for q in players if q != p]
        out[p] = sum(factorial(k) * factorial(n - k - 1) / factorial(n) * (value[frozenset(s) | {p}] - value[frozenset(s)])
                     for k in range(n) for s in itertools.combinations(rest, k))
    return out


def _repeat(xs, n):
    return {k: v.expand(n, *v.shape[1:]).clone() for k, v in xs.items()}


def _coalitions(ens, x):
    """Risk for every on/off combination of the four input groups, the earlier hours and the drift score (64 of them)."""
    sets = [frozenset(s) for k in range(len(PLAYERS) + 1) for s in itertools.combinations(PLAYERS, k)]
    b = _repeat(x, len(sets))
    drop = torch.zeros(len(sets), len(GROUP_NAMES) + 1, dtype=torch.bool)
    for i, s in enumerate(sets):
        for j, g in enumerate(GROUP_NAMES):
            drop[i, j] = g not in s
        if "history" not in s:
            b["hist"][i] = 0
        if "drift" not in s:                                # as if nothing had drifted
            b["glob"][i] = 0
            b["hist"][i, :, -2] = 0
    logit = ens.raw(b, drop)[0]
    return dict(zip(sets, ens.prob_from_logit(logit))), dict(zip(sets, ens.a * logit + ens.b))


def _without(x, f):
    """The same input as if vital sign f had not been read in the last hour."""
    y = {k: v.clone() for k, v in x.items()}
    for g in GROUP_NAMES:
        if f in GROUPS[g]:
            i, n = GROUPS[g].index(f), len(GROUPS[g])
            for k in (i, n + i, 2 * n + i):
                y[g][..., k] = 0
    return y


def investigate(ens, policy, kept, recs, t, seed=0):
    """Everything behind the prediction at hour t."""
    i = int(np.argmin(np.abs(kept["t"] - t)))
    x = {k: v[i:i + 1] for k, v in kept["xs"].items()}
    out = ens.predict(x, quality=observed_fraction(x), groups=[kept["band"]])
    base, rec = float(out["risk"][0]), next(r for r in recs if abs(r["t_hours"] - kept["t"][i]) < 1e-6)
    members = member_risks(ens, x)[:, 0]
    risk_of, logit_of = _coalitions(ens, x)
    full = frozenset(PLAYERS)
    pairs = []
    for a, b in itertools.combinations(PLAYERS, 2):
        pairs.append({"a": PLAYER_NAME[a], "b": PLAYER_NAME[b], "effect": float(logit_of[full] - logit_of[full - {a}] - logit_of[full - {b}] + logit_of[full - {a, b}])})
    risk = lambda z, d=None: float(ens.prob_from_logit(ens.raw(z, d)[0])[0])
    vital = [{"feature": f, "name": LABEL[f], "without": risk(_without(x, f)), "observed": bool(rec["features"].get(f) is not None)} for f in BASE_FEATURES if f not in NOT_IN_KIT]
    hours = []                                              # which earlier hours mattered
    for k in range(H_LONG):
        if x["hist"][0, k, -1] > 0.5:
            y = {q: v.clone() for q, v in x.items()}
            y["hist"][0, k] = 0
            hours.append({"hours_ago": k + 1, "effect": base - risk(y)})
    memory = []                                             # shorter memory
    for keep in (0, 1, 3, 6, 12):
        y = {q: v.clone() for q, v in x.items()}
        y["hist"][0, keep:] = 0
        memory.append({"hours": keep, "risk": risk(y)})
    rng, noise = np.random.default_rng(seed), []
    for sd in (0.1, 0.25, 0.5, 1.0):
        b = _repeat(x, 60)
        for g in GROUP_NAMES:
            n = len(GROUPS[g])
            e = torch.tensor(rng.normal(0, sd, tuple(b[g].shape[:2]) + (n,)), dtype=torch.float32) * b[g][..., 2 * n:]
            b[g][..., :n] += e
            b[g][..., n:2 * n] += e
        p = ens.prob_from_logit(ens.raw(b)[0])
        noise.append({"sd": sd, "low": float(np.quantile(p, .05)), "median": float(np.median(p)), "high": float(np.quantile(p, .95)),
                      "changed": float(np.mean((p >= policy.threshold) != (base >= policy.threshold)))})
    near = slice(max(0, i - EPOCHS_PER_HOUR), i + 1)
    last_hour = ens.prob_from_logit(ens.raw({k: v[near] for k, v in kept["xs"].items()})[0])
    fam = float(familiarity(x)[0])
    learned = min(1.0, kept["t"][i] / 24.0)
    lim = []
    if fam >= 99:
        lim.append("This input is unlike the simulated patients the networks learned from.")
    if members.max() - members.min() > 0.25:
        lim.append("The networks give clearly different answers.")
    if float(observed_fraction(x)[0]) < 0.6:
        lim.append("Many readings from the last hour are missing.")
    if kept["t"][i] < 6:
        lim.append("Prodrome has watched this patient for less than 6 hours, so their normal is a rough guess.")
    return {"t": float(kept["t"][i]), "risk": base, "threshold": policy.threshold, "status": rec["status"], "reason": str(out["reason"][0]),
            "members": [float(m) for m in members], "spread": float(out["spread"][0]), "max_spread": policy.max_spread, "set": str(out["pred_set"][0]),
            "observed": float(observed_fraction(x)[0]), "familiarity": fam, "baseline_age_h": float(kept["t"][i]), "baseline_learned": learned,
            "stability": float(np.std(last_hour)), "shapley": [{"name": PLAYER_NAME[k], "value": float(v)} for k, v in shapley(risk_of, PLAYERS).items()],
            "nothing": float(risk_of[frozenset()]), "pairs": sorted(pairs, key=lambda q: -abs(q["effect"]))[:6],
            "without": [{"name": PLAYER_NAME[p], "risk": float(risk_of[full - {p}])} for p in PLAYERS], "vitals": vital, "hours": hours, "memory": memory, "noise": noise,
            "readings": [{"feature": f, "name": LABEL[f], "value": rec["features"].get(f), "z": rec["z"][f], "normal": rec["normal"][f], "sd": rec["sd"][f],
                          "population": list(POP_PRIOR[f])} for f in BASE_FEATURES if f not in NOT_IN_KIT],
            "quality": rec["sqi"], "limits": lim}


def score(ens, c, stride=3, horizon=HORIZON_H, personal=True):
    xs, y, idx = windows(c, stride, horizon, personal)
    tone = c.demo["skin_tone"][idx[:, 0]]
    q = observed_fraction(xs)
    r = ens.predict(xs, quality=q, groups=[skin_band(t) for t in tone])
    return {"xs": xs, "y": y, "idx": idx, "risk": r["risk"], "spread": r["spread"], "unsure": r["abstain"], "quality": q, "onset": eval_onset(c)}
