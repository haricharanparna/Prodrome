"""Real-data loaders. Each returns a prodrome.simulate.Cohort, so training, evaluation and the
fairness audit run unchanged on MIMIC-IV or eICU once PhysioNet access is approved.

Never commit these datasets: PhysioNet's data use agreement forbids sharing them."""
import numpy as np

from ..simulate import Cohort


def save_cohort(cohort, path):
    """Save a Cohort to one .npz file (stays local: it contains credentialed data)."""
    arrays = {"X": cohort.X, "sqi": cohort.sqi, "y": cohort.y, "onset": cohort.onset}
    arrays.update({"ward__" + k: np.asarray(v) for k, v in cohort.ward.items()})
    arrays.update({"demo__" + k: np.asarray(v) for k, v in cohort.demo.items()})
    arrays.update({"meta__" + k: np.asarray(v) for k, v in cohort.meta.items()
                   if isinstance(v, (np.ndarray, list, int, float, str))})
    np.savez_compressed(path, site=np.asarray(cohort.site), **arrays)


def load_cohort_file(path):
    d = np.load(path, allow_pickle=False)
    pick = lambda pre: {k[len(pre):]: d[k] for k in d.files if k.startswith(pre)}
    meta = {k: (v.item() if v.ndim == 0 else v) for k, v in pick("meta__").items()}
    return Cohort(d["X"], d["sqi"], d["y"], d["onset"], pick("ward__"), pick("demo__"), str(d["site"]), meta)
