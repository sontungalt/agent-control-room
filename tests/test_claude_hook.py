"""Offline tests for the Claude Code hook: a fake Supabase stands in for the real one."""
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "hooks"))
import agent  # noqa: E402
import _permission_hook as hook  # noqa: E402

STATE = {"status": "pending", "posts": [], "remembered": None}  # remembered=None: column missing


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        STATE["posts"].append(json.loads(self.rfile.read(n)))
        self._send([{"id": 42, "status": "pending"}])

    def do_GET(self):
        if "remember=eq.true" in self.path:
            if STATE["remembered"] is None:
                self._send({"code": "42703", "message": "column approvals.remember does not exist"}, 400)
            else:
                self._send(STATE["remembered"])
            return
        self._send([{"status": STATE["status"]}])


SAMPLE = {
    "session_id": "abc123",
    "cwd": "/Users/sontungle/Projects/lst-kit",
    "hook_event_name": "PermissionRequest",
    "tool_name": "Bash",
    "tool_input": {"command": "rm -rf build", "description": "Remove build directory"},
}


class HookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        os.environ["SUPABASE_URL"] = f"http://127.0.0.1:{cls.server.server_address[1]}"
        os.environ["SUPABASE_ANON_KEY"] = "fake"

    def setUp(self):
        STATE["status"] = "pending"
        STATE["posts"].clear()
        STATE["remembered"] = []

    def run_hook(self, payload, agent_name="claude-code"):
        old_stdin, old_stdout = sys.stdin, sys.stdout
        sys.stdin, sys.stdout = io.StringIO(json.dumps(payload)), io.StringIO()
        try:
            code = hook.run(agent_name)
            return code, sys.stdout.getvalue()
        finally:
            sys.stdin, sys.stdout = old_stdin, old_stdout

    def test_row_contents(self):
        os.environ["ACR_HOOK_TIMEOUT"] = "1"
        self.run_hook(SAMPLE)
        self.assertEqual(len(STATE["posts"]), 1)
        row = STATE["posts"][0]
        self.assertEqual(row["agent"], "claude-code")
        self.assertEqual(row["action"], "Bash")
        self.assertIn("rm -rf build", row["detail"])
        self.assertIn("in lst-kit/", row["detail"])

    def test_approved_prints_allow(self):
        STATE["status"] = "approved"
        code, out = self.run_hook(SAMPLE)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {"hookSpecificOutput": {
            "hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}})

    def test_denied_prints_deny_with_message(self):
        STATE["status"] = "denied"
        _, out = self.run_hook(SAMPLE)
        decision = json.loads(out)["hookSpecificOutput"]["decision"]
        self.assertEqual(decision["behavior"], "deny")
        self.assertTrue(decision["message"])

    def test_timeout_makes_no_decision(self):
        os.environ["ACR_HOOK_TIMEOUT"] = "1"
        code, out = self.run_hook(SAMPLE)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "")

    def test_network_error_makes_no_decision(self):
        old = os.environ["SUPABASE_URL"]
        os.environ["SUPABASE_URL"] = "http://127.0.0.1:9"
        try:
            code, out = self.run_hook(SAMPLE)
        finally:
            os.environ["SUPABASE_URL"] = old
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "")

    def test_bad_stdin_makes_no_decision(self):
        old = sys.stdin
        sys.stdin = io.StringIO("not json")
        try:
            self.assertEqual(hook.run("claude-code"), 0)
        finally:
            sys.stdin = old
        self.assertEqual(STATE["posts"], [])

    def test_pretooluse_skips_read_only(self):
        payload = dict(SAMPLE, hook_event_name="PreToolUse", tool_name="Read", tool_input={"file_path": "/x"})
        _, out = self.run_hook(payload)
        self.assertEqual(out.strip(), "")
        self.assertEqual(STATE["posts"], [])

    def test_always_allow_auto_approves_same_command(self):
        STATE["remembered"] = [{"id": 7, "detail": "rm -rf build\nin lst-kit/"}]
        code, out = self.run_hook(SAMPLE)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["hookSpecificOutput"]["decision"]["behavior"], "allow")
        self.assertEqual(len(STATE["posts"]), 1)
        logged = STATE["posts"][0]
        self.assertEqual(logged["status"], "approved")
        self.assertTrue(logged["auto_allowed"])

    def test_always_allow_does_not_cover_other_commands(self):
        os.environ["ACR_HOOK_TIMEOUT"] = "1"
        STATE["remembered"] = [{"id": 7, "detail": "rm -rf build\nin lst-kit/"}]
        payload = dict(SAMPLE, tool_input={"command": "rm -rf /"})
        _, out = self.run_hook(payload)
        self.assertEqual(out.strip(), "")  # timed out waiting for a human
        self.assertEqual(STATE["posts"][0].get("status", "pending"), "pending")

    def test_missing_remember_column_asks_as_usual(self):
        os.environ["ACR_HOOK_TIMEOUT"] = "1"
        STATE["remembered"] = None
        _, out = self.run_hook(SAMPLE)
        self.assertEqual(out.strip(), "")
        self.assertEqual(len(STATE["posts"]), 1)

    def test_prefix_matching_rules(self):
        m = agent.remembered_match
        self.assertTrue(m("Bash", "npm test -- --watch\nin a/", "npm test\nin a/"))
        self.assertFalse(m("Bash", "npm testify\nin a/", "npm test\nin a/"))
        self.assertFalse(m("Bash", "npm test\nin b/", "npm test\nin a/"))
        self.assertFalse(m("Edit", "/a/b.py.bak\nin a/", "/a/b.py\nin a/"))

    def test_edit_detail_is_file_path(self):
        self.assertEqual(hook.summarize("Edit", {"file_path": "/a/b.py", "old_string": "x"}), "/a/b.py")


if __name__ == "__main__":
    unittest.main()
