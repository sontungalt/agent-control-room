#!/usr/bin/env python3
"""Run python3 demo.py and decide each simulated action in the control room."""

import os
import signal
import sys
import time
from multiprocessing import Process

import agent


AGENTS = (
    ("planner", "Share the milestone plan",
     "Sharing the milestone plan with the team.", "Keeping the milestone plan in drafts."),
    ("scripter", "Apply the validation patch",
     "Applying the validation patch.", "Shelving the patch."),
    ("artist", "Publish the cover art",
     "Publishing the cover art.", "Saving the cover art as a draft."),
)


def simulate(name, action, approved, denied):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # The parent handles Ctrl-C for all agents.
    try:
        row_id = agent.create_request(name, action, "Simulated action from demo.py")
    except agent.ApprovalError as err:
        sys.exit(f"{name} could not send its request: {err}")
    print(f"{name} requested #{row_id}: {action}", flush=True)

    def report_poll_error(err):
        print(f"{name} could not read #{row_id}, retrying: {err}", file=sys.stderr)

    decision = agent.wait_for_decision(row_id, timeout=float("inf"), on_poll_error=report_poll_error)
    message = approved if decision == "approved" else denied
    print(f"{name} [{decision}] {message}", flush=True)


def main():
    print("Approve or deny the demo requests in the control room.", flush=True)
    workers = []
    for scenario in AGENTS:
        if workers:
            time.sleep(3)
        worker = Process(target=simulate, args=scenario, daemon=True)
        worker.start()
        workers.append(worker)
    for worker in workers:
        worker.join()
    return int(any(worker.exitcode != 0 for worker in workers))


if __name__ == "__main__":
    # Use the dashboard's config.js even when the shell targets another project.
    os.environ.pop("SUPABASE_URL", None)
    os.environ.pop("SUPABASE_ANON_KEY", None)
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
