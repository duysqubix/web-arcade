"""Slenderman monster for games/maze (imported by build_assets.py).

Every part is a parametric surface sampled twice: a low-poly game mesh (UV atlas,
skin weights) and a dense copy carrying cloth folds, seams and skin forms. Cycles
bakes each dense part onto its low part (tangent normals + albedo, per part so
layered clothes never steal each other's rays), AO is baked from the low parts,
then the low parts are joined, rigged and animated.

Blender space: Z up, the monster faces +Y (the glTF exporter maps that to -Z).
"""
import os
from math import cos, pi, radians, sin

import bpy
import numpy as np
from mathutils import Euler, Matrix, Quaternion, Vector

FPS = 30
TEX = 2048
PACK_MARGIN = 14 / TEX
BAKE_MARGIN = 6


# --------------------------------------------------------------------------
# math helpers
# --------------------------------------------------------------------------
def sstep(a, b, x):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def gauss(x, w):
    return np.exp(-(np.asarray(x, float) / w) ** 2)


def nrm(v):
    v = np.asarray(v, float)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def rot(v, k, ang):
    """Rodrigues rotation of vector(s) v about unit axis k."""
    k = nrm(k)
    v = np.asarray(v, float)
    return v * cos(ang) + np.cross(k, v) * sin(ang) + np.outer(v @ k, k).reshape(v.shape) * (1 - cos(ang))


def _h(ix, iy, iz):
    h = (ix * 374761393 + iy * 668265263 + iz * 1274126177) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def vnoise(p):
    p = np.asarray(p, float)
    i = np.floor(p).astype(np.int64)
    f = p - i
    u = f * f * (3 - 2 * f)
    x, y, z = i[..., 0], i[..., 1], i[..., 2]
    ux, uy, uz = u[..., 0], u[..., 1], u[..., 2]

    def L(a, b, t):
        return a + (b - a) * t
    return L(L(L(_h(x, y, z), _h(x + 1, y, z), ux), L(_h(x, y + 1, z), _h(x + 1, y + 1, z), ux), uy),
             L(L(_h(x, y, z + 1), _h(x + 1, y, z + 1), ux), L(_h(x, y + 1, z + 1), _h(x + 1, y + 1, z + 1), ux), uy),
             uz)


def fbm(p, octaves=3):
    s, a, tot = 0.0, 1.0, 0.0
    for k in range(octaves):
        s = s + a * vnoise(np.asarray(p) * (2 ** k) + k * 17.31)
        tot += a
        a *= 0.5
    return s / tot


def folds(coord, wavelength, warp=0.0):
    """Soft cloth ridges in [0, 1] across `coord` (metres)."""
    u = coord / wavelength + warp
    return ((1 - np.cos(2 * pi * u)) * 0.5) ** 1.6


def catmull(ctrl, samples=24):
    P = [np.asarray(p, float) for p in ctrl]
    P = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(samples):
            t = k / samples
            out.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (3 * p1 - p0 - 3 * p2 + p3) * t * t * t))
    out.append(P[-2])
    return np.array(out)


class Path:
    def __init__(self, ctrl):
        self.pts = catmull(ctrl)
        seg = np.linalg.norm(np.diff(self.pts, axis=0), axis=1)
        self.cum = np.concatenate([[0.0], np.cumsum(seg)])
        self.length = self.cum[-1]

    def at(self, t):
        s = np.clip(np.asarray(t, float), 0, 1) * self.length
        return np.stack([np.interp(s, self.cum, self.pts[:, k]) for k in range(3)], -1)

    def tangent(self, t, eps=2e-3):
        t = np.asarray(t, float)
        return nrm(self.at(t + eps) - self.at(t - eps))


def table(rows, x):
    """Catmull-Rom through rows [(key, v1, v2...)] (keys increasing), sampled at x."""
    rows = np.asarray(rows, float)
    dense = catmull(rows, 32)
    order = np.argsort(dense[:, 0])
    d = dense[order]
    return [np.interp(x, d[:, 0], d[:, k]) for k in range(1, rows.shape[1])]


def tube(path, ts, nu, prof, ref=(0, 1, 0), transport=False):
    """Generalised cylinder. prof(theta, t, C, N, B) -> (rx, ry, dr[nu]).
    theta=0 points along N (ref), the seam sits at theta=+-pi."""
    ts = np.asarray(ts, float)
    C, T = path.at(ts), path.tangent(ts)
    ref = np.asarray(ref, float)
    N = np.zeros_like(C)
    for i in range(len(ts)):
        base = N[i - 1] if (transport and i) else ref
        n = base - T[i] * base.dot(T[i])
        N[i] = n / np.linalg.norm(n)
    B = np.cross(T, N)
    th = -pi + 2 * pi * np.arange(nu) / nu
    P = np.zeros((len(ts), nu, 3))
    for i, t in enumerate(ts):
        rx, ry, dr = prof(th, t, C[i], N[i], B[i])
        P[i] = (C[i] + np.outer(np.cos(th) * (rx + dr), N[i]) + np.outer(np.sin(th) * (ry + dr), B[i]))
    return P, C, T, N, B, th


# --------------------------------------------------------------------------
# skeleton (rest pose, Blender space)
# --------------------------------------------------------------------------
SIDES = (('R', 1.0), ('L', -1.0))
BONES = {}  # name -> (head, tail, parent)


def bone(name, h, t, parent):
    BONES[name] = (np.array(h, float), np.array(t, float), parent)


HIPS_HEAD = np.array((0, 0, 1.50))
bone('Hips', HIPS_HEAD, (0, 0, 1.64), None)
bone('Spine', (0, 0, 1.64), (0, 0, 1.88), 'Hips')
bone('Chest', (0, 0, 1.88), (0, -0.01, 2.20), 'Spine')
bone('Neck', (0, -0.012, 2.24), (0, -0.006, 2.43), 'Chest')
bone('Head', (0, -0.006, 2.43), (0, 0.0, 2.70), 'Neck')
HC = np.array((0, 0.02, 2.555))          # head SDF centre
bone('Jaw', HC + (0, 0.012, -0.050), HC + (0, 0.095, -0.140), 'Head')

ARM = {}
for s, sx in SIDES:
    SH = np.array((0.185 * sx, -0.005, 2.15))
    EL = np.array((0.226 * sx, -0.005, 1.56))
    WR = np.array((0.248 * sx, 0.03, 1.00))
    ARM[s] = (SH, EL, WR)
    bone(f'Shoulder.{s}', (0.03 * sx, -0.005, 2.165), SH + (-0.012 * sx, 0, 0.02), 'Chest')
    bone(f'UpperArm.{s}', SH, EL, f'Shoulder.{s}')
    bone(f'Forearm.{s}', EL, WR, f'UpperArm.{s}')

LEG = {}
for s, sx in SIDES:
    HJ = np.array((0.10 * sx, 0.0, 1.48))
    KN = np.array((0.105 * sx, 0.0, 0.78))
    AN = np.array((0.11 * sx, 0.0, 0.105))
    BA = np.array((0.11 * sx, 0.155, 0.03))
    TO = np.array((0.11 * sx, 0.28, 0.018))
    LEG[s] = (HJ, KN, AN, BA, TO)
    bone(f'Thigh.{s}', HJ, KN, 'Hips')
    bone(f'Shin.{s}', KN, AN, f'Thigh.{s}')
    bone(f'Foot.{s}', AN, BA, f'Shin.{s}')
    bone(f'Toe.{s}', BA, TO, f'Foot.{s}')

# hands: hanging, palms facing the thighs, thumbs forward
FINGER_A = [0.027, 0.009, -0.009, -0.026]       # across the palm (thumb side +)
FINGER_DS = [0.0, 0.004, 0.0, -0.008]            # knuckle arch along the hand
FINGER_LEN = [0.150, 0.168, 0.158, 0.128]
FINGER_R = [1.0, 1.04, 0.98, 0.87]
FINGER_SPREAD = [3.0, 1.0, -1.5, -4.0]
FINGER_FLEX = [12.0, 22.0, 14.0]
HAND = {}
for s, sx in SIDES:
    W = ARM[s][2]
    d = nrm((0.003 * sx, 0.012, -1.0))
    a = nrm(np.array((0, 1.0, 0)) - d * d[1])
    dorsal = nrm(np.cross(d, a)) * sx
    K = W + d * 0.118
    bone(f'Hand.{s}', W, K, f'Forearm.{s}')
    fingers = []
    for i in range(4):
        M = W + d * (0.118 + FINGER_DS[i]) + a * FINGER_A[i]
        dirv = rot(d, dorsal, radians(FINGER_SPREAD[i]) * sx)
        flex_axis = nrm(np.cross(dirv, -dorsal))
        pts, ang = [M], 0.0
        for seg, frac in enumerate((0.46, 0.30, 0.24)):
            ang += radians(FINGER_FLEX[seg])
            pts.append(pts[-1] + rot(dirv, flex_axis, ang) * FINGER_LEN[i] * frac)
        fingers.append(pts)
        for seg in range(3):
            bone(f'Finger{i + 1}_{seg + 1}.{s}', pts[seg], pts[seg + 1],
                 f'Hand.{s}' if seg == 0 else f'Finger{i + 1}_{seg}.{s}')
    palm = -dorsal
    T0 = W + d * 0.022 + a * 0.022 + palm * 0.004
    tdir = nrm(d * 0.90 + a * 0.20 + palm * 0.34)
    tp = [T0, T0 + tdir * 0.047]
    tp.append(tp[-1] + nrm(tdir + palm * 0.18 - a * 0.10) * 0.039)
    tp.append(tp[-1] + nrm(tdir + palm * 0.36 - a * 0.20) * 0.031)
    for seg in range(3):
        bone(f'Thumb{seg + 1}.{s}', tp[seg], tp[seg + 1], f'Hand.{s}' if seg == 0 else f'Thumb{seg}.{s}')
    HAND[s] = dict(W=W, d=d, a=a, dorsal=dorsal, fingers=fingers, thumb=tp)

# tendrils: rooted under the jacket between the shoulder blades
TENDRIL_SEGS = 8
TENDRILS = []
for k, (sx, ctrl) in enumerate([
        (1, [(0.045, -0.085, 2.07), (0.10, -0.25, 2.25), (0.22, -0.48, 2.42), (0.38, -0.76, 2.50),
             (0.56, -1.02, 2.44)]),
        (-1, None),
        (1, [(0.075, -0.082, 1.93), (0.20, -0.26, 1.98), (0.40, -0.46, 2.02), (0.62, -0.68, 1.97),
             (0.84, -0.86, 1.84)]),
        (-1, None)]):
    if ctrl is None:
        ctrl = [(-x, y, z) for x, y, z in TENDRILS[-1][0]]
    path = Path(ctrl)
    TENDRILS.append((ctrl, path))
    joints = path.at(np.linspace(0, 1, TENDRIL_SEGS + 1))
    for seg in range(TENDRIL_SEGS):
        bone(f'Tendril{k + 1}_{seg + 1}', joints[seg], joints[seg + 1],
             'Chest' if seg == 0 else f'Tendril{k + 1}_{seg}')


# --------------------------------------------------------------------------
# skin weights
# --------------------------------------------------------------------------
def chain_w(P, names, blend):
    """Blend weights along a bone chain by projected arc length."""
    P = np.asarray(P, float)
    if np.isscalar(blend):
        blend = [blend] * (len(names) - 1)
    best_d = np.full(len(P), np.inf)
    s = np.zeros(len(P))
    cum, joints = 0.0, []
    for n in names:
        h, t, _ = BONES[n]
        ab = t - h
        L = np.linalg.norm(ab)
        tt = np.clip((P - h) @ ab / (L * L), 0, 1)
        dist = np.linalg.norm(P - (h + np.outer(tt, ab)), axis=1)
        m = dist < best_d
        best_d[m] = dist[m]
        s[m] = cum + tt[m] * L
        cum += L
        joints.append(cum)
    steps = [np.ones(len(P))] + [sstep(joints[k] - blend[k], joints[k] + blend[k], s)
                                 for k in range(len(names) - 1)] + [np.zeros(len(P))]
    return {n: steps[k] - steps[k + 1] for k, n in enumerate(names)}


def wmix(*pairs):
    """wmix((weights_dict, factor_array), ...) -> combined dict."""
    out = {}
    for wd, f in pairs:
        for k, v in wd.items():
            out[k] = out.get(k, 0) + v * f
    return out


def spine_w(P):
    z = P[:, 2]
    return {'Hips': 1 - sstep(1.58, 1.70, z),
            'Spine': sstep(1.58, 1.70, z) - sstep(1.84, 1.96, z),
            'Chest': sstep(1.84, 1.96, z)}


def side_split(x):
    r = sstep(-0.035, 0.035, x)
    return r, 1 - r


def torso_w(P):
    """Jacket body: spine by height, shoulders/armpits, skirt follows the thighs."""
    P = np.asarray(P, float)
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    base = spine_w(P)
    fr, fl = side_split(x)
    sh = sstep(0.09, 0.19, np.abs(x)) * sstep(2.00, 2.14, z)
    pit = sstep(0.13, 0.19, np.abs(x)) * gauss(z - 2.04, 0.07) * 0.35
    skirt = sstep(1.50, 1.27, z) * 0.8
    rest = 1 - sh * 0.75 - pit - skirt
    out = wmix((base, rest),
               ({'Shoulder.R': sh * 0.75 * fr, 'Shoulder.L': sh * 0.75 * fl}, 1),
               ({'UpperArm.R': pit * fr, 'UpperArm.L': pit * fl}, 1),
               ({'Thigh.R': skirt * fr, 'Thigh.L': skirt * fl}, 1))
    return out


def leg_w(P, s):
    z = P[:, 2]
    hip = sstep(1.56, 1.38, z)
    knee = sstep(0.84, 0.72, z)
    foot = sstep(0.12, 0.04, z) * 0.2
    return {'Hips': 1 - hip, f'Thigh.{s}': hip - knee, f'Shin.{s}': knee - foot, f'Foot.{s}': foot}


def arm_w(P, s):
    return chain_w(P, [f'Shoulder.{s}', f'UpperArm.{s}', f'Forearm.{s}', f'Hand.{s}'], [0.05, 0.075, 0.035])


def const_w(name):
    return lambda P: {name: np.ones(len(P))}


# --------------------------------------------------------------------------
# parts: each fn(hi) -> list of grid specs (same order for low and high)
# --------------------------------------------------------------------------
def spec(name, P, mat, closed=True, pole0=False, pole1=False, inside=None, wfn=None, mask=None,
         density=1.0, cage=0.006, ray=0.02):
    return dict(name=name, P=P, mat=mat, closed=closed, pole0=pole0, pole1=pole1, inside=inside,
                wfn=wfn, mask=mask, density=density, cage=cage, ray=ray)


def res(hi, lo, mul=4, cap=200):
    return min(cap, lo * mul) if hi else lo


def dense_ts(ts, hi, mul=4):
    ts = np.asarray(ts, float)
    if not hi:
        return ts
    out = []
    for a, b in zip(ts[:-1], ts[1:]):
        out += list(np.linspace(a, b, mul, endpoint=False))
    return np.array(out + [ts[-1]])


# ---- jacket body ---------------------------------------------------------
TORSO_TAB = [
    # z,   w,    yf,   yb
    (1.25, .197, .120, .132),
    (1.36, .191, .115, .132),
    (1.45, .185, .108, .128),
    (1.55, .176, .103, .118),
    (1.65, .161, .099, .102),
    (1.74, .155, .100, .095),
    (1.84, .163, .108, .099),
    (1.96, .177, .117, .105),
    (2.06, .189, .117, .108),
    (2.14, .201, .108, .106),
    (2.19, .206, .092, .099)]
Z_HEM, Z_SH, Z_NECK = 1.25, 2.19, 2.285
NECK_W, NECK_YF, NECK_YB = .064, .052, .062
BTN_TOP, BTN_BOT = 1.78, 1.57
TN = 2.5
_DOME_A = np.linspace(0, 1, 400)
_DOME_Z = Z_SH + (Z_NECK - Z_SH) * (0.35 * _DOME_A + 0.65 * np.sin(pi * _DOME_A / 2))


def torso_section(z):
    z = np.asarray(z, float)
    zb = np.minimum(z, Z_SH)
    w, yf, yb = table(TORSO_TAB, zb)
    a = np.interp(z, _DOME_Z, _DOME_A)
    k = np.where(z > Z_SH, 0.35 * a + 0.65 * (1 - np.cos(pi * a / 2)), 0.0)
    return (w + (NECK_W - w) * k, yf + (NECK_YF - yf) * k, yb + (NECK_YB - yb) * k)


def torso_xy(theta, w, yf, yb):
    s, c = np.sin(theta), np.cos(theta)
    x = w * np.sign(s) * np.abs(s) ** (2 / TN)
    y = np.where(c >= 0, yf, yb) * np.sign(c) * np.abs(c) ** (2 / TN)
    return x, y


def torso_point(theta, z):
    theta, z = np.broadcast_arrays(np.asarray(theta, float), np.asarray(z, float))
    w, yf, yb = torso_section(z)
    x, y = torso_xy(theta, w, yf, yb)
    return np.stack([x, y, z], -1)


def torso_normal(theta, z):
    e = 1e-3
    dt = torso_point(np.asarray(theta) + e, z) - torso_point(np.asarray(theta) - e, z)
    dz = torso_point(theta, np.asarray(z) + e) - torso_point(theta, np.asarray(z) - e)
    return nrm(np.cross(dt, dz))


def v_halfwidth(z):
    z = np.asarray(z, float)
    xv = 0.078 * np.clip((z - BTN_TOP) / (Z_SH - BTN_TOP), 0, 1) ** 0.9
    a = np.clip((z - Z_SH) / (Z_NECK - Z_SH), 0, 1)
    return np.where(z > Z_SH, 0.078 + (NECK_W * 0.8 - 0.078) * a, xv)


def v_theta(z):
    w, _, _ = torso_section(z)
    r = np.clip(v_halfwidth(z) / w, 0, 0.98)
    return np.maximum(np.arcsin(r ** (TN / 2)), 0.035)


TORSO_NU, TORSO_KV = 36, 3


def part_torso(hi):
    nu = TORSO_NU * (6 if hi else 1)
    kv = TORSO_KV * (6 if hi else 1)
    half = nu // 2
    nb, nd = (24, 7) if not hi else (24 * 6, 7 * 6)
    j = np.arange(nu)
    o = j - half
    th_u = 2 * pi * o / nu
    th_g = 2 * pi * kv / nu
    # hem rises towards the front edges (cutaway below the bottom button)
    cut = np.where(np.abs(o) <= kv, 1.0, 1 - sstep(th_g, th_g + 0.75, np.abs(th_u)))
    hem = Z_HEM + (BTN_BOT - Z_HEM) * cut ** 2.2
    fb = np.linspace(0, 1, nb + 1) ** 0.95
    rows_z = [hem + (Z_SH - hem) * f for f in fb]
    rows_z += [np.full(nu, z) for z in np.interp(np.arange(1, nd + 1) / nd, _DOME_A, _DOME_Z)]
    Z = np.array(rows_z)
    TH = np.zeros_like(Z)
    for i in range(len(Z)):
        tv = v_theta(Z[i])
        inner = np.abs(o) <= kv
        TH[i] = np.where(inner, o / kv * tv, np.sign(o) * (tv + (np.abs(o) - kv) / (half - kv) * (pi - tv)))
    TH[:, 0] = -pi
    P = torso_point(TH, Z)
    axis = np.zeros_like(P)
    axis[..., 2] = Z
    # shirt V: recess inside the lapels
    inV = (np.abs(o) < kv)[None, :] & (Z > BTN_TOP)
    rec = np.where(inV, 0.007 * sstep(BTN_TOP, BTN_TOP + 0.05, Z), 0.0)
    radial = nrm(P - axis)
    P = P - radial * rec[..., None]
    if hi:
        n = radial
        x, z = P[..., 0], P[..., 2]
        arc = TH * 0.17
        d = 0.0016 * (fbm(P * 7.0, 3) - 0.5)
        side = np.abs(TH)
        # armpit drag lines running down towards the waist
        env = sstep(0.75, 1.05, side) * (1 - sstep(1.7, 2.0, side)) * sstep(1.80, 1.92, z) * (1 - sstep(2.08, 2.15, z))
        d += -0.0022 * env * folds(z * 0.57 + np.abs(arc) * 0.82, 0.048, 0.4 * fbm(P * 9))
        # lower back bunching above the waist
        env = sstep(2.2, 2.6, side) * gauss(z - 1.77, 0.06)
        d += -0.0010 * env * folds(z + 0.02 * np.sin(TH * 7), 0.034, 0.3 * fbm(P * 11))
        # strain folds radiating from the top button
        dx, dz = x, z - BTN_TOP
        r = np.hypot(dx, dz)
        ang = np.arctan2(dz, np.abs(dx))
        env = (1 - sstep(0.04, 0.17, r)) * sstep(0.015, 0.04, r) * (np.cos(TH) > 0)
        d += -0.0014 * env * folds(ang * 0.08, 0.035, 0.2)
        # seams: centre back, side seams, front darts, front edge overlap below the button
        d += -0.0011 * gauss(np.abs(TH) - pi, 0.018) * (z < 2.24)
        d += -0.0009 * gauss(side - 2.02, 0.016) * (z < 2.12)
        d += -0.0007 * gauss(np.abs(x) - 0.088, 0.004) * gauss(z - 1.74, 0.16) * (np.cos(TH) > 0)
        d += -0.0015 * gauss(TH, 0.012) * (z < BTN_TOP) * (z > BTN_BOT - 0.01)
        # back vent
        d += -0.0012 * gauss(np.abs(TH) - pi, 0.012) * (z < 1.52)
        P = P + n * d[..., None]
    # turned hem: an inward-facing band gives the cloth thickness
    turn = P[0] - radial[0] * 0.006 + np.array((0, 0, 0.022))
    P = np.concatenate([turn[None], P], 0)
    axis = np.concatenate([axis[:1] + (0, 0, 0.022), axis], 0)
    Zr = np.roll(Z, -1, axis=1)
    zf = 0.25 * (Z[:-1] + Z[1:] + Zr[:-1] + Zr[1:])
    jj = np.arange(nu)[None, :].repeat(len(Z) - 1, 0)
    shirt = (np.abs(jj - half + 0.5) < kv) & (zf > BTN_TOP + 0.005)
    mats = np.concatenate([np.full((1, nu), 'Suit'), np.where(shirt, 'Shirt', 'Suit')], 0)
    mask = None
    if hi:
        mask = np.zeros_like(P)
        mask[..., 1] = sstep(1.32, 1.25, P[..., 2]) * 0.5
    return [spec('torso', P, mats, inside=axis, wfn=torso_w, mask=mask)]


def flat_patch(name, tz, n_along, n_across, off_top, off_bot, mat, wfn=torso_w, hi=False, detail=None,
               density=1.3, mask=None, cage=0.004, ray=0.012):
    """A thin closed band lying on the jacket: tz(f, t) -> (theta, z), f along, t across."""
    f = np.linspace(0, 1, n_along + 1)
    t = np.linspace(0, 1, n_across + 1)
    F, Tt = np.meshgrid(f, t, indexing='ij')
    th, z = tz(F, Tt)
    base = torso_point(th, z)
    nm = torso_normal(th, z)
    top = base + nm * off_top(F, Tt)[..., None]
    if detail is not None:
        top = top + nm * detail(F, Tt, top)[..., None]
    bot = base + nm * off_bot(F, Tt)[..., None]
    P = np.concatenate([top, bot[:, ::-1]], 1)
    inside = np.concatenate([base, base[:, ::-1]], 1)
    return spec(name, P, mat, pole0=True, pole1=True, inside=inside, wfn=wfn, density=density, mask=mask,
                cage=cage, ray=ray)


def part_lapels(hi):
    out = []
    na, nc = (14, 4) if not hi else (90, 24)
    for s, sx in SIDES:
        def tz(F, Tt, sx=sx):
            zend = 2.163 + 0.022 * Tt
            z = BTN_TOP + (zend - BTN_TOP) * F
            tv = v_theta(z)
            w, _, _ = torso_section(z)
            width = 0.004 + 0.080 * sstep(BTN_TOP, 2.08, z) * (1 - 0.12 * sstep(2.10, 2.17, z))
            return sx * (tv + Tt * width / (w * 0.95)), z

        def off_top(F, Tt):
            return 0.0048 + 0.0105 * (1 - Tt) ** 2 * sstep(0.0, 0.25, F)

        def detail(F, Tt, p):
            return 0.0006 * gauss(Tt - 0.93, 0.03) - 0.0004 * (fbm(p * 30) - 0.5)
        out.append(flat_patch(f'lapel.{s}', tz, na, nc, off_top, lambda F, Tt: 0.0012 + 0 * F, 'Suit',
                              hi=hi, detail=detail if hi else None))
    return out


def part_collar(hi):
    na, nc = (26, 4) if not hi else (160, 24)
    te = 0.30

    def tz(F, Tt):
        th = te + (2 * pi - 2 * te) * F
        th = np.where(th > pi, th - 2 * pi, th)
        front = gauss(np.abs(th) - te, 0.32)
        a_out = 0.38 * (1 - front) + 0.0 * front
        a = a_out + (0.985 - a_out) * Tt
        z = np.interp(a, _DOME_A, _DOME_Z)
        z = z - front * (1 - Tt) * 0.075
        return th, z

    def off_top(F, Tt):
        return 0.0035 + 0.011 * Tt ** 2

    def wfn(P):
        z = P[:, 2]
        k = sstep(2.24, 2.30, z) * 0.3
        return {'Chest': 1 - k, 'Neck': k}
    return [flat_patch('collar', tz, na, nc, off_top, lambda F, Tt: 0.0012 + 0.009 * Tt ** 2, 'Suit',
                       wfn=wfn, hi=hi)]


def part_pockets(hi):
    out = []
    na, nc = (6, 3) if not hi else (40, 16)
    for name, thc, zc, wid, hgt, tilt in (('pocket.R', 0.62, 1.46, 0.15, 0.048, 0.0),
                                          ('pocket.L', -0.62, 1.46, 0.15, 0.048, 0.0),
                                          ('welt', -0.50, 2.005, 0.105, 0.024, 0.09)):
        def tz(F, Tt, thc=thc, zc=zc, wid=wid, hgt=hgt, tilt=tilt):
            w, _, _ = torso_section(zc)
            th = thc + (F - 0.5) * wid / w
            z = zc + hgt * 0.5 - Tt * hgt + (F - 0.5) * tilt * wid * np.sign(thc)
            return th, z
        out.append(flat_patch(name, tz, na, nc, lambda F, Tt: 0.0022 + 0.0008 * Tt,
                              lambda F, Tt: 0.0008 + 0 * F, 'Suit', hi=hi))
    return out


def lathe_disc(centre, normal, r, h, nu, rows):
    n = nrm(normal)
    u = nrm(np.cross(n, (0, 0, 1.0)) if abs(n[2]) < 0.9 else np.cross(n, (1.0, 0, 0)))
    v = np.cross(n, u)
    th = -pi + 2 * pi * np.arange(nu) / nu
    P = []
    for rr, hh in rows:
        P.append(centre + n * hh * h + np.outer(np.cos(th) * rr * r, u) + np.outer(np.sin(th) * rr * r, v))
    return np.array(P)


def part_buttons(hi):
    out = []
    nu = 10 if not hi else 40
    for k, z in enumerate((BTN_TOP, BTN_BOT)):
        c = torso_point(0.0, z)
        n = torso_normal(0.0, z)
        rows = [(0.0, 0.0), (1.0, 0.1), (1.0, 0.75), (0.82, 1.0), (0.3, 0.8), (0.0, 0.82)]
        if hi:
            rows = [(0.0, 0.0), (0.9, 0.0), (1.0, 0.15), (1.0, 0.7), (0.92, 0.95), (0.8, 1.0), (0.55, 0.78),
                    (0.3, 0.78), (0.0, 0.8)]
        P = lathe_disc(c + n * 0.0015, n, 0.0115, 0.0042, nu, rows)
        out.append(spec(f'button{k}', P, 'Shoe', pole0=True, pole1=True, inside=c, wfn=torso_w,
                        density=1.5, cage=0.002, ray=0.006))
    return out


# ---- shirt pieces --------------------------------------------------------
NECK_AXIS = Path([(0, -0.004, 2.50), (0, -0.010, 2.42), (0, -0.018, 2.33), (0, -0.022, 2.215)])


def part_shirt(hi):
    out = []
    nu = 24 if not hi else 128
    path = Path([(0, -0.019, 2.236), (0, -0.017, 2.318)])
    ts = np.linspace(0, 1, 3 if not hi else 24)

    def prof(th, t, C, N, B):
        dr = np.zeros_like(th)
        if hi:
            dr += 0.0008 * gauss(t - 0.97, 0.03) + 0.0005 * (fbm(np.outer(th, (3, 0, 0)) + t * 9) - 0.5)
        return 0.0565, 0.054, dr
    P, C, *_ = tube(path, ts, nu, prof)
    wfn = lambda P_: {'Chest': np.full(len(P_), 0.45), 'Neck': np.full(len(P_), 0.55)}
    mask = None
    if hi:
        mask = np.zeros_like(P)
        mask[..., 1] = 0.25 + 0.5 * sstep(0.6, 1.0, ts)[:, None]
    out.append(spec('shirtcollar', P, 'Shirt', inside=C[:, None, :].repeat(nu, 1), wfn=wfn, mask=mask,
                    density=1.4, cage=0.004, ray=0.01))
    # collar points folding down either side of the knot
    na, nc = (6, 3) if not hi else (36, 16)
    for s, sx in SIDES:
        def tz(F, Tt, sx=sx):
            z = 2.300 - F * 0.105
            w, _, _ = torso_section(z)
            x = sx * (0.020 + 0.034 * F + Tt * (0.030 * (1 - F) ** 0.8 + 0.002))
            th = np.arcsin(np.clip(np.abs(x) / w, 0, 0.98) ** (TN / 2)) * sx
            return th, z

        def off_top(F, Tt):
            return -0.0055 + 0.004 * (1 - F) + 0.0035 * Tt * (1 - F)
        sp = flat_patch(f'collarpt.{s}', tz, na, nc, off_top, lambda F, Tt: off_top(F, Tt) - 0.0022, 'Shirt',
                        wfn=wfn, hi=hi, density=1.4)
        if hi:
            sp['mask'] = np.zeros_like(sp['P'])
            sp['mask'][..., 1] = 0.35
        out.append(sp)
    # cuffs
    for s, sx in SIDES:
        path = Path([ARM[s][1] + (0.005 * sx, 0.012, -0.44), ARM[s][2] + (-0.001 * sx, -0.004, 0.035)])
        ts = np.linspace(0, 1, 3 if not hi else 20)

        def prof(th, t, C, N, B):
            dr = np.zeros_like(th)
            if hi:
                dr += 0.0006 * gauss(t - 1.0, 0.06)
            return 0.0335, 0.031, dr
        P, C, *_ = tube(path, ts, 16 if not hi else 96, prof)
        rim = C[-1] + (P[-1] - C[-1]) * 0.86 + (C[-2] - C[-1]) * 0.25
        P = np.concatenate([P, rim[None]], 0)
        C = np.concatenate([C, C[-1:]], 0)
        mask = None
        if hi:
            mask = np.zeros_like(P)
            mask[..., 1] = 0.35 * sstep(0.5, 1.0, np.linspace(0, 1, len(P)))[:, None]
        out.append(spec(f'cuff.{s}', P, 'Shirt', inside=C[:, None, :].repeat(P.shape[1], 1),
                        wfn=lambda P_, s=s: chain_w(P_, [f'Forearm.{s}', f'Hand.{s}'], 0.03), mask=mask,
                        density=1.3, cage=0.004, ray=0.01))
    return out


def part_tie(hi):
    out = []
    # blade: lies on the recessed shirt, disappears under the closed jacket
    na, nc = (14, 3) if not hi else (100, 16)

    def tz(F, Tt):
        z = 2.262 - F * (2.262 - 1.745)
        w, _, _ = torso_section(z)
        hw = 0.014 + 0.022 * sstep(2.25, 1.88, z)
        x = (Tt - 0.5) * 2 * hw
        th = np.sign(x) * np.arcsin(np.clip(np.abs(x) / w, 0, 0.98) ** (TN / 2))
        return th, z

    def off_top(F, Tt):
        return -0.0035 + 0.0012 * np.cos((Tt - 0.5) * pi)

    def detail(F, Tt, p):
        return 0.0004 * gauss(Tt - 0.5, 0.06) - 0.00025 * (fbm(p * 60) - 0.5)
    out.append(flat_patch('tie', tz, na, nc, off_top, lambda F, Tt: off_top(F, Tt) - 0.0026, 'Tie',
                          hi=hi, detail=detail if hi else None, density=1.3))
    # knot: a tapered wedge proud of the collar band
    path = Path([(0, 0.040, 2.306), (0, 0.044, 2.279), (0, 0.047, 2.252)])
    ts = np.linspace(0, 1, 4 if not hi else 24)

    def prof(th, t, C, N, B):
        rx = 0.0175 - 0.004 * t
        dr = np.zeros_like(th)
        if hi:
            dr += -0.0007 * gauss(np.abs(th) - 0.0, 0.25) * gauss(t - 0.75, 0.15)
        return rx, 0.0095 - 0.002 * t, dr
    P, C, *_ = tube(path, ts, 12 if not hi else 64, prof, ref=(1, 0, 0))
    out.append(spec('knot', P, 'Tie', pole0=True, pole1=True, inside=C[:, None, :].repeat(P.shape[1], 1),
                    wfn=lambda P_: {'Chest': np.full(len(P_), 0.6), 'Neck': np.full(len(P_), 0.4)},
                    density=1.4, cage=0.003, ray=0.01))
    return out


# ---- sleeves ---------------------------------------------------------------
SLEEVE_TAB = [(0.00, .042), (0.05, .048), (0.10, .050), (0.25, .048), (0.45, .045), (0.58, .042),
              (0.70, .041), (0.88, .040), (1.00, .039)]


def sleeve_path(s, sx):
    SH, EL, WR = ARM[s]
    end = WR + (WR - EL) * -0.135
    return Path([(0.150 * sx, -0.005, 2.135), (0.192 * sx, -0.005, 2.160), (0.216 * sx, -0.005, 2.07),
                 (0.226 * sx, -0.005, 1.86), EL + (0.001 * sx, 0, 0), EL + (WR - EL) * 0.5, end])


def part_sleeves(hi):
    out = []
    nu = 16 if not hi else 96
    for s, sx in SIDES:
        path = sleeve_path(s, sx)
        ts = np.concatenate([np.linspace(0, 0.12, 5), np.linspace(0.15, 1.0, 19)])
        ts = dense_ts(ts, hi, 6)
        L = path.length
        el_t = 1 - (np.linalg.norm(ARM[s][1] - ARM[s][2]) * 1.135) / L

        def prof(th, t, C, N, B):
            (r,) = table(SLEEVE_TAB, t)
            dr = np.zeros_like(th)
            inner = np.cos(th - 0.0)      # front of the arm = inside of the elbow
            if hi:
                sarc = t * L
                p = C + np.outer(np.cos(th), N) * r + np.outer(np.sin(th), B) * r
                warp = 0.35 * fbm(p * 8)
                env = gauss(t - el_t, 0.085) * (0.35 + 0.65 * np.clip(inner, 0, 1))
                dr += -0.0032 * env * folds(sarc + 0.018 * np.sin(th), 0.036, warp)
                env = sstep(0.86, 0.97, t)
                dr += -0.0022 * env * folds(sarc + 0.012 * np.sin(th + 1), 0.042, warp)
                env = gauss(t - 0.30, 0.09) * np.clip(-np.sin(th) * sx, 0, 1)
                dr += -0.0012 * env * folds(sarc * 0.6 + th * 0.012, 0.05, warp)
                dr += 0.0012 * (fbm(p * 6) - 0.5)
                dr += -0.0008 * gauss(np.abs(th) - pi, 0.03)
            return r, r * 0.93, dr
        P, C, T, N, B, th = tube(path, ts, nu, prof)
        rim = C[-1] + (P[-1] - C[-1]) * 0.9 - T[-1] * 0.016
        P = np.concatenate([P, rim[None]], 0)
        C = np.concatenate([C, (C[-1] - T[-1] * 0.016)[None]], 0)
        out.append(spec(f'sleeve.{s}', P, 'Suit', inside=C[:, None, :].repeat(nu, 1),
                        wfn=lambda P_, s=s: arm_w(P_, s)))
    return out


# ---- trousers --------------------------------------------------------------
LEG_TAB = [(0.062, .058), (0.10, .0545), (0.25, .053), (0.45, .055), (0.65, .058), (0.78, .059),
           (0.85, .060), (1.05, .069), (1.25, .078), (1.45, .085), (1.62, .086)]


def part_trousers(hi):
    out = []
    nu = 16 if not hi else 96
    path = Path([(0, -0.008, 1.68), (0, -0.008, 1.50), (0, -0.004, 1.40)])
    ts = np.linspace(0, 1, 7 if not hi else 40)

    def prof(th, t, C, N, B):
        w = 0.142 - 0.07 * sstep(0.55, 1.0, t)
        d = 0.088 - 0.04 * sstep(0.55, 1.0, t)
        dr = np.zeros_like(th)
        if hi:
            dr += -0.0012 * gauss(th, 0.02) * sstep(0.4, 0.8, t)
        return d, w, dr
    P, C, *_ = tube(path, ts, 24 if not hi else 96, prof, ref=(0, 1, 0))
    P[-1] = C[-1]

    def pw(P_):
        z, x = P_[:, 2], P_[:, 0]
        k = sstep(1.52, 1.40, z) * 0.55
        fr, fl = side_split(x)
        return {'Hips': 1 - k, 'Thigh.R': k * fr, 'Thigh.L': k * fl}
    out.append(spec('pelvis', P, 'Suit', pole1=True, inside=C[:, None, :].repeat(P.shape[1], 1), wfn=pw,
                    density=0.6))
    for s, sx in SIDES:
        path = Path([(0.096 * sx, 0.0, 1.62), (0.100 * sx, 0.0, 1.40), (0.104 * sx, 0.0, 1.05),
                     (0.106 * sx, 0.0, 0.78), (0.109 * sx, -0.004, 0.40), (0.111 * sx, -0.008, 0.062)])
        ts = np.concatenate([np.linspace(0, 0.30, 7), np.linspace(0.33, 0.62, 8), np.linspace(0.66, 1, 11)])
        ts = dense_ts(ts, hi, 7)

        def prof(th, t, C, N, B):
            z = C[2]
            (r,) = table(LEG_TAB, z)
            dr = 0.0016 * gauss(th, 0.10) + 0.0012 * gauss(np.abs(th) - pi, 0.10)
            # the break: trousers pile over the shoe
            dr = dr + 0.0035 * gauss(z - 0.13, 0.03) * np.clip(np.cos(th), 0.2, 1)
            if hi:
                p = C + np.outer(np.cos(th), N) * r + np.outer(np.sin(th), B) * r
                warp = 0.4 * fbm(p * 7)
                dr += 0.0011 * gauss(th, 0.025) + 0.0008 * gauss(np.abs(th) - pi, 0.025)
                env = gauss(z - 0.80, 0.065) * np.clip(-np.cos(th), 0, 1)
                dr += -0.0028 * env * folds(z + 0.008 * np.sin(th * 2), 0.028, warp)
                env = gauss(z - 0.80, 0.09) * np.clip(np.cos(th), 0, 1)
                dr += 0.0016 * env
                env = sstep(0.24, 0.10, z)
                dr += -0.0042 * env * folds(z + 0.03 * np.sin(th + 0.5), 0.042, warp) * (0.5 + 0.5 * np.cos(th))
                env = gauss(z - 1.33, 0.07) * np.clip(np.cos(th - 0.9 * sx * -1), 0, 1)
                dr += -0.0016 * env * folds(z + 0.03 * th * sx, 0.03, warp)
                dr += 0.0014 * (fbm(p * 5) - 0.5)
                dr += -0.0009 * gauss(np.abs(th) - pi / 2, 0.02) * (z < 1.30)
            return r, r * 0.95, dr
        P, C, T, N, B, th = tube(path, ts, nu, prof)
        tz = sstep(0.12, 0.062, C[:, 2])
        P[..., 2] += (0.02 * np.cos(th))[None, :] * tz[:, None]
        rim = C[-1] + (P[-1] - C[-1]) * 0.9 + (0, 0, 0.014)
        P = np.concatenate([P, rim[None]], 0)
        C = np.concatenate([C, (C[-1] + (0, 0, 0.014))[None]], 0)
        mask = None
        if hi:
            mask = np.zeros_like(P)
            mask[..., 1] = sstep(0.40, 0.06, P[..., 2]) * 0.8
        out.append(spec(f'leg.{s}', P, 'Suit', inside=C[:, None, :].repeat(nu, 1),
                        wfn=lambda P_, s=s: leg_w(P_, s), mask=mask))
    return out


# ---- shoes -----------------------------------------------------------------
SHOE_TAB = [  # y (rel. ankle), half width, top, bottom
    (-0.085, .028, .060, .000), (-0.07, .036, .078, .000), (-0.04, .039, .095, .000), (0.00, .040, .112, .000),
    (0.04, .041, .108, .004), (0.08, .045, .088, .006), (0.12, .049, .070, .002), (0.15, .050, .060, .000),
    (0.19, .045, .050, .000), (0.22, .036, .042, .001), (0.245, .024, .032, .003), (0.262, .012, .022, .005),
    (0.272, .004, .015, .008)]


def part_shoes(hi):
    out = []
    nu = 14 if not hi else 96
    for s, sx in SIDES:
        AN = LEG[s][2]
        ys = np.concatenate([[-0.088], np.linspace(-0.085, 0.272, 14 if not hi else 110), [0.276]])
        th = -pi + 2 * pi * np.arange(nu) / nu
        P = np.zeros((len(ys), nu, 3))
        for i, y in enumerate(ys):
            hw, top, bot = table(SHOE_TAB, np.clip(y, -0.085, 0.272))
            if y < -0.085 or y > 0.272:
                hw, top, bot = hw * 0.35, (top + bot) * 0.5 + 0.004, (top + bot) * 0.5 - 0.004
            zc, hh = 0.5 * (top + bot), 0.5 * (top - bot)
            c = np.cos(th)
            n_e = np.where(c > 0, 2.6, 7.0)
            z = zc + hh * np.sign(c) * np.abs(c) ** (2 / n_e)
            x = hw * np.sign(np.sin(th)) * np.abs(np.sin(th)) ** (2 / 2.6)
            x = x * (1 + 0.09 * sstep(0.022, 0.008, z))  # welt
            if hi:
                p = np.stack([x, np.full(nu, y), z], -1)
                creases = folds(y + 0.004 * np.sin(th * 3), 0.011) * gauss(y - 0.13, 0.02) * sstep(0.03, 0.06, z)
                z = z - 0.0007 * creases
                x = x * (1 - 0.012 * gauss(z - 0.016, 0.0015))
                z = z + 0.0004 * (fbm(p * 40) - 0.5)
            P[i] = np.stack([AN[0] + x, AN[1] + np.full(nu, y), z], -1)
        axis = np.zeros_like(P)
        axis[..., 0] = AN[0]
        axis[..., 1] = P[..., 1]
        axis[..., 2] = 0.04

        def sw(P_, s=s, AN=AN):
            y, z = P_[:, 1] - AN[1], P_[:, 2]
            toe = sstep(0.12, 0.175, y)
            shin = sstep(0.085, 0.11, z) * sstep(0.04, -0.01, y) * 0.4
            return {f'Shin.{s}': shin, f'Foot.{s}': (1 - toe) * (1 - shin), f'Toe.{s}': toe * (1 - shin)}
        mask = None
        if hi:
            mask = np.zeros_like(P)
            mask[..., 1] = 0.25
        out.append(spec(f'shoe.{s}', P, 'Shoe', pole0=True, pole1=True, inside=axis, wfn=sw, mask=mask,
                        density=1.2, cage=0.004, ray=0.012))
    return out


# ---- head ------------------------------------------------------------------
def sd_ell(p, c, r):
    q = (p - np.asarray(c)) / np.asarray(r)
    k0 = np.linalg.norm(q, axis=-1)
    k1 = np.linalg.norm(q / np.asarray(r), axis=-1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b * (1 - h) + a * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def head_sdf(p):
    d = sd_ell(p, (0, -0.008, 0.030), (0.071, 0.099, 0.116))
    d = smin(d, sd_ell(p, (0, 0.026, -0.046), (0.057, 0.074, 0.094)), 0.04)
    d = smin(d, sd_ell(p, (0, 0.046, -0.112), (0.034, 0.052, 0.046)), 0.035)
    for sx in (1, -1):
        d = smin(d, sd_ell(p, (sx * 0.040, 0.0, -0.090), (0.020, 0.040, 0.034)), 0.03)
        d = smin(d, sd_ell(p, (sx * 0.046, 0.060, -0.010), (0.018, 0.020, 0.011)), 0.02)
        d = smax(d, -sd_ell(p, (sx * 0.030, 0.117, 0.020), (0.022, 0.016, 0.015)), 0.016)
        d = smax(d, -sd_ell(p, (sx * 0.048, 0.092, -0.054), (0.020, 0.018, 0.026)), 0.02)
        d = smax(d, -sd_ell(p, (sx * 0.080, 0.032, 0.034), (0.012, 0.030, 0.028)), 0.024)
    d = smin(d, sd_ell(p, (0, 0.080, 0.046), (0.040, 0.019, 0.011)), 0.024)
    d = smin(d, sd_ell(p, (0, 0.092, 0.004), (0.009, 0.012, 0.032)), 0.018)
    return d


HEAD_O = np.array((0, 0.012, -0.012))


def head_dirs(th, ph):
    return np.stack([np.sin(ph) * np.sin(th), np.sin(ph) * np.cos(th), np.cos(ph)], -1)


def head_cast(dirs):
    lo = np.zeros(dirs.shape[:-1])
    hi = np.full(dirs.shape[:-1], 0.3)
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        inside = head_sdf(HEAD_O + dirs * mid[..., None]) < 0
        lo = np.where(inside, mid, lo)
        hi = np.where(inside, hi, mid)
    return HEAD_O + dirs * (0.5 * (lo + hi))[..., None]


def head_grad(p, e=1e-4):
    g = np.zeros_like(p)
    for k in range(3):
        dp = np.zeros(3)
        dp[k] = e
        g[..., k] = head_sdf(p + dp) - head_sdf(p - dp)
    return nrm(g)


MOUTH_Z = -0.078     # head-local height of the hidden mouth line
HEAD_NU, SLIT_HALF = 40, 4


def mouth_phi():
    lo, hi = pi / 2, pi
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        z = head_cast(head_dirs(np.array(0.0), np.array(mid)))[2]
        lo, hi = (mid, hi) if z > MOUTH_Z else (lo, mid)
    return 0.5 * (lo + hi)


def head_weights(P_local, th, ph, phm, slit=False):
    ths = SLIT_HALF * 2 * pi / HEAD_NU
    fx = 1 - sstep(ths * 0.35, ths * 1.6, np.abs(th))
    fz = sstep(phm - 1e-6, phm + 1e-6, ph) if not slit else np.ones_like(ph)
    fz = fz * (1 - sstep(2.72, 2.95, ph))
    j = fx * fz
    return {'Head': 1 - j, 'Jaw': j}


def part_head(hi):
    phm = mouth_phi()
    if hi:
        nu, nv = 240, 180
        ph = np.linspace(0, pi, nv + 1)
    else:
        nu = HEAD_NU
        ph = np.concatenate([np.linspace(0, phm, 18)[:-1] ** 1.0, np.linspace(phm, pi, 12)])
        # gently pull rows towards the face band
        ph[1:17] = phm * (np.linspace(0, 1, 18)[1:17] ** 0.92)
    th = -pi + 2 * pi * np.arange(nu) / nu
    TH, PH = np.meshgrid(th, ph)
    Pl = head_cast(head_dirs(TH, PH))
    Pl[0] = Pl[0].mean(0)
    Pl[-1] = Pl[-1].mean(0)
    P = Pl + HC
    mask = None
    if hi:
        mask = np.zeros_like(P)
        x, z = Pl[..., 0], Pl[..., 2]
        mask[..., 2] = sstep(0.04, 0.07, np.abs(x)) * sstep(-0.04, 0.03, z) + 0.3 * sstep(-0.06, -0.14, z)
    sp = spec('head', P, 'Skin', pole0=True, pole1=True, inside=np.broadcast_to(HC + HEAD_O, P.shape),
              wfn=None, mask=mask, density=3.8, cage=0.004, ray=0.012)
    if not hi:
        W = head_weights(Pl.reshape(-1, 3), TH.ravel(), PH.ravel(), phm)
        sp['wgrid'] = {k: v.reshape(TH.shape) for k, v in W.items()}
        sp['slit'] = dict(row=int(np.argmin(np.abs(ph - phm))), jf=nu // 2, half=SLIT_HALF, th=th, phm=phm)
    return [sp]


def part_neck(hi):
    nu = 14 if not hi else 96
    ts = np.linspace(0, 1, 8 if not hi else 64)

    def prof(th, t, C, N, B):
        r = 0.0400 + 0.0006 * sstep(0.0, 0.5, t) + 0.0055 * sstep(0.6, 1.0, t)
        dr = np.zeros_like(th)
        if hi:
            for sx in (1, -1):
                tr = sx * (1.95 - 1.55 * t)
                dr += 0.0028 * gauss(th - tr, 0.22) * sstep(0.12, 0.3, t) * (1 - sstep(0.85, 1.0, t))
            dr += -0.0006 * gauss(t - 0.45, 0.02) * np.clip(np.cos(th), 0, 1)
            dr += -0.0005 * gauss(t - 0.62, 0.02) * np.clip(np.cos(th), 0, 1)
            dr += 0.0012 * gauss(th, 0.25) * gauss(t - 0.5, 0.1)
        return r * 1.06, r, dr
    P, C, *_ = tube(NECK_AXIS, ts, nu, prof)

    def wfn(P_):
        z = P_[:, 2]
        h = sstep(2.40, 2.47, z)
        c = sstep(2.30, 2.24, z)
        return {'Chest': c, 'Neck': 1 - h - c, 'Head': h}
    mask = None
    if hi:
        mask = np.zeros_like(P)
        mask[..., 2] = 0.6
    return [spec('neck', P, 'Skin', inside=C[:, None, :].repeat(nu, 1), wfn=wfn, mask=mask, density=1.6,
                 cage=0.004, ray=0.012)]


# ---- hands -----------------------------------------------------------------
def part_hands(hi):
    out = []
    for s, sx in SIDES:
        H = HAND[s]
        W, d, a, dorsal = H['W'], H['d'], H['a'], H['dorsal']
        EL = ARM[s][1]
        start = W + nrm(EL - W) * 0.13
        path = Path([start, W + nrm(EL - W) * 0.05, W, W + d * 0.05, W + d * 0.095, W + d * 0.130])
        ts = np.concatenate([np.linspace(0, 0.55, 6), np.linspace(0.6, 0.92, 7), [0.96, 1.0]])
        ts = dense_ts(ts, hi, 6)
        L = path.length
        nu = 12 if not hi else 96
        tw = 0.13 / L

        # explicit cross-sections: superellipse palm, thicker on the palm side
        C, T = path.at(ts), path.tangent(ts)
        N = nrm(a - T * (T @ a)[:, None])
        B = np.cross(T, N)
        th = -pi + 2 * pi * np.arange(nu) / nu
        P = np.zeros((len(ts), nu, 3))
        for i, t in enumerate(ts):
            sl = (t - tw) * L
            hw = np.interp(sl, [-0.13, -0.03, 0.0, 0.03, 0.07, 0.10, 0.113, 0.123, 0.130],
                           [.025, .024, .026, .034, .040, .039, .035, .027, .014])
            ht = np.interp(sl, [-0.13, -0.03, 0.0, 0.03, 0.07, 0.10, 0.113, 0.123, 0.130],
                           [.022, .018, .0145, .0135, .0130, .0118, .0100, .0078, .0050])
            pal = np.sin(th) * float(B[i] @ (-dorsal))
            hand = float(sstep(-0.01, 0.02, sl))
            ex = 2 / (2.0 + 0.9 * hand)
            cx = np.sign(np.cos(th)) * np.abs(np.cos(th)) ** ex
            sy = np.sin(th)
            r_n = np.where(pal > 0, ht * 1.18, ht * 0.86)
            off_n = np.zeros(nu)
            off_n += 0.006 * float(gauss(sl - 0.045, 0.025)) * np.clip(np.cos(th), 0, 1) * np.clip(pal / max(abs(pal).max(), 1e-6), 0, 1)
            for k in range(4):
                off_n += 0.0022 * float(gauss(sl - 0.104 - FINGER_DS[k], 0.007)) * gauss(cx * hw - FINGER_A[k], 0.007) * (pal < 0)
            if hi:
                p = C[i] + np.outer(cx * hw, N[i]) + np.outer(sy * r_n, B[i])
                for k in range(4):
                    off_n += 0.0011 * gauss(cx * hw - FINGER_A[k] * float(np.clip((sl + 0.01) / 0.124, 0, 1)), 0.0035) * float(sstep(0.01, 0.05, sl) * (1 - sstep(0.09, 0.11, sl))) * (pal < 0)
                off_n += 0.0003 * (fbm(p * 90) - 0.5)
                off_n += -0.0008 * float(gauss(sl, 0.004)) * (pal > 0)
                off_n += -0.0005 * float(gauss(sl - 0.085, 0.003)) * (pal > 0)
            radial = nrm(np.outer(cx * hw, N[i]) + np.outer(sy * r_n, B[i]))
            P[i] = C[i] + np.outer(cx * hw, N[i]) + np.outer(sy * r_n, B[i]) + radial * off_n[:, None]
        P = np.concatenate([P, (C[-1] + T[-1] * 0.003)[None, None, :].repeat(nu, 1)], 0)
        Cx = np.concatenate([C, C[-1:]], 0)

        def palm_w(P_, s=s, H=H):
            rel = P_ - H['W']
            sl = rel @ H['d']
            across = rel @ H['a']
            fore = sstep(0.012, -0.035, sl)
            out_ = {f'Forearm.{s}': fore, f'Hand.{s}': 1 - fore}
            th1 = sstep(0.0, 0.03, sl) * (1 - sstep(0.06, 0.09, sl)) * sstep(0.008, 0.03, across) * 0.55
            out_[f'Hand.{s}'] = out_[f'Hand.{s}'] - th1
            out_[f'Thumb1.{s}'] = th1
            for k in range(4):
                g = sstep(0.095, 0.124, sl) * gauss(across - FINGER_A[k], 0.010) * 0.45
                out_[f'Hand.{s}'] = out_[f'Hand.{s}'] - g
                out_[f'Finger{k + 1}_1.{s}'] = g
            return out_
        mask = None
        if hi:
            mask = np.zeros_like(P)
            mask[..., 2] = 0.8
        out.append(spec(f'palm.{s}', P, 'Skin', pole1=True, inside=Cx[:, None, :].repeat(nu, 1), wfn=palm_w,
                        mask=mask, density=2.4, cage=0.003, ray=0.008))
        # fingers + thumb
        digits = [(f'finger{k + 1}.{s}', H['fingers'][k], [f'Hand.{s}'] + [f'Finger{k + 1}_{g}.{s}' for g in (1, 2, 3)],
                   0.0086 * FINGER_R[k]) for k in range(4)]
        digits.append((f'thumb.{s}', [H['thumb'][0] + (H['thumb'][1] - H['thumb'][0]) * 0.55] + H['thumb'][1:],
                       [f'Thumb1.{s}', f'Thumb2.{s}', f'Thumb3.{s}'], 0.0108))
        for name, pts, names, r0 in digits:
            is_thumb = name.startswith('thumb')
            root = pts[0] - nrm(pts[1] - pts[0]) * (0.016 if not is_thumb else 0.0)
            ctrl = [root] + list(pts)
            path = Path(ctrl)
            L = path.length
            seg = np.cumsum([0] + [np.linalg.norm(pts[k + 1] - pts[k]) for k in range(len(pts) - 1)])
            off = np.linalg.norm(pts[0] - root)
            jt = (off + seg) / L           # joint params (first = knuckle)
            tip_r = r0 * 0.62
            want = [0.0, jt[0]]
            for k in range(len(pts) - 1):
                a0, a1 = jt[k], jt[k + 1]
                if k < len(pts) - 2:
                    want += [a0 + (a1 - a0) * 0.5, a1 - 0.006 / L, a1, a1 + 0.006 / L]
                else:
                    want += [a0 + (a1 - a0) * 0.45, 1 - 1.4 * tip_r / L, 1 - 0.55 * tip_r / L, 1.0]
            ts = np.array(sorted(set(np.round(want, 5))))
            ts = dense_ts(ts, hi, 5)
            nuf = 8 if not hi else 48

            def prof(th, t, C, N, B, jt=jt, r0=r0, L=L, tip_r=tip_r, is_thumb=is_thumb):
                r = r0 * (1 - 0.30 * t) * (1 + 0.28 * float(sstep(jt[0] + 0.004 / L, jt[0] - 0.012 / L, t)))
                for k, jj in enumerate(jt[1:-1]):
                    r *= 1 + 0.20 * float(gauss((t - jj) * L, 0.0065))
                for a0, a1 in zip(jt[:-1], jt[1:]):
                    r *= 1 - 0.08 * float(gauss((t - 0.5 * (a0 + a1)) * L, 0.012))
                r *= 1 - 0.05 * float(gauss((t - jt[0]) * L, 0.01)) * (not is_thumb)
                tipk = float(np.clip((1 - t) * L / tip_r, 0, 1))
                r = r * np.sqrt(max(0.0, 1 - (1 - tipk) ** 2)) if tipk < 1 else r
                dr = np.zeros_like(th)
                dors = np.cos(th)         # N is set to the dorsal side below
                if hi:
                    for jj in jt[1:-1]:
                        dr += -0.00035 * folds((t - jj) * L, 0.0022) * float(gauss((t - jj) * L, 0.005)) * np.clip(dors, 0, 1)
                        dr += -0.0004 * float(gauss((t - jj) * L, 0.0012)) * np.clip(-dors, 0, 1)
                    nail = float(sstep(1 - 0.018 / L, 1 - 0.014 / L, t)) * float(sstep(1.0, 1 - 0.004 / L, t)) * np.clip((dors - 0.45) * 4, 0, 1)
                    dr += 0.0003 * nail
                return r, r * 0.92, dr
            P, C, T, N, B, th = tube(path, ts, nuf, prof, ref=dorsal)
            P[-1] = C[-1]
            mask = None
            if hi:
                mask = np.zeros_like(P)
                tt = ts[:, None]
                dors = np.cos(th)[None, :]
                mask[..., 0] = sstep(1 - 0.019 / L, 1 - 0.014 / L, tt) * np.clip((dors - 0.4) * 4, 0, 1)
                mask[..., 2] = 0.5
            blends = [0.006] * (len(names) - 1)
            out.append(spec(name, P, 'Skin', pole1=True, inside=C[:, None, :].repeat(nuf, 1),
                            wfn=lambda P_, names=names, blends=blends: chain_w(P_, names, blends),
                            mask=mask, density=2.4, cage=0.0025, ray=0.006))
    return out


# ---- tendrils ----------------------------------------------------------------
def part_tendrils(hi):
    out = []
    for k, (ctrl, path) in enumerate(TENDRILS):
        ts = np.linspace(0, 1, 21)
        ts = dense_ts(ts, hi, 5)
        L = path.length
        nu = 6 if not hi else 40

        def prof(th, t, C, N, B, L=L, k=k):
            r = 0.026 * (1 - 0.86 * t) ** 1.15
            r *= 1 + 0.06 * np.sin(t * L / 0.09 * 2 * pi) ** 8
            if t > 0.985:
                r *= np.sqrt(max(0, (1 - t) / 0.015))
            dr = np.zeros_like(th)
            if hi:
                p = C + np.outer(np.cos(th), N) * r + np.outer(np.sin(th), B) * r
                dr += -0.0012 * (r / 0.026) * folds(t * L + 0.004 * np.sin(th * 2), 0.024)
                dr += 0.0007 * (r / 0.026) * (fbm(p * 30) - 0.5)
                dr += -0.0006 * (r / 0.026) * gauss(np.sin(th * 1.5 + t * 20), 0.2)
            return r, r, dr
        P, C, *_ = tube(path, ts, nu, prof, ref=(0, 0, 1), transport=True)
        P[-1] = C[-1]
        names = [f'Tendril{k + 1}_{g + 1}' for g in range(TENDRIL_SEGS)]
        out.append(spec(f'tendril{k + 1}', P, 'Tendril', pole1=True, inside=C[:, None, :].repeat(nu, 1),
                        wfn=lambda P_, names=names: chain_w(P_, names, 0.05), density=0.7, cage=0.004,
                        ray=0.012))
    return out


PART_FNS = [part_torso, part_lapels, part_collar, part_pockets, part_buttons, part_shirt, part_tie,
            part_sleeves, part_trousers, part_shoes, part_head, part_neck, part_hands, part_tendrils]


# --------------------------------------------------------------------------
# grid -> mesh data
# --------------------------------------------------------------------------
def grid_mesh(sp, want_uv):
    P = sp['P']
    rows, cols = P.shape[:2]
    closed = sp['closed']
    nuf = cols if closed else cols - 1
    idx = -np.ones((rows, cols), int)
    V = []
    n = 0
    for i in range(rows):
        if (i == 0 and sp['pole0']) or (i == rows - 1 and sp['pole1']):
            V.append(P[i].mean(0)[None])
            idx[i] = n
            n += 1
        else:
            V.append(P[i])
            idx[i] = np.arange(n, n + cols)
            n += cols
    V = np.concatenate(V, 0)
    F, FUV, FI = [], [], []
    fid = -np.ones((rows - 1, nuf), int)
    for i in range(rows - 1):
        for j in range(nuf):
            j2 = (j + 1) % cols
            q = [(i, j), (i, j2), (i + 1, j2), (i + 1, j)]
            uv = [(j / nuf, i / (rows - 1)), ((j + 1) / nuf, i / (rows - 1)),
                  ((j + 1) / nuf, (i + 1) / (rows - 1)), (j / nuf, (i + 1) / (rows - 1))]
            vv, uu, seen = [], [], set()
            for (a, b), c in zip(q, uv):
                vi = idx[a, b]
                if vi in seen:
                    continue
                seen.add(vi)
                vv.append(vi)
                uu.append(c)
            if len(vv) < 3:
                continue
            fid[i, j] = len(F)
            F.append(vv)
            FUV.append(uu)
            FI.append((i, j))
    # orientation: normals away from the supplied inside points
    ins = sp['inside']
    ins = np.broadcast_to(np.asarray(ins, float), P.shape) if ins is not None else None
    if ins is not None:
        score = 0.0
        for f, (i, j) in zip(F, FI):
            a, b, c = V[f[0]], V[f[1]], V[f[2]]
            nn = np.cross(b - a, c - a)
            score += nn @ (V[f].mean(0) - ins[i, j])
        if score < 0:
            F = [list(reversed(f)) for f in F]
            FUV = [list(reversed(u)) for u in FUV]
    mats = sp['mat']
    if isinstance(mats, str):
        FM = [mats] * len(F)
    else:
        FM = [mats[i, j] for (i, j) in FI]
    out = dict(V=V, F=F, FUV=FUV, FM=FM, FI=FI, idx=idx, fid=fid)
    if want_uv:
        rl = np.linalg.norm(np.diff(np.concatenate([P, P[:, :1]], 1) if closed else P, axis=1), axis=2).sum(1)
        cl = np.linalg.norm(np.diff(P, axis=0), axis=2).sum(0)
        out['size'] = (max(rl.mean(), 1e-3) * sp['density'], max(cl.mean(), 1e-3) * sp['density'])
    return out


def head_slit(md, sp):
    """Split the face along the hidden mouth line: lower lip gets its own vertices."""
    sl = sp['slit']
    i, jf, half = sl['row'], sl['jf'], sl['half']
    idx = md['idx']
    V = list(md['V'])
    dup = {}
    for j in range(jf - half + 1, jf + half):
        dup[j] = len(V)
        V.append(V[idx[i, j]].copy())
    remap = {idx[i, j]: dup[j] for j in dup}
    for j in range(jf - half, jf + half):
        f = md['fid'][i, j]
        md['F'][f] = [remap.get(vi, vi) for vi in md['F'][f]]
    md['V'] = np.array(V)
    md['dup'] = dup
    return md


# --------------------------------------------------------------------------
# mouth interior + teeth (low only; never baked)
# --------------------------------------------------------------------------
def mouth_parts(md, sp):
    sl = sp['slit']
    i, jf, half, th = sl['row'], sl['jf'], sl['half'], sl['th']
    idx, V = md['idx'], md['V']
    wg = sp['wgrid']
    upper = [(idx[i, j], j) for j in range(jf - half, jf + half + 1)]
    lower = [(md['dup'][j], j) for j in range(jf + half - 1, jf - half, -1)]
    loop = upper + lower
    LP = np.array([V[v] for v, _ in loop])
    jaw_lip = head_weights(None, th[[j for _, j in lower]], np.full(len(lower), sl['phm']), sl['phm'], slit=True)['Jaw']
    lw = [0.0] * len(upper) + list(jaw_lip)
    centre = LP.mean(0)
    throat = HC + np.array((0, 0.030, -0.078))
    rings, ws = [LP], [np.array(lw)]
    nup = len(upper)
    for t in (0.3, 0.6, 0.85):
        side = np.array([1.0] * nup + [-1.0] * len(lower))
        tgt = throat + (LP - centre) * 0.45
        R = LP + (tgt - LP) * t
        R[:, 2] += side * 0.013 * sin(pi * min(t * 1.2, 1))
        rings.append(R)
        ws.append(np.array(lw) * (1 - 0.4 * t) + 0.2 * t * (side < 0))
    Vb, Fb, Wb = [], [], []
    m = len(loop)
    for r, w in zip(rings, ws):
        Vb += list(r)
        Wb += list(w)
    Vb.append(throat)
    Wb.append(0.35)
    for k in range(len(rings) - 1):
        for j in range(m):
            a, b = k * m + j, k * m + (j + 1) % m
            Fb.append([a, b, b + m, a + m])
    pole = len(Vb) - 1
    for j in range(m):
        a, b = (len(rings) - 1) * m + j, (len(rings) - 1) * m + (j + 1) % m
        Fb.append([a, b, pole])
    # faces must look into the cavity
    Vb = np.array(Vb)
    axis_pt = (centre + throat) * 0.5
    sc = 0
    for f in Fb:
        nn = np.cross(Vb[f[1]] - Vb[f[0]], Vb[f[2]] - Vb[f[0]])
        sc += nn @ (axis_pt - Vb[f].mean(0))
    if sc < 0:
        Fb = [list(reversed(f)) for f in Fb]
    mouth = dict(V=Vb, F=Fb, FM=['Mouth'] * len(Fb), W=[{'Head': 1 - w, 'Jaw': w} for w in Wb])
    # needle teeth
    rng = np.random.default_rng(7)
    Vt, Ft, Wt = [], [], []

    def tooth(root, down, w, length):
        nrm_out = head_grad((root - HC)[None])[0]
        inward = -nrm_out
        base = root + inward * 0.0055
        tip = base + np.array((0, 0, -length if down else length)) + inward * 0.004
        u = nrm(np.cross(inward, (0, 0, 1.0)))
        r = 0.0021
        b0 = len(Vt)
        for a in (0, 2 * pi / 3, 4 * pi / 3):
            Vt.append(base + u * r * cos(a) + inward * r * sin(a))
        Vt.append(tip)
        Wt.extend([w] * 4)
        for q in range(3):
            f = [b0 + q, b0 + (q + 1) % 3, b0 + 3]
            Ft.append(f if down else f[::-1])
        Ft.append([b0 + 2, b0 + 1, b0] if down else [b0, b0 + 1, b0 + 2])
    for k in range(len(upper) - 1):
        for f in (0.25, 0.75):
            p = LP[k] + (LP[k + 1] - LP[k]) * f
            tooth(p, True, {'Head': 1.0}, rng.uniform(0.012, 0.021))
    for k in range(len(lower) + 1):
        a = LP[nup - 1] if k == 0 else LP[nup + k - 1]
        b = LP[0] if k == len(lower) else LP[nup + k]
        wa = 0.0 if k == 0 else lw[nup + k - 1]
        wb = 0.0 if k == len(lower) else lw[nup + k]
        for f in (0.3, 0.7):
            p = a + (b - a) * f
            w = wa + (wb - wa) * f
            tooth(p, False, {'Head': 1 - w, 'Jaw': w}, rng.uniform(0.009, 0.015))
    teeth = dict(V=np.array(Vt), F=Ft, FM=['Teeth'] * len(Ft), W=Wt)
    return mouth, teeth


# --------------------------------------------------------------------------
# UV packing (shelf packer over all low islands)
# --------------------------------------------------------------------------
def pack(sizes):
    """Skyline bottom-left packer with 90-degree rotation; binary search on the global scale.
    Returns (scale, {island: (x, y, rotated)})."""
    order = sorted(range(len(sizes)), key=lambda k: -max(sizes[k]))
    M = PACK_MARGIN

    def attempt(s):
        sky = [[0.0, 0.0, 1.0]]          # skyline segments: x, y, width
        place = {}
        for k in order:
            best = None
            for rotated in (False, True):
                w, h = sizes[k][::-1] if rotated else sizes[k]
                w, h = w * s + M, h * s + M
                if w > 1:
                    continue
                for i in range(len(sky)):
                    x = sky[i][0]
                    if x + w > 1 + 1e-9:
                        break
                    y, rem, j = 0.0, w, i
                    while rem > 1e-9 and j < len(sky):
                        y = max(y, sky[j][1])
                        rem -= sky[j][2]
                        j += 1
                    if rem > 1e-9 or y + h > 1:
                        continue
                    score = (y + h, x)
                    if best is None or score < best[0]:
                        best = (score, x, y, w, h, rotated)
            if best is None:
                return None
            _, x, y, w, h, rotated = best
            place[k] = (x + M * 0.5, y + M * 0.5, rotated)
            new = []
            for sx, sy, sw in sky:
                if sx + sw <= x + 1e-12 or sx >= x + w - 1e-12:
                    new.append([sx, sy, sw])
                    continue
                if sx < x:
                    new.append([sx, sy, x - sx])
                if sx + sw > x + w:
                    new.append([x + w, sy, sx + sw - x - w])
            new.append([x, y + h, w])
            new.sort()
            merged = [new[0]]
            for seg in new[1:]:
                if abs(seg[1] - merged[-1][1]) < 1e-12:
                    merged[-1][2] += seg[2]
                else:
                    merged.append(seg)
            sky = merged
        return place
    lo, hi = 0.01, 5.0
    best = None
    for _ in range(36):
        mid = 0.5 * (lo + hi)
        p = attempt(mid)
        if p:
            lo, best = mid, (mid, p)
        else:
            hi = mid
    return best


# --------------------------------------------------------------------------
# Blender objects + materials
# --------------------------------------------------------------------------
MATS = {}


def new_mat(name):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except Exception:
        pass
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    bsdf = nt.nodes.new('ShaderNodeBsdfPrincipled')
    nt.links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
    return m, nt, bsdf


class NB:
    """Tiny node-graph helper."""

    def __init__(self, nt):
        self.nt = nt
        tc = nt.nodes.new('ShaderNodeTexCoord')
        self.co = tc.outputs['Object']
        geo = nt.nodes.new('ShaderNodeNewGeometry')
        self.point = geo.outputs['Pointiness']
        at = nt.nodes.new('ShaderNodeAttribute')
        at.attribute_name = 'mask'
        sep = nt.nodes.new('ShaderNodeSeparateColor')
        nt.links.new(at.outputs['Color'], sep.inputs['Color'])
        self.mR, self.mG, self.mB = sep.outputs['Red'], sep.outputs['Green'], sep.outputs['Blue']

    def put(self, sock, v):
        if isinstance(v, bpy.types.NodeSocket):
            self.nt.links.new(v, sock)
        elif isinstance(v, (tuple, list)):
            sock.default_value = tuple(v) + ((1.0,) if len(v) == 3 and len(sock.default_value) == 4 else ())
        else:
            sock.default_value = v

    def math(self, op, a, b=0.0, clamp=False):
        n = self.nt.nodes.new('ShaderNodeMath')
        n.operation = op
        n.use_clamp = clamp
        self.put(n.inputs[0], a)
        self.put(n.inputs[1], b)
        return n.outputs[0]

    def maprange(self, v, a, b, c, d):
        n = self.nt.nodes.new('ShaderNodeMapRange')
        n.clamp = True
        self.put(n.inputs['Value'], v)
        for k, val in zip(('From Min', 'From Max', 'To Min', 'To Max'), (a, b, c, d)):
            n.inputs[k].default_value = val
        return n.outputs['Result']

    def mix(self, fac, a, b, blend='MIX'):
        n = self.nt.nodes.new('ShaderNodeMix')
        n.data_type = 'RGBA'
        n.blend_type = blend
        ins = {s.identifier: s for s in n.inputs}
        self.put(ins['Factor_Float'], fac)
        self.put(ins['A_Color'], a)
        self.put(ins['B_Color'], b)
        return next(s for s in n.outputs if s.identifier == 'Result_Color')

    def noise(self, scale, detail=2.0, rough=0.5, dist=0.0, vec=None):
        n = self.nt.nodes.new('ShaderNodeTexNoise')
        self.put(n.inputs['Vector'], vec if vec is not None else self.co)
        n.inputs['Scale'].default_value = scale
        n.inputs['Detail'].default_value = detail
        n.inputs['Roughness'].default_value = rough
        n.inputs['Distortion'].default_value = dist
        return n.outputs['Fac']

    def voronoi(self, scale):
        n = self.nt.nodes.new('ShaderNodeTexVoronoi')
        self.put(n.inputs['Vector'], self.co)
        n.inputs['Scale'].default_value = scale
        return n.outputs['Distance']

    def bump(self, bsdf, height, distance, strength=1.0):
        n = self.nt.nodes.new('ShaderNodeBump')
        self.put(n.inputs['Height'], height)
        n.inputs['Distance'].default_value = distance
        n.inputs['Strength'].default_value = strength
        self.nt.links.new(n.outputs['Normal'], bsdf.inputs['Normal'])


def veins(g, scale, width):
    n = g.noise(scale, 2.0, 0.5, 0.35)
    return g.maprange(g.math('ABSOLUTE', g.math('SUBTRACT', n, 0.5)), 0.0, width, 1.0, 0.0)


def hi_materials():
    mats = {}
    # skin: pale grey-white, faint blotching and veins, darker in creases
    m, nt, bsdf = new_mat('Hi_Skin')
    g = NB(nt)
    blot = g.maprange(g.noise(7.0, 3.0), 0.35, 0.68, 0.0, 1.0)
    col = g.mix(blot, (0.62, 0.62, 0.635), (0.50, 0.475, 0.48))
    cool = g.maprange(g.noise(3.0, 2.0), 0.4, 0.65, 0.0, 0.5)
    col = g.mix(cool, col, (0.52, 0.56, 0.60))
    fine = g.maprange(g.noise(70.0, 3.0), 0.3, 0.7, 0.9, 1.06)
    col = g.mix(1.0, col, fine, 'MULTIPLY')
    v = veins(g, 16.0, 0.022)
    vs = g.math('MULTIPLY', v, g.math('ADD', g.math('MULTIPLY', g.mB, 0.7), 0.25))
    col = g.mix(g.math('MULTIPLY', vs, 0.55), col, (0.36, 0.40, 0.52))
    v2 = veins(g, 45.0, 0.03)
    col = g.mix(g.math('MULTIPLY', v2, g.math('MULTIPLY', g.mB, 0.3)), col, (0.42, 0.40, 0.50))
    cav = g.maprange(g.point, 0.40, 0.52, 0.62, 1.0)
    col = g.mix(1.0, col, cav, 'MULTIPLY')
    col = g.mix(g.mR, col, (0.30, 0.27, 0.23))
    g.put(bsdf.inputs['Base Color'], col)
    pores = g.maprange(g.voronoi(1300.0), 0.0, 0.35, 0.0, 1.0)
    h = g.math('ADD', g.math('MULTIPLY', pores, 0.55), g.math('MULTIPLY', g.noise(260.0, 3.0), 0.35))
    h = g.math('ADD', h, g.math('MULTIPLY', vs, 0.8))
    g.bump(bsdf, h, 0.00035)
    mats['Skin'] = m
    # suit: near-black wool with mottling, worn edges, dusty hems
    m, nt, bsdf = new_mat('Hi_Suit')
    g = NB(nt)
    mot = g.maprange(g.noise(5.0, 3.0), 0.3, 0.7, 0.82, 1.18)
    col = g.mix(1.0, (0.021, 0.020, 0.022), mot, 'MULTIPLY')
    wool = g.noise(420.0, 2.0)
    col = g.mix(1.0, col, g.maprange(wool, 0.3, 0.7, 0.85, 1.15), 'MULTIPLY')
    edge = g.maprange(g.point, 0.51, 0.60, 0.0, 0.85)
    col = g.mix(edge, col, (0.062, 0.060, 0.064))
    col = g.mix(g.math('MULTIPLY', g.mG, 0.6), col, (0.075, 0.068, 0.058))
    col = g.mix(1.0, col, g.maprange(g.point, 0.40, 0.50, 0.55, 1.0), 'MULTIPLY')
    g.put(bsdf.inputs['Base Color'], col)
    h = g.math('ADD', g.math('MULTIPLY', wool, 0.6), g.math('MULTIPLY', g.noise(1100.0, 1.0), 0.4))
    g.bump(bsdf, h, 0.00028)
    mats['Suit'] = m
    # shirt: off-white, grimy at the edges
    m, nt, bsdf = new_mat('Hi_Shirt')
    g = NB(nt)
    blot = g.maprange(g.noise(9.0, 3.0), 0.4, 0.7, 0.0, 0.6)
    col = g.mix(blot, (0.66, 0.64, 0.585), (0.52, 0.49, 0.42))
    col = g.mix(g.math('MULTIPLY', g.mG, 0.7), col, (0.42, 0.39, 0.32))
    col = g.mix(1.0, col, g.maprange(g.point, 0.42, 0.51, 0.7, 1.0), 'MULTIPLY')
    g.put(bsdf.inputs['Base Color'], col)
    g.bump(bsdf, g.noise(650.0, 2.0), 0.00022)
    mats['Shirt'] = m
    m, nt, bsdf = new_mat('Hi_Tie')
    g = NB(nt)
    col = g.mix(g.maprange(g.noise(30.0, 2.0), 0.3, 0.7, 0.0, 1.0), (0.012, 0.012, 0.015), (0.022, 0.021, 0.026))
    col = g.mix(g.maprange(g.point, 0.51, 0.58, 0.0, 0.6), col, (0.05, 0.05, 0.056))
    g.put(bsdf.inputs['Base Color'], col)
    g.bump(bsdf, g.noise(900.0, 1.0), 0.00015)
    mats['Tie'] = m
    m, nt, bsdf = new_mat('Hi_Shoe')
    g = NB(nt)
    scuff = g.maprange(g.noise(38.0, 3.0), 0.66, 0.74, 0.0, 1.0)
    col = g.mix(g.math('MULTIPLY', scuff, 0.7), (0.011, 0.010, 0.010), (0.045, 0.040, 0.036))
    col = g.mix(g.math('MULTIPLY', g.mG, 0.4), col, (0.05, 0.045, 0.04))
    col = g.mix(g.maprange(g.point, 0.52, 0.6, 0.0, 0.5), col, (0.05, 0.048, 0.046))
    g.put(bsdf.inputs['Base Color'], col)
    g.bump(bsdf, g.math('MULTIPLY', scuff, 0.4), 0.0002)
    mats['Shoe'] = m
    m, nt, bsdf = new_mat('Hi_Tendril')
    g = NB(nt)
    v = veins(g, 30.0, 0.04)
    col = g.mix(g.math('MULTIPLY', v, 0.6), (0.026, 0.023, 0.028), (0.075, 0.06, 0.07))
    col = g.mix(1.0, col, g.maprange(g.point, 0.42, 0.52, 0.5, 1.15), 'MULTIPLY')
    g.put(bsdf.inputs['Base Color'], col)
    h = g.math('ADD', g.math('MULTIPLY', g.noise(220.0, 3.0), 0.6), g.math('MULTIPLY', v, 0.6))
    g.bump(bsdf, h, 0.0004)
    mats['Tendril'] = m
    return mats


FINAL = {  # name: roughness, double-sided
    'Skin': (0.45, False), 'Suit': (0.82, True), 'Shirt': (0.70, False), 'Tie': (0.55, False),
    'Shoe': (0.28, False), 'Tendril': (0.50, False)}
CONST = {'Mouth': ((0.030, 0.004, 0.005), 0.45), 'Teeth': ((0.50, 0.46, 0.36), 0.35)}


def final_materials(col_img, nrm_img):
    out = {}
    for name, (rough, double) in FINAL.items():
        m, nt, bsdf = new_mat('Monster_' + name)
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = col_img
        nt.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
        nt_ = nt.nodes.new('ShaderNodeTexImage')
        nt_.image = nrm_img
        nm = nt.nodes.new('ShaderNodeNormalMap')
        nm.uv_map = 'UVMap'
        nt.links.new(nt_.outputs['Color'], nm.inputs['Color'])
        nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
        bsdf.inputs['Roughness'].default_value = rough
        m.use_backface_culling = not double
        out[name] = m
    for name, (col, rough) in CONST.items():
        m, nt, bsdf = new_mat('Monster_' + name)
        bsdf.inputs['Base Color'].default_value = (*col, 1)
        bsdf.inputs['Roughness'].default_value = rough
        m.use_backface_culling = False
        m.diffuse_color = (*col, 1)
        out[name] = m
    return out


def make_object(name, V, F, FM, mats, FUV=None, W=None, mask=None, smooth=True):
    me = bpy.data.meshes.new(name)
    sizes = np.fromiter((len(f) for f in F), np.int64, len(F))
    starts = np.zeros(len(F), np.int64)
    starts[1:] = np.cumsum(sizes)[:-1]
    me.vertices.add(len(V))
    me.vertices.foreach_set('co', np.asarray(V, np.float32).ravel())
    me.loops.add(int(sizes.sum()))
    me.loops.foreach_set('vertex_index', np.fromiter((v for f in F for v in f), np.int32, int(sizes.sum())))
    me.polygons.add(len(F))
    me.polygons.foreach_set('loop_start', starts.astype(np.int32))
    me.update(calc_edges=True)
    names = []
    for m in FM:
        if m not in names:
            names.append(m)
    for nm_ in names:
        me.materials.append(mats[nm_])
    me.polygons.foreach_set('material_index', [names.index(m) for m in FM])
    me.polygons.foreach_set('use_smooth', [smooth] * len(F))
    if FUV is not None:
        uvl = me.uv_layers.new(name='UVMap')
        uvl.data.foreach_set('uv', np.array([c for uv in FUV for c in uv], np.float32).ravel())
    if mask is not None:
        ca = me.color_attributes.new('mask', 'FLOAT_COLOR', 'POINT')
        m4 = np.concatenate([mask, np.ones((len(mask), 1))], 1)
        ca.data.foreach_set('color', m4.ravel())
    me.validate(clean_customdata=False)
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    if W is not None:
        groups = {}
        for i, w in enumerate(W):
            top = sorted(((k, v) for k, v in w.items() if v > 1e-4), key=lambda kv: -kv[1])[:4]
            tot = sum(v for _, v in top) or 1.0
            for bn, v in top:
                if bn not in groups:
                    groups[bn] = ob.vertex_groups.new(name=bn)
                groups[bn].add([i], v / tot, 'REPLACE')
    return ob


def weights_list(wd, n):
    keys = list(wd.keys())
    arr = np.stack([np.broadcast_to(np.asarray(wd[k], float), (n,)) for k in keys], 1)
    arr = np.clip(arr, 0, None)
    return [dict(zip(keys, row)) for row in arr]


# --------------------------------------------------------------------------
# build meshes + bake
# --------------------------------------------------------------------------
def build_meshes():
    lows, highs, extra = [], [], []
    for fn in PART_FNS:
        lo_specs, hi_specs = fn(False), fn(True)
        assert len(lo_specs) == len(hi_specs), fn.__name__
        for lo, hi in zip(lo_specs, hi_specs):
            md = grid_mesh(lo, True)
            if 'slit' in lo:
                rows, cols = lo['P'].shape[:2]
                md = head_slit(md, lo)
                # vertex weights: per grid vertex (poles take row 0/last)
                W = [None] * len(md['V'])
                idx = md['idx']
                for i in range(rows):
                    for j in range(cols):
                        vi = idx[i, j]
                        if W[vi] is None:
                            W[vi] = {'Head': float(lo['wgrid']['Head'][i, j]), 'Jaw': float(lo['wgrid']['Jaw'][i, j])}
                sl = lo['slit']
                for j, vi in md['dup'].items():
                    w = head_weights(None, np.array([sl['th'][j]]), np.array([sl['phm']]), sl['phm'], slit=True)['Jaw'][0]
                    W[vi] = {'Head': 1 - w, 'Jaw': w}
                for i_ in range(cols):
                    W[idx[sl['row'], i_]] = {'Head': 1.0}
                md['W'] = W
                mouth, teeth = mouth_parts(md, lo)
                extra += [('mouth', mouth), ('teeth', teeth)]
            else:
                md['W'] = weights_list(lo['wfn'](md['V']), len(md['V']))
            hd = grid_mesh(hi, False)
            hmask = None
            if hi['mask'] is not None:
                rows, cols = hi['P'].shape[:2]
                hmask = np.zeros((len(hd['V']), 3))
                for i in range(rows):
                    hmask[hd['idx'][i]] = hi['mask'][i] if len(np.unique(hd['idx'][i])) > 1 else hi['mask'][i].mean(0)
            lows.append((lo, md))
            highs.append((hi, hd, hmask))
    return lows, highs, extra


def setup_cycles(sc):
    sc.render.engine = 'CYCLES'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'METAL'
        prefs.get_devices()
        for d in prefs.devices:
            d.use = True
        sc.cycles.device = 'GPU'
    except Exception as e:
        print('cycles GPU unavailable, using CPU', e)
    sc.cycles.use_denoising = False


def bake_textures(out_dir):
    """Builds every part, bakes the dense copies onto the low parts and returns
    (low objects, mouth/teeth objects)."""
    sc = bpy.context.scene
    lows, highs, extra = build_meshes()
    sizes = [md['size'] for _, md in lows]
    scale, place = pack(sizes)
    print(f'atlas: {len(sizes)} islands, scale {scale:.3f}')
    himats = hi_materials()
    img_n = bpy.data.images.new('bake_normal', TEX, TEX, alpha=False, float_buffer=True)
    img_c = bpy.data.images.new('bake_color', TEX, TEX, alpha=False, float_buffer=True)
    img_a = bpy.data.images.new('bake_ao', TEX, TEX, alpha=False, float_buffer=True)
    img_n.colorspace_settings.name = 'Non-Color'
    for img, fill in ((img_n, (0.5, 0.5, 1.0, 1)), (img_c, (0.02, 0.02, 0.02, 1)), (img_a, (1, 1, 1, 1))):
        img.pixels.foreach_set(np.tile(np.array(fill, np.float32), TEX * TEX))
    bake_mats = {}
    for name in FINAL:
        m, nt, bsdf = new_mat('Bake_' + name)
        tex = nt.nodes.new('ShaderNodeTexImage')
        tex.image = img_n
        nt.nodes.active = tex
        bake_mats[name] = (m, tex)
    low_objs, pairs = [], []
    for k, ((lo, md), (hi, hd, hmask)) in enumerate(zip(lows, highs)):
        ox, oy, rotated = place[k]
        sw, shh = md['size']
        if rotated:
            FUV = [[(ox + (1 - v) * shh * scale, oy + u * sw * scale) for (u, v) in uv] for uv in md['FUV']]
        else:
            FUV = [[(ox + u * sw * scale, oy + v * shh * scale) for (u, v) in uv] for uv in md['FUV']]
        lob = make_object('lo_' + lo['name'], md['V'], md['F'], md['FM'], {n: bake_mats[n][0] for n in FINAL},
                          FUV=FUV, W=md['W'])
        hob = make_object('hi_' + hi['name'], hd['V'], hd['F'], hd['FM'], himats, mask=hmask)
        if lo['name'] == 'head':
            set_slit_normals(lob, md)
        low_objs.append(lob)
        pairs.append((lob, hob, lo['cage'], lo['ray']))
    setup_cycles(sc)
    sc.render.bake.margin = BAKE_MARGIN
    sc.render.bake.use_clear = False
    allobjs = [p[0] for p in pairs] + [p[1] for p in pairs]
    for img, kind in ((img_n, 'NORMAL'), (img_c, 'DIFFUSE')):
        for _, tex in bake_mats.values():
            tex.image = img
        sc.cycles.samples = 4
        for lob, hob, cage, ray in pairs:
            for o in allobjs:
                o.hide_render = o not in (lob, hob)
                o.select_set(False)
            hob.select_set(True)
            lob.select_set(True)
            bpy.context.view_layer.objects.active = lob
            kw = dict(type=kind, use_selected_to_active=True, cage_extrusion=cage, max_ray_distance=ray,
                      margin=BAKE_MARGIN, use_clear=False)
            if kind == 'NORMAL':
                kw['normal_space'] = 'TANGENT'
            else:
                kw['pass_filter'] = {'COLOR'}
            bpy.ops.object.bake(**kw)
        print('baked', kind)
    # AO from the low parts only (they occlude each other: collar on neck, sleeves on torso...)
    for _, tex in bake_mats.values():
        tex.image = img_a
    world = sc.world or bpy.data.worlds.new('BakeWorld')
    sc.world = world
    world.light_settings.distance = 0.22
    sc.cycles.samples = 96
    # tendrils are retracted most of the time: they must not shadow the jacket
    for o in allobjs:
        o.select_set(False)
        o.hide_render = o.name.startswith('hi_') or o.name.startswith('lo_tendril')
    for lob in low_objs:
        lob.select_set(not lob.name.startswith('lo_tendril'))
    bpy.context.view_layer.objects.active = next(o for o in low_objs if o.select_get())
    bpy.ops.object.bake(type='AO', use_selected_to_active=False, margin=BAKE_MARGIN, use_clear=False)
    print('baked AO')
    # compose + save
    buf = np.zeros(TEX * TEX * 4, np.float32)
    img_c.pixels.foreach_get(buf)
    col = buf.reshape(-1, 4)[:, :3].copy()
    img_a.pixels.foreach_get(buf)
    ao = buf.reshape(-1, 4)[:, :1].copy()
    img_n.pixels.foreach_get(buf)
    nr = buf.reshape(-1, 4)[:, :3].copy()
    col = col * (0.18 + 0.82 * ao)
    srgb = np.where(col <= 0.0031308, col * 12.92, 1.055 * np.power(np.clip(col, 0, None), 1 / 2.4) - 0.055)
    col_path = os.path.join(out_dir, 'monster_basecolor.jpg')
    nrm_path = os.path.join(out_dir, 'monster_normal.png')
    save_image('monster_basecolor', srgb, col_path, 'JPEG', 'sRGB')
    # normal map at half resolution keeps the GLB inside its budget
    n2 = nr.reshape(TEX // 2, 2, TEX // 2, 2, 3).mean((1, 3)) * 2 - 1
    n2 = nrm(n2).reshape(-1, 3) * 0.5 + 0.5
    save_image('monster_normal', n2, nrm_path, 'PNG', 'Non-Color', TEX // 2)
    aop = os.path.join(out_dir, 'monster_ao_debug.png')
    save_image('monster_ao_dbg', np.repeat(ao, 3, 1), aop, 'PNG', 'Non-Color')
    for o in [p[1] for p in pairs]:
        bpy.data.objects.remove(o, do_unlink=True)
    for o in low_objs:
        o.hide_render = False
    for img in (img_n, img_c, img_a):
        bpy.data.images.remove(img)
    sc.render.engine = 'BLENDER_EEVEE'
    return low_objs, extra, col_path, nrm_path


def save_image(name, rgb, path, fmt, cs, size=TEX):
    img = bpy.data.images.new(name, size, size, alpha=False, float_buffer=False)
    img.colorspace_settings.name = cs
    px = np.concatenate([np.clip(rgb, 0, 1), np.ones((len(rgb), 1))], 1).astype(np.float32)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = fmt
    if fmt == 'JPEG':
        img.save(filepath=path, quality=88)
    else:
        bpy.context.scene.render.image_settings.compression = 100
        img.save(filepath=path)
    bpy.data.images.remove(img)
    print('saved', path, os.path.getsize(path))


def set_slit_normals(ob, md):
    """Average normals across the mouth split so the closed face shades seamlessly."""
    me = ob.data
    me.update()
    vn = np.zeros((len(me.vertices), 3))
    me.vertices.foreach_get('normal', vn.ravel())
    pos = np.zeros((len(me.vertices), 3))
    me.vertices.foreach_get('co', pos.ravel())
    for j, vi in md['dup'].items():
        d = np.linalg.norm(pos - pos[vi], axis=1)
        d[vi] = 1
        u = int(np.argmin(d))
        n = nrm(vn[u] + vn[vi])
        vn[u] = n
        vn[vi] = n
    me.normals_split_custom_set_from_vertices([tuple(v) for v in vn])


# --------------------------------------------------------------------------
# rig + animation
# --------------------------------------------------------------------------
class Pose(dict):
    def r(self, name, x=0, y=0, z=0):
        c = self.get(name, (0, 0, 0))
        self[name] = (c[0] + x, c[1] + y, c[2] + z)
        return self

    def sym(self, base, x=0, y=0, z=0):
        self.r(base + '.R', x, y, z)
        self.r(base + '.L', x, -y, -z)
        return self

    def side(self, base, s, x=0, y=0, z=0):
        sg = 1 if s == 'R' else -1
        return self.r(f'{base}.{s}', x, y * sg, z * sg)

    def loc(self, x=0, y=0, z=0):
        return self.r('_loc', x, y, z)

    def scale(self, name, v):
        self['S:' + name] = v
        return self


def blend(a, b, t):
    out = Pose()
    for k in set(a) | set(b):
        if k.startswith('S:'):
            out[k] = a.get(k, 1.0) + (b.get(k, 1.0) - a.get(k, 1.0)) * t
        else:
            va, vb = a.get(k, (0, 0, 0)), b.get(k, (0, 0, 0))
            out[k] = tuple(x + (y - x) * t for x, y in zip(va, vb))
    return out


def fingers(P, curl=(6, 10, 8), spread=0.0, s=None, thumb=(0, 0)):
    for side in ((s,) if s else ('R', 'L')):
        for i in range(4):
            fan = (FINGER_A[i] / 0.027) * spread
            # flexion axis for these hands is armature Y (palms face the thighs)
            P.side(f'Finger{i + 1}_1', side, y=-curl[0], z=fan)
            P.side(f'Finger{i + 1}_2', side, y=-curl[1])
            P.side(f'Finger{i + 1}_3', side, y=-curl[2])
        P.side('Thumb2', side, x=thumb[0])
        P.side('Thumb3', side, x=thumb[1])
    return P


def tendrils(P, scale=1.0, mode='rest', t=0.0, amp=1.0):
    for k in range(4):
        sx = 1 if k % 2 == 0 else -1
        root = f'Tendril{k + 1}_1'
        P.scale(root, scale)
        for g in range(TENDRIL_SEGS):
            nm_ = f'Tendril{k + 1}_{g + 1}'
            ph = 2 * pi * t - g * 0.75 + k * 1.3
            if mode == 'run':
                P.r(nm_, x=(8 if g == 0 else 0) + amp * 7 * sin(ph), z=sx * amp * 9 * sin(ph + 0.8))
            elif mode == 'reach':
                if g == 0:
                    P.r(nm_, x=-118 + 6 * sin(ph), z=-sx * (28 if k < 2 else 48))
                else:
                    P.r(nm_, x=-9 + amp * 6 * sin(ph), z=-sx * (6 + 4 * sin(ph + 1)))
    return P


L1 = float(np.linalg.norm(LEG['R'][1] - LEG['R'][0]))
L2 = float(np.linalg.norm(LEG['R'][2] - LEG['R'][1]))
BALL_OFF = np.array((0.155, -0.100))    # (y, z) from ankle to the ball contact
HEEL_OFF = np.array((-0.068, -0.103))
ANKLE_H = 0.105


def rot2(v, a):
    return np.array((v[0] * cos(a) - v[1] * sin(a), v[0] * sin(a) + v[1] * cos(a)))


def leg_ik(P, s, ankle_yz, pitch, toe=0.0):
    """Planar two-bone IK in the Hips frame. ankle_yz in armature space; pitch (deg, toes up +)."""
    hx, hy, hz = P.get('Hips', (0, 0, 0))
    lx, ly, lz = P.get('_loc', (0, 0, 0))
    R = Euler((radians(hx), radians(hy), radians(hz)), 'XYZ').to_matrix()
    HJ = LEG[s][0]
    A = Vector((HJ[0], ankle_yz[0], ankle_yz[1]))
    A = R.inverted() @ (A - Vector(HIPS_HEAD) - Vector((lx, ly, lz))) + Vector(HIPS_HEAD)
    dy, dz = A.y - HJ[1], A.z - HJ[2]
    d = min(np.hypot(dy, dz), (L1 + L2) * 0.9995)
    alpha = np.arctan2(dy, -dz)
    beta = np.arccos(np.clip((L1 * L1 + d * d - L2 * L2) / (2 * L1 * d), -1, 1))
    gamma = np.arccos(np.clip((L1 * L1 + L2 * L2 - d * d) / (2 * L1 * L2), -1, 1))
    th = np.degrees(alpha + beta)
    sh = -np.degrees(pi - gamma)
    P.r(f'Thigh.{s}', x=th)
    P.r(f'Shin.{s}', x=sh)
    P.r(f'Foot.{s}', x=pitch - hx - th - sh)
    P.r(f'Toe.{s}', x=toe)
    return P


def base_pose():
    P = Pose()
    P.r('Spine', x=-5).r('Chest', x=-9).r('Neck', x=-12).r('Head', x=17)
    P.sym('Shoulder', y=4, z=7)
    P.sym('UpperArm', x=17, y=-3).sym('Forearm', x=10).sym('Hand', x=5)
    fingers(P)
    tendrils(P, scale=0.01)
    return P


def standing_legs(P, bend=0.012):
    for s in ('R', 'L'):
        leg_ik(P, s, (0.0, ANKLE_H), 0.0)
    return P


def foot_cycle(q, S, duty, lift, p_hs=12.0, p_to=36.0):
    """In-place foot path for phase q: returns ankle (y, z), pitch, toe bend."""
    def stance(u):
        yref = S / 2 - S * u
        if u < 0.14:
            pitch = p_hs * (1 - float(sstep(0, 0.14, u)))
            heel = np.array((yref + HEEL_OFF[0], 0.0))
            a = heel - rot2(HEEL_OFF, radians(pitch))
            return a, pitch, 0.0
        if u > 0.58:
            pitch = -p_to * float(sstep(0.58, 1.0, u))
            ball = np.array((yref + BALL_OFF[0], 0.0))
            a = ball - rot2(BALL_OFF, radians(pitch))
            return a, pitch, -pitch * 0.9
        return np.array((yref, ANKLE_H)), 0.0, 0.0
    if q < duty:
        return stance(q / duty)
    u = (q - duty) / (1 - duty)
    a0, p0, t0 = stance(1.0)
    a1, p1, _ = stance(0.0)
    e = float(sstep(0, 1, u))
    a = a0 + (a1 - a0) * e
    a[1] += lift * sin(pi * min(1.0, u * 1.08)) ** 0.9
    a[0] -= lift * 0.35 * sin(pi * u) * (1 - u)
    pitch = p0 + (p1 - p0) * float(sstep(0.05, 0.9, u)) + 10 * sin(pi * u)
    return a, pitch, t0 * (1 - float(sstep(0, 0.3, u)))


def hip_heights(S, duty, lift, k, n=240):
    hj = LEG['R'][0][2]
    hs = []
    for i in range(n):
        q = i / n
        m = hj
        for off in (0.0, 0.5):
            a, _, _ = foot_cycle((q + off) % 1, S, duty, lift)
            m = min(m, a[1] + np.sqrt(max(1e-6, (k * (L1 + L2)) ** 2 - a[0] ** 2)))
        hs.append(m)
    hs = np.array(hs)
    ker = np.exp(-np.linspace(-2, 2, 15) ** 2)
    ker /= ker.sum()
    return np.array([sum(hs[(i + j - 7) % n] * ker[j] for j in range(15)) for i in range(n)])


WALK = dict(T=1.6, S=0.95, duty=0.62, lift=0.10, k=0.985)
RUN = dict(T=22 / 30, S=1.75, duty=0.40, lift=0.30, k=0.955)
_HH = {}


def locomotion(t, cfg, run=False):
    T, S, duty, lift = cfg['T'], cfg['S'], cfg['duty'], cfg['lift']
    key = id(cfg)
    if key not in _HH:
        _HH[key] = hip_heights(S, duty, lift, cfg['k'])
    hh = _HH[key]
    q = (t / T) % 1.0
    z_hip = hh[int(round(q * len(hh))) % len(hh)]
    P = base_pose()
    c = cos(2 * pi * q)
    P.loc(x=0.018 * c * (0.4 if run else 1), z=z_hip - LEG['R'][0][2] + (0.03 * sin(4 * pi * q + 0.6) if run else 0))
    P.r('Hips', z=5 * c, y=2.5 * sin(2 * pi * q))
    P.r('Spine', z=-2.5 * c).r('Chest', z=-5 * c)
    P.r('Head', z=6.5 * c, x=1.2 * sin(4 * pi * q))
    if run:
        P.r('Spine', x=-11).r('Chest', x=-13).r('Neck', x=-6).r('Head', x=20)
        P.r('Head', x=3 * sin(4 * pi * q))
    for s, off in (('R', 0.0), ('L', 0.5)):
        a, pitch, toe = foot_cycle((q + off) % 1, S, duty, lift)
        leg_ik(P, s, a, pitch, toe)
        ph = 2 * pi * (q + off)
        if run:
            P.side('UpperArm', s, x=-62 - 14 * cos(ph - 0.3), y=-14, z=-8)
            P.side('Forearm', s, x=14 + 8 * sin(ph))
            P.side('Hand', s, x=-14)
            fingers(P, curl=(-8, 4, 4), spread=8, s=s)
        else:
            P.side('UpperArm', s, x=-11 * cos(ph - 0.5))
            P.side('Forearm', s, x=4 - 5 * cos(ph - 0.9))
            P.side('Hand', s, x=-3 * cos(ph - 1.3))
    if run:
        tendrils(P, scale=1.0, mode='run', t=q, amp=1.0)
    return P


def pose_walk(t):
    return locomotion(t, WALK)


def pose_run(t):
    return locomotion(t, RUN, run=True)


def pose_idle(t, T=6.0):
    P = base_pose()
    standing_legs(P)
    b = sin(2 * pi * t / 3.0)
    P.r('Chest', x=1.4 * b).r('Spine', x=0.5 * b).sym('Shoulder', y=-0.8 * b)
    P.loc(x=0.008 * sin(2 * pi * t / T))
    P.r('Hips', y=-1.0 * sin(2 * pi * t / T))
    standing_legs_fix(P)
    # the slow head tilt: lean over, hold, a small snap, ease back
    tilt = float(sstep(0.4, 2.4, t)) * (1 - float(sstep(4.3, 5.8, t)))
    P.r('Head', y=19 * tilt, z=-6 * tilt, x=-3 * tilt).r('Neck', y=5 * tilt)
    snap = float(sstep(3.30, 3.36, t)) * (1 - float(sstep(3.9, 4.5, t)))
    P.r('Head', y=5 * snap, x=4 * snap)
    for i in range(4):
        w = 4 * sin(2 * pi * t / T + i * 0.9)
        P.side(f'Finger{i + 1}_1', 'R', y=-w).side(f'Finger{i + 1}_2', 'R', y=-w * 0.8)
        P.side(f'Finger{i + 1}_1', 'L', y=w * 0.7)
    tw = float(sstep(2.0, 2.06, t)) * (1 - float(sstep(2.2, 2.5, t)))
    P.side('Finger2_1', 'L', y=-18 * tw).side('Finger2_2', 'L', y=-22 * tw)
    return P


def standing_legs_fix(P):
    for s in ('R', 'L'):
        for b in ('Thigh', 'Shin', 'Foot', 'Toe'):
            P.pop(f'{b}.{s}', None)
    for s in ('R', 'L'):
        leg_ik(P, s, (0.0, ANKLE_H), 0.0)
    return P


STARE_KEYS = [(0.0, 0, 0, 0), (1.10, 7, -2, 0), (2.30, -3, 1, 4), (3.35, 4, 3, -2)]


def pose_stare(t, T=4.0):
    P = base_pose()
    P.r('Head', x=-4).r('Neck', x=3)
    standing_legs(P)
    keys = STARE_KEYS + [(T - 0.07, *STARE_KEYS[0][1:])]
    cur = keys[0][1:]
    for (_, *v0), (t1, *v1) in zip(keys, keys[1:]):
        if t >= t1:
            k = float(sstep(0, 0.06, t - t1))
            cur = tuple(a + (b - a) * k for a, b in zip(v0, v1))
    P.r('Head', y=cur[0], z=cur[1], x=cur[2])
    j = float(sstep(1.8, 1.83, t)) * (1 - float(sstep(1.9, 2.0, t)))
    P.side('Finger1_1', 'R', y=20 * j).side('Finger1_2', 'R', y=20 * j)
    return P


def lunge_keys():
    rest = pose_idle(0.0)
    back = base_pose()
    back.loc(z=0.03, y=-0.05)
    back.r('Spine', x=6).r('Chest', x=6).r('Head', x=-6, y=10)
    back.sym('UpperArm', x=-12, y=-12).sym('Forearm', x=24)
    fingers(back, curl=(20, 30, 30))
    tendrils(back, scale=0.6, mode='reach', amp=0.5)
    standing_legs(back)
    thrust = base_pose()
    thrust.loc(z=-0.07, y=0.17)
    thrust.r('Spine', x=-7).r('Chest', x=-11).r('Neck', x=-2).r('Head', x=12, y=22, z=-8)
    thrust.r('Jaw', x=-50)
    thrust.sym('Shoulder', z=-8, y=-6).sym('UpperArm', x=98, y=-10, z=-12).sym('Forearm', x=-4).sym('Hand', x=-16)
    fingers(thrust, curl=(-14, 8, 18), spread=16, thumb=(-10, -10))
    tendrils(thrust, scale=1.0, mode='reach')
    leg_ik(thrust, 'R', (0.30, 0.15), 4)
    leg_ik(thrust, 'L', (-0.28, ANKLE_H + 0.02), -18, 18)
    return rest, back, thrust


def pose_lunge(t):
    rest, back, thrust = LUNGE_KEYS
    if t < 0.18:
        P = blend(rest, back, float(sstep(0, 0.18, t)))
    elif t < 0.36:
        k = (t - 0.18) / 0.18
        P = blend(back, thrust, 1 - (1 - k) ** 3)
    else:
        P = Pose(thrust)
        h = (t - 0.36) / 0.54
        P.r('Jaw', x=-10 * float(sstep(0, 1, h)))
        P.r('Head', y=2.5 * sin(t * 2 * pi * 17), x=1.8 * sin(t * 2 * pi * 23))
        for k in range(4):
            for g in range(1, TENDRIL_SEGS):
                P.r(f'Tendril{k + 1}_{g + 1}', x=3 * sin(2 * pi * t * 3 - g * 0.8 + k))
        for s in ('R', 'L'):
            for i in range(4):
                P.side(f'Finger{i + 1}_2', s, y=-4 * sin(t * 2 * pi * 13 + i))
    return P


LUNGE_KEYS = None


def build_rig(body, mouth_objs):
    global LUNGE_KEYS
    LUNGE_KEYS = lunge_keys()
    sc = bpy.context.scene
    arm_data = bpy.data.armatures.new('MonsterRig')
    arm = bpy.data.objects.new('Monster', arm_data)
    sc.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    for name, (h, t, _) in BONES.items():
        eb = arm_data.edit_bones.new(name)
        eb.head, eb.tail, eb.roll = Vector(h), Vector(t), 0.0
    for name, (_, _, parent) in BONES.items():
        if parent:
            arm_data.edit_bones[name].parent = arm_data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    arm_data.display_type = 'STICK'
    body.parent = arm
    mod = body.modifiers.new('Armature', 'ARMATURE')
    mod.object = arm
    rest_q = {b.name: b.matrix_local.to_quaternion() for b in arm_data.bones}

    def to_local(name, e):
        R = rest_q[name]
        qw = Euler((radians(e[0]), radians(e[1]), radians(e[2])), 'XYZ').to_quaternion()
        return R.inverted() @ qw @ R

    arm.animation_data_create()
    for name, dur, fn in (('Idle', 6.0, pose_idle), ('Walk', WALK['T'], pose_walk), ('Run', RUN['T'], pose_run),
                          ('Stare', 4.0, pose_stare), ('Lunge', 0.9, pose_lunge)):
        act = bpy.data.actions.new(name)
        act.use_fake_user = True
        arm.animation_data.action = act
        prev = {}
        nf = round(dur * FPS)
        for f in range(nf + 1):
            P = fn(f / FPS)
            for pb in arm.pose.bones:
                q = to_local(pb.name, P.get(pb.name, (0, 0, 0)))
                if pb.name in prev and prev[pb.name].dot(q) < 0:
                    q.negate()
                prev[pb.name] = q
                pb.rotation_quaternion = q
                pb.keyframe_insert('rotation_quaternion', frame=f)
                if pb.name.startswith('Tendril') and pb.name.endswith('_1'):
                    sv = P.get('S:' + pb.name, 1.0)
                    pb.scale = Vector((sv, sv, sv))
                    pb.keyframe_insert('scale', frame=f)
            hips = arm.pose.bones['Hips']
            hips.location = rest_q['Hips'].inverted() @ Vector(P.get('_loc', (0, 0, 0)))
            hips.keyframe_insert('location', frame=f)
        act.use_frame_range = True
        act.frame_start, act.frame_end = 0, nf
        track = arm.animation_data.nla_tracks.new()
        track.name = name
        track.strips.new(name, 0, act)
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.rotation_quaternion = Quaternion()
        pb.location = Vector()
        pb.scale = Vector((1, 1, 1))
    return arm


def build(out_dir):
    """Build the textured, rigged, animated monster. Returns the armature object 'Monster'."""
    low_objs, extra, col_path, nrm_path = bake_textures(out_dir)
    col_img = bpy.data.images.load(col_path)
    nrm_img = bpy.data.images.load(nrm_path)
    nrm_img.colorspace_settings.name = 'Non-Color'
    mats = final_materials(col_img, nrm_img)
    extra_objs = []
    for name, md in extra:
        extra_objs.append(make_object('lo_' + name, md['V'], md['F'], md['FM'], mats, W=md['W']))
    # swap bake materials for the final ones by slot name
    for ob in low_objs:
        for slot in ob.material_slots:
            slot.material = mats[slot.material.name.replace('Bake_', '')]
    bpy.ops.object.select_all(action='DESELECT')
    for ob in low_objs + extra_objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = low_objs[0]
    bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = body.data.name = 'Monster_Body'
    arm = build_rig(body, None)
    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    print(f'MONSTER: {len(body.data.vertices)} verts, {tris} tris, {len(arm.data.bones)} bones')
    return arm


# --------------------------------------------------------------------------
# preview renders
# --------------------------------------------------------------------------
def render_previews(arm, out_dir, hide=()):
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.film_transparent = False
    try:
        sc.view_settings.view_transform = 'AgX'
        sc.view_settings.look = 'AgX - Medium High Contrast'
    except TypeError:
        pass
    try:
        sc.eevee.taa_render_samples = 48
    except AttributeError:
        pass
    world = bpy.data.worlds.new('PreviewWorld')
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    sc.world = world
    for o in hide:
        for c in [o] + list(o.children_recursive):
            c.hide_render = True
    made = []

    def mesh(name, verts, faces, col, rough=0.9):
        me = bpy.data.meshes.new(name)
        me.from_pydata(verts, [], faces)
        m, nt, bsdf = new_mat(name + 'Mat')
        bsdf.inputs['Base Color'].default_value = (*col, 1)
        bsdf.inputs['Roughness'].default_value = rough
        me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        sc.collection.objects.link(ob)
        made.append(ob)
        return ob

    floor = mesh('PvFloor', [(-30, -30, 0), (30, -30, 0), (30, 30, 0), (-30, 30, 0)], [(0, 1, 2, 3)], (0.05, 0.05, 0.05))
    walls = [mesh('PvWallL', [(-2, -30, 0), (-2, 30, 0), (-2, 30, 4), (-2, -30, 4)], [(0, 1, 2, 3)], (0.07, 0.065, 0.06)),
             mesh('PvWallR', [(2, -30, 0), (2, -30, 4), (2, 30, 4), (2, 30, 0)], [(0, 1, 2, 3)], (0.07, 0.065, 0.06)),
             mesh('PvCeil', [(-2, -30, 4), (-2, 30, 4), (2, 30, 4), (2, -30, 4)], [(0, 1, 2, 3)], (0.04, 0.04, 0.04))]

    lights = []

    def light(kind, name, loc, target, energy, color=(1, 1, 1), size=1.0, spot=None):
        ld = bpy.data.lights.new(name, kind)
        ld.energy, ld.color = energy, color
        if kind == 'AREA':
            ld.size = size
        if kind == 'SPOT':
            ld.spot_size, ld.spot_blend = spot
            ld.shadow_soft_size = 0.03
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(lo)
        lights.append(lo)
        return lo

    def clear_lights():
        for lo in lights:
            bpy.data.objects.remove(lo, do_unlink=True)
        lights.clear()

    def studio():
        clear_lights()
        bg.inputs['Color'].default_value = (0.035, 0.037, 0.042, 1)
        bg.inputs['Strength'].default_value = 1.0
        for w in walls:
            w.hide_render = True
        light('AREA', 'Key', (-2.0, 4.0, 3.6), (0, 0, 1.7), 900, (1.0, 0.9, 0.8), 1.5)
        light('AREA', 'Fill', (3.0, 3.0, 1.4), (0, 0, 1.3), 160, (0.6, 0.7, 1.0), 2.0)
        light('AREA', 'Rim', (1.0, -3.4, 3.6), (0, 0, 2.0), 1100, (0.7, 0.8, 1.0), 1.0)

    def gamelight(cam_loc, aim, energy):
        clear_lights()
        bg.inputs['Color'].default_value = (0.004, 0.0045, 0.006, 1)
        for w in walls:
            w.hide_render = False
        light('SPOT', 'Flash', cam_loc, aim, energy, (0.86, 0.92, 1.0), spot=(radians(38), 0.45))

    cd = bpy.data.cameras.new('PvCam')
    cam = bpy.data.objects.new('PvCam', cd)
    sc.collection.objects.link(cam)
    made.append(cam)
    sc.camera = cam
    cd.clip_start = 0.02

    def pose(action, frame):
        ad = arm.animation_data
        for tr in ad.nla_tracks:
            tr.mute = True
        ad.action = bpy.data.actions[action]
        sc.frame_set(frame)
        bpy.context.view_layer.update()

    def head_pos():
        pb = arm.pose.bones['Head']
        return arm.matrix_world @ pb.head

    def shoot(name, loc, target, lens=50, res_=(700, 1000)):
        cam.location = loc
        cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        cd.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = res_
        sc.render.filepath = os.path.join(out_dir, name)
        bpy.ops.render.render(write_still=True)
        print('RENDERED', sc.render.filepath)

    studio()
    pose('Idle', 0)
    shoot('monster_front.png', (0, 7.0, 1.45), (0, 0, 1.38), lens=45)
    shoot('monster_side.png', (7.0, 0.0, 1.45), (0, 0, 1.38), lens=45)
    shoot('monster_34.png', (4.6, 4.8, 1.9), (0, 0, 1.38), lens=45)
    shoot('monster_back.png', (-3.0, -5.4, 2.2), (0, 0, 1.6), lens=45)
    pose('Walk', 12)
    shoot('monster_walk.png', (6.0, 1.6, 1.4), (0, 0, 1.3), lens=45)
    pose('Run', 5)
    shoot('monster_run.png', (6.0, 1.6, 1.4), (0, 0, 1.3), lens=45)
    pose('Lunge', 14)
    shoot('monster_lunge_side.png', (5.0, 2.5, 1.6), (0, 0.3, 1.5), lens=45)
    pose('Idle', 0)
    hand = arm.matrix_world @ arm.pose.bones['Hand.R'].tail
    shoot('monster_hands.png', hand + Vector((0.42, 0.30, 0.06)), hand + Vector((0, 0, -0.03)), lens=55, res_=(900, 900))
    hc = head_pos() + Vector((0, 0.03, 0.12))
    shoot('monster_face_studio.png', hc + Vector((0.28, 0.85, 0.0)), hc, lens=70, res_=(800, 800))
    # how the player sees it: black corridor, a single cool flashlight from 1.7 m
    pose('Stare', 0)
    for dist, energy in ((6.0, 900), (15.0, 4200)):
        loc = (0.25, dist, 1.7)
        gamelight(loc, (0, 0, 1.7), energy)
        shoot(f'monster_game_{int(dist)}m.png', loc, (0, 0, 1.55), lens=32, res_=(960, 720))
    hc = head_pos() + Vector((0, 0.03, 0.12))
    loc = hc + Vector((0.15, 0.9, -0.22))
    gamelight(loc, hc, 9)
    shoot('monster_face.png', loc, hc, lens=55, res_=(800, 800))
    # jumpscare POV: the game puts the camera 0.8 m in front of the head, 0.18 m below it
    pose('Lunge', 0)
    h0 = head_pos()
    cam_loc = Vector((h0.x + 0.06, h0.y + 0.8, h0.z + 0.06 - 0.18))
    pose('Lunge', 14)
    hp = head_pos() + Vector((0, 0, 0.06))
    gamelight(cam_loc, hp, 4)
    shoot('monster_lunge_pov.png', cam_loc, hp, lens=24, res_=(960, 720))
    pose('Lunge', 20)
    hp = head_pos() + Vector((0, 0, 0.06))
    shoot('monster_lunge_pov_late.png', cam_loc, hp, lens=24, res_=(960, 720))
    eye = Vector((h0.x, h0.y + 0.6 + 0.34, 1.7))
    gamelight(eye, hp, 6)
    shoot('monster_lunge_eye.png', eye, hp, lens=24, res_=(960, 720))
    for o in made:
        bpy.data.objects.remove(o, do_unlink=True)
    clear_lights()
    for o in hide:
        for c in [o] + list(o.children_recursive):
            c.hide_render = False
    arm.animation_data.action = None
    for tr in arm.animation_data.nla_tracks:
        tr.mute = False
