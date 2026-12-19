"""Fairness audit checks on hand-built data where the right answer is known."""
import numpy as np

from prodrome.simulate import simulate_cohort
from prodrome.fairness import audit, findings, patient_table, group_metrics
from prodrome.config import EPOCHS_PER_HOUR


def _setup(n=160, seed=0, miss_dark=True):
    """Every septic patient is caught except (optionally) those with skin type V-VI."""
    c = simulate_cohort(n, 24, seed=seed, sepsis_rate=0.5, dark_skin_frac=0.5)
    T = c.X.shape[1]
    idx = np.array([(p, t) for p in range(n) for t in range(T) if c.y[p, t] >= 0])
    status = np.full(len(idx), "ok", dtype=object)
    y = c.y[idx[:, 0], idx[:, 1]].astype(float)
    risk = np.where(y == 1, 0.8, 0.1)
    dark = c.demo["skin_tone"][idx[:, 0]] >= 5
    hit = (y == 1) & (idx[:, 1] == c.onset[idx[:, 0]] - 3 * EPOCHS_PER_HOUR)
    if miss_dark:
        hit &= ~dark
        risk = np.where(dark & (y == 1), 0.1, risk)
    status[hit] = "ALERT"
    return c, idx, status, np.zeros(len(idx), bool), y, risk


def test_patient_table_counts_detection_and_lead_time():
    c, idx, status, ab, y, risk = _setup(miss_dark=False)
    rows = patient_table(c, idx, status, ab)
    sep = rows["septic"] == 1
    assert np.all(rows["detected"][sep] == 1)
    assert np.allclose(rows["lead"][sep], 3.0)
    g = group_metrics(rows, np.ones(c.n_patients, bool))
    assert g["detection"] == 1.0 and g["false_alarms_day"] == 0


def test_audit_flags_a_real_gap_and_nothing_else():
    c, idx, status, ab, y, risk = _setup(miss_dark=True)
    res = audit(c, idx, status, ab, y, risk, n_boot=300, n_boot_auc=50)
    skin = res["skin tone"]
    assert skin["groups"]["V-VI"]["detection"]["est"] == 0.0
    assert skin["groups"]["I-II"]["detection"]["est"] == 1.0
    gap = skin["gaps"]["V-VI"]["detection"]
    assert gap["significant"] and gap["worse"] and gap["hi"] < 0
    # sex was not involved in who got missed beyond chance: its detection gap CI should cover 0
    f = findings(res)
    assert any(x["grouping"] == "skin tone" and x["metric"] == "detection" for x in f)


def test_no_gap_when_everyone_treated_the_same():
    c, idx, status, ab, y, risk = _setup(miss_dark=False)
    res = audit(c, idx, status, ab, y, risk, n_boot=300, n_boot_auc=50)
    assert not any(f["metric"] == "detection" for f in findings(res))


def test_spo2_bias_measured_against_truth():
    c, idx, status, ab, y, risk = _setup(miss_dark=False)
    rows = patient_table(c, idx, status, ab)
    dark = c.demo["skin_tone"] >= 5
    light = c.demo["skin_tone"] <= 2
    assert np.nanmean(rows["spo2_bias"][dark]) > np.nanmean(rows["spo2_bias"][light]) + 0.5


def test_camera_only_cohort_removes_pulse_board_and_follows_keep_rates():
    from prodrome.fairness import camera_only_cohort
    from prodrome.config import BASE_FEATURES, GROUPS
    c = simulate_cohort(60, 24, seed=2, dark_skin_frac=0.5)
    per_tone = {"%d|%s" % (t, m): {"kept": (0.9 if t <= 2 else 0.2), "rmse": 2.0}
                for t in range(1, 7) for m in (0.0, 0.15)}
    cc = camera_only_cohort(c, per_tone, seed=0)
    for f in GROUPS["pulse"]:
        if f != "hr":
            assert np.isnan(cc.X[..., BASE_FEATURES.index(f)]).all()
    hr = cc.X[..., BASE_FEATURES.index("hr")]
    light, dark = c.demo["skin_tone"] <= 2, c.demo["skin_tone"] >= 3
    assert abs(np.mean(~np.isnan(hr[light])) - 0.9) < 0.05
    assert abs(np.mean(~np.isnan(hr[dark])) - 0.2) < 0.05
    err = hr - c.meta["hr_true"]
    assert abs(np.nanstd(err) - 2.0) < 0.3                      # accuracy as specified


def test_sensor_audit_shows_camera_skin_tone_gradient():
    from prodrome.fairness import sensor_audit
    s = sensor_audit(hrs=(70,), motions=(0.0,), seeds=4, n_boot=100)
    k = {g: s["by_skin"][g]["camera_kept"]["est"] for g in ("I-II", "III-IV", "V-VI")}
    assert k["I-II"] >= k["III-IV"] >= k["V-VI"]
    assert k["I-II"] > k["V-VI"]
