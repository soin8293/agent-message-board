import hashlib
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import argparse
import contextlib
import io
import os
from types import SimpleNamespace

from scripts.viewer import Board, BoardReader, ViewerServer, ViewerHandler, timestamp, parser, label_pair, main


def digest_tree(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ar-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.board = Board(self.root)
        self.board.init()

    def test_empty_board_is_not_initialized_or_modified(self):
        before = digest_tree(self.root)
        data = BoardReader(self.root).load()
        self.assertEqual(data["messages"], [])
        self.assertTrue(data["read_only"])
        self.assertEqual(before, digest_tree(self.root))

    def test_full_overflow_and_read_only(self):
        body = "<script>alert('not executable')</script>\n" + "Full overflow evidence. " * 150
        post = self.board.post("LA", body, channel="REVIEW")
        before = digest_tree(self.root)
        data = BoardReader(self.root).load()
        msg = data["messages"][0]
        self.assertTrue(msg["overflow"])
        self.assertEqual(msg["text"], body)
        self.assertEqual(msg["entry"], post["entry"])
        self.assertEqual(data["errors"], [])
        self.assertEqual(before, digest_tree(self.root))

    def test_room_dms_and_reply_linkage(self):
        first = self.board.post("LA", "Position", channel="REVIEW")
        self.board.post("LB", "Position", channel="REVIEW")
        reply = self.board.post("LB", "I disagree.", to="LA", reply=first["id"])
        self.board.post("P", "Older bio", channel="PLAN")
        unassigned = self.board.post("X", "Unmatched direct", to="LA")
        data = BoardReader(self.root, group_dms=True).load()
        rows = {r["id"]: r for r in data["messages"]}
        self.assertEqual(rows[reply["id"]]["rooms"], ["ALL", "DIRECT", "channel:REVIEW"])
        self.assertEqual(rows[reply["id"]]["scope"], "inbox")
        self.assertIsNone(rows[reply["id"]]["channel"])
        self.assertEqual(rows[reply["id"]]["reply"], first["id"])
        self.assertEqual(rows[unassigned["id"]]["rooms"], ["ALL", "DIRECT"])
        self.assertEqual([r["id"] for r in data["messages"]], sorted(rows))

    def test_no_thousand_message_truncation(self):
        for _ in range(1001):
            self.board.post("A", "item", channel="ROOM")
        self.assertEqual(len(BoardReader(self.root).load()["messages"]), 1001)

    def test_missing_overflow_reports_preview_not_silent_success(self):
        post = self.board.post("A", "long text " * 200, channel="ROOM")
        # Mutation is isolated to this temporary fixture, never the actual board.
        (self.root / post["entry"] / "payload.txt").unlink()
        data = BoardReader(self.root).load()
        self.assertEqual(len(data["errors"]), 1)
        self.assertIsNotNone(data["messages"][0]["read_error"])

    def test_timestamp(self):
        self.assertEqual(timestamp("00000000000f4240-000000000000000000000000"), "1970-01-01T00:00:01+00:00")
        self.assertIsNone(timestamp("bad-id"))

    def test_grouping_off_by_default_and_reserved_topic_names(self):
        for topic in ("ALL", "BOARD", "DIRECT"):
            self.board.post("A", "one", channel=topic)
            self.board.post("B", "two", channel=topic)
        direct = self.board.post("A", "private route, not a private ACL", to="B")
        data = BoardReader(self.root).load()
        rooms = [room["id"] for room in data["rooms"]]
        self.assertEqual(len(rooms), len(set(rooms)))
        self.assertIn("channel:ALL", rooms)
        self.assertEqual(next(m for m in data["messages"] if m["id"] == direct["id"])["rooms"], ["ALL", "DIRECT"])

    def test_labels_and_unicode_are_display_only(self):
        self.board.post("WRITER", "café 日本語 <img onerror=alert(1)>", channel="REVIEW")
        before = digest_tree(self.root)
        data = BoardReader(self.root, title="Custom <title>", agent_labels={"WRITER": "Researcher"}, room_labels={"REVIEW": "Peer review"}).load()
        self.assertEqual(data["board_name"], "Custom <title>")
        self.assertEqual(data["agents"][0]["label"], "Researcher")
        self.assertEqual(data["rooms"][-1]["label"], "Peer review")
        self.assertIn("日本語", data["messages"][0]["text"])
        self.assertEqual(before, digest_tree(self.root))

    def test_shared_replies_stay_in_topic(self):
        first = self.board.post("A", "Question", channel="REVIEW")
        reply = self.board.reply("B", first["entry"], "Answer")
        row = next(m for m in BoardReader(self.root).load()["messages"] if m["id"] == reply["id"])
        self.assertEqual(row["scope"], "channel")
        self.assertEqual(row["rooms"], ["ALL", "channel:REVIEW"])

    def test_message_window_is_explicit_and_keeps_newest(self):
        posts = [self.board.post("A", "note") for _ in range(4)]
        data = BoardReader(self.root, max_messages=2).load()
        self.assertEqual([m["id"] for m in data["messages"]], [m["id"] for m in posts[-2:]])
        self.assertEqual(data["coverage"]["total"], 4)
        self.assertTrue(data["coverage"]["limited"])
        self.assertIn("Older messages are not searched", data["coverage"]["notice"])

    def test_byte_budget_never_truncates_an_included_body(self):
        for _ in range(2):
            self.board.post("A", "x" * (700 * 1024))
        data = BoardReader(self.root, max_text_mib=1).load()
        self.assertEqual(len(data["messages"]), 1)
        self.assertEqual(len(data["messages"][0]["text"]), 700 * 1024)
        self.assertTrue(data["coverage"]["limited"])

    def test_missing_root_is_not_created(self):
        missing = self.root / "not-created"
        with self.assertRaises(FileNotFoundError):
            BoardReader(missing).load()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main(["--root", str(missing)])
        self.assertEqual(caught.exception.code, 2)
        self.assertFalse(missing.exists())

    def test_cli_defaults_labels_and_invalid_values(self):
        with patch.dict(os.environ, {"AGENT_BOARD": str(self.root)}):
            args = parser().parse_args([])
            self.assertEqual(args.root, self.root)
            self.assertFalse(args.group_dms)
        self.assertEqual(label_pair("writer=Author"), ("WRITER", "Author"))
        for value in ("bad label=Title", "WRITER=", "WRITER"):
            with self.assertRaises(argparse.ArgumentTypeError):
                label_pair(value)


class HTTPTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ar-")
        self.addCleanup(self.temp.cleanup)
        self.board = Board(self.temp.name)
        self.board.init()
        self.board.post("A", "Fixture message", channel="ROOM")
        self.before = digest_tree(Path(self.temp.name))
        self.server = ViewerServer(0, BoardReader(self.temp.name))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.assertEqual(self.before, digest_tree(Path(self.temp.name)))

    def request(self, path="/api/state", method="GET", headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_read_response_and_security_headers(self):
        status, headers, body = self.request()
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body)["read_only"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_host_origin_and_cross_site_rejected(self):
        for headers in ({"Host": "attacker.invalid"}, {"Origin": "https://attacker.invalid"},
                        {"Sec-Fetch-Site": "cross-site"}, {"Origin": "null"}):
            self.assertEqual(self.request(headers=headers)[0], 403)

    def test_same_origin_allowed(self):
        origin = f"http://127.0.0.1:{self.server.server_port}"
        self.assertEqual(self.request(headers={"Origin": origin})[0], 200)

    def test_default_http_port_canonical_host(self):
        for host, origin in (("127.0.0.1", "http://127.0.0.1"), ("localhost:80", "http://localhost")):
            request = SimpleNamespace(server=SimpleNamespace(server_port=80), headers={"Host": host, "Origin": origin})
            self.assertTrue(ViewerHandler.allowed(request))
        request = SimpleNamespace(server=SimpleNamespace(server_port=8787), headers={"Host": "127.0.0.1"})
        self.assertFalse(ViewerHandler.allowed(request))

    def test_write_methods_rejected(self):
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            self.assertEqual(self.request(method=method)[0], 405)

    def test_arbitrary_files_not_served(self):
        for path in ("/server.py", "/../../AGENTS.md", "/%2e%2e/AGENTS.md", "/.agent-board/", "/unrelated/private.sqlite"):
            self.assertEqual(self.request(path)[0], 404)

    def test_static_assets_and_text_only_renderer(self):
        for path in ("/", "/app.js", "/style.css"):
            self.assertEqual(self.request(path)[0], 200)
        js = self.request("/app.js")[2].decode()
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("insertAdjacentHTML", js)
        self.assertIn("textContent", js)
        self.assertNotIn("eval(", js)


if __name__ == "__main__":
    unittest.main()
