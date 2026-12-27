"""Bedside gateway runtime: BLE packets -> signal quality -> features -> personal baseline ->
ensemble -> calibrated risk + "I don't know" + per-sensor explanation -> alert record.

Same code path the Raspberry Pi will run; here it is fed by the simulator instead of a radio.
"""
from collections import deque
import numpy as np
import torch

from .config import (FEATURES, BASE_FEATURES, DERIVED, GROUPS, GROUP_NAMES, SEQ_LEN, SQI_REJECT,
                     EPOCH_MIN, group_quality, plausible)
from .baseline import PersonalBaseline
from .model import (ProdromeTransformer, ProdromeEnsemble, GIDX, PRIOR_MU, PRIOR_SD, H_LONG,
                    progression_summary, skin_band)
from .config import EPOCHS_PER_HOUR
from .signals import extract_features
from .protocol import packets_to_window, quality_penalty
from .alerting import AlertPolicy

UNITS = {"hr": "bpm", "rmssd": "ms", "sdnn": "ms", "spo2": "%", "perf_index": "%", "pulse_amp_var": "%",
         "t_core": "°C", "t_periph": "°C", "t_gradient": "°C", "resp_rate": "/min", "activity": "g",
         "temp_trend": "°C/h", "rr_var": "/min", "rel_tachy": "bpm"}
LABEL = {"hr": "Heart rate", "rmssd": "Pulse variability (RMSSD)", "sdnn": "Pulse variability (SDNN)", "spo2": "SpO₂",
         "perf_index": "Perfusion index", "pulse_amp_var": "Pulse amplitude variation",
         "t_core": "Core temp", "t_periph": "Finger temp", "t_gradient": "Core-finger gap",
         "resp_rate": "Breathing rate", "activity": "Movement",
         "temp_trend": "Temperature trend", "rr_var": "Breathing variability", "rel_tachy": "Relative tachycardia"}


def load_ensemble(path):
    try:
        ck = torch.load(path, map_location="cpu", weights_only=False)
    except TypeError:                                      # PyTorch < 1.13 has no weights_only
        ck = torch.load(path, map_location="cpu")
    arch = ck.get("arch", {})
    members = []
    for sd in ck["state_dicts"]:
        m = ProdromeTransformer(d=arch.get("d", 32), layers=arch.get("layers", 2), history=arch.get("history", True))
        m.load_state_dict(sd)
        m.eval()
        members.append(m)
    ens = ProdromeEnsemble(members)
    ens.a, ens.b, ens.alpha = ck["a"], ck["b"], ck["alpha"]
    ens.prog_cal = ck.get("prog_cal")
    ens.split_id = ck.get("split_id")                       # who it was trained on (train.check_split)
    q = ck["q"]
    ens.q = q if "all" in q else {"all": q}                 # older checkpoints: pooled thresholds only
    ens.q = {g: {int(c): float(v) for c, v in qq.items()} for g, qq in ens.q.items()}
    return ens


KIT_POLICY = "kit_policy.json"


def model_id(results_dir="results"):
    """Fingerprint of the trained model, so alert settings tuned for another model are never used."""
    import hashlib
    import os
    with open(os.path.join(results_dir, "prodrome_ensemble.pt"), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def load_policy(results_dir="results", sensors=None):
    """Alert settings. sensors: names of the connected sensors, if known. A camera and chest temperature without a pulse
    board, ECG or finger sensor have their own settings (kit_policy.py); every other set uses the normal ones."""
    import json
    import os
    with open(os.path.join(results_dir, "results.json")) as f:
        p = json.load(f)["policy"]
    path, s = os.path.join(results_dir, KIT_POLICY), set(sensors or ())
    if {"camera", "t_core"} <= s and not s & {"ppg", "ecg", "t_periph"} and os.path.exists(path):
        with open(path) as f:
            kit = json.load(f)
        if kit["model"] == model_id(results_dir):
            p = kit["policy"]
        else:
            print("kit_policy.json was tuned for another model, so the normal alert settings are used. Run: python -m prodrome.kit_policy")
    return AlertPolicy(**{k: (float("inf") if v is None else v) for k, v in p.items()})


NO_SIGNAL = "NO SIGNAL - no sensor is giving a usable reading"


class Gateway:
    def __init__(self, ensemble, policy: AlertPolicy, defer=False, patient=None):
        """defer=True (simulations): collect every epoch, then score them all in one batch with
        finalize(). Live use keeps defer=False and scores each epoch as it arrives.
        patient: optional details; skin_tone selects group-calibrated "I don't know" thresholds."""
        self.defer = defer
        self.band = skin_band((patient or {}).get("skin_tone"))
        self.hourly = deque(maxlen=EPOCHS_PER_HOUR)        # last hour of (personal z, drift)
        # rolling 1-hour summary at every epoch; only as far back as the model looks, so long runs stay small
        self.r1h = deque(maxlen=EPOCHS_PER_HOUR * H_LONG + 1)
        self.risks = deque(maxlen=EPOCHS_PER_HOUR + 1)
        self.pending = []
        self.ens = ensemble
        self.policy = policy
        self.thr = policy.threshold
        self.pstate = policy.step_state()
        self.base = PersonalBaseline(1)
        self.last_pop = PRIOR_MU.copy()
        self.buf = deque(maxlen=SEQ_LEN)
        self.epoch = 0
        self.since = 0                                      # epoch the personal baseline started from

    def reset_baseline(self):
        """Forget this patient's normal and learn it again, e.g. after a sensor was moved. There is no risk for the next hour.
        The alert rules keep their state, so a reset can't cause a second alert or cut a quiet time short."""
        self.base = PersonalBaseline(1)
        self.last_pop = PRIOR_MU.copy()
        for q in (self.buf, self.hourly, self.r1h, self.risks):
            q.clear()
        self.since = self.epoch

    def ingest_packets(self, packets):
        return self.ingest_window(packets_to_window(packets))

    def ingest_window(self, win):
        """A reassembled window (protocol.packets_to_window). Packet loss, missing channels and
        device flags (lead-off, PPG saturation) lower that sensor's quality so it can be rejected."""
        feats, sqi = extract_features(win)
        pen = quality_penalty(win) if "channel_loss" in win else {}
        sqi = {k: v * pen.get(k, 1.0) for k, v in sqi.items()}
        rec = self.ingest_features(feats, sqi)
        rec["link"] = {"lost_packets": win.get("lost_packets", 0), "missing": win.get("missing", []),
                       "battery_pct": (win.get("status") or {}).get("battery_pct")}
        return rec

    def ingest_features(self, feats, sqi):
        """feats: measured features; sqi: per-sensor or per-group quality (see config.group_quality)."""
        q = group_quality(sqi)
        xb = np.array([float(feats[f]) if f in feats and feats[f] is not None else np.nan
                       for f in BASE_FEATURES], dtype=float)
        for g in ("pulse", "temp", "breath"):
            if q.get(g, 0) < SQI_REJECT:
                xb[[BASE_FEATURES.index(f) for f in GROUPS[g]]] = np.nan
        real = plausible(xb)
        for i in np.where(np.isfinite(xb) & np.isnan(real))[0]:   # impossible: not used, and not shown as a reading either
            feats = dict(feats, **{BASE_FEATURES[i]: None})
        xb = real
        z, drift, cusum, xfull = self.base.step_measured(xb[None])
        x = xfull[0]
        obs = ~np.isnan(x)
        feats = dict(feats)
        for f in DERIVED:                                          # show derived vitals too
            v = x[FEATURES.index(f)]
            feats[f] = None if np.isnan(v) else float(v)
        sqi = q
        # measured features only: derived ones (e.g. temperature trend) outlive the sensor that fed them
        lost = not obs[:len(BASE_FEATURES)].any()
        self.last_pop = np.where(obs, x, self.last_pop)
        pop = (self.last_pop - PRIOR_MU) / PRIOR_SD
        row = {g: np.concatenate([pop[idx], z[0, idx], obs[idx].astype(float)]) for g, idx in GIDX.items()}
        row["glob"] = np.array([drift[0], np.log1p(cusum[0])])
        self.buf.append(row)
        # long memory: hourly summaries (same arithmetic as model.hourly_summary offline)
        self.hourly.append(np.concatenate([z[0], [drift[0]]]))
        self.r1h.append(np.mean(self.hourly, 0))
        rec = {"epoch": self.epoch, "t_hours": self.epoch * EPOCH_MIN / 60, "features": feats,
               "sqi": sqi, "z": dict(zip(FEATURES, z[0].round(2))),
               "normal": dict(zip(FEATURES, self.base.mu[0].round(2))),
               "sd": dict(zip(FEATURES, np.sqrt(self.base.var[0]).round(3))), "cusum": float(cusum[0]), "no_signal": lost}
        self.epoch += 1
        if len(self.buf) < SEQ_LEN:
            rec.update(status=NO_SIGNAL if lost else "warming up", risk=None)
            return rec

        xs = {k: torch.tensor(np.stack([r[k] for r in self.buf])[None], dtype=torch.float32)
              for k in self.buf[0]}
        t = self.epoch - 1
        hist = np.zeros((H_LONG, len(self.r1h[-1]) + 1))
        for k in range(1, H_LONG + 1):
            i = t - EPOCHS_PER_HOUR * k
            if i >= self.since:
                hist[k - 1, :-1], hist[k - 1, -1] = self.r1h[-1 - EPOCHS_PER_HOUR * k], 1.0
        xs["hist"] = torch.tensor(hist[None], dtype=torch.float32)
        q = float(np.mean([r[g][-len(GROUPS[g]):].mean() for r in self.buf for g in GROUP_NAMES]))
        if self.defer:
            rec["status"] = "pending"
            self.pending.append((rec, xs, z[0].copy(), q))
            return rec
        out = self.ens.predict(xs, quality=np.array([q]), groups=[self.band], progression=True)
        expl = self.explain(xs, z[0]) if float(out["risk"][0]) >= self.thr else None
        self._apply(rec, out, 0, q, expl)
        return rec

    def _apply(self, rec, out, i, q, expl):
        risk = float(out["risk"][i])
        rec.update(risk=risk, spread=float(out["spread"][i]), pred_set=str(out["pred_set"][i]), observed=q)
        st = self.policy.step(self.pstate, risk, rec["spread"], bool(out["abstain"][i]))
        if st == "REVIEW":
            why = str(out["reason"][i]) or "ensemble members disagree"
            rec["status"] = f"REVIEW - risk elevated but uncertain ({why})"
        elif st.startswith("ALERT"):
            rec["status"] = "ALERT"
        elif rec["no_signal"]:                              # low risk from old readings is not reassurance
            rec["status"] = NO_SIGNAL
        else:
            rec["status"] = "ok"
        if expl is not None:
            rec["explanation"] = expl
        # progression: when onset is likely + which way risk is heading over the last hour
        self.risks.append(risk)
        slope = (self.risks[-1] - self.risks[0]) if len(self.risks) > EPOCHS_PER_HOUR else 0.0
        trend = "rising" if slope > 0.05 else "falling" if slope < -0.05 else "steady"
        if "progression" in out:
            pr = progression_summary(out["progression"][i])
            pr["trend"] = trend
            when = ("if it develops, most likely in about %.0f h" % pr["if_onset_median_h"]
                    if pr["if_onset_median_h"] is not None else "")
            if rec["status"] == NO_SIGNAL:
                pr["summary"] = "no current readings"
            elif rec["status"] != "ok" or risk >= self.thr:
                pr["summary"] = "%.0f%% chance of onset within 6 h; %s; risk %s" % (100 * pr["p_within_6h"], when, trend)
            else:
                pr["summary"] = "risk %s" % trend
            rec["progression"] = pr

    def finalize(self):
        """Score all deferred epochs in one batch, then run the alert policy over them in order."""
        if not self.pending:
            return
        recs, xss, zs, qs = zip(*self.pending)
        X = {k: torch.cat([x[k] for x in xss]) for k in xss[0]}
        out = self.ens.predict(X, quality=np.array(qs), groups=[self.band] * len(qs), progression=True)
        hot = np.where(out["risk"] >= self.thr)[0]
        expls = {}
        if len(hot):
            Xh = {k: v[hot] for k, v in X.items()}
            base = out["risk"][hot]
            contrib = {}
            for gi, g in enumerate(GROUP_NAMES):
                drop = torch.zeros(len(hot), len(GROUP_NAMES) + 1, dtype=torch.bool)
                drop[:, gi] = True
                contrib[g] = base - self.ens.prob_from_logit(self.ens.raw(Xh, drop)[0])
            for j, i in enumerate(hot):
                expls[i] = {"sensor_contribution": {g: float(contrib[g][j]) for g in GROUP_NAMES},
                            "biggest_changes": self._changes(zs[i])}
        for i, rec in enumerate(recs):
            self._apply(rec, out, i, qs[i], expls.get(i))
        self.pending = []

    @staticmethod
    def _changes(z):
        top = sorted(range(len(FEATURES)), key=lambda i: -abs(z[i]))[:3]
        return [f"{LABEL[FEATURES[i]]} {z[i]:+.1f} SD vs this patient's normal" for i in top if abs(z[i]) >= 1.5]

    def explain(self, xs, z):
        base = float(self.ens.prob_from_logit(self.ens.raw(xs)[0])[0])
        groups = {}
        for i, g in enumerate(GROUP_NAMES):
            drop = torch.zeros(1, len(GROUP_NAMES) + 1, dtype=torch.bool)
            drop[0, i] = True
            groups[g] = base - float(self.ens.prob_from_logit(self.ens.raw(xs, drop)[0])[0])
        return {"sensor_contribution": groups, "biggest_changes": self._changes(z)}


NOT_IN_KIT = ("t_periph", "t_gradient")             # finger temperature: docs/HARDWARE_PLAN.md leaves that sensor for later


def demo_stream(ensemble, policy, hours=36, seed=7, septic=True, overrides=None, raw=True, progress=None):
    """Simulate one patient end to end.
    Only the sensors in our parts list feed it, so there is no finger temperature.
    raw=True : every epoch goes through raw pulse/temperature/camera signals and feature extraction,
               as on the wired Raspberry Pi setup (~20 s).
    raw=False: feeds the simulator's epoch features + signal quality straight to the gateway (seconds)."""
    from .simulate import simulate_cohort, simulate_window
    ov = dict(overrides or {})
    ov.setdefault("septic", septic)
    c = simulate_cohort(1, hours, seed=seed, overrides=ov)
    tone = int(c.demo["skin_tone"][0])
    gw = Gateway(ensemble, policy, defer=True, patient={"skin_tone": tone})
    recs = []
    T = c.X.shape[1]
    if raw:
        X = c.X[0].copy()
        for t in range(1, len(X)):                      # true values where the cohort sim rejected them
            X[t] = np.where(np.isnan(X[t]), X[t - 1], X[t])
        X = np.where(np.isnan(X), PRIOR_MU[:len(BASE_FEATURES)], X)
    for t in range(T):
        if raw:
            # wired setup: pulse board + chest temperature + camera (no ECG, no IMU)
            v = dict(zip(BASE_FEATURES, X[t]))
            win = simulate_window(hr=v["hr"], rmssd=max(v["rmssd"], 3), sdnn=max(v["sdnn"], 4),
                                  resp_rate=float(np.clip(v["resp_rate"], 7, 40)),
                                  perf_index=max(v["perf_index"], 0.2), spo2=v["spo2"], pulse_amp_var=v["pulse_amp_var"],
                                  t_core=v["t_core"], t_periph=v["t_periph"],
                                  motion=float(np.clip(v["activity"], 0, 1)), skin_tone=tone, seed=seed * 10000 + t)
            win["missing"] = ["ecg", "acc_x", "acc_y", "acc_z"]
            win["camera_missing"] = bool(c.sqi[0, t, 2] < SQI_REJECT and np.isnan(c.X[0, t, BASE_FEATURES.index("activity")]))
            feats, sqi = extract_features(win)
            recs.append(gw.ingest_features({f: v for f, v in feats.items() if f not in NOT_IN_KIT}, sqi))
        else:
            feats = {f: float(c.X[0, t, i]) for i, f in enumerate(BASE_FEATURES)
                     if f not in NOT_IN_KIT and np.isfinite(c.X[0, t, i])}
            recs.append(gw.ingest_features(feats, dict(zip(["pulse", "temp", "breath"], c.sqi[0, t].astype(float)))))
        if progress and t % 12 == 0:
            progress(t / T)
    gw.finalize()
    from .simulate import SOURCES, CONDITIONS, MEDS
    src = int(c.demo["source"][0])
    info = {"onset_hours": float(c.onset[0] * EPOCH_MIN / 60) if c.onset[0] >= 0 else None,
            "age": float(c.demo["age"][0]), "sex": int(c.demo["sex"][0]), "skin_tone": tone,
            "bmi": float(c.demo["bmi"][0]), "source": SOURCES[src] if src >= 0 else None,
            "conditions": [k for k in CONDITIONS if c.demo[k][0]], "medications": [k for k in MEDS if c.demo[k][0]],
            "ward": {k: np.asarray(v[0]).tolist() for k, v in c.ward.items()}}
    return recs, info
