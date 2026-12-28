/*
109_容量の対策_休みの間も.sql（v1.200-c250）

データ容量が11/22の83MBから12/28の154MBに増えた（平田さん：増え方が多い・2/11からの休みの間も問題が出ないように）。
増えていたもの（12/28時点）：
・動作記録 41MB：12/21から通信の記録が急増（c249で原因を修正）。
・アプリ全体の控え 26MB：12/15から毎日1つ（約3MB）。14日分＋週8つ＋月12つ持つので、このままだと約100MBになる。
・出荷予定の取り込み 7MB：1か月に約5MB増え、12か月持つと約65MBになる。
対策：
1. log_app_perf_v1199c152：通信の記録は3日、固まった時間は14日（画面・起動・エラーは利用状況で使うので30日のまま）。
2. seika_prune_app_state_backups_v1199c76：アプリ全体の控えは、毎日の分を7日、毎週の分を4週（毎月の分は12か月のまま）。
3. seika_housekeeping_v1200c237：出荷予定・確定の取り込みは6か月より前を圧縮保管（今までは12か月）。
   容量が70%を超えたら動作記録を7日・毎日の控えを3日に、85%を超えたらさらに減らす（休みの間も、だれかがホームを開けば毎日自動で動く）。
4. いまある古い分を、この基準で一度片づける。
在庫・ロット・日報などの業務の記録は消しません。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.log_app_perf_v1199c152(p_rows jsonb)
 returns integer
 language plpgsql
 security definer
 set search_path to 'public'
as $function$
declare
  v_uid uuid := auth.uid();
  v_n integer := 0;
begin
  if v_uid is null then
    raise exception 'ログインしてから送ってください';
  end if;
  if jsonb_typeof(p_rows) <> 'array' then
    return 0;
  end if;
  insert into public.app_perf_logs_v1199c152(at,user_id,role,device,app_version,kind,name,ms,bytes,screen,extra)
  select
    coalesce(nullif(r->>'at','')::timestamptz, now()),
    v_uid,
    left(coalesce(r->>'role',''),40),
    left(coalesce(r->>'device',''),200),
    left(coalesce(r->>'app_version',''),40),
    left(coalesce(r->>'kind',''),20),
    left(coalesce(r->>'name',''),200),
    case when (r->>'ms') ~ '^[0-9]+(\.[0-9]+)?$' then least((r->>'ms')::numeric, 3600000) end,
    case when (r->>'bytes') ~ '^[0-9]+$' then least((r->>'bytes')::bigint, 1000000000) end,
    left(coalesce(r->>'screen',''),80),
    case when jsonb_typeof(r->'extra')='object' and length((r->'extra')::text) <= 2000 then r->'extra' else '{}'::jsonb end
  from (select value r from jsonb_array_elements(p_rows) limit 200) x;
  get diagnostics v_n = row_count;
  /* c250：通信の記録（net）は3日、固まった時間（long）は14日、それ以外（画面・起動・エラー）は30日 */
  delete from public.app_perf_logs_v1199c152
   where at < now() - interval '30 days'
      or (kind = 'net' and at < now() - interval '3 days')
      or (kind = 'long' and at < now() - interval '14 days');
  return v_n;
end;
$function$;

create or replace function public.seika_prune_app_state_backups_v1199c76()
 returns jsonb
 language plpgsql
 security definer
 set search_path to ''
as $function$
declare
  v_slots bigint;
  v_blobs bigint;
begin
  /* c250：毎日の控えは7日、毎週は4週、毎月は12か月 */
  delete from public.app_state_backup_slots_v1167 x
   where (x.slot_kind = 'daily'   and x.captured_at < pg_catalog.now() - interval '7 days')
      or (x.slot_kind = 'weekly'  and x.captured_at < pg_catalog.now() - interval '28 days')
      or (x.slot_kind = 'monthly' and x.captured_at < pg_catalog.now() - interval '12 months');
  get diagnostics v_slots = row_count;
  delete from public.app_state_backup_blobs_v1167 b
   where not exists (select 1 from public.app_state_backup_slots_v1167 x where x.content_hash = b.content_hash);
  get diagnostics v_blobs = row_count;
  return pg_catalog.jsonb_build_object('deleted_slots', v_slots, 'deleted_blobs', v_blobs);
end
$function$;

CREATE OR REPLACE FUNCTION public.seika_housekeeping_v1200c237(p_force boolean DEFAULT false, p_limit_mb numeric DEFAULT 500, p_keep_months integer DEFAULT 12)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  v_me public.profiles;
  v_state public.seika_housekeeping_state_v1200c237;
  v_today date := (now() at time zone 'Asia/Tokyo')::date;
  v_cut date := (date_trunc('month', (now() at time zone 'Asia/Tokyo')::date) - make_interval(months => greatest(p_keep_months, 1)))::date;
  v_m date;
  v_rows jsonb;
  v_ids uuid[];
  v_n integer;
  v_res jsonb := '{}'::jsonb;
  v_total integer;
  v_pct numeric;
  v_cut_ship date := (date_trunc('month', (now() at time zone 'Asia/Tokyo')::date) - interval '6 months')::date;  /* c250：出荷予定・確定は6か月より前を圧縮保管 */
  v_n2 integer;
begin
  v_me := public.seika_v1144_require_active_profile();
  select * into v_state from public.seika_housekeeping_state_v1200c237 where id = 1 for update skip locked;
  if not found then return jsonb_build_object('ok', true, 'skipped', 'running'); end if;
  if not p_force and v_state.last_run_at is not null and v_state.last_run_at > now() - interval '20 hours' then
    return jsonb_build_object('ok', true, 'skipped', 'today', 'last_run_at', v_state.last_run_at);
  end if;
  perform set_config('seika.housekeeping_v1200c237', 'on', true);

  delete from public.seika_qr_operation_requests_v1156 where requested_at < now() - interval '90 days';
  get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('操作の控えを消した', v_n);

  v_total := 0;
  for v_m in
    select distinct date_trunc('month', m.occurred_at at time zone 'Asia/Tokyo')::date mon
      from public.qr_lot_movements m
     where m.occurred_at < (v_cut::timestamp at time zone 'Asia/Tokyo')
     order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(m) order by m.occurred_at), '[]'::jsonb), array_agg(m.id) into v_rows, v_ids
      from public.qr_lot_movements m
      left join public.qr_lots l on l.id = m.lot_id
     where date_trunc('month', m.occurred_at at time zone 'Asia/Tokyo')::date = v_m
       and coalesce(l.current_qty, 0) <= 0
       and not exists (select 1 from public.qr_returns_v1199c163 r where r.source_movement_id = m.id or r.return_movement_id = m.id);
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('qr_lot_movements', v_m, v_rows);
      delete from public.qr_lot_movements where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  v_res := v_res || jsonb_build_object('QRロットの動き', v_total);

  v_total := 0;
  for v_m in
    select distinct date_trunc('month', s.scanned_at at time zone 'Asia/Tokyo')::date from public.qr_scan_logs s
     where s.scanned_at < (v_cut::timestamp at time zone 'Asia/Tokyo') order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(s) order by s.scanned_at), '[]'::jsonb), array_agg(s.id) into v_rows, v_ids
      from public.qr_scan_logs s where date_trunc('month', s.scanned_at at time zone 'Asia/Tokyo')::date = v_m;
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('qr_scan_logs', v_m, v_rows);
      delete from public.qr_scan_logs where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  v_res := v_res || jsonb_build_object('QRの読み取りの記録', v_total);

  v_total := 0;
  for v_m in
    select distinct date_trunc('month', j.work_date)::date from public.trimming_jobs j where j.work_date < v_cut order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(j) || jsonb_build_object(
             'lots', (select coalesce(jsonb_agg(to_jsonb(l)), '[]'::jsonb) from public.trimming_job_lots l where l.trimming_job_id = j.id),
             'outputs', (select coalesce(jsonb_agg(to_jsonb(o)), '[]'::jsonb) from public.trimming_job_outputs o where o.trimming_job_id = j.id))
           order by j.work_date), '[]'::jsonb), array_agg(j.id)
      into v_rows, v_ids
      from public.trimming_jobs j where date_trunc('month', j.work_date)::date = v_m;
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('trimming_jobs', v_m, v_rows);
      delete from public.trimming_jobs where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  v_res := v_res || jsonb_build_object('日報', v_total);

  v_total := 0;
  for v_m in
    select distinct date_trunc('month', h.occurred_at at time zone 'Asia/Tokyo')::date from public.hq_lot_movements_v1400 h
     where h.occurred_at < (v_cut::timestamp at time zone 'Asia/Tokyo') order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(h) order by h.occurred_at), '[]'::jsonb), array_agg(h.id) into v_rows, v_ids
      from public.hq_lot_movements_v1400 h
      left join public.hq_lots_v1400 hl on hl.id = h.lot_id
     where date_trunc('month', h.occurred_at at time zone 'Asia/Tokyo')::date = v_m
       and coalesce(hl.current_qty, 0) <= 0;
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('hq_lot_movements', v_m, v_rows);
      delete from public.hq_lot_movements_v1400 where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  v_res := v_res || jsonb_build_object('本社ロットの動き', v_total);

  v_total := 0;
  for v_m in
    select distinct date_trunc('month', i.delivery_date)::date from public.ship_plan_imports_v1199c140 i where i.delivery_date < v_cut_ship order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(i) || jsonb_build_object('lines',
             (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from public.ship_plan_lines_v1199c140 x where x.import_id = i.id))
           order by i.delivery_date), '[]'::jsonb), array_agg(i.id)
      into v_rows, v_ids
      from public.ship_plan_imports_v1199c140 i where date_trunc('month', i.delivery_date)::date = v_m;
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('ship_plan', v_m, v_rows);
      delete from public.ship_plan_imports_v1199c140 where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  for v_m in
    select distinct date_trunc('month', i.delivery_date)::date from public.ship_actual_imports_v1199c142 i where i.delivery_date < v_cut_ship order by 1 limit 2
  loop
    select coalesce(jsonb_agg(to_jsonb(i) || jsonb_build_object('lines',
             (select coalesce(jsonb_agg(to_jsonb(x)), '[]'::jsonb) from public.ship_actual_lines_v1199c142 x where x.import_id = i.id))
           order by i.delivery_date), '[]'::jsonb), array_agg(i.id)
      into v_rows, v_ids
      from public.ship_actual_imports_v1199c142 i where date_trunc('month', i.delivery_date)::date = v_m;
    if v_ids is not null then
      perform public.seika_archive_put_v1200c237('ship_actual', v_m, v_rows);
      delete from public.ship_actual_imports_v1199c142 where id = any(v_ids);
      v_total := v_total + array_length(v_ids, 1);
    end if;
  end loop;
  v_res := v_res || jsonb_build_object('出荷予定・確定の取り込み', v_total);

  v_pct := round(pg_database_size(current_database()) * 100.0 / (p_limit_mb * 1024 * 1024), 1);
  /* c250：容量が多いときは、段階的に控えを減らす（休みの間も自動で） */
  if v_pct >= 70 then
    delete from public.app_perf_logs_v1199c152 where at < now() - interval '7 days';
    get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('動作記録を7日分にした', v_n);
    delete from public.app_state_backup_slots_v1167 where slot_kind = 'daily' and captured_at < now() - interval '3 days';
    delete from public.app_state_backup_blobs_v1167 b where not exists (select 1 from public.app_state_backup_slots_v1167 x where x.content_hash = b.content_hash);
    get diagnostics v_n2 = row_count; v_res := v_res || jsonb_build_object('アプリ全体の控えを減らした', v_n2);
  end if;
  if v_pct >= 85 then
    delete from public.app_perf_logs_v1199c152 where at < now() - interval '2 days';
    delete from public.seika_qr_operation_requests_v1156 where requested_at < now() - interval '30 days';
    delete from public.app_state_backup_slots_v1167 where slot_kind = 'weekly' and captured_at < now() - interval '14 days';
    delete from public.app_state_backup_blobs_v1167 b where not exists (select 1 from public.app_state_backup_slots_v1167 x where x.content_hash = b.content_hash);
    v_res := v_res || jsonb_build_object('容量が85%を超えたので、さらに控えを減らした', true);
  end if;
  v_res := v_res || jsonb_build_object('容量（%）', v_pct, '実行した人', v_me.display_name, '保管する境目', v_cut);

  update public.seika_housekeeping_state_v1200c237 set last_run_at = now(), last_result = v_res where id = 1;
  return jsonb_build_object('ok', true, 'result', v_res);
end $function$;

-- いまある古い分を一度片づける
select public.seika_prune_app_state_backups_v1199c76();
delete from public.app_perf_logs_v1199c152
 where at < now() - interval '30 days'
    or (kind = 'net' and at < now() - interval '3 days')
    or (kind = 'long' and at < now() - interval '14 days');

select public.seika_mark_sql_applied('109', '109_容量の対策_休みの間も.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：控えの数と動作記録の件数
select (select count(*) from public.app_state_backup_blobs_v1167) 控えの数,
       (select count(*) from public.app_perf_logs_v1199c152) 動作記録の件数;
