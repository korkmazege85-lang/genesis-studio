"""T01 and T05 geometry checks, runnable from any working directory."""

import json
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from metrics import benchmark, compare


class GeometryEvidence(unittest.TestCase):
    def test_signed_z_and_unmoved_neighbor(self):
        before = np.array([[3, 2, 1], [0, -2, 12]], dtype=np.float32)
        after = before + np.array([0, 0, 0.4], dtype=np.float32)
        result = compare(before, after)
        self.assertTrue(result["passed"])
        self.assertIsNone(result["error_box_mm"])
        self.assertLess(result["max_mm"], 0.001)
        self.assertNotEqual(result["before_sha256"], result["after_sha256"])
        self.assertTrue(compare(after, before, -0.4)["passed"])
        self.assertFalse(compare(before, after, -0.4)["passed"])
        neighbor = compare(before, before.astype(">f8"), expected_mm=0)
        self.assertTrue(neighbor["passed"])
        self.assertEqual(neighbor["before_sha256"], neighbor["after_sha256"])
        self.assertEqual([w["index"] for w in neighbor["worst"]], [0, 1])
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)

    def test_off_axis_and_statistics(self):
        a = np.zeros((6, 3))
        a[2] = [1, 2, 3]
        b = a.copy()
        b[2] += [3, 4, 0]
        b[0] += [0, 0, 1]
        result = compare(a, b, expected_mm=0, tolerance_mm=1)
        self.assertFalse(result["passed"])
        self.assertEqual(result["bad_count"], 1)
        self.assertEqual(result["max_mm"], 5)
        self.assertAlmostEqual(result["rms_mm"], (26/6)**0.5)
        self.assertAlmostEqual(result["p99_mm"], 4.8)
        self.assertEqual(result["error_box_mm"], {"min": [1, 2, 3], "max": [1, 2, 3]})
        self.assertEqual([w["index"] for w in result["worst"]], [2, 0, 1, 3, 4])
        self.assertTrue(compare(a, b, 0, 5)["passed"])

    def test_reject_invalid(self):
        a = np.zeros((3, 3))
        for bad in ([], a[:2], np.empty((0, 3)), a[:, :2], a.astype(complex)):
            with self.assertRaises(ValueError):
                compare(a, bad)
        with self.assertRaises(ValueError):
            compare(a, a, 0, -0.1)
        for invalid in (np.nan, np.inf, -np.inf):
            for pair in ((invalid, 0.001), (0.4, invalid)):
                with self.assertRaises(ValueError):
                    compare(a, a, *pair)
            with self.assertRaises(ValueError):
                compare(a, np.full_like(a, invalid))

    def test_synthetic_payload_and_single_fault(self):
        result = benchmark()
        self.assertTrue(result["passed"])
        self.assertEqual([case["n"] for case in result["cases"]], [1024, 1_000_000])
        self.assertLess(len(json.dumps(result, allow_nan=False)), 6000)
        for case in result["cases"]:
            self.assertTrue(case["clean"]["passed"])
            error = case["corrupted"]
            self.assertFalse(error["passed"])
            self.assertEqual(error["bad_count"], 1)
            self.assertEqual(error["worst"][0]["index"], case["n"] // 3)
            self.assertLess(error["rms_mm"], error["tolerance_mm"])
            self.assertLess(error["p99_mm"], error["tolerance_mm"])
            self.assertGreater(error["max_mm"], error["tolerance_mm"])


if __name__ == "__main__":
    unittest.main()
