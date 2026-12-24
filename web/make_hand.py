"""Builds the home page's second scene: one hand on a bedsheet, and the sensors beside it, saved as points with light and shadow in them.

Run with a Python that has `bpy` and `scipy`:  python web/make_hand.py
The hand is from Blender's Human Base Meshes (CC0). Everything else is made here. World axes, in metres: +x fingertips, +y up, +z viewer.
"""
import json
import os
import pickle
import sys

import bpy
import numpy as np
from scipy.interpolate import PchipInterpolator, RegularGridInterpolator
from scipy.ndimage import gaussian_filter, gaussian_filter1d, grey_erosion
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hand_shape as hs
from shapes import bend, box, choose, grid_tris, normals, panel, scatter, tube, unit

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "public"); rng = np.random.default_rng(1103)
PART = {"hand": 0, "cable": 1, "strap": 1, "finger": 2, "chest": 3, "motion": 4, "camera": 5, "sheet": 6}
X0, X1, Z0, Z1, D = -.34, .56, -.42, .36, .0015
LO, HI = np.array([-.4, -.1, -.5]), np.array([.6, .3, .5])
step = hs.step

# soft folds in the sheet: start, bend and end (x, z), height and half width in millimetres
FOLDS = [((-.30, -.17), (-.10, -.15), (.13, -.19), 9, 9), ((-.05, -.30), (.10, -.21), (.34, -.23), 11, 11), ((.02, -.115), (.12, -.10), (.22, -.15), 6, 6.5), ((.10, -.03), (.17, -.075), (.36, -.115), 6, 7),
         ((-.33, .165), (-.12, .125), (.06, .17), 9, 9), ((-.02, .115), (.10, .125), (.27, .19), 8, 8), ((-.16, .24), (.05, .20), (.33, .27), 12, 12), ((.36, -.08), (.42, .04), (.40, .20), 9, 10), ((.16, .12), (.26, .115), (.40, .13), 5, 7),
         ((-.33, -.10), (-.20, -.085), (-.09, -.10), 6, 7), ((-.32, .09), (-.20, .085), (-.13, .115), 6, 6), ((.20, -.33), (.33, -.30), (.52, -.20), 12, 13), ((.40, -.05), (.47, -.02), (.55, -.05), 8, 9), ((.28, .32), (.40, .27), (.54, .22), 11, 12), ((-.32, -.30), (-.15, -.26), (.0, -.34), 11, 12),
         ((.07, -.13), (.17, -.165), (.30, -.155), 4, 6), ((.095, .02), (.125, .03), (.15, .10), 2.5, 5), ((-.10, .10), (-.03, .15), (.10, .165), 4, 6), ((.21, .085), (.28, .095), (.33, .15), 4, 6), ((-.06, -.115), (.02, -.15), (.10, -.24), 5, 7), ((.21, -.03), (.27, -.05), (.36, -.03), 4, 6), ((.30, .06), (.36, .05), (.50, .10), 5, 7)]


def sheet(under):
    x, z = np.arange(X0, X1, D), np.arange(Z0, Z1, D); X, Z = np.meshgrid(x, z, indexing="ij"); g = lambda s, a: (lambda q: q / q.std() * a)(gaussian_filter(rng.normal(size=X.shape), s))
    wx, wz = X + g(40, .006), Z + g(40, .006); h = g(30, .0011); P = np.stack([wx.ravel(), wz.ravel()], 1)
    for a, b, c, up, wide in FOLDS:
        t = np.linspace(0, 1, 160)[:, None]; a, b, c = map(np.array, (a, b, c)); q = (1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c; d, i = cKDTree(q).query(P, distance_upper_bound=.09); ok = np.isfinite(d); i = np.where(ok, i, 0); tan = np.gradient(q, axis=0)[i]; side = np.sign(tan[:, 0] * (P[:, 1] - q[i, 1]) - tan[:, 1] * (P[:, 0] - q[i, 0]))
        s = i / 159; w = wide / 1000 * (.75 + .5 * np.sin(np.pi * s)) * np.where(side > 0, .62, 1.35); amp = up / 1000 * np.sin(np.pi * s) ** 1.3; r = np.where(ok, d, 9) / w; h += (amp * (1 / np.cosh(np.minimum(r, 20)) ** 1.5 - .16 * np.exp(-((r - 2.1) / .9) ** 2))).reshape(X.shape)
    # flat where something rests on it, pressed down under the hand, a little higher right beside it
    base = np.zeros_like(h); near = np.zeros_like(h)
    for cx, cz, r in ((.177, .058, .030), (.181, .003, .028), (.262, .030, .040), (.088, .052, .022)): near = np.maximum(near, 1 - step((np.hypot(X - cx, Z - cz) - r * .75) / (r * .9)))
    touch = gaussian_filter((under < .012).astype(float), 5); h = h * (1 - near) * (1 - .8 * np.clip(touch * 1.5, 0, 1)); h = h - h.mean() * 0 + .0012 * np.clip(gaussian_filter(touch, 9) - touch, 0, 1) * 3
    low = grey_erosion(np.where(np.isfinite(under), under, 9.), 3) - .0004; h = np.minimum(h, low); s = gaussian_filter(h, 1.2); return x, z, np.minimum(s, low + .0003)


def build():
    v, q, bones = hs.hand(); keep = v[:, 0] > -.235; q = q[keep[q].all(1)]; u, i = np.unique(q, return_inverse=True); v, q = v[u], i.reshape(-1, 4); ht = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]); n = normals(v, ht); print("hand", len(v), flush=True)
    ix, iz = np.round((v[:, 0] - X0) / D).astype(int), np.round((v[:, 2] - Z0) / D).astype(int); shape = (len(np.arange(X0, X1, D)), len(np.arange(Z0, Z1, D))); under = np.full(shape, np.inf); np.minimum.at(under, (ix, iz), v[:, 1])
    # sensor under the index fingertip: its top face touches the skin
    b = bones["index"]; fd = unit((b[3] - b[2]) * [1, 0, 1]); tip = v[np.argmax(v @ fd - 9 * (np.linalg.norm(v - b[3], axis=1) > .02))]; pad = np.array([tip[0], 0, tip[2]]) - fd * .0105; near = np.linalg.norm((v - pad)[:, [0, 2]], axis=1) < .006; top = v[near, 1].min(); F = np.array([fd, [0, 1, 0], np.cross(fd, [0, 1, 0])]); mid = pad + fd * .0045; mid[1] = top - .0011
    x, z, h = sheet(under); at = RegularGridInterpolator((x, z), h, bounds_error=False, fill_value=0.); lay = lambda a, c, e=0.: np.array([a, float(at((a, c))) + e, c])
    parts = [dict(name="hand", v=v, t=ht, level=.82, dens=None, solid=None)]
    X, Z = np.meshgrid(x, z, indexing="ij"); sv = np.stack([X, h, Z], -1).reshape(-1, 3); st = grid_tris(*X.shape); st = st if normals(sv, st)[:, 1].mean() > 0 else st[:, ::-1]; parts.append(dict(name="sheet", v=sv, t=st, level=.62))
    add = lambda name, vt, level, small=1.: parts.append(dict(name=name, v=vt[0], t=vt[1] if signed(*vt) else vt[1][:, ::-1], level=level, small=small))
    signed = lambda v_, t_: np.einsum("ij,ij->", v_[t_[:, 0]] - v_.mean(0), np.cross(v_[t_[:, 1]] - v_.mean(0), v_[t_[:, 2]] - v_.mean(0))) > 0
    mm = lambda *a: tuple(k / 1000 for k in a)

    def board(name, c, F, w, d, holes, pins, chips, plugs, thick=1.6):
        """A circuit board at true size. c: middle of its top face. Places are in millimetres from the middle: along, across."""
        put = lambda a, y, e: c + F[0] * a / 1000 + F[1] * y / 1000 + F[2] * e / 1000
        edge = [put(a, -thick / 2, e) for a, e in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2))]; add(name, panel(bend(edge, .0022, 8, True), thick / 1000, F[1]), .34)
        ring = lambda a, e, r, wide: (np.array([put(a + (r + wide * k) * np.cos(o), .06 + .10 * np.sin(np.pi * k), e + (r + wide * k) * np.sin(o)) for o in np.linspace(0, 2 * np.pi, 28) for k in np.linspace(0, 1, 5)]), grid_tris(28, 5))
        disc = lambda a, e, r: (np.array([put(a + r * k * np.cos(o), .05, e + r * k * np.sin(o)) for o in np.linspace(0, 2 * np.pi, 28) for k in np.linspace(.02, 1, 5)]), grid_tris(28, 5))
        for a, e, r in holes: add(name, ring(a, e, r, .7), 1.0); add(name, disc(a, e, r), .02)
        for a, e in pins: add(name, ring(a, e, .5, .42), 1.0); add(name, disc(a, e, .5), .02)
        for a, e, sa, se, hi, lev in chips: add(name, box(put(a, hi / 2, e), mm(sa, hi, se), F, .12), lev)
        for a, e, turn_, y in plugs:                                                             # four-pin plugs: 6 by 4.25 by 2.9 mm, open at the outer end
            G = np.array([F[0] * turn_, F[1], F[2] * turn_]); q_ = put(a, y, e); add(name, box(q_, mm(4.25, 2.9, 6.0), G, .10), .85); add(name, box(q_ + G[0] * .00200, mm(.4, 1.9, 4.6), G, .05), .06)
            for k in range(4): add(name, box(q_ + G[0] * .0022 + G[2] * (k - 1.5) / 1000, mm(.7, .35, .35), G, .1), 1.0); add(name, box(q_ - G[0] * .0026 + G[2] * (k - 1.5) / 1000 - G[1] * .0012, mm(1.3, .25, .4), G, .1), 1.0)

    def lies(c, along_, e): a = unit(along_); p = [lay(c[0] + a[0] * k, c[1] + a[2] * k)[1] for k in (-.01, 0, .01)]; F_ = np.array([a, [0, 1, 0], np.cross(a, [0, 1, 0])]); return np.array([c[0], max(p) + e, c[1]]), F_

    # the pulse board: chip against the skin, plugs underneath (25.4 by 12.7 mm)
    board("finger", mid + [0, .0008, 0], F, 25.4, 12.7, [(11.0, 4.7, .8), (11.0, -4.7, .8)], [], [(8.1, 0, 2.2, 1.2, .7, .9), (8.2, 3.0, 1.0, .5, .5, 1.), (8.2, -3.0, 1.0, .5, .5, 1.)], [])
    glow = pad.copy(); glow[1] = top
    o = np.linspace(0, 2 * np.pi, 72); sec = v[np.abs((v - (pad - fd * .0045)) @ fd) < .0006]; sec = sec[np.linalg.norm(sec - (pad - fd * .0045), axis=1) < .02]; rel = (sec - pad) @ F.T; cy, cz = rel[:, 1].min() / 2 + rel[:, 1].max() / 2, rel[:, 2].mean(); ry, rz = np.ptp(rel[:, 1]) / 2 + .0003, max(np.ptp(rel[:, 2]) / 2 + .0003, .0068); cz = min(max(cz, -.0004), .0004); low = cy - (top - .0022 - pad[1])        # a soft strap that holds the finger on the board
    strap = lambda a: np.array([[p @ np.array([1, 0, 0]), 0, 0] for p in F]); prof = [(-.0042, .0), (-.0040, .0007), (.0040, .0007), (.0042, .0)]
    sv_ = np.array([pad + F[0] * (-.0045 + e) + F[1] * (cy + ((ry + r) * np.sin(a) if np.sin(a) > 0 else -(low + r) * abs(np.sin(a)) ** .35)) + F[2] * (cz + (rz + r) * np.sign(np.cos(a)) * abs(np.cos(a)) ** (.8 if np.sin(a) > 0 else .35)) for a in o for e in np.linspace(-.0042, .0042, 15) for r in [.0007 * (1 - abs(e / .0042) ** 8)]]); add("strap", (sv_, grid_tris(72, 15)), .55)

    c1, F1 = lies((.177, .058), (.97, 0, -.24), .0047)                                           # skin temperature: TMP117, 25.4 by 25.4 mm
    board("chest", c1, F1, 25.4, 25.4, [(a, e, 1.65) for a in (-10.2, 10.2) for e in (-10.2, 10.2)], [(-6.35 + 2.54 * k, 11.2) for k in range(6)], [(0, -1.5, 2.0, 2.0, .8, .9), (4.4, -4.5, 1.6, .8, .5, .8), (-4.4, -4.5, 1.6, .8, .5, .8), (3.6, 5.0, 1.6, .8, .5, .8), (-3.6, 5.0, 1.6, .8, .5, .6)], [(-10.6, 0, -1, 1.5), (10.6, 0, 1, 1.5)])
    c2, F2 = lies((.181, .003), (.95, 0, .30), .0047)                                            # movement: LIS3DH, 20.6 by 20.3 mm
    board("motion", c2, F2, 20.6, 20.3, [(-7.7, -7.6, 1.25), (7.7, -7.6, 1.25)], [(-8.9 + 2.54 * k, 8.8) for k in range(8)], [(0, 0, 3.0, 3.0, 1.0, .75), (3.6, 3.6, 1.6, .8, .5, .8), (-3.6, 3.6, 1.6, .8, .5, .8), (0, -5.0, 2.9, 1.6, 1.0, .5)], [(-8.2, 0, -1, 1.5), (8.2, 0, 1, 1.5)])

    # the camera, lying on its back and tipped towards the viewer: a 38 mm board, a metal ring and a screw-in lens
    cc, F3 = lies((.262, .030), (.96, 0, -.28), .006); tilt = hs.turn(F3[0], np.radians(24)); F3 = F3 @ tilt.T; cc = cc + F3[1] * .003 + [0, .0055, 0]
    board("camera", cc, F3, 38, 38, [(a, e, 1.25) for a in (-15, 15) for e in (-15, 15)], [], [(0, 16.4, 17, 4.6, 2.2, .5)], [])
    an = np.linspace(0, 2 * np.pi, 120)

    def turned(name, prof_, level, teeth=0, deep=0.):
        p = np.array(prof_, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; k = np.unique(np.r_[s, np.linspace(0, s[-1], int(s[-1] / .55))]); p = np.stack([np.interp(k, s, p[:, 0]), np.interp(k, s, p[:, 1])], 1); A = np.linspace(0, 2 * np.pi, max(120, teeth * 6))
        add(name, (np.array([cc + F3[1] * y / 1000 + (r - (deep if teeth and np.sin(a * teeth) < 0 and y0 else 0)) / 1000 * (np.cos(a) * F3[0] + np.sin(a) * F3[2]) for a in A for (r, y), y0 in zip(p, (p[:, 0] > p[:, 0].max() - .05))]), grid_tris(len(A), len(p))), level)
    turned("camera", [(17.2, 0), (17.4, .4), (17.4, 5.0), (17.0, 5.5), (15.6, 5.6)], 1.0); turned("camera", [(15.6, 4.8), (16.0, 5.6), (16.0, 10.6), (15.6, 11), (14.6, 11)], .80, 64, .45); turned("camera", [(14.4, 10.5), (14.4, 19), (14.0, 19.4)], .55)
    turned("camera", [(14.0, 19.0), (15.0, 19.4), (15.0, 25.2), (14.6, 25.7), (13.4, 25.7)], .75, 72, .5); turned("camera", [(13.4, 25.7), (13.0, 24.9), (11.2, 23.2), (10.6, 23.0)], .30); turned("camera", [(10.6, 23.0), (10.3, 23.6), (9.8, 23.6), (9.6, 23.0)], 1.0)
    glass = np.array([cc + F3[1] * (21.6 + 1.9 * (1 - k * k)) / 1000 + 9.7 * k / 1000 * (np.cos(a) * F3[0] + np.sin(a) * F3[2]) for a in an for k in np.linspace(.01, 1, 16)]); add("camera", (glass, grid_tris(120, 16)), .10)

    def cable(points, r=.0007, level=.75, sides=8):
        p = np.array(points, float); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]; s = np.linspace(0, d[-1], int(d[-1] / .0008)); p = np.stack([gaussian_filter1d(PchipInterpolator(d, p[:, k])(s), 6, mode="nearest") for k in range(3)], 1); far = np.linspace(0, d[-1], len(p)) > .0045; p[far, 1] = np.maximum(p[far, 1], gaussian_filter1d(at(p[:, [0, 2]]), 5)[far] + r + .0003); add("cable", tube(p, r, sides), level)

    def wires(start, out, side, path):
        for k in range(4):                                                                       # four thin wires, side by side, then loosely together
            e = (k - 1.5) / 1000; pts = [start - out * .0035 + side * e, start + out * .004 + side * e]
            for j, (a, c) in enumerate(path): m = e * (.95 if j < 1 else .8); a_, c_ = a + side[0] * m, c + side[2] * m; pts.append(lay(a_, c_, .0011 + .0006 * np.sin(j * 1.7 + k * .5) ** 2))
            cable(pts)
    wires(mid + F[0] * .0125 - F[1] * .0012, F[0], F[2], [(mid[0] + .030, mid[2] + .010), (mid[0] + .045, mid[2] + .038), (mid[0] + .040, mid[2] + .085), (mid[0] + .075, mid[2] + .150), (mid[0] + .13, mid[2] + .27)])
    wires(c1 + F1[0] * .0128 + F1[1] * .0015, F1[0], F1[2], [(c1[0] + .027, c1[2] + .012), (c1[0] + .036, c1[2] + .045), (c1[0] + .050, c1[2] + .10), (c1[0] + .09, c1[2] + .25)])
    wires(c2 + F2[0] * .0104 + F2[1] * .0015, F2[0], F2[2], [(c2[0] + .024, c2[2] - .004), (c2[0] + .034, c2[2] - .04), (c2[0] + .055, c2[2] - .10), (c2[0] + .10, c2[2] - .30)])
    # the camera's flat ribbon
    e0 = cc + F3[2] * .0185 + F3[1] * .001; path = np.array([e0, e0 + F3[2] * .012 - [0, .002, 0], lay(e0[0] + .010, e0[2] + .030, .0012), lay(e0[0] + .035, e0[2] + .085, .0012), lay(e0[0] + .085, e0[2] + .17, .0012), lay(e0[0] + .12, e0[2] + .26, .0012)]); d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]; s = np.linspace(0, d[-1], 160); p = np.stack([gaussian_filter1d(PchipInterpolator(d, path[:, k])(s), 4, mode="nearest") for k in range(3)], 1); T = np.gradient(p, axis=0); W = np.cross([0, 1, 0], T); W /= np.linalg.norm(W, axis=1, keepdims=True)
    rib = (p[:, None] + W[:, None] * np.linspace(-.008, .008, 40)[None, :, None]); rib[..., 1] = np.maximum(rib[..., 1], at(rib[..., [0, 2]].reshape(-1, 2)).reshape(rib.shape[:2]) + .0006); rv = rib.reshape(-1, 3); rt = grid_tris(160, 40); rt = rt if normals(rv, rt)[:, 1].mean() > 0 else rt[:, ::-1]; parts.append(dict(name="cable", v=rv, t=rt, level=.66, small=1.))

    # how far along the way from wrist to fingertip each place is, and how close to the index finger's own path
    line = np.vstack([[-.17, .03, .0], [-.09, .035, .006], b]); f, away = hs.along(v, line); f = np.clip(f / f.max(), 0, 1); parts[0]["flow"] = f; parts[0]["vein"] = np.maximum(np.exp(-(away / .017) ** 2), .16)
    parts[0]["nail"] = nails(parts[0], bones)
    spots = {"wrist": lay(-.08, .0, .045), "finger": tip * [1, 0, 1] + [0, b[3][1], 0], "tip": glow, "chest": c1 + [0, .002, 0], "motion": c2 + [0, .002, 0], "camera": cc + F3[1] * .0235}
    return parts, {k: np.asarray(p).round(5).tolist() for k, p in spots.items()}


def bake(parts, samples):
    """Light, bounce and shadow at every corner, worked out by Blender's path tracer: one strong lamp behind the hand, almost nothing else."""
    bpy.ops.wm.read_factory_settings(use_empty=True); S = bpy.context.scene; V = np.vstack([p["v"] for p in parts]); k = np.r_[0, np.cumsum([len(p["v"]) for p in parts])]; T = np.vstack([p["t"] + a for p, a in zip(parts, k)])
    me = bpy.data.meshes.new("all"); me.vertices.add(len(V)); me.vertices.foreach_set("co", V.astype("f4").ravel()); me.loops.add(T.size); me.loops.foreach_set("vertex_index", T.astype("i4").ravel()); me.polygons.add(len(T)); me.polygons.foreach_set("loop_start", np.arange(0, T.size, 3, dtype="i4")); me.update(calc_edges=True); me.shade_smooth()
    o = bpy.data.objects.new("all", me); S.collection.objects.link(o); c = me.color_attributes.new("light", "FLOAT_COLOR", "POINT"); me.color_attributes.active_color = c; m = bpy.data.materials.new("m"); m.use_nodes = True; bs = m.node_tree.nodes.get("Principled BSDF"); bs.inputs["Base Color"].default_value = (.55, .55, .55, 1); bs.inputs["Roughness"].default_value = 1; bs.inputs["Specular IOR Level"].default_value = 0; me.materials.append(m)

    def lamp(where, to, size, watts):
        import mathutils; l = bpy.data.lights.new("l", "AREA"); l.size = size; l.energy = watts; q = bpy.data.objects.new("l", l); q.location = where; q.rotation_euler = (mathutils.Vector(where) - mathutils.Vector(to)).to_track_quat("Z", "Y").to_euler(); S.collection.objects.link(q)
    lamp((-.10, .50, -1.0), (.05, 0, 0), .22, 26); lamp((.55, .8, .9), (.05, 0, 0), .9, 4.2)
    S.render.engine = "CYCLES"; S.cycles.device = "CPU"; S.cycles.samples = samples; S.cycles.max_bounces = 3; S.render.threads_mode = "FIXED"; S.render.threads = max(2, (os.cpu_count() or 4) - 2); S.render.bake.target = "VERTEX_COLORS"; S.render.bake.use_pass_color = False; o.select_set(True); bpy.context.view_layer.objects.active = o
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"}, target="VERTEX_COLORS"); a = np.empty(len(V) * 4, "f4"); me.color_attributes["light"].data.foreach_get("color", a); a = a.reshape(-1, 4)[:, 0]
    for p, s, e in zip(parts, k[:-1], k[1:]): p["light"] = a[s:e] if p["name"] != "sheet" else gaussian_filter(a[s:e].reshape(len(np.arange(X0, X1, D)), -1), 1.4).ravel(); print(p["name"], "%.2f %.2f" % (np.median(a[s:e]), np.quantile(a[s:e], .98)), end=" | ")
    print()


def nails(p, bones):
    """Where the fingernails are: the smooth plate on top of each fingertip, a little paler than the skin around it."""
    v = p["v"]; n = normals(v, p["t"]); near = np.array([hs.along(v, b) for b in bones.values()]); own = near[:, 1].argmin(0); m = np.zeros(len(v))
    for k, (f, b) in enumerate(bones.items()):
        fd = unit(b[3] - b[2]); lat = unit(np.cross(fd, [0, 1, 0])); top = unit(np.cross(lat, fd))
        if f == "thumb": top = unit(top + .55 * lat * (1 if lat[2] > 0 else -1)); lat = unit(np.cross(fd, top))
        i = np.flatnonzero((own == k) & (np.linalg.norm(v - b[3], axis=1) < .03)); tip = ((v[i] - b[3]) @ fd).max(); a = tip - (v[i] - b[3]) @ fd; surf = v[i][(a > .004) & (a < .007)]; mid = ((surf - b[3]) @ lat).mean(); half = np.ptp((surf - b[3]) @ lat) / 2; e = ((v[i] - b[3]) @ lat - mid) / half; up = n[i] @ top
        long_ = .0135 if f == "thumb" else .0112 if f != "little" else .0092; back = a - long_ + .0022 * e ** 2 * 2; m[i] = np.maximum(m[i], step((up - .30) / .18) * step((a - .0006) / .0006) * step(-back / .0005) * step((.86 - np.abs(e)) / .05))
    return m


def save(parts, spots):
    for p in parts:
        if "nail" in p: p["level"] = .82 * (1 + .55 * p["nail"] - .45 * np.clip(4 * p["nail"] * (1 - p["nail"]), 0, 1))
    cand = []; weigh = []
    for p in parts:
        v, t = p["v"], p["t"]; n = normals(v, t); tri = np.linalg.norm(np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]]), axis=1) / 2; mid = v[t].mean(1)
        dens = {"hand": 1., "sheet": .05, "cable": .5}.get(p["name"], 2.2); w = np.full(len(t), dens)
        if p["name"] == "hand": w = w * (1 + 5.0 * np.exp(-((mid - spots["finger"]) ** 2).sum(1) / .030 ** 2)) * (1 - .9 * step((-.105 - mid[:, 0]) / .06)) * (1 - .85 * step((-n[t].mean(1)[:, 1] - .1) / .4))              # finest where the view comes closest; few where nobody sees
        if p["name"] == "sheet": w = w * (1 + 5 * np.exp(-((mid - spots["finger"]) ** 2).sum(1) / .05 ** 2)) * np.exp(-(np.hypot((mid[:, 0] - .10) / .30, mid[:, 2] / .22) ** 4))
        weigh.append((p, v, t, n, tri, w))
    total = {h: sum((tri * w).sum() for p, _, _, _, tri, w in weigh if (p["name"] == "hand") == h) for h in (True, False)}
    for p, v, t, n, tri, w in weigh:
        is_hand = p["name"] == "hand"; k = int((tri * w).sum() / total[is_hand] * (1300000 if is_hand else 600000))
        if k < 8: continue
        f = rng.choice(len(t), k, p=tri * w / (tri * w).sum()); a, b = rng.random(k), rng.random(k); s = np.sqrt(a); W = np.stack([1 - s, s * (1 - b), s * b], 1); mix = lambda q: np.einsum("ij,ij...->i...", W, q[t[f]]); P, N = mix(v), mix(n); N /= np.linalg.norm(N, axis=1, keepdims=True)
        zero = np.zeros(len(v)); cand.append((P, N, w[f], mix(p["light"] * p["level"]), np.full(k, PART[p["name"]]), mix(p.get("flow", zero)), mix(p.get("vein", zero))))
    C = [np.concatenate(c) for c in zip(*cand)]; P, N, W, L, K, F, Vn = C; print("candidates", len(P), flush=True); info = {"lo": LO.tolist(), "hi": HI.tolist(), "spots": spots, "files": {}}
    pack = lambda p: np.round((p - LO) / (HI - LO) * 65535).clip(0, 65535).astype("<u2"); tone = lambda a: np.round(255 * np.clip(a / 2.2, 0, 1) ** .5).astype("u1"); byte = lambda a: np.round(np.clip(a, 0, 1) * 255).astype("u1")

    def write(name, P, N, L, K, F, Vn, order=None, tris=None):
        a = np.zeros((len(P), 4), "<u2"); a[:, :3] = pack(P); a[:, 3] = rng.integers(0, 65536, len(P)); b = np.zeros((len(P), 4), "i1"); b[:, :3] = np.round(N * 127); c = np.zeros((len(P), 4), "u1"); c[:, 0] = K; c[:, 1] = byte(F); c[:, 2] = byte(Vn); c[:, 3] = tone(L)
        with open(os.path.join(OUT, name + ".bin"), "wb") as f:
            for q in (a, b, c) + (() if tris is None else (tris.astype("<u4"),)): f.write(q.tobytes())
    pool = np.arange(len(P)); hand = K == 0
    for name, wh, wo in (("hand", 110000, 60000), ("hand-phone", 21000, 11000)):                  # the phone gets an even selection of the same points
        got = []
        for m, want in ((hand[pool], wh), (~hand[pool], wo)):
            i = pool[m]; r = np.sqrt(.70 * total[bool(m is not None and hand[i[0]])] / want)
            for _ in range(5):
                pick = choose(P[i], r / np.sqrt(W[i]), rng); k = pick.sum()
                if abs(k / want - 1) < .02: break
                r *= np.sqrt(k / want)
            got.append(i[pick]); print(name, want, k, flush=True)
        pool = np.concatenate(got); i = rng.permutation(pool); write(name, P[i], N[i], L[i], K[i], F[i], Vn[i]); info["files"][name] = [len(i), int(hand[i].sum())]
    vs = []; ts = []; k = 0
    for p in parts:                                                                               # the surface under the points: it hides what is behind, and carries a dim version of the same light
        v, t = p["v"], p["t"]; n = normals(v, t); L = p["light"] * p["level"]
        if p["name"] == "sheet": nx = len(np.arange(X0, X1, D)); g = np.arange(len(v)).reshape(nx, -1)[::2, ::2]; t = grid_tris(*g.shape); i = g.ravel(); t = t if normals(v[i], t)[:, 1].mean() > 0 else t[:, ::-1]
        elif p["name"] == "hand": i, t = p["coarse"]
        else: i = np.arange(len(v))
        z = np.zeros(len(v)); vs.append((v[i] - n[i] * (.00012 if p["name"] in ("hand", "sheet") else .00005), n[i], L[i], np.full(len(i), PART[p["name"]]), p.get("flow", z)[i], p.get("vein", z)[i])); ts.append(t + k); k += len(i)
    A = [np.concatenate(c) for c in zip(*vs)]; T = np.vstack(ts); write("hand-solid", *A, tris=T); info["solid"] = [len(A[0]), len(T)]; json.dump(info, open(os.path.join(HERE, "src", "data", "hand.json"), "w"), indent=1); print(info)


def coarser(p):
    """The hand's surface with a quarter of the corners: near the fingertip and on the back the full detail stays in the points."""
    me = bpy.data.meshes.new("c"); me.from_pydata(p["v"].tolist(), [], p["t"].tolist()); o = bpy.data.objects.new("c", me); bpy.context.scene.collection.objects.link(o); m = o.modifiers.new("d", "DECIMATE"); m.ratio = .13; bpy.context.view_layer.update(); e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh(); v = np.array([x.co[:] for x in e.vertices]); t = np.array([x.vertices[:] for x in e.polygons]); _, i = cKDTree(p["v"]).query(v); p["coarse"] = (i, t); bpy.data.objects.remove(o); print("surface", len(v), len(t), flush=True)


if __name__ == "__main__":
    # the shapes and their light are kept between runs, outside the project: `points` alone then takes a minute
    keep = os.path.join(os.environ.get("PRODROME_WORK", "C:/Users/reach/prodrome-local/patient-work"), "scene.pkl"); only = sys.argv[1:] == ["points"]
    if not only: parts, spots = build(); coarser(parts[0]); bake(parts, int(os.environ.get("SAMPLES", "16"))); pickle.dump((parts, spots), open(keep, "wb"))
    save(*pickle.load(open(keep, "rb")))
