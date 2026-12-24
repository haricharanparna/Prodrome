"""Version 2 (VERSION2_PLAN.md): inputs, cross-validation, alert settings, REVIEW, the choice between versions, and the one
validation run. Never opens the final test. Every step saves its work and is skipped when it is already there.

  python -m prodrome.phase3.v2 trial --root <challenge2019> --out <folder>      everything on 300 training patients
  python -m prodrome.phase3.v2 all   --root <challenge2019> --built <version 1 folder> --out <folder> --results <new folder>

The results folder gets group results only: no patient, no patient ID.
"""
import argparse
import itertools
import json
import time
from pathlib import Path

import numpy as np

from .. import inputs as I
from ..datasets.challenge2019 import read_stay
from . import metrics as M, run as R, simple as S
from .store import Store, _save

K = 5
SEEDS = range(5)
RATES = {"0.5": 0.5, "1.0": 1.0, "NEWS2": None}                 # None: NEWS2 at 5 or more, on the same patients
MARGIN, TIE = 0.01, 0.002
GAINS = ("change", "variation", "combined", "person")
KINDS = ("lr", "gbm", "average")                                # simplest first: wins a tie
SUSTAIN, QUIET, WORSE = (1, 2, 3), (4, 8, 12), np.log(1.5)
RATIOS = (1 / 4, 1 / 3, 1 / 2, 2 / 3)
LOW_SBP, DRAWS, BOOT = 100, 200, 1000
NEWS2_LIMIT = 5


def jsave(path, obj):
    _save(path, lambda f: f.write(json.dumps(obj, indent=1, default=float).encode()))
    return json.loads(Path(path).read_text())


# ------------------------------------------------------------------ inputs
def build(root, st, out, part, log=print):
    """Windows, inputs and signal problems for every row of a Store, through prodrome/inputs.py."""
    d = Path(out, part)
    if (d / "done").exists():
        return
    d.mkdir(parents=True, exist_ok=True)
    n = len(st.rows["y"])
    ends = np.append(np.flatnonzero(np.diff(st.rows["pid"])) + 1, n)
    X, W = np.zeros((n, len(I.COLUMNS)), np.float32), np.zeros((n, len(I.VITALS), I.STEPS), np.float32)
    bad, a = np.zeros((n, 3), bool), 0                          # missing, impossible, frozen
    for b in ends:
        p = st.rows["pid"][a]
        s = read_stay(str(Path(root, "training_set" + st.patients["hosp"][p], st.patients["id"][p] + ".psv")))
        h = st.rows["hour"][a:b]
        W[a:b] = I.window(s["series"], h)
        X[a:b] = I.from_window(W[a:b], s["age"], s["sex"])
        for i, now in enumerate(h):
            for v in I.problems(s["series"], now).values():
                bad[a + i, ("missing", "impossible", "frozen").index(v)] = True
        a = b
    for name, v in (("X", X), ("W", W), ("bad", bad)):
        _save(d / (name + ".npy"), lambda f, v=v: np.save(f, v))
    (d / "done").write_text("ok")
    log("%s: inputs ready, %d patient-hours" % (part, n))


class Part:
    def __init__(self, st, folder, root=None):
        self.st, self.rows, self.pts = st, st.rows, st.patients
        self.y, self.pid = st.rows["y"], st.rows["pid"]
        self.hosp = st.patients["hosp"][self.pid]
        self.X, self.W, self.bad = (np.load(Path(folder, n + ".npy"), mmap_mode="r" if n == "W" else None) for n in ("X", "W", "bad"))
        self.days = np.bincount(self.pid, minlength=len(st.patients["onset"])) / 24


# ------------------------------------------------------------------ models
def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def fit(kind, X, y, seed):
    if kind == "gbm":
        return R.boosting(R.GBM_LEAVES[0], seed).fit(X, y)
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=1000)).fit(X, y)


def fold_auroc(y, s, fold, fs):
    return [float(M.Ranking(y[fold == f], s[fold == f], np.zeros((fold == f).sum(), int))()[0]) for f in fs]


class Pairs:
    """AUROC of one fold under any patient weights, fast: how often a row of sick patient p outranks one of patient q."""

    def __init__(self, y, s, pid, n):
        o = np.argsort(s, kind="stable")
        s, y, pid = s[o], y[o], pid[o]
        pos = np.flatnonzero(y == 1)
        self.who = np.unique(pid[pos])
        at = np.searchsorted(self.who, pid[pos])
        neg = y == 0
        self.K = np.zeros((len(self.who), n), np.float32)
        lo, hi = np.searchsorted(s, s[pos], "left"), np.searchsorted(s, s[pos], "right")
        for i in range(len(pos)):
            below = np.bincount(pid[:lo[i]][neg[:lo[i]]], minlength=n)
            tied = np.bincount(pid[lo[i]:hi[i]][neg[lo[i]:hi[i]]], minlength=n)
            self.K[at[i]] += below + tied / 2
        self.pos, self.neg = np.bincount(at, minlength=len(self.who)), np.bincount(pid[neg], minlength=n)

    def __call__(self, w):
        a = w[self.who]
        return float(a @ (self.K @ w) / max((a @ self.pos) * (self.neg @ w), 1e-9))


def auroc_gain(d, s1, s2, fold, fs, n_boot=BOOT):
    """s1 minus s2: AUROC averaged over folds, per fold, and the patient-level interval."""
    n, pairs = len(d.pts["onset"]), []
    for f in fs:
        m = fold == f
        pairs.append([Pairs(d.y[m], s[m], d.pid[m], n) for s in (s1, s2)])
    one = np.ones(n)
    each = [a(one) - b(one) for a, b in pairs]
    boot = [np.mean([a(w) - b(w) for a, b in pairs]) for w in M.resamples(d.pts["hosp"], n_boot)]
    return {"gain": float(np.mean(each)), "per_fold": each, "ci95": M.interval(boot)}


class Fits:
    """Out-of-fold scores. A model trained without folds {i, j} scores both, and is trained once."""

    def __init__(self, d, fold, folder, use=None, log=print):
        self.d, self.fold, self.dir, self.log = d, fold, Path(folder), log
        self.use = np.ones(len(fold), bool) if use is None else use
        self.dir.mkdir(parents=True, exist_ok=True)

    def cols(self, groups):
        return self.d.X[:, I.columns(groups)]

    def scores(self, groups, kind, seed, out):
        """out: folds left out of training. -> scores for the rows in those folds, NaN elsewhere."""
        name = "%s_%s_s%d_without%s.npy" % ("+".join(g[:4] for g in groups), kind, seed, "".join(map(str, sorted(out))))
        held = np.isin(self.fold, list(out)) & self.use
        full = np.full(len(self.fold), np.nan)
        if not (self.dir / name).exists():
            X = self.cols(groups)
            m = fit(kind, X[~held & self.use], self.d.y[~held & self.use], seed)
            s = m.decision_function(X[held]).astype(np.float32)
            _save(self.dir / name, lambda f: np.save(f, s))
            self.log("  " + name[:-4])
        full[held] = np.load(self.dir / name)
        return full

    def oof(self, groups, kind, fs, outer=(), seeds=(0,)):
        """Scores for the rows in folds fs, each from models trained without that fold and without `outer`."""
        s = np.full(len(self.fold), np.nan)
        for f in fs:
            m = (self.fold == f) & self.use
            s[m] = np.mean([self.scores(groups, kind, sd, {f, *outer})[m] for sd in seeds], 0)
        return s


class OldFits(Fits):
    """Version 1's inputs: the same class, other columns."""

    def cols(self, groups):
        return self.old


def platt(z, y):
    a, b = M.fit_platt(y, z)
    return a, b


def choose_recipe(F, fs, outer=(), log=print):
    """Groups, then model, using only the folds fs. -> the recipe and every test behind it."""
    d, m = F.d, np.isin(F.fold, list(fs)) & F.use
    need = len(fs) - 1
    base = F.oof(["base"], "gbm", fs, outer)
    auc = lambda s: float(np.mean(fold_auroc(d.y[m], s[m], F.fold[m], fs)))
    sub = Sub(d, m)
    tests, keep, alone = {}, [], {}
    for g in GAINS + (I.NEVER_USED,):
        s = F.oof(["base", g], "gbm", fs, outer)
        t = auroc_gain(sub, s[m], base[m], F.fold[m], fs)
        alone[g] = t["auroc"] = auc(s)
        t["kept"] = bool(g != I.NEVER_USED and sum(x > 0 for x in t["per_fold"]) >= need and t["ci95"][0] > 0)
        tests[g] = t
        keep += [g] if t["kept"] else []
    groups = ["base"] + keep
    if len(keep) > 1:
        both, best = auc(F.oof(groups, "gbm", fs, outer)), max(keep, key=alone.get)
        tests["all kept together"] = {"auroc": both}
        if alone[best] > both:
            groups = ["base", best]
    z = {k: F.oof(groups, k, fs, outer) for k in ("lr", "gbm")}
    cal = {k: platt(z[k][m], d.y[m]) for k in z}
    got = {k: auc(z[k]) for k in z}
    got["average"] = auc(sum(cal[k][0] * z[k] + cal[k][1] for k in z) / 2)
    kind = next(k for k in KINDS if got[k] >= max(got.values()) - TIE)
    return {"groups": groups, "kind": kind, "base_auroc": auc(base), "group_tests": tests, "model_auroc": got, "platt": cal}


class Sub:
    """The rows in a mask, for functions that take a Part."""

    def __init__(self, d, m):
        self.y, self.pid, self.pts = d.y[m], d.pid[m], d.pts


def blend(recipe, get):
    """get(kind) -> raw scores. One score on the log-odds scale."""
    ks = ("lr", "gbm") if recipe["kind"] == "average" else (recipe["kind"],)
    return sum(recipe["platt"][k][0] * get(k) + recipe["platt"][k][1] for k in ks) / len(ks)


def seeds_of(kind):
    return (0,) if kind == "lr" else tuple(SEEDS)


# ------------------------------------------------------------------ alert settings
def in_a_row(pid, above):
    """How many hours in a row, up to and including this one."""
    n = np.arange(len(above))
    start = np.r_[True, pid[1:] != pid[:-1]] | ~above
    last = np.maximum.accumulate(np.where(start, n, 0))
    return np.where(above, n - last + above[last], 0)


def is_rising(pid, s):
    out = np.zeros(len(s), bool)
    out[3:] = (pid[3:] == pid[:-3]) & (s[3:] > s[:-3])
    return out


def alerts(pid, s, k, quiet, worse):
    """k: rows that qualify, in order. -> rows where a call is made. A new call within the quiet time needs a worse score."""
    out, p0, k0, s0 = [], -1, 0, 0.0
    for i, p, v in zip(k.tolist(), pid[k].tolist(), s[k].tolist()):
        if p != p0 or i - k0 >= quiet or v >= s0 + worse:
            out.append(i)
            p0, k0, s0 = p, i, v
    return np.array(out, int)


def tally(d, rows, kind=None):
    """-> per patient: number of calls, and hours of warning of the earliest ALERT in the 12 hours before onset."""
    n, pid = len(d.pts["onset"]), d.pid[rows]
    before = d.pts["onset"][pid] - d.rows["hour"][rows]
    ok = (d.pts["onset"][pid] >= 0) & (before <= M.WINDOW_H) & (before > 0)
    lead = np.zeros(n, np.int16)
    np.maximum.at(lead, pid[ok], before[ok].astype(np.int16))
    return np.bincount(pid, minlength=n).astype(np.int16), lead


class Table:
    """Every alert setting tried on one score: calls and warning per patient."""

    def __init__(self, d, s, cuts, worse):
        self.d, self.s, self.worse = d, s, worse
        rise = is_rising(d.pid, s)
        self.settings, calls, leads = [], [], []
        for c in cuts:
            run = in_a_row(d.pid, s >= c)
            for n, up in itertools.product(SUSTAIN, (False, True)):
                k = np.flatnonzero((run >= n) & (rise | (not up)))
                for q in QUIET:
                    a, b = tally(d, alerts(d.pid, s, k, q, worse))
                    self.settings.append({"threshold": float(c), "hours_in_a_row": n, "rising": up, "quiet_h": q})
                    calls.append(a)
                    leads.append(b)
        self.calls, self.leads = np.array(calls), np.array(leads)

    def choose(self, people, limit):
        """The setting with the most sepsis patients caught within the limit, on these patients."""
        o = self.d.pts["onset"]
        never, sick = people & (o == M.NEVER), people & (o >= 0)
        rate = self.calls[:, never].sum(1) / max(self.d.days[never].sum(), 1e-9)
        lead = self.leads[:, sick]
        got = (lead > 0).mean(1)
        ok = np.flatnonzero(rate <= limit)
        if not len(ok):
            return None
        mid = np.array([np.median(x[x > 0]) if (x > 0).any() else 0 for x in lead[ok]])
        return int(ok[np.lexsort((-rate[ok], mid, got[ok]))[-1]])


def cuts_for(s):
    return np.unique(np.quantile(s, 1 - np.geomspace(0.4, 0.0005, 30)))


def news2_rate(d, people):
    """Calls per day of NEWS2 at 5 or more: the usual rule, with 4 quiet hours."""
    c = M.calls(d.pid, d.rows["NEWS2"], np.zeros(len(d.y), bool), NEWS2_LIMIT)
    a, b = tally(d, np.flatnonzero(c == 1))
    never = people & (d.pts["onset"] == M.NEVER)
    return a[never].sum() / max(d.days[never].sum(), 1e-9), a, b


def crossfit(d, s, pfold, people, make_cuts=cuts_for, worse=WORSE, calibrate=True, log=print, table=None):
    """Settings for each fold from the other folds. -> {rate: (calls, warning) per patient, settings per fold}, risks."""
    n = len(d.pts["onset"])
    out = {r: {"calls": np.zeros(n, np.int16), "lead": np.zeros(n, np.int16), "settings": []} for r in RATES}
    prob = np.full(len(s), np.nan)
    for f in range(K):
        rest, mine = people & (pfold != f), people & (pfold == f)
        rr = rest[d.pid]
        z = s
        if calibrate:
            a, b = platt(s[rr], d.y[rr])
            z = np.where(np.isfinite(s), a * s + b, -99.0)
            prob[mine[d.pid]] = sigmoid(z[mine[d.pid]])
        t = Table(d, z, make_cuts(z[rr]), worse) if calibrate or table is None else table
        table = None if calibrate else t
        for r, limit in RATES.items():
            i = t.choose(rest, news2_rate(d, rest)[0] if limit is None else limit)
            out[r]["settings"].append(None if i is None else t.settings[i])
            if i is not None:
                out[r]["calls"][mine], out[r]["lead"][mine] = t.calls[i, mine], t.leads[i, mine]
    return out, prob


def final_settings(d, s, people, make_cuts=cuts_for, worse=WORSE, calibrate=True):
    """The same choices once, on all these patients: what validation and the final test use."""
    rr = people[d.pid]
    a, b = platt(s[rr], d.y[rr]) if calibrate else (1.0, 0.0)
    z = np.where(np.isfinite(s), a * s + b, -99.0)
    t = Table(d, z, make_cuts(z[rr]), worse)
    out = {}
    for r, limit in RATES.items():
        i = t.choose(people, news2_rate(d, people)[0] if limit is None else limit)
        out[r] = None if i is None else t.settings[i]
    return {"platt": [a, b], "settings": out}


def apply(d, z, setting, worse):
    if setting is None:
        n = len(d.pts["onset"])
        return np.zeros(0, int), np.zeros(n, np.int16), np.zeros(n, np.int16)
    k = (in_a_row(d.pid, z >= setting["threshold"]) >= setting["hours_in_a_row"]) & (is_rising(d.pid, z) | (not setting["rising"]))
    at = alerts(d.pid, z, np.flatnonzero(k), setting["quiet_h"], worse)
    return (at, *tally(d, at))


def whole_numbers(s):
    return np.arange(1, int(max(s.max(), 1)) + 1).astype(float)


# ------------------------------------------------------------------ measuring
def share(w, c):
    return (w * (c["lead"] > 0)).sum() / max(w.sum(), 1e-9)


def sites(d, people):
    return {"A and B": people} | {h: people & (d.pts["hosp"] == h) for h in np.unique(d.pts["hosp"][people])}


def outcome(d, got, people, n_boot=BOOT, pairs=()):
    """got: {name: {"calls", "lead"}} -> caught, calls and warning with intervals, per hospital, and differences in caught."""
    out, o = {}, d.pts["onset"]
    boots = list(M.resamples(d.pts["hosp"], n_boot))
    for where, here in sites(d, people).items():
        sick, never = (here & (o >= 0)).astype(float), (here & (o == M.NEVER)).astype(float)
        res = {"septic": int(sick.sum()), "never": int(never.sum())}
        for name, c in got.items():
            hit, days = (c["lead"] > 0).astype(float), d.days
            ci = lambda f: {"value": float(f(np.ones(len(o)))), "ci95": M.interval([f(w) for w in boots])}
            lead = c["lead"][(sick > 0) & (c["lead"] > 0)]
            res[name] = {"caught": ci(lambda w: (w * sick) @ hit / max((w * sick).sum(), 1e-9)),
                         "calls_per_day": ci(lambda w: (w * never) @ c["calls"] / max((w * never) @ days, 1e-9)),
                         "median_warning_h": float(np.median(lead)) if len(lead) else None}
        for a, b in pairs:
            x = (got[a]["lead"] > 0).astype(float) - (got[b]["lead"] > 0)
            f = lambda w: (w * sick) @ x / max((w * sick).sum(), 1e-9)
            res["%s minus %s" % (a, b)] = {"value": float(f(np.ones(len(o)))), "ci95": M.interval([f(w) for w in boots])}
        out[where] = res
    return out


def ranking(d, scores, people, n_boot=BOOT, pairs=()):
    """AUROC and AUPRC, pooled, per hospital, with differences on the same resampled patients."""
    out, boots = {}, list(M.resamples(d.pts["hosp"], n_boot))
    for where, here in sites(d, people).items():
        m = here[d.pid]
        rank = {n: M.Ranking(d.y[m], s[m], d.pid[m]) for n, s in scores.items()}
        one = {n: np.array(r()) for n, r in rank.items()}
        many = {n: np.array([r(w) for w in boots]) for n, r in rank.items()}
        res = {n: {k: {"value": float(one[n][i]), "ci95": M.interval(many[n][:, i])} for i, k in enumerate(("auroc", "auprc"))} for n in rank}
        for a, b in pairs:
            res["%s minus %s" % (a, b)] = {k: {"value": float(one[a][i] - one[b][i]), "ci95": M.interval(many[a][:, i] - many[b][:, i])}
                                           for i, k in enumerate(("auroc", "auprc"))}
        out[where] = res
    return out


def calibrated(d, prob, people):
    out = {}
    for where, here in sites(d, people).items():
        m = here[d.pid] & np.isfinite(prob)
        out[where] = M.calibration(d.y[m], prob[m])
    return out


def luck(d, at, people):
    """ALERTs in the 12 hours before onset, against the same hours of patients without sepsis (added to every report)."""
    from .luck import windows
    call = np.zeros(len(d.y), np.int8)
    call[at] = 1
    keep = people[d.pid]
    who = np.flatnonzero(people)
    r = {"pid": np.searchsorted(who, d.pid[keep]), "hour": d.rows["hour"][keep]}
    got, same = windows(r, {k: v[who] for k, v in d.pts.items()}, call[keep])
    return {"caught": float(got.mean()), "same_hours_without_sepsis": float(np.nanmean(same))}


def quiet_ok(d, at_rows, people):
    """Patient-hours where an OK would be shown but the readings can't be trusted. at_rows: hours in a warning zone."""
    m, bad = people[d.pid], d.bad.any(1)
    return {"patient_hours": int(m.sum()), "share_with_a_problem": float(bad[m].mean()),
            "share_shown_as_no_recent_reading": float((bad & ~at_rows)[m].mean()),
            "missing_or_late": float(d.bad[m, 0].mean()), "impossible": float(d.bad[m, 1].mean()), "frozen": float(d.bad[m, 2].mean())}


# ------------------------------------------------------------------ REVIEW: the middle zone
def zones(d, z, setting, ratio, ask=True):
    """-> rows with an ALERT from the risk, rows with a REVIEW, rows with an ALERT from a blood pressure."""
    H, n, q = setting["threshold"], setting["hours_in_a_row"], setting["quiet_h"]
    L = np.log(ratio * sigmoid(H) / (1 - ratio * sigmoid(H)))
    up = is_rising(d.pid, z) | (not setting["rising"])
    high, mid = (in_a_row(d.pid, z >= H) >= n) & up, (in_a_row(d.pid, z >= L) >= n) & up
    sbp, pid, N = d.rows["sbp"], d.pid, len(z)
    A, V, B, p0 = [], [], [], -1
    for i in np.flatnonzero(mid | high).tolist():
        if pid[i] != p0:
            p0, a_k, a_s, c_k, c_s = pid[i], -99, 0.0, -99, 0.0
        if high[i]:
            if i - a_k >= q or z[i] >= a_s + WORSE:
                A.append(i)
                a_k = c_k = i
                a_s = c_s = z[i]
        elif i - c_k >= q or z[i] >= c_s + WORSE:
            V.append(i)
            c_k, c_s = i, z[i]
            if ask:
                j = i if np.isfinite(sbp[i]) else i + 1
                if j < N and pid[j] == pid[i] and sbp[j] <= LOW_SBP and j - a_k >= 1:
                    B.append(j)
                    a_k, a_s = j, z[i]
    return tuple(np.array(x, int) for x in (A, V, B))


def add(*t):
    return {"calls": sum(x[0] for x in t), "lead": np.maximum.reduce([x[1] for x in t])}


def reviews(d, s, pfold, people, chosen, log=print):
    """The four comparisons of the plan, settings from the other folds."""
    n, o = len(d.pts["onset"]), d.pts["onset"]
    empty = lambda: {"calls": np.zeros(n, np.int16), "lead": np.zeros(n, np.int16)}
    names = ("no REVIEW", "REVIEW, no blood pressure", "REVIEW, blood pressure", "REVIEW, only pressures over 6 h before", "ALERTs of the same setting")
    got, used, asked = {k: empty() for k in names}, [], {"reviews": 0, "with_pressure": 0, "low": 0}
    rnd = [empty() for _ in range(DRAWS)]
    by = {"sepsis": [0, 0], "no sepsis": [0, 0]}
    near6 = d.rows["hour"] < np.where(o >= 0, o, 10 ** 6)[d.pid] - 6
    sbp2 = np.where(np.isfinite(d.rows["sbp"]), d.rows["sbp"], np.where(np.r_[d.pid[1:] == d.pid[:-1], False], np.r_[d.rows["sbp"][1:], np.nan], np.nan))
    late = ~np.isfinite(d.rows["sbp"])
    for f in range(K):
        rest, mine = people & (pfold != f), people & (pfold == f)
        a, b = platt(s[rest[d.pid]], d.y[rest[d.pid]])
        z = np.where(np.isfinite(s), a * s + b, -99.0)
        base = chosen["settings"][f]
        if base is None:
            continue
        _, c0, l0 = apply(d, z, base, WORSE)
        got["no REVIEW"]["calls"][mine], got["no REVIEW"]["lead"][mine] = c0[mine], l0[mine]
        best = {}
        never, sick = rest & (o == M.NEVER), rest & (o >= 0)
        for H, ratio in itertools.product(cuts_for(z[rest[d.pid]]), RATIOS):
            t = dict(base, threshold=float(H))
            A, V, B = zones(d, z, t, ratio)
            A0, V0, _ = zones(d, z, t, ratio, ask=False)
            for name, parts in (("REVIEW, blood pressure", (A, V, B)), ("REVIEW, no blood pressure", (A0, V0))):
                ta = tally(d, np.concatenate([p for j, p in enumerate(parts) if j != 1]))
                c = ta[0] + np.bincount(d.pid[parts[1]], minlength=n)
                rate = c[never].sum() / max(d.days[never].sum(), 1e-9)
                if rate <= RATES["0.5"]:
                    lead = ta[1][sick]
                    key = ((lead > 0).mean(), np.median(lead[lead > 0]) if (lead > 0).any() else 0, -rate)
                    if name not in best or key > best[name][0]:
                        best[name] = key, t, ratio, parts, c, ta[1]
        for name in best:
            got[name]["calls"][mine], got[name]["lead"][mine] = best[name][4][mine], best[name][5][mine]
        if "REVIEW, blood pressure" not in best:
            continue
        _, t, ratio, (A, V, B), c, _ = best["REVIEW, blood pressure"]
        used.append(dict(t, low_zone=ratio))
        early = tally(d, np.concatenate([A, B[near6[B]]]))[1]
        got[names[3]]["calls"][mine], got[names[3]]["lead"][mine] = c[mine], early[mine]
        ta = tally(d, A)
        got[names[4]]["calls"][mine], got[names[4]]["lead"][mine] = ta[0][mine], ta[1][mine]
        v = V[mine[d.pid[V]]]
        for k, m in (("sepsis", o[d.pid[v]] >= 0), ("no sepsis", o[d.pid[v]] == M.NEVER)):
            by[k][0] += int(m.sum())
            by[k][1] += int(np.isfinite(sbp2[v][m]).sum())
        asked["reviews"] += len(v)
        asked["with_pressure"] += int(np.isfinite(sbp2[v]).sum())
        asked["low"] += int((sbp2[v] <= LOW_SBP).sum())
        pools = [(np.flatnonzero(mine[d.pid] & (d.pts["hosp"][d.pid] == h)), int((d.pts["hosp"][d.pid[v]] == h).sum())) for h in np.unique(d.pts["hosp"])]
        for r, w in enumerate(rnd):
            rng = np.random.default_rng([f, r])
            q = np.concatenate([rng.choice(p, m, replace=False) for p, m in pools if m] or [np.zeros(0, int)])
            low = q[sbp2[q] <= LOW_SBP]
            tb = tally(d, low + late[low])
            w["calls"] += (np.bincount(d.pid[q], minlength=n) + tb[0]).astype(np.int16)
            w["lead"] = np.maximum(w["lead"], tb[1])
        log("REVIEW: fold %d of %d" % (f + 1, K))
    sick = people & (o >= 0)
    res = outcome(d, got, people, pairs=(("REVIEW, blood pressure", "no REVIEW"), ("REVIEW, no blood pressure", "no REVIEW")))
    top = got[names[4]]
    r_caught = [float((np.maximum(w["lead"], top["lead"])[sick] > 0).mean()) for w in rnd]
    never = people & (o == M.NEVER)
    res["asked at random"] = {"caught": float(np.mean(r_caught)), "range95": M.interval(r_caught),
                              "calls_per_day": float(np.mean([(w["calls"] + top["calls"])[never].sum() for w in rnd]) / max(d.days[never].sum(), 1e-9)),
                              "caught_without_any_asking": float((top["lead"][sick] > 0).mean())}
    hr = o[d.pid] - d.rows["hour"]
    m = (o[d.pid] >= 0) & (hr > 0) & (hr <= 6) & people[d.pid] & (d.rows["sbp"] <= LOW_SBP)
    res["blood pressure"] = dict(asked, **{"available, " + k: (v[1] / v[0] if v[0] else None) for k, v in by.items()},
                                 sepsis_patients_low_in_the_6_hours_before=float(np.isin(np.flatnonzero(sick), np.unique(d.pid[m])).mean()))
    res["settings"] = used
    gain = res["A and B" if "A and B" in res else "A"]["REVIEW, blood pressure minus no REVIEW"]
    res["review_on"] = bool(gain["ci95"][0] > 0)
    return res


# ------------------------------------------------------------------ explanations
def check_explanations(d, score, at, gone=()):
    """In ALERT hours: do the named readings really carry the risk? gone: vital signs this bed doesn't have."""
    at = at[np.random.default_rng(0).permutation(len(at))[:4000]]
    X, out = d.X[at], {"alert_hours": int(len(at))}
    left = [v for v in I.VITALS if v not in gone]
    W, age, sex = I.without(np.array(d.W[at]), list(gone)), X[:, I.COLUMNS.index("age")], X[:, I.COLUMNS.index("sex")]

    def risk(W):
        Y = I.from_window(W)
        Y[:, I.COLUMNS.index("age")], Y[:, I.COLUMNS.index("sex")] = age, sex
        return score(Y)
    full = risk(W)
    fall = np.stack([full - risk(I.without(W, [v])) for v in left], 1)
    names = [I.named(dict(zip(left, f))) for f in fall]
    A, B = W.copy(), W.copy()
    for i, n in enumerate(names):
        k = [I.VITALS.index(v) for v in n]
        A[i, k] = np.nan
        B[i, [j for j in range(4) if j not in k]] = np.nan
    a, b = full - risk(A), full - risk(B)
    right = (a > b) & np.array([len(n) > 0 for n in names])
    out.update({"named_beat_unnamed": float(right.mean()) if len(at) else None, "median_fall_named": float(np.median(a)) if len(at) else None,
                "median_fall_unnamed": float(np.median(b)) if len(at) else None,
                "how_many_named": {str(k): int(sum(len(n) == k for n in names)) for k in range(4)},
                "first_named": {v: int(sum(bool(n) and n[0] == v for n in names)) for v in I.VITALS}, "shown": bool(len(at) and right.mean() >= 0.9)})
    return out


# ------------------------------------------------------------------ the steps
def recipe_scores(F, fs_all, people_folds, log):
    """Version 2 as a whole recipe: chosen again without each fold, then scoring it. -> scores, recipes, the final recipe."""
    path = F.dir / "recipes.json"
    done = json.loads(path.read_text()) if path.exists() else {}
    s = np.full(len(F.fold), np.nan)
    for f in fs_all:
        if str(f) not in done:
            done[str(f)] = choose_recipe(F, [g for g in fs_all if g != f], (f,), log)
            jsave(path, done)
            log("without fold %d: %s, %s" % (f, "+".join(done[str(f)]["groups"]), done[str(f)]["kind"]))
        r, m = done[str(f)], (F.fold == f) & F.use
        s[m] = blend(r, lambda k: F.oof(r["groups"], k, [f], seeds=seeds_of(k))[m])
    if "all" not in done:
        done["all"] = choose_recipe(F, fs_all, (), log)
        jsave(path, done)
        log("chosen on all folds: %s, %s" % ("+".join(done["all"]["groups"]), done["all"]["kind"]))
    return s, done


def train_final(F, recipe, folder, use):
    """The chosen recipe on every allowed training patient."""
    import joblib
    path = Path(folder, "model.joblib")
    if not path.exists():
        X, y = F.cols(recipe["groups"])[use], F.d.y[use]
        ks = ("lr", "gbm") if recipe["kind"] == "average" else (recipe["kind"],)
        path.parent.mkdir(parents=True, exist_ok=True)
        _save(path, lambda f: joblib.dump({"recipe": recipe, "models": {k: [fit(k, X, y, sd) for sd in seeds_of(k)] for k in ks}}, f))
    return joblib.load(path)


def score_with(model, X):
    """All the inputs -> risk on the log-odds scale."""
    r = model["recipe"]
    X = X[:, I.columns(r["groups"])]
    return blend(r, lambda k: np.mean([m.decision_function(X) for m in model["models"][k]], 0))


def cross_validate(d, old, out, log, hosp=None):
    """Both versions and NEWS2 on the training folds. hosp: that hospital's patients only."""
    pfold = S.folds(d.pts)
    people = np.ones(len(pfold), bool) if hosp is None else d.pts["hosp"] == hosp
    name = hosp or "AB"
    use, fold = people[d.pid], pfold[d.pid]
    F = Fits(d, fold, Path(out, "fits_" + name), use, log)
    O = OldFits(d, fold, Path(out, "old_" + name), use, log)
    O.old = old
    s2, recipes = recipe_scores(F, list(range(K)), pfold, log)
    s1 = O.oof(["version1"], "gbm", range(K), seeds=SEEDS)
    return {"pfold": pfold, "people": people, "F": F, "O": O, "v1": s1, "v2": s2, "recipes": recipes}


def choose_version(d, cv, got, log):
    """The rule of the plan, section 7."""
    fold = cv["pfold"][d.pid]
    gain = auroc_gain(d, cv["v2"], cv["v1"], fold, range(K))
    sick = cv["people"] & (d.pts["onset"] >= 0)
    diff = {r: float((got["v2"][r]["lead"][sick] > 0).mean() - (got["v1"][r]["lead"][sick] > 0).mean()) for r in RATES}
    tests = {"1 AUROC at least 0.01 higher": gain["gain"] >= MARGIN,
             "2 higher in 4 of 5 folds, interval above 0": sum(x > 0 for x in gain["per_fold"]) >= 4 and gain["ci95"][0] > 0,
             "3 catches more on average": float(np.mean(list(diff.values()))) > 0, "4 never more than 2 points fewer": min(diff.values()) >= -0.02}
    return {"auroc_gain": gain, "caught_difference": diff, "tests": {k: bool(v) for k, v in tests.items()},
            "version": 2 if all(tests.values()) else 1}


def shuffled(d, cv, log):
    path = cv["F"].dir / "shuffled.json"
    got = json.loads(path.read_text()) if path.exists() else []
    r, fold = cv["recipes"]["all"], cv["pfold"][d.pid]
    X, m = cv["F"].cols(r["groups"]), fold == 0
    for sd in range(len(got), 3):
        y = np.random.default_rng([7, sd]).permutation(d.y[~m])
        got.append(float(M.Ranking(d.y[m], fit("gbm", X[~m], y, sd).decision_function(X[m]), d.pid[m])()[0]))
        jsave(path, got)
    return {"auroc": got, "passed": all(0.45 <= a <= 0.55 for a in got)}


def cut_short(root, d, n=40):
    """Removing later hours must not change an earlier input."""
    same = 0
    for p in range(min(n, len(d.pts["id"]))):
        s = read_stay(str(Path(root, "training_set" + d.pts["hosp"][p], d.pts["id"][p] + ".psv")))
        k = np.flatnonzero(d.pid == p)
        for i in k[::5]:
            now = d.rows["hour"][i]
            part = {v: (t[t <= now], x[t <= now]) for v, (t, x) in s["series"].items()}
            if not np.array_equal(I.inputs(part, [now], s["age"], s["sex"])[0], d.X[i]):
                raise SystemExit("an input changed when later hours were removed: the future leaks in")
            same += 1
    return same


def as_got(cf):
    return {r: {"calls": cf[r]["calls"], "lead": cf[r]["lead"]} for r in RATES}


def table_of(got, extra=None):
    return {"%s at %s" % (n, r): c for n, g in got.items() for r, c in g.items()} | (extra or {})


NAMES = {"v1": "Version 1", "v2": "Version 2", "news2": "NEWS2 tuned"}


def report_pairs():
    return [("%s at %s" % (a, r), "%s at %s" % (b, r)) for r in RATES for a, b in (("Version 2", "Version 1"), ("Version 1", "NEWS2 tuned"), ("Version 2", "NEWS2 tuned"))] + \
           [("%s at NEWS2" % a, "NEWS2 at 5 or more") for a in ("Version 1", "Version 2")]


def compare_all(d, scores, got, usual, prob, people, log):
    n2 = {"calls": usual[1], "lead": usual[2]}
    names = {NAMES[k]: v for k, v in got.items()}
    pairs = [("Version 2", "Version 1"), ("Version 1", "NEWS2"), ("Version 2", "NEWS2")]
    return {"ranking": ranking(d, scores, people, pairs=pairs), "alerts": outcome(d, table_of(names, {"NEWS2 at 5 or more": n2}), people, pairs=report_pairs()),
            "calibration": {k: calibrated(d, p, people) for k, p in prob.items()}}


def cv_part(root, d, old, out, log):
    path = Path(out, "cv.json")
    cv = cross_validate(d, old, out, log)
    if path.exists():
        return cv, json.loads(path.read_text())
    people, pfold, n2 = cv["people"], cv["pfold"], d.rows["NEWS2"].astype(float)
    cf, prob = {}, {}
    for v in ("v1", "v2"):
        cf[v], prob[NAMES[v]] = crossfit(d, cv[v], pfold, people)
        log("alert settings: " + NAMES[v])
    cf["news2"], _ = crossfit(d, n2, pfold, people, whole_numbers, 2, False)
    log("alert settings: NEWS2")
    got = {k: as_got(c) for k, c in cf.items()}
    usual = news2_rate(d, people)
    res = compare_all(d, {"Version 1": cv["v1"], "Version 2": cv["v2"], "NEWS2": n2}, got, usual, prob, people, log)
    log("measured")
    res["choice"] = choose_version(d, cv, got, log)
    log("the rule says: version %d" % res["choice"]["version"])
    v = "v%d" % res["choice"]["version"]
    res["review"] = reviews(d, cv[v], pfold, people, cf[v]["0.5"], log)
    res["settings_per_fold"] = {k: {r: c[r]["settings"] for r in RATES} for k, c in cf.items()}
    res["final_settings"] = {"v1": final_settings(d, cv["v1"], people), "v2": final_settings(d, cv["v2"], people),
                             "news2": final_settings(d, n2, people, whole_numbers, 2, False)}
    res["news2_calls_per_day"] = float(usual[0])
    res["recipes"] = {k: {x: y for x, y in r.items() if x != "platt"} for k, r in cv["recipes"].items()}
    # explanations, "no recent reading" and luck, on the settings used in the end
    model = train_final(cv["F"], cv["recipes"]["all"], Path(out, "model_AB"), np.ones(len(d.y), bool))
    fin = res["final_settings"]
    z2 = fin["v2"]["platt"][0] * cv["v2"] + fin["v2"]["platt"][1]
    at2 = apply(d, z2, fin["v2"]["settings"]["0.5"], WORSE)[0]
    res["explanations"] = check_explanations(d, lambda X: score_with(model, X), at2)
    res["luck"], res["no_recent_reading"] = {}, {}
    zs = {"Version 1": (fin["v1"]["platt"][0] * cv["v1"] + fin["v1"]["platt"][1], fin["v1"], WORSE), "Version 2": (z2, fin["v2"], WORSE), "NEWS2": (n2, fin["news2"], 2)}
    for name, (z, f, w) in zs.items():
        res["luck"][name] = luck(d, apply(d, z, f["settings"]["0.5"], w)[0], people)
        cut = NEWS2_LIMIT if name == "NEWS2" else (f["settings"]["0.5"] or {"threshold": 99})["threshold"]
        res["no_recent_reading"][name] = quiet_ok(d, z >= cut, people)
    res["checks"] = {"shuffled_labels": shuffled(d, cv, log), "patient_hours_unchanged_when_cut_short": cut_short(root, d)}
    a = res["ranking"]["A and B"]
    c = res["alerts"]["A and B"]
    res["checks"]["looks_too_good"] = bool(max(a["Version 1"]["auroc"]["value"], a["Version 2"]["auroc"]["value"]) > 0.80 or
                                           max(c["Version %d at NEWS2 minus NEWS2 at 5 or more" % k]["value"] for k in (1, 2)) > 0.20)
    return cv, jsave(path, res)


def train_old(O, folder, use):
    import joblib
    path = Path(folder, "old.joblib")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        ms = [fit("gbm", O.old[use], O.d.y[use], sd) for sd in SEEDS]
        _save(path, lambda f: joblib.dump(ms, f))
    return joblib.load(path)


def judge(v, z1, z2, fin, people, log):
    """Both versions and NEWS2 on validation patients, every setting fixed beforehand."""
    n2 = v.rows["NEWS2"].astype(float)
    z = {k: fin[k]["platt"][0] * s + fin[k]["platt"][1] for k, s in (("v1", z1), ("v2", z2), ("news2", n2))}
    got = {}
    for k in z:
        got[k] = {}
        for r in RATES:
            _, c, l = apply(v, z[k], fin[k]["settings"][r], 2 if k == "news2" else WORSE)
            got[k][r] = {"calls": c, "lead": l}
    prob = {NAMES[k]: sigmoid(z[k]) for k in ("v1", "v2")}
    return compare_all(v, {"Version 1": z1, "Version 2": z2, "NEWS2": n2}, got, news2_rate(v, people), prob, people, log), got


def validate(d, old, v, vold, cv, res, out, log):
    """The one validation run. Refuses to run twice."""
    path = Path(out, "validation.json")
    if path.exists():
        return json.loads(path.read_text())
    everyone = np.ones(len(d.y), bool)
    all_v = np.ones(len(v.pts["onset"]), bool)
    # each hospital's own models and settings first, so validation is opened only when nothing is left to choose
    ready = {}
    for h in ("A", "B"):
        c = cross_validate(d, old, out, log, h)
        use = c["people"][d.pid]
        ready[h] = (c, train_final(c["F"], c["recipes"]["all"], Path(out, "model_" + h), use), train_old(c["O"], Path(out, "model_" + h), use),
                    {"v1": final_settings(d, c["v1"], c["people"]), "v2": final_settings(d, c["v2"], c["people"]),
                     "news2": final_settings(d, d.rows["NEWS2"].astype(float), c["people"], whole_numbers, 2, False)})
        log("hospital %s alone: ready" % h)
    m2 = train_final(cv["F"], cv["recipes"]["all"], Path(out, "model_AB"), everyone)
    m1 = train_old(cv["O"], Path(out, "model_AB"), everyone)
    one = lambda ms: np.mean([m.decision_function(vold) for m in ms], 0)
    log("opening the validation patients, once")
    main, got = judge(v, one(m1), score_with(m2, v.X), res["final_settings"], all_v, log)
    r, sick = main["ranking"]["A and B"]["Version 2 minus Version 1"]["auroc"], v.pts["onset"] >= 0
    x = np.mean([(got["v2"][q]["lead"] > 0).astype(float) - (got["v1"][q]["lead"] > 0) for q in RATES], 0)
    f = lambda w: float((w * sick) @ x / max((w * sick).sum(), 1e-9))
    ci = M.interval([f(w) for w in M.resamples(v.pts["hosp"], BOOT)])
    mean = {"value": f(np.ones(len(sick))), "ci95": ci}
    worse = r["value"] < -0.01 or mean["value"] < -0.03 or r["ci95"][1] < 0 or ci[1] < 0
    main["confirm"] = {"auroc_difference": r, "average_caught_difference": mean, "version_2_is_worse": bool(worse),
                       "version": 2 if res["choice"]["version"] == 2 and not worse else 1}
    main["new_hospital"] = {}
    for h, o in (("A", "B"), ("B", "A")):
        c, a2, a1, fin = ready[h]
        there = v.pts["hosp"] == o
        x, _ = judge(v, one(a1), score_with(a2, v.X), fin, there, log)
        main["new_hospital"]["trained on %s, tested on %s" % (h, o)] = {k: x[k][o] if k != "calibration" else {n: q[o] for n, q in x[k].items()} for k in x} | {
            "recipe": {k: c["recipes"]["all"][k] for k in ("groups", "kind")}}
    log("version %d is chosen for the final test" % main["confirm"]["version"])
    return jsave(path, main)


def everything(root, built, out, log=print):
    tr, va = Store(built, "train"), Store(built, "val")
    if set(tr.patients["id"]) & set(va.patients["id"]):
        raise SystemExit("a patient is in both training and validation")
    for st, part in ((tr, "train"), (va, "val")):
        build(root, st, out, part, log)
    d, v = Part(tr, Path(out, "train")), Part(va, Path(out, "val"))
    cols = R.columns(tr, "off")
    old, vold = R.table(tr, "off", cols), R.table(va, "off", cols)
    cv, res = cv_part(root, d, old, out, log)
    val = validate(d, old, v, vold, cv, res, out, log)
    o = d.pts["onset"]
    return {"status": "cross-validation and validation results, not final results. The final test has not been opened.",
            "date": time.strftime("%Y-%m-%d"), "patients": {"training": len(o), "training_septic": int((o >= 0).sum()), "validation": len(v.pts["onset"]),
                                                            "validation_septic": int((v.pts["onset"] >= 0).sum())},
            "cross_validation": res, "validation": val}


def trial(root, out, log=print):
    """300 training patients, half standing in for validation. Its results mean nothing."""
    import csv
    from .split import FOLDER, read_part
    from .store import build as build_old, shuffled as mixed
    ids = mixed(read_part(root, "train"))
    with open(Path(root, FOLDER, "survey.csv"), newline="") as f:
        kind = {r["id"]: (r["hospital"], r["status"] == "septic") for r in csv.DictReader(f)}
    some = [i for h in "AB" for sick, n in ((True, 40), (False, 110)) for i in [i for i in ids if kind[i] == (h, sick)][:n]]
    for part, group in (("train", some[::2]), ("val", some[1::2])):
        build_old(root, Path(out, "built"), part, arms={"off": {"use_personal": False}}, ids=group, log=log)
    return everything(root, Path(out, "built"), out, log)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["trial", "all"])
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", required=True, help="work folder outside Git and OneDrive")
    ap.add_argument("--built", help="all: the folder version 1 was built in")
    ap.add_argument("--results", help="all: a new folder for the group results")
    a = ap.parse_args(argv)
    if a.step == "all" and not (a.built and a.results):
        ap.error("--built and --results are needed")
    if a.step == "all" and Path(a.results, "results.json").exists():
        raise SystemExit("%s already has results: use a new folder" % a.results)
    t0 = time.time()
    log = lambda m: print("%s  %s  [%.1f GB at most]" % (time.strftime("%H:%M:%S"), m, R.peak_memory_gb()), flush=True)
    res = trial(a.root, a.out, log) if a.step == "trial" else everything(a.root, a.built, a.out, log)
    where = Path(a.results if a.step == "all" else a.out)
    where.mkdir(parents=True, exist_ok=True)
    jsave(where / "results.json", res)
    log("done in %.0f minutes" % ((time.time() - t0) / 60))


if __name__ == "__main__":
    main()
