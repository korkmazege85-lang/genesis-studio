"""Local evidence for world-space mesh translations (T01) and scaling (T05).

The adapter must establish vertex correspondence and convert world coordinates
to millimetres before calling compare. A displacement is signed along world Z.
"""

from hashlib import sha256
import json
from time import perf_counter

import numpy as np


def _points(value):
    points = np.asarray(value)
    if points.ndim != 2 or points.shape[1] != 3 or not len(points):
        raise ValueError("En az bir XYZ noktası bekleniyor (N × 3).")
    if points.dtype.kind not in "iuf":
        raise ValueError("Koordinatlar gerçek sayı olmalı.")
    # The hash covers the same canonical byte layout for Blender and Python.
    points = np.ascontiguousarray(points, dtype="<f8")
    if not np.isfinite(points).all():
        raise ValueError("Koordinatlar sonlu olmalı.")
    return points


def compare(before, after, expected_mm=0.4, tolerance_mm=0.001):
    """Check every matching vertex, including off-axis drift.

    The maximum Euclidean error decides acceptance. The bounding box describes
    the failing vertices in the original frame. No point array leaves the host.
    """
    start, end = _points(before), _points(after)
    if start.shape != end.shape:
        raise ValueError("İki sürümün nokta sayıları eşleşmiyor.")
    expected_mm, tolerance_mm = float(expected_mm), float(tolerance_mm)
    if not np.isfinite([expected_mm, tolerance_mm]).all() or tolerance_mm < 0:
        raise ValueError("Hareket ve tolerans sonlu olmalı. Tolerans negatif olamaz.")

    with np.errstate(over="ignore", invalid="ignore"):
        residual = end - start
        residual[:, 2] -= expected_mm
        errors = np.sqrt(np.einsum("ij,ij->i", residual, residual))
    del residual
    if not np.isfinite(errors).all():
        raise ValueError("Sapma, hesaplanabilir sayı aralığını aştı.")

    bad = errors > tolerance_mm
    count = int(bad.sum())
    box = None
    if count:
        invalid = start[bad]
        box = {"min": invalid.min(axis=0).tolist(), "max": invalid.max(axis=0).tolist()}
        del invalid
    maximum = float(errors.max())
    rms = maximum * float(np.sqrt(np.mean((errors / maximum) ** 2))) if maximum else 0.0
    p99 = float(np.percentile(errors, 99))
    # Repeated argmax is linear for a fixed five samples and keeps ties stable.
    worst = []
    for _ in range(min(5, len(errors))):
        i = int(np.argmax(errors))
        worst.append({"index": i, "error_mm": float(errors[i])})
        errors[i] = -1.0

    return {
        "n": len(start),
        "passed": count == 0,
        "expected_mm": expected_mm,
        "tolerance_mm": tolerance_mm,
        "max_mm": maximum,
        "rms_mm": rms,
        "p99_mm": p99,
        "bad_count": count,
        "worst": worst,
        "error_box_mm": box,
        "before_sha256": sha256(start).hexdigest(),
        "after_sha256": sha256(end).hexdigest(),
    }


def _summary_bytes(report):
    return len(json.dumps(report, allow_nan=False, separators=(",", ":")).encode("utf-8"))


def benchmark():
    """Run deterministic synthetic near-origin float32 cases, without Blender."""
    begin = perf_counter()
    cases = []
    for n in (1_024, 1_000_000):
        tick = perf_counter()
        rng = np.random.default_rng(42)
        start = rng.random((n, 3), dtype=np.float32)
        start *= 100
        start -= 50
        end = start.copy()
        end[:, 2] += np.float32(0.4)
        clean = compare(start, end)
        # A single lateral fault is invisible to a Z-only or RMS-only check.
        index = n // 3
        end[index, 0] += np.float32(0.01)
        corrupted = compare(start, end)
        clean_bytes, corrupted_bytes = _summary_bytes(clean), _summary_bytes(corrupted)
        ok = (
            clean["passed"]
            and not corrupted["passed"]
            and corrupted["bad_count"] == 1
            and corrupted["worst"][0]["index"] == index
            and max(clean_bytes, corrupted_bytes) <= 2048
        )
        cases.append({
            "n": n,
            "passed": ok,
            "clean": clean,
            "corrupted": corrupted,
            "clean_bytes": clean_bytes,
            "corrupted_bytes": corrupted_bytes,
            "elapsed_ms": round((perf_counter() - tick) * 1000, 3),
        })
    return {
        "passed": all(case["passed"] for case in cases),
        "cases": cases,
        "elapsed_ms": round((perf_counter() - begin) * 1000, 3),
    }


if __name__ == "__main__":
    result = benchmark()
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))
    raise SystemExit(0 if result["passed"] else 1)
