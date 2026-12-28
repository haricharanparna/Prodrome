"""Writes report.md from results.json of the simple-model run (prodrome.phase3.simple). Group results only.

  python -m prodrome.phase3.report <results folder>
"""
import json
import sys
from pathlib import Path

import numpy as np

SITES = ("A and B", "A", "B")
KIND = {"gbm": "Gradient boosting", "lr": "Logistic regression", "net": "Network"}
TRAINED = {"AB": "A and B", "A": "A only", "AB_small": "A and B, as many patients as A alone"}


def pct(x):
    return "%.0f%% (%.0f to %.0f)" % tuple(100 * v for v in (x["value"], *x["ci95"]))


def num(x, d=2, sign=False):
    return ("%+.*f (%+.*f to %+.*f)" if sign else "%.*f (%.*f to %.*f)") % (d, x["value"], d, x["ci95"][0], d, x["ci95"][1])


def points(x):
    return "%+.1f points (%+.1f to %+.1f)" % tuple(100 * v for v in (x["value"], *x["ci95"]))


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in rows] + [""]


def method(name):
    kind, arm, sites = name.split("_", 2)
    return KIND[kind], arm, TRAINED[sites]


def main_table(res, primary, sites=SITES):
    rows = []
    for where in sites:
        for name, m in (("Prodrome", res[where]["methods"][primary]), ("NEWS2", res[where]["methods"]["NEWS2"])):
            rows.append([where, name, pct(m["detected"]), num(m["false_alarms_per_day"]), num(m["reviews_per_day"]),
                         num(m["workload_per_day"]), num(m["median_warning_h"], 1), num(m["auroc"], 3), num(m["auprc"], 3)])
    return table(["Hospital", "Method", "Sepsis patients caught", "False ALERTs per patient per day", "REVIEWs per patient per day",
                  "Both together", "Typical warning, hours", "AUROC", "AUPRC"], rows)


def write(folder):
    r = json.loads(Path(folder, "results.json").read_text())
    c, held, bp = r["chosen_for_the_final_test"], r["held_out"], r["blood_pressure"]
    primary, base, checks = c["primary"], c["baseline"], r["checks"]
    kind, arm, _ = method(primary)
    pol, sh = c["methods"][primary]["policy"], checks["shuffled_labels"]
    out = ["# Real-patient validation results", "",
           "**Validation results, not final results.** The final test patients have not been opened. Run on %s with the plan in "
           "[PHASE3_PLAN.md](../../docs/plans/PHASE3_PLAN.md), changed on 24 December 2026 before any training." % r["date"], "",
           "- Data: PhysioNet/CinC Challenge 2019, two US hospitals, past ICU records. Trained on %s patients, checked on %s others."
           % tuple(format(v, ",") for v in (r["patients"]["training"], r["patients"]["validation"])),
           "- **\"Prodrome\" here is %s** with Prodrome's inputs and alert rules, not our network. **The network has no valid "
           "real-patient result.**" % kind.lower(),
           "- NEWS2 is missing part of what it uses on a ward: consciousness is never recorded here, and oxygen support often isn't.",
           "- Brackets are 95% intervals. Not a clinical validation, not our sensors, and not a medical device.", "",
           "## Prodrome and NEWS2", "",
           "Alert settings were chosen on four fifths of the validation patients and scored on the rest, in turn. They were set to stay "
           "within NEWS2's workload.", ""]
    out += main_table(held, primary)
    out += ["Difference in sepsis patients caught, Prodrome minus NEWS2:", ""]
    out += ["- %s: %s. %d sepsis patients, %s without sepsis, %d left out because sepsis came after the 72 hours we look at, or after the record ended."
            % (w, points(held[w]["methods"][primary]["minus_NEWS2"]["detected"]), held[w]["septic"], format(held[w]["never"], ","),
               held[w]["late_left_out"]) for w in SITES]
    out += ["", "The settings match NEWS2's workload for both hospitals together, so it can differ inside one hospital. With settings "
            "chosen separately in each hospital, to match its own NEWS2 workload:", ""]
    out += main_table(r["workload_matched_in_each_hospital"], primary, "AB")
    out += ["- %s: %s." % (w, points(r["workload_matched_in_each_hospital"][w]["methods"][primary]["minus_NEWS2"]["detected"])) for w in "AB"]
    out += ["", "By the plan's rule 3 this would read: *%s*. Only the final test can answer it." % held["answer"], "",
            "With settings chosen and scored on the same patients, which flatters Prodrome:", ""]
    out += main_table(r["settings_chosen_on_the_same_patients"], primary)

    if Path(folder, "luck.json").exists():
        k = json.loads(Path(folder, "luck.json").read_text())
        out += ["## How much of this is luck?", "", "**Added after the results were seen.** It changes no choice. Both methods alert often, so some alerts "
                "come before sepsis by chance. This counts ALERTs in the same hours in patients of the same hospital who never got sepsis.", ""]
        out += table(["Method", "Sepsis patients caught", "ALERT in the same hours without sepsis", "Difference", "ALERTs followed by sepsis within 12 h"],
                     [[n, pct(k[n]["detected"]), pct(k[n]["same_hours_without_sepsis"]), points(k[n]["beyond_luck"]), "%d of %s (%.1f%%)" % (
                         k[n]["alerts_followed_by_sepsis_within_12h"], format(k[n]["alerts"], ","), 100 * k[n]["alerts_followed_by_sepsis_within_12h"] / k[n]["alerts"])]
                      for n in ("Prodrome", "NEWS2")])
        out += ["Prodrome's difference minus NEWS2's: %s." % points(k["Prodrome beyond NEWS2"]), ""]

    out += ["## Did the personal baseline help?", "", "**%s**" % (
        "No. No version was clearly better than having none, so it is dropped from the real-data model." if base["arm"] == "off"
        else "Yes. The version `%s` was clearly better than none." % base["arm"]), "",
        "Gradient boosting, 5 seeds. \"Clearly better\" needs +0.010 AUROC, 4 of 5 seeds and an interval above 0.", ""]
    rows = []
    for name, t in base["tests"].items():
        gain = np.mean(t["seeds_1"]) - np.mean(t["seeds_2"])
        site = [num({"value": s["difference"], "ci95": s["ci95"]}, 3, True) if s else "not measured" for s in
                (r["baseline_by_hospital"][h].get(name) for h in "AB")]
        rows.append([name, "%.3f and %.3f" % (np.mean(t["seeds_1"]), np.mean(t["seeds_2"])), "%+.3f" % gain,
                     "%d of 5" % sum(a > b for a, b in zip(t["seeds_1"], t["seeds_2"])),
                     num({"value": t["difference"], "ci95": t["ci95"]}, 3, True), *site])
    out += table(["Comparison", "Average AUROC", "Gain", "Seeds better", "Difference, A and B", "A", "B"], rows)

    out += ["## All models", "", "Same validation patients, settings scored on patients they weren't chosen on.", ""]
    for where in SITES:
        out += ["**%s**" % where, ""]
        rows = []
        for n, m in held[where]["methods"].items():
            label = list(method(n)) if "_" in n else [n, "", ""]
            cal = m.get("calibration")
            rows.append(label + [pct(m["detected"]), num(m["workload_per_day"]), num(m["auroc"], 3), num(m["auprc"], 3),
                                 "%.2f, %.2f" % (cal["slope"], cal["observed_over_expected"]) if cal else ""])
        out += table(["Method", "Baseline", "Trained on", "Caught", "Workload", "AUROC", "AUPRC", "Calibration slope, observed over expected"], rows)

    out += ["## The blood pressure question (exploratory)", "",
            "When Prodrome says REVIEW, does that hour's blood pressure lead to the right answer more often? 50% is no better than a "
            "fixed answer.", ""]
    if not bp["chosen_settings_have_reviews"]:
        out += ["The chosen settings never say \"I don't know\", so this uses the best settings that do, as the plan says.", ""]
    rows = []
    for w in SITES:
        b = bp[w]
        share = "%d of %d (%.0f%%)" % (b["with_blood_pressure"], b["reviews"], 100 * b["with_blood_pressure"] / max(b["reviews"], 1))
        rows.append([w, share, str(b["followed_by_sepsis"])] + ([pct(b["with"]), pct(b["without"]), points(b["difference"])]
                                                                if "with" in b else ["too few to say", "", ""]))
    out += table(["Hospital", "REVIEWs with a blood pressure", "Followed by sepsis within 12 h", "Balanced accuracy with it",
                  "Prodrome's own risk alone", "Difference"], rows)
    for w in SITES:
        b = bp[w]
        if "with" in b:
            out += ["- %s: plain accuracy %s, but always saying \"keep watching\" would score %.0f%%. Systolic 100 or below caught %.0f%% "
                    "of the REVIEWs followed by sepsis." % (w, pct(b["plain_accuracy"]), 100 * b["always_keep_watching_accuracy"],
                                                          100 * b["caught_by_blood_pressure"])]
    few = sum(bp[w]["too_few_vital_signs"] for w in "AB")
    if few == sum(bp[w]["reviews"] for w in "AB"):
        out += ["", "**Every one of these REVIEWs came from missing vital signs** (fewer than 2 of 4 recorded). None came from the model being unsure "
                "of the answer. That is also why so few had a blood pressure: little was recorded in those hours."]
    out += ["", "Low blood pressure is part of the sepsis definition itself, which favours this rule.", "",
            "## Checks for mistakes", "",
            "- Shuffled sepsis labels: validation AUROC %s. %s" % (", ".join("%.3f" % a for a in sh["auroc"]),
                                                                  "Passed (0.45 to 0.55)." if sh["passed"] else "**FAILED.**"),
            "- Real records cut short: %s patient-hours, no input or score changed, so nothing used a later hour."
            % format(checks["records_cut_short_hours_unchanged"], ","),
            "- Looked too good (AUROC above 0.80, or more than 20 points above NEWS2): %s." % ("**yes, see the notes**" if checks["looks_too_good"] else "no"),
            "", "## Fixed for the final test", "",
            "- %s, trained on A and B, baseline version `%s`." % (kind, arm),
            "- ALERT at a risk of %.1f%% or more for %d hour%s in a row, \"I don't know\" %s." % (
                100 * pol["threshold"], pol["sustain"], "" if pol["sustain"] == 1 else "s", "on" if pol["use_unsure"] else "off"), ""]
    Path(folder, "report.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    write(sys.argv[1])
