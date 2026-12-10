#!/usr/bin/env python3
"""Codex PermissionRequest hook: send the approval prompt to agent control room."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _permission_hook import run  # noqa: E402

if __name__ == "__main__":
    sys.exit(run("codex"))
