#!/usr/bin/env python3
"""Log-only PreToolUse hook: show every tool call in the agent control room history.

    python3 hooks/activity_log.py claude-code
    python3 hooks/activity_log.py codex

In bypass-permissions / full-access mode no PermissionRequest fires, so this hook
records each tool call as an already-decided row marked `logged_only` (shown as
"bypassed" in the history, never as a pending card). It always prints nothing and
exits 0, even on errors, so it never blocks or changes the tool call.
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent  # noqa: E402
from _permission_hook import summarize  # noqa: E402

POST_TIMEOUT_SECONDS = 3
AGENTS = {"claude-code", "codex"}


def build_detail(hook):
    tool_name = str(hook.get("tool_name") or "tool")
    detail = summarize(tool_name, hook.get("tool_input"))
    folder = os.path.basename(str(hook.get("cwd") or "").rstrip("/\\"))
    if folder:
        detail = f"{detail}\nin {folder}/" if detail else f"in {folder}/"
    return tool_name, detail


def log_call(agent_name, hook):
    tool_name, detail = build_detail(hook)
    row = {
        "agent": agent_name,
        "action": tool_name,
        "status": "approved",
        "logged_only": True,
        "decided_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    if detail:
        row["detail"] = detail
    try:
        agent.call("POST", "/rest/v1/approvals", body=row, timeout=POST_TIMEOUT_SECONDS)
    except agent.ApprovalError as err:
        if "logged_only" not in str(err):
            return
        # migration 003 not run yet: log it without the flag (shows as "approved" in history).
        row.pop("logged_only")
        try:
            agent.call("POST", "/rest/v1/approvals", body=row, timeout=POST_TIMEOUT_SECONDS)
        except Exception:
            pass


def main(argv):
    try:
        agent_name = argv[1] if len(argv) > 1 and argv[1] in AGENTS else "agent"
        hook = json.load(sys.stdin)
        if isinstance(hook, dict):
            log_call(agent_name, hook)
    except BaseException:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
