import copy
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import revision_diff  # noqa: E402


def part(pid, positions="p0", topology="t0", label="L", mn=None, mx=None):
    return {
        "id": pid,
        "positions": positions,
        "topology": topology,
        "label": label,
        "min": [0, 0, 0] if mn is None else mn,
        "max": [10, 10, 10] if mx is None else mx,
    }


class CompareStructureTests(unittest.TestCase):
    def test_empty_inputs(self):
        result = revision_diff.compare_parts([], [])
        self.assertEqual(
            result, {"added": [], "removed": [], "unchanged": [], "changed": []}
        )

    def test_result_has_only_expected_keys(self):
        result = revision_diff.compare_parts([part("a")], [part("a")])
        self.assertEqual(set(result), {"added", "removed", "unchanged", "changed"})

    def test_added_and_removed_sorted(self):
        before = [part("z"), part("m"), part("b")]
        after = [part("y"), part("m"), part("c"), part("a")]
        result = revision_diff.compare_parts(before, after)
        self.assertEqual(result["added"], ["a", "c", "y"])
        self.assertEqual(result["removed"], ["b", "z"])
        self.assertEqual(result["unchanged"], ["m"])
        self.assertEqual(result["changed"], [])

    def test_all_added_from_empty(self):
        result = revision_diff.compare_parts([], [part("b"), part("a")])
        self.assertEqual(result["added"], ["a", "b"])
        self.assertEqual(result["removed"], [])

    def test_all_removed_to_empty(self):
        result = revision_diff.compare_parts([part("b"), part("a")], [])
        self.assertEqual(result["removed"], ["a", "b"])
        self.assertEqual(result["added"], [])

    def test_reordering_is_not_a_change(self):
        before = [part("a"), part("b", positions="p1"), part("c")]
        after = [part("c"), part("a"), part("b", positions="p1")]
        result = revision_diff.compare_parts(before, after)
        self.assertEqual(result["unchanged"], ["a", "b", "c"])
        self.assertEqual(result["changed"], [])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])

    def test_unchanged_sorted(self):
        before = [part("c"), part("a"), part("b")]
        after = [part("b"), part("c"), part("a")]
        result = revision_diff.compare_parts(before, after)
        self.assertEqual(result["unchanged"], ["a", "b", "c"])

    def test_json_serializable(self):
        before = [part("a"), part("b"), part("r")]
        after = [
            part("a", topology="t9", mn=[1.5, 0, 0], mx=[11.5, 10, 10]),
            part("b"),
            part("n"),
        ]
        result = revision_diff.compare_parts(before, after)
        dumped = json.dumps(result)
        self.assertEqual(json.loads(dumped), result)


class ChangedTests(unittest.TestCase):
    def single_change(self, before, after):
        result = revision_diff.compare_parts([before], [after])
        self.assertEqual(result["added"], [])
        self.assertEqual(result["removed"], [])
        self.assertEqual(result["unchanged"], [])
        self.assertEqual(len(result["changed"]), 1)
        return result["changed"][0]

    def assertDelta(self, actual, expected):
        self.assertIsInstance(actual, list)
        self.assertEqual(len(actual), 3)
        for a, e in zip(actual, expected):
            self.assertIsInstance(a, float)
            self.assertAlmostEqual(a, e, places=9)

    def test_changed_entry_keys(self):
        entry = self.single_change(part("a"), part("a", label="M"))
        self.assertEqual(set(entry), {"id", "reasons", "center_delta_mm"})
        self.assertEqual(entry["id"], "a")

    def test_topology_only(self):
        entry = self.single_change(part("a"), part("a", topology="t1"))
        self.assertEqual(entry["reasons"], ["topology"])
        self.assertDelta(entry["center_delta_mm"], [0.0, 0.0, 0.0])

    def test_positions_only(self):
        entry = self.single_change(part("a"), part("a", positions="p1"))
        self.assertEqual(entry["reasons"], ["positions"])
        self.assertDelta(entry["center_delta_mm"], [0.0, 0.0, 0.0])

    def test_label_only(self):
        entry = self.single_change(part("a"), part("a", label="Other"))
        self.assertEqual(entry["reasons"], ["label"])
        self.assertDelta(entry["center_delta_mm"], [0.0, 0.0, 0.0])

    def test_min_only_change_is_bounds(self):
        entry = self.single_change(part("a"), part("a", mn=[-2, 0, 0]))
        self.assertEqual(entry["reasons"], ["bounds"])
        self.assertDelta(entry["center_delta_mm"], [-1.0, 0.0, 0.0])

    def test_max_only_change_is_bounds(self):
        entry = self.single_change(part("a"), part("a", mx=[10, 10, 14]))
        self.assertEqual(entry["reasons"], ["bounds"])
        self.assertDelta(entry["center_delta_mm"], [0.0, 0.0, 2.0])

    def test_symmetric_grow_bounds_zero_delta(self):
        entry = self.single_change(
            part("a"), part("a", mn=[-1, -1, -1], mx=[11, 11, 11])
        )
        self.assertEqual(entry["reasons"], ["bounds"])
        self.assertDelta(entry["center_delta_mm"], [0.0, 0.0, 0.0])

    def test_translation_signed_delta(self):
        before = part("a", mn=[0, 0, 0], mx=[10, 20, 30])
        after = part("a", mn=[5, -10, 0.5], mx=[15, 10, 30.5])
        entry = self.single_change(before, after)
        self.assertEqual(entry["reasons"], ["bounds"])
        self.assertDelta(entry["center_delta_mm"], [5.0, -10.0, 0.5])

    def test_float_coordinates_delta(self):
        before = part("a", mn=[-1.25, 2.5, 0.0], mx=[1.25, 3.5, 1.0])
        after = part("a", mn=[-0.25, 2.0, -3.0], mx=[0.75, 3.0, -1.0])
        entry = self.single_change(before, after)
        # before center (0, 3, 0.5); after center (0.25, 2.5, -2)
        self.assertDelta(entry["center_delta_mm"], [0.25, -0.5, -2.5])

    def test_all_reasons_in_order(self):
        before = part("a")
        after = part(
            "a",
            positions="p1",
            topology="t1",
            label="X",
            mn=[1, 1, 1],
            mx=[11, 11, 11],
        )
        entry = self.single_change(before, after)
        self.assertEqual(
            entry["reasons"], ["topology", "positions", "label", "bounds"]
        )
        self.assertDelta(entry["center_delta_mm"], [1.0, 1.0, 1.0])

    def test_partial_reasons_order(self):
        entry = self.single_change(
            part("a"), part("a", label="X", topology="t1", mx=[12, 10, 10])
        )
        self.assertEqual(entry["reasons"], ["topology", "label", "bounds"])
        self.assertDelta(entry["center_delta_mm"], [1.0, 0.0, 0.0])

    def test_positions_and_label_order(self):
        entry = self.single_change(part("a"), part("a", label="X", positions="p9"))
        self.assertEqual(entry["reasons"], ["positions", "label"])

    def test_changed_sorted_by_id(self):
        before = [part("c"), part("a"), part("b"), part("d")]
        after = [
            part("d", label="X"),
            part("b"),
            part("a", topology="t1"),
            part("c", positions="p1"),
        ]
        result = revision_diff.compare_parts(before, after)
        self.assertEqual([c["id"] for c in result["changed"]], ["a", "c", "d"])
        self.assertEqual(result["unchanged"], ["b"])

    def test_mixed_result(self):
        before = [part("keep"), part("gone"), part("mod")]
        after = [part("new"), part("mod", positions="p2"), part("keep")]
        result = revision_diff.compare_parts(before, after)
        self.assertEqual(result["added"], ["new"])
        self.assertEqual(result["removed"], ["gone"])
        self.assertEqual(result["unchanged"], ["keep"])
        self.assertEqual(len(result["changed"]), 1)
        self.assertEqual(result["changed"][0]["id"], "mod")
        self.assertEqual(result["changed"][0]["reasons"], ["positions"])


class MutationTests(unittest.TestCase):
    def test_inputs_not_mutated(self):
        before = [part("b"), part("a"), part("x")]
        after = [part("a", label="Q", mn=[1, 2, 3], mx=[4, 5, 6]), part("b"), part("y")]
        before_copy = copy.deepcopy(before)
        after_copy = copy.deepcopy(after)
        revision_diff.compare_parts(before, after)
        self.assertEqual(before, before_copy)
        self.assertEqual(after, after_copy)
        self.assertEqual([p["id"] for p in before], ["b", "a", "x"])
        self.assertEqual([p["id"] for p in after], ["a", "b", "y"])

    def test_inputs_not_mutated_on_error(self):
        before = [part("a"), part("a")]
        after = [part("b")]
        before_copy = copy.deepcopy(before)
        after_copy = copy.deepcopy(after)
        with self.assertRaises(ValueError):
            revision_diff.compare_parts(before, after)
        self.assertEqual(before, before_copy)
        self.assertEqual(after, after_copy)


class ValidationTests(unittest.TestCase):
    def assertInvalidBothSides(self, bad):
        with self.assertRaises(ValueError):
            revision_diff.compare_parts([bad], [part("ok")])
        with self.assertRaises(ValueError):
            revision_diff.compare_parts([part("ok")], [bad])

    def test_duplicate_ids_before(self):
        with self.assertRaises(ValueError):
            revision_diff.compare_parts([part("a"), part("a")], [])

    def test_duplicate_ids_after(self):
        with self.assertRaises(ValueError):
            revision_diff.compare_parts([], [part("a"), part("a", label="x")])

    def test_missing_fields(self):
        for key in ("id", "positions", "topology", "label", "min", "max"):
            with self.subTest(key=key):
                bad = part("a")
                del bad[key]
                self.assertInvalidBothSides(bad)

    def test_empty_id(self):
        self.assertInvalidBothSides(part(""))

    def test_non_string_id(self):
        for bad_id in (1, None, ["a"], True):
            with self.subTest(bad_id=bad_id):
                self.assertInvalidBothSides(part(bad_id))

    def test_non_string_hashes_and_label(self):
        for key in ("positions", "topology", "label"):
            for value in (None, 5, ["x"]):
                with self.subTest(key=key, value=value):
                    bad = part("a")
                    bad[key] = value
                    self.assertInvalidBothSides(bad)

    def test_negative_extent(self):
        for axis in range(3):
            with self.subTest(axis=axis):
                mn = [0, 0, 0]
                mx = [10, 10, 10]
                mx[axis] = -1
                self.assertInvalidBothSides(part("a", mn=mn, mx=mx))

    def test_bool_coordinates(self):
        for key in ("min", "max"):
            with self.subTest(key=key):
                bad = part("a")
                bad[key] = [True, 0, 0] if key == "min" else [10, True, 10]
                self.assertInvalidBothSides(bad)
                bad2 = part("a")
                bad2[key] = [False, False, False]
                if key == "max":
                    bad2["min"] = [0, 0, 0]
                self.assertInvalidBothSides(bad2)

    def test_nonfinite_coordinates(self):
        for value in (math.nan, math.inf, -math.inf):
            for key in ("min", "max"):
                with self.subTest(value=value, key=key):
                    bad = part("a")
                    coords = list(bad[key])
                    coords[1] = value
                    bad[key] = coords
                    self.assertInvalidBothSides(bad)

    def test_non_numeric_coordinates(self):
        for value in ("1", None, [1], 1j):
            with self.subTest(value=value):
                bad = part("a", mn=[0, value, 0])
                self.assertInvalidBothSides(bad)

    def test_wrong_coordinate_length(self):
        for coords in ([0, 0], [0, 0, 0, 0], []):
            with self.subTest(coords=coords):
                self.assertInvalidBothSides(part("a", mn=coords))
                self.assertInvalidBothSides(
                    part("a", mn=[0, 0, 0], mx=[c + 10 for c in coords])
                )

    def test_coordinates_not_array(self):
        for value in (None, 5, "abc", {"x": 0}):
            with self.subTest(value=value):
                bad = part("a")
                bad["max"] = value
                self.assertInvalidBothSides(bad)

    def test_non_dict_part(self):
        for bad in (None, "a", 1, ["a"]):
            with self.subTest(bad=bad):
                self.assertInvalidBothSides(bad)

    def test_non_list_arguments(self):
        for bad in (None, "abc", 5, {"id": "a"}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    revision_diff.compare_parts(bad, [])
                with self.assertRaises(ValueError):
                    revision_diff.compare_parts([], bad)

    def test_invalid_part_among_valid(self):
        with self.assertRaises(ValueError):
            revision_diff.compare_parts(
                [part("a"), part("b", mn=[0, 0, math.nan])], [part("a")]
            )


if __name__ == "__main__":
    unittest.main()
