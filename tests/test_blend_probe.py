"""Native scene statistics with real Blender and disposable source files."""
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blend_probe import scan
from core import blender_path


SCENE = """
import bpy, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
s = bpy.context.scene
s.name = "Deneme"
s.frame_set(27)
bpy.ops.object.armature_add()
rig = bpy.context.object
bpy.ops.mesh.primitive_plane_add()
mesh = bpy.context.object
mesh.shape_key_add(name="Basis")
mesh.shape_key_add(name="Smile")
mesh.shape_key_add(name="Blink")
for name in ("Skin", "Extra"):
    mesh.modifiers.new(name, "ARMATURE").object = rig
mesh.hide_render = True
bpy.ops.mesh.primitive_plane_add()
other = bpy.context.object
other.shape_key_add(name="Basis")
other.modifiers.new("Unassigned", "ARMATURE")
bpy.data.actions.new("Stored").use_fake_user = True
outside = bpy.data.scenes.new("Excluded")
outside.collection.objects.link(rig.copy())
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""


class NativeProbe(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "karakter ü.blend"

    def test_original_scene_read_only(self):
        try:
            exe = blender_path()
        except ValueError:
            self.skipTest("Blender is not installed")
        script = self.root / "create.py"
        script.write_text(SCENE, encoding="utf8")
        subprocess.run([exe, "--background", "--factory-startup", "--disable-autoexec",
                        "--offline-mode", "--python-exit-code", "1", "--python", str(script),
                        "--", str(self.src)], cwd=self.root, timeout=90, check=True, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        before = (self.src.stat().st_mtime_ns, self.src.read_bytes(), set(self.root.iterdir()))
        report = scan(self.src)
        self.assertEqual((self.src.stat().st_mtime_ns, self.src.read_bytes(), set(self.root.iterdir())), before)
        self.assertEqual({k: report[k] for k in ("armatures", "bones", "boundMeshes", "shapes",
                                                "actions", "frame", "meshes", "scene")},
                         dict(armatures=1, bones=1, boundMeshes=1, shapes=2, actions=1, frame=27,
                              meshes=2, scene="Deneme"))

    def test_launch_flags_and_failure(self):
        self.src.write_bytes(b"original")
        with patch("core.blender_path", return_value="blender"), patch(
                "subprocess.run", return_value=subprocess.CompletedProcess([], 1)) as run:
            with self.assertRaises(ValueError):
                scan(self.src)
            args = run.call_args.args[0]
            for flag in ("--background", "--factory-startup", "--disable-autoexec", "--offline-mode"):
                self.assertIn(flag, args)
            self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())
            self.assertEqual(self.src.read_bytes(), b"original")

    def test_bad_input_not_opened(self):
        wrong = self.root / "model.glb"
        wrong.write_bytes(b"glTF")
        with patch("subprocess.run", side_effect=AssertionError("unexpected Blender launch")):
            for path in (wrong, self.src):
                with self.assertRaises(ValueError):
                    scan(path)


if __name__ == "__main__":
    main()
