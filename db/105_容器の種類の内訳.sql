/*
105_容器の種類の内訳.sql（v1.200-c242）

1つのロットに、容器の種類が混ざっていることがある（例：網コンテナ 10基 = 青紫せき 6基 ＋ オレンジせき 4基。平田さん 2026-12-21）。
・入庫で、種類ごとの基数（内訳）を入れられるようにする（合計 = 入庫数）。
・内訳のあるロットを出庫・廃棄するときは、種類ごとの基数を入れる（出庫の記録に内訳を残す）。
・容器の在庫（種類ごとの残り・期間の出庫先別）は、内訳から数える。
  内訳のない減り方（棚卸し・調整など）は、残りの多い種類から引いて、合計がロットの残数と合うようにする。

1. qr_lots.container_kinds（入庫の内訳 [{kind, qty}]）、qr_lot_movements.container_kinds（出庫・廃棄の内訳）を足す。
2. create_qr_lot_v185：入庫のとき内訳も保存する。
3. set_qr_container_v1200c242(qr_key, 荷姿, 内訳)：荷姿と種類（1つでも複数でも）を直す（管理者・青果社員）。「ロット情報訂正」の履歴を残す。
4. record_container_out_v1200c242(qr_key, 内訳)：いま登録した出庫・廃棄に内訳を付ける（10分以内・数量が合うもの）。
5. seika_lot_kinds_v1200c242(lot_id)：種類ごとの残り。list_container_stock_v1200c238 をこれで数えるようにする。
在庫・数量は変わりません。何度実行しても同じ結果になります。
*/
begin;

alter table public.qr_lots add column if not exists container_kinds jsonb;
alter table public.qr_lot_movements add column if not exists container_kinds jsonb;

-- 内訳を正しい形にする（種類名あり・基数>0 だけ。同じ種類はまとめる）
create or replace function public.seika_norm_kinds_v1200c242(p jsonb)
returns jsonb language sql immutable
set search_path to ''
as $$
  select coalesce(jsonb_agg(jsonb_build_object('kind', k, 'qty', q) order by o), '[]'::jsonb)
    from (select left(btrim(e ->> 'kind'), 40) k, sum((e ->> 'qty')::numeric) q, min(n) o
            from jsonb_array_elements(case when jsonb_typeof(p) = 'array' then p else '[]'::jsonb end) with ordinality t(e, n)
           where coalesce(btrim(e ->> 'kind'), '') <> '' and coalesce(e ->> 'qty', '') ~ '^[0-9]+(\.[0-9]+)?$' and (e ->> 'qty')::numeric > 0
           group by 1) x
$$;
create or replace function public.seika_kinds_text_v1200c242(p jsonb)
returns text language sql immutable
set search_path to ''
as $$
  select string_agg((e ->> 'kind') || trim_scale((e ->> 'qty')::numeric)::text, '・')
    from jsonb_array_elements(coalesce(p, '[]'::jsonb)) e
$$;

-- 種類ごとの残り（合計はロットの残数と同じ）
create or replace function public.seika_lot_kinds_v1200c242(p_lot_id uuid)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare
  v_lot public.qr_lots;
  v_rem jsonb := '{}'::jsonb;
  v_order text[] := '{}';
  r record;
  v_total numeric := 0;
  v_extra numeric;
  v_k text;
  v_take numeric;
begin
  select * into v_lot from public.qr_lots where id = p_lot_id;
  if not found then return '[]'::jsonb; end if;
  if v_lot.container_kinds is null or jsonb_array_length(v_lot.container_kinds) < 2 then
    return jsonb_build_array(jsonb_build_object('kind', coalesce(nullif(btrim(v_lot.container_kind), ''), '未設定'), 'qty', greatest(coalesce(v_lot.current_qty, 0), 0)));
  end if;
  for r in select e ->> 'kind' k, (e ->> 'qty')::numeric q from jsonb_array_elements(v_lot.container_kinds) e loop
    v_rem := v_rem || jsonb_build_object(r.k, coalesce((v_rem ->> r.k)::numeric, 0) + r.q);
    if not r.k = any(v_order) then v_order := v_order || r.k; end if;
  end loop;
  -- 出庫・廃棄の内訳を引く（取り消したものは除く）
  for r in select e ->> 'kind' k, sum((e ->> 'qty')::numeric) q
             from public.qr_lot_movements m, jsonb_array_elements(m.container_kinds) e
            where m.lot_id = p_lot_id and m.container_kinds is not null and m.cancelled_at is null and m.reversed_operation_id is null
            group by 1 loop
    if v_rem ? r.k then v_rem := v_rem || jsonb_build_object(r.k, greatest((v_rem ->> r.k)::numeric - r.q, 0)); end if;
  end loop;
  select coalesce(sum(value::numeric), 0) into v_total from jsonb_each_text(v_rem);
  v_extra := v_total - greatest(coalesce(v_lot.current_qty, 0), 0);
  -- 内訳のない減り方は、残りの多い種類から引く
  while v_extra > 0 loop
    select key into v_k from jsonb_each_text(v_rem) where value::numeric > 0 order by value::numeric desc, key limit 1;
    exit when v_k is null;
    v_take := least(v_extra, (v_rem ->> v_k)::numeric);
    v_rem := v_rem || jsonb_build_object(v_k, (v_rem ->> v_k)::numeric - v_take);
    v_extra := v_extra - v_take;
  end loop;
  -- 残数の方が多い（返品・調整増など）ときは、最初の種類に足す
  if v_extra < 0 then v_rem := v_rem || jsonb_build_object(v_order[1], (v_rem ->> v_order[1])::numeric - v_extra); end if;
  return (select coalesce(jsonb_agg(jsonb_build_object('kind', k, 'qty', (v_rem ->> k)::numeric) order by n), '[]'::jsonb)
            from unnest(v_order) with ordinality u(k, n));
end $$;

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
  v_kinds jsonb;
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

  -- c242：容器の種類の内訳（2種類以上・合計が入庫数のときだけ）
  v_kinds := public.seika_norm_kinds_v1200c242(p_lot -> 'container_kinds');
  if jsonb_array_length(v_kinds) < 2 or (select sum((e ->> 'qty')::numeric) from jsonb_array_elements(v_kinds) e) <> v_qty then
    v_kinds := null;
  end if;

  insert into public.qr_lots (
    lot_no, qr_key, item_id, item_name, origin, supplier,
    received_date, received_qty, current_qty, unit, storage_location,
    status, user_id, user_name, memo, active, container_type,
    lot_manage_type, quantity_label, pack_weight, total_weight,
    current_weight, weight_status, purchase_staff, cooperative_name,
    container_kind, container_kind_set_by, container_kind_set_at, container_kinds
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
    coalesce(public.seika_kinds_text_v1200c242(v_kinds), nullif(left(btrim(coalesce(p_lot ->> 'container_kind', '')), 40), '')),
    case when v_kinds is not null or nullif(btrim(coalesce(p_lot ->> 'container_kind', '')), '') is not null then v_user_name end,
    case when v_kinds is not null or nullif(btrim(coalesce(p_lot ->> 'container_kind', '')), '') is not null then now() end,
    v_kinds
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

create or replace function public.set_qr_container_v1200c242(p_qr_key text, p_container_type text, p_kinds jsonb)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare
  v_me public.profiles;
  v_lot public.qr_lots;
  v_type text := btrim(coalesce(p_container_type, ''));
  v_kinds jsonb := public.seika_norm_kinds_v1200c242(p_kinds);
  v_text text;
  v_memo text := '';
  v_old text;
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
  if jsonb_array_length(v_kinds) = 0 then raise exception '容器の種類を選んでください' using errcode = '22023'; end if;
  if jsonb_array_length(v_kinds) >= 2 then
    if (select sum((e ->> 'qty')::numeric) from jsonb_array_elements(v_kinds) e) <> v_lot.received_qty then
      raise exception '種類ごとの基数の合計を、入庫数（%基）と同じにしてください', v_lot.received_qty using errcode = '22023';
    end if;
    v_text := public.seika_kinds_text_v1200c242(v_kinds);
  else
    v_text := v_kinds -> 0 ->> 'kind'; v_kinds := null;
  end if;
  v_old := coalesce(nullif(v_lot.container_kind, ''), '未設定');
  if v_lot.container_type = v_type and v_old = v_text and coalesce(v_lot.container_kinds, 'null'::jsonb) = coalesce(v_kinds, 'null'::jsonb) then
    return jsonb_build_object('ok', true, 'changed', false);
  end if;
  if v_lot.container_type <> v_type then v_memo := '荷姿: ' || v_lot.container_type || ' → ' || v_type; end if;
  if v_old <> v_text then v_memo := concat_ws(' / ', nullif(v_memo, ''), '容器の種類: ' || v_old || ' → ' || v_text); end if;

  update public.qr_lots
     set container_type = v_type, container_kind = v_text, container_kinds = v_kinds,
         container_kind_set_by = v_me.display_name, container_kind_set_at = now()
   where id = v_lot.id;

  insert into public.qr_lot_movements (
    occurred_at, movement_type, lot_id, lot_no, qr_key, item_id, item_name, origin, supplier, cooperative_name,
    qty, unit, storage_location, user_id, user_name, memo, container_type, lot_manage_type, reason, operation_id
  ) values (
    now(), 'ロット情報訂正', v_lot.id, v_lot.lot_no, v_lot.qr_key, v_lot.item_id, v_lot.item_name, v_lot.origin, v_lot.supplier, v_lot.cooperative_name,
    0, v_lot.unit, v_lot.storage_location, coalesce(v_me.legacy_user_id, v_me.id::text), v_me.display_name, nullif(v_memo, ''),
    v_type, v_lot.lot_manage_type, '容器の訂正', gen_random_uuid()
  );
  return jsonb_build_object('ok', true, 'changed', true, 'qr_key', v_lot.qr_key, 'container_kind', v_text, 'memo', v_memo);
end $$;

create or replace function public.record_container_out_v1200c242(p_qr_key text, p_kinds jsonb)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare
  v_me public.profiles;
  v_lot public.qr_lots;
  v_kinds jsonb := public.seika_norm_kinds_v1200c242(p_kinds);
  v_sum numeric;
  v_id uuid;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role not in ('admin', 'worker', 'clerk') then raise exception '権限がありません' using errcode = '42501'; end if;
  select * into v_lot from public.qr_lots where qr_key = p_qr_key and active limit 1;
  if not found then raise exception 'ロットが見つかりません' using errcode = 'P0002'; end if;
  select sum((e ->> 'qty')::numeric) into v_sum from jsonb_array_elements(v_kinds) e;
  if coalesce(v_sum, 0) <= 0 then raise exception '種類ごとの基数を入れてください' using errcode = '22023'; end if;
  select m.id into v_id from public.qr_lot_movements m
   where m.lot_id = v_lot.id and m.movement_type in ('出庫', '廃棄', '出庫・調整減') and m.container_kinds is null
     and m.cancelled_at is null and m.occurred_at > now() - interval '10 minutes' and m.qty = v_sum
   order by m.occurred_at desc limit 1;
  if v_id is null then return jsonb_build_object('ok', true, 'found', false); end if;
  update public.qr_lot_movements set container_kinds = v_kinds where id = v_id;
  return jsonb_build_object('ok', true, 'found', true, 'movement_id', v_id);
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
  return (
  with lots as (
    select l.*, public.seika_lot_kinds_v1200c242(l.id) rem
      from public.qr_lots l
     where l.active and coalesce(l.current_qty, 0) > 0 and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
  ), per as (
    select l.container_type t, e ->> 'kind' k, (e ->> 'qty')::numeric q, l.id from lots l, jsonb_array_elements(l.rem) e where (e ->> 'qty')::numeric > 0
  ), outs as (
    select l.container_type t,
           case when m.container_kinds is not null then e.value ->> 'kind'
                when l.container_kinds is not null and jsonb_array_length(l.container_kinds) >= 2 then '（混在・内訳なし）'
                else coalesce(nullif(btrim(l.container_kind), ''), '未設定') end k,
           coalesce(nullif(btrim(m.destination), ''), '（出庫先なし）') d,
           case when m.container_kinds is not null then (e.value ->> 'qty')::numeric else m.qty end q
      from public.qr_lot_movements m
      join public.qr_lots l on l.id = m.lot_id
      left join lateral jsonb_array_elements(m.container_kinds) e(value) on true
     where m.movement_type = '出庫' and m.cancelled_at is null and m.reversed_operation_id is null
       and l.container_type in ('網コンテナ', '鉄コンテナ', 'パレテーナ')
       and (m.occurred_at at time zone 'Asia/Tokyo')::date between v_from and v_to
  )
  select jsonb_build_object('ok', true, 'from', v_from, 'to', v_to,
    'stock', coalesce((select jsonb_agg(jsonb_build_object('container_type', t, 'kind', k, 'qty', q, 'lots', n) order by t, k)
       from (select t, k, sum(q) q, count(distinct id) n from per group by 1, 2) s), '[]'::jsonb),
    'out', coalesce((select jsonb_agg(jsonb_build_object('container_type', t, 'kind', k, 'destination', d, 'qty', q) order by t, k, q desc)
       from (select t, k, d, sum(q) q from outs group by 1, 2, 3) o), '[]'::jsonb),
    'unset', coalesce((select jsonb_agg(jsonb_build_object('qr_key', l.qr_key, 'lot_no', l.lot_no, 'item_name', l.item_name,
         'container_type', l.container_type, 'qty', l.current_qty, 'received_date', l.received_date, 'supplier', l.supplier)
         order by l.container_type, l.received_date)
       from lots l where nullif(btrim(l.container_kind), '') is null), '[]'::jsonb),
    'lots', coalesce((select jsonb_agg(jsonb_build_object('qr_key', l.qr_key, 'lot_no', l.lot_no, 'item_name', l.item_name,
         'container_type', l.container_type, 'kind', nullif(btrim(l.container_kind), ''), 'kinds', l.container_kinds, 'remaining', l.rem,
         'qty', l.current_qty, 'received_qty', l.received_qty, 'received_date', l.received_date, 'supplier', l.supplier)
         order by l.container_type, l.received_date desc, l.item_name)
       from lots l), '[]'::jsonb))
  );
end $$;

revoke all on function public.set_qr_container_v1200c242(text, text, jsonb) from public, anon;
revoke all on function public.record_container_out_v1200c242(text, jsonb) from public, anon;
revoke all on function public.seika_lot_kinds_v1200c242(uuid) from public, anon;
grant execute on function public.set_qr_container_v1200c242(text, text, jsonb) to authenticated, service_role;
grant execute on function public.record_container_out_v1200c242(text, jsonb) to authenticated, service_role;
grant execute on function public.seika_lot_kinds_v1200c242(uuid) to authenticated, service_role;

select public.seika_mark_sql_applied('105', '105_容器の種類の内訳.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：関数ができていること
select proname as 関数 from pg_proc where proname in ('set_qr_container_v1200c242', 'record_container_out_v1200c242', 'seika_lot_kinds_v1200c242') order by 1;
