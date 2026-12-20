import math
import bpy
from mathutils import Vector

# 1 Blender unit = 1 cm, +Z up, -Y front, +X screen right (character left).
# Weight on right leg (side=-1, -X); left leg (side=+1, +X) relaxed slightly forward (-Y).
_KNOTS = (
    (91.0, -8.20,  8.20,  0.00,  0.00, 7.90, 8.10), (84.5, -8.90,  8.90,  0.55, -0.55, 7.75, 7.95),
    (78.0, -9.50,  9.50,  1.00, -1.00, 7.50, 7.70), (72.0, -9.30,  9.60,  1.15, -1.65, 6.85, 7.05),
    (60.0, -8.70,  9.85,  1.20, -3.10, 5.75, 6.00), (51.0, -8.20, 10.00,  1.05, -4.25, 4.90, 5.20),
    (46.0, -8.00, 10.10,  0.95, -4.75, 4.65, 5.05), (41.0, -7.85, 10.15,  1.35, -4.35, 4.35, 4.60),
    (33.5, -7.75, 10.25,  2.15, -3.55, 4.80, 5.45), (22.0, -7.75, 10.40,  1.85, -3.85, 3.80, 4.25),
    (11.5, -7.80, 10.50,  1.60, -4.00, 3.20, 3.70), ( 6.0, -7.80, 10.50,  1.60, -4.00, 3.25, 3.85),
)
_ZS = [k[0] for k in _KNOTS]
_COLS = [[k[c] for k in _KNOTS] for c in range(1, 7)]
_PI, _TAU = math.pi, 2.0 * math.pi


def _sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)


def _pchip(zs, ys, z):
    if z >= zs[0]:
        return ys[0]
    if z <= zs[-1]:
        return ys[-1]
    n, i = len(zs), 0
    while i < n - 2 and z < zs[i + 1]:
        i += 1
    d = [(ys[k + 1] - ys[k]) / (zs[k + 1] - zs[k]) for k in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for k in range(1, n - 1):
        if d[k - 1] * d[k] > 0.0:
            w1 = 2.0 * (zs[k + 1] - zs[k]) + (zs[k] - zs[k - 1])
            w2 = (zs[k + 1] - zs[k]) + 2.0 * (zs[k] - zs[k - 1])
            m[k] = (w1 + w2) / (w1 / d[k - 1] + w2 / d[k])
    h = zs[i + 1] - zs[i]
    t = (z - zs[i]) / h
    t2, t3 = t * t, t * t * t
    return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h * m[i]
            + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h * m[i + 1])


def _eval_leg(side, z):
    cx = _pchip(_ZS, _COLS[0 if side < 0 else 1], z)
    cy = _pchip(_ZS, _COLS[2 if side < 0 else 3], z)
    rx, ry = _pchip(_ZS, _COLS[4], z), _pchip(_ZS, _COLS[5], z)
    return cx, cy, rx, ry, (-0.12 if side < 0 else 0.22) * _sstep(78.0, 42.0, z)


def _leg_pt(side, z, phi, dr=0.0):
    cx, cy, rx, ry, yaw = _eval_leg(side, z)
    cf, sr = math.cos(phi), math.sin(phi)
    so = sr * side
    g_kn, g_cf = math.exp(-((z - 46.2) / 3.5) ** 2), math.exp(-((z - 33.0) / 7.5) ** 2)
    g_ac, g_qd = math.exp(-((z - 13.5) / 4.2) ** 2), math.exp(-((z - 67.0) / 11.0) ** 2)
    g_sh = _sstep(13.0, 20.0, z) * (1.0 - _sstep(38.0, 43.0, z))
    mod = (0.34 * g_kn * (max(0.0, cf) ** 3) - 0.16 * g_kn * max(0.0, cf) * (1.0 - cf * cf)
           - 0.34 * g_kn * (max(0.0, -cf) ** 2) + 0.30 * g_cf * max(0.0, -cf) * (0.45 + 0.55 * max(0.0, so))
           + 0.16 * g_sh * (max(0.0, cf) ** 5) - 0.30 * g_ac * max(0.0, -cf) * (1.0 - cf * cf)
           + 0.18 * g_ac * (max(0.0, -cf) ** 4) + 0.24 * g_qd * max(0.0, cf) * (0.5 + 0.5 * max(0.0, so)))
    rf, rs, sy, cyw = ry + mod + dr, rx + mod + dr, math.sin(yaw), math.cos(yaw)
    return Vector((cx + sy * (rf * cf) + cyw * (rs * sr), cy - cyw * (rf * cf) + sy * (rs * sr), z))


def _leg_frame(side, z, phi, dr=0.0):
    p = _leg_pt(side, z, phi, dr)
    tp = (_leg_pt(side, z, phi + 0.03, dr) - _leg_pt(side, z, phi - 0.03, dr)).normalized()
    tz = (_leg_pt(side, z + 0.25, phi, dr) - _leg_pt(side, z - 0.25, phi, dr)).normalized()
    n = tp.cross(tz).normalized()
    return p, n, tp, n.cross(tp).normalized()


def _shaft_dr(z):
    return 0.52 + 0.05 * _sstep(14.0, 26.0, z) + 0.18 * _sstep(35.0, 44.0, z)


def _shaft_rim_z(side, phi):
    cf, so = math.cos(phi), math.sin(phi) * side
    return 42.0 + 1.9 * max(0.0, cf) - 2.6 * max(0.0, -cf) + 0.9 * max(0.0, so)


def _link(obj):
    bpy.context.collection.objects.link(obj)
    return obj


def _mesh(name, verts, faces, mats, fmats=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    for m in (mats if isinstance(mats, (list, tuple)) else [mats]):
        me.materials.append(m)
    if fmats is not None:
        me.polygons.foreach_set("material_index", fmats)
    if smooth and len(me.polygons):
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return _link(bpy.data.objects.new(name, me))


def _loft(name, rings, mats, rmats=None, cap_b=False, cap_t=False, col_fn=None, smooth=True):
    nr, nc = len(rings), len(rings[0])
    verts = [v for r in rings for v in r]
    faces, fmats = [], []
    for r in range(nr - 1):
        b0, b1, rm = r * nc, (r + 1) * nc, (rmats[r] if rmats else 0)
        for c in range(nc):
            cn = (c + 1) % nc
            faces.append((b0 + c, b0 + cn, b1 + cn, b1 + c))
            fmats.append(col_fn(r, c, rm) if col_fn else rm)
    for cap, ring, rev, m_i, base in ((cap_b, rings[0], True, rmats[0] if rmats else 0, 0),
                                      (cap_t, rings[-1], False, rmats[-1] if rmats else 0, (nr - 1) * nc)):
        if cap:
            ci = len(verts)
            verts.append(sum(ring, Vector()) / nc)
            for c in range(nc):
                cn = (c + 1) % nc
                faces.append((ci, base + cn, base + c) if rev else (ci, base + c, base + cn))
                fmats.append(col_fn(0 if rev else nr - 2, c, m_i) if col_fn else m_i)
    return _mesh(name, verts, faces, mats, fmats if len(mats) > 1 else None, smooth=smooth)


def _shell(name, g_in, g_mid, g_out, mats, fmat_fn=None):
    nr, nc = len(g_in), len(g_in[0])
    verts = [v for g in (g_in, g_mid, g_out) for row in g for v in row]
    o_i, o_m, o_o = 0, nr * nc, 2 * nr * nc
    faces, fmats = [], []
    ix = lambda o, r, c: o + r * nc + c
    for r in range(nr - 1):
        for c in range(nc - 1):
            faces.append((ix(o_o, r, c), ix(o_o, r, c + 1), ix(o_o, r + 1, c + 1), ix(o_o, r + 1, c)))
            faces.append((ix(o_i, r, c), ix(o_i, r + 1, c), ix(o_i, r + 1, c + 1), ix(o_i, r, c + 1)))
            fmats.extend((fmat_fn(r, c) if fmat_fn else 0, 0))
    for c in range(nc - 1):
        for a, b in ((o_i, o_m), (o_m, o_o)):
            faces.append((ix(a, 0, c), ix(a, 0, c + 1), ix(b, 0, c + 1), ix(b, 0, c)))
            faces.append((ix(b, nr - 1, c), ix(b, nr - 1, c + 1), ix(a, nr - 1, c + 1), ix(a, nr - 1, c)))
            fmats.extend((0, 0))
    for r in range(nr - 1):
        for a, b in ((o_i, o_m), (o_m, o_o)):
            faces.append((ix(a, r, 0), ix(b, r, 0), ix(b, r + 1, 0), ix(a, r + 1, 0)))
            faces.append((ix(b, r, nc - 1), ix(a, r, nc - 1), ix(a, r + 1, nc - 1), ix(b, r + 1, nc - 1)))
            fmats.extend((0, 0))
    multi = isinstance(mats, (list, tuple)) and len(mats) > 1
    return _mesh(name, verts, faces, mats, fmats if multi else None)


def _band(name, side, z_fn, dr_i, dr_o, hh, mat, n=44, bev=0.05):
    prof = ((dr_i, -hh), (dr_o - bev, -hh), (dr_o, -hh + bev), (dr_o, hh - bev), (dr_o - bev, hh), (dr_i, hh))
    verts = [_leg_pt(side, z_fn(_TAU * i / n) + dz, _TAU * i / n, dr) for dr, dz in prof for i in range(n)]
    faces = [(k * n + i, k * n + (i + 1) % n, ((k + 1) % 6) * n + (i + 1) % n, ((k + 1) % 6) * n + i)
             for k in range(6) for i in range(n)]
    return _mesh(name, verts, faces, mat)


def _pipe(name, pts, mat, rad=0.068, closed=False, bres=2):
    cd = bpy.data.curves.new(name, type='CURVE')
    cd.dimensions, cd.bevel_depth, cd.bevel_resolution, cd.use_fill_caps = '3D', rad, bres, True
    sp = cd.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_cyclic_u = closed
    cd.materials.append(mat)
    return _link(bpy.data.objects.new(name, cd))


def _diamond(name, side, z0, phi0, dr0, rxd, rzd, M):
    p, n, tp, tz = _leg_frame(side, z0, phi0, dr0)
    loc = lambda u, v, w: p + tp * u + tz * v + n * w
    qs = (0.0, 0.5 * _PI, _PI, 1.5 * _PI)
    qring = lambda s, w: [loc(rxd * s * math.cos(a), rzd * s * math.sin(a), w) for a in qs]
    s0, s1 = [], []
    for k in range(8):
        a, sc = k * 0.25 * _PI, (1.78 if k % 2 == 0 else 0.72)
        sx, sz = rxd * sc * math.cos(a), rzd * sc * math.sin(a)
        s0.append(loc(sx, sz, -0.02))
        s1.append(loc(sx * 0.92, sz * 0.92, 0.12 if k % 2 == 0 else 0.16))
    return [
        _loft(f"{name}_Bezel", [qring(1.24, -0.06), qring(1.08, 0.14)], [M["teal"]], cap_b=True, cap_t=True, smooth=False),
        _loft(f"{name}_Gem", [qring(0.90, 0.08), qring(0.78, 0.22), qring(0.20, 0.34)], [M["mint"]], cap_b=True, cap_t=True, smooth=False),
        _loft(f"{name}_Star", [s0, s1], [M["gold"]], cap_b=True, cap_t=True, smooth=False),
    ]


def _buckle(name, side, z0, phi0, dr0, wa, hh, M):
    objs, pd = [], (1.0 if side > 0 else -1.0)
    bars = (((phi0 - wa, z0 - hh), (phi0 + wa, z0 - hh)), ((phi0 - wa, z0 + hh), (phi0 + wa, z0 + hh)),
            ((phi0 - wa, z0 - hh), (phi0 - wa, z0 + hh)), ((phi0 + wa, z0 - hh), (phi0 + wa, z0 + hh)))
    for bi, (a, b) in enumerate(bars):
        objs.append(_pipe(f"{name}_B{bi}", [_leg_pt(side, a[1] + (b[1] - a[1]) * s / 6.0,
                                                    a[0] + (b[0] - a[0]) * s / 6.0, dr0 + 0.11) for s in range(7)], M["gold"], 0.105))
    objs.append(_pipe(f"{name}_C", [_leg_pt(side, z0 - hh + 2.0 * hh * s / 5.0, phi0, dr0 + 0.08) for s in range(6)], M["brass"], 0.072))
    objs.append(_pipe(f"{name}_P", [_leg_pt(side, z0, phi0 + pd * wa * s / 4.0, dr0 + 0.14) for s in range(5)], M["brass"], 0.062))
    objs.append(_pipe(f"{name}_K", [_leg_pt(side, z0 - hh * 0.92 + 1.84 * hh * s / 6.0,
                                            phi0 + pd * (wa + 0.085), dr0 + 0.09) for s in range(7)], M["ink"], 0.125))
    return objs


def _build_leg_and_garter(side, tag, M):
    objs, nc = [], 40
    zs = (36.0, 39.5, 42.5, 44.8, 46.2, 48.0, 50.5, 54.0, 58.0, 62.5, 67.0, 70.0,
          71.8, 72.3, 74.2, 76.2, 78.2, 81.5, 85.0, 88.0, 91.0)
    rings = [[_leg_pt(side, z + math.exp(-((z - 72.05) / 3.4) ** 2) * (0.92 * math.sin(_TAU * c / nc) * side - 0.32 * math.cos(_TAU * c / nc)),
                      _TAU * c / nc, 0.0) for c in range(nc)] for z in zs]
    lmat = lambda r, c, _rm: 2 if zs[r] >= 72.1 else (1 if (abs(_TAU * (c + 0.5) / nc - _PI) < 0.09 or (c % 5 == 0 and zs[r] < 71.7)) else 0)
    objs.append(_loft(f"Ayra_Leg_{tag}", rings, [M["night"], M["slate"], M["skin"]], cap_b=True, cap_t=True, col_fn=lmat))
    z_cuff = lambda ph: 72.0 + 0.92 * math.sin(ph) * side - 0.32 * math.cos(ph)
    objs.append(_band(f"Ayra_StockCuff_{tag}", side, z_cuff, -0.02, 0.14, 0.56, M["night"], 44, 0.04))
    objs.append(_pipe(f"Ayra_StockTrim_{tag}", [_leg_pt(side, z_cuff(_TAU * i / 48) + 0.53, _TAU * i / 48, 0.13) for i in range(48)],
                      M["gold"], 0.044, closed=True))
    if side > 0:
        for gi, zb in enumerate((74.1, 76.0)):
            z_g = lambda ph, z0=zb: z0 + 0.55 * math.sin(ph) - 0.25 * math.cos(ph)
            objs.append(_band(f"Ayra_Garter{gi}_{tag}", side, z_g, -0.02, 0.15, 0.37, M["night"], 44, 0.04))
            for dz in (-0.33, 0.33):
                objs.append(_pipe(f"Ayra_GarterGold{gi}_{int(dz * 10)}_{tag}",
                                  [_leg_pt(side, z_g(_TAU * i / 48) + dz, _TAU * i / 48, 0.15) for i in range(48)], M["gold"], 0.04, True))
        pc = 0.34 * _PI
        gi = [[_leg_pt(side, 72.1 + 9.4 * r / 13.0, pc + (c / 2.0 - 1.0) * 0.068, -0.02) for c in range(5)] for r in range(14)]
        gm = [[_leg_pt(side, 72.1 + 9.4 * r / 13.0, pc + (c / 2.0 - 1.0) * 0.068, 0.13) for c in range(5)] for r in range(14)]
        go = [[_leg_pt(side, 72.1 + 9.4 * r / 13.0, pc + (c / 2.0 - 1.0) * 0.056, 0.19) for c in range(5)] for r in range(14)]
        objs.append(_shell(f"Ayra_GarterSusp_{tag}", gi, gm, go, M["night"]))
        zc = 75.05 + 0.55 * math.sin(pc) - 0.25 * math.cos(pc)
        objs.extend(_diamond(f"Ayra_GarterCharm_{tag}", side, zc, pc, 0.15, 0.52, 0.68, M))
        chain = [_leg_pt(side, zc + 0.55 * (math.sin(pc + 0.34 * _PI * s / 16.0) - math.sin(pc))
                         - 0.72 * math.sin(_PI * s / 16.0), pc + 0.34 * _PI * s / 16.0, 0.17) for s in range(17)]
        objs.append(_pipe(f"Ayra_GarterChain_{tag}", chain, M["gold"], 0.05))
    return objs


def _build_foot_and_heel(side, tag, M):
    objs = []
    ax, ay, _, _, yaw = _eval_leg(side, 11.5)
    fx, fy, rx, ry = math.sin(yaw), -math.cos(yaw), math.cos(yaw), math.sin(yaw)
    fw = lambda u, f, z: Vector((ax + rx * u + fx * f, ay + ry * u + fy * f, z))
    prof = (
        (-4.30, 2.75, 2.75, 5.45, 11.40,  0.00), (-3.60, 3.45, 3.45, 5.40, 12.15,  0.00),
        (-2.00, 3.72, 3.75, 5.30, 12.25,  0.00), ( 0.00, 3.78, 3.85, 5.10, 12.20,  0.00),
        ( 2.20, 3.55, 3.70, 4.45, 11.65,  0.05), ( 4.40, 3.35, 3.60, 3.10,  9.30,  0.10),
        ( 6.80, 3.65, 3.95, 1.70,  7.05,  0.12), ( 9.50, 4.15, 4.50, 1.15,  5.55,  0.08),
        (12.20, 4.15, 4.45, 1.12,  4.50, -0.05), (14.60, 3.55, 3.70, 1.22,  3.75, -0.22),
        (16.60, 2.45, 2.50, 1.48,  3.10, -0.34), (17.90, 1.15, 1.15, 1.78,  2.55, -0.40),
        (18.35, 0.35, 0.35, 1.98,  2.26, -0.42),
    )

    def foot_ring(row, n, dw=0.0, dh=0.0, df=0.0, ridge=True):
        f, wi, wo, zb, zt, us = row
        zc, hz, uc = 0.5 * (zb + zt), 0.5 * (zt - zb) + dh, -side * us
        ring = []
        for j in range(n):
            ca, sa = math.cos(_TAU * j / n), math.sin(_TAU * j / n)
            w = (wo if ca * side > 0.0 else wi) + dw
            zo = hz * (sa if sa >= 0.0 else -((-sa) ** 0.72))
            if ridge and sa > 0.4 and f > 8.0:
                zo += 0.16 * ((sa - 0.4) / 0.6) ** 2 * _sstep(8.0, 16.0, f)
            ring.append(fw(uc + w * ca, f + df, zc + zo))
        return ring

    objs.append(_loft(f"Ayra_BootVamp_{tag}", [foot_ring(r, 28) for r in prof], [M["glove"]], cap_b=True, cap_t=True))
    objs.append(_loft(f"Ayra_ToeCap_{tag}", [foot_ring(r, 28, 0.15, 0.14, 0.08, False) for r in prof[8:]], [M["night"]], cap_t=True))
    objs.append(_loft(f"Ayra_ToeProw_{tag}", [foot_ring(r, 20, 0.23, 0.16, 0.16, False) for r in prof[10:]], [M["brass"]], cap_t=True))
    f0, wi0, wo0, zb0, zt0, us0 = prof[8]
    tc_trim = [fw(-side * us0 + ((wo0 if math.cos(-0.32 + (_PI + 0.64) * s / 20.0) * side > 0 else wi0) + 0.18) * math.cos(-0.32 + (_PI + 0.64) * s / 20.0),
                  f0 + 0.85 * max(0.0, math.sin(-0.32 + (_PI + 0.64) * s / 20.0)) ** 2,
                  0.5 * (zb0 + zt0) + 0.5 * (zt0 - zb0 + 0.30) * math.sin(-0.32 + (_PI + 0.64) * s / 20.0)) for s in range(21)]
    objs.append(_pipe(f"Ayra_ToeTrim_{tag}", tc_trim, M["gold"], 0.065))

    sole_p = (
        (-3.90, 3.30, 3.30, 4.95, 5.60,  0.00), (-0.80, 3.55, 3.60, 4.55, 5.25,  0.00),
        ( 2.20, 3.30, 3.45, 3.45, 4.65,  0.05), ( 4.60, 3.15, 3.40, 1.65, 3.25,  0.10),
        ( 7.20, 3.70, 4.00, 0.00, 1.85,  0.12), (10.00, 4.35, 4.70, 0.00, 1.35,  0.08),
        (12.80, 4.35, 4.65, 0.00, 1.32, -0.05), (15.20, 3.65, 3.80, 0.18, 1.48, -0.22),
        (17.20, 2.45, 2.50, 0.52, 1.78, -0.35), (18.55, 0.55, 0.55, 1.05, 2.08, -0.42),
    )
    s_rings = []
    for f, wi, wo, z0, z1, us in sole_p:
        zc, hz, uc = 0.5 * (z0 + z1), 0.5 * (z1 - z0), -side * us
        s_rings.append([fw(uc + (wo if math.cos(_TAU * j / 24) * side > 0 else wi) * math.copysign(abs(math.cos(_TAU * j / 24)) ** 0.72, math.cos(_TAU * j / 24)),
                           f, zc + hz * (-1.0 if math.sin(_TAU * j / 24) < -0.55 else (1.0 if math.sin(_TAU * j / 24) > 0.55 else math.sin(_TAU * j / 24) / 0.55)))
                        for j in range(24)])
    objs.append(_loft(f"Ayra_Sole_{tag}", s_rings, [M["ink"]], cap_b=True, cap_t=True))
    welt = [fw(-side * us + sd * ((wo if sd * side > 0 else wi) + 0.05), f, z1 - 0.08)
            for sd in (1.0, -1.0) for f, wi, wo, _, z1, us in (sole_p if sd > 0 else sole_p[::-1])]
    objs.append(_pipe(f"Ayra_SoleWelt_{tag}", welt, M["gold"], 0.06, closed=True))
    shank = [[fw(-side * us + 1.75 * math.cos(_TAU * j / 12), f, z0 - 0.06 + 0.24 * math.sin(_TAU * j / 12))
              for j in range(12)] for f, _, _, z0, _, us in sole_p[1:5]]
    objs.append(_loft(f"Ayra_ArchShank_{tag}", shank, [M["brass"]], cap_b=True, cap_t=True))

    heel_z = ((0.00, 1.85, -3.55, -0.85, 0), (0.55, 1.92, -3.60, -0.78, 1), (0.95, 2.02, -3.68, -0.70, 2),
              (2.40, 2.45, -3.85, -0.45, 2), (4.10, 2.95, -4.05, -0.10, 2), (5.15, 3.25, -4.15,  0.15, 1),
              (5.68, 3.35, -4.18,  0.22, 1))
    h_rings = [[fw(hw * math.copysign(abs(math.sin(_TAU * c / 24)) ** 0.85, math.sin(_TAU * c / 24)),
                   0.5 * (fb + ff) + 0.5 * (ff - fb) * (min(1.0, math.cos(_TAU * c / 24) * 1.25) if math.cos(_TAU * c / 24) > 0 else math.cos(_TAU * c / 24)), z)
                for c in range(24)] for z, hw, fb, ff, _ in heel_z]
    objs.append(_loft(f"Ayra_Heel_{tag}", h_rings, [M["ink"], M["gold"], M["ink"], M["pearl"]],
                      rmats=[h[4] for h in heel_z[:-1]], cap_b=True, cap_t=True,
                      col_fn=lambda r, c, rm: (3 if math.cos(_TAU * (c + 0.5) / 24) < 0.25 else 0) if rm == 2 else rm))

    hi, hm, ho = [], [], []
    for r in range(10):
        t = r / 9.0
        ri, rm, ro = [], [], []
        for c in range(17):
            u = (c / 8.0) - 1.0
            phi, zb, zt = _PI + u * 0.52 * _PI, 5.35 + 0.35 * u * u, 12.6 - 2.4 * u * u
            z = zb + (zt - zb) * t
            ri.append(_leg_pt(side, z, phi, 0.36))
            rm.append(_leg_pt(side, z, phi, 0.64))
            ro.append(_leg_pt(side, zb + 0.14 + (zt - zb - 0.28) * t, _PI + u * 0.49 * _PI, 0.74))
        hi.append(ri); hm.append(rm); ho.append(ro)
    objs.append(_shell(f"Ayra_HeelCounter_{tag}", hi, hm, ho, M["pearl"]))
    objs.append(_pipe(f"Ayra_HeelTrim_{tag}", hm[-1], M["gold"], 0.066))
    return objs


def _build_boot_upper(side, tag, M):
    objs, nc = [], 44
    s_rings = [[_leg_pt(side, 10.5 + (_shaft_rim_z(side, _TAU * c / nc) - 10.5) * i / 22.0,
                        _TAU * c / nc, _shaft_dr(10.5 + (_shaft_rim_z(side, _TAU * c / nc) - 10.5) * i / 22.0))
                for c in range(nc)] for i in range(23)]
    r_mats = [0] * 23
    for dri, dzi, rm in ((0.64, 0.12, 0), (0.38, 0.05, 2), (0.24, -1.8, 2), (0.18, -4.5, 2)):
        s_rings.append([_leg_pt(side, _shaft_rim_z(side, _TAU * c / nc) + dzi, _TAU * c / nc, dri) for c in range(nc)])
        r_mats.append(rm)
    smat = lambda r, c, rm: 2 if rm == 2 else (1 if (4 <= r <= 18 and 0.62 < math.sin(_TAU * (c + 0.5) / nc) * side < 0.96 and math.cos(_TAU * (c + 0.5) / nc) < 0.35) else 0)
    objs.append(_loft(f"Ayra_BootShaft_{tag}", s_rings, [M["night"], M["violet"], M["wine"]], rmats=r_mats[:-1], col_fn=smat))

    # Crisp pearl upper cuff lapels (outer + inner, symmetrically peaking toward front)
    for li, (plo, phi_hi) in enumerate(((0.18 * _PI, 0.86 * _PI), (-0.76 * _PI, -0.18 * _PI))):
        gi, gm, go = [], [], []
        for r in range(9):
            t, ri, rm, ro = r / 8.0, [], [], []
            for c in range(15):
                u = c / 14.0
                uf, ph = (u if li == 0 else 1.0 - u), (plo + (phi_hi - plo) * u) * side
                zr = _shaft_rim_z(side, ph)
                zb, zt = zr - (5.6 - 2.0 * uf), zr + 0.55 + 1.15 * (1.0 - uf)
                z, z_s = zb + (zt - zb) * t, zb + (zt - zb) * (0.07 + 0.86 * t)
                dr, ph_s = _shaft_dr(z), (plo + (phi_hi - plo) * (0.04 + 0.92 * u)) * side
                ri.append(_leg_pt(side, z, ph, dr - 0.04))
                rm.append(_leg_pt(side, z, ph, dr + 0.24))
                ro.append(_leg_pt(side, z_s, ph_s, _shaft_dr(z_s) + 0.34))
            if side < 0:
                ri, rm, ro = ri[::-1], rm[::-1], ro[::-1]
            gi.append(ri); gm.append(rm); go.append(ro)
        objs.append(_shell(f"Ayra_CuffLapel{li}_{tag}", gi, gm, go, M["pearl"]))
        objs.append(_pipe(f"Ayra_LapelGoldT{li}_{tag}", gm[-1], M["gold"], 0.07))
        objs.append(_pipe(f"Ayra_LapelNavyB{li}_{tag}", gm[0], M["night"], 0.065))

    # Angular overlapping front knee tongues (inner night plate + outer pearl crest)
    for ki, (wp, zb0, zp0, d0, d1, d2, mk) in enumerate(((0.30 * _PI, 39.2, 48.3, 0.10, 0.32, 0.42, M["night"]),
                                                         (0.24 * _PI, 40.6, 47.2, 0.24, 0.48, 0.60, M["pearl"]))):
        gi, gm, go = [], [], []
        for r in range(10):
            t, ri, rm, ro = r / 9.0, [], [], []
            for c in range(13):
                u = (c / 6.0) - 1.0
                ph, zt, zb = u * wp * (1.0 - 0.38 * t * t), zp0 - 2.8 * (abs(u) ** 1.25), zb0 + 0.9 * u * u
                z = zb + (zt - zb) * t
                dr, rg = _shaft_dr(min(z, 44.0)), 0.24 * (1.0 - abs(u)) * _sstep(0.1, 0.7, t)
                ri.append(_leg_pt(side, z, ph, dr + d0))
                rm.append(_leg_pt(side, z, ph, dr + d1 + rg * 0.6))
                ro.append(_leg_pt(side, zb + 0.15 + (zt - zb - 0.30) * t, ph * 0.92, dr + d2 + rg))
            gi.append(ri); gm.append(rm); go.append(ro)
        objs.append(_shell(f"Ayra_KneeTongue{ki}_{tag}", gi, gm, go, mk))
        if ki == 1:
            bdr = gm[0] + [gm[r][-1] for r in range(1, 10)] + gm[-1][-2::-1] + [gm[r][0] for r in range(8, -1, -1)]
            objs.append(_pipe(f"Ayra_KneeTrim_{tag}", bdr, M["gold"], 0.066))
    objs.extend(_diamond(f"Ayra_KneeDiamond_{tag}", side, 44.1, 0.0, _shaft_dr(44.0) + 0.72, 0.62, 0.95, M))

    # Crisp 3-tier articulated pearl shin armor greaves with indigo & gold piping
    tiers = (("Low", 12.2, 21.6, 1.3, 1.6, 0.30 * _PI, 0.34 * _PI, 0.04, 0.26, 0.36),
             ("Mid", 20.6, 30.8, 1.5, 1.9, 0.33 * _PI, 0.39 * _PI, 0.12, 0.36, 0.48),
             ("High", 29.4, 40.4, 1.8, 2.2, 0.35 * _PI, 0.42 * _PI, 0.20, 0.46, 0.58))
    for tn, zb, zt, cb, ct, wi, wo, di, dm, do in tiers:
        gi, gm, go = [], [], []
        for r in range(11):
            t, ri, rm, ro = r / 10.0, [], [], []
            for c in range(15):
                u = (c / 7.0) - 1.0
                ph = u * (wo if u * side > 0 else wi) * (0.88 + 0.12 * t)
                zl, zh = zb - cb * (1.0 - abs(u)), zt + ct * (1.0 - abs(u))
                z = zl + (zh - zl) * t
                dr, cr = _shaft_dr(z), 0.22 * ((1.0 - abs(u)) ** 1.6)
                ri.append(_leg_pt(side, z, ph, dr + di))
                rm.append(_leg_pt(side, z, ph, dr + dm + cr * 0.5))
                ro.append(_leg_pt(side, zl + 0.16 + (zh - zl - 0.32) * t, ph * 0.93, dr + do + cr))
            gi.append(ri); gm.append(rm); go.append(ro)
        objs.append(_shell(f"Ayra_Shin{tn}_{tag}", gi, gm, go, [M["pearl"], M["night"]],
                           fmat_fn=lambda r, c, t_=tn: 1 if (t_ in ("High", "Mid") and c in (6, 7) and 2 <= r <= 8) else 0))
        objs.append(_pipe(f"Ayra_ShinGoldT_{tn}_{tag}", gm[-1], M["gold"], 0.066))
        objs.append(_pipe(f"Ayra_ShinGoldB_{tn}_{tag}", gm[0], M["gold"], 0.060))
        objs.append(_pipe(f"Ayra_ShinNavyL_{tn}_{tag}", [gm[r][0] for r in range(11)], M["night"], 0.064))
        objs.append(_pipe(f"Ayra_ShinNavyR_{tn}_{tag}", [gm[r][-1] for r in range(11)], M["night"], 0.064))

    objs.extend(_diamond(f"Ayra_ShinDiamond_{tag}", side, 35.2, 0.0, _shaft_dr(35.2) + 0.74, 0.72, 1.15, M))
    objs.extend(_diamond(f"Ayra_LapelDiamond_{tag}", side, 40.5, side * 0.48 * _PI, _shaft_dr(40.5) + 0.30, 0.46, 0.68, M))

    # Embroidered gold & lilac meridian/constellation filigree on outer dark calf
    for ei, pho in enumerate((0.54 * _PI, 0.74 * _PI)):
        objs.append(_pipe(f"Ayra_EmbRail{ei}_{tag}", [_leg_pt(side, 19.5 + 15.0 * s / 16.0, side * pho,
                                                              _shaft_dr(19.5 + 15.0 * s / 16.0) + 0.03) for s in range(17)],
                          M["gold"] if ei == 0 else M["lilac"], 0.044))
    for cz in (23.8, 30.2):
        dpts = [_leg_pt(side, cz - 1.6, side * 0.64 * _PI, _shaft_dr(cz) + 0.04),
                _leg_pt(side, cz, side * 0.56 * _PI, _shaft_dr(cz) + 0.04),
                _leg_pt(side, cz + 1.6, side * 0.64 * _PI, _shaft_dr(cz) + 0.04),
                _leg_pt(side, cz, side * 0.72 * _PI, _shaft_dr(cz) + 0.04)]
        objs.append(_pipe(f"Ayra_EmbStar_{int(cz)}_{tag}", dpts, M["gold"], 0.042, closed=True))

    # Structured military leather straps & beveled gold/brass buckles
    objs.append(_band(f"Ayra_AnkleStrap_{tag}", side, lambda ph: 12.6 - 0.55 * math.cos(ph),
                      _shaft_dr(12.6) - 0.02, _shaft_dr(12.6) + 0.25, 0.72, M["ink"], 40, 0.06))
    objs.extend(_buckle(f"Ayra_AnkleBuckle_{tag}", side, 12.6, side * 0.46 * _PI, _shaft_dr(12.6) + 0.20, 0.13, 0.86, M))
    objs.append(_pipe(f"Ayra_SpurStrap_{tag}", [_leg_pt(side, 12.2 - 3.6 * s / 8.0,
                                                        side * (0.46 + 0.34 * s / 8.0) * _PI, _shaft_dr(12.2) + 0.16) for s in range(9)],
                      M["ink"], 0.175))
    for si, (sz, sh) in enumerate(((24.8, 0.68), (35.6, 0.76))):
        drs, gi, gm, go = _shaft_dr(sz), [], [], []
        for r in range(5):
            v = (r / 2.0) - 1.0
            ri = [_leg_pt(side, sz + v * sh, (0.34 + 1.32 * c / 24.0) * _PI * side, drs - 0.02) for c in range(25)]
            rm = [_leg_pt(side, sz + v * sh, (0.34 + 1.32 * c / 24.0) * _PI * side, drs + 0.20) for c in range(25)]
            ro = [_leg_pt(side, sz + v * (sh - 0.08), (0.34 + 1.32 * c / 24.0) * _PI * side, drs + 0.26) for c in range(25)]
            if side < 0:
                ri, rm, ro = ri[::-1], rm[::-1], ro[::-1]
            gi.append(ri); gm.append(rm); go.append(ro)
        objs.append(_shell(f"Ayra_CalfStrap{si}_{tag}", gi, gm, go, M["ink"]))
        objs.extend(_buckle(f"Ayra_CalfBuckle{si}_{tag}", side, sz, side * 0.50 * _PI, drs + 0.22, 0.12, sh + 0.14, M))
    return objs


def build(M):
    created = []
    for side, tag in ((-1, "R"), (1, "L")):
        created.extend(_build_leg_and_garter(side, tag, M))
        created.extend(_build_foot_and_heel(side, tag, M))
        created.extend(_build_boot_upper(side, tag, M))
    return created
