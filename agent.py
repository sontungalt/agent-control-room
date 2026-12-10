#!/usr/bin/env python3
"""Ask a human for approval before a risky agent action.

    python agent.py "publish game update" --agent scripter --detail "v0.4 to production"

Posts a pending row to the Supabase `approvals` table, then polls it until a
human taps Approve or Deny on the control room page (or 5 minutes pass).
Exits 0 if approved, 1 if denied or timed out, 2 on a setup error.
Standard library only.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

POLL_SECONDS = 2
TIMEOUT_SECONDS = 5 * 60


def _from_config_js(name):
    path = Path(__file__).resolve().parent / "config.js"
    if not path.exists():
        return ""
    match = re.search(rf'{name}\s*:\s*["\']([^"\']*)["\']', path.read_text(encoding="utf-8"))
    return match.group(1).strip() if match else ""


def load_config():
    """Env vars win; otherwise read config.js next to this script."""
    url = os.environ.get("SUPABASE_URL", "").strip() or _from_config_js("SUPABASE_URL")
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip() or _from_config_js("SUPABASE_ANON_KEY")
    return url.rstrip("/"), key


def call(method, url, key, body=None, prefer=None):
    headers = {
        "apikey": key,
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
    return json.loads(raw) if raw else None


def main(argv=None):
    parser = argparse.ArgumentParser(description="Request human approval for an agent action.")
    parser.add_argument("action", help='what the agent wants to do, e.g. "publish game update"')
    parser.add_argument("--agent", default="agent", help="agent name shown in the control room")
    parser.add_argument("--detail", default=None, help="extra context for the human")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_SECONDS, help="seconds to wait (default 300)")
    args = parser.parse_args(argv)

    url, key = load_config()
    if not url or not key or "REPLACE_ME" in (url, key):
        print("missing supabase keys: set SUPABASE_URL and SUPABASE_ANON_KEY, or fill config.js", file=sys.stderr)
        return 2

    row = {"agent": args.agent, "action": args.action}
    if args.detail:
        row["detail"] = args.detail

    try:
        created = call("POST", f"{url}/rest/v1/approvals", key, body=row, prefer="return=representation")
    except urllib.error.HTTPError as err:
        print(f"supabase error {err.code}: {err.read().decode('utf-8', 'replace')}", file=sys.stderr)
        return 2
    except urllib.error.URLError as err:
        print(f"could not reach supabase: {err.reason}", file=sys.stderr)
        return 2

    if not created:
        print("insert returned no row", file=sys.stderr)
        return 2
    row_id = created[0]["id"]
    print(f"request #{row_id} sent: {args.agent} wants to {args.action}. waiting for a human...", flush=True)

    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        try:
            rows = call("GET", f"{url}/rest/v1/approvals?id=eq.{row_id}&select=status", key)
        except (urllib.error.URLError, urllib.error.HTTPError) as err:
            print(f"poll failed, retrying: {err}", file=sys.stderr)
            continue
        status = rows[0]["status"] if rows else "pending"
        if status == "approved":
            print("approved, continuing")
            return 0
        if status == "denied":
            print("denied, stopping")
            return 1

    print("timed out, stopping")
    return 1


if __name__ == "__main__":
    sys.exit(main())
