/*
106_トリミング廃棄の単価を手で入れる.sql（v1.200-c244）

トリミング廃棄（製造日報の廃棄）にも、QR廃棄と同じように単価（円/kg）を手で入れられるようにする（平田さん 2026-12-22）。
仕入れ価格表にその週の価格がなく「金額未計算」のままになるのを、管理者・営業・事務が直せるようにするため。

1. set_trimming_lot_price_v1200c244(原料ロットの行, 単価, 理由)：日報の原料ロットの単価を手入力にする。
   廃棄金額（廃棄一覧・廃棄報告書）と、その日報の原料コストが一緒に直る。
2. seika_reprice_trimming_job_v1620：仕入れ価格表から計算し直すとき、価格表に価格がなければ手入力の単価を残す。
   （価格表に価格があるときは、QR廃棄と同じく価格表の単価にする）
3. 単価を直せる人に青果社員を加える（トリミング廃棄・QR廃棄とも。これまでは管理者・営業・事務）。
在庫は変わりません。何度実行しても同じ結果になります。
*/
begin;

CREATE OR REPLACE FUNCTION public.seika_reprice_trimming_job_v1620(p_job_id uuid)
 RETURNS void
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare r record; v jsonb; v_price numeric; v_cost numeric := 0; v_all boolean := true; v_types text[] := array[]::text[];
  v_input numeric; v_work date; v_type text; v_reason text; v_src text; v_week date; v_cnt integer;
begin
  select work_date, input_weight_kg into v_work, v_input from public.trimming_jobs where id = p_job_id;
  if not found then return; end if;
  for r in
    select l.qr_key, btrim(coalesce(l.item_name,'')) as item_name, l.origin, l.supplier, l.used_weight_kg,
           coalesce(q.received_date, v_work) as ref_date,
           l.purchase_price_yen_per_kg old_price, l.price_match_type old_type, l.price_match_reason old_reason,
           l.purchase_price_week_start old_week, l.price_source_supplier old_src
    from public.trimming_job_lots l left join public.qr_lots q on q.qr_key = l.qr_key
    where l.trimming_job_id = p_job_id
  loop
    v := public.resolve_trimming_purchase_price_v1117(r.item_name, r.origin, r.supplier, r.ref_date);
    v_price := nullif(v->>'price_yen_per_kg','')::numeric;
    v_type := coalesce(v->>'match_type','未計算'); v_reason := coalesce(v->>'match_reason',''); v_src := coalesce(v->>'source_supplier','');
    v_week := nullif(v->>'source_week_start','')::date; v_cnt := coalesce(nullif(v->>'average_count','')::integer,0);
    if coalesce(v_price,0) <= 0 and not exists (
      select 1 from public.purchase_prices pp
      where btrim(pp.item_name) = any(public.seika_item_name_group_v1200(r.item_name)) and pp.week_start <= public.trimming_week_start(r.ref_date)
    ) then
      with oldest as (
        select distinct on (pp.price_type, pp.origin, public.trimming_normalize_supplier_v1117(pp.supplier)) pp.price_yen_per_kg, pp.week_start
        from public.purchase_prices pp
        where btrim(pp.item_name) = any(public.seika_item_name_group_v1200(r.item_name))
        order by pp.price_type, pp.origin, public.trimming_normalize_supplier_v1117(pp.supplier), pp.week_start asc, pp.updated_at desc
      )
      select round(avg(price_yen_per_kg),0), count(*), min(week_start) into v_price, v_cnt, v_week from oldest;
      if coalesce(v_price,0) > 0 then
        v_type := '同一品目平均（登録前の入荷）';
        v_reason := concat('入荷日', r.ref_date::text, 'の週以前に登録価格が無いため、最も古い登録価格', v_cnt, '件を平均して四捨五入');
        v_src := '同一品目平均';
      else
        v_price := null;
      end if;
    end if;
    /* c244：価格表に価格がないときは、手で入れた単価を残す */
    if coalesce(v_price,0) <= 0 and r.old_type = '手入力' and coalesce(r.old_price,0) > 0 then
      v_price := r.old_price; v_type := r.old_type; v_reason := coalesce(r.old_reason,''); v_src := coalesce(r.old_src,'手入力'); v_week := r.old_week; v_cnt := 0;
    end if;
    if coalesce(v_price,0) > 0 then v_cost := v_cost + coalesce(r.used_weight_kg,0) * v_price;
    else v_all := false; v_price := null; end if;
    update public.trimming_job_lots
       set purchase_price_yen_per_kg = v_price,
           purchase_price_week_start = v_week,
           price_match_type = v_type,
           price_match_reason = v_reason,
           price_source_supplier = v_src,
           price_average_count = v_cnt
     where trimming_job_id = p_job_id and qr_key = r.qr_key;
    v_types := v_types || v_type;
  end loop;
  update public.trimming_jobs
     set purchase_price_yen_per_kg = case when v_all and coalesce(v_input,0) > 0 then round(v_cost / v_input, 2) end,
         input_cost_yen = case when v_all then round(v_cost, 0) end,
         price_match_summary = (select string_agg(distinct t, ' / ') from unnest(v_types) t),
         updated_at = pg_catalog.now()
   where id = p_job_id;
end;
$function$;

CREATE OR REPLACE FUNCTION public.recalculate_qr_waste_price_v1162(p_movement_id uuid, p_manual_unit_price numeric DEFAULT NULL::numeric, p_reason text DEFAULT '仕入価格表から再計算'::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_profile public.profiles%rowtype;
  v_move public.qr_lot_movements%rowtype;
  v_lot public.qr_lots%rowtype;
  v_price jsonb;
  v_found boolean:=false;
  v_unit numeric;
  v_amount numeric;
  v_weight numeric;
  v_pack_weight numeric;
  v_match_type text;
  v_match_reason text;
  v_source_supplier text;
  v_average_count integer:=0;
begin
  v_profile:=public.trimming_require_role(array['admin','sales','clerk','worker']);  /* c244：青果社員も単価を直せる */

  select * into v_move
  from public.qr_lot_movements
  where id=p_movement_id
  for update;
  if not found then raise exception '対象のQR廃棄履歴が見つかりません' using errcode='P0002'; end if;
  if v_move.movement_type<>'廃棄' or v_move.cancelled_at is not null or v_move.reversed_operation_id is not null or public.seika_qr_operation_cancelled_v1162(v_move.operation_id::text) then
    raise exception '対象履歴は有効なQR廃棄ではありません' using errcode='22023';
  end if;

  select * into v_lot from public.qr_lots where id=v_move.lot_id limit 1;
  if not found then select * into v_lot from public.qr_lots where qr_key=v_move.qr_key limit 1; end if;
  if not found then raise exception '対象QRロットが見つかりません' using errcode='P0002'; end if;

  v_pack_weight:=public.seika_parse_kg_v1162(v_lot.pack_weight);
  v_weight:=coalesce(
    nullif(v_move.weight,0),
    case when v_move.before_weight is not null and v_move.after_weight is not null and abs(v_move.before_weight-v_move.after_weight)>0 then abs(v_move.before_weight-v_move.after_weight) end,
    case when v_pack_weight>0 and v_move.qty>0 then round(v_pack_weight*v_move.qty,3) end
  );
  if v_weight is null or v_weight<=0 then
    return jsonb_build_object('ok',true,'calculated',false,'reason','廃棄重量を確定できません。QRロットの量目または重量を確認してください');
  end if;

  if p_manual_unit_price is not null then
    if p_manual_unit_price<=0 then raise exception '手動単価は0より大きい値が必要です' using errcode='22023'; end if;
    if btrim(coalesce(p_reason,''))='' then raise exception '単価修正理由が必要です' using errcode='22023'; end if;
    v_found:=true;
    v_unit:=round(p_manual_unit_price,0);
    v_match_type:='手動修正';
    v_match_reason:=btrim(p_reason)||' / 実行者: '||coalesce(v_profile.display_name,v_profile.legacy_user_id,v_profile.id::text);
    v_source_supplier:='手動入力';
  else
    v_price:=public.resolve_trimming_purchase_price_v1117(
      v_lot.item_name,
      coalesce(v_lot.origin,''),
      coalesce(v_lot.supplier,''),
      coalesce((coalesce(v_move.occurred_at,v_move.created_at) at time zone 'Asia/Tokyo')::date,v_lot.received_date,current_date)
    );
    v_found:=coalesce((v_price->>'found')::boolean,false);
    if not v_found then
      return jsonb_build_object('ok',true,'calculated',false,'movement_id',v_move.id,'reason',coalesce(v_price->>'match_reason','同一品目の登録価格がありません'));
    end if;
    v_unit:=(v_price->>'price_yen_per_kg')::numeric;
    v_match_type:=coalesce(v_price->>'match_type','自動計算');
    v_match_reason:=coalesce(v_price->>'match_reason','仕入価格表から自動計算');
    v_source_supplier:=nullif(v_price->>'source_supplier','');
    v_average_count:=coalesce((v_price->>'average_count')::integer,0);
  end if;

  v_amount:=round(v_unit*v_weight,2);
  update public.qr_lot_movements
  set purchase_price_yen_per_kg=v_unit,
      waste_amount_yen=v_amount,
      price_match_type=v_match_type,
      price_match_reason=v_match_reason,
      price_source_supplier=v_source_supplier,
      price_average_count=v_average_count,
      price_reference_date=coalesce((coalesce(v_move.occurred_at,v_move.created_at) at time zone 'Asia/Tokyo')::date,v_lot.received_date,current_date),
      price_calculated_at=now()
  where id=v_move.id;

  return jsonb_build_object(
    'ok',true,'calculated',true,'movement_id',v_move.id,'weight_used_for_price',v_weight,
    'unit_price',v_unit,'amount',v_amount,'match_type',v_match_type,
    'reason',v_match_reason,'average_count',v_average_count
  );
end;
$function$;

create or replace function public.set_trimming_lot_price_v1200c244(p_lot_row_id uuid, p_price numeric, p_reason text)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare
  v_me public.profiles;
  v_lot public.trimming_job_lots;
  v_reason text := btrim(coalesce(p_reason, ''));
  v_all boolean; v_cost numeric; v_input numeric;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role not in ('admin', 'sales', 'clerk', 'worker') then
    raise exception '単価入力は管理者・青果社員・営業・事務員のみです' using errcode = '42501';
  end if;
  if p_price is null or p_price <= 0 then raise exception '単価は0より大きい数字で入力してください' using errcode = '22023'; end if;
  if v_reason = '' then raise exception '修正理由を入力してください' using errcode = '22023'; end if;
  select * into v_lot from public.trimming_job_lots where id = p_lot_row_id for update;
  if not found then raise exception '日報の原料ロットが見つかりません' using errcode = 'P0002'; end if;

  update public.trimming_job_lots
     set purchase_price_yen_per_kg = round(p_price, 2),
         price_match_type = '手入力',
         price_match_reason = concat('手入力：', left(v_reason, 200), '（', v_me.display_name, ' ', to_char(now() at time zone 'Asia/Tokyo', 'MM/DD'), '）'),
         price_source_supplier = '手入力',
         purchase_price_week_start = null,
         price_average_count = 0
   where id = p_lot_row_id;

  select bool_and(coalesce(purchase_price_yen_per_kg, 0) > 0), sum(coalesce(used_weight_kg, 0) * coalesce(purchase_price_yen_per_kg, 0))
    into v_all, v_cost from public.trimming_job_lots where trimming_job_id = v_lot.trimming_job_id;
  select input_weight_kg into v_input from public.trimming_jobs where id = v_lot.trimming_job_id;
  update public.trimming_jobs
     set purchase_price_yen_per_kg = case when v_all and coalesce(v_input, 0) > 0 then round(v_cost / v_input, 2) end,
         input_cost_yen = case when v_all then round(v_cost, 0) end,
         price_match_summary = (select string_agg(distinct coalesce(price_match_type, '未計算'), ' / ') from public.trimming_job_lots where trimming_job_id = v_lot.trimming_job_id),
         updated_at = now()
   where id = v_lot.trimming_job_id;

  return jsonb_build_object('ok', true, 'job_id', v_lot.trimming_job_id, 'unit_price', round(p_price, 2), 'item_name', v_lot.item_name);
end $$;

revoke all on function public.set_trimming_lot_price_v1200c244(uuid, numeric, text) from public, anon;
grant execute on function public.set_trimming_lot_price_v1200c244(uuid, numeric, text) to authenticated, service_role;

select public.seika_mark_sql_applied('106', '106_トリミング廃棄の単価を手で入れる.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：関数ができていること
select proname as 関数 from pg_proc where proname = 'set_trimming_lot_price_v1200c244';
