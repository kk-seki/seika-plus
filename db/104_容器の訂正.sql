/*
104_容器の訂正.sql（v1.200-c240）

網コンテナ・鉄コンテナ・パレテーナの入れ間違いが多い（平田さん 2026-12-21）。
入庫したあとでも、荷姿（この3つの中で）と容器の種類を直せるようにする。ロット情報にそのまま反映し、訂正の履歴を残す。

1. set_qr_container_v1200c240(qr_key, 荷姿, 種類)：荷姿と容器の種類を直す（管理者・青果社員）。
   ・網コンテナ・鉄コンテナ・パレテーナの間だけ直せる（ダンボールなどとは数え方が違うため）。
   ・「ロット情報訂正」の履歴に「荷姿：A → B / 容器の種類：C → D」を残す（数量は変わらない）。
2. list_container_stock_v1200c238：在庫のロットの一覧（lots）も返すようにする（容器の在庫の画面で直すため）。
在庫・数量は変わりません。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.set_qr_container_v1200c240(p_qr_key text, p_container_type text, p_kind text)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare
  v_me public.profiles;
  v_lot public.qr_lots;
  v_type text := btrim(coalesce(p_container_type, ''));
  v_kind text := nullif(left(btrim(coalesce(p_kind, '')), 40), '');
  v_memo text := '';
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role not in ('admin', 'worker') then
    raise exception '容器を直せるのは、管理者・青果社員です' using errcode = '42501';
  end if;
  select * into v_lot from public.qr_lots where qr_key = p_qr_key and active limit 1 for update;
  if not found then raise exception 'ロットが見つかりません' using errcode = 'P0002'; end if;
  if v_lot.container_type not in ('網コンテナ', '鉄コンテナ', 'パレテーナ') or v_type not in ('網コンテナ', '鉄コンテナ', 'パレテーナ') then
    raise exception '荷姿は、網コンテナ・鉄コンテナ・パレテーナの間だけ直せます' using errcode = '22023';
  end if;
  if v_kind is null then raise exception '容器の種類を選んでください' using errcode = '22023'; end if;
  if v_lot.container_type = v_type and coalesce(v_lot.container_kind, '') = v_kind then
    return jsonb_build_object('ok', true, 'changed', false);
  end if;

  if v_lot.container_type <> v_type then v_memo := '荷姿: ' || v_lot.container_type || ' → ' || v_type; end if;
  if coalesce(v_lot.container_kind, '') <> v_kind then
    v_memo := concat_ws(' / ', nullif(v_memo, ''), '容器の種類: ' || coalesce(nullif(v_lot.container_kind, ''), '未設定') || ' → ' || v_kind);
  end if;

  update public.qr_lots
     set container_type = v_type, container_kind = v_kind,
         container_kind_set_by = v_me.display_name, container_kind_set_at = now()
   where id = v_lot.id;

  insert into public.qr_lot_movements (
    occurred_at, movement_type, lot_id, lot_no, qr_key, item_id, item_name, origin, supplier, cooperative_name,
    qty, unit, storage_location, user_id, user_name, memo, container_type, lot_manage_type, reason, operation_id
  ) values (
    now(), 'ロット情報訂正', v_lot.id, v_lot.lot_no, v_lot.qr_key, v_lot.item_id, v_lot.item_name, v_lot.origin, v_lot.supplier, v_lot.cooperative_name,
    0, v_lot.unit, v_lot.storage_location, coalesce(v_me.legacy_user_id, v_me.id::text), v_me.display_name, v_memo,
    v_type, v_lot.lot_manage_type, '容器の訂正', gen_random_uuid()
  );

  return jsonb_build_object('ok', true, 'changed', true, 'qr_key', v_lot.qr_key, 'memo', v_memo);
end $$;

create or replace function public.list_container_stock_v1200c238(p_from date, p_to date)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare
  v_to date := coalesce(p_to, (now() at time zone 'Asia/Tokyo')::date);
  v_from date := coalesce(p_from, date_trunc('month', v_to)::date);
begin
  perform public.seika_v1144_require_active_profile();
  return jsonb_build_object('ok', true, 'from', v_from, 'to', v_to,
    'stock', coalesce((select jsonb_agg(jsonb_build_object('container_type', t, 'kind', k, 'qty', q, 'lots', n) order by t, k)
       from (select l.container_type t, coalesce(nullif(btrim(l.container_kind), ''), '未設定') k, sum(l.current_qty) q, count(*) n
               from public.qr_lots l
              where l.active and coalesce(l.current_qty, 0) > 0 and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
              group by 1, 2) s), '[]'::jsonb),
    'out', coalesce((select jsonb_agg(jsonb_build_object('container_type', t, 'kind', k, 'destination', d, 'qty', q) order by t, k, q desc)
       from (select l.container_type t, coalesce(nullif(btrim(l.container_kind), ''), '未設定') k, coalesce(nullif(btrim(m.destination), ''), '（出庫先なし）') d, sum(m.qty) q
               from public.qr_lot_movements m join public.qr_lots l on l.id = m.lot_id
              where m.movement_type = '出庫' and m.cancelled_at is null and m.reversed_operation_id is null
                and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
                and (m.occurred_at at time zone 'Asia/Tokyo')::date between v_from and v_to
              group by 1, 2, 3) o), '[]'::jsonb),
    'unset', coalesce((select jsonb_agg(jsonb_build_object('qr_key', l.qr_key, 'lot_no', l.lot_no, 'item_name', l.item_name,
         'container_type', l.container_type, 'qty', l.current_qty, 'received_date', l.received_date, 'supplier', l.supplier)
         order by l.container_type, l.received_date)
       from public.qr_lots l
      where l.active and coalesce(l.current_qty, 0) > 0 and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
        and nullif(btrim(l.container_kind), '') is null), '[]'::jsonb),
    'lots', coalesce((select jsonb_agg(jsonb_build_object('qr_key', l.qr_key, 'lot_no', l.lot_no, 'item_name', l.item_name,
         'container_type', l.container_type, 'kind', nullif(btrim(l.container_kind), ''), 'qty', l.current_qty,
         'received_date', l.received_date, 'supplier', l.supplier)
         order by l.container_type, l.received_date desc, l.item_name)
       from public.qr_lots l
      where l.active and coalesce(l.current_qty, 0) > 0 and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')), '[]'::jsonb));
end $$;

revoke all on function public.set_qr_container_v1200c240(text, text, text) from public, anon;
grant execute on function public.set_qr_container_v1200c240(text, text, text) to authenticated, service_role;

select public.seika_mark_sql_applied('104', '104_容器の訂正.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：在庫の網コンテナ・鉄コンテナ・パレテーナのロット数
select container_type as 荷姿, count(*) as ロット, sum(current_qty) as 基数
  from public.qr_lots where active and coalesce(current_qty, 0) > 0 and container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ') group by 1 order by 1;
