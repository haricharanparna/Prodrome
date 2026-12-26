"""The outside tests: made-up eICU tables only. Nothing from after an hour may reach that hour, and units must match."""
import numpy as np
import pytest

from prodrome import chart as C
from prodrome.phase3 import outside as O, v4

pd = pytest.importorskip("pandas")


def tables(folder, late=0.0):
    minutes = np.arange(0, 600, 5)
    pd.DataFrame({"patientunitstayid": 7, "observationoffset": minutes, "heartrate": 80.0 + (minutes >= 300) * (10 + late), "respiration": 16, "sao2": 97, "temperature": 37.0,
                  "systemicsystolic": np.nan, "systemicmean": np.nan, "systemicdiastolic": np.nan}).to_csv(folder / "vitalPeriodic.csv.gz", index=False)
    pd.DataFrame({"patientunitstayid": 7, "observationoffset": [30, 90], "noninvasivesystolic": [120, 5], "noninvasivemean": [90, 88], "noninvasivediastolic": [70, 71]}).to_csv(folder / "vitalAperiodic.csv.gz", index=False)
    pd.DataFrame({"patientunitstayid": 7, "labresultoffset": [60, 60, 100], "labresultrevisedoffset": [130, 100, np.nan], "labname": ["lactate", "FiO2", "creatinine"], "labresult": [2.5, 40, 9]}).to_csv(folder / "lab.csv.gz", index=False)


def test_eicu_hours_units_and_filing_times(tmp_path):
    tables(tmp_path)
    c = O.charts(tmp_path, ["7"])[7]
    assert c["HR"][1] == 80 and c["HR"][5] == 80 and c["HR"][6] == 90 and np.isnan(c["HR"][11])          # the hour's average, usable when it ends
    assert np.isnan(c["Lactate"][2]) and c["Lactate"][3] == 2.5                                          # drawn at hour 1, filed at 2 h 10 min
    assert c["FiO2"][2] == .4 and np.isnan(c["Creatinine"]).all()                                        # a share, and no filing time means not used
    assert c["SBP"][1] == 120 and np.isnan(c["SBP"][2]) and c["DBP"][2] == 71                            # an impossible pressure is dropped


def test_later_eicu_readings_never_change_an_earlier_hour(tmp_path):
    X = []
    for late in (0, 60):
        tables(tmp_path, late)
        X.append(v4.features(O.charts(tmp_path, ["7"])[7], 60.0, np.arange(1, 6)))
    assert np.array_equal(*X, equal_nan=True)


def test_every_reading_of_the_model_has_an_eicu_name():
    assert set(C.VITALS) == set(O.SIGNS.values()) and set(O.LABS.values()) <= {*C.TESTS, *v4.OTHER}
    assert {*C.TESTS, *v4.OTHER} - set(O.LABS.values()) == {"EtCO2"}


def test_the_words_follow_the_range():
    assert [O.verdict({"ci95": c}) for c in ([.01, .1], [-.1, .1], [-.2, -.1])] == ["better", "not clear", "worse"]


def test_nurses_temperatures_count_from_when_they_were_written_down(tmp_path):
    n = "nursingchart"
    pd.DataFrame({"patientunitstayid": 7, n + "offset": [30, 30, 90], n + "entryoffset": [30, 200, 90], n + "celltypevalname": ["Temperature (C)"] * 2 + ["Temperature (F)"],
                  n + "value": ["36.5", "39.0", "99"]}).to_csv(tmp_path / "nurseCharting.csv.gz", index=False)
    f = {7: {"Temp": np.full(73, np.nan)}}
    t = O.add_temperatures(f, O.temperatures(tmp_path))[7]["Temp"]
    assert t[1] == 36.5 and t[4] == 39 and np.isfinite(t).sum() == 2
