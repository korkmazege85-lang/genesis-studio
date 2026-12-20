import struct
import unittest
from skin_point import influences


def _scene():
    buf, views, accs = bytearray(), [], []

    def add(fmt, rows, ctype, norm=False):
        off = len(buf)
        buf.extend(b"".join(struct.pack("<" + fmt, *r) for r in rows))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(buf) - off})
        accs.append({"bufferView": len(views) - 1, "byteOffset": 0, "componentType": ctype, "count": len(rows), "type": "VEC4", **({"normalized": True} if norm else {})})
        return len(accs) - 1

    meshes = [
        {"primitives": [{"attributes": {}}]},
        {"primitives": [{"attributes": {}}, {"attributes": {"JOINTS_0": add("4H", [(0, 1, 2, 3), (2, 0, 3, 1)], 5123), "WEIGHTS_0": add("4f", [(0.4, 0.3, 0.2, 0.1), (0.125, 0.5, 0.0625, 0.3125)], 5126)}}]},
        {"primitives": [{"attributes": {"JOINTS_0": add("4B", [(0, 1, 2, 3), (3, 1, 0, 2)], 5121), "WEIGHTS_0": add("4B", [(100, 80, 50, 25), (51, 17, 153, 34)], 5121, True)}}]},
        {"primitives": [{"attributes": {
            "JOINTS_0": add("4B", [(0, 1, 2, 3), (2, 0, 3, 1)], 5121), "WEIGHTS_0": add("4f", [(0.25, 0.25, 0.25, 0.25), (0.0625, 0.25, 0.03125, 0.125)], 5126),
            "JOINTS_1": add("4H", [(4, 5, 6, 7), (6, 4, 7, 5)], 5123), "WEIGHTS_1": add("4f", [(0.0, 0.0, 0.0, 0.0), (0.375, 0.046875, 0.09375, 0.015625)], 5126),
        }}]},
    ]
    nodes = [
        {"name": "plain", "mesh": 0}, {"name": "rig_f", "mesh": 1, "skin": 0}, {"name": "rig_dup", "mesh": 1, "skin": 1},
        {"name": "rig_u8", "mesh": 2, "skin": 0}, {"name": "rig_2s", "mesh": 3, "skin": 1},
    ] + [{"name": f"b{i}"} for i in range(8)]
    doc = {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(buf)}], "bufferViews": views, "accessors": accs,
        "nodes": nodes, "meshes": meshes, "skins": [{"joints": [8, 6, 7, 5]}, {"joints": [12, 10, 8, 6, 11, 9, 7, 5]}],
    }
    return doc, memoryview(bytes(buf))


class TestSkinPoint(unittest.TestCase):
    def setUp(self):
        self.doc, self.blob = _scene()

    def _check(self, got, exp):
        self.assertIsInstance(got, list)
        self.assertEqual([(x["node"], x["name"], set(x)) for x in got], [(n, s, {"node", "name", "weight"}) for n, s, _ in exp])
        for x, (_, _, w) in zip(got, exp):
            self.assertTrue(isinstance(x["node"], int) and isinstance(x["weight"], float))
            self.assertAlmostEqual(x["weight"], w, places=5)

    def test_unskinned(self):
        self.assertEqual(influences(self.doc, self.blob, 0, 0, 0), [])

    def test_float_weights(self):
        self._check(influences(self.doc, self.blob, 1, 1, 1), [(8, "b3", 0.5), (6, "b1", 0.3125), (7, "b2", 0.125), (5, "b0", 0.0625)])

    def test_uint8_weights(self):
        self._check(influences(self.doc, self.blob, 2, 0, 1), [(8, "b3", 153 / 255), (5, "b0", 51 / 255), (7, "b2", 34 / 255), (6, "b1", 17 / 255)])

    def test_two_sets(self):
        self._check(influences(self.doc, self.blob, 3, 0, 1), [(7, "b2", 0.375), (12, "b7", 0.25), (10, "b5", 0.125), (5, "b0", 0.09375), (8, "b3", 0.0625), (11, "b6", 0.046875), (6, "b1", 0.03125), (9, "b4", 0.015625)])
