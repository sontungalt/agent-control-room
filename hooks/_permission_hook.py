"""Shared logic for the Claude Code and Codex PermissionRequest hooks.

Reads the hook JSON from stdin, posts it to the agent control room, waits for a
tap, and prints the PermissionRequest decision JSON. On timeout or any error it
prints nothing and exits 0, which leaves the normal in-terminal prompt in place.
Never auto-allows.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import agent  # noqa: E402

HOOK_TIMEOUT_SECONDS = 120
READ_ONLY_TOOLS = {"Read", "Glob", "Grep", "LS", "NotebookRead"}
MAX_DETAIL = 400


def summarize(tool_name, tool_input):
    if isinstance(tool_input, dict):
        if tool_name in ("Bash", "PowerShell", "apply_patch") and tool_input.get("command"):
            text = str(tool_input["command"])
        elif tool_input.get("file_path"):
            text = str(tool_input["file_path"])
        elif tool_input.get("command"):
            text = str(tool_input["command"])
        else:
            text = json.dumps(tool_input, ensure_ascii=False)
        desc = tool_input.get("description")
        if desc and tool_name not in ("Bash",) and str(desc) not in text:
            text = f"{text}  ({desc})"
    else:
        text = json.dumps(tool_input, ensure_ascii=False)
    text = text.strip()
    return text if len(text) <= MAX_DETAIL else text[: MAX_DETAIL - 1] + "…"


def decision_json(event, behavior, message=None):
    if event == "PreToolUse":
        out = {"hookEventName": "PreToolUse", "permissionDecision": behavior}
        if message:
            out["permissionDecisionReason"] = message
    else:
        decision = {"behavior": behavior}
        if message:
            decision["message"] = message
        out = {"hookEventName": "PermissionRequest", "decision": decision}
    return json.dumps({"hookSpecificOutput": out})


def run(agent_name):
    try:
        hook = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return 0
    if not isinstance(hook, dict):
        return 0

    event = hook.get("hook_event_name") or "PermissionRequest"
    tool_name = str(hook.get("tool_name") or "tool")
    if event == "PreToolUse" and tool_name in READ_ONLY_TOOLS:
        return 0

    detail = summarize(tool_name, hook.get("tool_input"))
    folder = os.path.basename(str(hook.get("cwd") or "").rstrip("/\\"))
    if folder:
        detail = f"{detail}\nin {folder}/" if detail else f"in {folder}/"

    try:
        timeout = float(os.environ.get("ACR_HOOK_TIMEOUT", HOOK_TIMEOUT_SECONDS))
    except ValueError:
        timeout = HOOK_TIMEOUT_SECONDS

    try:
        remembered = agent.find_remembered(agent_name, tool_name, detail)
        if remembered:
            agent.record_auto_approval(agent_name, tool_name, detail)
            print(f"agent control room: auto-allowed by earlier 'Always allow' #{remembered['id']}", file=sys.stderr)
            print(decision_json(event, "allow"))
            return 0
        row_id = agent.create_request(agent_name, tool_name, detail)
        print(f"agent control room: request #{row_id} waiting for a tap", file=sys.stderr)
        result = agent.wait_for_decision(row_id, timeout=timeout)
    except Exception as err:  # network, config, anything: fall back to the terminal prompt
        print(f"agent control room: {err}; falling back to the normal prompt", file=sys.stderr)
        return 0

    if result == "approved":
        print(decision_json(event, "allow"))
    elif result == "denied":
        print(decision_json(event, "deny", "Denied by the human in agent control room."))
    else:
        print("agent control room: timed out; falling back to the normal prompt", file=sys.stderr)
    return 0
