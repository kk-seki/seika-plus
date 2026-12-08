/*
096_伝票の手入力の行.sql（v1.199-c224）

平田さんの決定（2026-12-08）：深谷・埼玉・本社工場・荻沼の伝票に、QR管理していない品目（例：生姜・トレビス）を
印刷の前に手入力で足せるようにする。足した行は保存して、印刷し直しても・別の端末でも出る。
深谷・埼玉は行ごとに「当日分／先送り」を選べる。伝票のExcel・送った荷物の明細Excelにも入る。
1. qr_slip_manual_lines_v1199c224：手入力の行（伝票の日付・出庫先・便ごと）。消した行は deleted_at を入れて残す。
2. qr_slip_manual_save_v1199c224(...)：足す・直す（管理者・青果社員・事務員）。
3. qr_slip_manual_delete_v1199c224(p_id)：消す（同じ人たち）。
在庫・QRロットは変わりません。何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.qr_slip_manual_lines_v1199c224(
  id uuid primary key default gen_random_uuid(),
  slip_date date not null,
  dest text not null check (dest in ('埼玉','深谷','本社','荻沼')),
  run text not null default '',
  fwd boolean not null default false,
  item text not null,
  pack text not null default '',
  qty numeric not null check (qty > 0),
  unit text not null default '',
  origin text not null default '',
  received_date date,
  party text not null default '',
  created_at timestamptz not null default now(),
  created_by uuid,
  created_by_name text not null default '',
  updated_at timestamptz not null default now(),
  updated_by_name text not null default '',
  deleted_at timestamptz,
  deleted_by_name text not null default ''
);
create index if not exists qr_slip_manual_lines_v1199c224_date on public.qr_slip_manual_lines_v1199c224(slip_date) where deleted_at is null;

alter table public.qr_slip_manual_lines_v1199c224 enable row level security;
drop policy if exists qr_slip_manual_lines_v1199c224_read on public.qr_slip_manual_lines_v1199c224;
create policy qr_slip_manual_lines_v1199c224_read on public.qr_slip_manual_lines_v1199c224
  for select to authenticated using (public.has_any_role(array['admin','worker','clerk']));
revoke all on public.qr_slip_manual_lines_v1199c224 from public, anon, authenticated;
grant select on public.qr_slip_manual_lines_v1199c224 to authenticated;

create or replace function public.qr_slip_manual_save_v1199c224(
  p_id uuid, p_slip_date date, p_dest text, p_run text, p_fwd boolean,
  p_item text, p_pack text, p_qty numeric, p_unit text, p_origin text, p_received date, p_party text
)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog','public'
as $f$
declare
  v_profile public.profiles%rowtype;
  v_dest text := btrim(coalesce(p_dest, ''));
  v_item text := left(btrim(coalesce(p_item, '')), 100);
  v_fwd boolean := coalesce(p_fwd, false) and btrim(coalesce(p_dest, '')) in ('埼玉','深谷');
  v_row public.qr_slip_manual_lines_v1199c224%rowtype;
begin
  perform public.seika_require_role_v1240(array['admin','worker','clerk']);
  select * into v_profile from public.profiles where id = auth.uid() and active limit 1;
  if v_profile.id is null then raise exception 'ログインが必要です' using errcode = '42501'; end if;
  if p_slip_date is null then return jsonb_build_object('ok', false, 'message', '伝票の日付がありません'); end if;
  if v_dest not in ('埼玉','深谷','本社','荻沼') then return jsonb_build_object('ok', false, 'message', '出庫先を選んでください'); end if;
  if v_dest in ('本社','荻沼') and btrim(coalesce(p_run, '')) = '' then return jsonb_build_object('ok', false, 'message', '便を選んでください'); end if;
  if v_item = '' then return jsonb_build_object('ok', false, 'message', '品名を入れてください'); end if;
  if p_qty is null or p_qty <= 0 or p_qty >= 1000000 then return jsonb_build_object('ok', false, 'message', '数量を入れてください'); end if;
  if p_id is null then
    insert into public.qr_slip_manual_lines_v1199c224(slip_date, dest, run, fwd, item, pack, qty, unit, origin, received_date, party,
      created_by, created_by_name, updated_by_name)
    values (p_slip_date, v_dest, left(btrim(coalesce(p_run, '')), 40), v_fwd, v_item, left(btrim(coalesce(p_pack, '')), 20), p_qty,
      left(btrim(coalesce(p_unit, '')), 10), left(btrim(coalesce(p_origin, '')), 40), p_received, left(btrim(coalesce(p_party, '')), 60),
      v_profile.id, coalesce(v_profile.display_name, ''), coalesce(v_profile.display_name, ''))
    returning * into v_row;
  else
    update public.qr_slip_manual_lines_v1199c224 set
      slip_date = p_slip_date, dest = v_dest, run = left(btrim(coalesce(p_run, '')), 40), fwd = v_fwd, item = v_item,
      pack = left(btrim(coalesce(p_pack, '')), 20), qty = p_qty, unit = left(btrim(coalesce(p_unit, '')), 10),
      origin = left(btrim(coalesce(p_origin, '')), 40), received_date = p_received, party = left(btrim(coalesce(p_party, '')), 60),
      updated_at = now(), updated_by_name = coalesce(v_profile.display_name, '')
    where id = p_id and deleted_at is null
    returning * into v_row;
    if v_row.id is null then return jsonb_build_object('ok', false, 'message', 'この行は見つかりません（消されたかもしれません）'); end if;
  end if;
  return jsonb_build_object('ok', true, 'line', to_jsonb(v_row));
end
$f$;
revoke all on function public.qr_slip_manual_save_v1199c224(uuid, date, text, text, boolean, text, text, numeric, text, text, date, text) from public, anon;
grant execute on function public.qr_slip_manual_save_v1199c224(uuid, date, text, text, boolean, text, text, numeric, text, text, date, text) to authenticated, service_role;

create or replace function public.qr_slip_manual_delete_v1199c224(p_id uuid)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog','public'
as $f$
declare v_profile public.profiles%rowtype; v_n integer;
begin
  perform public.seika_require_role_v1240(array['admin','worker','clerk']);
  select * into v_profile from public.profiles where id = auth.uid() and active limit 1;
  if v_profile.id is null then raise exception 'ログインが必要です' using errcode = '42501'; end if;
  update public.qr_slip_manual_lines_v1199c224 set deleted_at = now(), deleted_by_name = coalesce(v_profile.display_name, '')
   where id = p_id and deleted_at is null;
  get diagnostics v_n = row_count;
  return jsonb_build_object('ok', v_n > 0);
end
$f$;
revoke all on function public.qr_slip_manual_delete_v1199c224(uuid) from public, anon;
grant execute on function public.qr_slip_manual_delete_v1199c224(uuid) to authenticated, service_role;

select public.seika_mark_sql_applied('096', '096_伝票の手入力の行.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：3行とも「OK」なら成功です
select '手入力の行の表' as 確認項目, case when to_regclass('public.qr_slip_manual_lines_v1199c224') is not null then 'OK' else '要確認' end as 判定
union all select '足す・直す関数', case when to_regprocedure('public.qr_slip_manual_save_v1199c224(uuid,date,text,text,boolean,text,text,numeric,text,text,date,text)') is not null then 'OK' else '要確認' end
union all select '消す関数', case when to_regprocedure('public.qr_slip_manual_delete_v1199c224(uuid)') is not null then 'OK' else '要確認' end;
