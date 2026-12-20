"""Optional, local MCP stdio adapter for one existing GENESIS Studio."""
import argparse
import json
import os
import re
import sys
from core import Studio, DATA


VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
VERSION = dict(type="integer", minimum=1, maximum=2**53 - 1)
OP = dict(type="string", pattern=r"^[A-Za-z0-9_.:-]{1,128}$",
          description="Her yeni işlem için benzersiz kimlik. Tekrarda aynı kimliği kullan.")
PART = dict(type="string", pattern=r"^[A-Za-z0-9_-]{1,64}$")
WRITE = dict(base=VERSION, op=OP)


def tool(name, description, fields, required=()):
    return dict(name="genesis_" + name, description=description,
                inputSchema=dict(type="object", properties=fields,
                                 additionalProperties=False, required=list(required)),
                annotations=dict(readOnlyHint="op" not in required,
                                 destructiveHint=False, openWorldHint=False))


READ_TOOLS = [
    tool("summary", "Sürüm, komşuluk, dosya bütünlüğü ve ölçüm özeti. Varsayılan ana sürüm.",
         dict(version=VERSION)),
    tool("parts", "Parça kimlikleri, dünya konumu ve sınırları (mm). En fazla 24 parça.",
         dict(version=VERSION, offset=dict(type="integer", minimum=0, maximum=100000))),
    tool("search", "Kaynaklı plan, not ve deney alıntıları. decisions_only yalnız açık kararları getirir.",
         dict(query=dict(type="string", maxLength=500), decisions_only=dict(type="boolean")), ["query"]),
]
WRITE_TOOLS = [
    tool("move", "Yeni bir sürümde parçayı dünya Z ekseninde kaydır. delta_mm işaretli, mutlak 0,001–20 mm.",
         dict(**WRITE, gid=PART, delta_mm=dict(type="number", minimum=-20, maximum=20)),
         ["base", "op", "gid", "delta_mm"]),
    tool("restore", "target sürümünü base üzerinden yeni sürüm olarak geri yükle. Geçmiş korunur.",
         dict(**WRITE, target=VERSION), ["base", "op", "target"]),
]


def validate(schema, args):
    fields = schema["properties"]
    if (not isinstance(args, dict) or args.keys() - fields.keys()
            or not args.keys() >= set(schema["required"])):
        raise ValueError("Eksik veya beklenmeyen alan.")
    for key, value in args.items():
        f = fields[key]
        valid = {"string": (str,), "number": (int, float), "integer": (int,), "boolean": (bool,)}
        if (type(value) not in valid[f["type"]]
                or ("minimum" in f and not f["minimum"] <= value <= f["maximum"])
                or ("maxLength" in f and len(value) > f["maxLength"])
                or ("pattern" in f and not re.fullmatch(f["pattern"], value))):
            raise ValueError(f"Geçersiz alan: {key}")


def run_tool(studio, name, args):
    v = args.get("version")
    if name == "genesis_search":
        find = studio.memory.decisions if args.get("decisions_only") else studio.memory.search
        hits = find(args["query"])[:6]
        return {"hits": [dict(h, text=h["text"][:420], truncated=len(h["text"]) > 420) for h in hits]}
    if name == "genesis_parts":
        state = studio.state(v)
        parts = state["scene"]["parts"]
        offset = args.get("offset", 0)
        return dict(version=state["v"], unit="mm", total=len(parts),
                    parts=[dict(gid=p["id"], label=p["label"][:80], vertices=p["n"],
                                origin=p["origin"], min=p["min"], max=p["max"])
                           for p in parts[offset:offset + 24]])
    result = {}
    if name in ("genesis_move", "genesis_restore"):
        request = dict(base=args["base"], op=args["op"])
        if name == "genesis_move":
            request.update(action="move", gid=args["gid"], delta=args["delta_mm"])
        else:
            request.update(action="restore", target=args["target"])
        result = studio.commit(request)
        v = result["version"]
    summary = studio.summary(v)
    check = studio.integrity(summary["version"])
    if not check["passed"] or check["sqlite"] != "ok" or check["sha"] != summary["sha"]:
        raise ValueError("Sürüm bütünlüğü doğrulanamadı.")
    summary["revision"]["note"] = summary["revision"]["note"][:160]
    return dict(**summary, integrity=True, operation=result)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def serve(studio, write):
    serve_tools("genesis-studio", READ_TOOLS + (WRITE_TOOLS if write else []),
                lambda name,args: run_tool(studio,name,args))


def serve_tools(server_name, definitions, dispatch, validator=validate):
    tools = {t["name"]: t for t in definitions}
    initialized = ready = False
    for line in sys.stdin.buffer:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line.decode("utf-8"))
            if (not isinstance(req, dict) or req.get("jsonrpc") != "2.0"
                    or not isinstance(req.get("method"), str)):
                reply["error"] = dict(code=-32600, message="Invalid request")
            elif "id" not in req:
                if req["method"] == "notifications/initialized" and initialized:
                    ready = True
                continue  # A notification cannot invoke a tool.
            else:
                method = req["method"]
                params = req.get("params", {})
                if type(req["id"]) not in (str, int) or not isinstance(params, dict):
                    raise ValueError("Geçersiz kimlik veya parametre.")
                reply["id"] = req["id"]
                if method == "initialize" and not initialized:
                    v = params.get("protocolVersion")
                    reply["result"] = dict(protocolVersion=v if v in VERSIONS else VERSIONS[0],
                                           capabilities=dict(tools=dict(listChanged=False)),
                                           serverInfo=dict(name=server_name, version="0.2.0"))
                    initialized = True
                elif method == "ping":
                    reply["result"] = {}
                elif not ready:
                    reply["error"] = dict(code=-32002, message="Not initialized")
                elif method == "tools/list":
                    reply["result"] = dict(tools=list(tools.values()))
                elif method == "tools/call":
                    name, arguments = params.get("name"), params.get("arguments", {})
                    if not isinstance(name, str) or name not in tools:
                        raise ValueError("Araç bulunamadı veya yetki yok.")
                    validator(tools[name]["inputSchema"], arguments)
                    try:
                        content = encode(dispatch(name, arguments))
                        failed = False
                    except ValueError as e:
                        content, failed = str(e)[:350], True
                    except Exception:
                        content, failed = "İşlem tamamlanamadı. Studio kayıtlarını denetleyin.", True
                    reply["result"] = dict(isError=failed, content=[dict(type="text", text=content)])
                else:
                    reply["error"] = dict(code=-32601, message="Method not found")
        except (UnicodeError, json.JSONDecodeError, RecursionError):
            reply["error"] = dict(code=-32700, message="Parse error")
        except ValueError as exc:
            reply["error"] = dict(code=-32602, message=str(exc)[:160])
        sys.stdout.buffer.write((encode(reply) + "\n").encode("utf-8", "backslashreplace"))
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--write", action="store_true", help="Hareket ve geri yüklemeyi etkinleştir.")
    args = parser.parse_args()
    serve(Studio(os.environ.get("GENESIS_TEST_ROOT", DATA)), args.write)
