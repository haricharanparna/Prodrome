"""The research tools without the browser.

  prodrome-lab run compare --patients 60 --models prodrome news2 boosting --ablations no_temp
  prodrome-lab run fairness|stress|drift|benchmark
  prodrome-lab list                         prodrome-lab reproduce ID
  prodrome-lab export ID --out FOLDER       (report.md, experiment.json, metrics.csv)
  prodrome-lab check FILE.csv|.json|.parquet
  prodrome-lab config FILE.json             (are these experiment settings valid?)
  prodrome-lab doctor                       (what works on this computer)
  prodrome-lab test                         (run the automated tests)
"""
import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path


def _wait(j):
    from . import lab
    last = None
    while True:
        s = next(q for q in lab.jobs()["jobs"] if q["id"] == j["id"])
        if s["message"] != last:
            last = s["message"]
            print("  %3.0f%%  %s" % (100 * s["part"], last), flush=True)
        if s["state"] not in ("waiting", "running"):
            break
        time.sleep(.3)
    if s["state"] != "done":
        raise SystemExit(1)
    return s["result"]


def export(i, out):
    from . import lab
    e, d = lab.load(i), Path(out)
    d.mkdir(parents=True, exist_ok=True)
    (d / "report.md").write_text(lab.experiment_report(e), encoding="utf-8")
    (d / "experiment.json").write_text(json.dumps(e, indent=1), encoding="utf-8")
    if e["kind"] == "compare":
        with open(str(d / "metrics.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["method", "metric", "value", "low", "high"])
            for g in ("models", "ablations"):
                for m in e["results"][g].values():
                    w.writerows([m["label"], k] + v for k, v in m["metrics"].items())
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(prog="prodrome-lab", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do")
    r = sub.add_parser("run")
    r.add_argument("kind", choices=["compare", "fairness", "stress", "drift", "benchmark"])
    r.add_argument("--name")
    r.add_argument("--config", help="a JSON file with settings; the options below change them")
    for k, t in (("patients", int), ("seed", int), ("interval", int), ("horizon", int), ("hours", int), ("boot", int)):
        r.add_argument("--" + k, type=t)
    for k in ("models", "ablations", "stress"):
        r.add_argument("--" + k, nargs="+")
    sub.add_parser("list")
    sub.add_parser("reproduce").add_argument("id")
    x = sub.add_parser("export")
    x.add_argument("id")
    x.add_argument("--out", default="prodrome-export")
    sub.add_parser("check").add_argument("file")
    sub.add_parser("config").add_argument("file")
    sub.add_parser("doctor")
    sub.add_parser("test")
    a = ap.parse_args(argv)
    if a.do is None:
        ap.error("choose what to do")
    if a.do == "test":
        return subprocess.call([sys.executable, "-m", "pytest", "-q", str(Path(__file__).resolve().parents[2] / "tests")])
    from . import datacheck, lab
    try:
        if a.do == "run":
            cfg = json.loads(Path(a.config).read_text(encoding="utf-8")) if a.config else {}
            cfg.update({k: getattr(a, k) for k in ("patients", "seed", "interval", "horizon", "hours", "boot", "models", "ablations", "stress") if getattr(a, k) is not None})
            i = _wait(lab.run({"kind": a.kind, "name": a.name, "config": cfg}))
            print(lab.experiment_report(lab.load(i)) + "\nSaved as " + i)
        elif a.do == "reproduce":
            q = lab.load(_wait(lab.run({"kind": "reproduce", "id": a.id})))["reproduced"][-1]
            print("Same result" if q["same"] else "Different result (largest difference: %s)" % q["largest_difference"])
            return 0 if q["same"] else 1
        elif a.do == "list":
            for e in lab.listing()["experiments"]:
                print(e["id"], time.strftime("%Y-%m-%d %H:%M", time.localtime(e["created"])), e["kind"], e["name"])
        elif a.do == "export":
            print("Saved in", export(a.id, a.out))
        elif a.do == "check":
            q = datacheck.check(*datacheck.read_file(a.file))
            q.pop("preview")
            print(json.dumps(q, indent=1))
            return 1 if q["problems"] else 0
        elif a.do == "config":
            print(json.dumps(lab.clean_config(json.loads(Path(a.file).read_text(encoding="utf-8"))), indent=1))
        elif a.do == "doctor":
            s = lab.system()
            print(json.dumps({k: s[k] for k in ("system", "is_jetson", "cores", "memory_used", "memory_total", "disk_free_gb", "versions", "sensors", "live", "lab_folder")}, indent=1, default=str))
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
