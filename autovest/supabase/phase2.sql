-- Additive migration. No existing tables altered. Run before enabling preview.
create table if not exists public.av_budget (
  kind text not null, bucket bigint not null, used integer not null check (used >= 0),
  primary key(kind,bucket)
);
create table if not exists public.av_meetings (
  id uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  topic text not null, symbol text, participants jsonb not null,
  model text not null, report text not null, stop_reason text,
  input_tokens integer, output_tokens integer, context jsonb
);
alter table public.av_budget enable row level security;
alter table public.av_meetings enable row level security;
revoke all on public.av_budget,public.av_meetings from anon,authenticated,public;
grant select,insert on public.av_meetings to service_role;
create or replace function public.av_reserve_budget(p_kind text,p_units integer,p_limit integer,p_window integer)
returns boolean language plpgsql security definer set search_path='' as $$
declare b bigint; result integer;
begin
  if p_kind not in ('claude_calls','claude_tokens','finnhub_day','finnhub_min','sec_min') or p_units <= 0 or p_limit <= 0 or p_units > p_limit or p_window not in (60,86400) then return false; end if;
  b := floor(extract(epoch from now())/p_window)::bigint;
  insert into public.av_budget(kind,bucket,used) values(p_kind,b,p_units)
  on conflict(kind,bucket) do update set used=public.av_budget.used+excluded.used
  where public.av_budget.used+excluded.used <= p_limit
  returning used into result;
  return result is not null;
end $$;
revoke all on function public.av_reserve_budget(text,integer,integer,integer) from public,anon,authenticated;
grant execute on function public.av_reserve_budget(text,integer,integer,integer) to service_role;
