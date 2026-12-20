"""PUZZLE: bounded triangle contacts in the base pose of two GLB primitives."""
from pathlib import Path
import re
import time

import numpy as np
from core import ensure
from vision import opened, geometry

_MAX_TRI = 300_000
_MAX_BOX = 60_000_000
_MAX_SAT = 1_500_000
_BLOCK = 96
_LIMIT = "Temas deneyi bütçeyi aştı. Daha küçük yüzeyler seçin."
_WARNING = ("Düğüm dönüşümleriyle temel yüzeyler karşılaştırıldı. İskelet, şekil anahtarları ve "
            "animasyon uygulanmadı. Kenar ve eş düzlem teması da sayılır. Temas tek başına "
            "kusur kanıtı değildir. Tam iç içe geçme yüzey temasından anlaşılamaz.")


def _id(key):
    ensure(isinstance(key, str) and re.fullmatch(r"(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})", key),
           "Geçerli bir yüzey seçin.")
    return tuple(map(int, key.split(".")))


def _local(n):
    def vector(field, default):
        out = np.asarray(n.get(field, default), dtype=np.float64)
        ensure(out.shape == (len(default),) and np.isfinite(out).all(), "Düğüm dönüşümü hatalı.")
        return out
    if "matrix" in n:
        ensure(not any(k in n for k in ("scale", "translation", "rotation")), "Çelişkili dönüşüm.")
        m = vector("matrix", [0] * 16).reshape(4, 4).T  # glTF uses column major order
        ensure(np.allclose(m[3], [0, 0, 0, 1], atol=1e-9), "Afin dönüşüm gerekli.")
        return m
    q = vector("rotation", [0, 0, 0, 1])
    norm = np.linalg.norm(q)
    ensure(abs(norm - 1) < 1e-3, "Düğüm dönüşü birim dörtlü olmalı.")
    x, y, z, w = q / norm
    transform = np.eye(4)
    transform[:3, :3] = np.array([
        [1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)],
        [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
        [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]) * vector("scale", [1]*3)
    transform[:3, 3] = vector("translation", [0]*3)
    return transform


def _transforms(doc, wanted):
    nodes = doc.get("nodes", [])
    scenes = doc.get("scenes", [])
    if scenes:
        si = doc.get("scene", 0)
        ensure(type(si) is int and 0 <= si < len(scenes), "Sahne bulunamadı.")
        roots = scenes[si].get("nodes", [])
    else:
        children = {j for node in nodes for j in node.get("children", [])}
        roots = [i for i in range(len(nodes)) if i not in children]
    pending = [(i, np.eye(4)) for i in roots]
    seen, world = set(), {}
    while pending:
        i, parent = pending.pop()
        ensure(type(i) is int and 0 <= i < len(nodes) and i not in seen, "Düğüm ağacı hatalı.")
        seen.add(i)
        n = nodes[i]
        matrix = parent @ _local(n)
        ensure(np.isfinite(matrix).all(), "Düğüm dönüşümü aralık dışında.")
        mi = n.get("mesh")
        if mi in wanted:
            ensure(mi not in world and "EXT_mesh_gpu_instancing" not in n.get("extensions", {}),
                   "Tek örneği olan yüzeyler seçin.")
            world[mi] = matrix
        pending.extend((j, matrix) for j in n.get("children", []))
    ensure(world.keys() == wanted, "Yüzeylerden biri etkin sahnede yok.")
    return world


def _world(doc, blob, ids, transform):
    mi, pi = ids
    ensure(mi < len(doc["meshes"]) and pi < len(doc["meshes"][mi]["primitives"]),
           "Yüzey kimliği bulunamadı.")
    part = doc["meshes"][mi]["primitives"][pi]
    pos = doc["accessors"][part["attributes"]["POSITION"]]["count"]
    count = doc["accessors"][part["indices"]]["count"] if "indices" in part else pos
    ensure(pos <= 3*_MAX_TRI and count <= 3*_MAX_TRI, _LIMIT)
    v, t = geometry(doc, blob, part)
    points = v @ transform[:3, :3].T + transform[:3, 3]
    ensure(np.isfinite(points).all() and np.abs(points).max() < 1e13, "Dünya koordinatı aralık dışında.")
    return points[t]


def _prepare(faces):
    # Preserve original triangle numbers. A zero-area triangle has no testable surface.
    area = np.cross(faces[:, 1] - faces[:, 0], faces[:, 2] - faces[:, 0])
    ids = np.flatnonzero(np.any(area != 0, axis=1))
    ensure(ids.size, "Yüzeyin ölçülebilir üçgeni yok.")
    low, high = faces[ids].min(1), faces[ids].max(1)
    # Morton order improves locality while keeping bounded Cartesian products.
    mid = (low + high) * .5
    grid = ((mid - mid.min(0)) * (1023 / np.maximum(np.ptp(mid, axis=0), 1e-18))).astype(np.uint32)
    key = np.zeros(len(ids), np.uint32)
    for bit in range(10):
        for k in range(3):
            key |= ((grid[:, k] >> bit) & 1) << (3 * bit + k)
    order = np.argsort(key, kind="stable")
    return ids[order], low[order], high[order]


def _candidates(a, b, tol):
    ia, la, ha = a
    ib, lb, hb = b
    starts = np.arange(0, len(ib), _BLOCK)
    blo, bhi = np.minimum.reduceat(lb, starts), np.maximum.reduceat(hb, starts)
    checked = 0
    for x in range(0, len(ia), _BLOCK):
        lo, hi = la[x:x+_BLOCK] - tol, ha[x:x+_BLOCK] + tol
        blocks = starts[((blo <= hi.max(0)) & (bhi >= lo.min(0))).all(axis=1)]
        for i in range(0, len(blocks), 4):
            y = (blocks[i:i+4, None] + np.arange(_BLOCK)).ravel()
            y = y[y < len(ib)]
            checked += len(lo) * len(y)
            ensure(checked <= _MAX_BOX, _LIMIT)
            pairs = ((lo[:, None] <= hb[y]) & (hi[:, None] >= lb[y])).all(axis=2)
            if pairs.any():
                u, v = pairs.nonzero()
                yield ia[x+u], ib[y[v]]


def _intersect(a, b, tolerance):
    """Closed triangles, including coplanar containment and edge/point contact."""
    # The separating axes are both normals and nine pairs of crossed edges.
    # Parallel faces also need edge normals in their common plane.
    a, b = a - a[:, :1], b - a[:, :1]
    ea = np.roll(a, -1, axis=1) - a
    eb = np.roll(b, -1, axis=1) - b
    na = np.cross(ea[:, 0], ea[:, 1])
    nb = np.cross(eb[:, 0], eb[:, 1])
    keep = np.ones(len(a), dtype=bool)

    def compare(axis):
        left = np.einsum("ijk,ik->ij", a, axis)
        right = np.einsum("ijk,ik->ij", b, axis)
        slack = tolerance * np.linalg.norm(axis, axis=1)
        keep[:] &= (left.min(1) <= right.max(1)+slack) & (right.min(1) <= left.max(1)+slack)

    compare(na)
    compare(nb)
    for i in range(3):
        if not keep.any():
            break
        compare(np.cross(na, ea[:, i]))
        compare(np.cross(nb, eb[:, i]))
        for j in range(3):
            compare(np.cross(ea[:, i], eb[:, j]))
    return keep


def check(path: Path, a: str, b: str) -> dict:
    start = time.monotonic()
    ids = [_id(a), _id(b)]
    ensure(ids[0] != ids[1], "İki farklı yüzey seçin.")
    with opened(path) as (doc, blob):
        transforms = _transforms(doc, {mi for mi, pi in ids})
        x, y = (_world(doc, blob, key, transforms[key[0]]) for key in ids)
    tol = max(np.ptp(m.reshape(-1, 3), axis=0).max() for m in (x, y)) * 1.e-10
    aa, bb = _prepare(x), _prepare(y)
    ignored = len(x) + len(y) - len(aa[0]) - len(bb[0])
    tested = count = 0
    examples = []
    buffer = []

    def flush():
        nonlocal count
        u, v = np.concatenate(buffer, axis=1)
        buffer.clear()
        contact = _intersect(x[u], y[v], tol)
        count += int(contact.sum())
        if len(examples) < 12:
            examples.extend(np.column_stack((u[contact], v[contact]))[:12-len(examples)].tolist())

    queued = 0
    for i, j in _candidates(aa, bb, tol):
        tested += len(i)
        ensure(tested <= _MAX_SAT and time.monotonic()-start < 25, _LIMIT)
        buffer.append((i, j))
        queued += len(i)
        if queued >= 8192:
            flush()
            queued = 0
    if buffer:
        flush()
    return dict(a=a, b=b, overlapPairs=count, examples=examples, candidatePairs=tested,
                skippedDegenerate=ignored, toleranceMeters=float(tol),
                warning=_WARNING + (f" {ignored} sıfır alanlı üçgen atlandı." if ignored else ""),
                elapsedMs=round(1000*(time.monotonic()-start), 2))
