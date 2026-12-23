"""Alert policy: turns a stream of (risk, uncertainty) into ALERT / REVIEW / ok.

* Persistence: risk must stay above threshold for `sustain` consecutive epochs. Real sepsis drift
  lasts hours; pain, agitation and transient fever spikes mostly do not.
* Abstention: if the would-be alert is uncertain (ensemble members disagree, conformal set is
  ambiguous, or too little signal was observed) it becomes REVIEW ("I don't know - please check"),
  not an alarm.
* Refractory: after an ALERT, the same patient is not re-alarmed for `refractory` epochs.

Parameters are tuned on validation patients only (see `tune_policy`).
"""
from dataclasses import dataclass, asdict
import itertools
import numpy as np

from .config import EPOCHS_PER_HOUR


@dataclass
class AlertPolicy:
    threshold: float
    sustain: int = 1
    max_spread: float = np.inf
    refractory: int = 4 * EPOCHS_PER_HOUR

    def step_state(self):
        return {"run": 0, "cool": 0}

    def step(self, st, risk, spread, unsure=False):
        st["run"] = st["run"] + 1 if risk >= self.threshold else 0
        st["cool"] = max(0, st["cool"] - 1)
        if st["run"] < self.sustain:
            return "ok"
        if unsure or spread > self.max_spread:
            return "REVIEW"
        if st["cool"] > 0:
            return "ALERT-ongoing"
        st["cool"] = self.refractory
        return "ALERT"

    def apply(self, idx, risk, spread, unsure):
        """Vectorised over a test set. idx (N,2) [patient, epoch] must be time-sorted within patient."""
        out = np.empty(len(risk), dtype=object)
        for p in np.unique(idx[:, 0]):
            m = np.where(idx[:, 0] == p)[0]
            m = m[np.argsort(idx[m, 1])]
            st = self.step_state()
            for i in m:
                out[i] = self.step(st, risk[i], spread[i], bool(unsure[i]))
        return out

    def to_dict(self):
        return {k: (None if v == np.inf else v) for k, v in asdict(self).items()}


def policy_metrics(idx, status, y, onset, window_h=12):
    """Patient-level outcomes of a policy.
    detected: ALERT within window_h before onset.  review_only: septic patient got REVIEW but no ALERT.
    onset: from evaluate.eval_onset, so every method leaves out the same late onsets.
    false_alarms_per_day: new ALERTs on never-septic patients.  reviews_per_day: new REVIEW episodes, all patients."""
    det, lead, rev_only, det_any, lead_any = [], [], [], [], []
    fa, rev_eps, days_neg, days_all = 0, 0, 0.0, 0.0
    for p in np.unique(idx[:, 0]):
        m = idx[:, 0] == p
        t, s = idx[m, 1], status[m]
        o = np.argsort(t)
        t, s = t[o], s[o]
        alert, rev = s == "ALERT", s == "REVIEW"
        rev_eps += int(rev[0]) + int(np.sum(rev[1:] & ~rev[:-1]))
        days_all += len(t) / (24 * EPOCHS_PER_HOUR)
        if onset[p] >= 0:
            w = (t >= onset[p] - window_h * EPOCHS_PER_HOUR) & (t < onset[p])
            hit = alert & w
            det.append(hit.any())
            rev_only.append(not hit.any() and (rev & w).any())
            flag = (alert | rev) & w
            det_any.append(flag.any())
            if flag.any():
                lead_any.append((onset[p] - t[flag].min()) / EPOCHS_PER_HOUR)
            if hit.any():
                lead.append((onset[p] - t[hit].min()) / EPOCHS_PER_HOUR)
        elif onset[p] == -1:                                # not late onsets (evaluate.eval_onset)
            fa += int(alert.sum())
            days_neg += len(t) / (24 * EPOCHS_PER_HOUR)
    alerts = np.isin(status, ["ALERT", "ALERT-ongoing"])
    reviews = status == "REVIEW"
    return {"septic_patients": len(det), "late_onset_patients": int((np.asarray(onset)[np.unique(idx[:, 0])] == -2).sum()),
            "patients_detected": float(np.mean(det)) if det else np.nan,
            "septic_review_only": float(np.mean(rev_only)) if rev_only else np.nan,
            "median_hours_warning": float(np.median(lead)) if lead else np.nan,
            "patients_flagged_alert_or_review": float(np.mean(det_any)) if det_any else np.nan,
            "median_hours_first_flag": float(np.median(lead_any)) if lead_any else np.nan,
            "false_alarms_per_patient_day": fa / days_neg if days_neg else np.nan,
            "reviews_per_patient_day": rev_eps / days_all if days_all else np.nan,
            "alert_precision": float(y[alerts].mean()) if alerts.any() else np.nan,
            "review_precision": float(y[reviews].mean()) if reviews.any() else np.nan}


def tune_policy(idx, risk, spread, unsure, y, onset, max_fa_per_day=0.3, max_reviews_per_day=0.5):
    """Grid search on VALIDATION data. A REVIEW means a nurse checks the patient, so it counts toward
    catching sepsis, but under its own budget. Maximise septic patients flagged (alert or review),
    subject to false alarms/day and reviews/day; tie-break on earliest flag, then on full alerts."""
    thrs = np.unique(np.quantile(risk[y == 0], [0.90, 0.93, 0.95, 0.97, 0.98, 0.99]))
    spreads = [np.inf] + list(np.quantile(spread[risk >= thrs[0]], [0.5, 0.7, 0.85]))
    best, best_key = None, None
    for thr, sus, ms in itertools.product(thrs, [1, 3, 6, 9, 12], spreads):
        pol = AlertPolicy(float(thr), sus, float(ms))
        m = policy_metrics(idx, pol.apply(idx, risk, spread, unsure), y, onset)
        ok = (m["false_alarms_per_patient_day"] <= max_fa_per_day) and (m["reviews_per_patient_day"] <= max_reviews_per_day)
        key = (ok, m["patients_flagged_alert_or_review"], np.nan_to_num(m["median_hours_first_flag"]),
               m["patients_detected"], -m["false_alarms_per_patient_day"])
        if best_key is None or key > best_key:
            best, best_key = (pol, m), key
    return best
