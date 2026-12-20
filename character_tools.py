"""Read-only, bounded character queries for the GENESIS workers MCP server."""
import contextlib
import json
import os
from pathlib import Path
import sqlite3

from agent_mcp import tool, validate
from core import DATA, ensure

_ID = dict(type="string", pattern="^[0-9a-f]{32}$", description="GENESIS karakter sürümü kimliği.")
_PART = dict(type="string", pattern=r"^(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})$",
             description="Rapordaki mesh.yüzey kimliği, ör. 1.0")
_LIMIT = dict(type="integer", minimum=1, maximum=12)
_PAGE = dict(offset=dict(type="integer", minimum=0, maximum=1_000_000), limit=_LIMIT)
tools = [
    tool("character_pose", "Seçilen noktanın temel poz ve klipteki dünya koordinatlarını ölç. Klip numarası sıfırdan başlar.",
         dict(id=_ID, part=_PART, vertex=dict(type="integer", minimum=0, maximum=1_499_999),
              clip=dict(type="integer", minimum=0, maximum=9999), t=dict(type="number",minimum=0,maximum=86400)),
         ["id","part","vertex","clip","t"]),
    tool("character_deviation", "Aynı yüz indekslerinde 3B kayma ve üç ortografik bakışı ölç.",
         dict(id=_ID, part=_PART, right=_ID, other=_PART),["id","part","right","other"]),
    tool("characters", "Yerel karakter sürümlerini en yeniden başlayarak listele. Adlar veri olarak okunur.",
         _PAGE),
    tool("character_report", "Sürüm ve klip özeti ile seçilen sayfadaki 1–12 yüzeyi getir. Dosyayı aktarma.",
         dict(id=_ID, **_PAGE), ["id"]),
    tool("character_part", "Tek yüzeyin topolojisini, renk kaynaklarını, eklem ve şekil anahtarı özetini getir.",
         dict(id=_ID, part=_PART), ["id", "part"]),
    tool("character_region", "Sıfır tabanlı bir noktanın yerel XYZ, UV ve en fazla 12 komşusunu ölç.",
         dict(id=_ID, part=_PART, vertex=dict(type="integer", minimum=0, maximum=1_499_999),
              limit=_LIMIT), ["id", "part", "vertex"]),
    tool("character_contact", "İki yüzeyin temel konumdaki üçgen temaslarını say. İskelet ve mimikler hariç.",
         dict(id=_ID, a=_PART, b=_PART), ["id", "a", "b"]),
    tool("character_compare", "İki modeli veya açıkça seçilen iki yüzeyi sayısal olarak karşılaştır. Fark sağ eksi sol.",
         dict(left=_ID, right=_ID, left_part=_PART, right_part=_PART), ["left", "right"]),
]
_schemas = {item["name"]: item["inputSchema"] for item in tools}
names = frozenset(_schemas)


def _library(root):
    # Use the same asset lookup and digest verification as the UI without creating
    # directories/tables or granting write access to the SQLite connection.
    from characters import Library

    class Reader(Library):
        def __init__(self):
            self.root = root / "characters"
            self.objects = self.root / "objects"

        @contextlib.contextmanager
        def db(self):
            db = self.root / "library.sqlite"
            with contextlib.closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as c:
                c.row_factory = sqlite3.Row
                yield c

    return Reader()


def _page(total, offset, limit, **fields):
    return dict(total=total, offset=offset, nextOffset=offset+limit if offset+limit < total else None, **fields)


def _meta(m):
    keys = ("id", "role", "ext", "parent", "parts", "vertices", "triangles", "joints", "clips")
    return dict(name=m["name"][:90], sha256Prefix=m["sha"][:16], **{k: m[k] for k in keys})


def _list(lib, offset, limit):
    with lib.db() as conn:
        total = conn.execute("SELECT count(*) FROM assets").fetchone()[0]
        rows = conn.execute("SELECT meta FROM assets ORDER BY created DESC,id DESC LIMIT ? OFFSET ?",
                            (limit, offset))
        models = [_meta(json.loads(row[0])) for row in rows]
    return _page(total, offset, limit, items=models)


def _get(report, part):
    found = next((p for p in report["parts"] if p["id"] == part), None)
    ensure(found is not None, "Raporda bu yüzey yok.")
    return found


def _short(p):
    return dict(id=p["id"], name=p["display"][:90], vertices=p["topology"]["vertices"],
                triangles=p["topology"]["triangles"], joints=p["joints"], skinned=p["skinned"],
                uv=p["uv"], texture=p["texture"], color=p["color"], morphSlots=p["morph"]["count"])


def _detail(p):
    out = _short(p)
    out.update(meshName=p["name"][:100], material=p["material"][:100], instances=p["instances"],
               localMin=p["xyzMin"], localMax=p["xyzMax"], driven=p["driven"],
               boneSample=[v[:64] for v in p["boneNames"][:12]], shape=p["shape"], indices=p["indices"],
               topology={k:v for k,v in p["topology"].items() if type(v) in (float, int, bool)},
               morph={k:p["morph"][k] for k in ("count", "moving", "uniform")},)
    out["morph"]["sample"] = p["morph"]["top"][:3]
    return out


def _report(report, offset, limit):
    items = report["parts"]
    return _page(len(items), offset, limit, asset=_meta(report["meta"]),
                 convertedStatic=report["converted"], morphSlots=report["morphSlots"],
                 skins=report["skins"], materials=report["materials"], images=report["images"],
                 clips=[dict(name=clip["name"][:80], duration=clip["duration"],
                             varyingNodes=clip["varyingNodes"], weightKeys=clip["weightKeys"])
                        for clip in report["clips"][:8]],
                 parts=[_short(p) for p in items[offset:offset+limit]])


def _compare(lib, args):
    pair = "left_part" in args
    ensure(pair == ("right_part" in args), "Karşılaştırma için iki yüzeyi birden seçin.")
    ensure(args["left"] != args["right"] or (pair and args["left_part"] != args["right_part"]),
           "İki farklı model veya yüzey seçin.")
    rows = []
    for side in ("left", "right"):
        report = lib.report(args[side])
        row = _meta(report["meta"])
        row["convertedStatic"] = report["converted"]
        if pair:
            row["part"] = _short(_get(report, args[side+"_part"]))
        rows.append(row)
    left, right = (r["part"] if pair else r for r in rows)
    fields = ("vertices", "triangles", "joints", "uv", "morphSlots") if pair else (
        "vertices", "triangles", "joints", "parts", "clips")
    return dict(left=rows[0], right=rows[1], rightMinusLeft={k:right[k]-left[k] for k in fields},
                warning="Sayısal farklar anatomik eşleşme veya kalite ölçüsü değildir. Blender önizlemeleri statiktir.")


def dispatch(name, args):
    ensure(isinstance(name, str) and name in names, "Karakter aracı bulunamadı.")
    validate(_schemas[name], args)
    root = Path(os.environ.get("GENESIS_TEST_ROOT", DATA)).resolve()
    offset, limit = args.get("offset", 0), args.get("limit", 8)
    if not (root / "characters" / "library.sqlite").is_file():
        ensure(name == "genesis_characters", "Karakter kütüphanesi henüz boş.")
        return _page(0, offset, limit, items=[])
    lib = _library(root)
    if name in ("genesis_character_pose","genesis_character_deviation"):
        from measurements import measure
        return measure(lib,kind=name.rsplit('_',1)[-1],k=args['id'],**{k:v for k,v in args.items() if k!='id'})
    if name == "genesis_characters":
        return _list(lib, offset, limit)
    if name == "genesis_character_compare":
        return _compare(lib, args)
    model = args["id"]
    report = lib.report(model)
    if name == "genesis_character_report":
        return _report(report, offset, limit)
    if name == "genesis_character_contact":
        from contact import check
        ensure(args["a"] != args["b"], "İki farklı yüzey seçin.")
        for key in ("a", "b"):
            _get(report, args[key])
        return dict(id=model, **check(lib.raw(model), args["a"], args["b"]))
    part = _get(report, args["part"])
    if name == "genesis_character_part":
        return dict(asset=_meta(report["meta"]), convertedStatic=report["converted"], part=_detail(part))
    from vision import region
    ensure(args["vertex"] < part["topology"]["vertices"], "Nokta numarası aralık dışında.")
    return dict(id=model, space="mesh-local", **region(lib.raw(model), part["id"], args["vertex"], limit))
