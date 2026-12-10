import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class DemoTests(unittest.TestCase):
    def test_staggered_requests_can_be_decided_out_of_order(self):
        posts = []
        scripter_sent = threading.Event()
        artist_decided = threading.Event()
        planner_reads = []

        class Board(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, row):
                if self.headers.get("apikey") != "board-key" or self.headers.get("Authorization"):
                    self.send_error(403)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps([row]).encode())

            def do_POST(self):
                row = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                name = row["agent"]
                posts.append((name, time.monotonic()))
                if name == "scripter":
                    scripter_sent.set()
                self.reply({"id": {"planner": 41, "scripter": 8, "artist": 73}[name]})

            def do_GET(self):
                row_id = parse_qs(urlsplit(self.path).query)["id"][0]
                if row_id == "eq.41":
                    planner_reads.append(scripter_sent.wait(5))
                    status = "approved" if artist_decided.is_set() else "pending"
                elif row_id == "eq.8":
                    status = "denied"
                elif row_id == "eq.73":
                    status = "approved"
                    artist_decided.set()
                else:
                    self.send_error(404)
                    return
                self.reply({"status": status})

        with ThreadingHTTPServer(("127.0.0.1", 0), Board) as server, tempfile.TemporaryDirectory() as folder:
            for filename in ("demo.py", "agent.py"):
                shutil.copy(ROOT / filename, folder)
            Path(folder, "config.js").write_text(
                f'window.ACR_CONFIG = {{SUPABASE_URL: "http://127.0.0.1:{server.server_port}", '
                'SUPABASE_ANON_KEY: "board-key"};', encoding="utf-8")
            env = dict(os.environ, SUPABASE_URL="http://127.0.0.1:1", SUPABASE_ANON_KEY="shell-key")
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                result = subprocess.run([sys.executable, str(Path(folder, "demo.py"))],
                                        env=env, capture_output=True, text=True, timeout=25)
            finally:
                server.shutdown()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([name for name, _ in posts], ["planner", "scripter", "artist"])
        self.assertTrue(planner_reads[0], "the planner's read blocked the scripter's request")
        for (_, earlier), (_, later) in zip(posts, posts[1:]):
            self.assertGreaterEqual(later - earlier, 2)
        decisions = [line for line in result.stdout.splitlines() if " [approved] " in line or " [denied] " in line]
        self.assertCountEqual(decisions, [
            "scripter [denied] Shelving the patch.",
            "artist [approved] Publishing the cover art.",
            "planner [approved] Sharing the milestone plan with the team.",
        ])
        self.assertLess(decisions.index("scripter [denied] Shelving the patch."),
                        decisions.index("planner [approved] Sharing the milestone plan with the team."))
