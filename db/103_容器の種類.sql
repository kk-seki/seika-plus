/*
103_容器の種類.sql（v1.200-c238）

QR入庫で、網コンテナ・鉄コンテナ・パレテーナのときは「容器の種類」（持ち主・メーカー）を入れる（平田さん 2026-12-21）。
・網コンテナ：青紫せき／オレンジせき／新オレンジせき／新シルバーせき／日建せき／WAKO／その他（記入）
・鉄コンテナ：せき／ニチノウ／ASIR／丸米／JAようてい／JAめまんべつ／その他（記入）
・パレテーナ：せき／ニチノウ／その他（記入）
容器の在庫（中身が入っているものだけ）と、期間ごとの出庫先別の数を見られるようにする。

1. qr_lots に container_kind（容器の種類）・container_kind_set_by・container_kind_set_at を足す。今あるロットは空（未設定）。
2. create_qr_lot_v185：入庫のとき container_kind も保存する（ほかは今までと同じ）。
3. set_qr_container_kind_v1200c238(qr_key, 種類)：あとから容器の種類を入れる・直す（管理者・青果社員）。
4. list_container_stock_v1200c238(p_from, p_to)：容器ごと・種類ごとの「石岡にある（中身入り）」と「期間の出庫先別」、種類が未設定の在庫ロット。
在庫・数量は変わりません。何度実行しても同じ結果になります。
*/
begin;

alter table public.qr_lots add column if not exists container_kind text;
alter table public.qr_lots add column if not exists container_kind_set_by text;
alter table public.qr_lots add column if not exists container_kind_set_at timestamptz;

create or replace function public.create_qr_lot_v185(p_lot jsonb, p_operation_id uuid, p_device_meta jsonb DEFAULT '{}'::jsonb, p_operation_meta jsonb DEFAULT '{}'::jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO 'public', 'pg_temp'
AS $function$
declare
  v_lot public.qr_lots%rowtype;
  v_move public.qr_lot_movements%rowtype;
  v_qty numeric;
  v_user_id text;
  v_user_name text;
begin
  perform public.seika_require_role_v1240('{admin,worker}'::text[]);
  if p_operation_id is null then
    raise exception 'operation_id は必須です' using errcode = '22023';
  end if;

  select * into v_move
  from public.qr_lot_movements
  where operation_id = p_operation_id;

  if found then
    select * into v_lot from public.qr_lots where id = v_move.lot_id;
    if v_move.movement_type <> '入庫'
       or v_lot.qr_key is distinct from p_lot ->> 'qr_key' then
      raise exception '操作IDが別の処理で使用されています' using errcode = '23505';
    end if;
    return jsonb_build_object('ok', true, 'idempotent', true, 'lot', to_jsonb(v_lot));
  end if;

  v_qty := nullif(p_lot ->> 'received_qty', '')::numeric;
  if nullif(btrim(p_lot ->> 'qr_key'), '') is null
     or nullif(btrim(p_lot ->> 'item_name'), '') is null
     or v_qty is null or v_qty <= 0 then
    raise exception 'QRキー、品名、入庫数量は必須です' using errcode = '22023';
  end if;

  v_user_id := nullif(p_lot ->> 'user_id', '');
  v_user_name := nullif(p_lot ->> 'user_name', '');
  if v_user_id is null or v_user_name is null then
    raise exception '利用者情報を確認できません' using errcode = '22023';
  end if;

  insert into public.qr_lots (
    lot_no, qr_key, item_id, item_name, origin, supplier,
    received_date, received_qty, current_qty, unit, storage_location,
    status, user_id, user_name, memo, active, container_type,
    lot_manage_type, quantity_label, pack_weight, total_weight,
    current_weight, weight_status, purchase_staff, cooperative_name,
    container_kind, container_kind_set_by, container_kind_set_at
  ) values (
    p_lot ->> 'lot_no', p_lot ->> 'qr_key', nullif(p_lot ->> 'item_id', ''),
    p_lot ->> 'item_name', nullif(p_lot ->> 'origin', ''),
    nullif(p_lot ->> 'supplier', ''), nullif(p_lot ->> 'received_date', '')::date,
    v_qty, v_qty, p_lot ->> 'unit', nullif(p_lot ->> 'storage_location', ''),
    '在庫あり', v_user_id, v_user_name, nullif(p_lot ->> 'memo', ''), true,
    p_lot ->> 'container_type', p_lot ->> 'lot_manage_type',
    p_lot ->> 'quantity_label', nullif(p_lot ->> 'pack_weight', ''),
    nullif(p_lot ->> 'total_weight', '')::numeric,
    nullif(p_lot ->> 'current_weight', '')::numeric,
    p_lot ->> 'weight_status', nullif(p_lot ->> 'purchase_staff', ''),
    nullif(p_lot ->> 'cooperative_name', ''),
    nullif(left(btrim(coalesce(p_lot ->> 'container_kind', '')), 40), ''),
    case when nullif(btrim(coalesce(p_lot ->> 'container_kind', '')), '') is not null then v_user_name end,
    case when nullif(btrim(coalesce(p_lot ->> 'container_kind', '')), '') is not null then now() end
  ) returning * into v_lot;

  insert into public.qr_lot_movements (
    occurred_at, movement_type, lot_id, lot_no, qr_key, item_id, item_name,
    origin, supplier, cooperative_name, qty, unit, storage_location,
    user_id, user_name, memo, container_type, lot_manage_type, weight,
    before_quantity, after_quantity, before_weight, after_weight,
    weight_status, reason, operation_id, device_meta, operation_meta
  ) values (
    now(), '入庫', v_lot.id, v_lot.lot_no, v_lot.qr_key, v_lot.item_id,
    v_lot.item_name, v_lot.origin, v_lot.supplier, v_lot.cooperative_name,
    v_qty, v_lot.unit, v_lot.storage_location, v_user_id, v_user_name,
    case when nullif(v_lot.purchase_staff, '') is not null
      then '仕入れ担当者：' || v_lot.purchase_staff else 'QR入庫' end,
    v_lot.container_type, v_lot.lot_manage_type, v_lot.current_weight,
    0, v_lot.current_qty, 0, v_lot.current_weight, v_lot.weight_status,
    'QR入庫', p_operation_id, coalesce(p_device_meta, '{}'::jsonb),
    coalesce(p_operation_meta, '{}'::jsonb)
  );

  return jsonb_build_object('ok', true, 'idempotent', false, 'lot', to_jsonb(v_lot));
end;
$function$;

create or replace function public.set_qr_container_kind_v1200c238(p_qr_key text, p_kind text)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare v_me public.profiles; v_lot public.qr_lots; v_kind text := nullif(left(btrim(coalesce(p_kind, '')), 40), '');
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role not in ('admin', 'worker') then
    raise exception '容器の種類を直せるのは、管理者・青果社員です' using errcode = '42501';
  end if;
  select * into v_lot from public.qr_lots where qr_key = p_qr_key and active limit 1;
  if not found then raise exception 'ロットが見つかりません' using errcode = 'P0002'; end if;
  if v_lot.container_type not in ('網コンテナ', '鉄コンテナ', 'パレテーナ') then
    raise exception '容器の種類は、網コンテナ・鉄コンテナ・パレテーナのロットだけに入れられます' using errcode = '22023';
  end if;
  if v_kind is null then raise exception '容器の種類を選んでください' using errcode = '22023'; end if;
  update public.qr_lots set container_kind = v_kind, container_kind_set_by = v_me.display_name, container_kind_set_at = now()
   where id = v_lot.id;
  return jsonb_build_object('ok', true, 'qr_key', v_lot.qr_key, 'container_kind', v_kind, 'before', v_lot.container_kind);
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
        and nullif(btrim(l.container_kind), '') is null), '[]'::jsonb));
end $$;

revoke all on function public.set_qr_container_kind_v1200c238(text, text) from public, anon;
revoke all on function public.list_container_stock_v1200c238(date, date) from public, anon;
grant execute on function public.set_qr_container_kind_v1200c238(text, text) to authenticated, service_role;
grant execute on function public.list_container_stock_v1200c238(date, date) to authenticated, service_role;

select public.seika_mark_sql_applied('103', '103_容器の種類.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：容器の種類が未設定の在庫ロット（あとから入れる）
select container_type as 容器, count(*) as 未設定のロット, sum(current_qty) as 基数
  from public.qr_lots where active and coalesce(current_qty, 0) > 0 and container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
   and nullif(btrim(container_kind), '') is null group by 1 order by 1;
