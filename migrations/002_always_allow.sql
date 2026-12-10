-- 002: "Always allow" memory for agent control room.
-- Run this once in the Supabase SQL editor. Safe to run again.

-- remember = true: the human tapped "Always allow" on this row.
alter table approvals add column if not exists remember boolean not null default false;

-- auto_allowed = true: this row was approved automatically from an earlier "Always allow".
alter table approvals add column if not exists auto_allowed boolean not null default false;
