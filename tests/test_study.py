"""Volunteer study analysis on a fake study: recordings from the real feature code + a reference CSV."""
import csv
import json

from prodrome.simulate import simulate_window
from prodrome.signals import extract_features
from prodrome.outputs import plain
from prodrome import study


def _fake_study(tmp_path):
    feats, ref = [], []
    t0 = 1_700_000_000
    k = 0
    for person, tone in (("P01", 2), ("P02", 4), ("P03", 6)):
        for phase, motion in (("rest", 0.0), ("walk", 0.2)):
            for rep in range(4):
                hr, spo2 = 62 + 5 * rep, 97 - rep
                w = simulate_window(hr=hr, spo2=spo2, skin_tone=tone, motion=motion, seed=k)
                w["missing"] = ["ecg", "acc_x", "acc_y", "acc_z"]
                f, q = extract_features(w)
                t = t0 + 300 * k
                feats.append({"t": t + 15, "features": plain(f), "sqi": plain(q)})
                ref.append({"time": t, "participant": person, "skin_tone": tone, "phase": phase,
                            "ref_hr": hr, "ref_spo2": spo2, "ref_rr": 15, "ref_temp": 36.9})
                k += 1
    fp = tmp_path / "features.jsonl"
    fp.write_text("\n".join(json.dumps(x) for x in feats))
    rp = tmp_path / "reference.csv"
    with open(rp, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=study.COLUMNS)
        w.writeheader()
        w.writerows(ref)
    return fp, rp


def test_study_pipeline_end_to_end(tmp_path):
    fp, rp = _fake_study(tmp_path)
    out = tmp_path / "study"
    study.main(["--features", str(fp), "--reference", str(rp), "--out", str(out)])
    res = json.loads((out / "study.json").read_text())
    assert res["pairs"] == 24 and res["participants"] == 3
    hr = res["results"]["hr"]
    assert abs(hr["all"]["bias"]) < 2 and hr["all"]["within_tol"] > 0.9      # pulse board agrees with reference
    assert hr["by_phase"]["walk"]["usable"] < hr["by_phase"]["rest"]["usable"]   # movement lowers usable data
    cam = res["results"]["hr_camera"]["by_skin"]
    assert cam["I-II"]["usable"] > cam["V-VI"]["usable"]                       # the camera skin-tone gap shows up
    assert "Limits of agreement" in (out / "study_report.md").read_text(encoding="utf-8")


def test_bland_altman_numbers():
    ba = study.bland_altman([10, 12, 14], [10, 10, 10], tol=3)
    assert ba["bias"] == 2.0 and abs(ba["loa_high"] - (2 + 1.96 * 2)) < 1e-9 and abs(ba["within_tol"] - 2 / 3) < 1e-9


def test_template(tmp_path):
    study.main(["--template", str(tmp_path / "ref.csv")])
    assert (tmp_path / "ref.csv").read_text().startswith("time,participant")
