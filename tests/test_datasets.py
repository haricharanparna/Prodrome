"""MIMIC-IV / eICU loaders and Sepsis-3 labels on tiny fake files in the real table layouts."""
import numpy as np
import pandas as pd
import pytest

from prodrome.datasets import save_cohort, load_cohort_file
from prodrome.datasets.build import assemble, sample
from prodrome.datasets.sepsis3 import sofa, suspicion_time, onset_time
from prodrome.config import BASE_FEATURES, EPOCHS_PER_HOUR


# ------------------------------------------------------------------ Sepsis-3 pieces
def test_sofa_components():
    s = sofa(pf_ratio=[450, 250], platelets=[200, 40], bilirubin=[0.5, 7], map_=[80, 60], gcs=[15, 9],
             creatinine=[0.8, 4.0])
    assert list(s) == [0, 2 + 3 + 3 + 1 + 3 + 3]
    assert sofa(platelets=[np.nan], n=1)[0] == 0                    # missing = normal


def test_suspicion_time_rules():
    assert suspicion_time([10.0], [5.0]) == 5.0                      # culture then abx within 72 h
    assert suspicion_time([10.0], [20.0]) == 10.0                    # abx then culture within 24 h
    assert suspicion_time([10.0], [40.0]) is None                    # culture too late
    assert suspicion_time([], [5.0]) is None


def test_onset_needs_sofa_rise_near_suspicion():
    t = np.arange(0, 48, 1.0)
    s = np.where(t >= 20, 3, 0)
    assert onset_time(t, s, t_susp=22.0) == 20.0                     # earlier of SOFA rise and suspicion
    assert onset_time(t, np.zeros_like(t), t_susp=22.0) is None      # infection without organ dysfunction
    assert onset_time(t, s, t_susp=None) is None


def test_sample_carries_forward_only_briefly():
    grid = np.arange(0, 3, 0.5)
    v = sample({"hr": ([0.0], [80.0])}, "hr", grid, carry_h=1.0)
    assert list(np.isnan(v)) == [False, False, False, True, True, True]


# ------------------------------------------------------------------ fake MIMIC-IV
def _gz(df, path):
    df.to_csv(path, index=False, compression="gzip")


@pytest.fixture
def mimic_root(tmp_path):
    (tmp_path / "icu").mkdir()
    (tmp_path / "hosp").mkdir()
    t0 = pd.Timestamp("2150-01-01 00:00")
    at = lambda h: (t0 + pd.Timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")
    _gz(pd.DataFrame({"subject_id": [1, 2], "hadm_id": [11, 22], "stay_id": [111, 222],
                      "intime": [at(0), at(0)], "outtime": [at(40), at(40)]}), tmp_path / "icu" / "icustays.csv.gz")
    _gz(pd.DataFrame({"subject_id": [1, 2], "gender": ["F", "M"], "anchor_age": [70, 55]}),
        tmp_path / "hosp" / "patients.csv.gz")
    _gz(pd.DataFrame({"hadm_id": [11, 22], "race": ["BLACK/AFRICAN AMERICAN", "WHITE"]}),
        tmp_path / "hosp" / "admissions.csv.gz")
    rows = []
    for stay, sick in ((111, True), (222, False)):
        for h in range(0, 40):
            hr = 80 + (30 if sick and h >= 24 else 0)
            mp = 60 if sick and h >= 24 else 85
            rows += [(stay, at(h), 220045, hr), (stay, at(h), 220210, 16), (stay, at(h), 220277, 97),
                     (stay, at(h), 223761, 98.6), (stay, at(h), 220052, mp), (stay, at(h), 220739, 4),
                     (stay, at(h), 223900, 5 if not (sick and h >= 24) else 3), (stay, at(h), 223901, 6)]
    _gz(pd.DataFrame(rows, columns=["stay_id", "charttime", "itemid", "valuenum"]), tmp_path / "icu" / "chartevents.csv.gz")
    labs = [(11, at(2), at(3), 51265, 250), (11, at(25), at(26), 51265, 90), (11, at(25), at(26), 50813, 4.2),
            (22, at(2), at(3), 51265, 250), (22, at(25), at(26), 51265, 240)]
    _gz(pd.DataFrame(labs, columns=["hadm_id", "charttime", "storetime", "itemid", "valuenum"]), tmp_path / "hosp" / "labevents.csv.gz")
    _gz(pd.DataFrame({"hadm_id": [11, 22], "starttime": [at(25), at(10)], "drug": ["Piperacillin-Tazobactam", "Paracetamol"]}),
        tmp_path / "hosp" / "prescriptions.csv.gz")
    _gz(pd.DataFrame({"hadm_id": [11], "chartdate": [at(24)], "charttime": [at(24)]}),
        tmp_path / "hosp" / "microbiologyevents.csv.gz")
    return tmp_path


def test_mimic_loader_end_to_end(mimic_root, tmp_path):
    from prodrome.datasets.mimic import load_mimic_iv
    stays = load_mimic_iv(str(mimic_root), log=lambda m: None)
    assert len(stays) == 2
    sick = next(s for s in stays if s["id"] == 111)
    assert abs(sick["series"]["temp"][1][0] - 37.0) < 0.01           # Fahrenheit converted
    assert sick["cultures"] and sick["antibiotics"]
    c = assemble(stays, max_hours=40)
    assert c.n_patients == 2
    k = list(c.meta["stay_ids"]).index("111")
    onset_h = c.onset[k] / EPOCHS_PER_HOUR
    assert 23.5 <= onset_h <= 24.5                                    # SOFA rise at 24 h, suspicion at 24 h
    assert c.onset[1 - k] == -1                                       # paracetamol is not an antibiotic
    assert (c.y[k] == 1).sum() > 0 and (c.y[k, c.onset[k]:] == -1).all()
    hr = c.X[k, :, BASE_FEATURES.index("hr")]
    assert np.nanmax(hr) == 110 and np.isnan(c.X[k, :, BASE_FEATURES.index("rmssd")]).all()
    assert c.demo["race"][k].startswith("BLACK")
    # save / load round trip (the file that training uses)
    path = tmp_path / "cohort.npz"
    save_cohort(c, path)
    c2 = load_cohort_file(path)
    assert np.array_equal(c2.onset, c.onset) and np.allclose(np.nan_to_num(c2.X), np.nan_to_num(c.X))


# ------------------------------------------------------------------ fake eICU
def test_eicu_loader_end_to_end(tmp_path):
    from prodrome.datasets.eicu import load_eicu
    _gz(pd.DataFrame({"patientunitstayid": [5], "uniquepid": ["002-1"], "age": ["> 89"], "gender": ["Female"], "ethnicity": ["Hispanic"],
                      "unitdischargeoffset": [40 * 60]}), tmp_path / "patient.csv.gz")
    off = np.arange(0, 40 * 60, 5)
    sick = off >= 24 * 60
    _gz(pd.DataFrame({"patientunitstayid": 5, "observationoffset": off, "heartrate": np.where(sick, 115, 80),
                      "respiration": 18, "sao2": 96, "temperature": 37.0, "systemicsystolic": np.nan,
                      "systemicmean": np.where(sick, 60, 85)}), tmp_path / "vitalPeriodic.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5], "observationoffset": [0], "noninvasivesystolic": [120],
                      "noninvasivemean": [85]}), tmp_path / "vitalAperiodic.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5, 5], "labresultoffset": [60, 25 * 60], "labresultrevisedoffset": [90, 26 * 60],
                      "labname": ["platelets x 1000", "platelets x 1000"], "labresult": [250, 90]}), tmp_path / "lab.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5], "drugstartoffset": [24 * 60 + 30], "drugname": ["CEFTRIAXONE 1 G"]}),
        tmp_path / "medication.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5], "culturetakenoffset": [24 * 60]}), tmp_path / "microLab.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5], "nursingchartoffset": [0], "nursingchartcelltypevalname": ["GCS Total"],
                      "nursingchartvalue": ["15"]}), tmp_path / "nurseCharting.csv.gz")
    _gz(pd.DataFrame({"patientunitstayid": [5], "respchartoffset": [0], "respchartvaluelabel": ["FiO2"],
                      "respchartvalue": ["21"]}), tmp_path / "respiratoryCharting.csv.gz")
    stays = load_eicu(str(tmp_path), log=lambda m: None)
    assert stays[0]["age"] == 90.0 and stays[0]["sex"] == 0
    c = assemble(stays, max_hours=40, site="eicu")
    assert c.n_patients == 1 and 23.5 <= c.onset[0] / EPOCHS_PER_HOUR <= 24.6
    assert np.isfinite(c.X[0, :, BASE_FEATURES.index("hr")]).mean() > 0.9     # 5-min vitals fill the grid


# ------------------------------------------------------------------ Challenge 2019 (open data)
C19_HEAD = ("HR|O2Sat|Temp|SBP|MAP|DBP|Resp|EtCO2|BaseExcess|HCO3|FiO2|pH|PaCO2|SaO2|AST|BUN|Alkalinephos|"
            "Calcium|Chloride|Creatinine|Bilirubin_direct|Glucose|Lactate|Magnesium|Phosphate|Potassium|"
            "Bilirubin_total|TroponinI|Hct|Hgb|PTT|WBC|Fibrinogen|Platelets|Age|Gender|Unit1|Unit2|"
            "HospAdmTime|ICULOS|SepsisLabel")


def _c19_file(path, hours, first_label=None, age=70, sex=1):
    cols = C19_HEAD.split("|")
    lines = [C19_HEAD]
    for h in range(hours):
        v = {c: "NaN" for c in cols}
        v.update(HR=str(80 + h), O2Sat="96", Temp="37.1" if h % 4 == 0 else "NaN", SBP="120", MAP="85", Resp="16",
                 Age=str(age), Gender=str(sex), ICULOS=str(h + 1),
                 SepsisLabel="1" if first_label is not None and h >= first_label else "0")
        if h == 2:
            v["Lactate"], v["WBC"] = "1.4", "9.0"
        lines.append("|".join(v[c] for c in cols))
    path.write_text("\n".join(lines) + "\n")


def test_challenge2019_loader_and_labels(tmp_path):
    from prodrome.datasets.challenge2019 import load_challenge, LABEL_LEAD_H
    a = tmp_path / "training_setA"
    a.mkdir()
    _c19_file(a / "p000001.psv", 40, first_label=14)            # onset at 14 + 6 = 20 h
    _c19_file(a / "p000002.psv", 30)                             # never septic
    _c19_file(a / "p000003.psv", 30, first_label=0)              # onset in first 6 h: dropped
    _c19_file(a / "p000004.psv", 8)                              # too short: dropped
    stays = load_challenge(str(tmp_path), "A")
    assert [s["id"] for s in stays] == ["p000001", "p000002", "p000003", "p000004"]
    assert stays[0]["onset_h"] == 14 + LABEL_LEAD_H and stays[1]["onset_h"] is None
    assert stays[0]["age"] == 70 and stays[0]["sex"] == 1
    t, v = stays[0]["series"]["hr"]
    assert t[0] == 1 and v[0] == 80 and len(t) == 40            # the first hour is known when it ends
    c = assemble(stays, max_hours=48, site="challenge2019")
    assert list(c.meta["stay_ids"]) == ["p000001", "p000002"]
    k0 = 20 * EPOCHS_PER_HOUR
    assert c.onset[0] == k0 and c.onset[1] == -1
    assert c.y[0, k0 - 1] == 1 and c.y[0, k0] == -1 and c.y[1, :30 * EPOCHS_PER_HOUR].max() == 0
    hr = c.X[0, :, BASE_FEATURES.index("hr")]
    assert np.isnan(hr[0]) and np.isfinite(hr[EPOCHS_PER_HOUR]) and np.isnan(hr[45 * EPOCHS_PER_HOUR])  # after the stay ends
    assert np.isnan(c.X[0, :, BASE_FEATURES.index("perf_index")]).all()  # no pulse waveform in this data


def test_challenge2019_missing_folder(tmp_path):
    from prodrome.datasets.challenge2019 import load_challenge
    with pytest.raises(FileNotFoundError):
        load_challenge(str(tmp_path), "A")
