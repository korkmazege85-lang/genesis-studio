"""MCP stdio round-trip via a fresh child Studio, never the user's history."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core import Studio


def request(method, params=None):
    return {"jsonrpc": "2.0", "method": method, "params": params or {}}


def call(name, **args):
    return request("tools/call", {"name": "genesis_" + name, "arguments": args})


def send(path, *requests, write=False):
    setup = [request("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                        clientInfo=dict(name="test", version="1"))),
             request("notifications/initialized"), request("tools/list")]
    lines = []
    for i, req in enumerate([*setup, *requests]):
        if i != 1:
            req = dict(req, id=i)
        lines.append(json.dumps(req, ensure_ascii=False))
    cmd = [sys.executable, "-B", str(ROOT / "agent_mcp.py")]
    result = subprocess.run(cmd + (["--write"] if write else []),
                            env=dict(os.environ, GENESIS_TEST_ROOT=str(path)),
                            input=("\n".join(lines) + "\n").encode(), capture_output=True,
                            check=True, timeout=200)
    replies = [json.loads(s) for s in result.stdout.splitlines()]
    assert [r["id"] for r in replies] == [0, 2, *range(3, len(lines))]
    assert replies[0]["result"]["protocolVersion"] == "2025-11-25"
    return replies[1]["result"]["tools"], replies[2:]


def data(reply):
    assert not reply["result"]["isError"], reply
    return json.loads(reply["result"]["content"][0]["text"])


class MCPTests(unittest.TestCase):
    def test_default_read_only(self):
        with TemporaryDirectory() as tmp:
            tools, rows = send(tmp, call("search", query="sentetik örnek"),
                               call("search", query="sentetik", decisions_only=True),
                               call("move", base=1, op="x", gid="lens", delta_mm=0.4),
                               call("parts", path="custom"), call("summary", version=False),
                               request("ping"))
            self.assertEqual(len(tools), 3)
            self.assertEqual(data(rows[0])["hits"][0]["kind"], "example")
            self.assertFalse(data(rows[1])["hits"])
            for row in rows[2:5]:
                self.assertEqual(row["error"]["code"], -32602)
            self.assertEqual(rows[-1]["result"], {})

    def test_isolated_blender_move_and_restore(self):
        with TemporaryDirectory() as tmp:
            studio = Studio(tmp)
            studio.init()
            move = call("move", base=1, op="demo.01", gid="lens", delta_mm=0.4)
            tools, rows = send(tmp, call("summary"), call("parts"), move, move,
                               call("restore", base=2, target=1, op="demo.02"),
                               call("restore", base=2, target=1), write=True)
            self.assertEqual(len(tools), 5)
            before, parts, moved, replay, restored = map(data, rows[:5])
            self.assertIn("lens", [p["gid"] for p in parts["parts"]])
            self.assertEqual(moved["head"], 2)
            self.assertTrue(moved["integrity"])
            self.assertAlmostEqual(moved["verification"]["actual_mm"], 0.4, delta=0.001)
            self.assertTrue(replay["operation"]["replay"])
            self.assertEqual(restored["sha"], before["sha"])
            self.assertEqual(rows[-1]["error"]["code"], -32602)
            self.assertEqual(studio.summary()["head"], 3)


if __name__ == "__main__":
    unittest.main()
