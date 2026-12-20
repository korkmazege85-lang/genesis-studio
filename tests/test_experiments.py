"""Exercise T07/T08 against a real Blender scene in temporary stores only."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import base64
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import Studio, uid
from experiments import action


class Experiments(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="iris-exp-")
        cls.addClassCleanup(tmp.cleanup)
        cls.seed = Path(tmp.name) / "seed"
        s = Studio(cls.seed)
        s.init()
        s.commit(dict(action="move", op="valid", gid="lens", delta=.4, base=1))
        cls.head_hash = s.integrity(2)["sha"]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="iris-t-")
        self.addCleanup(tmp.cleanup)
        self.store = shutil.copytree(self.seed, Path(tmp.name) / "copy")
        self.studio = Studio(self.store)

    def act(self, name, **kw):
        return action(self.studio, dict(action="exp_" + name, **kw))

    def tearDown(self):
        self.assertEqual(self.studio.state()["head"], 2)
        self.assertEqual(self.studio.integrity(2)["sha"], self.head_hash)

    def test_t07_intersection_then_exhaustion_restart_and_replay(self):
        ident = uid()
        req = dict(base=2, target=8, deltas=[-1.4, .2], id=ident)
        p = self.act("plan", **req)
        self.assertEqual(p, self.act("plan", **req))
        with self.assertRaises(ValueError):
            self.act("plan", **dict(req, target=8.2))
        with self.assertRaises(ValueError):
            self.act("step", id=ident, index=1)
        p = self.act("step", id=ident, index=0)
        self.assertEqual(p["status"], "paused")
        self.assertEqual(p["best"], 2)
        self.assertGreater(p["points"][-1]["pairs"], 0)
        self.studio = Studio(self.store)
        self.assertEqual(self.act("step", id=ident, index=0), p)
        self.assertEqual(self.act("read", id=ident), p)
        self.assertEqual(self.act("list")["plans"][0]["id"], ident)
        with ThreadPoolExecutor(max_workers=2) as pool:
            trial = list(pool.map(lambda i: self.act("step", id=ident, index=i), [1, 1]))
        self.assertEqual(trial[0], trial[1])
        p = trial[0]
        self.assertEqual(p["status"], "exhausted")
        self.assertEqual(p["done"], 2)
        self.assertEqual(p["best"], 4)
        self.assertAlmostEqual(p["points"][-1]["height"], 7.6, delta=.001)
        with self.assertRaises(ValueError):
            self.act("step", id=ident, index=2)
        self.assertEqual(len(self.studio.state()["history"]), 4)
        for v in (3, 4):
            row = self.studio.summary(v)["revision"]
            self.assertEqual((row["parent"], row["branch"]), (2, "experiment_" + ident))

    def test_successful_early_stop_and_retry_after_interruption(self):
        p = self.act("plan", id=uid(), base=1, target=8.0, deltas=[1, 2])
        with patch("core.adapter", side_effect=ValueError("interrupted")):
            with self.assertRaisesRegex(ValueError, "interrupted"):
                self.act("step", id=p["id"], index=0)
        self.assertEqual(self.act("read", id=p["id"]), p)
        p = self.act("step", id=p["id"], index=0)
        self.assertEqual(p["status"], "success")
        self.assertEqual(p["done"], 1)
        self.assertEqual(p["best"], 3)
        with self.assertRaises(ValueError):
            self.act("step", id=p["id"], index=1)

    def test_invalid_plans(self):
        for values in ([], [0], [True], [float("nan")], [21], [2, 2], list(range(1, 10))):
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.act("plan", base=2, target=8, id=uid(), deltas=values)
        self.assertEqual(self.act("list")["plans"], [])
        with self.assertRaises(ValueError):
            self.studio.commit(dict(action="move", base=2, gid="lens", delta=1, op="a", experiment=uid()))

    def test_t08_shuffled_sides_private_until_vote_and_evidence(self):
        with patch("experiments.secrets.randbelow", return_value=1):
            blind = self.act("blind", first=1, second=2)
        self.assertEqual(set(blind), {"id", "A", "B"})
        self.assertEqual(set(blind["A"]["parts"][0]), {"start", "tris", "groups", "lens"})
        self.assertEqual(sum(p["lens"] for p in blind["A"]["parts"]), 1)
        self.assertEqual(base64.b64decode(blind["A"]["data"]), self.studio.mesh(2))
        self.assertEqual(base64.b64decode(blind["B"]["data"]), self.studio.mesh(1))
        self.assertFalse(self.act("list")["votes"])
        with self.assertRaises(ValueError):
            self.act("vote", id=blind["id"], choice="B")
        ready = self.act("ready", id=blind["id"])
        vote = dict(id=blind["id"], choice="B", reason="Daha sakin", area="Mercek", **ready)
        recorded = self.act("vote", **vote)
        self.assertEqual(recorded["preferred"], 1)
        self.studio = Studio(self.store)
        self.assertEqual(self.act("vote", **vote), recorded)
        self.assertEqual(self.act("list")["votes"], [recorded])
        self.assertEqual(self.studio.memory.search("sakin")[0]["kind"], "evidence")
        self.assertFalse(self.studio.memory.decisions("sakin"))
        with self.assertRaises(ValueError):
            self.act("vote", **dict(vote, choice="A"))
        with self.assertRaises(ValueError):
            self.act("ready", id=blind["id"])

    def test_tie_and_reject_same_view(self):
        with self.assertRaises(ValueError):
            self.act("blind", first=1, second=1)
        with self.assertRaises(ValueError):
            self.act("blind", first=1, second=128)
        other = self.studio.commit(dict(action="restore", base=1, target=2, op=uid()))["version"]
        with self.assertRaises(ValueError):
            self.act("blind", first=2, second=other)
        blind = self.act("blind", first=1, second=2)
        ready = self.act("ready", id=blind["id"])
        res = self.act("vote", id=blind["id"], choice="tie", **ready)
        self.assertIsNone(res["preferred"])
        self.assertEqual(res["choice"], "tie")


if __name__ == "__main__":
    unittest.main()
