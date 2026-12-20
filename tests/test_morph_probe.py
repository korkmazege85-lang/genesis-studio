"""Unit tests for morph_probe."""

from __future__ import annotations

import math
import unittest
from typing import Any

import numpy as np

from morph_probe import probe

_EXPECTED_KEYS = {"index", "name", "moved", "peakMm", "rmsMm"}


def _pack_f32(rows: list[list[float]] | np.ndarray) -> bytes:
    return np.asarray(rows, dtype="<f4").tobytes()


def _make_doc(
    *,
    blob_len: int,
    buffer_views: list[dict[str, Any]],
    accessors: list[dict[str, Any]],
    targets: list[dict[str, Any]],
    target_names: list[Any] | None = None,
    buffer_byte_length: int | None = None,
    extra_buffer_fields: dict[str, Any] | None = None,
) -> dict[str, Any]:
    buf: dict[str, Any] = {
        "byteLength": blob_len if buffer_byte_length is None else buffer_byte_length
    }
    if extra_buffer_fields:
        buf.update(extra_buffer_fields)
    mesh: dict[str, Any] = {
        "primitives": [{"attributes": {"POSITION": 0}, "targets": targets}]
    }
    if target_names is not None:
        mesh["extras"] = {"targetNames": target_names}
    return {
        "buffers": [buf],
        "bufferViews": buffer_views,
        "accessors": accessors,
        "meshes": [mesh],
    }


class TestMorphProbe(unittest.TestCase):
    def test_dense_interleaved_offsets_names_zero_and_memoryview_slice(self) -> None:
        # 4 vertices; prefix 8 bytes inside BIN, plus outer wrapper bytes for memoryview slice.
        dense_deltas = _pack_f32(
            [
                [0.003, 0.004, 0.0],  # 5 mm (moved)
                [0.0, 0.0, 0.0],  # 0 mm
                [0.5e-6, 0.0, 0.0],  # 0.0005 mm (<= 1e-6 m, not moved)
                [0.0, 0.0, -0.002],  # 2 mm (moved)
            ]
        )
        # Interleaved records: [dummy VEC3 (12B), delta VEC3 (12B)] => byteStride=24, byteOffset=12
        interleaved = _pack_f32(
            [
                [99.0, 99.0, 99.0, 0.0, 0.0, 0.0],
                [99.0, 99.0, 99.0, 0.006, 0.0, 0.0],  # 6 mm
                [99.0, 99.0, 99.0, 0.0, 0.008, 0.0],  # 8 mm
                [99.0, 99.0, 99.0, 0.0, 0.0, 0.0],
            ]
        )
        bin_bytes = b"\xaa" * 8 + b"\xbb" * 4 + dense_deltas + interleaved
        outer_glb = b"GLBHEADER1234567" + bin_bytes + b"\x00\x00\x00"
        blob_mv = memoryview(outer_glb)[16 : 16 + len(bin_bytes) + 3]

        doc = _make_doc(
            blob_len=len(bin_bytes),
            buffer_views=[
                {"buffer": 0, "byteOffset": 8, "byteLength": 4 + len(dense_deltas)},
                {
                    "buffer": 0,
                    "byteOffset": 12 + len(dense_deltas),
                    "byteLength": len(interleaved),
                    "byteStride": 24,
                },
            ],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 4},  # base POSITION
                {
                    "bufferView": 0,
                    "byteOffset": 4,
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 4,
                },
                {
                    "bufferView": 1,
                    "byteOffset": 12,
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 4,
                },
                {"type": "VEC3", "componentType": 5126, "count": 4},  # implicit zeros
            ],
            targets=[
                {"POSITION": 1},
                {"POSITION": 2},
                {"POSITION": 3},
                {},  # no POSITION delta
            ],
            target_names=["delta_a", "delta_b", ""],
        )

        result = probe(doc, blob_mv, 0, 0)
        self.assertEqual(len(result), 4)
        for idx, item in enumerate(result):
            self.assertEqual(set(item.keys()), _EXPECTED_KEYS)
            self.assertIs(type(item["index"]), int)
            self.assertIs(type(item["name"]), str)
            self.assertIs(type(item["moved"]), int)
            self.assertIs(type(item["peakMm"]), float)
            self.assertIs(type(item["rmsMm"]), float)
            self.assertEqual(item["index"], idx)

        self.assertEqual(result[0]["name"], "delta_a")
        self.assertEqual(result[0]["moved"], 2)
        self.assertAlmostEqual(result[0]["peakMm"], 5.0, places=4)
        expected_rms_0 = math.sqrt((25.0 + 0.0 + 0.0005**2 + 4.0) / 4.0)
        self.assertAlmostEqual(result[0]["rmsMm"], expected_rms_0, places=4)

        self.assertEqual(result[1]["name"], "delta_b")
        self.assertEqual(result[1]["moved"], 2)
        self.assertAlmostEqual(result[1]["peakMm"], 8.0, places=4)
        self.assertAlmostEqual(result[1]["rmsMm"], 5.0, places=4)

        self.assertEqual(result[2]["name"], "target_2")
        self.assertEqual(result[2]["moved"], 0)
        self.assertEqual(result[2]["peakMm"], 0.0)
        self.assertEqual(result[2]["rmsMm"], 0.0)

        self.assertEqual(result[3]["name"], "target_3")
        self.assertEqual(result[3]["moved"], 0)
        self.assertEqual(result[3]["peakMm"], 0.0)
        self.assertEqual(result[3]["rmsMm"], 0.0)

    def test_sparse_without_base_and_with_base_overlay(self) -> None:
        # 10 vertices total
        # Target 0: sparse without base, UNSIGNED_BYTE indices [1, 4, 9] (odd 3-byte offset test)
        u8_idx = np.array([1, 4, 9], dtype="<u1").tobytes()
        u8_vals = _pack_f32([[0.002, 0.0, 0.0], [0.0, 0.004, 0.0], [0.0, 0.0, 0.0]])

        # Target 1: sparse WITH dense base, UNSIGNED_SHORT indices [0, 3]
        base_rows = [[0.0, 0.0, 0.0] for _ in range(10)]
        base_rows[0] = [0.010, 0.0, 0.0]  # replaced with 0 by sparse
        base_rows[2] = [0.003, 0.0, 0.0]  # kept at 3 mm
        base_bytes = _pack_f32(base_rows)
        u16_idx = np.array([0, 3], dtype="<u2").tobytes()
        u16_vals = _pack_f32([[0.0, 0.0, 0.0], [0.0, 0.0, 0.004]])

        # Target 2: sparse without base, UNSIGNED_INT indices [0, 9]
        u32_idx = np.array([0, 9], dtype="<u4").tobytes()
        u32_vals = _pack_f32([[0.005, 0.0, 0.0], [0.0, 0.005, 0.0]])

        parts = [u8_idx, u8_vals, base_bytes, u16_idx, u16_vals, u32_idx, u32_vals]
        offsets: list[int] = []
        cursor = 0
        for part in parts:
            offsets.append(cursor)
            cursor += len(part)
        blob = b"".join(parts)

        bvs = [
            {"buffer": 0, "byteOffset": offsets[i], "byteLength": len(parts[i])}
            for i in range(len(parts))
        ]
        doc = _make_doc(
            blob_len=len(blob),
            buffer_views=bvs,
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 10},  # base POSITION
                {
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 10,
                    "sparse": {
                        "count": 3,
                        "indices": {"bufferView": 0, "componentType": 5121},
                        "values": {"bufferView": 1},
                    },
                },
                {
                    "bufferView": 2,
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 10,
                    "sparse": {
                        "count": 2,
                        "indices": {"bufferView": 3, "componentType": 5123},
                        "values": {"bufferView": 4},
                    },
                },
                {
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 10,
                    "sparse": {
                        "count": 2,
                        "indices": {"bufferView": 5, "componentType": 5125},
                        "values": {"bufferView": 6},
                    },
                },
            ],
            targets=[{"POSITION": 1}, {"POSITION": 2}, {"POSITION": 3}],
            target_names=["sp_u8_nobase", "sp_u16_overlay", "sp_u32_nobase"],
        )

        result = probe(doc, memoryview(blob), 0, 0)
        self.assertEqual(len(result), 3)

        self.assertEqual(result[0]["moved"], 2)
        self.assertAlmostEqual(result[0]["peakMm"], 4.0, places=4)
        self.assertAlmostEqual(result[0]["rmsMm"], math.sqrt(2.0), places=4)

        self.assertEqual(result[1]["moved"], 2)
        self.assertAlmostEqual(result[1]["peakMm"], 4.0, places=4)
        self.assertAlmostEqual(result[1]["rmsMm"], math.sqrt(2.5), places=4)

        self.assertEqual(result[2]["moved"], 2)
        self.assertAlmostEqual(result[2]["peakMm"], 5.0, places=4)
        self.assertAlmostEqual(result[2]["rmsMm"], math.sqrt(5.0), places=4)

    def test_multi_chunk_boundary_and_94_targets(self) -> None:
        vertex_count = 70000
        base_zeros = bytes(vertex_count * 12)
        # Sparse indices straddle the 65536 chunk boundary
        sp_idx = np.array([0, 65535, 65536, 69999], dtype="<u4").tobytes()
        sp_vals = _pack_f32(
            [
                [0.001, 0.0, 0.0],
                [0.002, 0.0, 0.0],
                [0.003, 0.0, 0.0],
                [0.004, 0.0, 0.0],
            ]
        )
        blob = base_zeros + sp_idx + sp_vals
        idx_off = len(base_zeros)
        val_off = idx_off + len(sp_idx)

        accessors: list[dict[str, Any]] = [
            {"type": "VEC3", "componentType": 5126, "count": vertex_count},
            {
                "bufferView": 0,
                "type": "VEC3",
                "componentType": 5126,
                "count": vertex_count,
                "sparse": {
                    "count": 4,
                    "indices": {"bufferView": 1, "componentType": 5125},
                    "values": {"bufferView": 2},
                },
            },
            {
                "type": "VEC3",
                "componentType": 5126,
                "count": vertex_count,
                "sparse": {
                    "count": 4,
                    "indices": {"bufferView": 1, "componentType": 5125},
                    "values": {"bufferView": 2},
                },
            },
        ]
        targets = [{"POSITION": 1}] + [{"POSITION": 2} for _ in range(93)]
        doc = _make_doc(
            blob_len=len(blob),
            buffer_views=[
                {"buffer": 0, "byteOffset": 0, "byteLength": len(base_zeros)},
                {"buffer": 0, "byteOffset": idx_off, "byteLength": len(sp_idx)},
                {"buffer": 0, "byteOffset": val_off, "byteLength": len(sp_vals)},
            ],
            accessors=accessors,
            targets=targets,
        )

        result = probe(doc, memoryview(blob), 0, 0)
        self.assertEqual(len(result), 94)
        expected_rms = math.sqrt((1.0 + 4.0 + 9.0 + 16.0) / vertex_count)
        for i in (0, 1, 93):
            self.assertEqual(result[i]["index"], i)
            self.assertEqual(result[i]["moved"], 4)
            self.assertAlmostEqual(result[i]["peakMm"], 4.0, places=4)
            self.assertAlmostEqual(result[i]["rmsMm"], expected_rms, places=6)

    def test_malformed_and_truncated_buffers(self) -> None:
        valid_3 = _pack_f32([[0.001, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]])

        # 1. Truncated blob (blob shorter than buffers[0].byteLength)
        doc_trunc = _make_doc(
            blob_len=len(valid_3),
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_3)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_trunc, valid_3[:-1], 0, 0)

        # 2. Accessor overflows bufferView even though blob has enough bytes
        doc_bv_short = _make_doc(
            blob_len=len(valid_3),
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_3) - 4}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_bv_short, valid_3, 0, 0)

        # 3. BufferView overflows buffers[0].byteLength even when blob has extra padding
        doc_buf_short = _make_doc(
            blob_len=len(valid_3),
            buffer_byte_length=len(valid_3) - 4,
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_3)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_buf_short, valid_3, 0, 0)

        # 4. Interleaved byteStride too small (< 12)
        doc_bad_stride = _make_doc(
            blob_len=len(valid_3),
            buffer_views=[
                {"buffer": 0, "byteOffset": 0, "byteLength": len(valid_3), "byteStride": 8}
            ],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_bad_stride, valid_3, 0, 0)

        # 5. External URI on buffers[0] must be rejected
        doc_uri = _make_doc(
            blob_len=len(valid_3),
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_3)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
            extra_buffer_fields={"uri": "external.bin"},
        )
        with self.assertRaises(ValueError):
            probe(doc_uri, valid_3, 0, 0)

        # 6. Non-zero buffer index rejected
        doc_buf1 = _make_doc(
            blob_len=len(valid_3),
            buffer_views=[{"buffer": 1, "byteOffset": 0, "byteLength": len(valid_3)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
            ],
            targets=[{"POSITION": 1}],
        )
        doc_buf1["buffers"].append({"byteLength": len(valid_3)})
        with self.assertRaises(ValueError):
            probe(doc_buf1, valid_3, 0, 0)

        # 7. Truncated sparse values bufferView
        sp_idx = np.array([0, 1], dtype="<u1").tobytes()
        sp_vals = _pack_f32([[0.001, 0.0, 0.0], [0.002, 0.0, 0.0]])
        sp_blob = sp_idx + sp_vals
        doc_sp_trunc = _make_doc(
            blob_len=len(sp_blob),
            buffer_views=[
                {"buffer": 0, "byteOffset": 0, "byteLength": len(sp_idx)},
                {"buffer": 0, "byteOffset": len(sp_idx), "byteLength": len(sp_vals) - 4},
            ],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 3,
                    "sparse": {
                        "count": 2,
                        "indices": {"bufferView": 0, "componentType": 5121},
                        "values": {"bufferView": 1},
                    },
                },
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_sp_trunc, sp_blob, 0, 0)

    def test_validation_counts_finite_types_and_sparse_indices(self) -> None:
        valid_2 = _pack_f32([[0.001, 0.0, 0.0], [0.0, 0.0, 0.0]])

        # 1. Count mismatch against base POSITION
        doc_mismatch = _make_doc(
            blob_len=len(valid_2),
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_2)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 2},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_mismatch, valid_2, 0, 0)

        # 2. Non-finite values (NaN and Inf)
        for bad_val in (float("nan"), float("inf"), float("-inf")):
            bad_blob = _pack_f32([[bad_val, 0.0, 0.0], [0.0, 0.0, 0.0]])
            doc_nf = _make_doc(
                blob_len=len(bad_blob),
                buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(bad_blob)}],
                accessors=[
                    {"type": "VEC3", "componentType": 5126, "count": 2},
                    {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 2},
                ],
                targets=[{"POSITION": 1}],
            )
            with self.assertRaises(ValueError):
                probe(doc_nf, bad_blob, 0, 0)

        # 3. Sparse indices: duplicate, unsorted, and out-of-range
        sp_vals = _pack_f32([[0.001, 0.0, 0.0], [0.002, 0.0, 0.0]])
        for bad_indices in ([1, 1], [2, 1], [0, 3]):
            idx_bytes = np.array(bad_indices, dtype="<u1").tobytes()
            blob = idx_bytes + sp_vals
            doc_bad_sp = _make_doc(
                blob_len=len(blob),
                buffer_views=[
                    {"buffer": 0, "byteOffset": 0, "byteLength": len(idx_bytes)},
                    {"buffer": 0, "byteOffset": len(idx_bytes), "byteLength": len(sp_vals)},
                ],
                accessors=[
                    {"type": "VEC3", "componentType": 5126, "count": 3},
                    {
                        "type": "VEC3",
                        "componentType": 5126,
                        "count": 3,
                        "sparse": {
                            "count": 2,
                            "indices": {"bufferView": 0, "componentType": 5121},
                            "values": {"bufferView": 1},
                        },
                    },
                ],
                targets=[{"POSITION": 1}],
            )
            with self.assertRaises(ValueError):
                probe(doc_bad_sp, blob, 0, 0)

        # 4. Sparse without base containing NaN value
        idx_ok = np.array([0], dtype="<u2").tobytes()
        val_nan = _pack_f32([[0.0, float("nan"), 0.0]])
        blob_sp_nan = idx_ok + val_nan
        doc_sp_nan = _make_doc(
            blob_len=len(blob_sp_nan),
            buffer_views=[
                {"buffer": 0, "byteOffset": 0, "byteLength": len(idx_ok)},
                {"buffer": 0, "byteOffset": len(idx_ok), "byteLength": len(val_nan)},
            ],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 2},
                {
                    "type": "VEC3",
                    "componentType": 5126,
                    "count": 2,
                    "sparse": {
                        "count": 1,
                        "indices": {"bufferView": 0, "componentType": 5123},
                        "values": {"bufferView": 1},
                    },
                },
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_sp_nan, blob_sp_nan, 0, 0)

        # 5. Wrong componentType, wrong type, non-zero byteOffset without bufferView, bad indices
        doc_bad_comp = _make_doc(
            blob_len=len(valid_2),
            buffer_views=[{"buffer": 0, "byteOffset": 0, "byteLength": len(valid_2)}],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 2},
                {"bufferView": 0, "type": "VEC3", "componentType": 5122, "count": 2},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_bad_comp, valid_2, 0, 0)

        doc_bad_off = _make_doc(
            blob_len=len(valid_2),
            buffer_views=[],
            accessors=[
                {"type": "VEC3", "componentType": 5126, "count": 2},
                {"byteOffset": 4, "type": "VEC3", "componentType": 5126, "count": 2},
            ],
            targets=[{"POSITION": 1}],
        )
        with self.assertRaises(ValueError):
            probe(doc_bad_off, valid_2, 0, 0)

        with self.assertRaises(ValueError):
            probe(doc_mismatch, valid_2, -1, 0)
        with self.assertRaises(ValueError):
            probe(doc_mismatch, valid_2, 0, 1)
        with self.assertRaises(TypeError):
            probe(doc_mismatch, None, 0, 0)  # type: ignore[arg-type]

    def test_primitive_without_targets_returns_empty_list(self) -> None:
        doc = {
            "accessors": [{"type": "VEC3", "componentType": 5126, "count": 3}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        }
        self.assertEqual(probe(doc, b"", 0, 0), [])


if __name__ == "__main__":
    unittest.main()
