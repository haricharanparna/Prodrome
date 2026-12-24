"""Save what the home page draws, exactly as the app gives it.

  python web/save_beds.py          # writes bed4.json, bed6.json and evidence.json in web/src/saved/

Beds 4 and 6 of the demo ward (seed 11), and the numbers on the Evidence page. No training, no real patients.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "web" / "src" / "saved"
VITALS = ("hr", "spo2", "resp_rate", "t_core")
UNTIL_H = 18.5                                      # Bed 4's part of the page stops just after sepsis starts
WARD_H = 25.84                                      # the hour the demo ward opens at
REVIEW_H = (23.5, 26.76)                            # Bed 6: the models agree, disagree (REVIEW), and agree again


def _params(name):
    from prodrome.server import ward
    return next(b for b in ward({"seed": 11})["beds"] if b["bed"] == name)["params"]


def saved_bed(name="Bed 4", until=UNTIL_H):
    from prodrome.server import simulate
    j = simulate(_params(name))
    recs, info = j["records"], j["info"]
    keep = [r for r in recs if r["t"] <= until]
    last = [r for r in recs if WARD_H - 12.01 <= r["t"] <= WARD_H]
    return {"bed": name, "simulated": True, "onset": round(info["onset_hours"], 4),
            "first_alert": round(next(r["t"] for r in recs if r["status"] == "ALERT"), 4),
            "checks": [{"t": o["t"], "news2": o["news2"]} for o in info["observations"] if o["t"] <= until],
            "t": [round(r["t"], 4) for r in keep],
            "v": {f: [None if r["f"].get(f) is None else round(float(r["f"][f]), 2) for r in keep] for f in VITALS},
            "normal": {f: [list(r["normal"][f]) for r in keep] for f in VITALS},
            "ward": [None if r["f"].get("hr") is None else round(float(r["f"]["hr"]), 1) for r in last]}


def saved_review(name="Bed 6", span=REVIEW_H):
    """What each model inside Prodrome said, before averaging. Their spread is what turns an ALERT into a REVIEW."""
    import numpy as np
    from prodrome import server
    from prodrome.model import predict_logits
    params, ens, seen = _params(name), server._load()["ens"], []
    whole = ens.raw_all

    def listen(xs, drop=None):
        seen.append(np.stack([predict_logits(m, xs, drop) for m in ens.members]))
        return whole(xs, drop)
    server._cache.clear()
    ens.raw_all = listen
    try:
        recs = server.simulate(params)["records"]
    finally:
        del ens.raw_all
    said = 1 / (1 + np.exp(-seen[0]))
    first = len(recs) - said.shape[1]
    keep = [i for i, r in enumerate(recs) if span[0] <= r["t"] <= span[1]]
    for i in keep:                                  # these really are the numbers behind the saved spread
        assert abs(said[:, i - first].std() - recs[i]["spread"]) < 1e-4
    return {"bed": name, "simulated": True, "t": [round(recs[i]["t"], 4) for i in keep], "status": [recs[i]["status"].split(" ")[0] for i in keep],
            "models": [[round(float(x), 4) for x in m[[i - first for i in keep]]] for m in said],
            "ask": next(recs[i]["check"]["ask"] for i in keep if recs[i]["check"])}


def evidence():
    r = json.loads((ROOT / "results" / "results.json").read_text(encoding="utf-8"))["test_siteA"]
    keys = ("patients_detected", "median_hours_warning", "false_alarms_per_patient_day", "reviews_per_patient_day")
    return {"patients": 120, "septic": 40, "prodrome": {k: round(r["Prodrome"][k], 4) for k in keys}, "news2": {k: round(r["NEWS2"][k], 4) for k in keys}}


if __name__ == "__main__":
    for file, data in (("bed4.json", saved_bed()), ("bed6.json", saved_review()), ("evidence.json", evidence())):
        (OUT / file).write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
        print("wrote", file)
