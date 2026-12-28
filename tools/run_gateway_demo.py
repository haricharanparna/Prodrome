"""Stream one simulated patient through the full gateway (raw signals -> BLE packets -> alert)
and write results/dashboard.html. Run tools/run_experiment.py first to train the model.

  python tools/run_gateway_demo.py                 # septic patient
  python tools/run_gateway_demo.py --not-septic    # control patient (checks false alarms)
"""
import argparse, json
from pathlib import Path
import torch
import numpy as np

from prodrome.gateway import load_ensemble, demo_stream
from prodrome.dashboard import render
from prodrome.alerting import AlertPolicy

torch.set_num_threads(4)

ap = argparse.ArgumentParser()
ap.add_argument("--hours", type=int, default=36)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--not-septic", action="store_true")
a = ap.parse_args()

res = json.loads(Path("results/results.json").read_text())
ens = load_ensemble("results/prodrome_ensemble.pt")
pol = AlertPolicy(**{k: (np.inf if v is None else v) for k, v in res["policy"].items()})
recs, info = demo_stream(ens, pol, hours=a.hours, seed=a.seed, septic=not a.not_septic)
name = "dashboard_control.html" if a.not_septic else "dashboard.html"
render(recs, info, res["threshold"], Path("results") / name)

first = next((r for r in recs if r["status"] == "ALERT"), None)
print(f"patient: {info}")
print(f"first alert: {first['t_hours']:.1f} h" if first else "no alert")
if first and info["onset_hours"] is not None:
    print(f"warning before simulated onset: {info['onset_hours'] - first['t_hours']:.1f} h")
print(f"'review' epochs: {sum(r['status'].startswith('REVIEW') for r in recs)} / {len(recs)}")
print(f"wrote results/{name}")
