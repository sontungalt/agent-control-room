# agent control room

AI agents ask for approval before risky actions like publishing, sending or buying. The request shows up live on a web page, and you tap **Approve** or **Deny** from your phone or laptop. The agent waits and then continues or stops.

Built in one static HTML page, one SQL file and a 100-line Python script. No build step, no dependencies.

## setup (3 steps)

1. In your Supabase project, open the **SQL editor**, paste [`schema.sql`](schema.sql) and run it. This creates the `approvals` table, turns on row level security with demo policies, and adds the table to realtime.
2. Open [`config.js`](config.js) and paste your project URL and **anon (publishable)** key from **Project settings → API**. Don't use the service_role key.
3. Open [`index.html`](index.html) in a browser, or visit the live page: https://sontungalt.github.io/agent-control-room/

## demo with agent.py

Python 3, standard library only. It reads the keys from `SUPABASE_URL` / `SUPABASE_ANON_KEY` env vars, or from `config.js`.

```bash
python3 agent.py "publish game update" --agent scripter --detail "v0.4 to production"
```

It posts a pending row, then checks it every 2 seconds:

- tap **Approve** → prints `approved, continuing` and exits `0`
- tap **Deny** → prints `denied, stopping` and exits `1`
- no answer in 5 minutes → prints `timed out, stopping` and exits `1`

In another tab, open the page: the request pops in live with a short flash.

## heads up

The RLS policies in `schema.sql` let anyone with the anon key read, create and decide approvals. That's fine for a demo, not for production.

## about

Built at **Supabase Builder Day Singapore** (10 Dec 2026).

A companion to [lst-kit](https://github.com/sontungalt/lst-kit), my agent harness for local and hosted models.

MIT license.
