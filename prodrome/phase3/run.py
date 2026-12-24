"""Run Phase 3 (PHASE3_PLAN.md). Every step can be stopped and started again: finished work is skipped, and a network in
training continues from its last checkpoint with exactly the same result.

  python -m prodrome.phase3.run build --root <challenge2019> --out <work folder>      model inputs, train and validation
  python -m prodrome.phase3.run all   --out <work folder>                             train everything, then choose
  python -m prodrome.phase3.run final --root <challenge2019> --out <work folder> --open-final-test       once, at the end

  export  zip the training and validation patients (never the final test) for a cloud notebook
  time    measure speed and memory on a few training pieces; trains nothing worth keeping
"""
import argparse
import json
import os
import time
import zipfile
from pathlib import Path

import numpy as np
import torch
from torch import nn

from . import metrics as M
from .split import FOLDER, read_part
from .store import ARMS, N_FEATURES, Store, _names, _save, build, expand
from ..model import ProdromeTransformer

SEEDS = range(5)
PRE, SUP, BATCH, LR = 2, 5, 256, 2e-3                           # passes over the data, batch size, learning rate
IN_MEMORY = 8                                                   # pieces loaded at a time
MARGIN = 0.01                                                   # smallest AUROC gain that counts (PHASE3_PLAN.md, 5)
NEWS2_LIMIT = 5
LR_C, GBM_LEAVES, GBM_TREES = (0.01, 0.1, 1.0), (15, 31), 300


def device():
    return "cuda" if torch.cuda.is_available() else "cpu"


# ------------------------------------------------------------------ the network
def _class_weights(y, prog):
    """As in model.train_model: rare outcomes weigh more, up to a limit."""
    rate = max(float(y.mean()), 1e-3)
    known = np.maximum((prog >= 0).sum(0), 1)
    r = np.maximum((prog == 1).sum(0) / known, 1e-3)
    return min((1 - rate) / rate, 10.0), np.minimum((1 - r) / r, 20.0)


def _groups(n, seed, stage, epoch):
    order = np.random.default_rng([seed, stage, epoch]).permutation(n)
    return [order[k:k + IN_MEMORY] for k in range(0, n, IN_MEMORY)]


def _load(store, arm, pieces, use):
    rows = [np.arange(store.start[k], store.start[k + 1]) for k in pieces]
    keep = [use[r] for r in rows]
    return (np.concatenate([store.features(arm, k)[m] for k, m in zip(pieces, keep)]),
            np.concatenate([r[m] for r, m in zip(rows, keep)]))


def train_net(store, arm, sites, seed, folder, dev=None, save_every=120, max_steps=None, log=print):
    """Self-supervised passes, then supervised ones, as in model.pretrain and model.train_model. max_steps: stop each
    stage early (timing only). Returns the network."""
    dev, folder = dev or device(), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    ck, setup = folder / "checkpoint.pt", {"arm": arm, "sites": sites, "seed": seed, "pre": PRE, "sup": SUP}
    use = store.people(sites)[store.rows["pid"]]
    w_risk, w_prog = _class_weights(store.rows["y"][use], store.rows["prog"][use])
    w_risk, w_prog = torch.tensor(w_risk, dtype=torch.float32, device=dev), torch.tensor(w_prog, dtype=torch.float32, device=dev)
    torch.manual_seed(seed)
    net = ProdromeTransformer().to(dev)
    new_opt = lambda: torch.optim.AdamW(net.parameters(), LR, weight_decay=1e-3)
    opt, at, spent = new_opt(), (0, 0, 0), 0.0
    if ck.exists():
        c = torch.load(ck, map_location=dev, weights_only=True)
        if c["setup"] != setup:
            raise SystemExit("%s belongs to a different run: %s" % (ck, c["setup"]))
        net.load_state_dict(c["net"])
        opt.load_state_dict(c["opt"])
        torch.set_rng_state(c["rng"].cpu())
        if dev == "cuda" and c["cuda_rng"] is not None:
            torch.cuda.set_rng_state(c["cuda_rng"].cpu())
        at, spent = tuple(c["at"]), c["spent"]
        log("  continuing from stage %d, pass %d, group %d" % at)
    t0 = saved = time.time()

    def save(where):
        _save(ck, lambda f: torch.save({
            "setup": setup, "net": net.state_dict(), "opt": opt.state_dict(), "at": where, "rng": torch.get_rng_state(),
            "cuda_rng": torch.cuda.get_rng_state() if dev == "cuda" else None, "spent": spent + time.time() - t0}, f))

    bce = nn.functional.binary_cross_entropy_with_logits
    net.train()
    for stage, passes in enumerate((PRE, SUP)):
        steps = 0
        for epoch in range(passes):
            groups = _groups(store.n_pieces, seed, stage, epoch)
            for g, pieces in enumerate(groups):
                if (stage, epoch, g) < at or (max_steps and steps >= max_steps):
                    continue
                if stage and (stage, epoch, g) == (1, 0, 0):
                    opt = new_opt()                             # supervised training starts with a fresh optimiser
                X, r = _load(store, arm, pieces, use)
                y = torch.tensor(store.rows["y"][r], dtype=torch.float32)
                prog = torch.tensor(store.rows["prog"][r], dtype=torch.float32)
                X = torch.from_numpy(X)
                mix = np.random.default_rng([seed, stage, epoch, g]).permutation(len(r))
                for b in np.split(mix, range(BATCH, len(mix), BATCH)):
                    if max_steps and steps >= max_steps:
                        break
                    steps += 1
                    xs = expand(X[b].to(dev))
                    opt.zero_grad()
                    if stage == 0:
                        loss = net.pretrain_loss(xs)
                    else:
                        logit, plog = net.forward_all(xs)
                        tgt = prog[b].to(dev)
                        known = (tgt >= 0).float()
                        pl = bce(plog, tgt.clamp(min=0), pos_weight=w_prog, reduction="none")
                        loss = bce(logit, y[b].to(dev), pos_weight=w_risk) + (pl * known).sum() / known.sum().clamp(min=1)
                    loss.backward()
                    opt.step()
                if time.time() - saved >= save_every and not max_steps:
                    save((stage, epoch, g + 1))
                    saved = time.time()
            if (stage, epoch) >= at[:2] and not max_steps:
                log("  stage %d, pass %d done, %.0f min" % (stage, epoch + 1, (spent + time.time() - t0) / 60))
    net.eval()
    if not max_steps:
        _save(folder / "net.pt", lambda f: torch.save(net.state_dict(), f))
        (folder / "time.json").write_text(json.dumps({"minutes": (spent + time.time() - t0) / 60, "device": dev}))
        ck.unlink(missing_ok=True)
    return net


@torch.no_grad()
def predict_net(net, store, arm, dev=None, pieces=None):
    dev, out = dev or device(), []
    net.to(dev).eval()
    for k in range(store.n_pieces) if pieces is None else pieces:
        X = torch.from_numpy(store.features(arm, k))
        out += [net(expand(b.to(dev))).cpu().numpy() for b in X.split(4096)]
    return np.concatenate(out)


# ------------------------------------------------------------------ simple models on the same inputs
def columns(store, arm):
    """Inputs that ever vary. The rest are sensors these data don't have (always 0)."""
    lo, hi = np.full(N_FEATURES, np.inf), np.full(N_FEATURES, -np.inf)
    for k in range(store.n_pieces):
        X = store.features(arm, k)
        lo, hi = np.minimum(lo, X.min(0)), np.maximum(hi, X.max(0))
    return np.flatnonzero(hi > lo)


def table(store, arm, cols, use=None):
    use = np.ones(store.start[-1], bool) if use is None else use
    out, n = np.empty((int(use.sum()), len(cols)), np.float32), 0
    for k in range(store.n_pieces):
        X = store.features(arm, k)[:, cols][use[store.start[k]:store.start[k + 1]]]
        out[n:n + len(X)], n = X, n + len(X)
    return out


def train_simple(kind, tr, va, arm, seed, folder, sites="AB"):
    """Logistic regression or gradient boosting; its one setting is chosen by validation AUROC."""
    import joblib
    from sklearn.linear_model import LogisticRegression
    cols = columns(tr, arm)
    use = tr.people(sites)[tr.rows["pid"]]
    X, y = table(tr, arm, cols, use), tr.rows["y"][use]
    V = table(va, arm, cols)
    best = None
    for setting in (LR_C if kind == "lr" else GBM_LEAVES):
        m = (LogisticRegression(C=setting, max_iter=500) if kind == "lr" else boosting(setting, seed)).fit(X, y)
        s = m.decision_function(V)
        auc = M.Ranking(va.rows["y"], s, va.rows["pid"])()[0]
        if best is None or auc > best[0]:
            best = auc, setting, m, s
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    _save(folder / "model.joblib", lambda f: joblib.dump({"model": best[2], "cols": cols, "setting": best[1]}, f))
    return best[3]


def boosting(leaves, seed):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(learning_rate=0.05, max_iter=GBM_TREES, max_leaf_nodes=leaves, min_samples_leaf=200,
                                          max_features=0.5, early_stopping=False, random_state=seed)


def predict_simple(folder, store, arm):
    import joblib
    d = joblib.load(Path(folder) / "model.joblib")
    return d["model"].decision_function(table(store, arm, d["cols"]))


# ------------------------------------------------------------------ all runs
def run_name(kind, arm, sites, seed):
    return "%s_%s_%s_s%d" % (kind, arm, sites, seed)


def do_run(out, tr, va, kind, arm, sites, seed, log=print):
    folder = Path(out, "runs", run_name(kind, arm, sites, seed))
    if (folder / "val.npy").exists():
        return
    log("%s  %s" % (time.strftime("%H:%M"), folder.name))
    if kind == "net":
        if (folder / "net.pt").exists():
            net = ProdromeTransformer()
            net.load_state_dict(torch.load(folder / "net.pt", map_location="cpu", weights_only=True))
        else:
            net = train_net(tr, arm, sites, seed, folder, log=log)
        s = predict_net(net, va, arm)
    else:
        s = train_simple(kind, tr, va, arm, seed, folder, sites)
    _save(folder / "val.npy", lambda f: np.save(f, s))


def load_scores(out, kind, arm, sites, part="val"):
    n = 1 if kind == "lr" else len(SEEDS)
    return np.stack([np.load(Path(out, "runs", run_name(kind, arm, sites, s), part + ".npy")) for s in range(n)])


def run_all(out, log=print):
    tr, va = Store(out, "train"), Store(out, "val")
    for seed in SEEDS:
        for arm in ARMS:
            do_run(out, tr, va, "net", arm, "AB", seed, log)
    arm = choose_baseline(out, va)["arm"]
    log("baseline: " + arm)
    for seed in SEEDS:
        for sites in ("A", "AB_small"):
            do_run(out, tr, va, "net", arm, sites, seed, log)
    for a in dict.fromkeys((arm, "off")):
        do_run(out, tr, va, "lr", a, "AB", 0, log)
        for seed in SEEDS:
            do_run(out, tr, va, "gbm", a, "AB", seed, log)
    return choose(out, va, log)


# ------------------------------------------------------------------ decision rules (PHASE3_PLAN.md, 5)
def compare(va, s1, s2, n_boot=1000, sites="AB"):
    """Two stacks of scores (seeds, rows): AUROC per seed, and the difference between the averaged scores with its
    patient-level 95% interval."""
    y, pid = va.rows["y"], va.rows["pid"]
    site = np.isin(va.patients["hosp"], list(sites)).astype(float)
    auc = lambda s: M.Ranking(y, s, pid)
    r1, r2 = auc(s1.mean(0)), auc(s2.mean(0))
    boot = [r1(w * site)[0] - r2(w * site)[0] for w in M.resamples(va.patients["hosp"], n_boot)]
    return {"seeds_1": [float(auc(s)(site)[0]) for s in s1], "seeds_2": [float(auc(s)(site)[0]) for s in s2],
            "difference": float(r1(site)[0] - r2(site)[0]), "ci95": M.interval(boot)}


def seeds_better(c):
    return sum(a > b for a, b in zip(c["seeds_1"], c["seeds_2"]))


def clearly_better(c):
    gain = np.mean(c["seeds_1"]) - np.mean(c["seeds_2"])
    return bool(gain >= MARGIN and seeds_better(c) >= 4 and c["ci95"][0] > 0)


def choose_baseline(out, va, n_boot=1000, kind="net"):
    """Rule 1. Keep the current limit unless an alternative is clearly better, then keep a baseline at all only if it
    is clearly better than none."""
    s = {a: load_scores(out, kind, a, "AB") for a in ARMS}
    arm, tests = "current", {}
    for alt in ("wide", "open6"):
        tests[alt + " vs current"] = compare(va, s[alt], s["current"], n_boot)
    good = [a for a in ("wide", "open6") if clearly_better(tests[a + " vs current"])]
    if good:
        arm = max(good, key=lambda a: np.mean(tests[a + " vs current"]["seeds_1"]))
    for a in ("current", "wide", "open6"):
        tests[a + " vs off"] = compare(va, s[a], s["off"], n_boot)
    return {"arm": arm if clearly_better(tests[arm + " vs off"]) else "off", "candidate": arm, "tests": tests}


def choose(out, va, log=print, n_boot=1000):
    """All choices, on validation patients only. Written once; the final test reads them from here."""
    path = Path(out, "choices.json")
    if path.exists():
        return json.loads(path.read_text())
    base = choose_baseline(out, va, n_boot)
    arm = base["arm"]
    net = load_scores(out, "net", arm, "AB")
    simple = {k: load_scores(out, k, arm, "AB") for k in ("lr", "gbm")}
    auc = {k: M.Ranking(va.rows["y"], s.mean(0), va.rows["pid"])()[0] for k, s in simple.items()}
    best = max(auc, key=auc.get)
    pad = np.repeat(simple[best], len(net), 0) if len(simple[best]) == 1 else simple[best]
    test = compare(va, net, pad, n_boot)                        # rule 2: the network must clearly beat the best simple model
    kind = "net" if clearly_better(test) else best
    rows, pts = va.rows, va.patients
    no = np.zeros(len(rows["y"]), bool)
    news2 = M.summary(M.per_patient(rows, pts, M.calls(rows["pid"], rows["NEWS2"], no, NEWS2_LIMIT)))
    methods = {}
    for k, a, sites in method_list(arm):
        mine = np.isin(pts["hosp"], ["A"])[rows["pid"]] if sites == "A" else ~no      # a hospital-A model never sees B
        methods["%s_%s_%s" % (k, a, sites)] = settings(rows, pts, load_scores(out, k, a, sites).mean(0), mine)
    result = {"baseline": base, "model_test": dict(test, against=best, simple_auroc=auc), "primary": "%s_%s_AB" % (kind, arm),
              "news2_validation": news2, "methods": methods}
    _save(path, lambda f: f.write(json.dumps(result, indent=1, default=float).encode()))
    log("wrote %s: baseline %s, model %s" % (path, arm, kind))
    return json.loads(path.read_text())


def method_list(arm):
    out = [("net", arm, "AB"), ("net", "off", "AB"), ("net", arm, "A"), ("net", arm, "AB_small"),
           ("lr", arm, "AB"), ("gbm", arm, "AB")]
    return list(dict.fromkeys(out))


def settings(rows, pts, logit, use):
    """Calibration, 'I don't know' limits and alert settings at NEWS2's workload, from the validation rows in `use`."""
    who, pid = np.unique(rows["pid"][use], return_inverse=True)
    r = dict({k: v[use] for k, v in rows.items()}, pid=pid)
    p_ = {k: v[who] for k, v in pts.items()}
    a, b = M.fit_platt(r["y"], logit[use])
    prob = 1 / (1 + np.exp(-(a * logit[use] + b)))
    limits = M.fit_unsure(r["y"], prob)
    target = M.summary(M.per_patient(r, p_, M.calls(pid, r["NEWS2"], np.zeros(len(pid), bool), NEWS2_LIMIT)))
    policy, got = M.tune(r, p_, prob, M.is_unsure(prob, limits, r["quality"]), target["workload_per_day"])
    return {"platt": [a, b], "unsure_limits": limits, "policy": policy, "validation": got}


# ------------------------------------------------------------------ the final test
def decide(rows, choices, scores):
    """Each method's calibrated risk and calls, with the settings in `choices`. scores: {method: logits}."""
    pid, no = rows["pid"], np.zeros(len(rows["y"]), bool)
    prob, call = {}, {"NEWS2": M.calls(pid, rows["NEWS2"], no, NEWS2_LIMIT), "qSOFA": M.calls(pid, rows["qSOFA"], no, 2),
                      "SIRS": M.calls(pid, rows["SIRS"], no, 2)}
    for name, logit in scores.items():
        c = choices["methods"][name]
        p = prob[name] = 1 / (1 + np.exp(-(c["platt"][0] * logit + c["platt"][1])))
        unsure = M.is_unsure(p, c["unsure_limits"], rows["quality"]) if c["policy"]["use_unsure"] else no
        call[name] = M.calls(pid, p, unsure, c["policy"]["threshold"], c["policy"]["sustain"])
    return prob, call


def evaluate(store, choices, scores, n_boot=1000, decided=None, rematch=True):
    """Every method on one set of patients. decided: risks and calls worked out before (cross-checked validation)."""
    rows, pts = store.rows, store.patients
    y, pid = rows["y"], rows["pid"]
    prob, call = decided or decide(rows, choices, scores)
    out = {}
    for where, sites in (("A and B", "AB"), ("A", "A"), ("B", "B")):
        site = np.isin(pts["hosp"], list(sites)).astype(float)
        pp = {n: M.per_patient(rows, pts, c) for n, c in call.items()}
        rank = {n: M.Ranking(y, scores.get(n, rows.get(n)), pid) for n in call}
        point = {n: dict(M.summary(pp[n], site), **dict(zip(("auroc", "auprc"), rank[n](site)))) for n in call}
        draws = {n: {k: [] for k in point[n]} for n in call}
        for w in M.resamples(pts["hosp"], n_boot):
            for n in call:
                for k, v in dict(M.summary(pp[n], w * site), **dict(zip(("auroc", "auprc"), rank[n](w * site)))).items():
                    draws[n][k].append(v)
        res = {"septic": int((site * (pts["onset"] >= 0)).sum()), "never": int((site * (pts["onset"] == -1)).sum()),
               "late_left_out": int((site * (pts["onset"] == -2)).sum()), "methods": {}}
        m = site[pid] > 0
        for n in call:
            res["methods"][n] = {k: {"value": float(v), "ci95": M.interval(draws[n][k])} for k, v in point[n].items()}
            if n in prob:
                res["methods"][n]["calibration"] = M.calibration(y[m], prob[n][m])
                refs = {"minus_NEWS2": "NEWS2", "minus_primary": choices["primary"]}
                if n.endswith("_A"):
                    refs["minus_same_size"] = n[:-1] + "AB_small"
                for label, ref in refs.items():
                    if ref != n:
                        res["methods"][n][label] = {
                            k: {"value": float(point[n][k] - point[ref][k]),
                                "ci95": M.interval(np.subtract(draws[n][k], draws[ref][k]))}
                            for k in ("detected", "workload_per_day", "auroc", "auprc")}
        out[where] = res
    out["answer"] = answer(out, choices["primary"])
    if not rematch:
        return out
    # secondary only: the threshold is chosen again on these patients, to match NEWS2's workload exactly
    p = prob[choices["primary"]]
    unsure = M.is_unsure(p, choices["methods"][choices["primary"]]["unsure_limits"], rows["quality"])
    policy, got = M.tune(rows, pts, p, unsure, out["A and B"]["methods"]["NEWS2"]["workload_per_day"]["value"])
    out["secondary_rematched_on_these_patients"] = dict(got, policy=policy)
    return out


def answer(res, primary):
    """Rule 3: the only wording the main question may be answered with."""
    d = res["A and B"]["methods"][primary]["minus_NEWS2"]["detected"]
    work = [res["A and B"]["methods"][n]["workload_per_day"]["value"] for n in (primary, "NEWS2")]
    sites = [res[h]["methods"][primary]["minus_NEWS2"]["detected"]["value"] for h in "AB"]
    if work[0] > 1.1 * work[1]:
        return "not answered: Prodrome's workload was more than 10% above NEWS2's"
    if d["ci95"][0] > 0:
        return "Prodrome detects more septic patients than NEWS2" + (
            "" if min(sites) >= 0 else ", but not at both hospitals")
    return "NEWS2 detects more septic patients than Prodrome" if d["ci95"][1] < 0 else "no clear difference"


def final(root, out, open_final_test=False, log=print):
    choices = Path(out, "choices.json")
    if not choices.exists():
        raise SystemExit("no choices.json: every choice is fixed on validation patients before the final test is opened")
    if Path(out, "final_results.json").exists():
        raise SystemExit("the final test has already been run: final_results.json")
    choices = json.loads(choices.read_text())
    arms = {m.split("_")[1] for m in choices["methods"]}
    build(root, out, "final_test", {a: ARMS[a] for a in sorted(arms)}, open_final_test, log=log)
    store, scores = Store(out, "final_test"), {}
    for name in choices["methods"]:
        kind, arm, sites = name.split("_", 2)
        s = []
        for seed in range(1) if kind == "lr" else SEEDS:
            folder = Path(out, "runs", run_name(kind, arm, sites, seed))
            if kind == "net":
                net = ProdromeTransformer()
                net.load_state_dict(torch.load(folder / "net.pt", map_location="cpu", weights_only=True))
                s.append(predict_net(net, store, arm))
            else:
                s.append(predict_simple(folder, store, arm))
        scores[name] = np.mean(s, 0)
        log("scored " + name)
    res = evaluate(store, choices, scores)
    _save(Path(out, "final_results.json"), lambda f: f.write(json.dumps(res, indent=1, default=float).encode()))
    log(res["answer"])
    return res


# ------------------------------------------------------------------ helpers
def export(root, path):
    """Zip of the training and validation patients and their lists. The final test never leaves this computer."""
    ids = {p: read_part(root, p) for p in ("train", "val")}
    where = {i: h for h in "AB" for i in _names(root, h)}

    def write(f):
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for p in ids:
                z.write(Path(root, FOLDER, p + ".txt"), "%s/%s.txt" % (FOLDER, p))
                for i in ids[p]:
                    rel = "training_set%s/%s.psv" % (where[i], i)
                    z.write(Path(root, rel), rel)
    _save(path, write)
    print("%s: %d patients, %.0f MB" % (path, sum(map(len, ids.values())), os.path.getsize(path) / 1e6))


def peak_memory_gb():
    try:
        import psutil
        m = psutil.Process().memory_info()
        return getattr(m, "peak_wset", m.rss) / 1e9
    except ImportError:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def timing(out, steps=60):
    """Seconds per training step and per scored row, on training pieces only. Uses throwaway networks."""
    import tempfile
    tr, dev = Store(out, "train"), device()
    res = {"device": dev, "threads": torch.get_num_threads(), "pieces": tr.n_pieces, "rows": len(tr.rows["y"])}
    global PRE, SUP
    keep = PRE, SUP
    with tempfile.TemporaryDirectory() as tmp:
        for name, stages in (("warm_up", (1, 0)), ("pretrain", (1, 0)), ("supervised", (0, 1))):
            PRE, SUP = stages
            n = 5 if name == "warm_up" else steps
            t = time.time()
            net = train_net(tr, "current", "AB", 0, Path(tmp, name), max_steps=n, log=lambda m: None)
            res[name + "_s_per_step"] = (time.time() - t) / n
        PRE, SUP = keep
        t = time.time()
        n = len(predict_net(net, tr, "current", pieces=[0]))
        res["predict_s_per_1000_rows"] = (time.time() - t) / n * 1000
    res["peak_memory_gb"] = peak_memory_gb()
    if dev == "cuda":
        res["peak_gpu_memory_gb"] = torch.cuda.max_memory_allocated() / 1e9
    print(json.dumps(res, indent=1))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["build", "all", "final", "export", "time"])
    ap.add_argument("--root", help="folder with training_setA, training_setB and phase3_split")
    ap.add_argument("--out", required=True, help="work folder outside Git and OneDrive (for export: the zip to write)")
    ap.add_argument("--max-pieces", type=int, help="build: only this many training pieces (timing)")
    ap.add_argument("--open-final-test", action="store_true", help="final: open the locked final test set. Once.")
    a = ap.parse_args(argv)
    if a.step in ("build", "final", "export") and not a.root:
        ap.error("--root is needed")
    if a.step == "build":
        for part in ("train",) if a.max_pieces else ("train", "val"):
            build(a.root, a.out, part, max_pieces=a.max_pieces)
    elif a.step == "all":
        run_all(a.out)
    elif a.step == "final":
        final(a.root, a.out, a.open_final_test)
    elif a.step == "export":
        export(a.root, a.out)
    else:
        timing(a.out)


if __name__ == "__main__":
    main()
