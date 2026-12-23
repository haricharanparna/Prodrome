"""One test group per rule in DATA_RULES.md."""
import numpy as np
import pytest

pytest.importorskip("torch")
from prodrome import train as T                                                       # noqa: E402
from prodrome.alerting import policy_metrics                                          # noqa: E402
from prodrome.baseline import PersonalBaseline, PRIOR_MU                              # noqa: E402
from prodrome.config import BASE_FEATURES, DERIVED, EPOCHS_PER_HOUR as H, FEATURES    # noqa: E402
from prodrome.datasets import load_cohort_file, save_cohort                           # noqa: E402
from prodrome.datasets.build import assemble, sample_fresh, to_hourly                 # noqa: E402
from prodrome.datasets.mimic import _filed                                            # noqa: E402
from prodrome.datasets.sepsis3 import onset_time                                      # noqa: E402
from prodrome.evaluate import (LATE, NEVER, eval_onset, fingerprint, patient_metrics, split_people,  # noqa: E402
                               subgroups, subjects)
from prodrome.model import build_inputs                                               # noqa: E402
from prodrome.simulate import simulate_cohort                                         # noqa: E402

HR, TEMP, RR = (BASE_FEATURES.index(f) for f in ("hr", "t_core", "resp_rate"))


def stay(i=0, hours=40, onset_h=None, hr=lambda t: 80.0, step=1.0, **kw):
    t = np.arange(0, hours, step)
    v = {"hr": np.array([hr(x) for x in t], float), "rr": np.full(len(t), 16.0), "temp": np.full(len(t), 37.0),
         "spo2": np.full(len(t), 97.0)}
    return dict({"id": i, "age": 60, "sex": 0, "hours": float(hours), "onset_h": onset_h,
                 "series": {k: (t, x) for k, x in v.items()}}, **kw)


# ------------------------------------------------------------------ 1. one reading counts once
def test_an_hourly_value_counts_once_not_twelve_times():
    c = assemble([stay(hr=lambda t: 80 + 10 * np.sin(t))], max_hours=40)
    assert np.isfinite(c.X[0, :, HR]).mean() > 0.95                    # shown all the time ...
    assert c.fresh[0, :, HR].sum() == 40                               # ... but 40 readings
    pb = PersonalBaseline(1)
    _, _, cusum, _ = pb.run(c.X, c.fresh)
    assert pb.n[0, HR] <= 40
    moved = np.flatnonzero(np.diff(cusum[0])) + 1
    assert set(moved) <= set(np.flatnonzero(c.fresh[0].any(1)))        # drift moves only on new readings
    old = PersonalBaseline(1)
    old.run(c.X)
    assert old.n[0, HR] > 400                                          # the old behaviour: every copy counted


def test_carrying_a_value_forward_changes_nothing_the_baseline_learned():
    x = 78 + np.random.default_rng(0).normal(0, 6, 60)
    held = np.full((1, 720, len(BASE_FEATURES)), np.nan)
    held[0, :, HR] = np.repeat(x, 12)
    fresh = np.zeros(held.shape, bool)
    fresh[0, ::12, HR] = True
    once = np.where(fresh, held, np.nan)                               # the same hourly readings, not carried forward
    a, b = PersonalBaseline(1), PersonalBaseline(1)
    ca, cb = a.run(once)[2], b.run(held, fresh)[2]
    k = FEATURES.index("hr")
    assert a.mu[0, k] == pytest.approx(b.mu[0, k]) and a.var[0, k] == pytest.approx(b.var[0, k])
    assert ca[0, -1] == pytest.approx(cb[0, -1])


def steady(every, value=90.0, hours=72, only=(HR,)):
    """One vital sign (or several) read every `every` epochs and shown in between, as charted data are."""
    X = np.full((1, hours * H, len(BASE_FEATURES)), np.nan)
    X[0, :, list(only)] = value
    fresh = np.zeros(X.shape, bool)
    fresh[0, ::every, list(only)] = True
    return X, fresh


def learned(every, hours):
    pb = PersonalBaseline(1)
    pb.run(*steady(every, hours=hours))
    return (pb.mu[0, HR] - PRIOR_MU[HR]) / (90 - PRIOR_MU[HR])


@pytest.mark.parametrize("hours, share", [(6, 0.75), (24, 0.92), (72, 0.98)])
def test_baseline_learns_by_the_clock_at_any_reading_rate(hours, share):
    assert learned(1, hours) == pytest.approx(share, abs=0.01)          # 5-minute data: as before
    assert learned(12, hours) == pytest.approx(share, abs=0.04)         # hourly data: the same speed
    assert learned(3, hours) == pytest.approx(share, abs=0.02)          # every 15 minutes


def test_long_run_half_life_is_24_hours_at_any_reading_rate():
    for every in (1, 12):
        pb = PersonalBaseline(1)
        pb.mu[:], pb.learned[:], pb.gap[:] = PRIOR_MU, 1e6, every - 1    # long past the fast early phase
        pb.run(*steady(every, hours=24))
        assert (pb.mu[0, HR] - 78) / 12 == pytest.approx(0.5, abs=0.02)


def test_drift_score_builds_by_the_clock_at_any_reading_rate():
    def score(every, hours=6):
        pb = PersonalBaseline(1)
        x, f = np.full((1, len(FEATURES)), np.nan), np.zeros((1, len(FEATURES)), bool)
        x[0], f[0] = PRIOR_MU, True
        for t in range(hours * H + 1):
            pb.mu[:] = PRIOR_MU - 0.6 * np.sqrt(pb.var)          # constant drift
            pb.step(x, f if t % every == 0 else np.zeros_like(f))
        return pb.cusum[0]
    assert score(1) == pytest.approx(score(12), rel=0.02)


def test_one_reading_after_a_long_gap_counts_for_an_hour_at_most():
    def after(gap):
        X = np.full((1, gap + 1, len(BASE_FEATURES)), np.nan)
        X[0, [0, gap], HR] = 78.0, 90.0
        pb = PersonalBaseline(1)
        pb.run(X)
        return pb.mu[0, HR], pb.learned[0, HR]
    assert after(12) == after(12 * 10) and after(12)[1] == 1 + 12 and after(6)[1] == 1 + 6


def test_an_hourly_vital_sign_does_not_inflate_a_5_minute_one():
    """Heart rate every 5 minutes with temperature every hour: heart rate must keep its own 5-minute weight."""
    X, f = steady(1, hours=6)
    X[0, :, TEMP] = 36.9
    f[0, ::12, TEMP] = True
    pb = PersonalBaseline(1)
    pb.run(X, f)
    assert pb.learned[0, HR] == 6 * H and pb.learned[0, TEMP] == 1 + 5 * 12


def test_the_same_number_measured_again_is_a_new_reading():
    v, new = sample_fresh({"hr": ([0.0, 1.0], [80.0, 80.0])}, "hr", np.arange(0, 3, 0.25), 1.0)
    assert list(np.flatnonzero(new)) == [0, 4] and np.isnan(v[-1])


def test_variability_and_trend_need_enough_real_readings():
    hourly, live = (assemble([stay(step=s)], max_hours=40) for s in (1.0, 1 / 12))
    for c, known in ((hourly, False), (live, True)):
        pb = PersonalBaseline(1)
        pb.run(c.X, c.fresh)
        for f in ("rr_var", "temp_trend"):
            assert np.isfinite(pb.X_full[0, 100:400, FEATURES.index(f)]).any() == known


def test_five_minute_data_are_treated_as_before():
    c = simulate_cohort(5, 24, seed=3)
    X = np.where(np.isnan(c.X), PRIOR_MU[:len(BASE_FEATURES)], c.X)
    a, b = PersonalBaseline(5).run(X), PersonalBaseline(5).run(X, np.ones(X.shape, bool))
    assert all(np.array_equal(x, y) for x, y in zip(a, b))


# ------------------------------------------------------------------ 2. no value before it could be known
def test_challenge_row_is_usable_only_when_its_hour_is_over(tmp_path):
    from prodrome.datasets.challenge2019 import read_stay
    f = tmp_path / "p1.psv"
    rows = ["%d|37|16|97|60|0|%d|%d" % (100 + h, h + 1, int(h >= 20)) for h in range(40)]
    f.write_text("HR|Temp|Resp|O2Sat|Age|Gender|ICULOS|SepsisLabel\n" + "\n".join(rows) + "\n")
    st = read_stay(str(f))
    c = assemble([st], max_hours=40)
    hr = c.X[0, :, HR]
    assert np.isnan(hr[:H]).all()                                      # nothing is known during the first hour
    assert hr[H] == 100 and hr[2 * H - 1] == 100 and hr[2 * H] == 101
    assert c.onset[0] == 26 * H                                        # start of the onset hour: never overstates warning


def test_challenge_uses_the_iculos_clock_not_the_row_number(tmp_path):
    from prodrome.datasets.challenge2019 import read_stay
    f = tmp_path / "p1.psv"
    f.write_text("HR|Age|Gender|ICULOS|SepsisLabel\n" + "\n".join("%d|60|0|%d|0" % (i, i) for i in range(5, 40)) + "\n")
    st = read_stay(str(f))
    assert st["series"]["hr"][0][0] == 5 and st["hours"] == 39


def test_hourly_averages_never_use_the_future():
    base = to_hourly([stay(step=1 / 12, hr=lambda t: 80)])
    late = to_hourly([stay(step=1 / 12, hr=lambda t: 80 if t < 20.5 else 140)])       # changes half-way through hour 20
    a, b = (assemble(s, max_hours=40).X[0, :, HR] for s in (base, late))
    differs = np.flatnonzero(~((a == b) | (np.isnan(a) & np.isnan(b))))
    assert differs[0] == 21 * H                                        # visible only when hour 20 is over


def test_hourly_averaging_does_not_move_the_onset():
    def sick():
        s = stay(step=1 / 12, antibiotics=[20.0], cultures=[20.0])
        del s["onset_h"]
        t = np.arange(0, 40, 1 / 12)
        s["series"]["platelets"] = (t, np.where(t < 18.25, 250.0, 60.0))
        return s
    a, b = assemble([sick()], max_hours=40), assemble(to_hourly([sick()]), max_hours=40)
    assert a.onset[0] == b.onset[0] == round(18.25 * H)


def test_lab_results_count_from_when_they_were_filed():
    got = _filed(np.array([1.0, 2.0, 3.0]), np.array([1.8, np.nan, 2.5]))
    assert got[0] == 1.8 and np.isnan(got[1]) and got[2] == 3.0


# ------------------------------------------------------------------ 3. onset inside the observed record
def test_late_onsets_are_neither_missed_nor_false_alarms():
    c = assemble([stay(0, 100, 30.0), stay(1, 100, 90.0), stay(2, 100), stay(3, 40, 43.0), stay(4, 100, 72.0)])
    assert list(eval_onset(c)) == [30 * H, LATE, NEVER, LATE, 72 * H]
    assert c.y[1, 71 * H] == 0 and assemble([stay(0, 100, 74.0)]).y[0, 70 * H] == 1    # hourly labels stay true
    idx = np.argwhere(c.y >= 0)
    y = c.y[idx[:, 0], idx[:, 1]]
    every = np.full(len(idx), "ok", dtype=object)
    every[np.r_[True, idx[1:, 0] != idx[:-1, 0]]] = "ALERT"             # one alarm at the start of each stay
    m = policy_metrics(idx, every, y, eval_onset(c))
    assert m["septic_patients"] == 2 and m["late_onset_patients"] == 2
    assert m["false_alarms_per_patient_day"] == pytest.approx(1 / 3)   # patient 2 only: 1 alarm in 3 days
    s = (every == "ALERT").astype(float)
    assert patient_metrics(idx, s, 0.5, eval_onset(c))["false_alarms_per_patient_day"] == pytest.approx(1 / 3)


def test_no_label_is_written_where_the_record_has_already_ended():
    c = assemble([stay(0, 40, 43.0)])
    assert (c.y[0, 37 * H:40 * H] == 1).all() and (c.y[0, 40 * H:] == -1).all()


def test_record_begins_at_its_first_vital_sign():
    def late_start(h, **kw):
        s = stay(hours=100, **kw)
        s["series"] = {k: (t[t >= h], v[t >= h]) for k, (t, v) in s["series"].items()}
        return s
    c = assemble([late_start(10), late_start(90), late_start(30, onset_h=20.0)])
    assert c.n_patients == 1                                             # nothing to see in the other two
    assert (c.y[0, :10 * H] == -1).all() and (c.y[0, 10 * H:] == 0).all()


def test_simulated_patients_are_unaffected_by_the_onset_rule():
    c = simulate_cohort(40, 36, seed=1)
    assert np.array_equal(eval_onset(c), c.onset)


# ------------------------------------------------------------------ 4. one definition of sepsis
@pytest.mark.parametrize("rise, septic", [(25.5, False), (26.5, True), (61.5, True), (62.5, False)])
def test_sofa_window_is_24h_before_to_12h_after(rise, septic):
    t = np.arange(0, 100, 0.5)
    got = onset_time(t, np.where(t >= rise, 3, 0) * (t < rise + 0.5), t_susp=50.0)
    assert (got is not None) == septic and (not septic or got == min(rise, 50.0))


def test_onset_is_searched_for_over_the_whole_stay():
    s = stay(hours=120, antibiotics=[90.0], cultures=[90.0])
    del s["onset_h"]
    t = np.arange(0, 120, 1.0)
    s["series"]["platelets"] = (t, np.where(t < 88, 250.0, 60.0))
    c = assemble([s])
    assert c.onset[0] == 88 * H and eval_onset(c)[0] == LATE             # not mistaken for a patient who stayed well


# ------------------------------------------------------------------ 5. no leakage
def many(n=60, per=3):
    return assemble([stay(i, 30, subject="person%d" % (i // per)) for i in range(n)], max_hours=30, site="x")


def test_all_stays_of_a_person_land_in_one_part():
    c = many()
    parts = split_people(c, (0.6, 0.2, 0.2), np.random.default_rng(0))
    who = [set(subjects(c)[p]) for p in parts]
    assert not (who[0] & who[1] or who[0] & who[2] or who[1] & who[2])
    assert sorted(np.concatenate(parts)) == list(range(60)) and [len(w) for w in who] == [12, 4, 4]


def test_split_matches_earlier_runs_when_everyone_has_one_stay():
    c = simulate_cohort(50, 16, seed=0)
    perm = np.random.default_rng(7).permutation(50)
    parts = split_people(c, (0.6, 0.2, 0.2), np.random.default_rng(7))
    assert np.array_equal(np.concatenate(parts), perm)


def test_people_survive_subset_save_and_merge(tmp_path):
    from prodrome.datasets import merge
    c = many()
    assert list(subjects(c.subset([5, 59]))) == ["x:person1", "x:person19"]
    save_cohort(c, tmp_path / "a.npz")
    assert np.array_equal(load_cohort_file(tmp_path / "a.npz").fresh, c.fresh)
    merge.main([str(tmp_path / "a.npz") + ":0.5", "--out", str(tmp_path / "m.npz"), "--rest", str(tmp_path / "r.npz")])
    m, r = load_cohort_file(tmp_path / "m.npz"), load_cohort_file(tmp_path / "r.npz")
    assert m.n_patients + r.n_patients == 60 and not set(subjects(m)) & set(subjects(r))


def test_saved_model_is_refused_on_a_different_split():
    c = many()
    a, b = ([p for p in split_people(c, (0.6, 0.2, 0.2), np.random.default_rng(s))] for s in (0, 1))
    ia, ib = fingerprint(c, a[0], a[1]), fingerprint(c, b[0], b[1])
    assert ia != ib and T.check_split(ia, ia, "x.npz") == ia
    with pytest.raises(SystemExit):
        T.check_split(ia, ib, "x.npz")
    with pytest.raises(SystemExit):
        T.check_split(None, ia, "x.npz")                                # older real-data models: can't be checked


def test_test_patients_cannot_influence_calibration_or_thresholds(tmp_path, monkeypatch):
    A, B = simulate_cohort(60, 20, seed=2), simulate_cohort(12, 20, seed=3)
    te = split_people(A, (0.6, 0.2, 0.2), np.random.default_rng(0))[2]
    X = A.X.copy()
    X[te] = X[te] * 1.3 + 5                                             # very different test patients
    import dataclasses
    import json
    out = []
    for name, a in (("one", A), ("two", dataclasses.replace(A, X=X))):
        monkeypatch.setattr(T, "load_cohort", lambda args, a=a: (a, B))
        T.main(["--quick", "--epochs", "1", "--members", "1", "--pretrain", "0", "--out", str(tmp_path / name)])
        out.append(json.loads((tmp_path / name / "results.json").read_text()))
    assert out[0]["policy"] == out[1]["policy"] and out[0]["policy_validation"] == out[1]["policy_validation"]
    assert out[0]["test_siteA"]["Prodrome"]["AUROC"] != out[1]["test_siteA"]["Prodrome"]["AUROC"]


def test_no_model_input_depends_on_the_future():
    import dataclasses
    from prodrome.model import make_sequences
    a = simulate_cohort(6, 30, seed=4)
    X, cut = a.X.copy(), 20 * H + 5
    X[:, cut:] = 60.0
    out = []
    for c in (a, dataclasses.replace(a, X=X)):
        pg, gl, r1h = build_inputs(c)
        xs, _, idx = make_sequences(pg, gl, np.zeros_like(a.y), 1, r1h=r1h)
        out.append({k: v.numpy()[idx[:, 1] < cut] for k, v in xs.items()})
    assert "hist" in out[0] and all(np.allclose(out[0][k], out[1][k]) for k in out[0])


def test_mimic_is_never_reported_as_an_independent_hospital():
    from prodrome.datasets.cli import LABEL_RULE
    assert "NOT an independent" in T.external_title("mimic") and "overlap" in T.external_title("mimic")
    assert "not independent" in LABEL_RULE["mimic"]
    assert T.external_title("challenge2019") == T.external_title("eicu") == "External site B (shifted population)"


def test_unrecorded_skin_tone_is_not_reported_as_light_skin():
    from prodrome.fairness import GROUPINGS
    c = many()                                                          # real datasets: skin_tone 0 = not recorded
    assert not any(m.any() for k, m in subgroups(c.demo, np.argwhere(c.y >= 0)).items() if k.startswith("skin"))
    assert not any(f(c.demo).any() for f in GROUPINGS["skin tone"].values())


# ------------------------------------------------------------------ 6. fair comparisons
def test_every_single_model_gets_the_same_pretraining(monkeypatch):
    import argparse
    import prodrome.model as M
    calls = []
    monkeypatch.setattr(M, "pretrain", lambda xs, epochs, **kw: ("pre", epochs, kw.get("history", True)))
    monkeypatch.setattr(T, "train_model", lambda xs, y, **kw: calls.append(kw))
    monkeypatch.setattr(T, "predict_logits", lambda m, xs: np.arange(4.0))
    monkeypatch.setattr(T, "seqs", lambda *a, **k: ({}, None, None))
    import torch
    abl = {}
    T.train_single_member_ablations(abl, None, None, None, {}, None, "prog", {}, torch.tensor([0, 1, 0, 1.0]), 1,
                                    argparse.Namespace(epochs=3, pretrain=2))
    assert len(abl) == len(calls) == 5
    assert [c.get("init") and c["init"][1] for c in calls] == [2, 2, 2, 2, None]       # only the last one goes without
    assert "no self-supervised pretraining" in list(abl)[-1]
    assert calls[2]["history"] is False and calls[2]["init"][2] is False
    assert {(c["epochs"], c["seed"]) for c in calls} == {(3, 0)}


def test_no_personal_baseline_means_none_anywhere():
    c = assemble([stay(hr=lambda t: 95, step=1 / 12)], max_hours=40)       # usual heart rate 95: the baseline learns it
    k = DERIVED.index("rel_tachy")
    with_b, without = (build_inputs(c, p)[0]["derived"][0, -5, k] for p in (True, False))
    assert without == pytest.approx((95 - 78 - 10 * (37.0 - 36.9)) / 8.0)               # population normal, as an SD of 8
    assert with_b < without / 2                                                          # the baseline had learned 95
