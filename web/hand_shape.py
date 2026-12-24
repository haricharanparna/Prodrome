"""The hand for the home page: taken from Blender's Human Base Meshes (CC0), laid palm down, fingers relaxed, skin creases added.

Run with a Python that has Blender's `bpy` package. World axes, in metres: +x towards the fingertips, +y up, +z towards the viewer.
"""
import os

import bpy
import numpy as np
import scipy.sparse as sp
from scipy.spatial import ConvexHull, cKDTree

SRC = os.environ.get("HUMAN_BASE_MESHES", "C:/Users/reach/prodrome-local/blender-hand/human-base-meshes-bundle-v1.4.1/human_base_meshes_bundle.blend")
unit = lambda a: np.asarray(a, float) / np.linalg.norm(a)
step = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))

# seen from above, in millimetres: knuckle, middle joint, end joint and tip of each finger (x, z), before the fingers are moved
JOINTS = {"index": [(-12, 23), (32, 41), (53, 49), (68, 52)], "middle": [(-7, 2), (43, 12), (72, 20), (88, 20)], "ring": [(-10, -22), (40, -18), (65, -12), (81, -11)],
          "little": [(-17, -40), (25, -49), (45, -52), (60, -53)], "thumb": [(-75, 30), (-57, 45), (-30, 67), (-17, 78)]}
SIDE = {"index": -5, "middle": -1.5, "ring": 1.5, "little": 7, "thumb": -7}                    # degrees each finger is turned towards the others
REST = {"index": .0035, "middle": .0005, "ring": .0005, "little": .0005, "thumb": .0}          # height of the lowest skin: the index finger lies on its sensor


def turn(axis, a):
    k = unit(axis); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def normals(v, q):
    f = np.cross(v[q[:, 2]] - v[q[:, 0]], v[q[:, 3]] - v[q[:, 1]]); n = np.zeros_like(v)
    for k in range(4):
        for c in range(3): n[:, c] += np.bincount(q[:, k], f[:, c], len(v))
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-15)


def smoother(n, q):
    e = np.vstack([q[:, [0, 1]], q[:, [1, 2]], q[:, [2, 3]], q[:, [3, 0]]]); e = np.vstack([e, e[:, ::-1]]); a = sp.csr_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), (n, n)); a.data[:] = 1
    return sp.diags(1 / np.maximum(np.asarray(a.sum(1)).ravel(), 1)) @ a


def mesh_of(o, modifier=None):
    bpy.context.view_layer.update(); me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); v = np.empty(len(me.vertices) * 3, "f4"); me.vertices.foreach_get("co", v); q = np.empty(len(me.loops), "i4"); me.loops.foreach_get("vertex_index", q)
    return v.reshape(-1, 3).astype(float), q.reshape(-1, 4)


def take():
    """The sculpted left hand and forearm of the realistic female body, at its finest level."""
    bpy.ops.wm.open_mainfile(filepath=SRC, use_scripts=False, load_ui=False); o = bpy.data.objects["GEO-body_female_realistic"]
    for m in list(o.modifiers):
        if m.type == "MULTIRES": m.levels = m.render_levels = 3; m.show_viewport = True
        else: o.modifiers.remove(m)
    o.hide_viewport = False
    if o.name not in bpy.context.scene.collection.all_objects: bpy.context.scene.collection.objects.link(o)
    v, q = mesh_of(o); keep = (v[:, 0] > .20) & (v[:, 2] > .6) & (v[:, 2] < 1.02); q = q[keep[q].all(1)]; u, i = np.unique(q, return_inverse=True); return v[u], i.reshape(-1, 4)


def lay(v):
    """Palm down on a flat surface, touching it where a stiff hand of this shape would."""
    h = v[v[:, 2] < .86]; c = h.mean(0); hull = ConvexHull(h); best = None
    for eq, s in zip(hull.equations, hull.simplices):
        n, T = eq[:3], h[s]
        if -n @ unit([.885, -.04, .464]) < .6: continue
        area = np.linalg.norm(np.cross(T[1] - T[0], T[2] - T[0])); p = c - (c - T[0]) @ n * n; a = np.linalg.lstsq(np.vstack([T.T, [1, 1, 1]]), np.r_[p, 1], rcond=None)[0]
        if a.min() > -.1 and (best is None or area > best[0]): best = (area, -n)
    up = best[1]; f = v[v[:, 2].argmin()] - np.array([.345, -.04, .86]); f = unit(f - f @ up * up); p = (v - c) @ np.array([f, up, np.cross(f, up)]).T; p[:, 1] -= p[v[:, 2] < .86, 1].min(); return p


def along(v, line):
    """For each place: which part of a bent line is nearest, how far along the line it is, and how far away."""
    best = np.full(len(v), 1e9); s = np.zeros(len(v)); at = 0
    for i, (a, b) in enumerate(zip(line[:-1], line[1:])):
        L = np.linalg.norm(b - a); t = (v - a) @ (b - a) / L; tc = np.clip(t, 0 if i else -9, L if i < len(line) - 2 else 9); d = np.linalg.norm(v - a - np.outer(tc / L, b - a), axis=1); m = d < best; best[m] = d[m]; s[m] = at + tc[m]; at += L
    return s, best


def relax(v, q):
    """Bends each finger at its joints until its tip touches, and brings the fingers a little together."""
    flat = cKDTree(v[:, [0, 2]]); bones = {}
    for f, j in JOINTS.items():
        p = []
        for x, z in j: i = flat.query([x / 1000, z / 1000], k=60)[1]; y = v[i, 1]; p.append([x / 1000, (y.max() + y.min()) / 2 if f != "thumb" else y.mean(), z / 1000])
        bones[f] = np.array(p)
    names = list(bones); S = np.array([along(v, bones[f]) for f in names]); own = S[:, 1].argmin(0); move = np.zeros_like(v); wrist = v[:, 0] < -.075
    for k, f in enumerate(names):
        B = bones[f]; mine = (own == k); s = S[k, 0]; stops = np.r_[0, np.cumsum(np.linalg.norm(np.diff(B, axis=0), axis=1))]; idx = np.flatnonzero(mine & (s > -.004) & ~(wrist & (f != "thumb")))

        def pose(curl):
            p = v[idx].copy(); b = B.copy(); si = s[idx]
            for j, share in ((0, .35), (1, .42), (2, .23)):
                d = unit((b[j + 1] - b[j]) * [1, 0, 1]); ax = np.cross(d, [0, 1, 0]); w = step((si - stops[j] + .007) / .014); jobs = [(ax, -curl * share)]
                if j == 0: jobs.append(([0, 1, 0], np.radians(-SIDE[f] if f == "thumb" else -SIDE[f])))
                for axis, a in jobs:
                    o = b[j].copy(); R = turn(axis, a); p += w[:, None] * ((p - o) @ R.T + o - p); b[j + 1:] = (b[j + 1:] - o) @ R.T + o
            return p, b
        lo, hi = np.radians(-25), np.radians(75); end = s[idx] > stops[2]
        for _ in range(26):
            mid = (lo + hi) / 2
            if pose(mid)[0][end, 1].min() > REST[f]: lo = mid
            else: hi = mid
        if f == "thumb": mid = 0.
        p, b = pose(mid); move[idx] = p - v[idx]; bones[f] = b; print(f, "curl %.0f" % np.degrees(mid), b.round(3).tolist())
    A = smoother(len(v), q); near = np.clip(1 - np.abs(np.array([S[k, 0][i] for i, k in enumerate(own)]) - .012) / .022, 0, 1)[:, None]
    for _ in range(40): move += near * (A @ move - move)
    return v + move, bones


def finer(v, q, levels):
    me = bpy.data.meshes.new("h"); me.from_pydata(v.tolist(), [], q.tolist()); o = bpy.data.objects.new("h", me); bpy.context.scene.collection.objects.link(o); m = o.modifiers.new("s", "SUBSURF"); m.levels = levels; out = mesh_of(o); bpy.data.objects.remove(o); return out


def skin(v, q, bones, rng):
    """Stronger tendons, folds over the finger joints, and the fine net of lines on the back of a hand."""
    n = normals(v, q); d = np.zeros(len(v)); near = np.array([along(v, b) for b in bones.values()]); own = near[:, 1].argmin(0)
    for k, (f, b) in enumerate(bones.items()):
        s = near[k, 0]; stops = np.r_[0, np.cumsum(np.linalg.norm(np.diff(b, axis=0), axis=1))]
        for j, folds, deep in ((1, (-4.3, -2.9, -1.7, -.6, .6, 1.9, 3.1), .30), (2, (-1.9, -.8, .3, 1.5), .22)):
            ax = unit(b[j + 1] - b[j - 1]); lat = unit(np.cross(ax, [0, 1, 0])); top = unit(np.cross(lat, ax)); r = v - b[j]; side = r @ lat; up = n @ top; m = (own == k) & (np.abs(s - stops[j]) < .009) & (up > -.1)
            sm = (s[m] - stops[j]) * 1000; t = side[m] / .0075
            for c in folds:
                a = deep * rng.uniform(.6, 1.1) * np.exp(-(c / 4.2) ** 2); wave = .22 * np.sin(t * rng.uniform(3, 5) + rng.uniform(0, 6)) + .10 * np.sin(t * 11 + rng.uniform(0, 6)); bow = np.sign(c) * -.55 * t ** 2 * min(1, abs(c) / 2)
                d[m] -= a / 1000 * np.exp(-((sm - c - wave - bow) / .27) ** 2) * step((up[m] + .1) / .5) * np.exp(-(np.abs(t) / rng.uniform(.95, 1.3)) ** 4)
            d[m] += .00012 * np.exp(-(sm / 4) ** 2) * step(up[m])
    calm = np.ones(len(v))
    for k, b in enumerate(bones.values()): s = near[k, 0]; end = np.linalg.norm(np.diff(b, axis=0), axis=1)[:2].sum(); calm[own == k] = 1 - step((s[own == k] - end - .002) / .003)              # none on the nails
    # the fine net: borders between small cells about 1.3 mm across, stretched along the hand
    m = np.flatnonzero((n[:, 1] > -.2) & (v[:, 0] > -.17)); stretch = np.array([.72, 1, 1.15]); pick = rng.choice(m, int(len(m) * .05)); seeds = v[pick] * stretch; keep = np.ones(len(seeds), bool); t = cKDTree(seeds); pr = t.query_pairs(.00062, output_type="ndarray"); keep[pr[:, 1]] = False; seeds = seeds[keep]
    dd, _ = cKDTree(seeds).query(v[m] * stretch, k=2); d[m] -= .000016 * calm[m] * np.exp(-((dd[:, 1] - dd[:, 0]) / .00022) ** 2)
    return v + n * d[:, None]


def hand():
    rng = np.random.default_rng(4); v, q = take(); v = lay(v); v, bones = relax(v, q); A = smoother(len(v), q); s = v
    for _ in range(60): s = A @ s
    back = step((normals(v, q)[:, 1] - .2) / .5) * step((.02 - v[:, 0]) / .03); v = v + .55 * back[:, None] * (v - s); v, q = finer(v, q, 2); nails = None
    return skin(v, q, bones, rng), q, bones


if __name__ == "__main__":
    v, q, b = hand(); np.savez("C:/Users/reach/prodrome-local/patient-work/hand_s.npz", v=v, q=q, **{"b_" + k: x for k, x in b.items()}); print(len(v), v.min(0), v.max(0))
