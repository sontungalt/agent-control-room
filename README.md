# agent control room

When an AI agent wants to do something that needs your permission, the request shows up live on a web page, and you tap **Approve** or **Deny** from your phone or laptop. The agent waits for your tap, then continues or stops.

It works with any agent. Claude Code and Codex can send their real permission prompts here through a hook (see below), and any script can use `agent.py`.

Built as one static HTML page, one SQL file and a few small Python scripts. No build step, no dependencies.

Live page: https://sontungalt.github.io/agent-control-room/

## setup (3 steps)

1. In your Supabase project, open the **SQL editor**, paste [`schema.sql`](schema.sql) and run it. This creates the `approvals` table, turns on row level security with demo policies, and adds the table to realtime.
2. Open [`config.js`](config.js) and paste your project URL and **anon (publishable)** key from **Project settings → API**. Don't use the service_role key.
3. Open [`index.html`](index.html) in a browser, or visit the live page.

Each card shows the agent, the tool or action, a risk badge, and the detail (the command or file) in monospace:

- **high risk**: Bash commands containing `rm`, `git push`, `publish`, `curl … | sh` or `deploy`, and actions named delete, buy or publish
- **medium risk**: `Edit`, `Write` and `apply_patch`
- **low risk**: everything else

## use with Claude Code

Claude Code has a `PermissionRequest` hook that runs only when it is about to ask you for permission. Add this to `~/.claude/settings.json` (all projects) or `.claude/settings.json` (one project). If the file already has a `hooks` block, add the `PermissionRequest` entry inside it.

```json
{
  "hooks": {
    "PermissionRequest": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/Projects/agent-control-room/hooks/claude_approval.py",
            "timeout": 150
          }
        ]
      }
    ]
  }
}
```

What happens:

1. Claude Code wants to run something that needs permission, e.g. `Bash: rm -rf build`.
2. The hook posts a row with agent `claude-code`, action `Bash`, and the command plus the folder name as the detail.
3. You tap Approve or Deny on the page.
4. The hook prints the decision Claude Code expects:

```json
{"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "allow"}}}
```

or, for Deny, the same with `"behavior": "deny"` and a `message`.

If nobody answers within 120 seconds, or Supabase can't be reached, the hook prints nothing and exits 0, so Claude Code shows its normal in-terminal prompt. It never auto-allows. Change the wait with the `ACR_HOOK_TIMEOUT` env var (seconds). The hook's own `timeout` in settings should be a bit longer than that.

Try it without Claude Code:

```bash
echo '{"cwd":"'$PWD'","hook_event_name":"PermissionRequest","tool_name":"Bash","tool_input":{"command":"rm -rf build"}}' \
  | ACR_HOOK_TIMEOUT=30 python3 hooks/claude_approval.py
```

Docs: [Claude Code hooks reference, PermissionRequest](https://code.claude.com/docs/en/hooks#permissionrequest).

## use with Codex

Codex (CLI and app) supports the same `PermissionRequest` hook, with the same input fields and the same allow/deny output JSON ([OpenAI Codex hooks docs](https://developers.openai.com/codex/hooks)). [`hooks/codex_approval.py`](hooks/codex_approval.py) works the same way and labels requests as `codex`.

To opt in, add this to `~/.codex/hooks.json`:

```json
{
  "hooks": {
    "PermissionRequest": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "python3 ~/Projects/agent-control-room/hooks/codex_approval.py",
            "timeout": 150
          }
        ]
      }
    ]
  }
}
```

Codex asks you to review and trust a new hook before it runs (`/hooks` in the Codex CLI). Codex only runs this hook for actions that would show an approval prompt, such as a command leaving the sandbox or needing network access. If your Codex approval policy is `never`, there are no prompts and the hook never fires.

## use from any script: agent.py

Python 3, standard library only. It reads the keys from `SUPABASE_URL` / `SUPABASE_ANON_KEY` env vars, or from `config.js`.

```bash
python3 agent.py "deploy to production" --agent scripter --detail "v0.4"
```

It posts a pending row, then checks it every 2 seconds:

- tap **Approve** → prints `approved, continuing` and exits `0`
- tap **Deny** → prints `denied, stopping` and exits `1`
- no answer in 5 minutes → prints `timed out, stopping` and exits `1`

The hooks reuse its `create_request()` and `wait_for_decision()` functions. On a Mac where Python can't verify SSL certificates, it retries with `/etc/ssl/cert.pem`.

## tests

```bash
python3 -m unittest discover -s tests -v
```

The tests use a fake local Supabase, so they run offline.

## heads up

The RLS policies in `schema.sql` let anyone with the anon key read, create and decide approvals. That's fine for a demo, not for production.

## about

Built at **Supabase Builder Day Singapore** (10 Dec 2026).

A companion to [lst-kit](https://github.com/sontungalt/lst-kit), my agent harness for local and hosted models.

MIT license.
