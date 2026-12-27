"""The SI helper: answers come from the saved results and the Ward, it says when it isn't sure, and the scores we show are the real ones."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from prodrome import helper, server

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "prodrome" / "ui"


def ward(hour):
    bed = lambda n, status, risk, **k: dict({"bed": "Bed %d" % n, "status": status, "risk": risk, "level": .0101, "score": 4, "onset": None, "ai": {"votes": [risk] * 5}}, **k)
    return {"hour": hour, "beds": [bed(5, "URGENT", .02), bed(1, "OK", .002), bed(6, "SEPSIS", None, onset=7, ai=None)]}


def test_the_test_questions_are_not_in_the_training_and_the_shown_score_is_real():
    T, m = helper.topics(), helper._model()
    train = {" ".join(helper.tidy(q)) for t in T for q in t["train"] + [t["q"]]}
    asked = [(k, q) for k, t in enumerate(T) for q in t["test"]]
    assert not [q for _, q in asked if " ".join(helper.tidy(q)) in train]
    got = helper.score(m, T, asked, float(m["least"]))
    c = helper.card()
    assert (c["right"], c["wrong"], c["unsure"]) == got and c["tested_on"] == len(asked) == sum(got)
    assert got[0] / len(asked) > .7 and got[1] / len(asked) < .06
    assert "%d right, %d wrong" % got[:2] in (ROOT / "AI_USAGE.md").read_text(encoding="utf-8")


def test_numbers_in_the_answers_come_from_the_final_test():
    luck = json.loads((ROOT / "results_final" / "luck_all.json").read_text(encoding="utf-8"))["final_test"]
    f = helper.facts()
    assert (f["main"], f["main_news"], f["ward"], f["ward_news"]) == (87, 74, 58, 40) and f["ward"] == round(100 * luck["0.5"]["Version 4"]["caught"]["value"])
    said = helper.ask("how accurate is it")
    assert said["sure"] and "58%" in said["answer"] and "40%" in said["answer"] and "{" not in said["answer"]
    for t in helper.topics():
        assert t["id"] in helper.LIVE or "{" not in t["a"].format(**f)


def test_a_bed_is_answered_from_the_hour_on_screen():
    seen = []
    state = lambda h: seen.append(h) or ward(h)
    a = helper.ask("how is bed 5 doing", 14, state)
    assert seen == [14] and "hour 14" in a["answer"] and "Bed 5 is on ALERT" in a["answer"] and "2.0%" in a["answer"] and "5 of 5" in a["answer"]
    assert "Sepsis has already begun" in helper.ask("how is bed 6 doing", 14, state)["answer"]
    assert "Bed 1 to Bed 6" in helper.ask("how is bed 9 doing", 14, state)["answer"]
    assert "Bed 5 is on ALERT" in helper.ask("who needs help right now", 14, state)["answer"]


@pytest.mark.parametrize("q", ["my mom has a fever what should i do", "i think i have sepsis", "do i have sepsis", "my chest hurts", "i cant breathe", "my arm is bleeding"])
def test_someone_asking_about_themselves_is_sent_to_a_doctor(q):
    assert "call 911 or see a doctor" in helper.ask(q)["answer"]


def test_it_never_suggests_a_treatment():
    for q in ("which antibiotic should i give", "what dose do i give", "what medicine should the patient get"):
        a = helper.ask(q)["answer"]
        assert "never picks a medicine or a dose" in a or "not sure" in a


def test_it_does_not_guess():
    for q in ("what is the capital of france", "asdkjh qwe zzz", "?", "how do i cook pasta"):
        a = helper.ask(q)
        assert not a["sure"] and a["page"] == "" and "I won't guess" in a["answer"], q


def test_links_go_to_pages_that_exist():
    code = (UI / "lab.js").read_text(encoding="utf-8") + "\n" + (UI / "si.js").read_text(encoding="utf-8")
    pages = set(re.findall(r"^P\.(\w+)=\{", code, re.M))
    for t in helper.topics()[:-1]:
        path, _, name = t["page"].partition("#")
        assert path in server.PAGES and (not name or path == "/app" or name in pages), t["id"]


def test_the_button_is_on_every_page_and_says_what_it_is():
    for page in ("index.html", "lab.html", "si.html", "about.html"):
        h = (UI / page).read_text(encoding="utf-8")
        assert '<script src="ask.js"></script>' in h and 'href="ask.css"' in h and 'id="findBtn"' in h
    si = (UI / "si.js").read_text(encoding="utf-8")
    assert "The answers were written ahead of time" in si and "never gives medical advice" in si and "isn't a chatbot like ChatGPT" in si
    assert "localStorage" not in (UI / "ask.js").read_text(encoding="utf-8")
    with pytest.raises(server.BadRequest):
        server.ask_helper({"q": "  "})
    assert np.isfinite(helper.votes("x" * 5000)).all()


def test_the_blood_cell_opens_the_helper_and_its_buttons_are_questions_it_knows():
    js, css = (UI / "ask.js").read_text(encoding="utf-8"), (UI / "ask.css").read_text(encoding="utf-8")
    asked = re.findall(r'"([^"]+\?)"', js[js.index("GROUPS="):js.index("PAGES=")])
    assert len(asked) > 12 and set(asked) <= set(helper.card()["questions"])
    for q in asked + ["How is Bed %d doing?" % n for n in range(1, 7)]:
        got = helper.ask(q, 14, ward)
        assert got["sure"], q
        assert q.startswith("How is Bed") or got["topic"] == q
    for need in ('"aria-expanded"', '"aria-label","Ask the SI"', 'e.key==="Escape"', 'aria-live="polite"'):
        assert need in js
    assert "prefers-reduced-motion:reduce" in css and "position:fixed" in css


def test_checked_answers_are_used_only_when_the_networks_are_not_sure():
    for q, need in (("did you use claude", "SI tools wrote most"), ("how much did ai do and how much did you do", "credits"), ("why did you lock patients away", "14,933"), ("what does auroc mean", "0.77"), ("is the webcam accurate", "64 beats"),
                    ("does the whole system work on the kit", "Not yet"), ("could this hurt someone", "42%"), ("what is new about it", "combination"), ("what went wrong", "invalid"), ("has it been tested on people", "Not on current patients")):
        a = helper.ask(q)
        assert a["sure"] and need in a["answer"] and "{" not in a["answer"], q
        assert a.get("checked") or a["p"] >= .75, q
    assert not helper.ask("how accurate is it").get("checked")
    for q in ("what is new york", "is a camera expensive in japan", "who is the president", "tell me a joke"):
        assert not helper.ask(q).get("checked"), q


def test_the_ward_waits_for_every_script_before_it_starts():
    js = (UI / "replay.js").read_text(encoding="utf-8")
    assert 'addEventListener("DOMContentLoaded",boot)' in js and "\nboot();" not in js.replace("\r", "")
