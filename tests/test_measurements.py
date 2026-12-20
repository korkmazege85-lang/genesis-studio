"""Exercise real local measurements, provenance and memory in a disposable library."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from characters import Library
from measurements import measure
from memory import Memory


def model(path, dz=0):
    # A planar triangle and a second triangle piercing it. Only vertex 0 changes.
    data = struct.pack("<18f", 0, 0, dz, 1, 0, 0, 0, 1, 0,
                       .25, .25, -1, .25, .25, 1, .25, .5, 1)
    doc = dict(asset={"version": "2.0"}, scene=0, scenes=[dict(nodes=[0])],
               nodes=[dict(mesh=0)], buffers=[dict(byteLength=len(data))],
               bufferViews=[dict(buffer=0, byteOffset=i*36, byteLength=36) for i in range(2)],
               accessors=[dict(bufferView=i, componentType=5126, count=3, type="VEC3")
                          for i in range(2)],
               meshes=[dict(primitives=[dict(attributes={"POSITION": i}) for i in range(2)])])
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28+len(meta)+len(data), len(meta), b"JSON")
                     + meta + struct.pack("<I4s", len(data), b"BIN\0") + data)
    return path


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lib = Library(self.root / "store")
        self.memory = Memory(self.root / "memory.sqlite", self.root / "no-plan.md")
        self.left = self.lib.add(model(self.root / "sample.glb"))
        self.k = self.left["id"]

    def test_contact_without_save_has_no_side_effect(self):
        r = measure(self.lib, self.k, "contact", "0.0", other="0.1")
        self.assertEqual(r["overlapPairs"], 1)
        self.assertEqual(r["examples"], [[0, 0]])
        self.assertNotIn("evidence", r)
        self.assertEqual(self.memory.search(""), [])

    def test_contact_evidence_survives_reopen_and_is_not_a_decision(self):
        r = measure(self.lib, self.k, "contact", "0.0", other="0.1", save=self.memory)
        reopened = Memory(self.memory.path, self.root / "no-plan.md")
        hit, = reopened.search("Temas")
        self.assertEqual((hit["id"], hit["kind"]), (r["evidence"], "evidence"))
        self.assertIn(self.k, hit["source"])
        self.assertIn(self.left["sha"][:16], hit["source"])
        self.assertIn("0.0 ve 0.1", hit["text"])
        self.assertEqual(reopened.decisions("Temas"), [])

    def test_delta_records_both_sources(self):
        right = self.lib.add(model(self.root / "edit.glb", .125))
        r = measure(self.lib, self.k, "deviation", "0.0", other="0.0",
                    right=right["id"], save=self.memory)
        self.assertTrue(r["compatible"])
        self.assertEqual((r["changed"], r["max"], r["worst"]), (1, .125, 0))
        self.assertAlmostEqual(r["rms"], .125 / 3**.5)
        hit, = self.memory.search("")
        self.assertEqual(hit["id"], r["evidence"])
        for item in (self.left, right):
            self.assertIn(item["id"], hit["source"])
            self.assertIn(item["sha"][:16], hit["source"])
        self.assertIn("0.125", hit["text"])

    def test_invalid_measurements_do_not_publish(self):
        for kind, other in (("unknown", "0.1"), ("contact", "0.0"),
                            ("contact", "9.9"), ("deviation", "0.9")):
            with self.subTest(kind=kind, other=other):
                with self.assertRaises(ValueError):
                    measure(self.lib, self.k, kind, "0.0", other=other,
                            right=self.k, save=self.memory)
                self.assertEqual(self.memory.search(""), [])

    def test_surface_pair_keeps_provenance_without_assuming_correspondence(self):
        right = self.lib.add(model(self.root / "other.glb", .5), "project")
        result = measure(self.lib, self.k, "surface", "0.0", right=right["id"],
                         other="0.1", save=self.memory)
        hit, = self.memory.search("Yüzey karşılaştırması")
        self.assertEqual(hit["kind"], "evidence")
        self.assertEqual(hit["text"], result["detail"])
        self.assertIn("3 nokta, 1 üçgen", hit["text"])
        self.assertIn(right["id"], hit["source"])
        self.assertIn(self.k, hit["source"])
        self.assertIn("kalite", result["warning"])

    def test_source_probe_and_surface_pair_guard_against_misleading_evidence(self):
        with self.assertRaises(ValueError):
            measure(self.lib, self.k, "blend", "0.0", save=self.memory)
        with self.assertRaises(ValueError):
            measure(self.lib, self.k, "surface", "0.0", right=self.k,
                    other="0.0", save=self.memory)
        self.assertEqual(self.memory.search(""), [])

    def test_static_conversion_does_not_count_as_missing_source_rig(self):
        from quality import evaluate
        summary = evaluate({"converted":True, "joints":0})
        self.assertIn("Sabit",summary[0]["title"])
        self.assertNotIn("Rig bulunamadı", str(summary))


if __name__ == "__main__":
    unittest.main()
