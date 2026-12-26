"""What the SI page shows of the real model: the clues it makes for one past patient, and what each of its trees said.

Everything here is read from the model file and from the record up to the chosen hour. Nothing is saved, and patient numbers never leave past_ward.py.
"""
import threading
from collections import OrderedDict

import numpy as np

from . import icu, past_ward

_lock = threading.Lock()
_model = {}                                                 # {model key: its trees as plain lists}
_seen = OrderedDict()                                       # the last few answers, so moving between rooms is instant


def _trees(m):
    """-> [(voter, kind, round, nodes)]. A node is (clue, limit, left, right, value); a leaf has clue None."""
    key = id(m)
    if key not in _model:
        out = []
        for v, voter in enumerate(m["models"]):
            for k, kind in enumerate(voter.models):
                for r, (p,) in enumerate(kind._predictors):
                    out.append((v, k, r, [(None if n["is_leaf"] else int(n["feature_idx"]), float(n["num_threshold"]), int(n["left"]), int(n["right"]), float(n["value"])) for n in p.nodes]))
        _model.clear()
        _model[key] = out
    return _model[key]


def _walk(nodes, x):
    at, path = 0, [0]
    while nodes[at][0] is not None:
        at = nodes[at][2] if x[nodes[at][0]] <= nodes[at][1] else nodes[at][3]
        path.append(at)
    return path


def _patient(bed, hour):
    """-> the model, its trees, this hour's clues with gaps filled, and which of them were really known."""
    bundle, b = icu.load(), next((b for b in past_ward._load() if b["bed"] == bed), None)
    if b is None or bundle is None or not 1 <= hour <= len(b["hours"]) or not b["hours"][hour - 1].get("ai"):
        raise ValueError("Prodrome has no risk for this patient at this hour.")
    m = icu.for_past(bundle)
    if icu.version(m) != 4:
        raise ValueError("This computer has an older SI, so its trees can't be shown.")
    from .phase3 import v4
    chart, age = v4.rows(b["path"])
    x = v4.features({c: s[:hour + 1] for c, s in chart.items()}, age, [hour])      # cut first: nothing later than this hour goes in
    return m, _trees(m), v4.fill(x, m["usual"])[0].astype(float), np.isfinite(x[0]), v4.COLUMNS


def _scale(m, k):
    """How much one tree's number counts in the final risk (log-odds): five voters, and three kinds of tree in each."""
    return m["platt"][0] / (len(m["models"]) * len(m["models"][0].models))


def forest(bed, hour):
    with _lock:
        key = (str(past_ward.data_dir()), id(icu.load()), bed, hour)
        if key in _seen:
            _seen.move_to_end(key)
            return _seen[key]
        m, trees, x, known, names = _patient(bed, hour)
        asked = np.zeros(len(names), int)
        for *_, nodes in trees:
            for n in nodes:
                if n[0] is not None:
                    asked[n[0]] += 1
        push = [nodes[_walk(nodes, x)[-1]][4] * _scale(m, k) for _, k, _, nodes in trees]
        start = m["platt"][1] + sum(float(np.ravel(kind._baseline_prediction)[0]) * _scale(m, k) for v in m["models"] for k, kind in enumerate(v.models))
        s = m["setting"]
        out = {"bed": bed, "hour": hour, "start": start, "push": [round(p, 7) for p in push], "voters": len(m["models"]), "rounds": [len(k._predictors) for k in m["models"][0].models],
               "risk": icu.sigmoid(start + sum(push)), "level": icu.sigmoid(s["threshold"]), "clues": [[c, round(float(v), 3), bool(k), int(a)] for c, v, k, a in zip(names, x, known, asked)],
               "rule": {"hours": s["hours_in_a_row"], "quiet": s["quiet_h"], "worse": float(np.exp(icu.WORSE))},
               "try": {k: r for k, r in past_ward.TRY.items() if k in icu.reads(m)}}
        _seen[key] = out
        while len(_seen) > 12:
            _seen.popitem(last=False)
        return out


def tree(bed, hour, n):
    with _lock:
        m, trees, x, known, names = _patient(bed, hour)
        if not 0 <= n < len(trees):
            raise ValueError("There is no tree with that number.")
        v, k, r, nodes = trees[n]
        return {"n": n, "voter": v, "round": r, "path": _walk(nodes, x),
                "nodes": [{"push": q[4] * _scale(m, k)} if q[0] is None else {"clue": names[q[0]], "limit": round(q[1], 3), "value": round(float(x[q[0]]), 3), "known": bool(known[q[0]]), "left": q[2], "right": q[3]} for q in nodes]}
