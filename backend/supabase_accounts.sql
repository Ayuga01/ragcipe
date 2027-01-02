-- Accounts. Run in the Supabase SQL editor after supabase_schema.sql.
-- It is safe to run again, and doesn't change recipes that are already saved.

-- A saved recipe belongs to an account, or to a browser that isn't signed in.
alter table public.saved_recipes
  add column if not exists user_id uuid references auth.users (id) on delete cascade;
alter table public.saved_recipes alter column session_id drop not null;
alter table public.saved_recipes drop constraint if exists saved_recipes_one_owner;
alter table public.saved_recipes add constraint saved_recipes_one_owner
  check (num_nonnulls(user_id, session_id) = 1);

create index if not exists saved_recipes_user_idx
  on public.saved_recipes (user_id, created_at desc);

create table if not exists public.shopping_items (
  user_id uuid not null references auth.users (id) on delete cascade,
  key uuid not null,  -- made from item_id by the backend
  item_id text not null,
  text text not null,
  recipe text not null default '',
  done boolean not null default false,
  created_at timestamptz not null default now(),
  primary key (user_id, key)
);

-- No policies: only the backend's service_role key can read or write.
alter table public.shopping_items enable row level security;
revoke all on public.shopping_items from anon, authenticated;
grant select, insert, update, delete on public.shopping_items to service_role;
