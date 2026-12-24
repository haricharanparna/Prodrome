"""Small shapes and the even spreading of points, used by make_hand.py."""
import numpy as np
from scipy.spatial import cKDTree

unit = lambda q: np.asarray(q, float) / np.linalg.norm(q)


def grid_tris(nu, nv, wrap=False):
    i = np.arange(nu * nv).reshape(nu, nv); j = np.vstack([i, i[:1]]) if wrap else i
    a, b, c, d = j[:-1, :-1].ravel(), j[1:, :-1].ravel(), j[1:, 1:].ravel(), j[:-1, 1:].ravel(); return np.vstack([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])


def tube(path, r, sides=10, step=None):
    p = np.asarray(path, float)
    if step: d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; q = np.linspace(0, d[-1], max(3, int(d[-1] / step))); p = np.stack([np.interp(q, d, p[:, k]) for k in range(3)], 1)
    T = np.gradient(p, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True); n = np.cross(T[0], [0, 1, 0] if abs(T[0][1]) < .9 else [1, 0, 0]); rows = []
    a = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    for c, t in zip(p, T):
        n = unit(n - (n @ t) * t); b = np.cross(t, n); rows.append(c + r * (np.cos(a)[:, None] * n + np.sin(a)[:, None] * b))
    v = np.array(rows).transpose(1, 0, 2).reshape(-1, 3); return v, grid_tris(sides, len(p), True)[:, ::-1]


def bend(points, r=.05, n=8, closed=False):
    """A polyline with rounded corners."""
    p = [np.asarray(q, float) for q in points]; m = len(p); out = []
    for i in range(m):
        if not closed and i in (0, m - 1): out.append(p[i]); continue
        a, b, c = p[i - 1], p[i], p[(i + 1) % m]; k = min(r, np.linalg.norm(a - b) / 2, np.linalg.norm(c - b) / 2); s, e = b + unit(a - b) * k, b + unit(c - b) * k
        for t in np.linspace(0, 1, n): out.append((1 - t) ** 2 * s + 2 * t * (1 - t) * b + t * t * e)
    return np.array(out + ([out[0]] if closed else []))


def box(centre, size, axes=np.eye(3), bevel=.15, n=7):
    """A box with softened edges."""
    vs, ts, k = [], [], 0; g = np.linspace(-1, 1, n); A, B = np.meshgrid(g, g, indexing="ij"); e = min(size) * bevel; half = np.array(size) / 2
    for ax in range(3):
        for s in (-1, 1):
            q = np.zeros((n * n, 3)); q[:, ax] = s; q[:, (ax + 1) % 3] = A.ravel(); q[:, (ax + 2) % 3] = B.ravel(); q = q * half; core = np.clip(q, -(half - e), half - e); d = q - core; L = np.linalg.norm(d, axis=1, keepdims=True); q = core + np.where(L > 0, d / np.maximum(L, 1e-9) * np.minimum(L, e), 0)
            t = grid_tris(n, n) + k; ts.append(t if s > 0 else t[:, ::-1]); vs.append(q); k += n * n
    return np.vstack(vs) @ np.array(axes) + np.asarray(centre), np.vstack(ts)


def panel(outline, thick, axis):
    """A flat board with a rounded outline (a closed curve), as front, back and edge."""
    o = np.asarray(outline); c = o.mean(0); k = 14; rings = np.concatenate([c + (o - c) * s for s in np.linspace(.02, 1, k)]); d = np.asarray(axis, float) * thick / 2; m = len(o); t = grid_tris(k, m)
    e = np.vstack([o - d, o + d]); return np.vstack([rings + d, rings - d, e]), np.vstack([t, t[:, ::-1] + len(rings), grid_tris(2, m) + 2 * len(rings)])


def normals(v, t):
    f = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]); n = np.zeros_like(v)
    for k in range(3): np.add.at(n, t[:, k], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def scatter(v, t, n, count, rng, attr=None):
    a = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1); f = rng.choice(len(t), count, p=a / a.sum()); b = rng.random((count, 2)); s = np.sqrt(b[:, :1])
    w = np.hstack([1 - s, s * (1 - b[:, 1:]), s * b[:, 1:]]); N = np.einsum("ij,ijk->ik", w, n[t[f]]); P = np.einsum("ij,ijk->ik", w, v[t[f]]); N /= np.linalg.norm(N, axis=1, keepdims=True); return (P, N) if attr is None else (P, N, np.einsum("ij,ij->i", w, attr[t[f]]))


def choose(P, r, rng, rounds=9):
    """Even spacing: keep a point only if it is the first in line within its own radius. Repeated until the gaps are full."""
    order = rng.random(len(P)); alive = np.ones(len(P), bool); taken = np.zeros(len(P), bool); edges = np.geomspace(r.min() * .999, r.max() * 1.001, 2 + int(np.log(r.max() / r.min()) / .12))
    for a, b in zip(edges[:-1], edges[1:]):                                                    # one density class at a time, finest first
        cls = np.flatnonzero((r >= a) & (r < b))
        if not len(cls): continue
        if taken.any(): d, _ = cKDTree(P[taken]).query(P[cls], distance_upper_bound=b); cls = cls[d > r[cls]]
        for _ in range(rounds):
            if not len(cls): break
            R_ = np.median(r[cls]); pr = cKDTree(P[cls]).query_pairs(R_, output_type="ndarray"); o = order[cls]; lose = np.zeros(len(cls), bool); w = o[pr[:, 0]] < o[pr[:, 1]]; lose[pr[w, 1]] = True; lose[pr[~w, 0]] = True; new = cls[~lose]; taken[new] = True; d, _ = cKDTree(P[new]).query(P[cls], distance_upper_bound=R_); cls = cls[d > R_]
    return taken
