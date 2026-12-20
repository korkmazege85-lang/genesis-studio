"""Deterministic diffing of GENESIS part snapshots across immutable revisions."""

from dataclasses import dataclass
import math
from typing import Any

_REQUIRED_FIELDS = ("id", "positions", "topology", "label", "min", "max")


@dataclass(frozen=True, slots=True)
class _PartRecord:
    part_id: str
    positions: str
    topology: str
    label: str
    min_raw: tuple[int | float, int | float, int | float]
    max_raw: tuple[int | float, int | float, int | float]
    center_mm: tuple[float, float, float]


def _parse_vector3(
    value: Any,
    field_name: str,
    part_id: str,
) -> tuple[
    tuple[int | float, int | float, int | float],
    tuple[float, float, float],
]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(
            f"Part {part_id!r} field {field_name!r} must be a 3-element array"
        )

    raw_coords: list[int | float] = []
    float_coords: list[float] = []
    for idx, item in enumerate(value):
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError(
                f"Part {part_id!r} field {field_name!r}[{idx}] must be an int or float"
            )
        try:
            as_float = float(item)
        except OverflowError as exc:
            raise ValueError(
                f"Part {part_id!r} field {field_name!r}[{idx}] must be finite"
            ) from exc
        if not math.isfinite(as_float):
            raise ValueError(
                f"Part {part_id!r} field {field_name!r}[{idx}] must be finite"
            )
        raw_coords.append(item)
        float_coords.append(as_float)

    return (
        (raw_coords[0], raw_coords[1], raw_coords[2]),
        (float_coords[0], float_coords[1], float_coords[2]),
    )


def _index_parts(parts: Any, arg_name: str) -> dict[str, _PartRecord]:
    if not isinstance(parts, list):
        raise ValueError(f"{arg_name!r} must be a list of part dicts")

    indexed: dict[str, _PartRecord] = {}
    for idx, entry in enumerate(parts):
        if not isinstance(entry, dict):
            raise ValueError(f"{arg_name}[{idx}] must be a dict")

        missing = [field for field in _REQUIRED_FIELDS if field not in entry]
        if missing:
            raise ValueError(
                f"{arg_name}[{idx}] missing required fields: {', '.join(missing)}"
            )

        part_id = entry["id"]
        if not isinstance(part_id, str) or not part_id.strip():
            raise ValueError(f"{arg_name}[{idx}] field 'id' must be a nonempty str")
        if part_id in indexed:
            raise ValueError(f"Duplicate part id {part_id!r} in {arg_name!r}")

        positions = entry["positions"]
        topology = entry["topology"]
        label = entry["label"]
        if not isinstance(positions, str):
            raise ValueError(f"Part {part_id!r} field 'positions' must be a str")
        if not isinstance(topology, str):
            raise ValueError(f"Part {part_id!r} field 'topology' must be a str")
        if not isinstance(label, str):
            raise ValueError(f"Part {part_id!r} field 'label' must be a str")

        min_raw, min_f = _parse_vector3(entry["min"], "min", part_id)
        max_raw, max_f = _parse_vector3(entry["max"], "max", part_id)

        for axis in range(3):
            if max_raw[axis] < min_raw[axis]:
                raise ValueError(
                    f"Part {part_id!r} has negative extent on axis {axis}"
                )

        center_mm = (
            0.5 * min_f[0] + 0.5 * max_f[0],
            0.5 * min_f[1] + 0.5 * max_f[1],
            0.5 * min_f[2] + 0.5 * max_f[2],
        )

        indexed[part_id] = _PartRecord(
            part_id=part_id,
            positions=positions,
            topology=topology,
            label=label,
            min_raw=min_raw,
            max_raw=max_raw,
            center_mm=center_mm,
        )

    return indexed


def _center_delta(
    before_center: tuple[float, float, float],
    after_center: tuple[float, float, float],
    part_id: str,
) -> list[float]:
    delta: list[float] = []
    for axis in range(3):
        diff = after_center[axis] - before_center[axis]
        if not math.isfinite(diff):
            raise ValueError(
                f"Part {part_id!r} center delta is non-finite on axis {axis}"
            )
        delta.append(0.0 if diff == 0.0 else diff)
    return delta


def compare_parts(
    before: list[dict[str, Any]],
    after: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two part revision lists and return a JSON-serializable diff."""
    before_map = _index_parts(before, "before")
    after_map = _index_parts(after, "after")

    before_ids = set(before_map)
    after_ids = set(after_map)

    added = sorted(after_ids - before_ids)
    removed = sorted(before_ids - after_ids)
    unchanged: list[str] = []
    changed: list[dict[str, Any]] = []

    for part_id in sorted(before_ids & after_ids):
        old = before_map[part_id]
        new = after_map[part_id]

        reasons: list[str] = []
        if old.topology != new.topology:
            reasons.append("topology")
        if old.positions != new.positions:
            reasons.append("positions")
        if old.label != new.label:
            reasons.append("label")
        if old.min_raw != new.min_raw or old.max_raw != new.max_raw:
            reasons.append("bounds")

        if not reasons:
            unchanged.append(part_id)
        else:
            changed.append(
                {
                    "id": part_id,
                    "reasons": reasons,
                    "center_delta_mm": _center_delta(
                        old.center_mm, new.center_mm, part_id
                    ),
                }
            )

    return {
        "added": added,
        "removed": removed,
        "unchanged": unchanged,
        "changed": changed,
    }
