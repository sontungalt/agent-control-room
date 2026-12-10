#!/usr/bin/env python3
"""Claude Code PermissionRequest hook: send the permission prompt to agent control room."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _permission_hook import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run("claude-code"))
