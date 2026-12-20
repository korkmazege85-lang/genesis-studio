"""Bounded GLB 2.0 preview writer. The source is never modified.

The large bufferViews produced by some exporters contain unrelated attributes,
poses and clips. Copy referenced *accessors*, including interleaved data, not
entire views. Image payloads and transforms remain unchanged.
"""
from pathlib import Path
import json
import math
import os
import struct
import tempfile

import numpy as np


_MIB = 1 << 20
_COMPONENT = {5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4}
_DTYPE = {5120: "i1", 5121: "u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}
_LANES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT2": 4, "MAT3": 9, "MAT4": 16}
# Only extensions that do not introduce new references to accessors or buffers.
_SUPPORTED = {
    "KHR_texture_transform", "KHR_mesh_quantization", "KHR_lights_punctual",
    "KHR_materials_unlit", "KHR_materials_clearcoat", "KHR_materials_emissive_strength",
    "KHR_materials_transmission", "KHR_materials_ior", "KHR_materials_sheen",
    "KHR_materials_specular", "KHR_materials_volume", "KHR_materials_iridescence",
    "KHR_materials_anisotropy", "KHR_materials_dispersion", "EXT_texture_webp",
}


def _check(condition, text="Geçersiz GLB alanı."):
    if not condition:
        raise ValueError(text)


def _uint(n):
    _check(type(n) is int and n >= 0, "Geçersiz GLB indisi veya boyutu.")
    return n


def _item(array, i):
    _check(_uint(i) < len(array), "GLB indisi aralık dışında.")
    return array[i]


def _guard(obj):
    if isinstance(obj, dict):
        _check("uri" not in obj, "Önizleme için dış adres içermeyen tek bir GLB gerekli.")
        _check(not (set(obj.get("extensions", {})) - _SUPPORTED), "Desteklenmeyen GLB uzantısı.")
        for v in obj.values():
            _guard(v)
    elif isinstance(obj, list):
        for v in obj:
            _guard(v)
    elif isinstance(obj, float):
        _check(math.isfinite(obj), "Sonlu olmayan GLB değeri.")


def _header(src):
    magic, version, length, size, kind = struct.unpack("<4sIII4s", src.read(20))
    _check((magic, version, kind) == (b"glTF", 2, b"JSON") and length == os.fstat(src.fileno()).st_size,
           "GLB 2.0 başlığı veya dosya boyutu geçersiz.")
    _check(size % 4 == 0 and 0 < size <= 32 * _MIB and size + 28 <= length, "GLB JSON boyutu geçersiz.")
    data = json.loads(src.read(size).decode("utf-8"))
    binary, tag = struct.unpack("<I4s", src.read(8))
    _check(tag == b"BIN\0" and binary % 4 == 0 and src.tell() + binary == length,
           "Tek gömülü BIN bölümü gerekli.")
    _check(data["asset"]["version"] == "2.0" and len(data["buffers"]) == 1, "Yalnız gömülü GLB 2.0 kabul edilir.")
    n = _uint(data["buffers"][0]["byteLength"])
    _check(0 <= binary - n <= 3, "GLB veri sınırı geçersiz.")
    _check(not ((set(data.get("extensionsUsed", [])) | set(data.get("extensionsRequired", []))) - _SUPPORTED),
           "Sıkıştırılmış veya desteklenmeyen GLB uzantısı.")
    _guard(data)
    for view in data["bufferViews"]:
        _check(_uint(view["buffer"]) == 0 and _uint(view.get("byteOffset", 0)) + _uint(view["byteLength"]) <= n,
               "GLB görünümü dosya sınırını aşıyor.")
    return data, src.tell(), length


class _Pack:
    def __init__(self, src):
        self.src = src
        self.data, self.start, self.size = _header(src)
        self.attrs = self.data.pop("accessors")
        self.views = self.data.pop("bufferViews")
        self.data.update(accessors=[], bufferViews=[])
        self.blobs = []
        self.remap = {}
        self.offset = 0

    def layout(self, idx):
        attr = _item(self.attrs, idx)
        _check("sparse" not in attr and "bufferView" in attr,
               "Seyrek veya sanal erişimci desteklenmiyor. Yoğun GLB olarak dışa aktarın.")
        view = _item(self.views, attr["bufferView"])
        unit = _COMPONENT[attr["componentType"]]
        _check(not attr["type"].startswith("MAT") or unit == 4, "Paketli matris desteklenmiyor.")
        width = unit * _LANES[attr["type"]]
        stride = _uint(view.get("byteStride", width))
        count = _uint(attr["count"])
        head = _uint(attr.get("byteOffset", 0))
        _check(0 < count and width <= stride <= 252 and stride % unit == 0
               and head + stride * (count - 1) + width <= view["byteLength"],
               "Erişimci, GLB veri aralığını aşıyor.")
        return self.start + view.get("byteOffset", 0) + head, count, stride, width

    def chunks(self, layout):
        """Stream a dense or strided range in at most 1 MiB reads."""
        offset, count, stride, width = layout
        while count:
            rows = min(count, _MIB // stride)
            self.src.seek(offset)
            n = (rows - 1) * stride + width
            block = self.src.read(n)
            _check(len(block) == n, "Eksik GLB verisi.")
            if stride == width:
                yield block
            else:
                yield np.ndarray((rows, width), np.uint8, block, strides=(stride, 1)).tobytes()
            count -= rows
            offset += stride * rows

    def blob(self, item, target=None):
        length = len(item) if isinstance(item, bytes) else item[1] * item[3]
        _check(length > 0 and self.offset + length <= 512 * _MIB, "GLB önizlemesi aktarım sınırını aşıyor.")
        view = dict(buffer=0, byteOffset=self.offset, byteLength=length)
        if target is not None:
            _check(target in (34962, 34963), "Geçersiz GLB tampon hedefi.")
            view["target"] = target
        self.data["bufferViews"].append(view)
        self.blobs.append(item)
        self.offset += length + (-length % 4)
        return len(self.blobs) - 1

    def ref(self, i):
        if _uint(i) not in self.remap:
            attr = dict(_item(self.attrs, i))
            old = _item(self.views, attr["bufferView"]) if "bufferView" in attr else {}
            attr.update(bufferView=self.blob(self.layout(i), old.get("target")), byteOffset=0)
            self.remap[i] = len(self.data["accessors"])
            self.data["accessors"].append(attr)
        return self.remap[i]

    def changed(self, index):
        dtype = _DTYPE[self.attrs[index]["componentType"]]
        return any(np.frombuffer(block, dtype=dtype).any() for block in self.chunks(self.layout(index)))

    def weights(self, sample, width):
        n = _uint(_item(self.attrs, sample["input"])["count"])
        if sample.get("interpolation") == "CUBICSPLINE":
            n *= 3
        i = sample["output"]
        values = _item(self.attrs, i)
        _check(width and values["componentType"] == 5126 and values["type"] == "SCALAR"
               and values["count"] == n * width and 0 < n * width <= 2 * _MIB,
               "Hareket ağırlıklarının biçimi veya boyutu desteklenmiyor.")
        result = np.frombuffer(b"".join(self.chunks(self.layout(i))), dtype="<f4").reshape(n, width)
        _check(np.isfinite(result).all(), "Geçersiz hareket ağırlığı.")
        return result

    def encode_weights(self, sample, width, indices):
        if len(indices) == width:
            return self.ref(sample["output"])
        packed = np.ascontiguousarray(self.weights(sample, width)[:, indices], dtype="<f4")
        idx = len(self.data["accessors"])
        self.data["accessors"].append(dict(bufferView=self.blob(packed.tobytes()),
                                           componentType=5126, count=packed.size, type="SCALAR"))
        return idx

    def convert(self, clip):
        data = self.data
        meshes, nodes = data["meshes"], data.get("nodes", [])
        animations = data.pop("animations", [])
        _check(type(clip) is int and -1 <= clip < len(animations), "Hareket klibi bulunamadı.")
        motion = animations[clip] if clip >= 0 else None
        limits = []
        if len(animations) > int(motion is not None):
            limits.append("Önizleme yalnız seçilen hareketi içerir." if motion is not None else
                          "Hareket klipleri temel pozda yüklenmez.")
        for image in data.get("images", []):
            _check(image.get("mimeType") in ("image/png", "image/jpeg", "image/webp"), "Desteklenmeyen doku biçimi.")
            v = _item(self.views, image["bufferView"])
            image["bufferView"] = self.blob((self.start + v.get("byteOffset", 0), v["byteLength"], 1, 1))
        for skin in data.get("skins", []):
            if "inverseBindMatrices" in skin:
                skin["inverseBindMatrices"] = self.ref(skin["inverseBindMatrices"])
            for joint in skin["joints"]:
                _item(nodes, joint)
        counts, active = [], []
        for mesh in meshes:
            _check(mesh["primitives"], "Boş GLB geometrisi.")
            width = len(mesh["primitives"][0].get("targets", []))
            _check(all(len(p.get("targets", [])) == width for p in mesh["primitives"]),
                   "Aynı geometride farklı sayıda biçim hedefi.")
            counts.append(width)
            active.append(set())

        def register(record, i):
            if "weights" in record:
                weights = record["weights"]
                _check(len(weights) == counts[i] and all(type(w) in (float, int) for w in weights),
                       "Varsayılan biçim ağırlıkları geçersiz.")
                active[i].update(j for j, w in enumerate(weights) if w)

        for i, mesh in enumerate(meshes):
            register(mesh, i)
        for node in nodes:
            if "mesh" in node:
                _item(meshes, node["mesh"])
                register(node, node["mesh"])
        tracks = []
        if motion is not None:
            for c in motion["channels"]:
                target = c["target"]
                node = _item(nodes, target["node"])
                s = _item(motion["samplers"], c["sampler"])
                _check(target["path"] in ("weights", "translation", "rotation", "scale"),
                       "Desteklenmeyen hareket kanalı.")
                mesh_id = None
                if target["path"] == "weights":
                    mesh_id = node["mesh"]
                    matrix = self.weights(s, counts[mesh_id])
                    active[mesh_id].update(np.flatnonzero(matrix.any(axis=0)).tolist())
                tracks.append((c, s, mesh_id))

        kept = []
        budget = 32 * _MIB
        skipped = 0
        for i, mesh in enumerate(meshes):
            keep = []
            for j in sorted(active[i]):
                # All primitives of a mesh share the same set of retained slots.
                refs = [idx for p in mesh["primitives"] for idx in p["targets"][j].values()]
                cost = sum(n * width for _, n, _, width in map(self.layout, refs))
                if len(keep) >= 48 or cost > budget:
                    skipped += 1
                    continue
                if any(self.changed(idx) for idx in refs):
                    keep.append(j)
                    budget -= cost
            kept.append(keep)
            for part in mesh["primitives"]:
                _check("POSITION" in part["attributes"], "Geometride POSITION yok.")
                part["attributes"] = {key: self.ref(idx) for key, idx in part["attributes"].items()}
                if "indices" in part:
                    part["indices"] = self.ref(part["indices"])
                old = part.pop("targets", [])
                if keep:
                    part["targets"] = [{k: self.ref(val) for k, val in old[j].items()} for j in keep]
            _filter(mesh, "weights", keep)
            if isinstance(mesh.get("extras"), dict):
                _filter(mesh["extras"], "targetNames", keep)
        for node in nodes:
            if "mesh" in node:
                _filter(node, "weights", kept[node["mesh"]])
        if skipped:
            limits.append(f"{skipped} etkin biçim hedefi WebGL önizleme sınırını aştı.")
        total, included = sum(counts), sum(map(len, kept))
        if total - included > skipped:
            limits.append("Bu pozda veya klipte kullanılmayan ya da sıfır değişimli biçim hedefleri atlandı.")

        channels, samplers = [], []
        for c, s, i in tracks:
            if i is not None and not kept[i]:
                continue
            out = self.ref(s["output"]) if i is None else self.encode_weights(s, counts[i], kept[i])
            channels.append(dict(c, sampler=len(samplers)))
            samplers.append(dict(s, input=self.ref(s["input"]), output=out))
        if channels:
            data["animations"] = [dict(motion, channels=channels, samplers=samplers)]
        elif motion is not None:
            limits.append("Klipte önizlenebilir etkin kanal bulunamadı. Temel poz gösteriliyor.")
        data["buffers"] = [dict(byteLength=self.offset)]
        return dict(sourceBytes=self.size, clip=clip, hasAnimation=bool(channels), channels=len(channels),
                    morphTargets=total, keptTargets=included, limitations=limits)

    def write(self, stream):
        metadata = json.dumps(self.data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf8")
        metadata += b" " * (-len(metadata) % 4)
        size = 28 + len(metadata) + self.offset
        stream.write(struct.pack("<4sIII4s", b"glTF", 2, size, len(metadata), b"JSON"))
        stream.write(metadata)
        stream.write(struct.pack("<I4s", self.offset, b"BIN\0"))
        for item in self.blobs:
            if isinstance(item, bytes):
                stream.write(item)
            else:
                for fragment in self.chunks(item):
                    stream.write(fragment)
            stream.write(b"\0" * (-stream.tell() % 4))
        _check(stream.tell() == size, "Önizleme boyutu doğrulanamadı.")
        return size


def _filter(record, key, indices):
    if key in record:
        values = record.pop(key)
        if indices:
            record[key] = [_item(values, j) for j in indices]


def make_preview(src: Path, dst: Path, clip: int = -1) -> dict:
    """Create an independent preview GLB atomically. clip=-1 means bind/default pose."""
    src, dst = Path(src), Path(dst)
    _check(src.resolve() != dst.resolve() and not (dst.exists() and src.samefile(dst)),
           "Kaynak GLB üzerine yazılamaz.")
    temp = None
    try:
        with src.open("rb") as f:
            job = _Pack(f)
            report = job.convert(clip)
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=dst.parent, delete=False) as writer:
                temp = Path(writer.name)
                report["previewBytes"] = job.write(writer)
        os.replace(temp, dst)
        return report
    except (struct.error, TypeError, KeyError, IndexError, RecursionError, AttributeError, OverflowError) as err:
        raise ValueError("Geçersiz veya desteklenmeyen GLB yapısı.") from err
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
