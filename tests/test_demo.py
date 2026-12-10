import io
import json
import os
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import agent


class DemoTests(unittest.TestCase):
    def test_staggered_requests_can_be_decided_out_of_order(self):
        elapsed = 0
        posts = []

        def sleep(seconds):
            nonlocal elapsed
            elapsed += seconds
            self.assertLess(elapsed, 30, "demo kept waiting after all decisions")

        def respond(request, **kwargs):
            url = urlsplit(request.full_url)
            self.assertEqual((url.netloc, url.path), ("board.invalid", "/rest/v1/approvals"))
            self.assertEqual(request.get_header("Apikey"), "board-key")
            self.assertNotIn("Authorization", request.headers)
            if request.get_method() == "POST":
                posts.append((json.loads(request.data)["agent"], elapsed))
                rows = [{"id": (41, 8, 73)[len(posts) - 1]}]
            else:
                row_id = parse_qs(url.query)["id"][0]
                status = {"eq.41": "pending" if elapsed < 10 else "approved",
                          "eq.8": "denied", "eq.73": "approved"}[row_id]
                rows = [{"status": status}]
            return io.BytesIO(json.dumps(rows).encode())

        script = Path(__file__).resolve().parents[1] / "demo.py"
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "config.js").write_text(
                'window.ACR_CONFIG = {SUPABASE_URL: "https://board.invalid", '
                'SUPABASE_ANON_KEY: "board-key"};', encoding="utf-8")
            shell = {"SUPABASE_URL": "https://other.invalid", "SUPABASE_ANON_KEY": "other-key"}
            with (patch.object(agent, "__file__", str(Path(folder, "agent.py"))),
                  patch.dict(os.environ, shell), patch("urllib.request.urlopen", respond),
                  patch("time.sleep", sleep), redirect_stdout(output)):
                with self.assertRaises(SystemExit) as result:
                    runpy.run_path(str(script), run_name="__main__")
        self.assertEqual(result.exception.code, 0)
        self.assertEqual([name for name, _ in posts], ["planner", "scripter", "artist"])
        self.assertTrue(all(2 <= later - earlier <= 5
                            for (_, earlier), (_, later) in zip(posts, posts[1:])))
        decisions = [line for line in output.getvalue().splitlines() if "[" in line]
        self.assertEqual(decisions, [
            "scripter [denied] Shelving the patch.",
            "artist [approved] Publishing the cover art.",
            "planner [approved] Sharing the milestone plan with the team.",
        ])
