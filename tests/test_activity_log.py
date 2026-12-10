"""Offline tests for the log-only PreToolUse activity hook."""
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "hooks"))
import activity_log  # noqa: E402

STATE = {"posts": [], "has_column": True}


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        row = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        if "logged_only" in row and not STATE["has_column"]:
            body = json.dumps({"code": "PGRST204", "message": "Could not find the 'logged_only' column"}).encode()
            self.send_response(400)
        else:
            STATE["posts"].append(row)
            body = b""
            self.send_response(201)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


SAMPLE = {
    "cwd": "/Users/sontungle/Projects/lst-kit",
    "hook_event_name": "PreToolUse",
    "tool_name": "Bash",
    "tool_input": {"command": "echo hook test"},
}


class ActivityLogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{cls.server.server_address[1]}"
        os.environ["SUPABASE_ANON_KEY"] = "fake"

    def setUp(self):
        STATE["posts"].clear()
        STATE["has_column"] = True

    def run_hook(self, raw, name="codex"):
        old_in, old_out = sys.stdin, sys.stdout
        sys.stdin, sys.stdout = io.StringIO(raw), io.StringIO()
        try:
            code = activity_log.main(["activity_log.py", name])
            return code, sys.stdout.getvalue()
        finally:
            sys.stdin, sys.stdout = old_in, old_out

    def test_logs_decided_row_with_flag(self):
        code, out = self.run_hook(json.dumps(SAMPLE))
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(len(STATE["posts"]), 1)
        row = STATE["posts"][0]
        self.assertEqual(row["agent"], "codex")
        self.assertEqual(row["action"], "Bash")
        self.assertEqual(row["status"], "approved")  # never pending, so never a card
        self.assertTrue(row["logged_only"])
        self.assertEqual(row["detail"], "echo hook test\nin lst-kit/")

    def test_missing_column_falls_back(self):
        STATE["has_column"] = False
        code, out = self.run_hook(json.dumps(SAMPLE), "claude-code")
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(len(STATE["posts"]), 1)
        self.assertNotIn("logged_only", STATE["posts"][0])

    def test_bad_stdin_and_unreachable_supabase_are_silent(self):
        self.assertEqual(self.run_hook("not json"), (0, ""))
        old = os.environ["SUPABASE_URL"]
        os.environ["SUPABASE_URL"] = "http://127.0.0.1:9"
        try:
            self.assertEqual(self.run_hook(json.dumps(SAMPLE)), (0, ""))
        finally:
            os.environ["SUPABASE_URL"] = old


if __name__ == "__main__":
    unittest.main()
