"""User-triggered public metadata reads. No credentials, redirects, code or background jobs.

API references:
https://docs.github.com/en/rest/search/search#search-repositories
https://info.arxiv.org/help/api/user-manual.html
https://store.steampowered.com/api/featuredcategories?cc=tr&l=turkish
"""
from datetime import date
from hashlib import sha256
from http.client import HTTPException
from pathlib import Path
import json
import os
import re
import tempfile
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree


_TTL = 1800
_MAX_BODY = 1024 * 1024
_BASES = {
    "github": "https://api.github.com/search/repositories",
    "steam": "https://store.steampowered.com/api/featuredcategories",
    "arxiv": "https://export.arxiv.org/api/query",
}
_ARXIV_ID = r"(?:[0-9]{4}\.[0-9]{4,5}|[a-zA-Z][a-zA-Z.-]{0,25}/[0-9]{7})(?:v[0-9]+)?"
_REPO = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}"
_ALLOWED = {
    "github": re.compile(r"https://github\.com/" + _REPO),
    "steam": re.compile(r"https://store\.steampowered\.com/(?:app|sub|bundle)/[1-9][0-9]{0,9}/"),
    "arxiv": re.compile(r"https://arxiv\.org/abs/" + _ARXIV_ID),
}
_LOCKS = {key: threading.Lock() for key in _BASES}
_next_arxiv = 0.0


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class _IntervalError(ValueError):
    pass


def _fetch(source, term):
    global _next_arxiv
    if source == "github":
        params = dict(q=term, per_page=8)
    elif source == "steam":
        params = dict(cc="tr", l="turkish")  # Optional title filter is purely local.
    else:
        now = time.monotonic()
        if now < _next_arxiv:
            raise _IntervalError("arXiv sorguları arasında en az üç saniye bekleyin.")
        _next_arxiv = now + 3.1
        params = dict(search_query="all:" + term, start=0, max_results=8)
    url = _BASES[source] + "?" + urlencode(params)
    accept = "application/atom+xml" if source == "arxiv" else "application/json"
    req = Request(url, method="GET", headers={
        "Accept": accept, "Accept-Encoding": "identity", "User-Agent": "GENESIS-Research/0.2"
    })
    deadline = time.monotonic() + 8
    with build_opener(_NoRedirect()).open(req, timeout=5) as res:
        if (res.status != 200 or res.geturl() != url or res.headers.get_content_type() != accept
                or res.headers.get("Content-Encoding", "identity").lower() != "identity"
                or int(res.headers.get("Content-Length", "0")) > _MAX_BODY):
            raise ValueError("Beklenmeyen kaynak yanıtı.")
        body = bytearray()
        while len(body) <= _MAX_BODY:
            if time.monotonic() > deadline:
                raise TimeoutError()
            data = res.read1(min(65536, _MAX_BODY + 1 - len(body)))
            if not data:
                return bytes(body)
            body.extend(data)
        raise ValueError("Yanıt tek sorgu sınırını aştı.")


def _text(value, size=180):
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())
    return "".join(c for c in value if c.isprintable())[:size].strip()


def _date(value):
    try:
        return date.fromisoformat(_text(value, 10)).isoformat()
    except ValueError:
        return ""


def _github(raw):
    data = json.loads(raw)
    items = []
    for repo in data["items"][:8]:
        name = repo["full_name"]
        if not re.fullmatch(_REPO, name):
            continue
        stars = repo.get("stargazers_count")
        license_id = _text((repo.get("license") or {}).get("spdx_id"), 40)
        desc = [
            f"★ {stars}" if type(stars) is int and stars >= 0 else "",
            _text(repo.get("language"), 40),
            license_id if license_id not in ("", "NOASSERTION") else "Lisans belirsiz",
            _date(repo.get("updated_at")),
        ]
        items.append(dict(title=name, url="https://github.com/" + name, detail=" · ".join(filter(None, desc))))
    if data["items"] and not items:
        raise ValueError("Depo bilgileri okunamadı.")
    return items, "GitHub kısmi sonuç döndürdü." if data.get("incomplete_results") else ""


def _steam(raw):
    data = json.loads(raw)["top_sellers"]["items"]
    items = []
    for app in data[:10]:
        name = _text(app["name"])
        key = app["id"]
        kind = app["type"]
        if not name or type(key) is not int or not 0 < key < 10**10 or type(kind) is not int or kind not in (0, 1, 2):
            continue
        section, label = (("app", "Uygulama"), ("sub", "Paket"), ("bundle", "Koleksiyon"))[kind]
        items.append(dict(title=name, url=f"https://store.steampowered.com/{section}/{key}/",
                          detail=f"Steam TR · Öne çıkan çok satanlar · {label}"))
    if not items:
        raise ValueError("Steam listesi alınamadı.")
    return items, ""


def _arxiv(raw):
    text = raw.decode("utf-8-sig")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        raise ValueError("Desteklenmeyen XML belgesi.")
    feed = ElementTree.fromstring(text)
    if feed.tag != "{http://www.w3.org/2005/Atom}feed":
        raise ValueError("Geçersiz arXiv yanıtı.")
    items = []
    entries = feed.findall("{*}entry")
    for entry in entries[:8]:
        link = (entry.findtext("{*}id") or "").strip()
        ref = re.fullmatch(r"https?://arxiv\.org/abs/(" + _ARXIV_ID + ")", link)
        title = _text(entry.findtext("{*}title"))
        if not ref or not title:
            continue
        by = _text(entry.findtext("{*}author/{*}name"), 64)
        detail = " · ".join(filter(None, ("arXiv", _date(entry.findtext("{*}published")), by)))
        items.append(dict(title=title, url="https://arxiv.org/abs/" + ref[1], detail=detail))
    if entries and not items:
        raise ValueError("arXiv arama sonuçlarını doğrulayamadı.")
    return items, ""


def _load(path, source, term):
    try:
        if path.is_symlink() or path.stat().st_size > 32768:
            return None
        row = json.loads(path.read_text("utf8"))
        if (row["source"] != source or row["term"] != term or type(row["fetched"]) is not int
                or not 0 < row["fetched"] <= time.time() or type(row["items"]) is not list
                or len(row["items"]) > 10 or not isinstance(row["warning"], str)):
            return None
        items = []
        for item in row["items"]:
            if not _ALLOWED[source].fullmatch(item["url"]) or not _text(item["title"]):
                return None
            items.append(dict(title=_text(item["title"]), url=item["url"], detail=_text(item["detail"])))
        return dict(source=source, term=term, fetched=row["fetched"], stale=False,
                    items=items, warning=_text(row["warning"]))
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return None


def _store(path, row):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf8", dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            json.dump(row, f, ensure_ascii=False)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def _lookup(path, source, term, refresh):
    saved = _load(path, source, term)
    if saved and not refresh and time.time() - saved["fetched"] < _TTL:
        return saved
    try:
        payload = _fetch(source, term)
        items, warning = {"github": _github, "steam": _steam, "arxiv": _arxiv}[source](payload)
    except HTTPError as err:
        err.close()
        warning = f"Kaynak HTTP {err.code} döndürdü."
        if err.code == 429 or source == "github" and err.code == 403:
            warning += " Bir süre sonra yeniden deneyin."
    except _IntervalError as err:
        warning = str(err)
    except (HTTPException, OSError):
        warning = "Kaynağa ulaşılamadı."
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ElementTree.ParseError):
        warning = "Kaynak yanıtı doğrulanamadı. Birkaç saniye sonra tekrar deneyin."
    else:
        row = dict(source=source, term=term, fetched=int(time.time()), stale=False, items=items, warning=warning)
        try:
            _store(path, row)
        except OSError:
            row["warning"] = (warning + " Yerel önbellek yazılamadı.").strip()
        return row
    if saved:
        return dict(saved, stale=True, warning=(warning + " Önceki sonuçlar gösteriliyor. " + saved["warning"]).strip())
    raise ValueError(warning)


def query(root: Path, source: str, term: str, refresh: bool = False) -> dict:
    """Fetch on explicit request. Steam searches only within the cached featured list."""
    if type(source) is not str or source not in _BASES or type(term) is not str or type(refresh) is not bool:
        raise ValueError("Geçersiz araştırma isteği.")
    if len(term) > 160 or any(not c.isprintable() for c in term):
        raise ValueError("En fazla 160 yazdırılabilir karakter girin.")
    term = " ".join(unicodedata.normalize("NFC", term).split())
    if source != "steam" and not term:
        raise ValueError("Bir arama terimi girin.")
    remote = "" if source == "steam" else term
    key = sha256((source + "\0" + remote).encode("utf8")).hexdigest()
    folder = Path(root).resolve() / "research"
    if folder.resolve() != folder:
        raise ValueError("Araştırma önbelleği bağlantı olamaz.")
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / (source + "-" + key + ".json")
    lock = _LOCKS[source]
    if not lock.acquire(timeout=8):
        raise ValueError("Önceki sorgu hâlâ sürüyor.")
    try:
        row = _lookup(path, source, remote, refresh)
    finally:
        lock.release()
    if source == "steam" and term:
        items = [i for i in row["items"] if term.casefold() in i["title"].casefold()]
        row = dict(row, items=items, term=term)
    return row
