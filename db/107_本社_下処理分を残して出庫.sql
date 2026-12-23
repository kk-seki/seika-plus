/*
107_本社_下処理分を残して出庫.sql（v1.200-c245）

本社で、下処理の日報（まだ確定していない）で使った原料ロットを、先に「原料出し」などで出庫してしまい、
下処理を確定できなくなった（2026-12-23）。再発を防ぐ。

1. hq_outbound_v1500（画面が使う出庫）・hq_outbound_v1400：出庫できるのは「在庫 − まだ確定していない下処理で使う分」まで。
   超えるときは「下処理で○使う予定（未確定）です。出庫できるのは○までです」と止める。
2. hq_lot_prep_reserved_v1200c245(lot_id)：そのロットを使う、まだ確定していない下処理（日付・品目・数量）と、出庫できる数を返す（画面の注意用）。
在庫は変わりません。何度実行しても同じ結果になります。
*/
begin;

CREATE OR REPLACE FUNCTION public.hq_outbound_v1400(p_operation_id uuid, p_lot_id uuid, p_qty numeric, p_destination text, p_memo text DEFAULT NULL::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare v public.profiles; l public.hq_lots_v1400%rowtype; v_after numeric; v_free numeric;
begin
  v := public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  if exists (select 1 from public.hq_lot_movements_v1400 where operation_id = p_operation_id) then
    return jsonb_build_object('ok', true, 'already', true);
  end if;
  if not exists (select 1 from public.hq_destinations_v1400 where name = p_destination and active) then
    raise exception '出庫先を選んでください';
  end if;
  select * into l from public.hq_lots_v1400 where id = p_lot_id for update;
  if not found then raise exception '原料が見つかりません'; end if;
  if l.status = '入荷待ち' then raise exception 'まだ受け入れが確定していません。先に品質評価と確定をしてください'; end if;
  if l.status not in ('在庫あり') then raise exception 'この原料は在庫がありません'; end if;
  if coalesce(p_qty,0) <= 0 then raise exception '数量を入れてください'; end if;
  if p_qty > l.current_qty then raise exception '在庫（%）より多くは出庫できません', l.current_qty || l.unit; end if;
  /* c245：まだ確定していない下処理で使う分は残す */
  v_free := greatest(coalesce(public.hq_c117_available_qty(l.id, null), l.current_qty), 0);
  if p_qty > v_free then
    raise exception '下処理で %（まだ確定していない日報）使う予定です。出庫できるのは % までです。', (l.current_qty - v_free) || l.unit, v_free || l.unit;
  end if;
  v_after := l.current_qty - p_qty;
  update public.hq_lots_v1400 set current_qty = v_after, status = case when v_after > 0 then '在庫あり' else '在庫なし' end, updated_at = now()
  where id = l.id;
  insert into public.hq_lot_movements_v1400(operation_id, lot_id, movement_type, qty, unit, before_qty, after_qty, destination, memo, item_name, lot_no, user_id, user_name)
  values (p_operation_id, l.id, '出庫', p_qty, l.unit, l.current_qty, v_after, p_destination, p_memo, l.item_name, l.lot_no, v.id, v.display_name);
  return jsonb_build_object('ok', true, 'after_qty', v_after);
end $function$;

CREATE OR REPLACE FUNCTION public.hq_outbound_v1500(p_operation_id uuid, p_lot_id uuid, p_qty numeric, p_destination text, p_memo text DEFAULT NULL::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare v public.profiles; l public.hq_lots_v1400%rowtype; v_after numeric; v_on boolean; v_free numeric;
begin
  v_on := public.hq_setting_on_v1500('stage2_stock');
  if p_destination = '原料出し' then
    v := public.hq_actor_v1400(case when v_on then array['admin','hq_worker','hq_receiver'] else array['admin','hq_worker','hq_receiver','hq_prep'] end);
  else
    if v_on then raise exception '下処理で使う原料は、下処理の確定で在庫から減ります（使用出庫は使いません）'; end if;
    v := public.hq_actor_v1400(array['admin','hq_worker','hq_prep','hq_receiver']);
  end if;
  if exists (select 1 from public.hq_lot_movements_v1400 where operation_id = p_operation_id) then
    return jsonb_build_object('ok', true, 'already', true);
  end if;
  if not exists (select 1 from public.hq_destinations_v1400 where name = p_destination and active) then
    raise exception '出庫先を選んでください';
  end if;
  select * into l from public.hq_lots_v1400 where id = p_lot_id for update;
  if not found then raise exception '原料が見つかりません'; end if;
  if l.status = '入荷待ち' then raise exception 'まだ受け入れが確定していません。先に品質評価と確定をしてください'; end if;
  if l.status <> '在庫あり' then raise exception 'この原料は在庫がありません'; end if;
  if coalesce(p_qty,0) <= 0 then raise exception '数量を入れてください'; end if;
  if p_qty > l.current_qty then raise exception '在庫（%）より多くは出庫できません', l.current_qty || l.unit; end if;
  /* c245：まだ確定していない下処理で使う分は残す */
  v_free := greatest(coalesce(public.hq_c117_available_qty(l.id, null), l.current_qty), 0);
  if p_qty > v_free then
    raise exception '下処理で %（まだ確定していない日報）使う予定です。出庫できるのは % までです。', (l.current_qty - v_free) || l.unit, v_free || l.unit;
  end if;
  v_after := l.current_qty - p_qty;
  update public.hq_lots_v1400 set current_qty = v_after, status = case when v_after > 0 then '在庫あり' else '在庫なし' end, updated_at = now()
  where id = l.id;
  insert into public.hq_lot_movements_v1400(operation_id, lot_id, movement_type, qty, unit, before_qty, after_qty, destination, memo, item_name, lot_no, user_id, user_name)
  values (p_operation_id, l.id, '出庫', p_qty, l.unit, l.current_qty, v_after, p_destination, p_memo, l.item_name, l.lot_no, v.id, v.display_name);
  return jsonb_build_object('ok', true, 'after_qty', v_after);
end $function$;

create or replace function public.hq_lot_prep_reserved_v1200c245(p_lot_id uuid)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare l public.hq_lots_v1400;
begin
  perform public.seika_v1144_require_active_profile();
  select * into l from public.hq_lots_v1400 where id = p_lot_id;
  if not found then return jsonb_build_object('ok', false); end if;
  return jsonb_build_object('ok', true, 'unit', l.unit, 'current_qty', l.current_qty,
    'free_qty', greatest(coalesce(public.hq_c117_available_qty(l.id, null), l.current_qty), 0),
    'works', coalesce((select jsonb_agg(jsonb_build_object('work_id', w.id, 'work_date', w.work_date, 'item', coalesce(w.product_name, w.raw_item_name), 'qty', m.qty) order by w.work_date, w.started_at)
       from public.hq_work_materials_v1500 m join public.hq_works_v1500 w on w.id = m.work_id
      where m.lot_id = l.id and w.kind = '下処理' and w.confirm_status = '未確定' and w.status <> '取消' and coalesce(m.qty, 0) > 0), '[]'::jsonb));
end $$;

revoke all on function public.hq_lot_prep_reserved_v1200c245(uuid) from public, anon;
grant execute on function public.hq_lot_prep_reserved_v1200c245(uuid) to authenticated, service_role;

select public.seika_mark_sql_applied('107', '107_本社_下処理分を残して出庫.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：関数ができていること
select proname as 関数 from pg_proc where proname = 'hq_lot_prep_reserved_v1200c245';
