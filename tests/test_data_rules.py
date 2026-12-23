"""One test group per rule in DATA_RULES.md."""
import numpy as np
import pytest

pytest.importorskip("torch")
from prodrome.config import BASE_FEATURES, EPOCHS_PER_HOUR as H  # noqa: E402
from prodrome.datasets.build import assemble, to_hourly  # noqa: E402
from prodrome.datasets.mimic import _filed  # noqa: E402
from prodrome.datasets.sepsis3 import onset_time  # noqa: E402
from prodrome.evaluate import LATE, eval_onset  # noqa: E402

HR, TEMP, RR = (BASE_FEATURES.index(f) for f in ("hr", "t_core", "resp_rate"))


def stay(i=0, hours=40, onset_h=None, hr=lambda t: 80.0, step=1.0, **kw):
    t = np.arange(0, hours, step)
    v = {"hr": np.array([hr(x) for x in t], float), "rr": np.full(len(t), 16.0), "temp": np.full(len(t), 37.0),
         "spo2": np.full(len(t), 97.0)}
    return dict({"id": i, "age": 60, "sex": 0, "hours": float(hours), "onset_h": onset_h,
                 "series": {k: (t, x) for k, x in v.items()}}, **kw)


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
