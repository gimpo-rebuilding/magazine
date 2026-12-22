create table public.magazine_homepage (
  id smallint primary key default 1 check (id = 1),
  cover_article_id text not null check (cover_article_id ~ '^20[0-9]{6}-[a-z0-9-]{1,110}$'),
  today_issue_id text not null check (today_issue_id ~ '^20[0-9]{6}-[a-z0-9-]{1,110}$'),
  updated_at timestamptz not null default now(),
  constraint magazine_homepage_distinct check (cover_article_id <> today_issue_id)
);
alter table public.magazine_homepage enable row level security;
revoke all on public.magazine_homepage from public, anon, authenticated;
grant select on public.magazine_homepage to anon, authenticated;
grant update (cover_article_id,today_issue_id,updated_at) on public.magazine_homepage to authenticated;
create policy magazine_homepage_public_read on public.magazine_homepage for select to anon,authenticated using (true);
create policy magazine_homepage_admin_update on public.magazine_homepage for update to authenticated
  using ((select voice_private.magazine_admin_allowed()))
  with check ((select voice_private.magazine_admin_allowed()));
insert into public.magazine_homepage(id,cover_article_id,today_issue_id)
values (1,'20261220-gimpo-transport-series-05','20261222-cho-heedae-impeachment-column');
