"""GENESIS glTF2 morph target displacement measurement engine."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

_FLOAT_COMPONENT_TYPE = 5126
_VALID_COMPONENT_TYPES = frozenset({5120, 5121, 5122, 5123, 5125, 5126})
_VEC3_ELEM_BYTES = 12
_FLOAT32_LE = np.dtype("<f4")
_MOVED_THRESHOLD_M = 1e-6
_MM_PER_M = 1000.0
_CHUNK_SIZE = 65536

_SPARSE_INDEX_TYPES: dict[int, tuple[np.dtype[Any], int]] = {
    5121: (np.dtype("<u1"), 1),  # UNSIGNED_BYTE
    5123: (np.dtype("<u2"), 2),  # UNSIGNED_SHORT
    5125: (np.dtype("<u4"), 4),  # UNSIGNED_INT
}


def _as_byte_view(blob: Any) -> memoryview:
    if isinstance(blob, (str, int, float, bool)) or blob is None:
        raise TypeError("blob must be a bytes-like object")
    try:
        mv = blob if isinstance(blob, memoryview) else memoryview(blob)
    except TypeError as exc:
        raise TypeError("blob must be a bytes-like object") from exc
    if not mv.c_contiguous:
        raise ValueError("blob must be C-contiguous")
    if mv.format != "B" or mv.ndim != 1:
        try:
            mv = mv.cast("B", (mv.nbytes,))
        except TypeError as exc:
            raise ValueError("blob must be castable to a 1D byte view") from exc
    return mv


def _require_int(
    value: Any,
    name: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {value}")
    return value


def _require_dict(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a dict")
    return value


def _require_list(value: Any, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{name} must be a list")
    return value


def _resolve_buffer_view(
    doc: dict[str, Any],
    mv: memoryview,
    bv_index: int,
    *,
    allow_stride: bool,
) -> tuple[int, int, int | None]:
    buffer_views = _require_list(doc.get("bufferViews"), "bufferViews")
    if bv_index < 0 or bv_index >= len(buffer_views):
        raise ValueError(f"bufferView index {bv_index} out of range")
    bv = _require_dict(buffer_views[bv_index], f"bufferViews[{bv_index}]")

    buf_index = _require_int(bv.get("buffer"), f"bufferViews[{bv_index}].buffer", minimum=0)
    buffers = _require_list(doc.get("buffers"), "buffers")
    if buf_index >= len(buffers):
        raise ValueError(f"buffer index {buf_index} out of range")
    if buf_index != 0:
        raise ValueError(f"bufferViews[{bv_index}] references buffer {buf_index}; only GLB BIN buffer 0 is supported")

    buf = _require_dict(buffers[0], "buffers[0]")
    if buf.get("uri") is not None:
        raise ValueError("buffers[0] must not specify a uri; external files and URIs are not supported")

    buf_byte_length = _require_int(buf.get("byteLength"), "buffers[0].byteLength", minimum=1)
    if buf_byte_length > len(mv):
        raise ValueError(
            f"blob truncated: buffers[0].byteLength ({buf_byte_length}) exceeds blob length ({len(mv)})"
        )

    bv_byte_offset = (
        0
        if "byteOffset" not in bv
        else _require_int(bv["byteOffset"], f"bufferViews[{bv_index}].byteOffset", minimum=0)
    )
    bv_byte_length = _require_int(
        bv.get("byteLength"), f"bufferViews[{bv_index}].byteLength", minimum=1
    )
    if bv_byte_offset + bv_byte_length > buf_byte_length:
        raise ValueError(
            f"bufferViews[{bv_index}] range [{bv_byte_offset}, {bv_byte_offset + bv_byte_length}) "
            f"exceeds buffers[0].byteLength ({buf_byte_length})"
        )

    raw_stride = bv.get("byteStride")
    byte_stride: int | None = None
    if raw_stride is not None:
        if not allow_stride:
            raise ValueError(f"bufferViews[{bv_index}] must not define byteStride for sparse data")
        byte_stride = _require_int(
            raw_stride, f"bufferViews[{bv_index}].byteStride", minimum=_VEC3_ELEM_BYTES
        )

    return bv_byte_offset, bv_byte_length, byte_stride


def _resolve_target_name(mesh: dict[str, Any], target_index: int) -> str:
    extras = mesh.get("extras")
    if isinstance(extras, dict):
        target_names = extras.get("targetNames")
        if isinstance(target_names, list) and target_index < len(target_names):
            candidate = target_names[target_index]
            if isinstance(candidate, str) and candidate.strip():
                return candidate
    return f"target_{target_index}"


def _validate_sparse_indices(sparse_indices: np.ndarray, base_count: int) -> None:
    total = int(sparse_indices.shape[0])
    prev_last = -1
    for start in range(0, total, _CHUNK_SIZE):
        end = min(start + _CHUNK_SIZE, total)
        chunk = sparse_indices[start:end]
        first_val = int(chunk[0])
        if first_val <= prev_last:
            raise ValueError("sparse indices must be strictly increasing")
        if chunk.size > 1 and not bool(np.all(chunk[1:] > chunk[:-1])):
            raise ValueError("sparse indices must be strictly increasing")
        prev_last = int(chunk[-1])
    if prev_last >= base_count:
        raise ValueError(f"sparse index {prev_last} out of range for vertex count {base_count}")


def _view_vec3_chunk(
    mv: memoryview,
    base_byte_offset: int,
    stride: int,
    start: int,
    count: int,
) -> np.ndarray:
    chunk_offset = base_byte_offset + start * stride
    if stride == _VEC3_ELEM_BYTES:
        sub = mv[chunk_offset : chunk_offset + count * _VEC3_ELEM_BYTES]
        return np.frombuffer(sub, dtype=_FLOAT32_LE).reshape(count, 3)
    byte_span = (count - 1) * stride + _VEC3_ELEM_BYTES
    sub = mv[chunk_offset : chunk_offset + byte_span]
    return np.ndarray(
        shape=(count, 3),
        dtype=_FLOAT32_LE,
        buffer=sub,
        offset=0,
        strides=(stride, 4),
    )


def _chunk_metrics(arr_f64: np.ndarray) -> tuple[int, float, float]:
    dx = arr_f64[:, 0]
    dy = arr_f64[:, 1]
    dz = arr_f64[:, 2]
    sq = dx * dx
    sq += dy * dy
    sq += dz * dz
    norms = np.sqrt(sq)
    moved = int(np.count_nonzero(norms > _MOVED_THRESHOLD_M))
    peak = float(norms.max())
    sq_sum = float(sq.sum())
    return moved, peak, sq_sum


def _measure_accessor(
    doc: dict[str, Any],
    mv: memoryview,
    acc_index: int,
    base_count: int,
) -> tuple[int, float, float]:
    accessors = _require_list(doc.get("accessors"), "accessors")
    if acc_index < 0 or acc_index >= len(accessors):
        raise ValueError(f"accessor index {acc_index} out of range")
    acc = _require_dict(accessors[acc_index], f"accessors[{acc_index}]")

    if acc.get("type") != "VEC3":
        raise ValueError(f"accessors[{acc_index}].type must be 'VEC3'")
    comp_type = _require_int(acc.get("componentType"), f"accessors[{acc_index}].componentType")
    if comp_type != _FLOAT_COMPONENT_TYPE:
        raise ValueError(
            f"accessors[{acc_index}].componentType must be {_FLOAT_COMPONENT_TYPE} (FLOAT)"
        )
    normalized = acc.get("normalized", False)
    if not isinstance(normalized, bool):
        raise ValueError(f"accessors[{acc_index}].normalized must be a boolean")
    if normalized:
        raise ValueError(f"accessors[{acc_index}] must not be normalized")

    acc_count = _require_int(acc.get("count"), f"accessors[{acc_index}].count", minimum=1)
    if acc_count != base_count:
        raise ValueError(
            f"accessors[{acc_index}].count ({acc_count}) does not match base POSITION count ({base_count})"
        )

    bv_index_raw = acc.get("bufferView")
    has_base = bv_index_raw is not None
    base_byte_offset = 0
    base_stride = _VEC3_ELEM_BYTES

    if has_base:
        bv_index = _require_int(bv_index_raw, f"accessors[{acc_index}].bufferView", minimum=0)
        bv_offset, bv_length, bv_stride = _resolve_buffer_view(
            doc, mv, bv_index, allow_stride=True
        )
        acc_offset = (
            0
            if "byteOffset" not in acc
            else _require_int(acc["byteOffset"], f"accessors[{acc_index}].byteOffset", minimum=0)
        )
        base_stride = bv_stride if bv_stride is not None else _VEC3_ELEM_BYTES
        required_span = (acc_count - 1) * base_stride + _VEC3_ELEM_BYTES
        if acc_offset + required_span > bv_length:
            raise ValueError(
                f"accessors[{acc_index}] exceeds bufferViews[{bv_index}].byteLength ({bv_length})"
            )
        base_byte_offset = bv_offset + acc_offset
    elif "byteOffset" in acc:
        acc_offset = _require_int(acc["byteOffset"], f"accessors[{acc_index}].byteOffset", minimum=0)
        if acc_offset != 0:
            raise ValueError(
                f"accessors[{acc_index}].byteOffset must be 0 or omitted when bufferView is absent"
            )

    sparse_raw = acc.get("sparse")
    has_sparse = sparse_raw is not None
    sparse_indices: np.ndarray | None = None
    sparse_values: np.ndarray | None = None
    sparse_count = 0

    if has_sparse:
        sparse = _require_dict(sparse_raw, f"accessors[{acc_index}].sparse")
        sparse_count = _require_int(
            sparse.get("count"),
            f"accessors[{acc_index}].sparse.count",
            minimum=1,
            maximum=acc_count,
        )

        indices_obj = _require_dict(
            sparse.get("indices"), f"accessors[{acc_index}].sparse.indices"
        )
        idx_comp = _require_int(
            indices_obj.get("componentType"),
            f"accessors[{acc_index}].sparse.indices.componentType",
        )
        if idx_comp not in _SPARSE_INDEX_TYPES:
            raise ValueError(
                f"accessors[{acc_index}].sparse.indices.componentType must be 5121, 5123, or 5125"
            )
        idx_dtype, idx_itemsize = _SPARSE_INDEX_TYPES[idx_comp]
        idx_bv_index = _require_int(
            indices_obj.get("bufferView"),
            f"accessors[{acc_index}].sparse.indices.bufferView",
            minimum=0,
        )
        idx_bv_offset, idx_bv_length, _ = _resolve_buffer_view(
            doc, mv, idx_bv_index, allow_stride=False
        )
        idx_acc_offset = (
            0
            if "byteOffset" not in indices_obj
            else _require_int(
                indices_obj["byteOffset"],
                f"accessors[{acc_index}].sparse.indices.byteOffset",
                minimum=0,
            )
        )
        idx_span = sparse_count * idx_itemsize
        if idx_acc_offset + idx_span > idx_bv_length:
            raise ValueError(
                f"accessors[{acc_index}].sparse.indices exceeds bufferViews[{idx_bv_index}].byteLength"
            )
        idx_start = idx_bv_offset + idx_acc_offset
        sparse_indices = np.frombuffer(mv[idx_start : idx_start + idx_span], dtype=idx_dtype)

        values_obj = _require_dict(
            sparse.get("values"), f"accessors[{acc_index}].sparse.values"
        )
        val_bv_index = _require_int(
            values_obj.get("bufferView"),
            f"accessors[{acc_index}].sparse.values.bufferView",
            minimum=0,
        )
        val_bv_offset, val_bv_length, _ = _resolve_buffer_view(
            doc, mv, val_bv_index, allow_stride=False
        )
        val_acc_offset = (
            0
            if "byteOffset" not in values_obj
            else _require_int(
                values_obj["byteOffset"],
                f"accessors[{acc_index}].sparse.values.byteOffset",
                minimum=0,
            )
        )
        val_span = sparse_count * _VEC3_ELEM_BYTES
        if val_acc_offset + val_span > val_bv_length:
            raise ValueError(
                f"accessors[{acc_index}].sparse.values exceeds bufferViews[{val_bv_index}].byteLength"
            )
        val_start = val_bv_offset + val_acc_offset
        sparse_values = np.frombuffer(
            mv[val_start : val_start + val_span], dtype=_FLOAT32_LE
        ).reshape(sparse_count, 3)

        _validate_sparse_indices(sparse_indices, acc_count)

    if not has_base and not has_sparse:
        return 0, 0.0, 0.0

    if not has_base and has_sparse:
        assert sparse_values is not None
        moved = 0
        peak_m = 0.0
        sq_sums: list[float] = []
        for start in range(0, sparse_count, _CHUNK_SIZE):
            end = min(start + _CHUNK_SIZE, sparse_count)
            chunk_f32 = sparse_values[start:end]
            if not bool(np.all(np.isfinite(chunk_f32))):
                raise ValueError(f"accessors[{acc_index}].sparse.values contains non-finite values")
            chunk_f64 = chunk_f32.astype(np.float64, order="C", copy=True)
            c_moved, c_peak, c_sq_sum = _chunk_metrics(chunk_f64)
            moved += c_moved
            if c_peak > peak_m:
                peak_m = c_peak
            sq_sums.append(c_sq_sum)
        peak_mm = float(peak_m * _MM_PER_M)
        rms_mm = float(math.sqrt(math.fsum(sq_sums) / base_count) * _MM_PER_M)
        return moved, peak_mm, rms_mm

    moved = 0
    peak_m = 0.0
    sq_sums = []
    sp_lo = 0

    for start in range(0, base_count, _CHUNK_SIZE):
        end = min(start + _CHUNK_SIZE, base_count)
        chunk_len = end - start
        chunk_f32 = _view_vec3_chunk(mv, base_byte_offset, base_stride, start, chunk_len)
        if not bool(np.all(np.isfinite(chunk_f32))):
            raise ValueError(f"accessors[{acc_index}] contains non-finite values")
        chunk_f64 = chunk_f32.astype(np.float64, order="C", copy=True)

        if has_sparse and sp_lo < sparse_count:
            assert sparse_indices is not None and sparse_values is not None
            if int(sparse_indices[sp_lo]) < end:
                if int(sparse_indices[-1]) < end:
                    sp_hi = sparse_count
                else:
                    win_end = min(sparse_count, sp_lo + chunk_len)
                    key = sparse_indices.dtype.type(end)
                    sp_hi = sp_lo + int(
                        np.searchsorted(sparse_indices[sp_lo:win_end], key, side="left")
                    )
                if sp_hi > sp_lo:
                    sp_vals_chunk = sparse_values[sp_lo:sp_hi]
                    if not bool(np.all(np.isfinite(sp_vals_chunk))):
                        raise ValueError(
                            f"accessors[{acc_index}].sparse.values contains non-finite values"
                        )
                    local_idx = (sparse_indices[sp_lo:sp_hi].astype(np.int64) - start).astype(
                        np.intp
                    )
                    chunk_f64[local_idx] = sp_vals_chunk
                    sp_lo = sp_hi

        c_moved, c_peak, c_sq_sum = _chunk_metrics(chunk_f64)
        moved += c_moved
        if c_peak > peak_m:
            peak_m = c_peak
        sq_sums.append(c_sq_sum)

    peak_mm = float(peak_m * _MM_PER_M)
    rms_mm = float(math.sqrt(math.fsum(sq_sums) / base_count) * _MM_PER_M)
    return moved, peak_mm, rms_mm


def probe(
    doc: dict[str, Any],
    blob: bytes | bytearray | memoryview,
    mesh_index: int,
    prim_index: int,
) -> list[dict[str, Any]]:
    """Measure POSITION morph target displacements for a glTF2 mesh primitive."""
    doc_obj = _require_dict(doc, "doc")
    mv = _as_byte_view(blob)

    meshes = _require_list(doc_obj.get("meshes"), "meshes")
    m_idx = _require_int(mesh_index, "mesh_index", minimum=0)
    if m_idx >= len(meshes):
        raise ValueError(f"mesh_index {m_idx} out of range (len={len(meshes)})")
    mesh = _require_dict(meshes[m_idx], f"meshes[{m_idx}]")

    primitives = _require_list(mesh.get("primitives"), f"meshes[{m_idx}].primitives")
    p_idx = _require_int(prim_index, "prim_index", minimum=0)
    if p_idx >= len(primitives):
        raise ValueError(f"prim_index {p_idx} out of range (len={len(primitives)})")
    prim = _require_dict(primitives[p_idx], f"meshes[{m_idx}].primitives[{p_idx}]")

    attributes = _require_dict(prim.get("attributes"), "primitive.attributes")
    if "POSITION" not in attributes:
        raise ValueError("primitive.attributes missing required 'POSITION'")
    pos_acc_idx = _require_int(attributes["POSITION"], "primitive.attributes.POSITION", minimum=0)

    accessors = _require_list(doc_obj.get("accessors"), "accessors")
    if pos_acc_idx >= len(accessors):
        raise ValueError(f"base POSITION accessor index {pos_acc_idx} out of range")
    pos_acc = _require_dict(accessors[pos_acc_idx], f"accessors[{pos_acc_idx}]")
    if pos_acc.get("type") != "VEC3":
        raise ValueError(f"base POSITION accessors[{pos_acc_idx}].type must be 'VEC3'")
    if "componentType" in pos_acc:
        pos_comp = _require_int(
            pos_acc["componentType"], f"accessors[{pos_acc_idx}].componentType"
        )
        if pos_comp not in _VALID_COMPONENT_TYPES:
            raise ValueError(
                f"base POSITION accessors[{pos_acc_idx}].componentType ({pos_comp}) is invalid"
            )
    base_count = _require_int(pos_acc.get("count"), f"accessors[{pos_acc_idx}].count", minimum=1)

    if "targets" not in prim:
        return []
    targets = _require_list(prim["targets"], "primitive.targets")

    results: list[dict[str, Any]] = []
    for target_idx, raw_target in enumerate(targets):
        target = _require_dict(raw_target, f"primitive.targets[{target_idx}]")
        name = _resolve_target_name(mesh, target_idx)
        if "POSITION" not in target:
            moved, peak_mm, rms_mm = 0, 0.0, 0.0
        else:
            delta_acc_idx = _require_int(
                target["POSITION"],
                f"primitive.targets[{target_idx}].POSITION",
                minimum=0,
            )
            moved, peak_mm, rms_mm = _measure_accessor(doc_obj, mv, delta_acc_idx, base_count)
        results.append(
            {
                "index": target_idx,
                "name": name,
                "moved": moved,
                "peakMm": peak_mm,
                "rmsMm": rms_mm,
            }
        )
    return results
