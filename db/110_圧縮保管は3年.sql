/*
110_圧縮保管は3年.sql（v1.200-c254）

圧縮保管した古い記録（QRロットの動き・QRの読み取り・日報・本社ロットの動き・積込表・産地報告）を、
ずっと持つのではなく3年で消す（平田さん 1/3：古いものは消せる仕様にしないと、いずれ容量を圧迫する）。
12月の分で測ると、圧縮後は1か月約3MB（1年約36MB、3年で約110MB）。
1. seika_housekeeping_v1200c237：3年より前の月の圧縮保管を消す。
   容量が70%を超えたときは、圧縮保管の一番古い月を1か月分消す（1日1回）。
2. seika_archive_delete_v1200c254(source, month)：管理者が、データ容量の画面から月ごとに手で消す。
   source を空にすると、その月の全部を消す。
消す前に、データ容量の画面から Excel で出せます。何度実行しても同じ結果になります。
*/
begin;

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
  v_cut_arch date := (date_trunc('month', (now() at time zone 'Asia/Tokyo')::date) - interval '3 years')::date;  /* c254：圧縮保管は3年 */
  v_old date;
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

  /* c254：圧縮保管は3年より前の月を消す */
  delete from public.seika_archive_v1200c237 where month < v_cut_arch;
  get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('3年より前の圧縮保管を消した', v_n);

  v_pct := round(pg_database_size(current_database()) * 100.0 / (p_limit_mb * 1024 * 1024), 1);
  /* c250：容量が多いときは、段階的に控えを減らす（休みの間も自動で） */
  if v_pct >= 70 then
    delete from public.app_perf_logs_v1199c152 where at < now() - interval '7 days';
    get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('動作記録を7日分にした', v_n);
    delete from public.app_state_backup_slots_v1167 where slot_kind = 'daily' and captured_at < now() - interval '3 days';
    delete from public.app_state_backup_blobs_v1167 b where not exists (select 1 from public.app_state_backup_slots_v1167 x where x.content_hash = b.content_hash);
    get diagnostics v_n2 = row_count; v_res := v_res || jsonb_build_object('アプリ全体の控えを減らした', v_n2);
    /* c254：容量が70%を超えたら、圧縮保管の一番古い月を1か月分消す（1日1回） */
    select min(month) into v_old from public.seika_archive_v1200c237;
    if v_old is not null then
      delete from public.seika_archive_v1200c237 where month = v_old;
      v_res := v_res || jsonb_build_object('容量が多いので圧縮保管の一番古い月を消した', v_old);
    end if;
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

create or replace function public.seika_archive_delete_v1200c254(p_source text, p_month date)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare v_me public.profiles; v_n integer;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role <> 'admin' then raise exception '保管した古い記録は管理者だけが消せます' using errcode = '42501'; end if;
  if p_month is null then raise exception '月を選んでください'; end if;
  delete from public.seika_archive_v1200c237
   where month = date_trunc('month', p_month)::date
     and (coalesce(p_source, '') = '' or source = p_source);
  get diagnostics v_n = row_count;
  return jsonb_build_object('ok', true, 'deleted', v_n);
end $$;
revoke all on function public.seika_archive_delete_v1200c254(text, date) from public, anon;
grant execute on function public.seika_archive_delete_v1200c254(text, date) to authenticated, service_role;

select public.seika_mark_sql_applied('110', '110_圧縮保管は3年.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：圧縮保管の月数
select count(*) as 圧縮保管の数 from public.seika_archive_v1200c237;
