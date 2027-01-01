-- Run once in the Supabase SQL editor of a new project.

create extension if not exists vector with schema extensions;

create table if not exists public.documents (
  id uuid primary key default gen_random_uuid(),
  content text not null,
  metadata jsonb not null default '{}'::jsonb,
  embedding extensions.vector(1536) not null  -- text-embedding-3-small
);

create or replace function public.match_documents(
  query_embedding extensions.vector(1536),
  match_count int default 5,
  filter jsonb default '{}'::jsonb
)
returns table (id uuid, content text, metadata jsonb, similarity float)
language sql stable
set search_path = public, extensions
as $$
  select d.id, d.content, d.metadata, 1 - (d.embedding <=> query_embedding)
  from public.documents d
  where d.metadata @> filter
  order by d.embedding <=> query_embedding
  limit match_count;
$$;

create table if not exists public.saved_recipes (
  id uuid primary key default gen_random_uuid(),
  session_id text not null,
  title text not null,
  recipe_data jsonb not null,
  created_at timestamptz not null default now()
);

create index if not exists saved_recipes_session_idx
  on public.saved_recipes (session_id, created_at desc);

-- No policies: only the backend's service_role key can read or write.
alter table public.documents enable row level security;
alter table public.saved_recipes enable row level security;

-- Some projects don't give service_role access to new tables automatically.
grant usage on schema public to service_role;
grant select, insert, update, delete on public.documents, public.saved_recipes to service_role;
grant execute on function public.match_documents to service_role;
