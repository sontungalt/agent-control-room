-- 003: log-only activity rows from the PreToolUse hook (bypass / full-access mode).
-- Run this once in the Supabase SQL editor. Safe to run again.

-- logged_only = true: a tool call logged for visibility. It went straight to history
-- as "bypassed" and was never a pending card.
alter table approvals add column if not exists logged_only boolean not null default false;
