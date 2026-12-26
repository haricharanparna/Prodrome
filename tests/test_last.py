"""The final test: locked, run once, with every choice fixed before."""
import json

import pytest

from prodrome.phase3 import last as L


def ci(v, lo, hi):
    return {"value": v, "ci95": [lo, hi]}


def test_it_needs_the_flag_and_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "RESULTS", tmp_path)
    monkeypatch.setattr(L, "measure", lambda *a, **k: pytest.fail("a patient was opened"))
    with pytest.raises(PermissionError):
        L.run("nowhere", tmp_path, tmp_path)
    (tmp_path / "final.json").write_text("{}")
    with pytest.raises(SystemExit, match="already"):
        L.run("nowhere", tmp_path, tmp_path, open_final_test=True)


def test_another_model_is_refused(tmp_path):
    (tmp_path / "model.joblib").write_bytes(b"another model")
    with pytest.raises(SystemExit, match="isn't the model"):
        L.measure("final_test", "nowhere", tmp_path, tmp_path, True)


@pytest.mark.parametrize("calls,both,a,b,says", [
    ((2.0, 1.7), ci(.1, .05, .2), .1, .1, "not answered"), ((1.7, 1.7), ci(.1, .05, .2), .1, .1, "version 4 catches more sepsis patients than NEWS2"),
    ((1.7, 1.7), ci(.1, .05, .2), .2, -.1, "but not at both"), ((1.7, 1.7), ci(.1, -.01, .2), .1, .1, "no clear difference"), ((1.7, 1.7), ci(-.1, -.2, -.05), 0, 0, "NEWS2 catches more")])
def test_the_answer_follows_the_rule_of_the_first_plan(calls, both, a, b, says):
    assert says in L.answer(calls, {"A and B": both, "A": ci(a, 0, 0), "B": ci(b, 0, 0)})


def test_the_fixed_choices_are_the_settings_checked_on_validation():
    c = json.loads((L.RESULTS / "choices.json").read_text())
    assert c["model"] == "Version 4" and len(c["model_sha256"]) == 64 and set(c["settings"]) == {"Version 4", "NEWS2"} and c["news2_usual"] == 5
