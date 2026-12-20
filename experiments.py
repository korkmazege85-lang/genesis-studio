"""İris experiments and blind comparisons. Only Studio.commit creates revisions.

A plan is immutable. Its completed steps are the committed revisions themselves,
so a restart never loses a step or consumes an extra attempt.
"""
import base64
import json
import math
import re
import secrets
import sqlite3
import time

from core import ensure, parse, uid

TOLERANCE = 0.01  # mm between the lens/ring height difference and the chosen target
MAX_STEPS = 8
MAX_BYTES = 24 * 1024 * 1024


def _setup(s):
    with s.sql() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS iris_plans(
            id TEXT PRIMARY KEY, base INTEGER NOT NULL, target REAL NOT NULL,
            deltas TEXT NOT NULL, created REAL NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS iris_comparisons(
            id TEXT PRIMARY KEY, a INTEGER NOT NULL, b INTEGER NOT NULL,
            created REAL NOT NULL, ticket TEXT, choice TEXT, reason TEXT,
            area TEXT, voted REAL)""")


def _id(req):
    key = req.get("id")
    ensure(isinstance(key, str) and re.fullmatch("[a-f0-9]{32}", key), "Geçersiz kimlik.")
    return key


def _number(n):
    return type(n) in (float, int) and -10000 <= n <= 10000 and math.isfinite(n)


def _plan(s, db, ident):
    plan = db.execute("SELECT * FROM iris_plans WHERE id=?", (ident,)).fetchone()
    ensure(plan, "Deney bulunamadı.")
    deltas = json.loads(plan["deltas"])
    versions = [plan["base"]] + [r[0] for r in db.execute(
        "SELECT id FROM revisions WHERE branch=? ORDER BY id", ("experiment_" + ident,))]
    ensure(len(versions) <= len(deltas) + 1, "Deney bütçesi tutarsız.")
    points, best = [], None
    for index, version in enumerate(versions):
        folder = s.checked(db, version)
        nb = parse(folder / "scene.json")["neighbor"]
        height, pairs = nb["height_mm"], nb["intersect_pairs"]
        error = abs(height - plan["target"])
        p = dict(version=version, height=height, pairs=pairs, error=error,
                 delta=0 if index == 0 else deltas[index - 1])
        if not pairs and (best is None or error < best["error"]):
            best = p
        points.append(p)
    done = len(points) - 1
    status = ("success" if best and best["error"] <= TOLERANCE else
              "exhausted" if done == len(deltas) else "paused")
    return dict(id=ident, base=plan["base"], target=plan["target"], tol=TOLERANCE,
                deltas=deltas, points=points, done=done, status=status,
                best=best and best["version"], created=plan["created"])


def _new_plan(s, req):
    ident = _id(req)
    target, values, base = req.get("target"), req.get("deltas"), req.get("base")
    ensure(_number(target), "Geçerli bir tepe farkı yazın.")
    ensure(type(values) is list and 1 <= len(values) <= MAX_STEPS,
           f"1 ile {MAX_STEPS} arasında aday belirleyin.")
    ensure(all(_number(d) and .001 <= abs(d) <= 20 for d in values)
           and len(set(values)) == len(values),
           "Her konum farklı ve ±0,001 ile ±20 mm arasında olmalı.")
    with s.sql(True) as db:
        folder = s.checked(db, base, True)
        nb = parse(folder / "scene.json")["neighbor"]
        ensure(not nb["intersect_pairs"], "Başlangıç için kesişmeyen bir sürüm seçin.")
        ensure(TOLERANCE < abs(target - nb["height_mm"]) <= 20 + TOLERANCE,
               "Hedef başlangıca 0,01 mm'den uzak ve en çok 20 mm mesafede olmalı.")
        db.execute("INSERT OR IGNORE INTO iris_plans VALUES(?,?,?,?,?)",
                   (ident, base, target, json.dumps(values), time.time()))
        run = _plan(s, db, ident)
        ensure((run["target"], run["deltas"], run["base"]) == (target, values, base),
               "Bu deney kimliği zaten kullanıldı.")
        return run


def _step(s, req):
    ident, index = _id(req), req.get("index")
    with s.sql() as db:
        plan = _plan(s, db, ident)
        ensure(type(index) is int and 0 <= index <= plan["done"], "Deney sırası hatalı.")
        if index < plan["done"]:
            return plan
        ensure(plan["status"] == "paused", "Deney sona erdi.")
    # Each offset is measured against the SAME immutable base. Concurrent
    # clients and requests lost in transit use the same operation key.
    s.commit(dict(action="move", base=plan["base"], gid="lens",
                  delta=plan["deltas"][index], op=f"iris.{ident}.{index}"),
             experiment=ident)
    with s.sql() as db:
        return _plan(s, db, ident)


def _blind_mesh(s, db, v):
    folder = s.checked(db, v, True)
    mesh = folder / "mesh.bin"
    ensure(mesh.stat().st_size <= MAX_BYTES, "Önizleme için çok büyük bir İris sürümü.")
    parts = [dict(start=p["start"], tris=p["tris"], groups=p["groups"], lens=p["id"] == "lens")
             for p in parse(folder / "scene.json")["parts"]]
    return dict(parts=parts, data=base64.b64encode(mesh.read_bytes()).decode("ascii"))


def _blind(s, req):
    a, b = req.get("first"), req.get("second")
    ensure(type(a) is int and type(b) is int and a != b, "İki farklı sürüm seçin.")
    if secrets.randbelow(2):
        a, b = b, a
    with s.sql(True) as db:
        left, right = _blind_mesh(s, db, a), _blind_mesh(s, db, b)
        ensure(left != right, "İki sürümün görünüm verileri aynı. Başka bir sürüm seçin.")
        ident = uid()
        db.execute("INSERT INTO iris_comparisons (id,a,b,created) VALUES(?,?,?,?)",
                   (ident, a, b, time.time()))
    return dict(id=ident, A=left, B=right)


def _result(row):
    winner = {"A": row["a"], "B": row["b"], "tie": None}[row["choice"]]
    return dict(A=row["a"], B=row["b"], choice=row["choice"], preferred=winner,
                reason=row["reason"], area=row["area"], voted=row["voted"])


def _ready(s, req):
    # The UI asks for a ticket only after both WebGL previews have rendered.
    ident = _id(req)
    with s.sql(True) as db:
        db.execute("""UPDATE iris_comparisons SET ticket=COALESCE(ticket, ?)
                      WHERE id=? AND choice IS NULL""", (uid(), ident))
        row = db.execute("SELECT ticket FROM iris_comparisons WHERE id=? AND choice IS NULL",
                         (ident,)).fetchone()
        ensure(row, "Karşılaştırma açık değil.")
        return dict(ticket=row["ticket"])


def _vote(s, req):
    ident, choice = _id(req), req.get("choice")
    ensure(choice in ("A", "B", "tie"), "A, B veya kararsız seçin.")
    reason, area = req.get("reason", ""), req.get("area", "")
    for value, n in ((reason, 500), (area, 80)):
        ensure(isinstance(value, str) and len(value) <= n and "\0" not in value,
               "Tercih notu geçersiz.")
    reason, area = reason.strip(), area.strip()
    with s.sql(True) as db:
        row = db.execute("SELECT * FROM iris_comparisons WHERE id=?", (ident,)).fetchone()
        ensure(row and row["ticket"] and row["ticket"] == req.get("ticket"), "Önizlemeler eksik.")
        if row["choice"] is not None:
            ensure((choice, reason, area) == (row["choice"], row["reason"], row["area"]),
                   "Bu karşılaştırmada oy zaten verildi.")
            return _result(row)
        for version in (row["a"], row["b"]):
            s.checked(db, version, True)
        db.execute("UPDATE iris_comparisons SET choice=?, reason=?, area=?, voted=? WHERE id=?",
                   (choice, reason, area, time.time(), ident))
        result = _result(db.execute("SELECT * FROM iris_comparisons WHERE id=?", (ident,)).fetchone())
    label = "Kararsız" if choice == "tie" else f"V{result['preferred']}"
    try:
        s.memory.add("evidence", "İris · Kör tercih · " + label,
                     f"A = V{row['a']} · B = V{row['b']} · Kişisel tercih {label} · "
                     f"Bölge {area or '—'} · {reason or 'Gerekçe verilmedi.'}",
                     "İris · Kullanıcı · " + ident)
    except (sqlite3.Error, ValueError):
        pass  # The journal above is authoritative.
    return result


def action(s, req):
    _setup(s)
    kind = req["action"]
    if kind == "exp_list":
        with s.sql() as db:
            plans = [dict(row) for row in db.execute(
                "SELECT id,base,target,created FROM iris_plans ORDER BY created DESC")]
            votes = [_result(row) for row in db.execute(
                "SELECT * FROM iris_comparisons WHERE choice IS NOT NULL ORDER BY voted DESC LIMIT 30")]
            return dict(plans=plans, votes=votes)
    if kind == "exp_read":
        with s.sql() as db:
            return _plan(s, db, _id(req))
    handlers = dict(exp_plan=_new_plan, exp_step=_step, exp_blind=_blind, exp_ready=_ready, exp_vote=_vote)
    ensure(kind in handlers, "Deney işlemi geçersiz.")
    return handlers[kind](s, req)
