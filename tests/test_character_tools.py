"""Character MCP tools read a disposable library only, never the workstation catalog."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import character_tools as api
from agent_mcp import encode
from characters import Library


def fixture(path):
    # Two overlapping triangles as two primitives of one mesh.
    data = struct.pack("<18f", 0,0,0, 1,0,0, 0,1,0, .25,.25,-1, .25,.25,1, .25,.5,1)
    doc = dict(asset={"version":"2.0"}, scenes=[{"nodes":[0]}], nodes=[{"mesh":0}],
               buffers=[dict(byteLength=len(data))],
               bufferViews=[dict(buffer=0, byteLength=36, byteOffset=i*36) for i in (0,1)],
               accessors=[dict(type="VEC3", componentType=5126, count=3, bufferView=i) for i in (0,1)],
               meshes=[dict(name="Eye", primitives=[dict(attributes={"POSITION":i}) for i in (0,1)])])
    meta = json.dumps(doc).encode()
    meta += b" " * (-len(meta) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28+len(meta)+len(data), len(meta), b"JSON")
                     + meta + struct.pack("<I4s", len(data), b"BIN\0") + data)


def call(suffix, **args):
    return api.dispatch("genesis_character" + suffix, args)


class CharacterTools(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        env = patch.dict(os.environ, GENESIS_TEST_ROOT=str(self.tmp))
        env.start()
        self.addCleanup(env.stop)

    def seed(self):
        source = self.tmp/"iris.glb"
        fixture(source)
        lib = Library(self.tmp)
        # This suite exercises the bridge, independent of the topology scoring module.
        def counts(v, tri):
            return dict(vertices=len(v), triangles=len(tri), areaM2=.5)
        with patch.dict(sys.modules, topology=SimpleNamespace(analyze=counts),
                        morph_probe=SimpleNamespace(probe=None)):
            reference = lib.add(source)
            project = lib.add(source, "project")
        return reference["id"], project["id"]

    def test_discovery_and_empty_list_create_nothing(self):
        self.assertEqual(api.names, {t["name"] for t in api.tools})
        for t in api.tools:
            self.assertTrue(t["annotations"]["readOnlyHint"])
            self.assertFalse(t["annotations"]["openWorldHint"])
            self.assertFalse(t["inputSchema"]["additionalProperties"])
        self.assertEqual(call("s")["items"], [])
        self.assertFalse((self.tmp/"characters").exists())

    def test_read_only_summary_part_and_paging(self):
        first, second = self.seed()
        def snapshot():
            return {p:p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        before = snapshot()
        page1, page2 = call("s", limit=1), call("s", offset=1, limit=1)
        self.assertEqual(page1["nextOffset"], 1)
        self.assertIsNone(page2["nextOffset"])
        self.assertEqual({page1["items"][0]["id"], page2["items"][0]["id"]}, {first, second})
        report = call("_report", id=first, offset=1, limit=1)
        self.assertEqual(report["total"], 2)
        self.assertEqual(report["parts"][0]["id"], "0.1")
        self.assertIsNone(report["nextOffset"])
        detail = call("_part", id=first, part="0.1")
        self.assertEqual(detail["part"]["vertices"], 3)
        self.assertLess(len(encode(detail)), 2000)
        self.assertNotIn(str(self.tmp), encode(detail))
        self.assertEqual(snapshot(), before)

    def test_geometric_queries_and_deltas(self):
        left, right = self.seed()
        data = call("_region", id=left, part="0.0", vertex=0, limit=1)
        self.assertEqual(data["space"], "mesh-local")
        self.assertEqual(data["local"], [0,0,0])
        self.assertEqual(data["adjacentCount"], 2)
        self.assertEqual(len(data["adjacent"]), 1)
        self.assertEqual(call("_contact", id=left, a="0.0", b="0.1")["overlapPairs"], 1)
        summary = call("_compare", left=left, right=right)
        self.assertEqual(summary["rightMinusLeft"]["parts"], 0)
        pair = call("_compare", left=left, right=right, left_part="0.0", right_part="0.1")
        self.assertEqual(pair["right"]["part"]["id"], "0.1")
        self.assertEqual(pair["rightMinusLeft"]["triangles"], 0)

    def test_stdio_registration_and_limits(self):
        x, _ = self.seed()
        messages = [
            dict(method="initialize", id=1, params={}),
            dict(method="notifications/initialized"),
            dict(method="tools/list", id=2),
            dict(method="tools/call", id=3, params=dict(
                name="genesis_character_region", arguments=dict(id=x, part="0.1", vertex=1))),
            dict(method="tools/call", id=4, params=dict(
                name="genesis_characters", arguments=dict(limit=99))),
        ]
        payload = "".join(json.dumps(dict(jsonrpc="2.0", **msg)) + "\n" for msg in messages)
        entry = ("from agent_mcp import serve_tools; import character_tools as c; "
                 "serve_tools('read',c.tools,c.dispatch)")
        proc = subprocess.run([sys.executable, "-B", "-c", entry], input=payload.encode(),
                              cwd=Path(api.__file__).parent, capture_output=True, timeout=20, check=True)
        replies = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertEqual({t["name"] for t in replies[1]["result"]["tools"]}, api.names)
        self.assertFalse(replies[2]["result"]["isError"])
        self.assertEqual(json.loads(replies[2]["result"]["content"][0]["text"])["vertex"], 1)
        self.assertEqual(replies[3]["error"]["code"], -32602)

    def test_reject_invalid_requests_and_corruption(self):
        x, y = self.seed()
        for suffix, args in [
                ("s", dict(limit=0)), ("s", dict(limit=13)), ("s", dict(offset=True)),
                ("s", dict(path="outside")), ("_report", dict(id="../")),
                ("_part", dict(id=x, part="00.1")), ("_part", dict(id=x, part="0.3")),
                ("_region", dict(id=x, part="0.0", vertex=False)),
                ("_region", dict(id=x, part="0.0", vertex=3)),
                ("_contact", dict(id=x, a="0.0", b="0.0")),
                ("_compare", dict(left=x, right=y, right_part="0.1")),
                ("_compare", dict(left=x, right=x)), ("_write", dict(id=x))]:
            with self.subTest(suffix=suffix, args=args), self.assertRaises(ValueError):
                call(suffix, **args)
        library = Library(self.tmp)
        library.raw(x).write_bytes(b"bad payload")
        with self.assertRaises(ValueError):
            call("_region", id=x, part="0.0", vertex=0)
        library.getfile(y, "report.json").write_text("{}", encoding="utf8")
        with self.assertRaises(ValueError):
            call("_report", id=y)


if __name__ == "__main__":
    unittest.main()
