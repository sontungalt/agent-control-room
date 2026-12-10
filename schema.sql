-- agent control room: run this once in the Supabase SQL editor.

create table if not exists approvals (
  id bigint generated always as identity primary key,
  agent text not null,
  action text not null,
  detail text,
  status text not null default 'pending' check (status in ('pending', 'approved', 'denied')),
  created_at timestamptz default now(),
  decided_at timestamptz
);

alter table approvals enable row level security;

-- demo-only: these policies let anyone with the public anon key read, create and
-- decide approvals. fine for a hackathon demo, not for production.
create policy "demo anon select" on approvals for select to anon using (true);
create policy "demo anon insert" on approvals for insert to anon with check (true);
create policy "demo anon update" on approvals for update to anon using (true) with check (true);

-- live updates: send every change on approvals to realtime subscribers.
alter publication supabase_realtime add table approvals;
