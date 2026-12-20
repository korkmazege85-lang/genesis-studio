"""T01–T03. Run real headless Blender on disposable projects only."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core


def move(op, base=1, delta=0.4):
    return dict(action="move", base=base, gid="lens", delta=delta, op=op)


def external_edit(path):
    """Emulate a user's +0.2 mm move in a second, independent Blender process."""
    script = """
import bpy
scene = bpy.context.scene
obj = next(o for o in scene.objects if o.get('gid') == 'lens')
obj.location.z += 0.0002 / scene.unit_settings.scale_length
bpy.context.view_layer.update()
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
"""
    cmd = [core.blender_path(), "-b", "--factory-startup", "--disable-autoexec",
           "--offline-mode", str(path), "--python-exit-code", "1", "--python-expr", script]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=150, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stdout.decode("utf-8", errors="replace")[-1500:])


class RoundTrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workspace = tempfile.TemporaryDirectory(prefix="genesis-tests-")
        cls.addClassCleanup(workspace.cleanup)
        cls.fixture = Path(workspace.name) / "fixture"
        core.Studio(cls.fixture).init()

    def setUp(self):
        # Copy an isolated seed, so every test starts from its own V1.
        folder = tempfile.TemporaryDirectory(prefix="genesis-test-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "sandbox"
        shutil.copytree(self.fixture, self.root)
        self.studio = core.Studio(self.root)
        self.v1 = self.studio.state()
        self.assertEqual(self.v1["head"], 1)

    def assert_shift(self, scene, delta):
        source = self.v1["scene"]
        self.assertEqual(scene["unit"], "mm")
        self.assertEqual(scene["up"], "Z")
        self.assertEqual(scene["mm_per_bu"], 1000.0)
        before = {p["id"]: p for p in source["parts"]}
        after = {p["id"]: p for p in scene["parts"]}
        self.assertEqual(before.keys(), after.keys())
        self.assertIn("ring", before)
        for gid, a in before.items():
            b = after[gid]
            self.assertEqual(a["topology"], b["topology"], gid)
            if gid != "lens":
                self.assertEqual(a["positions"], b["positions"], gid)
                continue
            self.assertNotEqual(a["positions"], b["positions"])
            for key in ("origin", "min", "max"):
                self.assertEqual(a[key][:2], b[key][:2])
                self.assertAlmostEqual(b[key][2] - a[key][2], delta, delta=0.001)
        self.assertAlmostEqual(scene["neighbor"]["height_mm"] - source["neighbor"]["height_mm"],
                               delta, delta=0.001)

    def test_t01_world_move_and_neighbors(self):
        result = self.studio.commit(move("first"))
        self.assertEqual(result, dict(version=2, branch="main", replay=False))
        scene = self.studio.state()["scene"]
        self.assert_shift(scene, 0.4)
        self.assertEqual(scene["neighbor"]["intersect_pairs"], 0)
        check = scene["verification"]
        self.assertAlmostEqual(check["actual_mm"], 0.4, delta=0.001)
        self.assertEqual(check["tolerance_mm"], 0.001)
        self.assertTrue(check["target"]["passed"])
        self.assertLessEqual(check["target"]["max_mm"], 0.001)
        self.assertEqual(check["other_max_mm"], 0)
        self.assertEqual(check["unchanged"], len(scene["parts"]) - 1)
        self.assertEqual(self.studio.integrity(1)["sha"], self.v1["sha"])
        self.assertEqual(self.studio.integrity(2)["sqlite"], "ok")

    def test_t02_checkout_external_save_import_replay(self):
        copy = self.studio.checkout(1)
        path = Path(copy["path"])
        self.assertEqual(core.digest(path), self.v1["sha"])
        request = dict(action="import", base=1, copy=copy["id"], op="external")
        with self.assertRaises(ValueError):
            self.studio.commit(request)
        external_edit(path)
        external_sha = core.digest(path)
        self.assertNotEqual(external_sha, self.v1["sha"])
        imported = self.studio.commit(request)
        self.assertEqual(imported, dict(version=2, branch="main", replay=False))
        self.assert_shift(self.studio.state()["scene"], 0.2)
        # Simulate a disconnected client replaying after process restart.
        fresh = core.Studio(self.root)
        self.assertEqual(fresh.commit(request), dict(version=2, branch="main", replay=True))
        with self.assertRaises(ValueError):
            fresh.commit(move("external"))
        self.assertEqual(len(fresh.state()["history"]), 2)
        self.assertEqual(fresh.integrity(2)["sha"], external_sha)
        self.assertEqual(fresh.integrity(1)["sha"], self.v1["sha"])

    def test_t03_stale_change_forks_and_restore_appends(self):
        self.studio.commit(move("current"))
        current_sha = self.studio.integrity(2)["sha"]
        stale = self.studio.commit(move("stale", delta=0.6))
        self.assertTrue(stale["branch"].startswith("conflict_"))
        self.assertEqual(stale["version"], 3)
        self.assertEqual(self.studio.state()["head"], 2)
        self.assert_shift(self.studio.state(2)["scene"], 0.4)
        change=self.studio.state(2)["changes"]
        self.assertEqual([c["id"] for c in change["changed"]], ["lens"])
        self.assertAlmostEqual(change["changed"][0]["center_delta_mm"][2],0.4,places=5)
        self.assertEqual(len(change["unchanged"]),10)
        self.assert_shift(self.studio.state(3)["scene"], 0.6)
        stale_sha = self.studio.integrity(3)["sha"]
        restored = self.studio.commit(dict(action="restore", base=2, target=1, op="undo"))
        self.assertEqual(restored, dict(version=4, branch="main", replay=False))
        state = self.studio.state()
        self.assertEqual(state["head"], 4)
        self.assertEqual(state["scene"], self.v1["scene"])
        history = {r["id"]: r for r in state["history"]}
        self.assertEqual({i: r["parent"] for i, r in history.items()}, {1: None, 2: 1, 3: 1, 4: 2})
        self.assertEqual(history[4]["origin"], 1)
        for version, sha in enumerate((self.v1["sha"], current_sha, stale_sha, self.v1["sha"]), 1):
            self.assertEqual(self.studio.integrity(version)["sha"], sha)

    def test_t03_tamper_rejected(self):
        with self.studio.sql() as db:
            folder, _ = self.studio.lookup(db, 1)
        blend = folder / "scene.blend"
        with blend.open("ab") as f:
            f.write(b"corrupt-sandbox")
        modified_sha = core.digest(blend)
        self.assertNotEqual(modified_sha, self.v1["sha"])
        with self.assertRaisesRegex(ValueError, "scene.blend"):
            self.studio.integrity(1)
        with self.assertRaises(ValueError):
            self.studio.commit(move("corrupt"))
        self.assertEqual(core.digest(blend), modified_sha)
        with self.studio.sql() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM revisions").fetchone()[0], 1)

    def test_t03_interrupted_adapter_keeps_journal_clean(self):
        def stop(out, mode, **job):
            (out / "scene.blend").write_bytes(b"truncated")
            raise subprocess.TimeoutExpired("blender", 150)

        with patch.object(core, "adapter", side_effect=stop):
            with self.assertRaises(subprocess.TimeoutExpired):
                self.studio.commit(move("interrupted"))
        fresh = core.Studio(self.root)
        self.assertEqual(fresh.state()["history"], self.v1["history"])
        self.assertEqual(fresh.integrity(1)["sqlite"], "ok")
        self.assertEqual(fresh.integrity(1)["sha"], self.v1["sha"])

    def test_t03_intersecting_lens_requires_review(self):
        rejected = self.studio.commit(move("intersect", delta=-1))
        self.assertTrue(rejected["branch"].startswith("review_"))
        self.assertEqual(self.studio.state()["head"], 1)
        proposal = self.studio.state(rejected["version"])["scene"]
        self.assert_shift(proposal, -1)
        self.assertGreater(proposal["neighbor"]["intersect_pairs"], 0)
        with self.assertRaises(ValueError):
            self.studio.commit(dict(action="restore", base=1, target=rejected["version"], op="force"))
        self.assertEqual(self.studio.state()["head"], 1)
        self.assertEqual(self.studio.integrity(1)["sha"], self.v1["sha"])


if __name__ == "__main__":
    unittest.main()
