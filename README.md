# agent control room

**approve or deny your AI coding agents from your phone.**

When Claude Code or Codex wants permission to run something, the request shows up live on a web page and as a push notification on your phone. Tap **Allow once**, **Always allow** or **Deny**, and the agent continues or stops. No more switching back to the terminal to answer a prompt.

Live app: https://sontungalt.github.io/agent-control-room/

Built at **Supabase Builder Day Singapore, 10 Dec 2026**.

## how it works

```mermaid
flowchart LR
  A[agent: Claude Code / Codex] -->|PermissionRequest hook| H[hooks/*_approval.py]
  H -->|insert pending row| S[(supabase: approvals)]
  S -->|realtime| P[web page]
  S -->|approvals_push trigger, pg_net| E[edge function: notify]
  E -->|web push| N[phone notification]
  P -->|Allow once / Always allow / Deny| S
  N -->|tap| P
  S -->|poll status| H
  H -->|allow / deny| A
```

1. The agent is about to ask for permission. Its `PermissionRequest` hook runs [`hooks/claude_approval.py`](hooks/claude_approval.py) or [`hooks/codex_approval.py`](hooks/codex_approval.py), which inserts a pending row into `approvals`.
2. The page updates live through Supabase Realtime. The `approvals_push` trigger sends the new row to the `notify` edge function, which pushes it to every subscribed phone.
3. You decide on the page, or tap the notification to open the page. The hook polls the row and returns allow or deny to the agent.

Each card has three buttons:

- **Allow once**: approves this request only.
- **Always allow**: approves it and remembers it. The next time the same agent asks for the same tool with the same detail in the same folder, the hook approves it straight away and logs an `auto-allowed` row in the history. For `Bash`, an earlier command also covers longer commands that start with it as whole words (`npm test` covers `npm test -- --watch`).
- **Deny**: the agent is told no.

In normal mode the terminal prompt and the page card are live at the same time, and whichever is answered first wins. If nobody answers on the page within **120 seconds**, or Supabase can't be reached, the hook prints nothing and exits 0, so the normal in-terminal prompt stays. It **never auto-allows**. Change the wait with `ACR_HOOK_TIMEOUT` (seconds); keep the hook's `timeout` in settings a bit higher.

## supabase features used

- **Postgres + RLS**: the `approvals` and `push_subscriptions` tables, with row level security policies.
- **Realtime**: the page shows new requests and decisions instantly.
- **pg_net trigger**: `approvals_push` (AFTER INSERT on `approvals`) calls the edge function for pending, non-logged rows.
- **Edge Functions**: [`supabase/functions/notify`](supabase/functions/notify/index.ts) sends the push and removes expired subscriptions (404/410).
- **Web Push**: browser push with VAPID keys, no third-party notification service.

## quick start

Works from a clone anywhere on your machine.

1. **Clone**
   ```bash
   git clone https://github.com/sontungalt/agent-control-room.git
   cd agent-control-room
   ```

2. **Create your own Supabase project**, then in the **SQL editor** run, in order:
   - [`schema.sql`](schema.sql): `approvals` table, demo RLS, realtime
   - [`migrations/002_always_allow.sql`](migrations/002_always_allow.sql): Always allow memory
   - [`migrations/003_activity_log.sql`](migrations/003_activity_log.sql): bypass-mode log rows
   - [`migrations/004_web_push.sql`](migrations/004_web_push.sql): `push_subscriptions` table
   - [`migrations/005_push_trigger.sql`](migrations/005_push_trigger.sql): the `approvals_push` trigger. Replace `YOUR_PROJECT_REF` in it first.

3. **Generate VAPID keys** for Web Push:
   ```bash
   npx web-push generate-vapid-keys
   ```

4. **Edit [`config.js`](config.js)** with your project URL, your **publishable (anon)** key from Project Settings → API (not the service_role key), and the VAPID **public** key:
   ```js
   self.ACR_CONFIG = {
     SUPABASE_URL: "https://YOUR_PROJECT_REF.supabase.co",
     SUPABASE_ANON_KEY: "sb_publishable_...",
     VAPID_PUBLIC_KEY: "...",
   };
   ```

5. **Deploy the edge function** with verify JWT off, and set its secrets (keep the private key out of the repo):
   ```bash
   supabase login
   supabase functions deploy notify --project-ref YOUR_PROJECT_REF --no-verify-jwt
   supabase secrets set --project-ref YOUR_PROJECT_REF \
     VAPID_PUBLIC_KEY="..." VAPID_PRIVATE_KEY="..." \
     VAPID_SUBJECT="https://YOUR_GITHUB_USER.github.io/agent-control-room/"
   ```
   Or in the dashboard: Edge Functions → deploy `notify` from [`supabase/functions/notify/index.ts`](supabase/functions/notify/index.ts) with "Verify JWT" off, then add the three `VAPID_*` secrets.

6. **Host the page.** Push it to GitHub and turn on GitHub Pages (branch `main`, root), or open `index.html` locally. Phone push needs HTTPS, so use Pages for the phone.

7. **Add the hooks** with the **absolute path** to your clone. They are global settings, so you don't need to `cd` anywhere: every project you open in Claude Code or Codex uses them. If the file already has a `hooks` block, add these entries inside it and keep the existing ones.

   Claude Code, `~/.claude/settings.json`:
   ```json
   {
     "hooks": {
       "PermissionRequest": [
         { "hooks": [
           { "type": "command", "command": "python3 /absolute/path/to/agent-control-room/hooks/claude_approval.py", "timeout": 150 }
         ] }
       ],
       "PreToolUse": [
         { "matcher": "*", "hooks": [
           { "type": "command", "command": "python3 /absolute/path/to/agent-control-room/hooks/activity_log.py claude-code", "timeout": 10 }
         ] }
       ]
     }
   }
   ```

   Codex, `~/.codex/hooks.json`:
   ```json
   {
     "hooks": {
       "PermissionRequest": [
         { "hooks": [
           { "type": "command", "command": "python3 /absolute/path/to/agent-control-room/hooks/codex_approval.py", "timeout": 150 }
         ] }
       ],
       "PreToolUse": [
         { "matcher": "*", "hooks": [
           { "type": "command", "command": "python3 /absolute/path/to/agent-control-room/hooks/activity_log.py codex", "timeout": 10 }
         ] }
       ]
     }
   }
   ```
   Codex asks you to review and trust new hooks: run `/hooks` in the Codex CLI and trust them. Restart your Claude Code and Codex chats after editing.

## phone alerts

On iPhone, Web Push only works from the Home Screen app (iOS 16.4+):

1. Open the live page in Safari → **Share → Add to Home Screen**.
2. Open agent control room from its Home Screen icon.
3. Turn on the **phone alerts** switch and allow notifications.

On Android, open the page in Chrome and turn on the **phone alerts** switch. The notification shows "<agent> wants <action>" with the detail. Tapping it opens the page. Android and desktop also get **Allow once** and **Deny** buttons on the notification; iOS ignores those.

The **phone alerts** switch at the top turns alerts on or off for this phone; it shows the real state when the page loads, and turning it off unsubscribes the phone.

## modes

| mode | what happens |
| --- | --- |
| normal (asks for permission) | `PermissionRequest` fires: a pending card on the page plus a phone push. Answer on the page, the phone or in the terminal. |
| auto / bypass permissions / full access | No permission prompt, so no card and no push. The `PreToolUse` hook [`hooks/activity_log.py`](hooks/activity_log.py) logs every tool call as a history row labelled **bypassed**. It never blocks or changes the tool call. |

In normal mode, a call that also asks for permission can show twice: once as a "bypassed" history row and once as the approval card.

## demo

```bash
python3 demo.py
```

Three simulated agents (planner, scripter, artist) send requests a few seconds apart and wait for your decision on the page.

Any script can ask for approval the same way:

```bash
python3 agent.py "deploy to production" --agent scripter --detail "v0.4"
```

It exits `0` if approved and `1` if denied or timed out (5 minutes).

## tests

```bash
python3 -m unittest discover -s tests -v
deno test --allow-env tests/test_notify_function.ts
```

The Python tests use a fake local Supabase, so they run offline.

## security

The demo RLS policies let anyone with the link and the publishable key read, create and decide approvals, and read push subscriptions. That's fine for a hackathon demo. Before real use, add **Supabase Auth** and restrict decisions to signed-in users.

## roadmap

- one-line install script for the hooks and config
- auth, so only you can approve
- per-project boards
- an always-allow manager to review and remove remembered approvals

## about

A companion to [lst-kit](https://github.com/sontungalt/lst-kit), my agent harness for local and hosted models. MIT license.
