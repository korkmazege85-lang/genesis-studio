"""All network I/O is mocked. A real API key must never be required."""
from email.message import Message
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit, parse_qs

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import research


class Response(io.BytesIO):
    status = 200

    def __init__(self, request, body):
        super().__init__(body)
        self.headers = Message()
        self.headers["Content-Type"] = request.get_header("Accept")
        self.geturl = request.get_full_url


HITS = json.dumps(dict(items=[
    dict(full_name="demo/mesh", stargazers_count=123, language="C++",
         updated_at="2026-01-01T01:02:03Z", license=dict(spdx_id="MIT"),
         html_url="https://untrusted.invalid/"),
    dict(full_name="a/.."),
    dict(full_name="unsafe://ignore"),
])).encode()


class ResearchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mock = patch.object(research, "build_opener")
        self.opener = mock.start()
        self.addCleanup(mock.stop)
        self.open = self.opener.return_value.open
        self.open.side_effect = lambda req, **kw: Response(req, HITS)

    def query(self, source="github", term="mesh", refresh=False):
        return research.query(self.root, source, term, refresh)

    def test_fixed_get_params_and_validated_links(self):
        term = "C++ #mesh &language=c"
        row = self.query(term=term)
        req = self.open.call_args.args[0]
        url = urlsplit(req.get_full_url())
        self.assertEqual((url.scheme, url.netloc, url.path), ("https", "api.github.com", "/search/repositories"))
        self.assertEqual(parse_qs(url.query), {"q": [term], "per_page": ["8"]})
        self.assertEqual(req.get_method(), "GET")
        self.assertIsNone(req.get_header("Authorization"))
        self.assertIsInstance(self.opener.call_args.args[0], research._NoRedirect)
        self.assertIsNone(self.opener.call_args.args[0].redirect_request(None))
        self.assertEqual(len(row["items"]), 1)
        item = row["items"][0]
        self.assertEqual(item["url"], "https://github.com/demo/mesh")
        self.assertIn("MIT", item["detail"])
        self.assertIn("2026-01-01", item["detail"])
        self.assertEqual(row, self.query(term=term))
        self.open.assert_called_once()

    def test_steam_local_filter_and_bundle_types(self):
        data = dict(top_sellers=dict(items=[
            dict(name="A Test", id=123, type=0),
            dict(name="Pack", id=999, type=1),
            dict(name="Collection", id=22, type=2),
            dict(name="Invalid", id="cmd", type=0),
        ]))
        self.open.side_effect = lambda req, **kw: Response(req, json.dumps(data).encode())
        row = self.query("steam", "test")
        self.assertEqual(row["term"], "test")
        self.assertEqual(len(row["items"]), 1)
        self.assertEqual(row["items"][0]["url"], "https://store.steampowered.com/app/123/")
        self.assertNotIn("test", self.open.call_args.args[0].get_full_url())
        items = self.query("steam", "")["items"]
        self.assertEqual(len(items), 3)
        self.assertIn("/sub/999/", items[1]["url"])
        self.assertIn("/bundle/22/", items[2]["url"])
        self.open.assert_called_once()

    def test_atom_links_and_throttle(self):
        raw = b'''<feed xmlns="http://www.w3.org/2005/Atom">
          <entry><id>http://arxiv.org/abs/2402.12345v3</id><title>  A  B  </title>
            <author><name>Anonymous</name></author><published>2024-02-10T12:00Z</published></entry>
          <entry><id>http://arxiv.org/abs/../test</id><title>Skip</title></entry></feed>'''
        self.open.side_effect = lambda req, **kw: Response(req, raw)
        with patch.object(research, "_next_arxiv", 0), patch.object(research.time, "monotonic", return_value=10):
            row = self.query("arxiv")
            self.assertEqual(len(row["items"]), 1)
            self.assertEqual(row["items"][0]["url"], "https://arxiv.org/abs/2402.12345v3")
            self.assertEqual(row["items"][0]["title"], "A B")
            self.assertIn("2024-02-10", row["items"][0]["detail"])
            self.assertTrue(self.query("arxiv", refresh=True)["stale"])
            self.open.assert_called_once()
        with self.assertRaises(ValueError):
            research._arxiv(b'<!DOCTYPE x><x/>')

    def test_expired_or_refreshed_cache_preserves_fetch_timestamp_on_failure(self):
        original = self.query()
        self.open.side_effect = TimeoutError()
        row = self.query(refresh=True)
        self.assertTrue(row["stale"])
        self.assertTrue(row["warning"])
        self.assertEqual(row["fetched"], original["fetched"])
        self.assertEqual(row["items"], original["items"])
        self.assertEqual(original, self.query())
        with patch.object(research.time, "time", return_value=original["fetched"] + 2000):
            self.assertTrue(self.query()["stale"])
        self.assertEqual(self.open.call_count, 3)

    def test_reject_tampered_cache_and_changed_query(self):
        row = self.query()
        path = next((self.root / "research").glob("*.json"))
        row["items"][0]["url"] = "javascript:bad"
        path.write_text(json.dumps(row), encoding="utf8")
        self.open.side_effect = TimeoutError()
        with self.assertRaises(ValueError):
            self.query()
        with self.assertRaises(ValueError):
            self.query(term="different")

    def test_invalid_request_never_touches_network(self):
        for values in [("other", "x"), ("github", ""), ("arxiv", "  "), ("steam", None),
                       ("github", "A\r\nB"), ("github", "a" * 161), ("github", "x", 1)]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                self.query(*values)
        self.open.assert_not_called()
        self.assertFalse((self.root / "research").exists())

    def test_limits_and_http_errors_are_explicit(self):
        self.open.side_effect = lambda req, **kw: Response(req, b"x" * (research._MAX_BODY + 1))
        with self.assertRaises(ValueError):
            self.query()
        self.open.side_effect = HTTPError("", 429, "private upstream error", None, None)
        with self.assertRaisesRegex(ValueError, "429") as ctx:
            self.query()
        self.assertNotIn("private", str(ctx.exception))
        self.assertFalse(list((self.root / "research").glob("*.json")))


if __name__ == "__main__":
    unittest.main()
