-- 004: phone alerts (Web Push) for agent control room.
-- Run this once in the Supabase SQL editor. Safe to run again.

-- one row per phone/browser that tapped "enable phone alerts".
create table if not exists push_subscriptions (
  id bigint generated always as identity primary key,
  endpoint text not null unique,
  p256dh text not null,
  auth text not null,
  created_at timestamptz default now()
);

alter table push_subscriptions enable row level security;

-- demo-only: anyone with the public anon key can save or read subscriptions
-- (reading exposes push endpoints, so this is fine for a hackathon demo, not for production).
drop policy if exists "demo anon select push" on push_subscriptions;
create policy "demo anon select push" on push_subscriptions for select to anon using (true);

drop policy if exists "demo anon insert push" on push_subscriptions;
create policy "demo anon insert push" on push_subscriptions for insert to anon with check (true);

-- needed so the page can upsert (re-subscribe) on the same endpoint.
drop policy if exists "demo anon update push" on push_subscriptions;
create policy "demo anon update push" on push_subscriptions for update to anon using (true) with check (true);
