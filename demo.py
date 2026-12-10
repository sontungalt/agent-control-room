#!/usr/bin/env python3
"""Run python3 demo.py and decide each simulated action in the control room."""

import os
import sys
import time
from collections import deque

import agent


AGENTS = (
    ("planner", "Share the milestone plan",
     "Sharing the milestone plan with the team.", "Keeping the milestone plan in drafts."),
    ("scripter", "Apply the validation patch",
     "Applying the validation patch.", "Shelving the patch."),
    ("artist", "Publish the cover art",
     "Publishing the cover art.", "Saving the cover art as a draft."),
)


def main():
    to_send = deque(AGENTS)
    pending = {}
    exit_code = 0
    print("Approve or deny the demo requests in the control room.", flush=True)
    while to_send or pending:
        if to_send:
            name, action, approved, denied = to_send.popleft()
            try:
                row_id = agent.create_request(name, action, "Simulated action from demo.py")
            except agent.ApprovalError as err:
                print(f"{name} could not send its request: {err}", file=sys.stderr)
                exit_code = 1
            else:
                pending[row_id] = (name, approved, denied)
                print(f"{name} requested #{row_id}: {action}", flush=True)

        for row_id, (name, approved, denied) in pending.copy().items():
            try:
                decision = agent.get_status(row_id)
            except agent.ApprovalError as err:
                print(f"{name} could not read #{row_id}, retrying: {err}", file=sys.stderr)
                continue
            if decision in ("approved", "denied"):
                message = approved if decision == "approved" else denied
                print(f"{name} [{decision}] {message}", flush=True)
                del pending[row_id]

        if to_send or pending:
            time.sleep(3)
    return exit_code


if __name__ == "__main__":
    # Use the dashboard's config.js even when the shell targets another project.
    os.environ.pop("SUPABASE_URL", None)
    os.environ.pop("SUPABASE_ANON_KEY", None)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
