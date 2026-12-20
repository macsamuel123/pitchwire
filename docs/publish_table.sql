-- The table a site reads published blog posts from (Pitchwire M25).
-- Run once in the site's database. In Supabase: SQL Editor -> paste -> Run.
-- Rename blog_posts if you set a different content.publish.table in company.yaml.

create table if not exists blog_posts (
  slug          text primary key,
  title         text not null,
  summary       text not null,
  body_markdown text not null,
  published_at  timestamptz not null,
  updated_at    timestamptz not null
);

create index if not exists blog_posts_published_at on blog_posts (published_at desc);

-- Supabase: the website reads with the public (anon) key, so allow reads and nothing else.
-- Pitchwire writes with the database connection string, which is not affected by these
-- policies. Skip these lines on a plain Postgres database without row-level security.
alter table blog_posts enable row level security;
drop policy if exists "Anyone can read published posts" on blog_posts;
create policy "Anyone can read published posts" on blog_posts for select using (true);

-- A Lovable/React page can then list posts with:
--   supabase.from('blog_posts').select('*').order('published_at', { ascending: false })

-- Recommended: give Pitchwire its own login that can touch only this table, instead of the
-- database owner's connection string. Pick a long random password and put the resulting
-- connection string in PUBLISH_DATABASE_URL (never in a file in the repo).
--
-- create role pitchwire_publisher login password '<long random password>';
-- grant usage on schema public to pitchwire_publisher;
-- grant select, insert, update, delete on blog_posts to pitchwire_publisher;
-- alter table blog_posts force row level security;  -- optional; then add a policy for it:
-- create policy "Pitchwire writes posts" on blog_posts for all to pitchwire_publisher
--   using (true) with check (true);
