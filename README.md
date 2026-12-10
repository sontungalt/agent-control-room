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

## always allow

Each request has three buttons:

- **Allow once**: approves this request only.
- **Always allow**: approves it and remembers it (`remember = true`). The next time the same agent asks for the same tool with the same detail, the hook approves it straight away without a new card, and logs an already-approved row marked `auto-allowed` in the history. For `Bash`, an earlier command also covers longer commands that start with it as whole words (`npm test` covers `npm test -- --watch`, but not `npm testify`). The folder must match too.
- **Deny**: as before.

This memory lives in Supabase, so it works the same from your Mac and your PC.

**Run the migration first:** open the Supabase SQL editor, paste [`migrations/002_always_allow.sql`](migrations/002_always_allow.sql) and run it. Until then the page and hooks still work: "Always allow" falls back to a plain approve, and nothing is remembered.

Claude Code also has a native option: a `PermissionRequest` hook can return `updatedPermissions` with an `addRules` entry, which adds an allow rule to Claude Code's own settings ([docs](https://code.claude.com/docs/en/hooks#permissionrequest-decision-control)). That only covers Claude Code on that machine, so this project keeps the Supabase-side memory instead.

## bypass mode: log every tool call

In bypass-permissions (Claude Code) or full-access (Codex) mode there is no permission prompt, so the `PermissionRequest` hook never fires. A log-only `PreToolUse` hook fills that gap: [`hooks/activity_log.py`](hooks/activity_log.py) records every tool call as an already-decided row, and the page shows it in the history with the label **bypassed**. It is never a pending card, and it always prints nothing and exits 0 (3 second network timeout), so it never blocks or changes the tool call.

Claude Code, in `~/.claude/settings.json`, inside `hooks`:

```json
"PreToolUse": [
  { "matcher": "*", "hooks": [
    { "type": "command", "command": "python3 ~/Projects/agent-control-room/hooks/activity_log.py claude-code", "timeout": 10 }
  ] }
]
```

Codex, in `~/.codex/hooks.json`, inside `hooks` (then trust it with `/hooks`):

```json
"PreToolUse": [
  { "matcher": "*", "hooks": [
    { "type": "command", "command": "python3 ~/Projects/agent-control-room/hooks/activity_log.py codex", "timeout": 10 }
  ] }
]
```

If `PreToolUse` already has entries (rtk, notchi, ...), append the new entry to that list.

**Run the migration first:** paste [`migrations/003_activity_log.sql`](migrations/003_activity_log.sql) into the Supabase SQL editor and run it. Until then the rows are still logged, but they show as plain "approved" in the history.

Note: in normal (non-bypass) mode, a call that also asks for permission shows twice: once as "bypassed" in the history and once as the approval card.

## phone alerts (web push)

Get a push notification on your phone when an agent is waiting for you. It uses the browser's built-in Web Push, so there's no third-party app.

**How it works:** you tap **enable phone alerts** on the page, and your phone's push subscription is saved in the `push_subscriptions` table. A Database Webhook on `approvals` INSERT calls the Edge Function [`supabase/functions/notify`](supabase/functions/notify/index.ts). If the new row is `pending` (and not a logged-only bypass row), the function sends a push to every subscription. The service worker [`sw.js`](sw.js) shows "<agent> wants <action>" with the detail as the body. Tapping it opens the page. On Android and desktop the notification also has **Allow once** and **Deny** buttons; iOS ignores those buttons, so tap the notification to open the page and decide there.

**On iPhone:** Web Push only works from the Home Screen app. In Safari, tap Share → Add to Home Screen, then open agent control room from its icon and tap **enable phone alerts**. Needs iOS 16.4 or newer.

**One-time setup:**

1. Run [`migrations/004_web_push.sql`](migrations/004_web_push.sql) in the Supabase SQL editor.
2. The VAPID public key is already in `config.js`. The private key is kept out of the repo, in `~/.config/agent-control-room/vapid_private` on the Mac that generated it.
3. Deploy the function and set its secrets (see below), then create the Database Webhook.

Deploy with the Supabase CLI:

```bash
supabase login
supabase functions deploy notify --project-ref bonnjbosceneqvrhbrut --no-verify-jwt
supabase secrets set --project-ref bonnjbosceneqvrhbrut \
  VAPID_PUBLIC_KEY="$(grep VAPID_PUBLIC_KEY config.js | sed -E 's/.*: "([^"]+)".*/\1/')" \
  VAPID_PRIVATE_KEY="$(cat ~/.config/agent-control-room/vapid_private)" \
  VAPID_SUBJECT="https://sontungalt.github.io/agent-control-room/"
```

Or in the dashboard: Edge Functions → Deploy a new function → name it `notify`, paste `supabase/functions/notify/index.ts`, and turn off "Verify JWT". Then Edge Functions → Secrets → add the three `VAPID_*` secrets.

Webhook: dashboard → Database → Webhooks → Create a new hook. Table `approvals`, event **Insert**, type **Supabase Edge Functions**, function `notify`, method POST, timeout 5000 ms.

Test the function's logic offline: `deno test --allow-env tests/test_notify_function.ts`.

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
