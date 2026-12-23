create table if not exists employees (id text primary key, name text not null, role text not null, department text, active boolean default true);
create table if not exists paper_trades (id bigint generated always as identity primary key, symbol text, side text check (side in ('buy','sell')), qty int check (qty>0), price numeric, simulated boolean not null default true check (simulated), created_at timestamptz default now());
-- RLS on with no policies: only the server's service role can access.
alter table employees enable row level security;
alter table paper_trades enable row level security;
