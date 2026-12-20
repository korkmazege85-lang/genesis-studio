"""Real Blender integration with disposable synthetic inputs. No user assets required."""
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import character_blend as bridge


class BlenderSafety(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="genesis-blend-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_no_clobber_or_wrong_extensions(self):
        src = self.root / "input.blend"
        dst = self.root / "preview.glb"
        src.write_bytes(b"source")
        dst.write_bytes(b"existing")
        with patch.object(bridge, "blender_path", side_effect=AssertionError("unexpected provider")):
            with self.assertRaises(ValueError):
                bridge.convert(src, dst)
            with self.assertRaises(ValueError):
                bridge.convert(src, src)
            with self.assertRaises(ValueError):
                bridge.make_copy(src, self.root / "wrong.glb")
        self.assertEqual(src.read_bytes(), b"source")
        self.assertEqual(dst.read_bytes(), b"existing")

    def test_bad_glb_or_external_uris_rejected_before_import(self):
        src, dst = self.root / "input.glb", self.root / "result.blend"
        samples = [b"", b"glTF"]
        for field in ("images", "buffers"):
            raw = json.dumps({"meshes":[{}], field:[{"uri":"../outside.png"}]}).encode()
            raw += b" " * (-len(raw) % 4)
            samples.append(struct.pack("<4sIII4s", b"glTF", 2, 20+len(raw), len(raw), b"JSON") + raw)
        with patch.object(bridge, "blender_path", side_effect=AssertionError("unexpected provider")):
            for sample in samples:
                src.write_bytes(sample)
                with self.assertRaises(ValueError):
                    bridge.make_copy(src, dst)
                self.assertFalse(dst.exists())

    def test_failed_export_does_not_publish_or_touch_source(self):
        src, dst = self.root / "input.blend", self.root / "result.glb"
        src.write_bytes(b"source")
        with patch.object(bridge, "blender_path", return_value="fake"), patch.object(
                bridge.subprocess, "run", return_value=subprocess.CompletedProcess([], 1)) as run:
            with self.assertRaises(ValueError):
                bridge.convert(src, dst)
            for flag in ("--factory-startup", "--offline-mode", "--disable-autoexec", "--background"):
                self.assertIn(flag, run.call_args.args[0])
        self.assertEqual(src.read_bytes(), b"source")
        self.assertEqual(list(self.root.iterdir()), [src])


FIXTURE = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
s=bpy.context.scene
s.unit_settings.system='METRIC'
s.unit_settings.scale_length=.01
def add(name,data):
    obj=bpy.data.objects.new(name,data)
    s.collection.objects.link(obj)
    return obj
parent=add("Head",None)
parent.location=(4,0,120)
m=bpy.data.meshes.new("Eye")
m.from_pydata([(0,0,0),(10,0,0),(0,0,20)], [], [(0,1,2)])
m.update()
colors=m.color_attributes.new("Tint","FLOAT_COLOR","POINT")
colors.data.foreach_set('color',[1,0,0,1, 0,1,0,1, 0,0,1,1])
mat=bpy.data.materials.new("Test tint")
mat.use_nodes=True
attr=mat.node_tree.nodes.new("ShaderNodeAttribute")
attr.attribute_name="Tint"
bs=mat.node_tree.nodes.get("Principled BSDF")
for key in ('Base Color','Emission Color'):
    mat.node_tree.links.new(attr.outputs["Color"], bs.inputs[key])
bs.inputs["Emission Strength"].default_value=.5
m.materials.append(mat)
eye=add("Iris",m)
eye.parent=parent
eye.location=(1,-9,0)
hide=add('Off',m)
hide.hide_set(True)
c=bpy.data.curves.new("Lid","CURVE")
c.dimensions='3D'
c.bevel_depth=.5
line=c.splines.new('POLY')
line.points.add(1)
line.points[0].co=(0,0,0,1)
line.points[1].co=(2,0,0,1)
add("Lid",c).parent=parent
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


class BlenderRoundtrip(unittest.TestCase):
    def test_units_curve_tint_snapshot_and_packed_copy(self):
        try:
            exe = bridge.blender_path()
        except ValueError as exc:
            self.skipTest(str(exc))
        with tempfile.TemporaryDirectory(prefix="genesis-char-") as temp:
            root = Path(temp)
            source, output = root / "Yüz 1.blend", root / "preview.glb"
            proc = subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec",
                                   "--offline-mode", "--python-exit-code", "1", "--python-expr",
                                   FIXTURE, "--", str(source)], capture_output=True, timeout=90)
            self.assertEqual(proc.returncode, 0, proc.stdout[-600:])
            start = source.read_bytes()
            report = bridge.convert(source, output)
            self.assertEqual(source.read_bytes(), start)
            self.assertEqual((report["objects"], report["curves"]), (2, 1))
            self.assertEqual(report["bytes"], output.stat().st_size)
            self.assertAlmostEqual(report["scale"], .01)
            self.assertTrue(report["static"])
            doc = bridge._embedded(output)
            primitive = next(p for m in doc["meshes"] for p in m["primitives"]
                             if "COLOR_0" in p["attributes"])
            position = doc["accessors"][primitive["attributes"]["POSITION"]]
            for axis, expected in zip(position["min"], (.05, 1.2, .09)):
                self.assertAlmostEqual(axis, expected, places=6)
            for axis, expected in zip(position["max"], (.15, 1.4, .09)):
                self.assertAlmostEqual(axis, expected, places=6)
            material = doc["materials"][primitive["material"]]
            self.assertTrue(material["doubleSided"])
            self.assertEqual(material.get("emissiveFactor", [0,0,0]), [0,0,0])
            original = output.read_bytes()
            copy = root / "editable.blend"
            result = bridge.make_copy(output, copy)
            self.assertEqual(output.read_bytes(), original)
            self.assertTrue(copy.is_file())
            self.assertGreaterEqual(result["meshes"], 2)
            second = bridge.convert(copy, root / "checked.glb")
            self.assertEqual(report["triangles"], second["triangles"])


if __name__ == '__main__':
    unittest.main()
