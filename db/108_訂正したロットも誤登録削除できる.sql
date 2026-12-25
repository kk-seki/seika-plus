/*
108_訂正したロットも誤登録削除できる.sql（v1.200-c248）

入庫を間違えて、先に「ロット情報訂正」（品名・容器などの直し）をすると、誤登録ロットの削除ができなくなっていた（2026-12-25 平田さん）。
soft_delete_mistaken_qr_lot_v1119：数量の変わらない「ロット情報訂正」は後続業務に数えない。
出庫・廃棄・調整・棚卸し・トリミング・数量が変わる訂正があるときは、これまでどおり削除できない。
在庫は変わりません。何度実行しても同じ結果になります。
*/
begin;

CREATE OR REPLACE FUNCTION public.soft_delete_mistaken_qr_lot_v1119(p_qr_key text, p_reason text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_profile public.profiles%rowtype;
  v_lot public.qr_lots%rowtype;
  v_qr_key text:=btrim(coalesce(p_qr_key,''));
  v_reason text:=btrim(coalesce(p_reason,''));
  v_operation_id uuid:=extensions.gen_random_uuid();
  v_movement_count integer:=0;
  v_trimming_count integer:=0;
  v_count_session_count integer:=0;
  v_received_qty numeric;
  v_current_qty numeric;
  v_total_weight numeric;
  v_current_weight numeric;
  v_is_large boolean:=false;
  v_eval public.qr_quality_evaluations%rowtype;
  v_photo public.qr_quality_photos%rowtype;
  v_eval_count integer:=0;
  v_photo_count integer:=0;
  v_blockers jsonb:='[]'::jsonb;
begin
  -- profiles.active と role をサーバー側で判定し、画面側の判定を信用しません。
  v_profile:=public.trimming_require_role(array['admin']);
  if v_qr_key='' or char_length(v_qr_key)>160 then raise exception 'QRキーが不正です' using errcode='22023'; end if;
  if v_reason='' or char_length(v_reason)>500 then raise exception '誤登録削除理由を1〜500文字で入力してください' using errcode='22023'; end if;

  -- active=true の対象行をロックし、同時に別端末の出庫等が確定しないようにします。
  select * into v_lot from public.qr_lots where qr_key=v_qr_key and active=true for update;
  if not found then raise exception '有効なQRロットが見つかりません。すでに削除済み、またはQRキーが不正です' using errcode='P0002'; end if;

  v_current_qty:=coalesce(v_lot.current_qty,0);
  v_received_qty:=coalesce(v_lot.received_qty,0);
  if abs(v_current_qty-v_received_qty)>0.000001 then
    v_blockers:=v_blockers || jsonb_build_array(jsonb_build_object('type','stock_changed','message','現在数量が入庫数量と一致しません（在庫数量が変動しています）'));
  end if;
  v_is_large:=coalesce(v_lot.container_type,'') in ('網コンテナ','鉄コンテナ','パレテーナ');
  if v_is_large then
    v_current_weight:=v_lot.current_weight;
    v_total_weight:=v_lot.total_weight;
    if (v_current_weight is null) is distinct from (v_total_weight is null)
       or (v_current_weight is not null and abs(v_current_weight-v_total_weight)>0.000001) then
      v_blockers:=v_blockers || jsonb_build_array(jsonb_build_object('type','weight_changed','message','大型容器の現在重量が入庫総重量と一致しません（在庫重量が変動しています）'));
    end if;
  end if;
  select count(*) into v_count_session_count
  from public.app_state a
  cross join lateral jsonb_array_elements(coalesce(a.data->'inventoryCounts'->'sessions','[]'::jsonb)) s
  cross join lateral jsonb_array_elements(coalesce(s->'qrLines','[]'::jsonb)) l
  where a.id='ishioka_inventory_production_v2'
    and s->>'status' in ('counting','submitted','qr_confirmed_pending_normal','normal_reversed_pending_qr')
    and coalesce(s->>'isTest','false')<>'true'
    and coalesce(l->>'qrKey',l->>'qr_key','')=v_lot.qr_key;
  if v_count_session_count>0 then
    v_blockers:=v_blockers || jsonb_build_array(jsonb_build_object('type','inventory_count_in_progress','count',v_count_session_count,'message','進行中の棚卸しにこのQRロットが含まれています'));
  end if;

  -- 入庫記録のみは誤登録削除の対象にできます。
  -- c248：数量の変わらない「ロット情報訂正」（品名・容器などの直し）は後続業務に数えない（直したあとでも誤登録を消せるように）。
  select count(*) into v_movement_count
  from public.qr_lot_movements m
  where m.qr_key=v_lot.qr_key
    and coalesce(btrim(m.movement_type),'') not in ('入庫','QR入庫','初回入庫')
    and not (btrim(coalesce(m.movement_type,''))='ロット情報訂正' and coalesce(m.qty,0)=0);
  if v_movement_count>0 then
    v_blockers:=v_blockers || jsonb_build_array(jsonb_build_object('type','qr_lot_movements','count',v_movement_count,'message','出庫・廃棄・調整・棚卸し等のQR後続履歴があります'));
  end if;

  -- トリミングはQR操作履歴も作りますが、業務テーブルも明示確認して二重に安全側へ倒します。
  if to_regclass('public.trimming_job_lots') is not null then
    select count(*) into v_trimming_count from public.trimming_job_lots t where t.qr_key=v_lot.qr_key;
    if v_trimming_count>0 then
      v_blockers:=v_blockers || jsonb_build_array(jsonb_build_object('type','trimming_job_lots','count',v_trimming_count,'message','トリミング使用履歴があります'));
    end if;
  end if;

  if jsonb_array_length(v_blockers)>0 then
    return jsonb_build_object('ok',false,'deleted',false,'message','後続業務があるため誤登録ロットとして削除できません','blockers',v_blockers);
  end if;

  -- ここからは同一トランザクション。品質評価は必須でも削除の阻害にせず、写真のStorage実体にも触れません。
  perform set_config('app.seika_qr_lot_delete_v1119','authorized',true);

  for v_photo in
    select ph.* from public.qr_quality_photos ph
    join public.qr_quality_evaluations e on e.id=ph.evaluation_id
    where e.qr_key=v_lot.qr_key and e.active and ph.active
    for update of ph
  loop
    insert into public.qr_lot_delete_audit_events_v1119(deletion_operation_id,qr_key,lot_id,event_type,entity_id,before_data,reason,performed_by,performed_by_name)
    values(v_operation_id,v_lot.qr_key,v_lot.id::text,'quality_photo_invalidated',v_photo.id::text,to_jsonb(v_photo),v_reason,v_profile.id,coalesce(v_profile.display_name,''));
    update public.qr_quality_photos set active=false,invalidated_at=now(),invalidated_by=v_profile.id,invalidated_by_name=coalesce(v_profile.display_name,''),invalidation_reason=v_reason,invalidated_by_lot_delete=true where id=v_photo.id;
    v_photo_count:=v_photo_count+1;
  end loop;

  for v_eval in
    select * from public.qr_quality_evaluations where qr_key=v_lot.qr_key and active for update
  loop
    insert into public.qr_lot_delete_audit_events_v1119(deletion_operation_id,qr_key,lot_id,event_type,entity_id,before_data,reason,performed_by,performed_by_name)
    values(v_operation_id,v_lot.qr_key,v_lot.id::text,'quality_evaluation_invalidated',v_eval.id::text,to_jsonb(v_eval),v_reason,v_profile.id,coalesce(v_profile.display_name,''));
    update public.qr_quality_evaluations set active=false,invalidated_at=now(),invalidated_by=v_profile.id,invalidated_by_name=coalesce(v_profile.display_name,''),invalidation_reason=v_reason,invalidated_by_lot_delete=true where id=v_eval.id;
    v_eval_count:=v_eval_count+1;
  end loop;

  insert into public.qr_lot_delete_audit_events_v1119(deletion_operation_id,qr_key,lot_id,event_type,entity_id,before_data,reason,performed_by,performed_by_name)
  values(v_operation_id,v_lot.qr_key,v_lot.id::text,'lot_soft_deleted',v_lot.id::text,to_jsonb(v_lot),v_reason,v_profile.id,coalesce(v_profile.display_name,''));
  update public.qr_lots set active=false,updated_at=now() where id=v_lot.id;

  return jsonb_build_object('ok',true,'deleted',true,'deletion_operation_id',v_operation_id,'qr_key',v_lot.qr_key,'quality_evaluations_invalidated',v_eval_count,'quality_photos_invalidated',v_photo_count,'storage_objects_deleted',0,'message','QRロットを論理削除しました。品質評価・写真DB行は監査を残して無効化し、写真Storage実体は保持しています。');
end;
$function$;

select public.seika_mark_sql_applied('108', '108_訂正したロットも誤登録削除できる.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：c248 の条件が入っていること
select position('c248' in pg_get_functiondef('public.soft_delete_mistaken_qr_lot_v1119(text,text)'::regprocedure)) > 0 as 更新済み;
