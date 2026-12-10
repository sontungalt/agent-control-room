-- 005: phone alerts trigger. Calls the notify edge function when a pending approval is inserted.
-- Run this once in the Supabase SQL editor, after 003 and 004. Safe to run again.
--
-- Before running: replace YOUR_PROJECT_REF below with your Supabase project ref
-- (the xxxx in https://xxxx.supabase.co).
--
-- The notify function is deployed with "verify JWT" off, so no auth header is sent.
-- If you turn JWT verification on, add an Authorization header with your anon key.

create extension if not exists pg_net with schema extensions;

create or replace function public.approvals_push()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
  if new.status = 'pending' and not coalesce(new.logged_only, false) then
    perform net.http_post(
      url := 'https://YOUR_PROJECT_REF.supabase.co/functions/v1/notify',
      headers := '{"Content-Type": "application/json"}'::jsonb,
      body := jsonb_build_object(
        'type', 'INSERT',
        'table', tg_table_name,
        'schema', tg_table_schema,
        'record', to_jsonb(new)
      )
    );
  end if;
  return new;
end;
$$;

drop trigger if exists approvals_push on public.approvals;
create trigger approvals_push
after insert on public.approvals
for each row
execute function public.approvals_push();
