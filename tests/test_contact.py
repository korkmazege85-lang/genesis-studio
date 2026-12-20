"""Synthetic closed-triangle tests for the GLB surface contact verifier."""
import json
import math
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import contact

BASE = [[0, 0, 0], [1, 0, 0], [0, 1, 0]]
CROSS = [[.2, .2, -1], [.3, .3, 1], [.4, .25, 0]]
INNER = [[.2, .2, 0], [.3, .3, 0], [.4, .25, 0]]
OUTSIDE = [[.9, .9, 0], [.8, .8, 0], [.8, .9, 0]]


def fixture(path, x, y, nodes=None, roots=None):
    binary = bytearray()
    doc = dict(asset={"version": "2.0"}, scene=0,
               scenes=[{"nodes": [0, 1] if roots is None else roots}],
               nodes=[{"mesh": 0}, {"mesh": 1}] if nodes is None else nodes,
               bufferViews=[], accessors=[], meshes=[])
    for i, triangles in enumerate((x, y)):
        packed = np.asarray(triangles, dtype="<f4").tobytes()
        doc["bufferViews"].append(dict(buffer=0, byteOffset=len(binary), byteLength=len(packed)))
        doc["accessors"].append(dict(bufferView=i, componentType=5126, count=len(packed)//12, type="VEC3"))
        doc["meshes"].append({"primitives": [{"attributes": {"POSITION": i}}]})
        binary.extend(packed)
    doc["buffers"] = [{"byteLength": len(binary)}]
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28+len(meta)+len(binary), len(meta), b"JSON")
                     + meta + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


class Contact(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="genesis-contact-")
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pair.glb"

    def run_case(self, x, y, **kwargs):
        fixture(self.path, x, y, **kwargs)
        saved = self.path.read_bytes()
        result = contact.check(self.path, "0.0", "1.0")
        self.assertEqual(self.path.read_bytes(), saved)
        json.dumps(result, allow_nan=False)
        self.assertTrue(result["warning"])
        return result

    def test_crossing_coplanar_touching_and_closed_edge(self):
        for tri in (CROSS, INNER, BASE, BASE[::-1],
                    [[1, 0, 0], [2, 0, 0], [2, 1, 0]],
                    [[0, 0, 0], [1, 0, 0], [1, -1, 0]]):
            with self.subTest(triangle=tri):
                result = self.run_case([BASE], [tri])
                self.assertEqual(result["overlapPairs"], 1)
                self.assertEqual(result["examples"], [[0, 0]])

    def test_overlapping_boxes_disjoint_triangles(self):
        result = self.run_case([BASE], [OUTSIDE, [[.9, .9, 1], [.8, .8, -1], [.8, .9, .1]]])
        self.assertEqual(result["candidatePairs"], 2)
        self.assertEqual(result["overlapPairs"], 0)
        self.assertEqual(result["examples"], [])

    def test_nested_rotation_scale_translation_and_column_major(self):
        q = math.sqrt(.5)
        # Parent rotates local +X to world +Y after scaling by 2.
        # The local triangle at +X then shares its interior with a small translated surface.
        nodes = [dict(children=[1], rotation=[0, 0, q, q], scale=[2, 1, 1]),
                 dict(mesh=0, translation=[1, 0, 0]),
                 dict(mesh=1, matrix=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -.5, 2, 0, 1])]
        result = self.run_case([BASE], [INNER], nodes=nodes, roots=[0, 2])
        self.assertEqual(result["overlapPairs"], 1)
        nodes[2]["matrix"][14] = .01
        result = self.run_case([BASE], [INNER], nodes=nodes, roots=[0, 2])
        self.assertEqual(result["overlapPairs"], 0)
        self.assertEqual(result["candidatePairs"], 0)

    def test_restore_original_indices_after_filtering_and_sort(self):
        result = self.run_case([[[0, 0, 0]]*3, BASE], [OUTSIDE, CROSS])
        self.assertEqual(result["examples"], [[1, 1]])
        self.assertEqual(result["skippedDegenerate"], 1)

    def test_block_boundaries_and_return_limit(self):
        x = np.asarray([BASE]*213) + np.arange(213)[:,None,None]*2
        y = np.asarray([INNER]*213) + np.arange(213)[:,None,None]*2
        result = self.run_case(x, y[::-1])
        self.assertEqual(result["overlapPairs"], 213)
        self.assertEqual(len(result["examples"]), 12)
        self.assertTrue(all(a+b == 212 for a,b in result["examples"]))

    def test_budget_cannot_report_incomplete_success(self):
        fixture(self.path, [BASE], [CROSS]*2)
        for key in ("_MAX_BOX", "_MAX_SAT"):
            with patch.object(contact, key, 1), self.assertRaises(ValueError):
                contact.check(self.path, "0.0", "1.0")

    def test_invalid_or_ambiguous_input(self):
        fixture(self.path, [BASE], [CROSS])
        for bad in ("-1.0", "x", "0.0", "0.1", "03.0", "1e5.0", "2.0", None):
            with self.assertRaises(ValueError):
                contact.check(self.path, "0.0", bad)
        for nodes, roots in (([dict(mesh=0), dict(mesh=0), dict(mesh=1)], [0, 1, 2]),
                             ([dict(mesh=0, children=[1]), dict(mesh=1, children=[0])], [0]),
                             ([dict(mesh=0), dict(mesh=1)], [0])):
            with self.assertRaises(ValueError):
                self.run_case([BASE], [CROSS], nodes=nodes, roots=roots)


if __name__ == "__main__":
    unittest.main()
