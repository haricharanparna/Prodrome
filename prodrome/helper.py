"""The SI helper: a small model of our own that answers questions about Prodrome.

It learned from the example questions in helper_questions.txt. Five small neural networks each say which topic a question is
about, and the average picks the answer. The answers were written ahead of time, so it can choose a wrong topic but can't make
up a fact. When it isn't sure, it looks for key words in a short list of checked answers, and otherwise says it isn't sure. Questions about a bed are answered from the Ward's own data at the hour on screen.

    python -m prodrome.helper            train it again (needs torch) and test it on the questions kept out of training
    python -m prodrome.helper "question" ask it one question
It answers with numpy only, on this computer. Questions are never saved or sent anywhere.
"""
import json
import re
import sys
import threading
import zlib
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
WIDTH, HIDDEN, MODELS = 2048, 96, 5
LEAST = .75          # below this it says "not sure". Chosen on practice questions left out of training, never on the test questions
FILLER = set("a an the is are was do does did it its this that of to in on for i you your me my we can could would will be and or so please just".split())
ALIKE = """cost price money cheap expensive afford affordable budget dollar dollars spend buy; team people makers maker creators member members names students built created coded made;
false wrong nothing unnecessary fake; alarm alarms alert alerts warning warnings warn; miss missed misses slip slipped fail fails; better beat advantage compare best versus vs wins against;
hospital hospitals clinic; doctor doctors nurse nurses staff clinician; test tested testing tests validated evaluate evaluated; train trained training learn learned taught teach;
medicine drug drugs antibiotic antibiotics dose treatment treat prescribe; sick ill unwell fever pain; fast faster speed rewind pause forward; reason reasons why explain because;
sure certain confident uncertain unsure uncertainty agree disagree; private privacy secure safe cloud internet wifi offline upload; bias biased fair fairness race women men skin older elderly age ages;
model algorithm method; sensor sensors device kit camera jetson hardware electronics; accurate accuracy right correct reliable perform; symptoms symptom signs sign; contest competition challenge;
limit limits weakness weaknesses weak flaws downsides disadvantages bad cons; danger risk risky worst sickest; dark theme font text bigger look; quiz game games fun play; missing blank empty gap gaps"""
GROUP = {w: "g%d" % i for i, g in enumerate(ALIKE.split(";")) for w in g.split()}      # words that mean nearly the same here
SHORT = dict(x.strip().split("=") for x in """u=you; ur=your; r=are; y=why; whats=what is; whos=who is; wheres=where is; hows=how is; wats=what is; dont=do not; cant=can not; isnt=is not; didnt=did not; doesnt=does not; wont=will not; ppl=people; rn=right now; gonna=going to; gotta=has to; kinda=kind of; yall=you; lemme=let me; tho=; diff=different; theres=there is; thats=that is; im=i am; colour=color; colours=colors; coloured=colored; meds=medicine; bp=blood pressure; vs=versus; raspberry=jetson; pi=; webcam=camera""".split(";"))                       # texting words, written out
HURT = re.compile(r"\b(hurts?|hurting|pains?|painful|bleeding|dizzy|faint\w*|vomit\w*|breathless|unconscious|dying|emergency|infected|fever|chills)\b|can ?(no|')?t breathe")      # with "I" or "my", always the doctor answer
LIVE = ("ward_now", "bed_now")
# Checked answers for a few questions the networks weren't trained on. Used only when the networks aren't sure, and the page says so.
CHECKED = [(re.compile(p), q, page, a) for p, q, page, a in (
    (r"\b(claude|chatgpt|gpt|anthropic|openai)\b|\bhow much\b.*\b(ai|si)\b.*\b(do|did|write|wrote|help|helped|make|made)\b", "What did SI tools do?", "/about",
     "Claude, an SI tool from Anthropic, wrote most of the code, tests and website text from the team's directions. The team chose the problem, made the decisions and is building the hardware. The full list is in AI_USAGE.md, in the project's files."),
    (r"\block(ed|ing)?\b.*\b(patients?|people|records|data)\b", "Why were patients locked away?", "/lab#final",
     "If you keep checking the same patients, you can tune a model to them by accident. So {patients} patients stayed locked away until every choice was final, and we tested on them once."),
    (r"\b(auroc|auc|roc)\b", "What is AUROC?", "/lab#final", "AUROC says how well a method ranks patients by risk. 0.5 is guessing and 1.0 is perfect. In the final test Prodrome scored {auroc} and NEWS2 scored {auroc_news}."),
    (r"\b(webcam|camera)\b.*\b(accurate|accuracy|right|correct|reliable|tested|good)\b|\b(accurate|reliable|good)\b.*\b(webcam|camera)\b", "Is the webcam accurate?", "/lab#hardware",
     "We don't know yet. In one early check on a teammate it read 64 beats a minute when we counted 60 by hand. One check isn't proof."),
    (r"\b(whole|entire|full)\b.*\b(kit|pi|system|hardware)\b|\b(kit|hardware)\b.*\b(work|works|working|finished|ready|done|complete)\b", "Does the whole kit work?", "/lab#hardware",
     "Not yet. The webcam runs on the Raspberry Pi 3. The temperature, movement and pulse sensors haven't been tested. A live bed uses a smaller model that reads only vital signs, and it wasn't clearly better than NEWS2."),
    (r"\b(hurt|harm|dangerous|unsafe)\b", "Could it hurt someone?", "/lab#safety",
     "Yes, if someone trusted it too much. It missed {missed}% of sepsis patients in the final test, so it should never be a reason to skip a check. A nurse or doctor always decides."),
    (r"\b(new|novel|unique|original|special|innovative)\b.*\b(it|this|prodrome|project|idea|app|here)\b|\b(it|this|prodrome|project|idea|app)\b.*\b(new|novel|unique|original|special|innovative)$", "What is new about it?", "/lab#innovation",
     "The combination. A low-cost kit with its own camera and sensors, checks on each sensor, a sepsis risk with reasons, and no need for the internet. Each part has been tried before, and we don't claim to be the first."),
    (r"\bwent wrong\b|\bmistakes?\b|\b(did ?nt|did not) work\b", "What went wrong along the way?", "/lab#proof",
     "Our first results were invalid because of mistakes we found in our own data, so we threw them out and started again. Comparing each patient with their own normal also didn't help on real hourly records."),
    (r"\btest(ed|ing)?\b.*\b(people|humans?|anyone|someone|person|patients)\b", "Has it been tested on people?", "/lab#final",
     "Not on current patients. The SI was tested on records of {patients} past patients. The webcam has had one early check on a teammate. Using it for care would need approval and a proper study first."))]
_lock, _box = threading.Lock(), {}


def topics(path=HERE / "helper_questions.txt"):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        kind, text = line[:1], line[1:].strip()
        if kind == "=":
            name, page = (x.strip() for x in text.split("|"))
            out.append({"id": name, "page": page, "q": "", "a": "", "train": [], "test": []})
        elif kind in ("Q", "A") and line[1:2] == " ":
            out[-1][kind.lower()] = text
        elif kind in ("-", "?"):
            out[-1]["train" if kind == "-" else "test"].append(text)
    return out


def tidy(text):
    text = text.lower().replace("news 2", "news2").replace("%", " percent ").replace("'", "").replace("\u2019", "")
    return re.findall(r"[a-z0-9]+", re.sub(r"\b(bed|patient)\s*(\d+)", r"\1 number", text))


def words(text):
    return " ".join(SHORT.get(w, w) for w in tidy(text)).split()


def stem(word):
    """alerts, alerted and alerting all become alert."""
    for end in ("ing", "ed", "es", "s"):
        if len(word) > len(end) + 3 and word.endswith(end):
            return word[:-len(end)]
    return word


def known(T):
    """Every word in the training questions about Prodrome. A word outside this list is a hint that the question is about something else."""
    return {w for t in T if t["id"] != "off" for q in t["train"] for w in tidy(q) + words(q)}


def pieces(text, seen):
    """Words, pairs of words and short runs of letters, so a spelling mistake still looks familiar."""
    w = words(text)
    out = [("w" + stem(x), 1. if x in FILLER else 1.2) for x in w] + [("p" + a + " " + b, 1.) for a, b in zip(["<"] + w, w + [">"])] + [(GROUP[x], 1.8) for x in w if x in GROUP]
    for x in w:
        if x not in FILLER:
            y = "<" + x + ">"
            out += [("c" + y[i:i + n], .5) for n in (3, 4) for i in range(len(y) - n + 1)]
            if x not in seen:
                out.append(("newword", 3.))
    return out


def numbers(text, seen):
    v = np.zeros(WIDTH, np.float32)
    for p, weight in pieces(text, seen):
        h = zlib.crc32(p.encode("utf-8"))
        v[h % WIDTH] += weight if h >> 31 else -weight
    return v / max(float(np.linalg.norm(v)), 1e-6)


def _model():
    with _lock:
        if not _box:
            with np.load(str(HERE / "helper_model.npz")) as z:
                _box.update({k: z[k].astype(np.float32) if z[k].dtype == np.float16 else z[k] for k in z.files})
            _box["topics"] = topics()
            _box["seen"] = known(_box["topics"])
            if [t["id"] for t in _box["topics"]] != [str(x) for x in _box["ids"]]:
                _box.clear()
                raise RuntimeError("The helper's questions changed. Train it again: python -m prodrome.helper")
        return _box


def votes(text, m=None):
    """One row for each network: how likely it thinks each topic is."""
    m = m or _model()
    x = numbers(text, m["seen"])
    h = np.maximum(np.einsum("mhw,w->mh", m["w1"], x) + m["b1"], 0)
    z = np.einsum("mth,mh->mt", m["w2"], h) + m["b2"]
    z = np.exp(z - z.max(1, keepdims=True))
    return z / z.sum(1, keepdims=True)


def facts():
    """The numbers inside the answers, straight from the saved final test."""
    root = HERE.parent / "results_final"
    luck = json.loads((root / "luck_all.json").read_text(encoding="utf-8"))["final_test"]
    f = json.loads((root / "final.json").read_text(encoding="utf-8"))
    pc = lambda level, who, what="caught": round(100 * luck[level][who][what]["value"])
    never = lambda who: round(100 * luck["0.5"][who]["any_alarm"]["without sepsis"]["value"])
    return {"main": pc("NEWS2", "Version 4"), "main_news": pc("NEWS2", "NEWS2 at 5 or more"), "ward": pc("0.5", "Version 4"), "ward_news": pc("0.5", "NEWS2 tuned"),
            "missed": 100 - pc("0.5", "Version 4"), "missed_news": 100 - pc("0.5", "NEWS2 tuned"), "false": never("Version 4"), "false_news": never("NEWS2 tuned"),
            "patients": format(f["patients"], ","), "septic": f["alerts"]["Version 4"]["0.5"]["septic"],
            "auroc": "%.2f" % f["ranking"]["A and B"]["Version 4"]["auroc"]["value"], "auroc_news": "%.2f" % f["ranking"]["A and B"]["NEWS2"]["auroc"]["value"]}


def _percent(x):
    return "%.1f%%" % (100 * x)


def about_bed(b, hour):
    name = b["bed"]
    if b["status"] == "ENDED":
        return "%s's record has ended, so there is nothing new to say at hour %d." % (name, hour)
    if b["status"] == "SEPSIS":
        return "Sepsis has already begun for %s, at hour %d. The SI only looks for sepsis before it starts." % (name, b["onset"])
    if b.get("risk") is None:
        return "At hour %d, %s has a NEWS2 of %d. The SI has no risk for this patient right now." % (hour, name, b["score"])
    over = b["risk"] >= b["level"]
    said = "At hour %d, %s %s. The SI's risk is %s, %s the alert line of %s." % (hour, name, "is on ALERT" if b["status"] == "URGENT" else "has no ALERT now", _percent(b["risk"]), "over" if over else "under", _percent(b["level"]))
    if b.get("ai"):
        n = sum(v >= b["level"] for v in b["ai"]["votes"])
        said += " %d of 5 models are over the line." % n
    if b["status"] == "NEWS2":
        said += " NEWS2 is %d, so staff should check." % b["score"]
    return said


def live(kind, text, hour, state):
    """An answer from the Ward itself, at the hour on screen. Nothing from later is used."""
    now = state(hour)
    hour, beds = now["hour"], now["beds"]
    if kind == "bed_now":
        n = re.search(r"\b(?:bed|patient)\s*(\d+)", text.lower())
        b = next((b for b in beds if n and b["bed"] == "Bed " + n.group(1)), None)
        return about_bed(b, hour) if b else "The Ward has Bed 1 to Bed 6. Ask me about one of them, such as Bed 5."
    calls = [b["bed"] for b in beds if b["status"] == "URGENT"]
    checks = [b["bed"] for b in beds if b["status"] == "NEWS2"]
    risky = [b for b in beds if b.get("risk") is not None]
    said = "At hour %d, %s." % (hour, (" and ".join(calls) + (" is" if len(calls) == 1 else " are") + " on ALERT, so see %s first" % ("that patient" if len(calls) == 1 else "those patients")) if calls else "nobody is on ALERT")
    if checks:
        said += " NEWS2 also asks for a check of %s." % " and ".join(checks)
    if risky:
        top = max(risky, key=lambda b: b["risk"])
        said += " The highest risk is %s, at %s." % (top["bed"], _percent(top["risk"]))
    return said


def ask(text, hour=30, state=None):
    text = " ".join(str(text).split())[:300]
    m = _model()
    each = votes(text, m)
    p = each.mean(0)
    order = np.argsort(-p)
    T, best = m["topics"], int(order[0])
    named = re.search(r"\bbed\s*\d+", text.lower()) is not None
    if named and p[[t["id"] for t in T].index("bed_now")] > .15:                    # a bed was named, and that topic is in the running
        best = [t["id"] for t in T].index("bed_now")
    ids = [t["id"] for t in T]
    if re.search(r"\b(i|im|me|my)\b", text.lower()) and (p[ids.index("sick")] > .08 or HURT.search(text.lower()) and not named and not (T[best]["id"] == "settings" and p[best] >= float(m["least"]))) and T[best]["id"] != "treat":      # someone may be asking about themselves: always the safe answer
        return {"sure": True, "p": round(float(p[ids.index("sick")]), 4), "agree": int((each.argmax(1) == ids.index("sick")).sum()), "guesses": [], "more": [], "answer": T[ids.index("sick")]["a"], "page": T[ids.index("sick")]["page"], "topic": T[ids.index("sick")]["q"]}
    sure = bool(p[best] >= float(m["least"]) and T[best]["id"] != "off") and bool(tidy(text))
    guesses = [{"q": T[i]["q"], "p": round(float(p[i]), 4), "votes": int((each.argmax(1) == i).sum())} for i in order[:4]]
    more = [T[i]["q"] for i in order[:6] if (i != best or not sure) and (p[i] > .01 or not sure) and T[i]["id"] not in ("off", "hello")][:3]
    out = {"sure": sure, "p": round(float(p[best]), 4), "agree": int((each.argmax(1) == best).sum()), "guesses": guesses, "more": more}
    if not sure:
        plain = " ".join(words(text))
        for find, q, page, a in CHECKED:
            if find.search(plain):
                try:
                    a = a.format(**facts())
                except OSError:
                    a = "Those results aren't in this copy of the project."
                return dict(out, sure=True, checked=True, answer=a, page=page, topic=q)
        return dict(out, answer="I'm not sure about that one. I only know about Prodrome, so I won't guess. You could try one of these.", page="", topic=None)
    t = T[best]
    answer = t["a"]
    if t["id"] in LIVE:
        try:
            answer = live(t["id"], text, hour, state)
        except Exception as e:                                                       # the past patients aren't in every copy of the project
            if type(e).__name__ != "Unavailable" and state is not None:
                raise
            answer = "I can't see the Ward's patients in this copy of the project."
    elif "{" in answer:
        try:
            answer = answer.format(**facts())
        except OSError:
            answer = "Those results aren't in this copy of the project."
    return dict(out, answer=answer, page=t["page"], topic=t["q"])


def card():
    """What the SI page says about the helper itself."""
    m = _model()
    T = m["topics"]
    return {"topics": len(T) - 1, "trained_on": sum(len(t["train"]) for t in T), "networks": MODELS, "weights": int(sum(m[k].size for k in ("w1", "b1", "w2", "b2"))),
            "tested_on": int(m["tested"][0]), "right": int(m["tested"][1]), "wrong": int(m["tested"][2]), "unsure": int(m["tested"][3]), "least": float(m["least"]),
            "questions": [t["q"] for t in T if t["id"] not in ("off", "hello", "sick")],
            "try": [t["q"] for t in T if t["id"] in ("howsi", "better", "ward_now", "bed_now", "sepsis", "accuracy", "helper", "limits")]}


# ------------------------------------------------------------------ training
ANY = ["what is %s", "who is %s", "how do i %s", "tell me about %s", "where is %s", "why is %s so popular", "how does %s work", "can you explain %s", "what do you think about %s", "how much is %s", "show me %s", "is %s good"]
THING = """football, pizza, london, minecraft, homework, shakespeare, einstein, coffee, japan, mathematics, the moon, a volcano, my cat, a bicycle, the ocean, netflix, a guitar, chess, gravity, the weather, a recipe,
photosynthesis, basketball, music, a passport, tennis, the stock market, a laptop, space travel, gardening, history, a birthday present, fashion, a haircut, youtube, a sandwich, the pyramids, climate, politics"""
THING = [t.strip() for t in THING.split(",")]


SAME = (("patients", "people"), ("how do i", "how can i", "how do you"), ("what is", "whats", "what exactly is"), ("does it", "can it", "will it"))


def _spoil(text, rng):
    """The same question asked a little differently: a word left out, or a spelling mistake."""
    if rng.random() < .3:
        same = SAME[int(rng.integers(len(SAME)))]
        for a in same:
            if re.search(r"\b" + a + r"\b", text):
                text = re.sub(r"\b" + a + r"\b", same[int(rng.integers(len(same)))], text, count=1)
                break
    w = text.split()
    if len(w) > 3 and rng.random() < .5:
        w.pop(int(rng.integers(len(w))))
    if rng.random() < .6:
        i = int(rng.integers(len(w)))
        s = w[i]
        if len(s) > 3:
            j = int(rng.integers(1, len(s) - 1))
            w[i] = (s[:j] + s[j + 1:], s[:j] + s[j + 1] + s[j] + s[j + 2:], s[:j] + s[j] + s[j:])[int(rng.integers(3))]
    lead = ("", "", "", "", "please tell me ", "can you tell me ", "i want to know ", "um ", "hey ")
    text = lead[int(rng.integers(len(lead)))] + " ".join(w)
    if rng.random() < .08:                                                            # a word it has never seen
        w = text.split()
        w.insert(int(rng.integers(len(w) + 1)), "zq%d" % rng.integers(999))
        text = " ".join(w)
    return text


def _fit(T, seed, each=120, rounds=25):
    import torch
    rng, seen = np.random.default_rng(seed), known(T)
    x, y = [], []
    for k, t in enumerate(T):
        off = t["id"] == "off"
        base = t["train"] + ([] if off else [t["q"]])
        n = max(2, round(1.5 * each / len(base))) if off else max(1, round(each / len(base)))      # every topic gets about the same weight
        for q in base:
            for i in range(n):
                x.append(numbers(_spoil(q, rng) if i else q, seen))
                y.append(k)
    for _ in range(80):                                                               # made-up questions about other things, so it learns to say "I'm not sure"
        x.append(numbers(ANY[int(rng.integers(len(ANY)))] % THING[int(rng.integers(len(THING)))], seen))
        y.append(len(T) - 1)
    torch.manual_seed(seed)
    x, y = torch.tensor(np.array(x)), torch.tensor(y)
    net = torch.nn.Sequential(torch.nn.Dropout(.1), torch.nn.Linear(WIDTH, HIDDEN), torch.nn.ReLU(), torch.nn.Dropout(.4), torch.nn.Linear(HIDDEN, len(T)))
    opt = torch.optim.AdamW(net.parameters(), 6e-3, weight_decay=.01)
    slower = torch.optim.lr_scheduler.CosineAnnealingLR(opt, rounds)
    loss = torch.nn.CrossEntropyLoss()
    for _ in range(rounds):
        for i in torch.randperm(len(x)).split(256):
            opt.zero_grad()
            loss(net(x[i]), y[i]).backward()
            opt.step()
        slower.step()
    return [p.detach().numpy() for p in net.parameters()]                             # w1, b1, w2, b2


def _join(fits):
    return dict(zip(("w1", "b1", "w2", "b2"), (np.stack(p) for p in zip(*fits))))


def score(m, T, asked, least):
    """Right topic, wrong topic, or 'not sure'. A question about something else is right when it isn't answered."""
    off, right, wrong, unsure = len(T) - 1, 0, 0, 0
    for k, q in asked:
        p = votes(q, m).mean(0)
        best = int(p.argmax())
        said = best != off and p[best] >= least
        if k == off:
            right, wrong = right + (not said), wrong + said
        else:
            right, wrong, unsure = right + (said and best == k), wrong + (said and best != k), unsure + (not said)
    return right, wrong, unsure


def train():
    T = topics()
    m = dict(_join([_fit(T, s) for s in range(MODELS)]), seen=known(T))
    asked = [(k, q) for k, t in enumerate(T) for q in t["test"]]
    got = score(m, T, asked, LEAST)
    print("test questions, never trained on: %d. Right %d, wrong %d, not sure %d" % ((len(asked),) + got))
    np.savez_compressed(str(HERE / "helper_model.npz"), ids=np.array([t["id"] for t in T]), least=np.float64(LEAST), tested=np.array((len(asked),) + got), **{k: v.astype(np.float16) for k, v in m.items() if k != "seen"})
    for k, q in asked:
        p = votes(q, m).mean(0)
        if p.argmax() != k or p.max() < LEAST:
            print("  ", q, "->", T[int(p.argmax())]["id"], round(float(p.max()), 2), "| should be", T[k]["id"])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        from . import past_ward
        print(json.dumps(ask(" ".join(sys.argv[1:]), 30, past_ward.state), indent=1))
    else:
        train()
