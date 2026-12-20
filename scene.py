"""Aperture 01 • Original GENESIS optical test fixture, modeled in millimeters.

Call build() only in the isolated, factory-startup Blender worker.
No downloaded assets, external files, handlers, modifiers or live dependencies.
"""

from math import cos, sin, radians, tau
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon


def _material(name, rgb, metal, rough, glow=0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = *rgb, 1
    m.metallic = metal
    m.roughness = rough
    if m.node_tree is None:
        m.use_nodes = True
    shader = m.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    if glow:
        m["glow"] = glow
        shader.inputs["Emission Color"].default_value = (*rgb, 1)
        shader.inputs["Emission Strength"].default_value = glow
    return m


class Part:
    """Sweep a closed cross-section around the optical axis, optionally partway."""

    def __init__(self, gid, label):
        self.gid, self.label = gid, label
        self.xyz, self.polys, self.paint, self.palette = [], [], [], []

    def face(self, indices, paint):
        if paint not in self.palette:
            self.palette.append(paint)
        self.paint.append(self.palette.index(paint))
        self.polys.append(indices)

    def lathe(self, profile, paint, n=144, start=0, length=360, skew=0, origin=(0, 0)):
        """Profile runs outward across the bottom, inward over the top.

        Optional third coordinate specifies the material for the next edge.
        A material may be a function of segment index for radial scoring.
        """
        full = length == 360
        rings = []
        for p in profile:
            r, z = p[:2]
            count = n + (not full) if r else 1
            a0 = radians(start + skew * (r - profile[0][0]))
            row = []
            for i in range(count):
                a = a0 + radians(length * i / n)
                row.append(len(self.xyz))
                self.xyz.append(((origin[0]+r*cos(a))*.001,
                                 (origin[1]+r*sin(a))*.001, z*.001))
            rings.append(row)
        for j, p in enumerate(profile):
            row, nxt = rings[j], rings[(j+1) % len(rings)]
            if len(row) == len(nxt) == 1:
                continue
            mat = p[2] if len(p) > 2 else paint
            for i in range(n):
                ids = (row[i % len(row)], row[(i+1) % len(row)],
                       nxt[(i+1) % len(nxt)], nxt[i % len(nxt)])
                self.face(list(dict.fromkeys(ids)), mat(i) if callable(mat) else mat)
        if not full:
            flat = [Vector((p[0], p[1], 0)) for p in profile]
            for tri in tessellate_polygon([flat]):
                # Cross section faces -Y at start, +Y at end.
                a, b, c = (flat[t] for t in tri)
                order = tri if (b-a).cross(c-a).z > 0 else tri[::-1]
                self.face([rings[t][0] for t in order], paint)
                self.face([rings[t][-1] for t in reversed(order)], paint)

    def strip(self, r0, r1, z0, z1, paint, *args, **kw):
        self.lathe([(r0,z0),(r1,z0),(r1,z1),(r0,z1)], paint, *args, **kw)

    def finish(self):
        mesh = bpy.data.meshes.new(self.gid)
        mesh.from_pydata(self.xyz, [], self.polys)
        for m in self.palette:
            mesh.materials.append(m)
        mesh.polygons.foreach_set("material_index", self.paint)
        mesh.polygons.foreach_set("use_smooth", [True] * len(self.polys))
        mesh.update()
        mesh.set_sharp_from_angle(angle=radians(26))
        obj = bpy.data.objects.new(self.label, mesh)
        obj["gid"], obj["label"] = self.gid, self.label
        bpy.context.scene.collection.objects.link(obj)
        return obj


def build():
    for ob in list(bpy.context.scene.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1
    scene.unit_settings.length_unit = "MILLIMETERS"
    scene["fixture"] = "GENESIS / Aperture 01"

    black = _material("Bazalt", (.013,.018,.027), .45,.35)
    ti = _material("Titanyum", (.095,.126,.168), .8,.31)
    steel = _material("Çelik", (.37,.44,.53), .91,.23)
    silver = _material("Gümüş", (.73,.79,.88), .94,.17)
    ceramic = _material("Sedef", (.54,.628,.71), .36,.27)
    bronze = _material("Bronz", (.41,.155,.048), .88,.28)
    gold = _material("Şampanya", (.90,.49,.18), .87,.21)
    copper = _material("Bakır", (.65,.26,.09), .74,.24)
    dark = _material("Obsidiyen", (.003,.009,.022), .24,.09)
    blue = _material("Safir", (.003,.055,.12), .43,.115)
    teal = _material("Turkuaz", (.006,.235,.33), .34,.155,.28)
    aqua = _material("Akuamarin", (.005,.55,.63), .28,.13,.52)
    light = _material("Foton", (.025,.80,.91), .18,.17,1.42)
    white = _material("Işık", (.6,.96,1), .09,.13,1.6)

    # An opaque, convex optical insert. Irregular glints taper into the pupil.
    def rays(density):
        def glint(i):
            v = .5 + .23*sin(i*2.716)+.18*cos(i*1.381)+.09*cos(i*.67)
            return [blue,teal,aqua,light][max(0,min(3,int(4*v + density)))]
        return glint

    lens = Part("lens", "İris merceği")
    lens.lathe([(0,12), (22.84,12), (23.4,12.47), (23.4,14.12),
                (23.18,14.68,blue), (22.74,15.06,dark), (21.6,15.64,teal),
                (21.25,15.82,aqua), (20.96,15.96,blue), (20.45,16.2,teal),
                (19.76,16.52,blue), (19.15,16.79,dark), (18.4,17.12,blue),
                (17.55,17.48,rays(-1.8)), (16.5,17.90,rays(-1.25)),
                (15.43,18.29,rays(-.7)), (14.6,18.58,rays(-.28)),
                (13.4,18.97,rays(.1)), (12.3,19.29,rays(.6)),
                (11.15,19.61,rays(1.25)), (10.72,19.72,light),
                (10.28,19.81,white), (10.06,19.86,aqua), (9.62,19.95,blue),
                (9.38,20.0,dark), (8.5,20.18,blue), (8.31,20.22,dark),
                (6.35,20.55), (4,20.82), (2,20.955), (0,21)],
               dark, n=192)
    lens.finish()

    ring = Part("ring", "Mercek yatağı")
    ring.lathe([(20,5), (28,5), (29,6), (29,10.9,bronze), (28.65,11.3),
                (28.65,12.68,gold), (28,13.33), (26.2,13.33,bronze),
                (26.04,13.17), (25.7,13.17,gold), (25.54,13.33),
                (25.1,13.33), (24.78,14,gold), (24,14,bronze), (23.65,13.65),
                (23.65,11.7,black), (20,11.7)], copper)
    ring.finish()

    dial = Part("dial", "Odak kadranı")
    dial.lathe([(29.22,4), (37.35,4), (37.35,8.6,steel), (36.75,9.2),
                (35.8,9.2,black), (35.1,9.9), (31.3,9.9,steel), (30.94,10.26),
                (30.94,10.7,silver), (30.54,11.1), (29.8,11.1), (29.22,10.52)],ti)
    dial.strip(31.95,32.14,9.9,9.96,gold)
    dial.strip(35.2,35.52,9.8,9.92,light)
    for i in range(120):
        major = (i % 5 == 0)
        dial.strip(32.5 if major else 33.63, 34.84,9.9,9.99,
                   gold if major else ceramic, 1,i*3,.8 if major else .32)
    for i in range(60):
        dial.strip(26.53,27.64,13.33,13.4,black,1,i*6,.88)
    dial.finish()

    shell = Part("shell", "Optik gövde")
    shell.lathe([(0,-20),(39.5,-20,steel),(42,-18), (42,-17,black),
                 (47,-17,steel),(48,-16), (48,-15), (51,-15), (51,-2),
                 (54,-2), (54,2),(52,4), (37,4), (29,4), (29,5), (0,5)], black)
    shell.finish()

    collar = Part("collar", "Alt bilezik")
    collar.lathe([(51.06,-15.6),(51.85,-15.6,steel), (53.5,-14.1),
                  (53.5,-12.6,steel), (54,-12.1), (54,-10.75,silver),
                  (53.68,-10.43), (52.2,-10.43), (52.2,-8.8,steel),
                  (54,-8.8), (55.1,-7.7), (55.1,-5), (51.06,-5)],ti)
    collar.strip(52.26,52.44,-10.3,-9.0,light)
    collar.strip(53.51,53.66,-13.82,-13.23,gold)
    collar.finish()

    fins = Part("fins", "Soğutma kanatları")
    for i in range(72):
        fins.lathe([(55.22,-7.2),(57.46,-7.2,steel),(58.24,-6.42),
                    (58.24,-3.2), (55.22,-3.2)],ti,2,i*5,3.42,.62)
    fins.finish()

    rim = Part("rim", "Taşıyıcı çember")
    rim.lathe([(54.1,-4.94),(55.18,-4.94),(55.18,-3.07),
               (58.8,-3.07,steel),(60,-1.87),(60,.24,silver),(59.45,.79),
               (57.23,.79,black),(57.23,.44), (54.1,.44)],ti)
    rim.strip(59.96,60,-1.63,-1.39,gold)
    rim.finish()

    # Alternating large, canted armor plates and narrow inspection wells.
    plates = Part("plates", "Zırh panelleri")
    trim = Part("trim", "Bakır raylar")
    marks = Part("indicators", "Durum göstergeleri")
    hardware = Part("hardware", "Bağlantı pimleri")
    for i in range(6):
        start = i*60 - 28
        skew = .49
        plates.lathe([(37.65,4.34),(56.34,4.34),(56.34,1.11),
                      (58.52,1.11,steel),(59.29,1.88),(59.29,5.48,steel),
                      (57.19,7.58,silver),(56.37,7.97),
                      (52.48,8.21), (52,8.21,ti),(51.75,7.96,ti),
                      (50.68,8.03,steel),(50.44,8.28),
                      (40.04,8.97,silver),(38.2,8.97,steel),(37.65,8.42)],
                     ceramic, 26,start,55,skew)
        trim.lathe([(37.68,4.2),(57.77,4.2),(57.77,5.31,gold),(55.8,7.28),
                    (39.05,8.45,gold),(37.68,7.09)],bronze,3,start+55.55,3.9,skew)
        trim.strip(58.22,58.44,.81,1.09,gold,26,start+9.8,55)
        marks.lathe([(41.92,8.30),(49.1,7.8),(49.1,7.99),(41.92,8.5)],
                    light,2,start+58.95,1.38,skew)
        marks.strip(51,51.63,8.08,8.20,ti,16,start+11.4,43)
        marks.strip(51,51.63,8.08,8.22,light,3,start+8.44,2.2)
        marks.strip(59.28,59.38,2.37,4.78,ti,17,start+19,34)
        marks.strip(59.38,59.48,2.97,4.18,aqua,14,start+21,30)
        for j in range(3):
            marks.strip(59.28,59.39,2.63,4.76,black,2,start+13+j*1.5,.82)
        # Recessed hex sockets and nickel chamfers.
        for az in (start+8.8,start+54):
            center = 44.6*cos(radians(az)), 44.6*sin(radians(az))
            hardware.lathe([(0,8.44),(1.83,8.44),(1.83,8.86,steel),
                            (1.59,9.10),(1.36,9.1),(1.36,8.95),(0,8.95)],
                           black,24,origin=center)
            hardware.lathe([(.7,8.96),(1.22,8.96),(1.22,9.08,silver),
                            (1.09,9.21),(.7,9.21,black)],ti,6,az,origin=center)
        for j in range(4):
            a = start+28+j*1.56
            marks.lathe([(41.35,8.86),(47.35,8.45),(47.35,8.6),(41.35,9)],
                        black,2,a,.84,.86)
    for part in (plates, trim, marks, hardware):
        part.finish()

    for area in bpy.context.screen.areas if bpy.context.screen else []:
        if area.type == "VIEW_3D":
            view = area.spaces.active
            view.clip_start = .0005
            view.region_3d.view_distance = .218
            view.region_3d.view_location = (0,0,0)
            view.region_3d.view_rotation = Vector((-100,160,-115)).to_track_quat("-Z","Y")
            view.overlay.show_overlays = False
            view.shading.color_type = "MATERIAL"
            view.shading.light = "STUDIO"
    bpy.context.view_layer.update()
