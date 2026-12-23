"""One test group per rule in DATA_RULES.md."""
import numpy as np
import pytest

pytest.importorskip("torch")
from prodrome.baseline import PersonalBaseline, PRIOR_MU  # noqa: E402
from prodrome.config import BASE_FEATURES, EPOCHS_PER_HOUR as H, FEATURES  # noqa: E402
from prodrome.datasets.build import assemble, sample_fresh, to_hourly  # noqa: E402
from prodrome.datasets.mimic import _filed  # noqa: E402
from prodrome.datasets.sepsis3 import onset_time  # noqa: E402
from prodrome.evaluate import LATE, eval_onset  # noqa: E402
from prodrome.simulate import simulate_cohort  # noqa: E402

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
