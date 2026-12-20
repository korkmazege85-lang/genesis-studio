import json
import unittest

import numpy as np

from topology import analyze

KEYS = {"vertices", "triangles", "edges", "boundaryEdges", "nonManifoldEdges",
        "degenerates", "components", "unused", "areaM2", "splitVertices", "euler",
        "weldedBoundaryEdges"}
TET_POS = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], dtype=float)
TET_TRI = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
TET_AREA = 1.5 + 3 ** 0.5 / 2  # m2: three right faces + one equilateral face
for frozen in (TET_POS, TET_TRI):
    frozen.setflags(write=False)  # analyze must never mutate caller-owned arrays


class TestAnalyze(unittest.TestCase):
    def assertFields(self, result, **expected):
        self.assertEqual({key: result[key] for key in expected}, expected)

    def test_tetrahedron_is_closed_manifold(self):
        result = analyze(TET_POS, TET_TRI)
        self.assertFalse(KEYS - set(result), "missing keys")
        json.dumps(result, allow_nan=False)  # JSON-ready: no numpy types or NaN
        self.assertFields(result, vertices=4, triangles=4, edges=6, boundaryEdges=0,
                          nonManifoldEdges=0, degenerates=0, components=1, unused=0,
                          splitVertices=0, euler=2, weldedBoundaryEdges=0)
        self.assertAlmostEqual(result["areaM2"], TET_AREA, places=4)

    def test_split_uv_seam_is_closed_after_welding(self):
        # Vertex 4 = vertex 3 + 1e-8 m, used by the last face: a UV seam along 1-3-2.
        positions = np.vstack([TET_POS, TET_POS[3] + 1e-8])
        result = analyze(positions, np.vstack([TET_TRI[:3], [1, 2, 4]]))
        json.dumps(result, allow_nan=False)
        self.assertFields(result, vertices=5, triangles=4, edges=8, boundaryEdges=4,
                          nonManifoldEdges=0, degenerates=0, components=1, unused=0,
                          splitVertices=1, weldedBoundaryEdges=0)
        self.assertAlmostEqual(result["areaM2"], TET_AREA, places=4)

    def test_out_of_range_indices_raise_value_error(self):
        for bad in (4, -1):
            with self.subTest(index=bad), self.assertRaises(ValueError):
                analyze(TET_POS, np.vstack([TET_TRI[:3], [1, 2, bad]]))


if __name__ == "__main__":
    unittest.main()
