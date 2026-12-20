"""Position of one GLB vertex in rest pose and at one animation time."""
from pathlib import Path
import math

import numpy as np

from contact import _local
from core import ensure
from vision import opened, _part, accessor, geometry


def _at(seq, i):
    ensure(type(i) is int and 0 <= i < len(seq), "GLB indisi aralık dışında.")
    return seq[i]


def _parents(doc, mesh):
    nodes = doc.get("nodes", [])
    scenes = doc.get("scenes")
    if scenes:
        queue = list(_at(scenes, doc.get("scene", 0)).get("nodes", []))
    else:
        kids = {c for n in nodes for c in n.get("children", [])}
        queue = [i for i in range(len(nodes)) if i not in kids]
    parents = {i: None for i in queue}
    matches = []
    for i in queue:
        node = _at(nodes, i)
        if node.get("mesh") == mesh:
            ensure("EXT_mesh_gpu_instancing" not in node.get("extensions", {}), "Çoklu örnek desteklenmiyor.")
            matches.append(i)
        for child in node.get("children", []):
            ensure(child not in parents, "Düğüm ağacında döngü veya tekrarlı ebeveyn.")
            parents[child] = i
            queue.append(child)
    ensure(len(matches) == 1, "Etkin sahnede yüzeyin tek örneği olmalı.")
    return parents, matches[0]


def _sample(times, keys, method, t, rotation):
    ensure(method in ("LINEAR", "STEP"), "Bu kanalın ara değerleme yöntemi desteklenmiyor.")
    j = int(np.searchsorted(times, t, side="right"))
    if j == 0 or j == len(times) or method == "STEP":
        return keys[max(0, j - 1)]
    i = j - 1
    a = float((t - float(times[i])) / (float(times[j]) - float(times[i])))
    x, y = keys[i], keys[j]
    if not rotation:
        return x + a * (y - x)
    nx, ny = np.linalg.norm(x), np.linalg.norm(y)
    ensure(abs(nx - 1) < 1e-3 and abs(ny - 1) < 1e-3, "Dönüş anahtarı geçersiz.")
    x, y = x / nx, y / ny
    dot = float(x @ y)
    if dot < 0:  # q and -q describe the same orientation
        dot, y = -dot, -y
    if dot > .999999:
        v = x + a * (y - x)
        return v / np.linalg.norm(v)
    theta = math.acos(dot)
    return (math.sin((1 - a) * theta) * x + math.sin(a * theta) * y) / math.sin(theta)


def _samples(doc, blob, anim, needed, node_id, target_count, t):
    changes = {}
    times = {}
    duration = 0.
    time_rows = key_rows = 0
    for ch in anim["channels"]:
        target = ch["target"]
        idx, path = target.get("node"), target["path"]
        sampler = _at(anim["samplers"], ch["sampler"])
        sid = sampler["input"]
        if sid not in times:
            time_rows += _at(doc["accessors"], sid)["count"]
            ensure(time_rows <= 4_000_000, "Klip zaman anahtarı sınırını aşıyor.")
            stamps = accessor(doc, blob, sid, "SCALAR")[:, 0]
            ensure(stamps.dtype.kind == "f" and stamps[0] >= 0 and np.all(np.diff(stamps) > 0),
                   "Zaman anahtarları sıralı olmalı.")
            duration = max(duration, float(stamps[-1]))
            times[sid] = stamps
        if idx not in needed or path == "weights" and idx != node_id:
            continue
        shape = {"translation": "VEC3", "rotation": "VEC4", "scale": "VEC3", "weights": "SCALAR"}
        ensure(path in shape and path not in changes.setdefault(idx, {}), "Desteklenmeyen veya tekrarlı kanal.")
        method = sampler.get("interpolation", "LINEAR")
        ensure(method in ("LINEAR", "STEP"), "Yalnız LINEAR ve STEP anahtarları destekleniyor.")
        stamps = times[sid]
        rows = len(stamps) * (target_count if path == "weights" else 1)
        key_rows += rows
        ensure(key_rows <= 8_000_000 and rows <= 1_500_000, "Klip anahtar sınırını aşıyor.")
        ensure(_at(doc["accessors"], sampler["output"])["count"] == rows, "Anahtar sayısı hatalı.")
        keys = accessor(doc, blob, sampler["output"], shape[path])
        ensure(keys.dtype.kind == "f", "Hareket anahtarları kayan noktalı olmalı.")
        keys = keys.reshape(len(stamps), -1).astype(np.float64)
        changes[idx][path] = _sample(stamps, keys, method, t, path == "rotation")
    return duration, changes


def _skin(doc, blob, node, node_id, prim, count, vertex):
    if "skin" not in node:
        return [(node_id, 1., np.eye(4))]
    skin = _at(doc["skins"], node["skin"])
    joints = skin["joints"]
    bind = None
    if "inverseBindMatrices" in skin:
        bind = accessor(doc, blob, skin["inverseBindMatrices"], "MAT4")
        ensure(len(bind) >= len(joints) and bind.dtype.kind == "f", "Bağ matrisi eksik.")
    pairs = []
    attrs = prim["attributes"]
    for key in attrs:
        if not key.startswith("JOINTS_"):
            continue
        w_id = attrs[key.replace("JOINTS_", "WEIGHTS_")]
        js = accessor(doc, blob, attrs[key], "VEC4")
        ws = accessor(doc, blob, w_id, "VEC4")
        ensure(len(js) == len(ws) == count and js.dtype.kind == "u", "Eklem sayısı hatalı.")
        weights = ws[vertex].astype(np.float64)
        if ws.dtype.kind != "f":
            ensure(ws.dtype.kind == "u" and ws.dtype.itemsize <= 2 and doc["accessors"][w_id].get("normalized"),
                   "İskelet ağırlığı biçimi geçersiz.")
            weights /= np.iinfo(ws.dtype).max
        ensure(np.all(weights >= 0), "Negatif eklem ağırlığı.")
        for slot, w in zip(js[vertex], weights):
            if w:
                joint = _at(joints, int(slot))
                matrix = np.eye(4) if bind is None else bind[slot].reshape(4, 4).T
                pairs.append((joint, float(w), matrix))
    total = sum(w for _, w, _ in pairs)
    ensure(total > 0, "Bu noktanın geçerli eklem ağırlığı yok.")
    return [(j, w / total, m) for j, w, m in pairs]


def _world(nodes, parents, influences, pos, changes):
    cache = {None: np.eye(4)}
    world = np.zeros(3)
    for j, weight, inverse in influences:
        todo = []
        k = j
        while k not in cache:
            todo.append(k)
            k = parents[k]
        for i in reversed(todo):
            cache[i] = cache[parents[i]] @ _local({**nodes[i], **changes.get(i, {})})
        # In world space joint transforms already include the skeleton's parents.
        # The mesh transform and inverse mesh transform cancel for a skinned mesh.
        world += weight * (cache[j] @ inverse @ pos)[:3]
    ensure(np.isfinite(world).all(), "Dünya koordinatı geçersiz.")
    return world


def measure(path: Path, part: str, vertex: int, clip: int, t: float) -> dict:
    """Base means the file's unanimated pose, not the first keyframe. Time is in seconds."""
    ensure(type(t) in (float, int) and math.isfinite(t) and t >= 0, "Geçersiz klip zamanı.")
    try:
        with opened(path) as (doc, blob):
            mi, pi = _part(doc, part)
            anim = _at(doc.get("animations", []), clip)
            mesh = doc["meshes"][mi]
            prim = mesh["primitives"][pi]
            positions, _ = geometry(doc, blob, prim)
            ensure(type(vertex) is int and 0 <= vertex < len(positions), "Nokta bulunamadı.")
            nodes = doc["nodes"]
            parents, node_id = _parents(doc, mi)
            node = nodes[node_id]
            influences = _skin(doc, blob, node, node_id, prim, len(positions), vertex)
            needed = set()
            for j in [node_id] + [i for i, _, _ in influences]:
                ensure(j in parents, "Eklem etkin sahnede yok.")
                while j is not None and j not in needed:
                    needed.add(j)
                    j = parents[j]
            targets = prim.get("targets", [])
            duration, changes = _samples(doc, blob, anim, needed, node_id, len(targets), float(t))
            # Accommodate the 4-decimal duration in the library metadata.
            ensure(t <= duration + .000051, "Zaman klip süresini aşıyor.")
            default = node.get("weights", mesh.get("weights", [0.] * len(targets)))
            weights = np.asarray([default, changes.get(node_id, {}).get("weights", default)], dtype=np.float64)
            ensure(weights.shape == (2, len(targets)), "Şekil ağırlığı sayısı hatalı.")
            pos = np.tile(np.append(positions[vertex], 1.), (2, 1))
            active = np.flatnonzero(np.any(weights != 0, axis=0))
            ensure(len(active)*len(positions) <= 16_000_000, "Etkin şekiller nokta ölçüm bütçesini aşıyor.")
            for i in active:
                if "POSITION" in targets[i]:
                    offset = accessor(doc, blob, targets[i]["POSITION"], "VEC3")
                    ensure(len(offset) == len(positions) and offset.dtype.kind == "f", "Şekil hedefi hatalı.")
                    pos[:, :3] += weights[:, i, None] * offset[vertex]
            base = _world(nodes, parents, influences, pos[0], {})
            world = _world(nodes, parents, influences, pos[1], changes)
            return dict(part=part, vertex=vertex, clip=clip, time=min(float(t), duration), duration=duration,
                        base=base.tolist(), world=world.tolist(), distance=float(np.linalg.norm(world - base)),
                        warning="glTF dünya birimi. Dışa aktarma ölçeği gerçek boyuttan farklı olabilir. "
                                "Fark dosyanın animasyonsuz pozuna göredir.")
    except (TypeError, IndexError, KeyError, AttributeError, OverflowError) as ex:
        raise ValueError("Klip veya iskelet verisi geçersiz.") from ex
