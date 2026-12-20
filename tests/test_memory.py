"""T06 — bağlam kaynağı ve örneklerin karar haline gelmemesi."""

from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from memory import Memory


class MemoryTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "memory.sqlite"
        self.plan = ROOT / "GENESIS-Master-Blueprint.md"
        self.m = Memory(self.db, self.plan)

    def test_synthetic_example_never_becomes_decision(self):
        hit = self.m.search("sentetik örnek", 1)[0]
        self.assertEqual(hit["kind"], "example")
        self.assertIn("gerçek bir karar değildir", hit["text"])
        self.assertTrue(hit["source"].startswith(self.plan.name + ":"))
        self.m.add("note", "Örnek notu", "Sentetik kayıtla ilgili not.", "Test")
        self.m.add("evidence", "Örnek kanıtı", "Sentetik kayıt için ölçüm.", "Test")
        self.assertFalse(self.m.decisions("sentetik"))
        self.m.add("decision", "Sentetik seçim", "Örnek kayıt onaylandı.", "Test kararı")
        self.assertFalse(self.m.decisions("gerçek"))

    def test_restart_and_idempotence(self):
        ident = self.m.add("decision", "İris ve ışık", "Kırmızı ışığı koru.", "Onay 17")
        before = self.m.search("sentetik")
        del self.m
        reopened = Memory(self.db, self.plan)
        self.assertEqual(reopened.search("sentetik"), before)
        self.assertEqual(reopened.decisions("IRIS ISIK"), [{
            "id": ident, "kind": "decision", "title": "İris ve ışık",
            "text": "Kırmızı ışığı koru.", "source": "Onay 17",
        }])
        self.assertEqual(reopened.search("KIRMIZI", 1)[0]["id"], ident)
        self.assertEqual(reopened.search("", 1)[0]["id"], ident)
        # Confirm a separate process can retrieve the same sourced decision.
        child = subprocess.check_output(
            [sys.executable, "-B", "-c",
             "from memory import Memory; import sys; "
             "m = Memory(*sys.argv[1:]); print(m.decisions('iris isik')[0]['id'])",
             self.db, self.plan], cwd=ROOT, text=True,
        )
        self.assertEqual(child.strip(), ident)

    def test_reindex_keeps_independent_entries(self):
        ident = self.m.add("note", "Görev", "İkinci deneme", "Yerel")
        local = self.db.with_suffix(".md")
        local.write_text("## Yüzey\n\nDoğrulanacak örnek.", encoding="utf-8")
        m = Memory(self.db, local)
        self.assertFalse(m.search("sentetik"))
        self.assertEqual(m.search("Görev")[0]["id"], ident)
        self.assertEqual(m.search("Yüzey")[0]["kind"], "example")
        with sqlite3.connect(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM g_memory").fetchone()[0], 2)
        db.close()

    def test_query_syntax_and_validation(self):
        self.assertEqual(self.m.search('")*'), [])
        self.assertLessEqual(len(self.m.search("göz NEAR * ( OR", 3)), 3)
        for bad in ("example", "blueprint", "", None):
            with self.assertRaises(ValueError):
                self.m.add(bad, "X", "Y", "Z")
        for arg in ("", " ", None, "a\0b", "x" * 4001):
            with self.assertRaises(ValueError):
                self.m.add("decision", "X", arg, "Z")
        for bad in (False, 0, 51, None):
            with self.assertRaises(ValueError):
                self.m.search("iris", bad)


if __name__ == "__main__":
    main()
