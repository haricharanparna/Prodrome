"""Phase 3: the locked split, building in pieces, resuming after a crash, the measures and the decision rules."""
import csv
import json

import numpy as np
import pytest

pytest.importorskip("torch")
import torch                                                                          # noqa: E402
from prodrome.phase3 import metrics as M, run as R, simple as Q, split as S, store as St  # noqa: E402

HEAD = "HR|O2Sat|Temp|SBP|Resp|FiO2|WBC|Age|Gender|ICULOS|SepsisLabel\n"


def write_stay(path, hours, onset, rng):
    rows = []
    for h in range(1, hours + 1):
        sick = max(0, 1 - (onset - h) / 10) if onset else 0
        v = [80 + 25 * sick + rng.normal(0, 4), 97 - 3 * sick, 37 + sick, 120 - 20 * sick, 16 + 6 * sick + rng.normal(0, 1)]
        temp = "%.1f" % v[2] if h % 4 == 1 else "NaN"
        rows.append("%.0f|%.0f|%s|%.0f|%.0f|NaN|NaN|60|1|%d|%d" % (v[0], v[1], temp, v[3], v[4], h, onset and h >= onset - 6))
    path.write_text(HEAD + "\n".join(rows) + "\n")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """A small made-up Challenge folder with its split, and the model inputs built from it."""
    mp = pytest.MonkeyPatch()
    root, rng = tmp_path_factory.mktemp("c2019"), np.random.default_rng(0)
    for hosp, first in (("A", 0), ("B", 100000)):
        d = root / ("training_set" + hosp)
        d.mkdir()
        for i in range(60):
            write_stay(d / ("p%06d.psv" % (first + i)), 24, 20 if i % 3 == 0 else 0, rng)
        write_stay(d / ("p%06d.psv" % (first + 99)), 8, 0, rng)                       # too short: not eligible
    used = root / "used.csv"
    with open(used, "w", newline="") as f:
        csv.writer(f).writerows([["id"]] + [["p%06d" % i] for i in range(12)])
    mp.setattr(S, "CHECKSUMS", root / "split.json")
    mp.setattr(S, "FINAL_SEPTIC", {"A": 5, "B": 5})
    mp.setattr(S, "VAL_SEPTIC", {"A": 6, "B": 6})
    mp.setattr(S.make_split, "__defaults__", (S.SEED, S.FINAL_SEPTIC, S.VAL_SEPTIC))
    mp.setattr(St, "PIECE", 14)
    args = ["--root", str(root), "--used", str(used), "--workers", "1"]
    S.main(args + ["--write-checksums"])
    S.main(args)                                                                      # the same split again
    out = root / "work"
    for part in ("train", "val"):
        St.build(str(root), out, part, log=lambda m: None)
    yield root, out
    mp.undo()


# ------------------------------------------------------------------ the split
def test_used_patients_are_only_ever_in_training(world):
    parts = {p: set(S.read_ids(world[0], p)) for p in S.PARTS}
    used = {"p%06d" % i for i in range(12)}
    assert used <= parts["train"] and not used & (parts["val"] | parts["final_test"])
    assert sum(map(len, parts.values())) == len(set.union(*parts.values())) == 120        # nobody twice, 2 not eligible
    info = json.loads(S.CHECKSUMS.read_text())["parts"]
    assert info["final_test"]["counts"]["A"] == {"septic": 5, "late": 0, "never": 10}


def test_final_test_needs_the_flag_and_each_opening_is_logged(world, tmp_path):
    root, out = world
    with pytest.raises(PermissionError):
        S.read_part(root, "final_test")
    with pytest.raises(PermissionError):
        St.build(str(root), tmp_path, "final_test")
    with pytest.raises(SystemExit):
        R.final(str(root), tmp_path, open_final_test=True)                            # no choices fixed yet
    log = root / "phase3_split" / "final_test_opened.log"
    assert not log.exists()
    assert len(S.read_part(root, "final_test", open_final_test=True)) == 30 and log.exists()


def test_the_ordinary_loader_never_reads_final_test_patients(world):
    from prodrome.datasets import challenge2019 as C
    got = {s["id"] for s in C.load_challenge(str(world[0]))}
    assert len(got) == 122 - 30 and not got & set(S.read_ids(world[0], "final_test"))
    with pytest.raises(SystemExit):
        C.locked_ids("somewhere/without/lists")                                       # the real dataset, no lists: refuse


def test_a_changed_patient_list_is_refused(world):
    f = world[0] / "phase3_split" / "val.txt"
    keep = f.read_text()
    f.write_text(keep + "p000001\n")
    with pytest.raises(SystemExit):
        S.read_part(world[0], "val")
    f.write_text(keep)


def test_the_committed_split_keeps_its_promises():
    info = json.loads((S.Path(S.__file__).with_name("split.json")).read_text())
    p = info["parts"]
    assert info["used_patients"]["n"] == 4000 and sum(v["n"] for v in p.values()) == info["eligible"]
    assert (p["final_test"]["counts"]["A"]["septic"], p["final_test"]["counts"]["B"]["septic"]) == (300, 230)
    assert "p0" not in json.dumps(info)                                               # checksums only, no patient ids


# ------------------------------------------------------------------ building in pieces
def test_stored_rows_are_exactly_the_models_windows(world):
    from prodrome.datasets.build import assemble
    from prodrome.datasets.challenge2019 import read_stay
    from prodrome.model import build_inputs, make_sequences
    paths = sorted((world[0] / "training_setA").glob("*.psv"))[:5]
    index, X = St.make_piece([str(p) for p in paths], {"current": {}})
    c = assemble([read_stay(str(p)) for p in paths])
    pg, gl, r1h = build_inputs(c)
    xs, y, idx = make_sequences(pg, gl, c.y, 1, r1h=r1h)
    on_the_hour = idx[:, 1] % 12 == 0
    back = St.expand(torch.from_numpy(X["current"]))
    assert set(back) == set(xs) and np.array_equal(index["y"], y.numpy()[on_the_hour])
    assert all(torch.equal(back[k], xs[k][on_the_hour]) for k in xs)


def test_building_again_only_makes_missing_pieces(world):
    root, out = world
    f = out / "train" / "wide_001.npy"
    before, other = f.read_bytes(), (out / "train" / "wide_000.npy").stat().st_mtime_ns
    f.unlink()
    St.build(str(root), out, "train", log=lambda m: None)
    assert f.read_bytes() == before and (out / "train" / "wide_000.npy").stat().st_mtime_ns == other


def test_patient_status_matches_the_split(world):
    s = St.Store(world[1], "val")
    assert (s.patients["onset"] >= 0).sum() == 12 and (s.patients["onset"] == M.NEVER).sum() == 24
    assert len(s.rows["y"]) == s.start[-1] and s.rows["pid"].max() == 35


def test_baseline_alternatives_learn_from_unusual_readings():
    from prodrome.baseline import PersonalBaseline
    from prodrome.config import BASE_FEATURES
    X = np.full((1, 12 * 12, len(BASE_FEATURES)), np.nan)
    X[0, :, 0] = 78 + 25.0                                                            # above the 18 bpm limit, under 29
    learned = {}
    for arm in ("current", "wide", "open6"):
        pb = PersonalBaseline(1, **St.ARMS[arm])
        pb.run(X)
        learned[arm] = pb.mu[0, 0] - 78
    assert learned["current"] == 0 and learned["wide"] > 15 and learned["open6"] > 15


# ------------------------------------------------------------------ resuming
def test_a_crashed_run_continues_to_exactly_the_same_network(world, tmp_path, monkeypatch):
    """Stopped once while pretraining and again while training (3 pieces a pass, 1 + 2 passes)."""
    monkeypatch.setattr(R, "PRE", 1)
    monkeypatch.setattr(R, "SUP", 2)
    monkeypatch.setattr(R, "IN_MEMORY", 1)
    tr = St.Store(world[1], "train")
    tr.n_pieces = 3
    kw = dict(arm="current", sites="AB", seed=3, dev="cpu", save_every=0, log=lambda m: None)
    whole = R.train_net(tr, folder=tmp_path / "whole", **kw).state_dict()
    real, left = R._load, [0]

    def crash(*a):
        left[0] -= 1
        if left[0] < 0:
            raise KeyboardInterrupt
        return real(*a)
    monkeypatch.setattr(R, "_load", crash)
    for pieces_done in (2, 3):
        left[0] = pieces_done
        with pytest.raises(KeyboardInterrupt):
            R.train_net(tr, folder=tmp_path / "cut", **kw)
        assert (tmp_path / "cut" / "checkpoint.pt").exists()
        torch.manual_seed(99)
    with pytest.raises(SystemExit):
        R.train_net(tr, folder=tmp_path / "cut", **dict(kw, seed=4))                  # another run's checkpoint
    left[0] = 4
    again = R.train_net(tr, folder=tmp_path / "cut", **kw).state_dict()                # exactly the 4 pieces left
    assert all(torch.equal(whole[k], again[k]) for k in whole) and not (tmp_path / "cut" / "checkpoint.pt").exists()


# ------------------------------------------------------------------ measures
def test_calls_count_reviews_and_keep_quiet_for_four_hours():
    s = np.array([1, 1, 1, 1, 1, 0, 1, 1.0])
    pid, no = np.zeros(8, int), np.zeros(8, bool)
    assert list(M.calls(pid, s, no, 0.5)) == [1, 0, 0, 0, 1, 0, 0, 0]
    assert list(M.calls(pid, s, no, 0.5, sustain=3)) == [0, 0, 1, 0, 0, 0, 0, 0]
    unsure = np.array([1, 0, 0, 1, 1, 1, 1, 1], bool)
    assert list(M.calls(pid, s, unsure, 0.5)) == [2, 1, 0, 0, 0, 0, 2, 0]                 # an ALERT may follow a REVIEW
    assert list(M.calls(np.array([0, 0, 1, 1]), np.ones(4), np.zeros(4, bool), 0.5)) == [1, 0, 1, 0]


def test_workload_counts_reviews_but_detection_does_not():
    pts = {"onset": np.array([20, -1, -2]), "hosp": np.array(list("AAB"))}
    pid, hour = np.repeat([0, 1, 2], 24), np.tile(np.arange(24), 3)
    call = np.zeros(72, np.int8)
    call[10], call[24 + 3], call[24 + 9], call[48] = 2, 2, 1, 1
    m = M.summary(M.per_patient({"pid": pid, "hour": hour}, pts, call))
    assert m["detected"] == 0 and m["detected_or_reviewed"] == 1
    assert m["workload_per_day"] == 2 and m["false_alarms_per_day"] == m["reviews_per_day"] == 1     # late onset left out


def test_ranking_agrees_with_scikit_learn_also_when_patients_are_reweighted():
    from sklearn.metrics import average_precision_score, roc_auc_score
    rng = np.random.default_rng(0)
    y, s, pid = rng.integers(0, 2, 400), rng.integers(0, 30, 400) / 30, rng.integers(0, 40, 400)
    w = rng.integers(0, 3, 40).astype(float)
    r = M.Ranking(y, s, pid)
    assert r() == pytest.approx((roc_auc_score(y, s), average_precision_score(y, s)))
    assert r(w) == pytest.approx((roc_auc_score(y, s, sample_weight=w[pid]),
                                  average_precision_score(y, s, sample_weight=w[pid])))


# ------------------------------------------------------------------ decision rules
def test_a_gain_must_be_big_steady_and_certain():
    ok = {"seeds_1": [0.72] * 5, "seeds_2": [0.70] * 5, "ci95": [0.002, 0.04]}
    assert R.clearly_better(ok)
    assert not R.clearly_better(dict(ok, seeds_1=[0.705] * 5))                         # too small
    assert not R.clearly_better(dict(ok, seeds_1=[0.80, 0.80, 0.80, 0.69, 0.69]))      # not steady
    assert not R.clearly_better(dict(ok, ci95=[-0.001, 0.04]))                         # not certain


def test_the_answer_follows_the_rule():
    def res(ci, work=1.0, b=0.1):
        m = lambda d, w: {"minus_NEWS2": {"detected": {"value": d, "ci95": ci}}, "workload_per_day": {"value": w}}
        return {h: {"methods": {"net": m(d, work), "NEWS2": m(0, 1.0)}} for h, d in (("A and B", 0.1), ("A", 0.1), ("B", b))}
    assert R.answer(res([0.02, 0.2]), "net") == "Prodrome detects more septic patients than NEWS2"
    assert R.answer(res([0.02, 0.2], b=-0.1), "net").endswith("not at both hospitals")
    assert R.answer(res([-0.02, 0.2]), "net") == "no clear difference"
    assert R.answer(res([-0.2, -0.02]), "net").startswith("NEWS2 detects more")
    assert R.answer(res([0.02, 0.2], work=1.2), "net").startswith("not answered")


def test_everything_runs_from_training_to_the_final_test_once(world, monkeypatch):
    root, out = world
    monkeypatch.setattr(R, "SEEDS", range(2))
    monkeypatch.setattr(R, "PRE", 1)
    monkeypatch.setattr(R, "SUP", 1)
    monkeypatch.setattr(R, "NEWS2_LIMIT", 1)
    monkeypatch.setattr(R, "GBM_TREES", 5)
    monkeypatch.setattr(R, "_groups", lambda n, *_: [np.array([0])])                   # one piece is enough here
    for name, n in (("choose_baseline", 20), ("choose", 20), ("evaluate", 20)):
        f = getattr(R, name)
        monkeypatch.setattr(f, "__defaults__", tuple(n if d in (1000, 2000) else d for d in f.__defaults__))
    quiet = lambda m: None
    c = R.run_all(out, quiet)
    assert c["primary"].split("_")[0] in ("net", "lr", "gbm") and c["primary"] in c["methods"]
    assert all(m["validation"]["workload_per_day"] <= 10 for m in c["methods"].values())
    stamp = (out / "runs" / "net_off_AB_s0" / "val.npy").stat().st_mtime_ns
    assert R.run_all(out, quiet) == c                                                  # nothing is trained twice
    assert (out / "runs" / "net_off_AB_s0" / "val.npy").stat().st_mtime_ns == stamp
    with pytest.raises(PermissionError):
        R.final(str(root), out, log=quiet)
    r = R.final(str(root), out, open_final_test=True, log=quiet)
    assert r["A"]["septic"] == r["B"]["septic"] == 5 and r["answer"]
    methods = r["A and B"]["methods"]
    assert "calibration" in methods[c["primary"]] and "minus_NEWS2" in methods[c["primary"]]
    a_only = next(m for m in methods if m.endswith("_A"))
    assert {"minus_NEWS2", "minus_primary", "minus_same_size"} <= set(methods[a_only])
    with pytest.raises(SystemExit):
        R.final(str(root), out, open_final_test=True, log=quiet)                       # only once


def test_the_cloud_copy_has_no_final_test_patients(world, tmp_path):
    import zipfile
    R.export(str(world[0]), tmp_path / "dev.zip")
    names = zipfile.ZipFile(tmp_path / "dev.zip").namelist()
    locked = set(S.read_ids(world[0], "final_test"))
    assert len(names) == 90 + 2 and not any(n.split("/")[-1][:-4] in locked for n in names)
    assert not any("final_test" in n for n in names)


# ------------------------------------------------------------------ simple models only (plan change of 24 December 2026)
def test_no_input_or_score_uses_a_later_hour(world, tmp_path):
    ids = S.read_ids(world[0], "train")[:6]
    assert Q.cut_short(str(world[0]), ids, tmp_path) >= 6 * 15


def test_the_check_for_later_hours_notices_a_leak(world, tmp_path, monkeypatch):
    real = Q.make_piece

    def leaky(paths, arms):
        index, X = real(paths, arms)
        return dict(index, sbp=index["sbp"] + len(open(paths[0]).readlines())), X          # knows how long the record is
    monkeypatch.setattr(Q, "make_piece", leaky)
    with pytest.raises(SystemExit):
        Q.cut_short(str(world[0]), S.read_ids(world[0], "train")[:2], tmp_path)


def test_a_repeated_reading_is_not_new_and_blood_pressure_is_never_carried_forward(tmp_path):
    """Heart rate, temperature and blood pressure measured once, then empty rows: only the first hour has a reading."""
    d = tmp_path / "training_setA"
    d.mkdir()
    rows = ["%s|97|%s|%s|16|NaN|NaN|60|1|%d|0" % (("110", "38.5", "90", h) if h == 3 else ("NaN", "NaN", "NaN", h)) for h in range(1, 25)]
    (d / "p000001.psv").write_text(HEAD + "\n".join(rows) + "\n")
    index, X = St.make_piece([str(d / "p000001.psv")], {"current": {}})
    at = {h: k for k, h in enumerate(index["hour"])}
    assert index["sbp"][at[3]] == 90 and np.isnan(np.delete(index["sbp"], at[3])).all()
    now = St.expand(torch.from_numpy(X["current"]))
    seen = now["pulse"][:, -1, 2 * len(St.GROUPS["pulse"])].numpy()                       # is there a heart rate right now?
    assert seen[at[3]] == 1 and seen[at[5]:].sum() == 0
    from prodrome.baseline import PersonalBaseline
    from prodrome.datasets.build import assemble
    from prodrome.datasets.challenge2019 import read_stay
    c = assemble([read_stay(str(d / "p000001.psv"))])
    pb = PersonalBaseline(1)
    pb.run(c.X, c.fresh)
    assert c.fresh[0, :, 0].sum() == 1 and pb.n[0, 0] <= 1                                 # one reading, shown for an hour


def test_sepsis_after_the_record_ends_is_neither_caught_nor_missed(tmp_path):
    d = tmp_path / "training_setA"
    d.mkdir()
    rng = np.random.default_rng(0)
    write_stay(d / "p000001.psv", 20, 24, rng)                                            # labelled from hour 18, record ends at 20
    write_stay(d / "p000002.psv", 24, 20, rng)
    index, _ = St.make_piece([str(d / n) for n in ("p000001.psv", "p000002.psv")], {"off": St.ARMS["off"]})
    assert list(index["onset"]) == [-2, 19]
    pts = {"onset": index["onset"], "hosp": index["hosp"]}
    pp = M.per_patient(index, pts, np.ones(len(index["y"]), np.int8))
    m = M.summary(pp)
    assert m["detected"] == 1 and m["workload_per_day"] == 0 and pp["late"].sum() == 1
    rows = dict(index, sbp=np.full(len(index["y"]), 90.0))
    got = Q.pressure(rows, pts, np.ones(len(rows["y"])), np.full(len(rows["y"]), 2))
    assert got["A"]["reviews"] == (index["pid"] == 1).sum()


def test_validation_groups_never_share_a_patient_and_keep_the_mix(world):
    va = St.Store(world[1], "val")
    g = Q.folds(va.patients)
    assert len(g) == len(va.patients["onset"]) and set(g) == set(range(5))
    assert np.bincount(g[va.patients["onset"] >= 0], minlength=5).min() >= 2
    assert np.array_equal(g, Q.folds(va.patients))


def test_blood_pressure_question_cannot_be_won_by_always_saying_no():
    n = 400
    pts = {"onset": np.where(np.arange(n) < 40, 12, -1), "hosp": np.where(np.arange(n) % 2, "A", "B")}
    rows = {"pid": np.arange(n), "hour": np.full(n, 6), "quality": np.ones(n)}
    call, p = np.full(n, 2), np.random.default_rng(0).random(n)
    useless = Q.pressure(dict(rows, sbp=np.full(n, 130.0)), pts, p, call, 50)["A and B"]
    assert useless["plain_accuracy"]["value"] == 0.9 and useless["with"]["value"] == 0.5 and not useless["helps"]
    perfect = Q.pressure(dict(rows, sbp=np.where(np.arange(n) < 40, 90.0, 130.0)), pts, p, call, 50)["A and B"]
    assert perfect["with"]["value"] == 1 and perfect["helps"] and perfect["adds_to_own_risk"]
    some = Q.pressure(dict(rows, sbp=np.where(np.arange(n) < 390, np.nan, 90.0)), pts, p, call, 50)["A and B"]
    assert some["reviews"] == 400 and some["with_blood_pressure"] == 10 and some["answer"] == "too few to say"


def test_simple_models_can_train_on_one_hospital(world, tmp_path, monkeypatch):
    monkeypatch.setattr(R, "GBM_TREES", 3)
    tr, va = St.Store(world[1], "train"), St.Store(world[1], "val")
    seen = []
    monkeypatch.setattr(R, "table", lambda st, arm, cols, use=None, real=R.table: (seen.append(use), real(st, arm, cols, use))[1])
    R.train_simple("gbm", tr, va, "off", 0, tmp_path, "A")
    used = seen[0]
    assert used.any() and set(tr.patients["hosp"][tr.rows["pid"][used]]) == {"A"}


def test_the_laptop_run_reports_groups_only_and_stops_before_the_final_test(world, tmp_path, monkeypatch):
    root, out = world
    monkeypatch.setattr(R, "SEEDS", range(2))
    monkeypatch.setattr(R, "GBM_TREES", 5)
    monkeypatch.setattr(R, "NEWS2_LIMIT", 1)
    monkeypatch.setattr(Q, "SHUFFLES", 1)
    monkeypatch.setattr(Q, "FEW", 1)
    monkeypatch.setattr(M, "resamples", lambda hosp, n, seed=0, real=M.resamples: real(hosp, 10, seed))
    monkeypatch.setattr(St, "PIECE", 14)
    for part in ("train", "val"):
        St.build(str(root), tmp_path, part, log=lambda m: None)
    opened = root / "phase3_split" / "final_test_opened.log"
    before = opened.read_text() if opened.exists() else None
    r = Q.everything(str(root), tmp_path, log=lambda m: None)
    assert (opened.read_text() if opened.exists() else None) == before and not (tmp_path / "final_test").exists()
    text = json.dumps(r, default=float)
    assert not any(i in text for p in S.PARTS for i in S.read_ids(root, p))
    assert r["chosen_for_the_final_test"]["primary"] in r["held_out"]["A"]["methods"] and "not final" in r["status"]
    assert "net" not in {m.split("_")[0] for m in r["held_out"]["A and B"]["methods"]}
    again = Q.everything(str(root), tmp_path, log=lambda m: None)
    assert again["chosen_for_the_final_test"] == r["chosen_for_the_final_test"]            # carries on, chooses nothing twice


def test_luck_counts_the_same_hours_in_patients_without_sepsis():
    from prodrome.phase3.luck import windows
    # patient 0: sepsis at hour 20. 1: ALERT in the same hours. 2: ALERT too early. 3: record ends first. 4: other hospital.
    hours = [30, 30, 30, 10, 30]
    rows = {"pid": np.repeat(np.arange(5), hours), "hour": np.concatenate([np.arange(h) for h in hours])}
    pts = {"onset": np.array([20, -1, -1, -1, -1]), "hosp": np.array(["A", "A", "A", "A", "B"])}
    call = np.zeros(len(rows["pid"]), np.int8)
    for p, h in ((0, 19), (1, 8), (2, 7), (3, 9), (4, 12)):
        call[(rows["pid"] == p) & (rows["hour"] == h)] = 1
    got, same = windows(rows, pts, call)
    assert got.tolist() == [1] and same.tolist() == [.5]
    call[(rows["pid"] == 0)] = 0
    call[(rows["pid"] == 0) & (rows["hour"] == 20)] = 1                                     # at onset is too late
    assert windows(rows, pts, call)[0].tolist() == [0]


def test_calls_and_shares_are_matched_between_cutoffs():
    from prodrome.phase3.extra import at_rate, rate_for
    rate, share = np.array([.5, 1., 2.]), np.array([.2, .6, .6])
    assert at_rate(rate, share, .75) == pytest.approx(.4) and at_rate(rate, share, .25) == pytest.approx(.1)
    assert rate_for(rate, share, .4) == pytest.approx(.75) and rate_for(rate, share, .6) == 1. and np.isnan(rate_for(rate, share, .7))
