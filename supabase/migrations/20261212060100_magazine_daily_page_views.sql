create table voice_private.magazine_views_daily (
 day date not null, page_key text not null, views bigint not null check(views>0),
 primary key(day,page_key)
);
alter table voice_private.magazine_views_daily enable row level security;
revoke all on voice_private.magazine_views_daily from public, anon, authenticated;

create function public.magazine_count_view(p_page text) returns void
language plpgsql security definer set search_path='' as $fn$
declare d date := (statement_timestamp() at time zone 'Asia/Seoul')::date;
begin
 if p_page is null or length(p_page)>119 or
 (p_page not in ('home','section','search','greeting','citizen') and p_page !~ '^20[0-9]{6}-[a-z0-9-]{1,110}$') then
 raise exception 'Invalid page' using errcode='22023';
 end if;
 update voice_private.magazine_views_daily set views=views+1 where day=d and page_key=p_page;
 if found then return; end if;
 perform pg_advisory_xact_lock(83014219);
 if p_page like '20%' and (select count(*) from voice_private.magazine_views_daily where day=d)>=5000 then return; end if;
 insert into voice_private.magazine_views_daily as v values(d,p_page,1)
 on conflict(day,page_key) do update set views=v.views+1;
end $fn$;
revoke all on function public.magazine_count_view(text) from public,anon,authenticated;
grant execute on function public.magazine_count_view(text) to anon;

create function public.magazine_view_report() returns jsonb
language plpgsql stable security definer set search_path='' as $fn$
begin
 if voice_private.magazine_admin_allowed() is not true then raise insufficient_privilege; end if;
 return jsonb_build_object('today',(statement_timestamp() at time zone 'Asia/Seoul')::date,
 'days',coalesce((select jsonb_agg(jsonb_build_array(day,page_key,views) order by day desc,page_key) from voice_private.magazine_views_daily),'[]'::jsonb));
end $fn$;
revoke all on function public.magazine_view_report() from public,anon,authenticated;
grant execute on function public.magazine_view_report() to authenticated;
notify pgrst,'reload schema';