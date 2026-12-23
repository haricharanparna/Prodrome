"""Sepsis-3 labels from routine ICU data (Singer et al., JAMA 2016; operationalised as in Seymour
et al., JAMA 2016), with the time windows of the PhysioNet/CinC Challenge 2019 so every dataset uses one rule.

  suspected infection  antibiotic + body-fluid culture close together:
                       culture first and antibiotic within 72 h, or antibiotic first and culture within 24 h.
                       t_suspicion = the earlier of the pair.
  organ dysfunction    SOFA rises by >= 2 points above its lowest value in the previous 24 h, at some time
                       between 24 h before and 12 h after t_suspicion.
  onset                the earlier of t_suspicion and that SOFA rise.

Simplifications (state them in the write-up):
  * cardiovascular SOFA uses MAP < 70 only (vasopressor doses are not scored), so it caps at 1
  * respiratory SOFA ignores ventilation status
  * a missing component counts as normal (0)
  * the Challenge's "antibiotics for 72 hours in a row" is not applied
All times are in hours from ICU admission.
"""
import numpy as np


def _score(x, cuts, higher_is_worse=True):
    """0-4 points from thresholds; NaN -> 0 (assume normal)."""
    x = np.asarray(x, float)
    pts = np.zeros(x.shape)
    for k, c in enumerate(cuts, 1):
        pts = np.where((x >= c) if higher_is_worse else (x < c), k, pts)
    return np.where(np.isnan(x), 0, pts)


def sofa(pf_ratio=None, platelets=None, bilirubin=None, map_=None, gcs=None, creatinine=None, n=None):
    """Total SOFA per time step (arrays of equal length; any may be None)."""
    def arr(v):
        return np.full(n, np.nan) if v is None else np.asarray(v, float)
    n = n or next(len(v) for v in (pf_ratio, platelets, bilirubin, map_, gcs, creatinine) if v is not None)
    resp = _score(arr(pf_ratio), [400, 300, 200, 100], higher_is_worse=False)
    coag = _score(arr(platelets), [150, 100, 50, 20], higher_is_worse=False)
    liver = _score(arr(bilirubin), [1.2, 2.0, 6.0, 12.0])
    cardio = np.where(np.isnan(arr(map_)), 0, (arr(map_) < 70).astype(float))
    cns = _score(arr(gcs), [15, 13, 10, 6], higher_is_worse=False)
    renal = _score(arr(creatinine), [1.2, 2.0, 3.5, 5.0])
    return resp + coag + liver + cardio + cns + renal


def suspicion_time(antibiotic_h, culture_h):
    """Earliest suspected-infection time (hours) or None."""
    best = None
    abx = np.sort(np.asarray(antibiotic_h, float))
    cul = np.sort(np.asarray(culture_h, float))
    for c in cul:
        if np.any((abx >= c) & (abx <= c + 72)):            # culture, then antibiotic within 72 h
            best = c if best is None else min(best, c)
    for a in abx:
        if np.any((cul >= a) & (cul <= a + 24)):            # antibiotic, then culture within 24 h
            best = a if best is None else min(best, a)
    return best


SOFA_BEFORE_H, SOFA_AFTER_H = 24, 12                         # Challenge 2019 (Reyna et al., 2020)


def onset_time(t_hours, sofa_series, t_susp, rise=2, lookback_h=24):
    """Sepsis-3 onset (hours) or None. t_hours: grid times; sofa_series: SOFA on that grid."""
    if t_susp is None:
        return None
    t = np.asarray(t_hours, float)
    s = np.asarray(sofa_series, float)
    dt = np.median(np.diff(t)) if len(t) > 1 else 1.0
    w = max(1, int(round(lookback_h / dt)))
    for i in np.where((t >= t_susp - SOFA_BEFORE_H) & (t <= t_susp + SOFA_AFTER_H))[0]:
        base = s[max(0, i - w):i + 1].min()
        if s[i] - base >= rise:
            return float(min(t_susp, t[i]))
    return None
