#!/usr/bin/env python3
"""Ask a human for approval before a risky agent action.

    python3 agent.py "deploy to production" --agent scripter --detail "v0.4"

Posts a pending row to the Supabase `approvals` table, then polls it until a
human taps Approve or Deny on the control room page (or 5 minutes pass).
Exits 0 if approved, 1 if denied or timed out, 2 on a setup error.

The core functions `create_request` and `wait_for_decision` are reused by the
Claude Code and Codex hooks in hooks/. Standard library only.
"""

import argparse
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

POLL_SECONDS = 2
TIMEOUT_SECONDS = 5 * 60
MAC_CERT_FILE = "/etc/ssl/cert.pem"

_ssl_context = None  # switched to the macOS cert bundle after a verify failure


class ApprovalError(Exception):
    """Supabase could not be reached or refused the request."""


def _from_config_js(name):
    # agent.py sits in the repo root; hooks/ scripts import this module, so look there.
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


def _is_cert_error(err):
    reason = getattr(err, "reason", err)
    return isinstance(reason, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(reason)


def _urlopen(req, timeout):
    """urlopen with a fallback for Pythons on macOS that lack CA certificates."""
    global _ssl_context
    try:
        return urllib.request.urlopen(req, timeout=timeout, context=_ssl_context)
    except urllib.error.URLError as err:
        if _ssl_context is None and _is_cert_error(err) and os.path.exists(MAC_CERT_FILE):
            _ssl_context = ssl.create_default_context(cafile=MAC_CERT_FILE)
            return urllib.request.urlopen(req, timeout=timeout, context=_ssl_context)
        raise


def call(method, path, body=None, prefer=None, timeout=20):
    url, key = load_config()
    if not url or not key or "REPLACE_ME" in (url, key):
        raise ApprovalError("missing supabase keys: set SUPABASE_URL and SUPABASE_ANON_KEY, or fill config.js")
    headers = {"apikey": key, "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with _urlopen(req, timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        raise ApprovalError(f"supabase error {err.code}: {err.read().decode('utf-8', 'replace')}") from err
    except (urllib.error.URLError, OSError) as err:
        raise ApprovalError(f"could not reach supabase: {err}") from err
    return json.loads(raw) if raw else None


def create_request(agent, action, detail=None):
    """Insert a pending approval row and return its id."""
    row = {"agent": agent, "action": action}
    if detail:
        row["detail"] = detail
    created = call("POST", "/rest/v1/approvals", body=row, prefer="return=representation")
    if not created:
        raise ApprovalError("insert returned no row")
    return created[0]["id"]


def get_status(row_id):
    rows = call("GET", f"/rest/v1/approvals?id=eq.{row_id}&select=status")
    return rows[0]["status"] if rows else "pending"


def wait_for_decision(row_id, timeout=TIMEOUT_SECONDS, poll=POLL_SECONDS, on_poll_error=None):
    """Poll until the row is approved or denied. Returns 'approved', 'denied' or 'timeout'."""
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timeout"
        time.sleep(min(poll, remaining))
        try:
            status = get_status(row_id)
        except ApprovalError as err:
            if on_poll_error:
                on_poll_error(err)
            continue
        if status in ("approved", "denied"):
            return status


def main(argv=None):
    parser = argparse.ArgumentParser(description="Request human approval for an agent action.")
    parser.add_argument("action", help='what the agent wants to do, e.g. "deploy to production"')
    parser.add_argument("--agent", default="agent", help="agent name shown in the control room")
    parser.add_argument("--detail", default=None, help="extra context for the human")
    parser.add_argument("--timeout", type=float, default=TIMEOUT_SECONDS, help="seconds to wait (default 300)")
    args = parser.parse_args(argv)

    try:
        row_id = create_request(args.agent, args.action, args.detail)
    except ApprovalError as err:
        print(err, file=sys.stderr)
        return 2
    print(f"request #{row_id} sent: {args.agent} wants to {args.action}. waiting for a human...", flush=True)

    decision = wait_for_decision(
        row_id, args.timeout, on_poll_error=lambda e: print(f"poll failed, retrying: {e}", file=sys.stderr)
    )
    if decision == "approved":
        print("approved, continuing")
        return 0
    print("denied, stopping" if decision == "denied" else "timed out, stopping")
    return 1


if __name__ == "__main__":
    sys.exit(main())
