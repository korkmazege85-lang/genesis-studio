"""End-to-end character checks, using only a generated 10 mm quad and a fresh store."""
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from characters import Library
from core import digest
import vision


def quad(*, scale=False, shared=False, missing_index=False):
    # Interleave XYZ, normal and UV. Index 0 belongs to both triangles.
    binary = b"".join(struct.pack("<8f", x * .01, y * .01, 0., 0., 0., 1., x, y)
                      for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)])
    binary += struct.pack("<6H", 0, 1, 2, 0, 2, 9 if missing_index else 3)
    accessors = [
        dict(bufferView=0, byteOffset=offset, type=kind, componentType=5126, count=4)
        for offset, kind in ((0, "VEC3"), (12, "VEC3"), (24, "VEC2"))]
    accessors[0].update(min=[0, 0, 0], max=[.01, .01, 0])
    accessors.append(dict(bufferView=1, componentType=5123, type="SCALAR", count=6))
    part = dict(material=0, indices=3, attributes={"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2})
    nodes = [dict(children=[1]), dict(name="Yerel", mesh=0)]
    if scale:
        nodes[0]["scale"] = [1, 2, 1]
    doc = dict(asset={"version": "2.0"}, scene=0, scenes=[dict(nodes=[0])], nodes=nodes,
               buffers=[dict(byteLength=len(binary))], accessors=accessors,
               bufferViews=[dict(buffer=0, byteOffset=0, byteLength=128, byteStride=32, target=34962),
                            dict(buffer=0, byteOffset=128, byteLength=12, target=34963)],
               meshes=[dict(name="0", primitives=[part] * (2 if shared else 1))],
               materials=[dict(name="Göz çevresi")])
    meta = json.dumps(doc, ensure_ascii=False).encode()
    meta += b" " * (-len(meta) % 4)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(meta) + len(binary), len(meta), b"JSON")
            + meta + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


class CharacterLibrary(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="genesis-quad-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.file = self.root / "Test.glb"
        self.file.write_bytes(quad())
        self.sha = digest(self.file)
        self.lib = Library(self.root / "store")

    def tearDown(self):
        self.assertEqual(self.sha, digest(self.file))

    def test_indexed_topology_and_region_survive_preview(self):
        original = self.lib.add(self.file)
        key = original["id"]
        self.assertEqual((original["vertices"], original["triangles"], original["parts"]), (4, 2, 1))
        report = self.lib.report(key)
        part = report["parts"][0]
        self.assertEqual((part["id"], part["display"], part["uv"]), ("0.0", "Göz çevresi", 1))
        topo = part["topology"]
        self.assertEqual((topo["edges"], topo["boundaryEdges"], topo["components"]), (5, 4, 1))
        self.assertAlmostEqual(topo["localArea"], .0001, delta=1e-9)
        for path in (self.lib.source(key), self.lib.preview(key)):
            point = vision.region(path, "0.0", 0, limit=2)
            self.assertEqual((point["adjacentCount"], point["faces"]), (3, 2))
            self.assertEqual([p["index"] for p in point["adjacent"]], [1, 2])
            tip = vision.region(path, "0.0", 1)
            self.assertEqual((tip["adjacentCount"], tip["faces"]), (2, 1))
            self.assertAlmostEqual(1000 * tip["local"][0], 10, places=5)
            self.assertEqual(tip["rawUV"], [1, 0])
        with self.assertRaises(ValueError):
            vision.region(self.file, "0.0", -1)

    def test_reference_guard_dedup_and_restart(self):
        ref = self.lib.add(self.file)
        key = ref["id"]
        self.assertEqual(self.lib.add(self.file, name="Renamed.GLB"), ref)
        with self.assertRaises(ValueError):
            self.lib.move(key, "0.0", 0, "Z", .4, 5, "forbidden")
        with self.assertRaises(ValueError):
            self.lib.checkout(key)
        with self.assertRaises(ValueError):
            self.lib.add(self.file, "project", parent=key)
        self.assertEqual(self.lib.items(), [ref])
        project = self.lib.add(self.file, "project")
        self.assertNotEqual(project["id"], key)
        reopened = Library(self.root / "store")
        self.assertEqual(reopened.add(self.file, "project"), project)
        self.assertEqual(len(reopened.items()), 2)
        self.assertEqual(reopened.check(key), {"ok": True, "sha": self.sha})

    def test_sculpt_mm_roundtrip_dedup_and_sibling_versions(self):
        base = self.lib.add(self.file, "project")["id"]
        args = (base, "0.0", 0, "Z", .4, 5, "raise-1")
        first = self.lib.move(*args)
        child = first["item"]["id"]
        facts = first["measurement"]
        self.assertEqual(first["item"]["parent"], base)
        self.assertTrue(facts["topologyPreserved"])
        self.assertEqual((facts["vertices"], facts["triangles"]), (1, 2))
        self.assertAlmostEqual(facts["actualMm"], .4, places=5)
        self.assertEqual(Library(self.root / "store").move(*args), first)
        with self.assertRaises(ValueError):
            self.lib.move(base, "0.0", 0, "Z", .8, 5, "raise-1")
        for path in (self.lib.raw(child), self.lib.preview(child)):
            self.assertAlmostEqual(vision.region(path, "0.0", 0)["local"][2], .0004, places=8)
            for i in (1, 2, 3):
                self.assertEqual(vision.region(path, "0.0", i)["local"][2], 0)
            with vision.opened(path) as (doc, blob):
                prim = doc["meshes"][0]["primitives"][0]
                normals = vision.accessor(doc, blob, prim["attributes"]["NORMAL"])
                np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-6)
                self.assertGreater(normals[0, 0], 0)
        before = self.lib.report(base)["parts"][0]
        after = self.lib.report(child)["parts"][0]
        self.assertEqual(before["indices"], after["indices"])
        self.assertNotEqual(before["shape"], after["shape"])
        sibling = self.lib.move(base, "0.0", 0, "Z", -2, 20, "down")["item"]
        self.assertEqual(sibling["parent"], base)
        self.assertNotEqual(sibling["id"], child)
        # Smoothstep attenuation at half the brush radius.
        self.assertAlmostEqual(vision.region(self.lib.raw(sibling["id"]), "0.0", 1)["local"][2] * 1000,
                               -1, places=5)
        self.assertEqual(len(self.lib.items()), 3)
        self.assertEqual(self.lib.check(base)["sha"], self.sha)

    def test_aliased_primitive_unchanged(self):
        src, out = self.root / "instance.glb", self.root / "out.glb"
        src.write_bytes(quad(shared=True))
        vision.sculpt(src, out, "0.0", 0, "Z", 2, 5)
        self.assertAlmostEqual(vision.region(out, "0.0", 0)["local"][2] * 1000, 2, places=5)
        self.assertEqual(vision.region(src, "0.1", 0), vision.region(out, "0.1", 0))

    def test_inversion_scale_and_invalid_move_rejected(self):
        key = self.lib.add(self.file, "project")["id"]
        for vertex, axis, amount, radius in ((0, "X", 15, 5), (1, "Z", 0, 1),
                                             (0, "Z", .4, 0), (4, "Z", 1, 1),
                                             (0, "Z", float("nan"), 3), (0, "X", 1, True)):
            with self.subTest(axis=axis, amount=amount, vertex=vertex, radius=radius):
                with self.assertRaises(ValueError):
                    self.lib.move(key, "0.0", vertex, axis, amount, radius, "fail")
        self.assertEqual(len(self.lib.items()), 1)
        scaled = self.root / "scaled.glb"
        scaled.write_bytes(quad(scale=True))
        with self.assertRaises(ValueError):
            vision.sculpt(scaled, self.root / "forbidden.glb", "0.0", 0, "Z", 2, 5)
        self.assertFalse((self.root / "forbidden.glb").exists())

    def test_integrity_for_all_archived_files(self):
        key = self.lib.add(self.file)["id"]
        for path, read in ((self.lib.preview(key), self.lib.preview),
                           (self.lib.getfile(key, "report.json"), self.lib.report),
                           (self.lib.source(key), self.lib.raw)):
            saved = path.read_bytes()
            path.write_bytes(saved + b"x")
            for getter in (read, self.lib.check):
                with self.assertRaises(ValueError):
                    getter(key)
            with self.assertRaises(ValueError):
                self.lib.add(self.file)
            path.write_bytes(saved)
        self.assertTrue(self.lib.check(key)["ok"])

    def test_bad_uploads_leave_no_assets(self):
        raw = self.file.read_bytes()
        for payload, length in ((raw, len(raw) + 1), (raw[:-1], len(raw) - 1),
                                (quad(missing_index=True), len(raw))):
            with self.assertRaises(ValueError):
                self.lib.upload(io.BytesIO(payload), length, "partial.glb")
        self.assertEqual(self.lib.items(), [])
        self.assertFalse(any(self.lib.objects.iterdir()))

    def test_blender_save_during_conversion_cannot_publish_partial_snapshot(self):
        parent = self.lib.add(self.file, "project", name="A"*170 + ".glb")
        base = parent["id"]
        with patch("character_blend.make_copy", lambda src, dst: dst.write_bytes(b"initial")):
            cid = self.lib.checkout(base)["id"]
        work = self.lib.copies / (cid + ".blend")
        work.write_bytes(b"before-save")
        def concurrent_save(src, dst):
            self.assertEqual(src.read_bytes(), b"before-save")
            work.write_bytes(b"after-save")
            dst.write_bytes(quad())
        with patch("character_blend.convert", concurrent_save):
            with self.assertRaisesRegex(ValueError, "değişti"):
                self.lib.take(base, cid)
        self.assertEqual(self.lib.items(), [parent])
        self.assertEqual(len(list(self.lib.objects.iterdir())), 1)
        self.assertTrue(self.lib.working(base)[0]["changed"])
        with patch("character_blend.convert", lambda src, dst: dst.write_bytes(quad())):
            child = self.lib.take(base, cid)
            self.assertEqual(self.lib.source(child["id"]).read_bytes(), b"after-save")
            self.assertEqual(child["parent"], base)
            self.assertFalse(self.lib.working(base)[0]["changed"])
            self.assertEqual(work.read_bytes(), b"after-save")
            with self.assertRaisesRegex(ValueError, "değişiklik yok"):
                self.lib.take(base, cid)

    def test_competing_imports_converge_to_one_operation(self):
        # Simulate a second client publishing after preflight but before INSERT.
        original = vision.inspect_glb
        other = Library(self.root / "store")
        result = []
        def interleave(src):
            with patch("vision.inspect_glb", original):
                result.append(other.add(self.file))
            return original(src)
        with patch("vision.inspect_glb", interleave):
            accepted = self.lib.add(self.file)
        self.assertEqual([accepted], result)
        self.assertEqual(self.lib.items(), result)
        self.assertEqual(len(list(self.lib.objects.iterdir())), 1)

    def test_reusing_blender_snapshot_never_loses_next_edit(self):
        parent = self.lib.add(self.file, "project")
        base = parent["id"]
        with patch("character_blend.make_copy", lambda src, dst: dst.write_bytes(b"initial")):
            cid = self.lib.checkout(base)["id"]
        work = self.lib.copies / (cid + ".blend")
        with patch("character_blend.convert", lambda src, dst: dst.write_bytes(quad())):
            versions = []
            for saved in (b"a", b"b", b"a"):
                work.write_bytes(saved)
                versions.append(self.lib.take(base, cid))
                self.assertFalse(self.lib.working(base)[0]["changed"])
        self.assertEqual(versions[0], versions[2])
        self.assertNotEqual(versions[0], versions[1])
        self.assertEqual(len(self.lib.items()), 3)


if __name__ == "__main__":
    unittest.main()
