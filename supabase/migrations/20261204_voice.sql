-- Staging migration. Apply only to a dedicated, access-controlled Supabase project.
-- Never put citizen submissions or passwords in GitHub.
begin;
create extension if not exists pgcrypto with schema extensions;
create schema if not exists voice_private;
revoke all on schema voice_private from public, anon, authenticated;
create table if not exists voice_private.complaints (
 id uuid primary key default gen_random_uuid(),
 district text not null check (district in ('통진읍','고촌읍','양촌읍','대곶면','월곶면','하성면','김포본동','장기본동','사우동','풍무동','장기동','구래동','마산동','운양동','김포시 전체')),
 title text not null check (char_length(title) between 1 and 100),
 body text not null check (char_length(body) between 1 and 3000),
 visibility text not null check (visibility in ('public','private')),
 password_hash text not null,
 status text not null default 'pending' check (status in ('pending','reviewing','published','answered','closed')),
 response text not null default '',
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 published_at timestamptz,
 closed_at timestamptz,
 failed_count integer not null default 0,
 locked_until timestamptz,
 check (published_at is null or visibility='public')
);
alter table voice_private.complaints enable row level security;
revoke all on voice_private.complaints from public, anon, authenticated;
create index if not exists voice_public_list_idx on voice_private.complaints(published_at desc) where visibility='public' and published_at is not null;
create table if not exists voice_private.rate_windows (bucket text primary key, started_at timestamptz not null, used integer not null);
alter table voice_private.rate_windows enable row level security;
revoke all on voice_private.rate_windows from public, anon, authenticated;
create or replace function voice_private.allow_request(p_bucket text,p_limit int)
returns boolean language plpgsql security definer set search_path='' as $$
declare n int;
begin
 insert into voice_private.rate_windows(bucket,started_at,used) values(p_bucket,clock_timestamp(),1)
 on conflict(bucket) do update set started_at=case when voice_private.rate_windows.started_at < clock_timestamp()-interval '1 minute' then clock_timestamp() else voice_private.rate_windows.started_at end,
 used=case when voice_private.rate_windows.started_at < clock_timestamp()-interval '1 minute' then 1 else least(voice_private.rate_windows.used+1,p_limit+1) end
 returning used into n;
 return n<=p_limit;
end $$;
revoke all on function voice_private.allow_request(text,int) from public,anon,authenticated;
create or replace function voice_private.has_pii(s text) returns boolean language sql immutable set search_path='' as $$
 select coalesce(s,'') ~* '([A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}|([+]82[- .]?)?0?1[016789][- .]?[0-9]{3,4}[- .]?[0-9]{4}|[0-9]{6}[- ]?[1-8][0-9]{6}|[0-9]{2,3}[- .][0-9]{3,4}[- .][0-9]{4})'
$$;
revoke all on function voice_private.has_pii(text) from public,anon,authenticated;
create or replace function public.voice_submit(p_district text,p_title text,p_body text,p_visibility text,p_password text,p_confirm boolean)
returns jsonb language plpgsql security definer set search_path='' as $$
declare new_id uuid;
begin
 if not voice_private.allow_request('submit',12) then return jsonb_build_object('ok',false,'message','잠시 후 다시 접수해 주세요.'); end if;
 if p_confirm is distinct from true or p_district is null or p_district not in ('통진읍','고촌읍','양촌읍','대곶면','월곶면','하성면','김포본동','장기본동','사우동','풍무동','장기동','구래동','마산동','운양동','김포시 전체') or p_visibility is null or p_visibility not in ('public','private') or p_title is null or char_length(btrim(p_title)) not between 1 and 100 or p_body is null or char_length(btrim(p_body)) not between 1 and 3000 or p_password is null or char_length(p_password) not between 12 and 64 or octet_length(p_password)>72 then return jsonb_build_object('ok',false,'message','입력 항목을 확인해 주세요.'); end if;
 if voice_private.has_pii(p_title||' '||p_body) then return jsonb_build_object('ok',false,'message','개인정보로 보이는 내용을 삭제해 주세요.'); end if;
 insert into voice_private.complaints(district,title,body,visibility,password_hash) values(p_district,btrim(p_title),btrim(p_body),p_visibility,extensions.crypt(p_password,extensions.gen_salt('bf',12))) returning id into new_id;
 return jsonb_build_object('ok',true,'id',new_id);
end $$;
create or replace function public.voice_list(p_offset int default 0) returns jsonb language plpgsql security definer set search_path='' as $$
declare result jsonb;
begin
 if not voice_private.allow_request('list',180) then return jsonb_build_object('ok',false,'message','잠시 후 다시 확인해 주세요.'); end if;
 select coalesce(jsonb_agg(jsonb_build_object('district',t.district,'title',t.title,'body',t.body,'status',case t.status when 'closed' then '처리 종료' when 'answered' then '답변 등록' else '공개' end,'response',t.response,'created_at',t.created_at) order by t.published_at desc,t.id),'[]'::jsonb) into result
 from (select c.* from voice_private.complaints c where c.visibility='public' and c.published_at is not null and c.status in ('published','answered','closed') order by c.published_at desc,c.id offset greatest(0,least(coalesce(p_offset,0),100000)) limit 21) t;
 return jsonb_build_object('ok',true,'posts',case when jsonb_array_length(result)>20 then result-20 else result end,'more',jsonb_array_length(result)>20);
end $$;
create or replace function public.voice_access(p_id uuid,p_password text,p_delete boolean default false) returns jsonb language plpgsql security definer set search_path='' as $$
declare c voice_private.complaints%rowtype; deny jsonb:=jsonb_build_object('ok',false,'message','접수번호 또는 비밀번호를 확인해 주세요. 잠금 상태라면 잠시 후 다시 시도해 주세요.');
begin
 if not voice_private.allow_request('access',60) then return deny; end if;
 if p_id is null or p_password is null or octet_length(p_password)>72 or char_length(p_password)<12 then return deny; end if;
 select * into c from voice_private.complaints where id=p_id for update;
 if not found or (c.locked_until is not null and c.locked_until>clock_timestamp()) then return deny; end if;
 if extensions.crypt(p_password,c.password_hash) is distinct from c.password_hash then
  update voice_private.complaints set failed_count=case when c.failed_count>=4 then 0 else c.failed_count+1 end,locked_until=case when c.failed_count>=4 then clock_timestamp()+interval '15 minutes' else null end where id=p_id;
  return deny;
 end if;
 if p_delete is true then delete from voice_private.complaints where id=p_id; return jsonb_build_object('ok',true); end if;
 update voice_private.complaints set failed_count=0,locked_until=null where id=p_id;
 return jsonb_build_object('ok',true,'post',jsonb_build_object('district',c.district,'title',c.title,'body',c.body,'status',case c.status when 'pending' then '접수' when 'reviewing' then '검토 중' when 'published' then '공개' when 'answered' then '답변 등록' when 'closed' then '처리 종료' end,'response',c.response,'created_at',c.created_at));
end $$;
-- Administrative review must use a separately authorized account. No anonymous review endpoints.
revoke all on function public.voice_submit(text,text,text,text,text,boolean) from public,anon,authenticated;
revoke all on function public.voice_list(int) from public,anon,authenticated;
revoke all on function public.voice_access(uuid,text,boolean) from public,anon,authenticated;
grant execute on function public.voice_submit(text,text,text,text,text,boolean) to service_role;
grant execute on function public.voice_list(int) to service_role;
grant execute on function public.voice_access(uuid,text,boolean) to service_role;
commit;
