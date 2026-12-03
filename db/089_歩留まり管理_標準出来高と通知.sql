/*
089_歩留まり管理_標準出来高と通知.sql（v1.199-c196）

目的：歩留まり管理の画面で、原料の品目ごとに「標準歩留まり（%）」と「標準の人時生産性（1人1時間あたりの出来高kg）」を設定し、
  確定した下処理がそれを下回ったら、本社社員・管理者のホームに知らせる。
変えること：
  1) 品目ごとの標準の表 hq_yield_item_standards_v1199c196（品目名・標準歩留まり・標準kg/人時・重点品目）。
     はじめに 白菜 70%・60kg/人時、キャベツ 70%・50kg/人時、長葱 60%・30kg/人時 を重点品目として入れる（もう入っていれば変えない）。
  2) 保存 hq_yield_item_standard_save_v1199c196（admin・hq_worker）。空欄は未設定。削除は hq_yield_item_standard_delete_v1199c196。
  3) 知らせを「確認しました」で消した記録 hq_yield_alert_dismiss_v1199c196（人ごと・下処理ごと）と、消す関数。
  仕掛品ごとの標準歩留まり（下処理マスタ・v1199c117）はそのまま。
前提：なし。今のデータは変わりません。何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.hq_yield_item_standards_v1199c196(
  item_name text primary key,
  standard_rate numeric,
  standard_kg_per_hour numeric,
  focus boolean not null default false,
  updated_at timestamptz not null default now(),
  updated_by_name text
);
alter table public.hq_yield_item_standards_v1199c196 enable row level security;
revoke all on public.hq_yield_item_standards_v1199c196 from public, anon, authenticated;
grant select on public.hq_yield_item_standards_v1199c196 to authenticated;
drop policy if exists hq_yield_item_standards_v1199c196_read on public.hq_yield_item_standards_v1199c196;
create policy hq_yield_item_standards_v1199c196_read on public.hq_yield_item_standards_v1199c196 for select to authenticated
  using (exists (select 1 from public.profiles p where p.id = auth.uid() and p.active = true
                 and p.role = any (array['admin','hq_worker','hq_clerk','sales','buyer'])));

insert into public.hq_yield_item_standards_v1199c196(item_name, standard_rate, standard_kg_per_hour, focus, updated_by_name)
values ('白菜',70,60,true,'初期設定'),('キャベツ',70,50,true,'初期設定'),('長葱',60,30,true,'初期設定')
on conflict (item_name) do nothing;

create or replace function public.hq_yield_item_standard_save_v1199c196(p_item_name text, p_standard_rate numeric, p_kg_per_hour numeric, p_focus boolean)
returns jsonb language plpgsql security definer set search_path to '' as $$
declare v public.profiles; n text := btrim(coalesce(p_item_name,''));
begin
  v := public.hq_actor_v1400(array['admin','hq_worker']);
  if n = '' or char_length(n) > 40 then raise exception '品目名を入れてください'; end if;
  if p_standard_rate is not null and (p_standard_rate <= 0 or p_standard_rate > 100 or p_standard_rate::text in ('NaN','Infinity','-Infinity')) then
    raise exception '標準歩留まりは0より大きく100以下で入れてください';
  end if;
  if p_kg_per_hour is not null and (p_kg_per_hour <= 0 or p_kg_per_hour > 10000 or p_kg_per_hour::text in ('NaN','Infinity','-Infinity')) then
    raise exception '標準の人時生産性は0より大きい数で入れてください（kg/人時）';
  end if;
  insert into public.hq_yield_item_standards_v1199c196(item_name, standard_rate, standard_kg_per_hour, focus, updated_at, updated_by_name)
  values (n, p_standard_rate, p_kg_per_hour, coalesce(p_focus,false), now(), v.display_name)
  on conflict (item_name) do update set standard_rate = excluded.standard_rate, standard_kg_per_hour = excluded.standard_kg_per_hour,
    focus = excluded.focus, updated_at = excluded.updated_at, updated_by_name = excluded.updated_by_name;
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.hq_yield_item_standard_save_v1199c196(text,numeric,numeric,boolean) from public, anon;
grant execute on function public.hq_yield_item_standard_save_v1199c196(text,numeric,numeric,boolean) to authenticated;

create or replace function public.hq_yield_item_standard_delete_v1199c196(p_item_name text)
returns jsonb language plpgsql security definer set search_path to '' as $$
declare v public.profiles;
begin
  v := public.hq_actor_v1400(array['admin','hq_worker']);
  delete from public.hq_yield_item_standards_v1199c196 where item_name = btrim(coalesce(p_item_name,''));
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.hq_yield_item_standard_delete_v1199c196(text) from public, anon;
grant execute on function public.hq_yield_item_standard_delete_v1199c196(text) to authenticated;

create table if not exists public.hq_yield_alert_dismiss_v1199c196(
  work_id uuid not null,
  user_id uuid not null,
  user_name text,
  dismissed_at timestamptz not null default now(),
  primary key (work_id, user_id)
);
alter table public.hq_yield_alert_dismiss_v1199c196 enable row level security;
revoke all on public.hq_yield_alert_dismiss_v1199c196 from public, anon, authenticated;
grant select on public.hq_yield_alert_dismiss_v1199c196 to authenticated;
drop policy if exists hq_yield_alert_dismiss_v1199c196_read on public.hq_yield_alert_dismiss_v1199c196;
create policy hq_yield_alert_dismiss_v1199c196_read on public.hq_yield_alert_dismiss_v1199c196 for select to authenticated
  using (user_id = auth.uid());

create or replace function public.hq_yield_alert_dismiss_v1199c196(p_work_ids uuid[])
returns jsonb language plpgsql security definer set search_path to '' as $$
declare v public.profiles;
begin
  v := public.hq_actor_v1400(array['admin','hq_worker']);
  insert into public.hq_yield_alert_dismiss_v1199c196(work_id, user_id, user_name)
  select distinct x, v.id, v.display_name from unnest(coalesce(p_work_ids,'{}'::uuid[])) x where x is not null
  on conflict (work_id, user_id) do nothing;
  return jsonb_build_object('ok', true);
end $$;
revoke all on function public.hq_yield_alert_dismiss_v1199c196(uuid[]) from public, anon;
grant execute on function public.hq_yield_alert_dismiss_v1199c196(uuid[]) to authenticated;

select public.seika_mark_sql_applied('089', '089_歩留まり管理_標準出来高と通知.sql');

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when to_regclass('public.hq_yield_item_standards_v1199c196') is not null
  and to_regprocedure('public.hq_yield_item_standard_save_v1199c196(text,numeric,numeric,boolean)') is not null
  and to_regprocedure('public.hq_yield_alert_dismiss_v1199c196(uuid[])') is not null
  and (select count(*) from public.hq_yield_item_standards_v1199c196 where focus) >= 3 then 'OK' else 'NG' end as result;
