"""Small in-memory fixtures, no proprietary character files or network needed."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from light_glb import make_preview


def encoded(data, raw):
    text = json.dumps(data, ensure_ascii=False).encode("utf8")
    text += b" " * (-len(text) % 4)
    raw += b"\0" * (-len(raw) % 4)
    header = struct.pack("<4sIII4s", b"glTF", 2, 28 + len(text) + len(raw), len(text), b"JSON")
    return header + text + struct.pack("<I4s", len(raw), b"BIN\0") + raw


def read(path):
    content = path.read_bytes()
    magic, version, size, n, kind = struct.unpack_from("<4sIII4s", content)
    assert (magic, version, size, kind) == (b"glTF", 2, len(content), b"JSON")
    assert struct.unpack_from("<I4s", content, n + 20) == (size - n - 28, b"BIN\0")
    return json.loads(content[20:n+20]), content[n+28:]


def fixture(cubic=False):
    raw = bytearray()
    views, attrs = [], []

    def attr(values, kind="VEC3", count=3, stride=None):
        view = dict(buffer=0, byteOffset=len(raw), byteLength=4 * len(values))
        if stride:
            view["byteStride"] = stride
        views.append(view)
        raw.extend(struct.pack(f"<{len(values)}f", *values))
        attrs.append(dict(bufferView=len(views)-1, count=count, type=kind, componentType=5126))
        return len(attrs)-1

    base = attr([0, 0, 0, 10, 0, 1, 0, 11, 0, 0, 1, 12], stride=16)
    attrs[base].update(min=[0, 0, 0], max=[0, 1, 1])
    # Exporters sometimes group megabytes of unrelated data in one view.
    raw.extend(b"x" * 4096)
    views[0]["byteLength"] += 4096
    targets = [attr([0] * 9), attr([0, .5, 0] * 3), attr([0, 0, -1] * 3)]
    for i, y, z in zip(targets, [0, .5, 0], [0, 0, -1]):
        attrs[i].update(min=[0, y, z], max=[0, y, z])
    times = attr([0, 1], "SCALAR", 2)
    attrs[times].update(min=[0], max=[1])
    translations = attr([1, 2, 3, 4, 5, 6], count=2)
    triplets = [[1, 0, 0], [1, .75, 0]]
    if cubic:
        triplets = [[0, 0, 0], [0, 0, 0], [0, 1, 0], [0, -.5, 0], [0, 0, 0], [0, 0, 0]]
    weights = attr(sum(triplets, []), "SCALAR", 3 * len(triplets))
    samplers = [
        dict(input=times, output=translations),
        dict(input=times, output=weights, interpolation="CUBICSPLINE" if cubic else "LINEAR"),
    ]
    channels = [dict(target=dict(node=0, path="weights"), sampler=1),
                dict(target=dict(node=0, path="translation"), sampler=0)]
    anim = dict(name="Örnek", channels=channels, samplers=samplers)
    prim = dict(material=0, attributes=dict(POSITION=base), targets=[dict(POSITION=i) for i in targets])
    mesh = dict(primitives=[prim], weights=[0, 0, 0], extras={"targetNames": ["noop", "smile", "blink"]})
    data = dict(asset={"version": "2.0"}, scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0)],
                meshes=[mesh], materials=[dict(name="Göz")], animations=[anim], bufferViews=views,
                accessors=attrs, buffers=[dict(byteLength=len(raw))])
    return data, bytes(raw)


def values(data, binary, idx):
    attr = data["accessors"][idx]
    size = attr["count"] * (1 if attr["type"] == "SCALAR" else 3)
    v = data["bufferViews"][attr["bufferView"]]
    return struct.unpack_from(f"<{size}f", binary, v["byteOffset"] + attr.get("byteOffset", 0))


class LightGLBTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name) / "source.glb"
        self.dst = Path(tmp.name) / "sub" / "view.glb"

    def preview(self, data, raw, clip=-1):
        before = encoded(data, raw)
        self.src.write_bytes(before)
        report = make_preview(self.src, self.dst, clip)
        self.assertEqual(before, self.src.read_bytes())
        self.assertEqual(report["sourceBytes"], len(before))
        self.assertEqual(report["previewBytes"], self.dst.stat().st_size)
        return report, *read(self.dst)

    def test_neutral_pose_keeps_material_and_deinterleaves_geometry(self):
        info, doc, raw = self.preview(*fixture())
        self.assertFalse(info["hasAnimation"])
        self.assertNotIn("animations", doc)
        self.assertNotIn("weights", doc["meshes"][0])
        part = doc["meshes"][0]["primitives"][0]
        self.assertNotIn("targets", part)
        self.assertEqual(doc["materials"][part["material"]]["name"], "Göz")
        self.assertEqual(values(doc, raw, part["attributes"]["POSITION"]), (0,0,0,0,1,0,0,0,1))
        self.assertEqual(len(raw), 36)

    def test_active_targets_and_sampler_indices_follow_selected_clip(self):
        info, doc, raw = self.preview(*fixture(), clip=0)
        self.assertTrue(info["hasAnimation"])
        self.assertEqual((info["morphTargets"], info["keptTargets"], info["channels"]), (3, 1, 2))
        self.assertEqual(doc["meshes"][0]["extras"]["targetNames"], ["smile"])
        motion = doc["animations"][0]
        channels = {c["target"]["path"]: motion["samplers"][c["sampler"]] for c in motion["channels"]}
        self.assertEqual(values(doc, raw, channels["weights"]["output"]), (0, .75))
        self.assertEqual(values(doc, raw, channels["translation"]["output"]), (1, 2, 3, 4, 5, 6))
        self.assertEqual(channels["translation"]["input"], channels["weights"]["input"])

    def test_nonzero_tangent_alone_drives_cubic_morph(self):
        _, doc, raw = self.preview(*fixture(cubic=True), clip=0)
        sampler = doc["animations"][0]["samplers"][0]
        self.assertEqual(sampler["interpolation"], "CUBICSPLINE")
        self.assertEqual(values(doc, raw, sampler["output"]), (0, 0, 1, -.5, 0, 0))

    def test_node_and_mesh_default_weights_survive(self):
        data, raw = fixture()
        data["nodes"][0]["weights"] = [0, 0, .5]
        data["meshes"][0]["weights"] = [0, 1, 0]
        info, doc, _ = self.preview(data, raw)
        self.assertEqual(info["keptTargets"], 2)
        self.assertEqual(doc["nodes"][0]["weights"], [0, .5])
        self.assertEqual(doc["meshes"][0]["weights"], [1, 0])

    def test_weight_only_clip_with_no_effect_is_explicit(self):
        data, raw = fixture()
        data["animations"][0]["channels"].pop()
        data["meshes"][0]["primitives"][0]["targets"][1] = {"POSITION": 1}
        info, doc, _ = self.preview(data, raw, clip=0)
        self.assertFalse(info["hasAnimation"])
        self.assertTrue(info["limitations"])
        self.assertNotIn("animations", doc)

    def test_external_and_malformed_data_rejected_without_replacing_output(self):
        self.dst.parent.mkdir()
        self.dst.write_bytes(b"old-preview")
        for change in (
            lambda d: d.update(images=[{"uri": "https://example.invalid/a.jpg"}]),
            lambda d: d["buffers"][0].update(uri="file:///test.bin"),
            lambda d: d["bufferViews"][0].update(byteLength=8),
            lambda d: d["accessors"][0].update(sparse={}),
            lambda d: d["meshes"][0]["primitives"][0].update(indices=-1),
            lambda d: d["animations"][0]["samplers"][1].update(output=4),
            lambda d: d["animations"][0]["channels"][1]["target"].update(node=33),
            lambda d: d.update(extensionsUsed=["EXT_meshopt_compression"]),
        ):
            with self.subTest(change=change):
                data, raw = fixture()
                change(data)
                with self.assertRaises(ValueError):
                    self.preview(data, raw, clip=0)
                self.assertEqual(self.dst.read_bytes(), b"old-preview")

    def test_reject_clip_indices_same_file_and_truncated_headers(self):
        original = encoded(*fixture())
        self.src.write_bytes(original)
        with self.assertRaises(ValueError):
            make_preview(self.src, self.src)
        for clip in (False, -2, 1, "0"):
            with self.assertRaises(ValueError):
                make_preview(self.src, self.dst, clip)
        self.assertEqual(self.src.read_bytes(), original)
        for n in (1, 15, 28, len(original)-1):
            self.src.write_bytes(original[:n])
            with self.assertRaises(ValueError):
                make_preview(self.src, self.dst)
        self.assertFalse(self.dst.exists())


if __name__ == "__main__":
    unittest.main()
