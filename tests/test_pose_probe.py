"""Rigid and weighted GLB point probes with analytical poses."""
import json
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory
import unittest
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pose_probe import measure


def translation(x):
    m = np.eye(4)
    m[0, 3] = x
    return m.T.flatten().tolist()


class PoseProbeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.glb"
        self.data = bytearray()
        self.attrs = {}
        self.node = dict(mesh=0, translation=[2, 0, 0])
        self.prim = dict(attributes=self.attrs)
        self.anim = dict(channels=[], samplers=[])
        self.doc = dict(asset={"version": "2.0"}, scenes=[dict(nodes=[0])], scene=0,
                        nodes=[dict(children=[1], matrix=translation(10)), self.node],
                        meshes=[dict(primitives=[self.prim])], animations=[self.anim],
                        accessors=[], bufferViews=[])
        self.attrs["POSITION"] = self.add("VEC3", [[1,0,0],[0,1,0],[0,0,0]])

    def add(self, kind, values, u8=False, normalized=False):
        layout = np.asarray(values, dtype="u1" if u8 else "<f4")
        self.data.extend(b"\0" * (-len(self.data) % 4))
        idx = len(self.doc["bufferViews"])
        self.doc["bufferViews"].append(dict(buffer=0, byteOffset=len(self.data), byteLength=layout.nbytes))
        self.doc["accessors"].append(dict(bufferView=idx, count=len(layout), type=kind,
                                           componentType=5121 if u8 else 5126, normalized=normalized))
        self.data.extend(layout.tobytes())
        return idx

    def channel(self, path, kind, values, node=1, method="LINEAR", times=(0, 2)):
        self.anim["channels"].append(dict(target=dict(node=node, path=path), sampler=len(self.anim["samplers"])))
        self.anim["samplers"].append(dict(input=self.add("SCALAR", times),
                                           output=self.add(kind, values), interpolation=method))

    def run_at(self, t=1., **kwargs):
        self.data.extend(b"\0" * (-len(self.data) % 4))
        self.doc["buffers"] = [dict(byteLength=len(self.data))]
        header = json.dumps(self.doc).encode()
        header += b" " * (-len(header) % 4)
        raw = struct.pack("<4sIII4s", b"glTF", 2, 28+len(header)+len(self.data), len(header), b"JSON")
        raw += header + struct.pack("<I4s", len(self.data), b"BIN\0") + self.data
        self.path.write_bytes(raw)
        request = dict(part="0.0", vertex=0, clip=0, t=t)
        result = measure(self.path, **{**request, **kwargs})
        json.dumps(result, allow_nan=False)
        self.assertEqual(self.path.read_bytes(), raw)
        return result

    def test_rigid_parent_child_scale_slerp(self):
        self.channel("rotation", "VEC4", [[0,0,0,1],[0,0,1,0]])
        self.channel("scale", "VEC3", [[1,1,1],[3,1,1]])
        r = self.run_at()
        np.testing.assert_allclose(r["base"], [13,0,0])
        np.testing.assert_allclose(r["world"], [12,2,0])
        self.assertAlmostEqual(r["distance"], 5**.5)
        self.assertEqual((r["time"], r["duration"], r["clip"]), (1, 2, 0))

    def test_single_key_antipodal_rotation_and_step(self):
        self.channel("rotation", "VEC4", [[0,0,0,1],[0,0,0,-1]])
        self.channel("translation", "VEC3", [[3,0,0],[9,0,0]], method="STEP")
        self.channel("scale", "VEC3", [[2,1,1]], times=(.5,))
        np.testing.assert_allclose(self.run_at(.4)["world"], [15,0,0])
        np.testing.assert_allclose(self.run_at(1.9)["world"], [15,0,0])
        np.testing.assert_allclose(self.run_at(2)["world"], [21,0,0])

    def test_skin_joints_multiple_sets_and_bind_transforms(self):
        self.node.update(skin=0, translation=[99,2,3])
        self.doc["nodes"][0]["children"].extend([2,3])
        self.doc["nodes"].extend([dict(translation=[2,0,0]),dict(translation=[3,0,0])])
        inv = self.add("MAT4", [translation(-2), translation(-3)])
        self.doc["skins"] = [dict(joints=[2,3], inverseBindMatrices=inv)]
        for i, w in enumerate([85,170]):
            self.attrs[f"JOINTS_{i}"] = self.add("VEC4", [[i,0,0,0]]*3, u8=True)
            self.attrs[f"WEIGHTS_{i}"] = self.add("VEC4", [[w,0,0,0]]*3, u8=True, normalized=True)
        self.channel("translation", "VEC3", [[2,0,0],[2,12,0]], node=2)
        self.channel("translation", "VEC3", [[3,0,0],[9,0,0]], node=3)
        result = self.run_at()
        np.testing.assert_allclose(result["base"], [11,0,0])
        np.testing.assert_allclose(result["world"], [13,2,0])

    def test_morph_in_mesh_local_space_before_trs(self):
        self.node["scale"] = [3,1,1]
        self.doc["meshes"][0]["weights"] = [.25]
        self.prim["targets"] = [{"POSITION":self.add("VEC3", [[4,0,0]]*3)}]
        self.channel("weights", "SCALAR", [0,1])
        result = self.run_at()
        np.testing.assert_allclose(result["base"], [18,0,0])
        np.testing.assert_allclose(result["world"], [21,0,0])

    def test_invalid_arguments_and_ambiguous_instances(self):
        self.channel("translation", "VEC3", [[1,0,0],[3,0,0]])
        for invalid in [dict(t=-1),dict(t=float("nan")),dict(t=4),dict(clip=True),dict(clip=-1),
                        dict(vertex=3),dict(part="0.99")]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.run_at(**invalid)
        self.doc["nodes"][0]["children"].append(2)
        self.doc["nodes"].append(dict(mesh=0))
        with self.assertRaises(ValueError):
            self.run_at()

    def test_reject_unsupported_interpolation(self):
        self.channel("translation", "VEC3", [[1,0,0],[3,0,0]], method="CUBICSPLINE")
        with self.assertRaisesRegex(ValueError, "LINEAR"):
            self.run_at()


if __name__ == "__main__":
    unittest.main()
