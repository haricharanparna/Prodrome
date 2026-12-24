"""Save what the home page draws, exactly as the app gives it.

  python web/save_beds.py          # writes bed4.json and real.json in web/src/saved/

Bed 4 of the demo ward (seed 11), and the totals of the real-patient validation. No training, and nothing about a single real patient.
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


def saved_real():
    """The validation results in results_v2_validation/luck_all.json: totals only, no patient. Every caught share keeps its luck number."""
    d = json.loads((ROOT / "results_v2_validation" / "luck_all.json").read_text(encoding="utf-8"))["validation"]
    c = json.loads((ROOT / "results_v2_validation" / "curves.json").read_text(encoding="utf-8"))
    cut = lambda v: {"value": round(v["value"], 4), "ci95": [round(x, 4) for x in v["ci95"]]}
    one = lambda where, key, name: {"name": name, "caught": cut(d[where][key]["caught"]), "luck": cut(d[where][key]["same_hours_without_sepsis"]),
                                    "beyond": cut(d[where][key]["beyond_luck"]), "calls": round(d[where][key]["calls_per_day"], 3)}
    return {"patients": c["patients"], "septic": c["septic"], "quiet": [one("0.5", "Version 1", "Prodrome"), one("0.5", "NEWS2 tuned", "NEWS2, tuned the same way")],
            "busy": [one("NEWS2", "Version 1", "Prodrome"), one("NEWS2", "NEWS2 at 5 or more", "NEWS2 at 5 or more")],
            "alarmed_without_sepsis": round(d["0.5"]["Version 1"]["any_alarm"]["without sepsis"]["value"], 4)}


if __name__ == "__main__":
    for file, data in (("bed4.json", saved_bed()), ("real.json", saved_real())):
        (OUT / file).write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
        print("wrote", file)
