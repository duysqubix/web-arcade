"""Procedural asset builder for games/maze.

Run:  blender -b --python games/maze/tools/build_assets.py [-- --preview]
Builds every asset from an empty scene and writes tools/out/maze_assets.glb.
The monster lives in monster.py (baked textures, rig, clips); the props are here.
With --preview it also renders PNG previews into tools/out/.

Modelling happens in Blender space (Z up, characters face +Y); the glTF exporter
maps that to three.js Y up / forward -Z.
"""
import math
import os
import random
import sys
from math import cos, exp, pi, radians, sin

import bpy
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import monster as slender  # noqa: E402

random.seed(1337)
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
GLB = os.path.join(OUT, 'maze_assets.glb')
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
PREVIEW = '--preview' in ARGV
FPS = 30


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def lerp(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def rnd(a, b):
    return random.uniform(a, b)


# --------------------------------------------------------------------------
# Scene + materials
# --------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
os.makedirs(OUT, exist_ok=True)
SCENE = bpy.context.scene
SCENE.render.fps = FPS

# Linear-space palette.
IRON = (0.032, 0.030, 0.028)
RUST = (0.13, 0.045, 0.014)
WOOD = (0.085, 0.048, 0.024)
STONE = (0.10, 0.096, 0.090)
MORTAR = (0.035, 0.033, 0.030)
BONE = (0.36, 0.31, 0.22)
WAX = (0.42, 0.37, 0.27)

MATS = {}


def material(name, rough, metal=0.0, color=(1, 1, 1), vc=True, emission=None,
             strength=1.0, double=False):
    m = bpy.data.materials.new(name)
    try:
        m.use_nodes = True
    except AttributeError:
        pass
    nt = m.node_tree
    bsdf = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = rough
    bsdf.inputs['Metallic'].default_value = metal
    if vc:
        node = nt.nodes.new('ShaderNodeVertexColor')
        node.layer_name = 'Color'
        nt.links.new(node.outputs['Color'], bsdf.inputs['Base Color'])
    if emission:
        bsdf.inputs['Emission Color'].default_value = (*emission, 1)
        bsdf.inputs['Emission Strength'].default_value = strength
    m.use_backface_culling = not double
    m.diffuse_color = (*color, 1)
    MATS[name] = m
    return m


material('Iron', 0.72, metal=0.75, color=IRON)
material('Wood', 0.9, color=WOOD)
material('Stone', 0.95, color=STONE)
material('Bone', 0.7, color=BONE)
material('Wax', 0.6, color=WAX)
material('Flame', 0.5, color=(1.0, 0.55, 0.18), vc=False,
         emission=(1.0, 0.55, 0.18), strength=6.0)
material('RelicGlow', 0.3, color=(0.9, 0.12, 0.03), vc=False,
         emission=(1.0, 0.18, 0.04), strength=5.0)


def tint(base, var=0.12, k=1.0):
    f = k * (1 + rnd(-var, var))
    return tuple(clamp(c * f, 0, 1) for c in base)


def mixc(a, b, t):
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def rusty(p=None):
    return tint(mixc(IRON, RUST, random.random() ** 2 * 0.75), 0.15)


# --------------------------------------------------------------------------
# Mesh builder
# --------------------------------------------------------------------------
class MB:
    def __init__(self):
        self.v, self.w, self.c = [], [], []
        self.f, self.fm, self.fs = [], [], []

    def vert(self, co, w=None, col=(1, 1, 1)):
        self.v.append(Vector(co))
        self.w.append(w or {})
        self.c.append(tuple(col))
        return len(self.v) - 1

    def face(self, idx, mat, smooth=True):
        out = []
        for i in idx:
            if not out or out[-1] != i:
                out.append(i)
        if len(out) > 1 and out[0] == out[-1]:
            out.pop()
        if len(set(out)) < 3:
            return
        self.f.append(out)
        self.fm.append(mat)
        self.fs.append(smooth)

    def xform(self, M, start=0):
        for i in range(start, len(self.v)):
            self.v[i] = M @ self.v[i]


def colr(col, p):
    if col is None:
        return (1, 1, 1)
    return col(p) if callable(col) else col


def bridge(mb, rings, mat, smooth, closed=False):
    m = len(rings)
    for i in range(m if closed else m - 1):
        A, B = rings[i], rings[(i + 1) % m]
        n = max(len(A), len(B))
        if n == 1:
            continue
        for k in range(n):
            k2 = (k + 1) % n
            mb.face([A[k % len(A)], A[k2 % len(A)], B[k2 % len(B)], B[k % len(B)]],
                    mat, smooth)


def tube(mb, pts, radii, n, mat, wfn=None, col=None, ref=(1, 0, 0), cap0=False,
         cap1=False, closed=False, smooth=True, phase=0.0, jag=None):
    """Generalised cylinder along a polyline (parallel-transport frames).
    radii: scalar or (rx, ry); 0 collapses to a point. jag: {ring_idx: [offsets along T]}"""
    pts = [Vector(p) for p in pts]
    m = len(pts)
    ref = Vector(ref)
    rings, U = [], None
    for i, p in enumerate(pts):
        if closed:
            T = pts[(i + 1) % m] - pts[(i - 1) % m]
        elif i == 0:
            T = pts[1] - p
        elif i == m - 1:
            T = p - pts[i - 1]
        else:
            T = pts[i + 1] - pts[i - 1]
        T.normalize()
        if U is None:
            U = ref - T * ref.dot(T)
            if U.length < 1e-5:
                U = Vector((0, 1, 0)) - T * T.y
        else:
            U = U - T * U.dot(T)
        U.normalize()
        W = T.cross(U)
        r = radii[i]
        rx, ry = (r, r) if isinstance(r, (int, float)) else r
        if rx <= 1e-6 and ry <= 1e-6:
            rings.append([mb.vert(p, wfn(i, p) if wfn else None, colr(col, p))])
            continue
        ring = []
        for k in range(n):
            a = 2 * pi * k / n + phase
            co = p + U * (cos(a) * rx) + W * (sin(a) * ry)
            if jag and i in jag:
                co = co + T * jag[i][k]
            ring.append(mb.vert(co, wfn(i, co) if wfn else None, colr(col, co)))
        rings.append(ring)
    bridge(mb, rings, mat, smooth, closed)
    if cap0 and len(rings[0]) > 2:
        mb.face(list(reversed(rings[0])), mat, smooth)
    if cap1 and len(rings[-1]) > 2:
        mb.face(rings[-1], mat, smooth)
    return rings


def lathe(mb, prof, n, mat, M=Matrix(), wfn=None, col=None, smooth=True, sx=1.0, sy=1.0):
    """Revolve [(r, z)] around local Z. Profile order bottom-centre -> out -> up -> in."""
    rings = []
    for r, z in prof:
        if r <= 1e-6:
            p = M @ Vector((0, 0, z))
            rings.append([mb.vert(p, wfn(p) if wfn else None, colr(col, p))])
            continue
        ring = []
        for k in range(n):
            a = 2 * pi * k / n
            p = M @ Vector((r * cos(a) * sx, r * sin(a) * sy, z))
            ring.append(mb.vert(p, wfn(p) if wfn else None, colr(col, p)))
        rings.append(ring)
    bridge(mb, rings, mat, smooth)
    return rings


HEX_FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]


def hexa(mb, vs, mat, col=None, w=None, var=0.06, skip=()):
    base = colr(col, vs[0])
    idx = [mb.vert(v, w, tint(base, var)) for v in vs]
    for fi, f in enumerate(HEX_FACES):
        if fi not in skip:
            mb.face([idx[i] for i in f], mat, smooth=False)
    return idx


def box(mb, c, s, mat, col=None, M=Matrix(), w=None, var=0.06):
    c = Vector(c)
    hx, hy, hz = s[0] / 2, s[1] / 2, s[2] / 2
    vs = [M @ (c + Vector((sx * hx, sy * hy, sz * hz)))
          for sx, sy, sz in [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
                             (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]]
    return hexa(mb, vs, mat, col, w, var)


def make_obj(mb, name, parent=None, loc=(0, 0, 0)):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in mb.v], [], mb.f)
    names = []
    for m in mb.fm:
        if m not in names:
            names.append(m)
    for nm in names:
        me.materials.append(MATS[nm])
    me.polygons.foreach_set('material_index', [names.index(m) for m in mb.fm])
    me.polygons.foreach_set('use_smooth', mb.fs)
    ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'POINT')
    flat = []
    for c in mb.c:
        flat += [c[0], c[1], c[2], 1.0]
    ca.data.foreach_set('color', flat)
    me.color_attributes.active_color = ca
    me.color_attributes.render_color_index = 0
    me.validate(clean_customdata=False)
    me.update()
    ob = bpy.data.objects.new(name, me)
    SCENE.collection.objects.link(ob)
    ob.location = loc
    if parent:
        ob.parent = parent
    groups = {}
    for i, w in enumerate(mb.w):
        if not w:
            continue
        top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
        tot = sum(v for _, v in top) or 1.0
        for bn, v in top:
            if bn not in groups:
                groups[bn] = ob.vertex_groups.new(name=bn)
            groups[bn].add([i], v / tot, 'REPLACE')
    return ob


# --------------------------------------------------------------------------
# PROPS
# --------------------------------------------------------------------------
def build_sconce():
    mb = MB()
    box(mb, (0, 0.008, 0.0), (0.09, 0.016, 0.32), 'Iron', rusty)
    for z in (0.12, -0.12):
        lathe(mb, [(0, 0), (0.008, 0), (0.006, 0.006), (0, 0.008)], 6, 'Iron',
              Matrix.Translation((0, 0.016, z)) @ Matrix.Rotation(radians(-90), 4, 'X'), col=rusty)
    lathe(mb, [(0, 0), (0.02, 0), (0, 0.05)], 6, 'Iron',
          Matrix.Translation((0, 0.008, 0.16)), col=rusty)
    tube(mb, [(0, 0.016, -0.07), (0, 0.07, -0.105), (0, 0.14, -0.09), (0, 0.19, -0.035)],
         [0.009] * 4, 6, 'Iron', col=rusty)
    c = Vector((0, 0.19, 0))
    T = Matrix.Translation(c)
    lathe(mb, [(0, -0.09), (0.006, -0.06), (0.012, -0.035), (0.03, -0.03), (0.06, -0.004),
               (0.062, 0.004), (0.05, -0.006), (0.02, -0.018), (0, -0.018)], 10, 'Iron', T, col=rusty)
    lathe(mb, [(0, -0.018), (0.019, -0.018), (0.019, 0.07), (0.021, 0.085), (0.016, 0.1),
               (0.006, 0.102), (0, 0.098)], 10, 'Wax', T, col=lambda p: tint(WAX, 0.08))
    for k in range(4):
        a = 2 * pi * k / 4 + pi / 4
        d = Vector((cos(a), sin(a), 0))
        tube(mb, [c + d * 0.055 + Vector((0, 0, 0.0)), c + d * 0.07 + Vector((0, 0, 0.09)),
                  c + d * 0.03 + Vector((0, 0, 0.19))], [0.0045] * 3, 4, 'Iron', col=rusty)
    ring = [c + Vector((0.03 * cos(a), 0.03 * sin(a), 0.19)) for a in [2 * pi * k / 8 for k in range(8)]]
    tube(mb, ring, [0.005] * 8, 4, 'Iron', col=rusty, ref=(0, 0, 1), closed=True)
    lathe(mb, [(0, 0.185), (0.032, 0.19), (0.012, 0.215), (0.006, 0.25), (0, 0.27)], 8, 'Iron',
          T, col=rusty)
    root = make_obj(mb, 'Prop_Sconce')
    fm = MB()
    lathe(fm, [(0, 0), (0.008, 0.006), (0.011, 0.016), (0.007, 0.03), (0, 0.048)], 8, 'Flame',
          Matrix.Translation((0, 0, -0.012)))
    make_obj(fm, 'Sconce_Flame', parent=root, loc=c + Vector((0, 0, 0.115)))
    return root


ARCH_R, ARCH_ZC, ARCH_T = 2.456, 1.094, 0.42


def build_gate():
    mb = MB()
    D = 0.25

    def stone(p=None):
        return tint(STONE, 0.25)

    # pillars: mortar core + blocks
    for sx in (1, -1):
        box(mb, (sx * 1.81, 0, 1.5), (0.36, 2 * D - 0.03, 3.0), 'Stone', MORTAR)
        box(mb, (sx * 1.79, 0, 0.15), (0.42, 2 * D + 0.06, 0.3), 'Stone', stone)
        z = 0.3
        for course in range(6):
            h = 0.44
            inset = rnd(-0.012, 0.012)
            box(mb, (sx * (1.81 + inset * 0.5), rnd(-0.01, 0.01), z + h / 2),
                (0.37 - 0.012, 2 * D + inset, h - 0.014), 'Stone', stone)
            z += h
    # arch: voussoirs over a mortar band
    a0 = math.atan2(2.94 - ARCH_ZC, 1.62)
    N = 9

    def arch_pt(a, r, y):
        return Vector((r * cos(a), y, ARCH_ZC + r * sin(a)))

    for i in range(N):
        aa = lerp(a0, pi - a0, i / N)
        ab = lerp(a0, pi - a0, (i + 1) / N)
        for core in (True, False):
            g = 0 if core else 0.004
            r0 = ARCH_R + (0.006 if core else 0)
            r1 = ARCH_R + ARCH_T - (0.006 if core else 0)
            dd = D - (0.012 if core else 0) + (0.03 if (not core and i == N // 2) else 0)
            if not core and i == N // 2:
                r1 += 0.03
            vs = [arch_pt(ab - g, r0, -dd), arch_pt(aa + g, r0, -dd), arch_pt(aa + g, r0, dd),
                  arch_pt(ab - g, r0, dd), arch_pt(ab - g, r1, -dd), arch_pt(aa + g, r1, -dd),
                  arch_pt(aa + g, r1, dd), arch_pt(ab - g, r1, dd)]
            hexa(mb, vs, 'Stone', MORTAR if core else stone, var=0.04)
    for sx in (1, -1):
        box(mb, (sx * 1.81, 0, 3.4), (0.38, 2 * D - 0.01, 0.92), 'Stone', stone)
        box(mb, (sx * 1.3, 0, 3.66), (0.68, 2 * D - 0.02, 0.4), 'Stone', stone)
    box(mb, (0, 0, 3.92), (4.0, 2 * D + 0.06, 0.16), 'Stone', stone)
    root = make_obj(mb, 'Prop_ExitGate')

    gb = MB()
    nb = 21
    for k in range(nb):
        x = lerp(-1.55, 1.55, k / (nb - 1))
        top = ARCH_ZC + math.sqrt(ARCH_R ** 2 - x * x) + 0.25
        col = rusty()
        hexa(gb, [Vector(v) for v in [(x - .018, -.018, .13), (x + .018, -.018, .13), (x + .018, .018, .13),
                                      (x - .018, .018, .13), (x - .018, -.018, top), (x + .018, -.018, top),
                                      (x + .018, .018, top), (x - .018, .018, top)]],
             'Iron', lambda p: tint(mixc(IRON, RUST, random.random() * 0.6), 0.2), skip=(0,))
        lathe(gb, [(0, 0.0), (0.03, 0.13), (0, 0.135)], 4, 'Iron',
              Matrix.Translation((x, 0, 0)) @ Matrix.Rotation(pi / 4, 4, 'Z'), col=lambda p: col,
              smooth=False)
    for z in (0.55, 1.65, 2.75):
        box(gb, (0, 0.03, z), (3.2, 0.024, 0.07), 'Iron', rusty, var=0.2)
    make_obj(gb, 'Gate_Bars', parent=root)
    return root


def skull(mb, M, w=None, NT=16, R=10, mat='Bone'):
    def sp(th, t):
        ph = t * pi
        x, y, z = .068 * sin(ph) * sin(th), .088 * sin(ph) * cos(th), .074 * cos(ph)
        sh = 1.0
        if z < 0:
            x *= 1 - 0.3 * (-z / .074)
            if y > 0:
                y *= 0.92
        if y < 0:
            y *= 1.12
        if y > 0:
            for s in (1, -1):
                g = exp(-(((x - s * .03) / .024) ** 2 + ((z - .004) / .022) ** 2))
                y -= 0.034 * g
                sh -= 0.95 * g
            g = exp(-((x / .014) ** 2 + ((z + .032) / .016) ** 2))
            y -= 0.02 * g
            sh -= 0.9 * g
            g = exp(-((z + .055) / .006) ** 2)
            sh -= 0.5 * g * (0.5 + 0.5 * cos(th * 40))
        return Vector((x, y, z)), clamp(sh, 0.06, 1)

    rings = []
    for i in range(R + 1):
        t = i / R
        if i in (0, R):
            p, sh = sp(0, t)
            rings.append([mb.vert(M @ p, w, tint(BONE, 0.06, sh))])
            continue
        ring = []
        for j in range(NT):
            p, sh = sp(2 * pi * j / NT, t)
            ring.append(mb.vert(M @ p, w, tint(BONE, 0.06, sh)))
        rings.append(ring)
    # rows run top->down with theta clockwise from top: same orientation as the head grid
    for i in range(R):
        A, B = rings[i], rings[i + 1]
        for k in range(NT):
            k2 = (k + 1) % NT
            mb.face([A[k % len(A)], A[k2 % len(A)], B[k2 % len(B)], B[k % len(B)]], mat)


def long_bone(mb, a, b, r=0.014, knob=0.022):
    a, b = Vector(a), Vector(b)
    ts = (0, 0.03, 0.1, 0.3, 0.5, 0.7, 0.9, 0.97, 1.0)
    rs = (0, knob, knob * 0.8, r * 1.05, r * 0.92, r * 1.05, knob * 0.8, knob, 0)
    tube(mb, [a.lerp(b, t) for t in ts], list(rs), 6, 'Bone',
         col=lambda p: tint(BONE, 0.12, rnd(0.75, 1.0)), ref=(0, 0, 1))


def build_bones():
    mb = MB()
    skull(mb, Matrix.Translation((0.08, 0.06, 0.07)) @ Matrix.Rotation(radians(18), 4, 'Z')
          @ Matrix.Rotation(radians(28), 4, 'X') @ Matrix.Rotation(radians(-14), 4, 'Y'))
    jaw = [Vector((0.08 + 0.05 * cos(a), 0.17 + 0.05 * sin(a), 0.012)) for a in
           [radians(d) for d in (200, 230, 270, 310, 340)]]
    tube(mb, jaw, [0.008, 0.009, 0.009, 0.009, 0.008], 4, 'Bone', col=lambda p: tint(BONE, 0.1),
         ref=(0, 0, 1), cap0=True, cap1=True)
    long_bone(mb, (-0.30, -0.10, 0.02), (0.12, -0.18, 0.02))
    long_bone(mb, (-0.25, 0.12, 0.02), (0.05, -0.05, 0.05))
    long_bone(mb, (-0.10, 0.25, 0.018), (0.25, 0.20, 0.018), 0.011, 0.018)
    long_bone(mb, (0.20, -0.25, 0.016), (0.32, 0.05, 0.03), 0.010, 0.016)
    long_bone(mb, (-0.35, -0.25, 0.015), (-0.12, -0.32, 0.015), 0.009, 0.015)
    for i in range(5):
        cx, cy, rot = -0.12 + 0.05 * i, 0.02 + 0.015 * i, radians(rnd(-15, 15))
        pts = []
        for k in range(7):
            a = radians(lerp(10, 125, k / 6))
            pts.append(Vector((cx + 0.16 * cos(a) * 0.4, cy + 0.03 * k * 0.1, 0.008 + 0.15 * sin(a) * 0.55)))
        M = Matrix.Translation((cx, cy, 0)) @ Matrix.Rotation(rot + 0.3, 4, 'Z') @ Matrix.Translation((-cx, -cy, 0))
        tube(mb, [M @ p for p in pts], [0.006, .007, .007, .007, .006, .005, .004], 4, 'Bone',
             col=lambda p: tint(BONE, 0.12, 0.85), ref=(0, 0, 1), cap0=True, cap1=True)
    for i in range(4):
        M = (Matrix.Translation((0.18 + 0.045 * i, 0.12 - 0.03 * i, 0.012))
             @ Matrix.Rotation(radians(80 + rnd(-20, 20)), 4, 'Y'))
        lathe(mb, [(0, -0.012), (0.016, -0.012), (0.02, 0), (0.016, 0.012), (0, 0.012)], 6, 'Bone',
              M, col=lambda p: tint(BONE, 0.1, 0.8))
    return make_obj(mb, 'Prop_Bones')


def build_chair():
    mb = MB()
    wood = lambda p: tint(WOOD, 0.3)
    box(mb, (-0.105, 0, 0.45), (0.2, 0.42, 0.035), 'Wood', wood)
    box(mb, (0.105, -0.03, 0.45), (0.2, 0.36, 0.035), 'Wood', wood)
    for x, y, z0, z1 in ((0.18, 0.18, 0, 0.435), (-0.18, 0.18, 0.13, 0.435),
                         (0.18, -0.18, 0, 0.95), (-0.18, -0.18, 0, 0.95)):
        box(mb, (x, y, (z0 + z1) / 2), (0.036, 0.036, z1 - z0), 'Wood', wood)
    box(mb, (0, -0.18, 0.9), (0.4, 0.034, 0.075), 'Wood', wood)
    box(mb, (-0.1, -0.18, 0.67), (0.035, 0.022, 0.4), 'Wood', wood)
    box(mb, (0.1, -0.18, 0.56), (0.035, 0.022, 0.18), 'Wood', wood,
        M=Matrix.Translation((0.1, -0.18, 0.47)) @ Matrix.Rotation(radians(-18), 4, 'Y')
        @ Matrix.Translation((-0.1, 0.18, -0.47)))
    box(mb, (0.18, 0, 0.15), (0.024, 0.36, 0.03), 'Wood', wood)
    box(mb, (0, -0.18, 0.15), (0.36, 0.024, 0.03), 'Wood', wood)
    box(mb, (-0.18, -0.08, 0.15), (0.024, 0.17, 0.03), 'Wood', wood)
    # tip toward the broken leg until it rests on the floor
    pivot = Vector((0.18, 0.18, 0))
    axis = (Vector((-0.18, -0.18, 0)) - pivot).normalized()
    best = None
    for ang in [radians(d * 0.5) for d in range(-80, 81)]:
        R = Matrix.Translation(pivot) @ Matrix.Rotation(ang, 4, axis) @ Matrix.Translation(-pivot)
        foot = R @ Vector((-0.18, 0.18, 0.13))
        if best is None or abs(foot.z) < abs(best[1]):
            if (R @ Vector((0.18, -0.18, 0))).z >= -1e-4:
                best = (R, foot.z)
    mb.xform(best[0])
    minz = min(v.z for v in mb.v)
    mb.xform(Matrix.Translation((0, 0, -minz)))
    return make_obj(mb, 'Prop_Chair')


def build_crate():
    mb = MB()
    S, t = 0.7, 0.06
    h = S / 2 - t / 2
    frame = lambda p: tint(WOOD, 0.15, 0.65)
    for a in (-h, h):
        for z in (t / 2, S - t / 2):
            box(mb, (0, a, z), (S, t, t), 'Wood', frame)
            box(mb, (a, 0, z), (t, S - 2 * t, t), 'Wood', frame)
        for b in (-h, h):
            box(mb, (a, b, S / 2), (t, t, S - 2 * t), 'Wood', frame)
    face_off = S / 2 - 0.012
    for side in range(4):
        for k in range(4):
            if side == 0 and k == 2:
                continue
            z = t + 0.07 + k * 0.145
            ln = S - 2 * t
            off = 0
            if side == 0 and k == 1:
                ln *= 0.55
                off = -(S - 2 * t) * 0.225
            c = Vector((off, face_off, z)) if True else None
            M = Matrix.Rotation(side * pi / 2, 4, 'Z')
            box(mb, c, (ln, 0.022, 0.13), 'Wood', lambda p: tint(WOOD, 0.3), M=M)
    for k in range(4):
        if k == 1:
            continue
        box(mb, (0, -0.24 + k * 0.16, S - 0.011), (S - 2 * t, 0.14, 0.022), 'Wood',
            lambda p: tint(WOOD, 0.3))
    for side in (1, 3):
        M = Matrix.Rotation(side * pi / 2, 4, 'Z') @ Matrix.Translation((0, face_off + 0.014, S / 2)) \
            @ Matrix.Rotation(radians(45), 4, 'Y')
        box(mb, (0, 0, 0), (0.75, 0.02, 0.07), 'Wood', frame, M=M)
    return make_obj(mb, 'Prop_Crate')


def build_chains():
    mb = MB()
    box(mb, (0, 0, -0.012), (0.24, 0.12, 0.024), 'Iron', rusty)
    L, W, r = 0.12, 0.05, 0.009
    step = L - 4 * r

    def link(c, rz):
        zt, zb = (L - W) / 2, -(L - W) / 2
        loop = [(W / 2 * cos(a), zt + W / 2 * sin(a)) for a in (0, pi / 2, pi)] + \
               [(W / 2 * cos(a), zb + W / 2 * sin(a)) for a in (pi, 1.5 * pi, 2 * pi - 0.001)]
        M = Matrix.Translation(c) @ Matrix.Rotation(rz, 4, 'Z')
        pts = [M @ Vector((x, 0, z)) for x, z in loop]
        tube(mb, pts, [r] * 6, 4, 'Iron', col=rusty, ref=M.to_3x3() @ Vector((0, 1, 0)), closed=True)

    for cx, count, twist in ((0.06, 17, 0.0), (-0.07, 10, 0.4)):
        z = -0.024 - L / 2 + 2 * r
        for i in range(count):
            link(Vector((cx + 0.004 * sin(i * 0.7), 0, z)), twist + (pi / 2 if i % 2 else 0) + rnd(-0.15, 0.15))
            z -= step
        if count == 17:
            zh = z + step - L / 2 + r
            hook = [Vector((cx, 0, zh)), Vector((cx, 0, zh - 0.08)), Vector((cx + 0.03, 0, zh - 0.12)),
                    Vector((cx + 0.065, 0, zh - 0.09)), Vector((cx + 0.07, 0, zh - 0.05)),
                    Vector((cx + 0.06, 0, zh - 0.03))]
            tube(mb, hook, [0.012, 0.012, 0.011, 0.01, 0.008, 0], 5, 'Iron', col=rusty, ref=(0, 1, 0))
    return make_obj(mb, 'Prop_Chains')


def build_relic():
    mb = MB()
    lathe(mb, [(0, 0), (0.075, 0), (0.08, 0.012), (0.066, 0.028), (0.05, 0.034), (0.04, 0.046),
               (0, 0.046)], 12, 'Iron', col=rusty)
    for k in range(6):
        a0 = 2 * pi * k / 6
        pts = []
        for i in range(7):
            t = i / 6
            a = a0 + t * 1.3
            rr = lerp(0.036, 0.02, t) + 0.045 * sin(pi * t)
            pts.append(Vector((rr * cos(a), rr * sin(a), lerp(0.04, 0.255, t))))
        tube(mb, pts, [0.0045] * 7, 4, 'Iron', col=rusty, ref=(0, 0, 1))
    lathe(mb, [(0, 0.245), (0.03, 0.248), (0.034, 0.258), (0.028, 0.27), (0, 0.272)], 10, 'Iron',
          col=rusty)
    skull(mb, Matrix.Translation((0, 0.004, 0.305)) @ Matrix.Scale(0.48, 4), NT=14, R=9)
    for s in (1, -1):
        horn = []
        for i in range(6):
            t = i / 5
            horn.append(Vector((s * (0.02 + 0.05 * t), -0.005 - 0.015 * t,
                                0.32 + 0.045 * sin(t * 2.2))))
        tube(mb, horn, [0.008, 0.007, 0.006, 0.0045, 0.003, 0], 5, 'Bone',
             col=lambda p: tint(BONE, 0.1, 0.8), ref=(0, 1, 0), cap0=True)
    for k in range(5):
        a = 2 * pi * k / 5 + 0.3
        d = Vector((cos(a), sin(a), 0))
        tube(mb, [d * 0.055 + Vector((0, 0, 0.03)), d * 0.085 + Vector((0, 0, 0.08)),
                  d * 0.09 + Vector((0, 0, 0.115))], [0.006, 0.004, 0], 4, 'Bone',
             col=lambda p: tint(BONE, 0.1, 0.7), ref=(0, 0, 1), cap0=True)
    root = make_obj(mb, 'Prop_Relic')
    cm = MB()
    lathe(cm, [(0, -0.055), (0.028, -0.022), (0.04, 0.0), (0.03, 0.026), (0, 0.062)], 7, 'RelicGlow',
          smooth=False)
    make_obj(cm, 'Relic_Core', parent=root, loc=(0, 0, 0.145))
    return root


# --------------------------------------------------------------------------
# Build + export
# --------------------------------------------------------------------------
monster = slender.build(OUT)
props = [build_sconce(), build_gate(), build_relic(), build_crate(), build_bones(), build_chair(),
         build_chains()]

bpy.ops.export_scene.gltf(
    filepath=GLB, export_format='GLB', use_selection=False, export_apply=True,
    export_animations=True, export_animation_mode='ACTIONS', export_skins=True,
    export_yup=True, export_draco_mesh_compression_enable=False, export_tangents=True,
    export_image_format='AUTO',
    export_vertex_color='MATERIAL', export_all_vertex_colors=False,
    export_active_vertex_color_when_no_material=False, export_cameras=False, export_lights=False,
    export_extras=False, export_optimize_animation_size=True)
print('EXPORTED', GLB, os.path.getsize(GLB), 'bytes')


# --------------------------------------------------------------------------
# Preview renders (--preview)
# --------------------------------------------------------------------------
def render_previews():
    slender.render_previews(monster, OUT, hide=props)
    sc = SCENE
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.film_transparent = False
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    world = bpy.data.worlds.new('W')
    world.use_nodes = True
    world.node_tree.nodes['Background'].inputs['Color'].default_value = (0.03, 0.032, 0.036, 1)
    sc.world = world
    fl = bpy.data.meshes.new('Floor')
    fl.from_pydata([(-20, -20, 0), (20, -20, 0), (20, 20, 0), (-20, 20, 0)], [], [(0, 1, 2, 3)])
    fo = bpy.data.objects.new('Floor', fl)
    sc.collection.objects.link(fo)
    fm = material('FloorMat', 0.9, color=(0.05, 0.05, 0.05), vc=False)
    fl.materials.append(fm)

    def light(name, loc, target, energy, color=(1, 1, 1), size=1.0):
        ld = bpy.data.lights.new(name, 'AREA')
        ld.energy, ld.color, ld.size = energy, color, size
        lo = bpy.data.objects.new(name, ld)
        lo.location = loc
        lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(lo)
        return lo

    light('Key', (-1.6, 3.2, 3.2), (0, 0, 1.6), 700, (1.0, 0.88, 0.75), 1.2)
    light('Fill', (2.5, 2.5, 1.2), (0, 0, 1.2), 120, (0.6, 0.7, 1.0), 2.0)
    light('Rim', (0.8, -3.0, 3.2), (0, 0, 1.8), 900, (0.7, 0.8, 1.0), 1.0)
    cd = bpy.data.cameras.new('Cam')
    cam = bpy.data.objects.new('Cam', cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    def shoot(path, loc, target, lens=50, res=(640, 900), frame=None, action=None, show_props=False):
        cam.location = loc
        d = Vector(target) - Vector(loc)
        cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        cd.lens = lens
        sc.render.resolution_x, sc.render.resolution_y = res
        ad = monster.animation_data
        for tr in ad.nla_tracks:
            tr.mute = True
        if action:
            ad.action = bpy.data.actions[action]
            sc.frame_set(frame)
        else:
            ad.action = None
            for pb in monster.pose.bones:
                pb.rotation_quaternion = Quaternion()
                pb.location = Vector()
            sc.frame_set(0)
        for ob in props:
            for o in [ob] + list(ob.children):
                o.hide_render = not show_props
        sc.render.filepath = os.path.join(OUT, path)
        bpy.ops.render.render(write_still=True)
        print('RENDERED', sc.render.filepath)

    # spread the props out for a group shot
    monster.location = (-3.5, -1.5, 0)
    layout = {'Prop_ExitGate': (0, -1.5, 0), 'Prop_Sconce': (1.0, -1.25, 1.6),
              'Prop_Relic': (0.0, 0.8, 0), 'Prop_Crate': (-1.2, 0.3, 0), 'Prop_Bones': (0.9, 0.6, 0),
              'Prop_Chair': (1.8, 0.0, 0), 'Prop_Chains': (-0.5, -0.6, 3.0)}
    for ob in props:
        ob.location = layout[ob.name]
    shoot('props.png', (0.3, 6.2, 2.2), (0, -0.4, 1.6), lens=32, res=(1100, 800), action='Idle', frame=0,
          show_props=True)
    shoot('props_close.png', (0.2, 2.6, 0.9), (0.2, 0.4, 0.25), lens=40, res=(1100, 700),
          action='Idle', frame=0, show_props=True)


if PREVIEW:
    render_previews()
