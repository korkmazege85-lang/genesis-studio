"""Ayra • Meridian. A stepped astrolabe in lacquer, brass and turquoise."""
from math import cos, sin, pi, tau
import bpy


def build(M):
    """Create an independent display plinth. Front is -Y. Dimensions in cm."""
    parts = []
    verts, faces, palette, shaders, smooth = [], [], [], [], []

    def vertex(xyz):
        verts.append(xyz)
        return len(verts) - 1

    def face(indices, material, polished=False):
        if material not in palette:
            palette.append(material)
        faces.append(tuple(indices))
        shaders.append(palette.index(material))
        smooth.append(polished)

    def finish(name):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(verts, [], faces)
        for key in palette:
            mesh.materials.append(M[key])
        for p, m, s in zip(mesh.polygons, shaders, smooth):
            p.material_index = m
            p.use_smooth = s
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        parts.append(obj)
        for entries in (verts, faces, palette, shaders, smooth):
            entries.clear()

    def polar(r, a, z):
        return (r * cos(a), r * sin(a), z)

    # The outgoing edge of each turning station owns its finish. The mint
    # emitter sits behind the outer lip, above a separate dark lower reveal.
    profile = [
        (0, -5, 'ink'),
        (33.8, -5, 'slate'), (34.5, -4.74, 'night'),
        (34.6, -4.55, 'brass'), (34.6, -4.44, 'gold'),
        (35.5, -4.30, 'night'), (35.7, -4.15, 'slate'),
        (35.7, -3.99, 'ink'), (35.17, -3.85, 'teal'),
        (35.17, -3.71, 'mint'), (35.17, -3.30, 'teal'),
        (35.17, -3.16, 'ink'), (36.02, -3.13, 'brass'),
        (36.42, -2.91, 'gold'), (36.42, -2.77, 'night'),
        (36.25, -2.69, 'night'), (36.25, -1.03, 'slate'),
        (36.42, -0.95, 'gold'), (36.42, -0.80, 'night'),
        (36.91, -0.69, 'slate'), (37, -0.53, 'brass'),
        (37, -0.32, 'gold'), (36.7, -0.08, 'night'),
        (36.4, 0, 'night'), (35.8, 0, 'brass'),
        (35.62, -0.08, 'ink'), (35.62, -0.17, 'teal'),
        (35.48, -0.23, 'mint'), (35.14, -0.23, 'teal'),
        (35, -0.17, 'ink'), (35, -0.08, 'gold'),
        (34.86, 0, 'night'), (34.51, 0, 'night'),
        (34.36, -0.06, 'night'), (0, -0.06, 'night'),
    ]
    n = 160
    rings = []
    for r, z, _ in profile:
        if r:
            rings.append([vertex(polar(r, tau * i / n, z)) for i in range(n)])
        else:
            rings.append([vertex((0, 0, z))] * n)
    for a, b, (r, z, key), (r2, z2, _) in zip(rings, rings[1:], profile, profile[1:]):
        for i in range(n):
            j = (i + 1) % n
            face(dict.fromkeys((a[i], a[j], b[j], b[i])), key, z != z2)
    finish("Meridian • Lacquered case")

    # Fine engraving, grouped by process for editing. Face-up inlays are
    # single-sided, on independent depth levels below the rim's zero plane.
    def orbit(rx, ry, width, angle, key, z):
        a, b = cos(angle), sin(angle)
        arc = []
        for j in range(n):
            c, s = cos(j * tau / n), sin(j * tau / n)
            line = []
            for d in (-width/2, width/2):
                u, v = (rx + d) * c, (ry + d) * s
                line.append(vertex((a*u - b*v, a*v + b*u, z)))
            arc.append(line)
        for p, q in zip(arc, arc[1:] + arc[:1]):
            face((p[0], p[1], q[1], q[0]), key)

    for r, w, key in [(34.08, .14, 'brass'), (31.65, .10, 'brass'),
                      (30.94, .18, 'gold'), (26.1, .095, 'slate'),
                      (14.55, .12, 'brass'), (8.3, .16, 'teal')]:
        orbit(r, r, w, 0, key, -.049)
    orbit(29.3, 17.6, .14, pi/5, 'brass', -.042)
    orbit(28.8, 19.4, .115, -pi/5, 'teal', -.039)
    finish("Meridian • Ecliptic rings")

    def radial(a, coords, key, z):
        c, s = cos(a), sin(a)
        face([vertex((c*x - s*y, s*x + c*y, z)) for x, y in coords], key)

    for j in range(144):
        a = tau * j / 144
        if j % 18 == 0:
            radial(a, [(31.98, 0), (33.05, -.52), (33.87, 0), (33.05, .52)],
                   'mint' if j % 36 == 0 else 'gold', -.029)
            continue
        major = j % 3 == 0
        inner = 32.13 if major else 33.06
        width = .108 if major else .064
        radial(a, [(inner, -width), (33.73, -width), (33.73, width), (inner, width)],
               'gold' if major else 'brass', -.029)
    for i in range(8):
        a = (i + .5)*pi/4
        radial(a, [(26.2, 0), (28.9, -.84), (28, 0), (28.9, .84)], 'gold', -.024)
        radial(a, [(28.5, 0), (29.3, -.34), (30.1, 0), (29.3, .34)], 'mint', -.024)
    finish("Meridian • 144 divisions")

    # Each needle has a narrow central ridge and two bevel colours. Opposed
    # needles terminate at different radii to keep the large compass points clear.
    for i in range(8):
        a = i*pi/4
        r = 29.85 if i % 2 == 0 else 22.6
        width = 3.02 if i % 2 == 0 else 2.43
        z = -.016 if i % 2 == 0 else -.023
        radial(a, [(2, 0), (8.5, -width), (r, 0)],
               'brass' if i % 2 == 0 else 'teal', z)
        radial(a, [(2, 0), (r, 0), (8.5, width)],
               'slate' if i % 2 == 0 else 'ink', z)
        radial(a, [(8.5, width-.33), (r-.7, 0), (r, 0), (8.5, width)],
               'gold', z+.004)
        radial(a, [(10.7, 0), (13.4, -.38), (r-4.7, 0), (13.4, .38)],
               'night', z+.005)
        radial(a, [(15.1, 0), (16.1, -.19), (r-5.25, 0), (16.1, .19)],
               'mint', z+.009)
    orbit(4.65, 4.65, .34, 0, 'gold', -.005)
    for i in range(8):
        a = i*pi/4
        radial(a, [(0, 0), (4.44, 0), (3.13, 3.13)], 'teal', -.004)
        radial(a, [(0, 0), (1.87, 0), (1.32, 1.32)], 'mint', 0)
    finish("Meridian • Compass rose")

    # Local distance along the curved side wall and height map to a radial
    # surface instead of a flat plaque, so the ends hug the rim closely.
    def rim(a, points, key, r):
        face([vertex(polar(r, a + u/36.25, -1.86 + h)) for u,h in points],key)

    for i in range(8):
        a = i*pi/4
        rim(a, [(-2, 0), (0, -.8), (2, 0), (0, .8)], 'gold', 36.47)
        rim(a, [(-1.5, 0), (0, -.55), (1.5, 0), (0, .55)], 'ink', 36.51)
        rim(a, [(-.94, 0), (0, -.38), (.94, 0), (0, .38)], 'mint', 36.54)
        for sign in (-1, 1):
            for j in range(2):
                span = 1.15 + j*.86
                poly = [(span, -.6), (span+.41, -.6), (span+1.18, 0),
                        (span+.41, .6), (span, .6), (span+.75, 0)]
                rim(a, [(u*sign, v) for u,v in poly[::sign]],
                    'gold' if j == 0 else 'brass', 36.45)
            for j in range(3):
                start = 3.05 + j*3
                poly = [(start, -.09), (start+3, -.09), (start+3,.09), (start,.09)]
                rim(a, [(u*sign, v) for u,v in poly[::sign]], 'brass', 36.42)
        rim(a+pi/8, [(-1.7, 0), (0, -.47), (1.7, 0), (0, .47)], 'gold', 36.44)
    finish("Meridian • Heraldic band")
    return parts
