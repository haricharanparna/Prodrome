"""Three more looks at the saved validation predictions. Added after seeing validation results; nothing is trained and no
choice changes.

1. AUROC and AUPRC, Prodrome minus NEWS2, on the same resampled patients.
2. Sepsis patients caught at a fixed number of calls per patient per day, and at every NEWS2 cutoff.
3. False alarms when both catch the same share of sepsis patients.

  python -m prodrome.phase3.extra <built folder> <results folder>
"""
import json
import sys
from pathlib import Path

import numpy as np

from . import metrics as M, run as R, simple as S
from .store import Store

RATES = (0.25, 0.5, 1.0, 1.76)
SITES = (("A and B", "AB"), ("A", "A"), ("B", "B"))


def curve(rows, pts, score, cutoffs):
    """Cutoffs from strict to loose -> (caught, ALERTs) per cutoff and patient. Same rules as the main result: 1 hour above, 4 quiet hours."""
    quiet = np.zeros(len(score), bool)
    pp = [M.per_patient(rows, pts, M.calls(rows["pid"], score, quiet, c)) for c in cutoffs]
    return np.array([p["detected"] for p in pp], float), np.array([p["alerts"] for p in pp])


def rate_and_share(cur, w, pts, days):
    never, sick = w * (pts["onset"] == M.NEVER), w * (pts["onset"] >= 0)
    return cur[1] @ never / (never @ days), cur[0] @ sick / sick.sum()


def at_rate(rate, share, target):
    """Share caught at exactly this rate, on the straight line between the two nearest cutoffs."""
    return float(np.interp(target, np.r_[0, rate], np.r_[0, share]))


def rate_for(rate, share, target):
    """Calls needed to catch this share."""
    best = np.maximum.accumulate(np.r_[0, share])
    k = int(np.argmax(best >= target - 1e-12))
    if best[-1] < target - 1e-12:
        return np.nan
    r = np.r_[0, rate]
    return float(r[k] if best[k] == best[k - 1] or k == 0 else r[k - 1] + (r[k] - r[k - 1]) * (target - best[k - 1]) / (best[k] - best[k - 1]))


def measure(built, folder, n_boot=1000):
    va = Store(built, "val")
    primary = json.loads(Path(folder, "results.json").read_text())["chosen_for_the_final_test"]["primary"]
    rows, pts = va.rows, va.patients
    prob, _, _ = S.crossfit(va, {primary: R.load_scores(built, *primary.split("_", 2)).mean(0)}, log=lambda *_: None)
    p, n2 = prob[primary], rows["NEWS2"]
    days = np.bincount(rows["pid"], minlength=len(pts["onset"])) / 24
    cut_p = np.unique(np.quantile(p, 1 - np.geomspace(0.6, 0.0003, 70)))[::-1]
    cut_n = np.arange(int(n2.max()), 0, -1)
    P, N = curve(rows, pts, p, cut_p), curve(rows, pts, n2, cut_n)
    out = {"label": "added after seeing validation results", "resamples": n_boot}
    boots = list(M.resamples(pts["hosp"], n_boot))
    for where, sites in SITES:
        here = np.isin(pts["hosp"], list(sites)).astype(float)
        k = here[rows["pid"]] > 0
        rank = [M.Ranking(rows["y"][k], s[k], rows["pid"][k]) for s in (p, n2)]

        def one(w):
            (rp, sp), (rn, sn) = rate_and_share(P, w, pts, days), rate_and_share(N, w, pts, days)
            r = {}
            a, b = rank[0](w), rank[1](w)
            r["auroc"], r["auprc"] = a[0] - b[0], a[1] - b[1]
            for t in RATES:
                x, y = at_rate(rp, sp, t), at_rate(rn, sn, t)
                r.update({"rate %g prodrome" % t: x, "rate %g news2" % t: y, "rate %g difference" % t: x - y})
            for i, c in enumerate(cut_n):
                need = rate_for(rp, sp, sn[i])
                r.update({"cutoff %d calls" % c: rn[i], "cutoff %d caught" % c: sn[i], "cutoff %d prodrome caught" % c: at_rate(rp, sp, rn[i]),
                          "cutoff %d difference" % c: at_rate(rp, sp, rn[i]) - sn[i], "cutoff %d prodrome calls" % c: need, "cutoff %d saved" % c: rn[i] - need})
            return r
        full, many = one(here), [one(w * here) for w in boots]
        out[where] = {key: {"value": float(v), "ci95": M.interval([m[key] for m in many])} for key, v in full.items()}
    out["cutoffs"] = [int(c) for c in cut_n]
    Path(folder, "extra.json").write_text(json.dumps(out, indent=1))
    write(folder)


def write(folder):
    from .report import num, pct, points, table
    r = json.loads(Path(folder, "extra.json").read_text())
    out = ["# Three more looks at the validation results", "", "**Added after seeing validation results.** They use the saved predictions. Nothing was trained, no choice "
           "changed, and the final test is still locked. Brackets are 95% intervals from the same 1,000 resampled groups of patients.", "",
           "\"Prodrome\" is version 1: gradient boosting, not our network. A call is an ALERT. Neither method gives REVIEWs here.", "",
           "**Read these with care.** There are many comparisons here, so one clear difference among them can be luck. The cutoffs are read off the same "
           "patients they are scored on. Prodrome ranks patients better overall, but at 1 call per patient per day or fewer no difference in patients "
           "caught is clear. The only clear one is near NEWS2's usual cutoff of 5.", "",
           "## 1. AUROC and AUPRC, Prodrome minus NEWS2", ""]
    out += table(["Hospital", "AUROC", "AUPRC"], [[w, num(r[w]["auroc"], 3, True), num(r[w]["auprc"], 4, True)] for w, _ in SITES])
    out += ["## 2. Sepsis patients caught at the same number of false calls", "",
            "NEWS2 only has whole-number cutoffs, so between two cutoffs this uses the straight line between them.", ""]
    for w, _ in SITES:
        out += ["**%s**" % w, ""] + table(["False calls per patient per day", "Prodrome", "NEWS2", "Difference"], [
            ["%g" % t, pct(r[w]["rate %g prodrome" % t]), pct(r[w]["rate %g news2" % t]), points(r[w]["rate %g difference" % t])] for t in RATES])
    out += ["**Every NEWS2 cutoff, A and B**", ""]
    a = r["A and B"]
    out += table(["NEWS2 cutoff", "False calls per patient per day", "NEWS2 caught", "Prodrome caught at that rate", "Difference"], [
        ["%d or more" % c, num(a["cutoff %d calls" % c]), pct(a["cutoff %d caught" % c]), pct(a["cutoff %d prodrome caught" % c]), points(a["cutoff %d difference" % c])]
        for c in reversed(r["cutoffs"]) if a["cutoff %d calls" % c]["value"] >= 0.02])
    out += ["## 3. False calls when both catch the same share", "", "At each NEWS2 cutoff, the calls Prodrome needs to catch the same share of sepsis patients.", ""]
    for w, _ in SITES:
        a = r[w]
        out += ["**%s**" % w, ""] + table(["NEWS2 cutoff", "Share caught by both", "NEWS2 false calls", "Prodrome false calls", "Fewer with Prodrome"], [
            ["%d or more" % c, "%.0f%%" % (100 * a["cutoff %d caught" % c]["value"]), num(a["cutoff %d calls" % c]), num(a["cutoff %d prodrome calls" % c]),
             num(a["cutoff %d saved" % c], 2, True)] for c in range(3, 10)])
    Path(folder, "extra.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    measure(sys.argv[1], sys.argv[2])
