import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deviation import compare


def glb(path, points, indices=(0, 1, 2, 2, 3, 0), scale=1):
    pos = np.asarray(points, dtype="<f4")
    data = pos.tobytes() + np.asarray(indices, dtype="<u2").tobytes()
    doc = dict(
        asset={"version": "2.0"}, scene=0, scenes=[dict(nodes=[0])],
        nodes=[dict(mesh=0, scale=[scale]*3)],
        buffers=[dict(byteLength=len(data))],
        bufferViews=[dict(buffer=0, byteLength=pos.nbytes),
                     dict(buffer=0, byteOffset=pos.nbytes, byteLength=2*len(indices))],
        accessors=[dict(bufferView=0, type="VEC3", componentType=5126, count=len(pos),
                        min=pos.min(axis=0).tolist(), max=pos.max(axis=0).tolist()),
                   dict(bufferView=1, type="SCALAR", componentType=5123, count=len(indices))],
        meshes=[dict(primitives=[dict(attributes={"POSITION": 0}, indices=1)])])
    encoded = json.dumps(doc).encode()
    encoded += b' ' * (-len(encoded) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28+len(encoded)+len(data),
                                 len(encoded), b"JSON") + encoded
                     + struct.pack("<I4s", len(data), b"BIN\0") + data)


class DeviationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.a, self.b = (Path(tmp.name) / name for name in ("A.glb", "B.glb"))
        self.v = np.array([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], dtype=float)
        glb(self.a, self.v)

    def evaluate(self):
        before = self.a.read_bytes(), self.b.read_bytes()
        result = compare(self.a, self.b, "0.0", "0.0")
        self.assertEqual(before, (self.a.read_bytes(), self.b.read_bytes()))
        json.dumps(result, allow_nan=False)
        return result

    def test_local_coordinates_ignore_unrelated_node_transforms(self):
        glb(self.b, self.v, scale=10)
        result = self.evaluate()
        self.assertTrue(result["compatible"])
        self.assertEqual((result["changed"], result["max"], result["rms"]), (0, 0, 0))

    def test_distances_and_held_out_projection(self):
        self.v[2] += [3, 4, 3]
        glb(self.b, self.v)
        result = self.evaluate()
        self.assertTrue(result["compatible"])
        self.assertEqual((result["changed"], result["worst"]), (1, 2))
        self.assertAlmostEqual(result["max"], math.sqrt(34))
        self.assertAlmostEqual(result["rms"], math.sqrt(34)/2)
        self.assertEqual(result["views"], [dict(name="Ön", max=5, rms=2.5),
                                           dict(name="Yan", max=5, rms=2.5),
                                           dict(name="45°", max=4, rms=2)])

    def test_depth_changes_are_invisible_from_front(self):
        self.v[:, 2] += 2
        glb(self.b, self.v)
        r = self.evaluate()
        self.assertEqual((r["changed"], r["worst"], r["max"], r["rms"]), (4, 0, 2, 2))
        front, side, diagonal = r["views"]
        self.assertEqual((front["max"], side["max"]), (0, 2))
        self.assertAlmostEqual(diagonal["max"], math.sqrt(2))

    def test_mismatched_order_or_vertex_count_declined(self):
        for p, ix in [(self.v, (0, 2, 1, 2, 3, 0)),
                      (np.vstack((self.v, [3, 2, 1])), (0, 1, 2, 2, 3, 0))]:
            glb(self.b, p, ix)
            result = self.evaluate()
            self.assertEqual(set(result), {"compatible", "warning"})
            self.assertFalse(result["compatible"])
            self.assertTrue(result["warning"])

    def test_global_index_on_multiple_blocks(self):
        points = np.zeros((65540, 3))
        points[:4] = self.v
        glb(self.a, points)
        points[0, 1] += .1
        points[-1, 1] += .5
        glb(self.b, points)
        result = self.evaluate()
        self.assertEqual((result["changed"], result["worst"], result["max"]), (2, 65539, .5))

    def test_invalid_part_not_used_as_python_index(self):
        with self.assertRaises(ValueError):
            compare(self.a, self.a, "0.0", "-1.0")


if __name__ == "__main__":
    unittest.main()
