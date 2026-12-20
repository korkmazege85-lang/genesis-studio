"""GENESIS MEMORY — yerel, kaynaklı çalışma notları ve plan araması."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
import unicodedata
from uuid import uuid4


def _fold(s):
    """I, ı, İ, i ve aksansız yazımlar aynı dizin anahtarını kullanır."""
    plain = unicodedata.normalize("NFKD", s.casefold().replace("ı", "i"))
    return "".join(c for c in plain if not unicodedata.combining(c))


def _checked(value, name, size, *, empty=False):
    if not isinstance(value, str) or "\x00" in value or len(value) > size:
        raise ValueError(f"{name} en fazla {size} karakter olmalı.")
    if not empty and not value.strip():
        raise ValueError(f"{name} boş olamaz.")
    return value.strip()


def _paragraphs(filename, body):
    section = "GENESIS Master Blueprint"
    in_code = False
    for line, raw in enumerate(body.splitlines(), 1):
        s = raw.strip()
        if s.startswith(("~~~", "```")):
            in_code = not in_code
        if not s or in_code or s.startswith(("~~~", "```", "![")):
            continue
        if s.startswith("#"):
            section = s.lstrip("# ").strip()
            continue
        if s.startswith("|"):
            if re.fullmatch(r"[-:| ]+", s):
                continue
            s = " · ".join(c.strip() for c in s.strip("|").split("|"))
        s = s.removeprefix("- ").replace("*", "")
        # Match explicit example labels. Merely mentioning sampling (örnekleme)
        # in a technical passage does not make that passage a design example.
        heading = _fold(s.split(" — ", 1)[0])
        labeled = re.search(r"\b(?:ornek|ornegi|ornekleri|temsili|zorunlu negatif test)\b", heading)
        kind = "example" if labeled else "blueprint"
        # An explicit example is searchable but can never be a decision.
        ident = f"bp-{line}-" + sha256(s.encode()).hexdigest()[:12]
        yield ident, kind, section, s, f"{filename}:{line}"


class Memory:
    """Each call opens its own local connection. No server or remote model."""

    def __init__(self, path: Path, blueprint: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        plan = Path(blueprint)
        content = plan.read_text(encoding="utf-8-sig") if plan.exists() else None
        with self._open() as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS g_memory USING fts5(
                id UNINDEXED, kind UNINDEXED, title UNINDEXED, text UNINDEXED,
                source UNINDEXED, heading, body, prefix='3 4 5')""")
            db.execute("""CREATE TABLE IF NOT EXISTS g_memory_import(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), digest TEXT)""")
            if content is None:
                return  # A moved plan must not wipe the last known import.
            digest = sha256(("2:" + plan.name + content).encode()).hexdigest()
            if db.execute("SELECT digest FROM g_memory_import").fetchone() == (digest,):
                return
            db.execute("DELETE FROM g_memory WHERE kind IN ('example','blueprint')")
            for record in _paragraphs(plan.name, content):
                self._insert(db, *record)
            db.execute("INSERT OR REPLACE INTO g_memory_import VALUES(1, ?)", (digest,))

    def _open(self):
        return closing(sqlite3.connect(self.path, timeout=10))

    @staticmethod
    def _insert(db, ident, kind, title, text, source):
        db.execute("INSERT INTO g_memory VALUES (?,?,?,?,?,?,?)",
                   (ident, kind, title, text, source, _fold(title), _fold(text)))

    def add(self, kind: str, title: str, text: str, source: str) -> str:
        """Only the caller can explicitly classify an entry as a decision."""
        if kind not in ("decision", "note", "evidence"):
            raise ValueError("Kayıt türü decision, note veya evidence olmalı.")
        title = _checked(title, "Başlık", 150)
        text = _checked(text, "Metin", 4000)
        source = _checked(source, "Kaynak", 300)
        ident = uuid4().hex
        with self._open() as db, db:
            self._insert(db, ident, kind, title, text, source)
        return ident

    def search(self, query: str, limit: int = 6) -> list[dict]:
        """Rank related passages by BM25. Preserve source and type in every hit."""
        return self._find(query, limit, decisions=False)

    def decisions(self, query: str) -> list[dict]:
        """Use all supplied terms. Never infer a decision from related words."""
        return self._find(query, 50, decisions=True)

    def _find(self, query, limit, *, decisions):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("Sonuç sayısı 1 ile 50 arasında olmalı.")
        query = _checked(query, "Arama", 500, empty=True)
        terms = list(dict.fromkeys(re.findall(r"[^\W_]+", _fold(query))))
        if query and not terms:
            return []
        sql = "SELECT id,kind,title,text,source FROM g_memory WHERE 1"
        params = []
        if decisions:
            sql += " AND kind='decision'"
        if terms:
            # Construct literals only, never interpret user input as FTS syntax.
            words = ['"' + t + '"' + ('*' if len(t) >= 3 and not decisions else '') for t in terms]
            params.append((" AND " if decisions else " OR ").join(words))
            sql += " AND g_memory MATCH ? ORDER BY bm25(g_memory,0,0,0,0,0,3,1), rowid DESC"
        else:
            sql += " ORDER BY kind IN ('example','blueprint'), rowid DESC"
        with self._open() as db:
            db.row_factory = sqlite3.Row
            return [dict(r) for r in db.execute(sql + " LIMIT ?", [*params, limit])]
