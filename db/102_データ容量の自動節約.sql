/*
102_データ容量の自動節約.sql（v1.200-c237）

データベースの上限（無料プラン 500MB）に、誰も何もしなくても届かないようにする（平田さん 2026-12-21）。
アプリを開いたときに1日1回だけ、自動で次のことをする（seika_housekeeping_v1200c237）。人の操作はいらない。

1. QR操作の依頼の控え（seika_qr_operation_requests_v1156）：90日より古い分を消す。
   （同じ操作を2回送ったときに1回分だけにするための控え。在庫・履歴は QRロットの動き の方に残っている）
2. 1年より前の記録は、月ごとにまとめて圧縮保管（seika_archive_v1200c237）に移す。消すのではなく移すだけ。
   管理者は月を選んで Excel で出し直せる（seika_archive_get_v1200c237）。
   ・QRロットの動き：在庫が残っているロットの分と、返品の記録から参照されている分は移さない
   ・QRの読み取りの記録、日報（トリミング。使ったロット・入替品ごと）、本社ロットの動き、出荷予定・確定の取り込み（明細ごと）
   ・「在庫の記録」「廃棄の記録」は端末から送り直されるしくみのため、移さない
   1回に、それぞれ古い方から2か月分まで（少しずつ進む）。
3. データ全体が上限の85%を超えたら、動作記録を7日分だけにする（時間かせぎ）。
4. seika_capacity_v1200c237()：使っている量（管理者のホームの「容量」の知らせに使う）。

ロット・在庫・廃棄・品質評価・金額の記録は変えません。何度実行しても同じ結果になります。
*/
begin;

-- 圧縮保管（月ごと）。rows は自動で圧縮される（lz4）
create table if not exists public.seika_archive_v1200c237(
  source text not null,
  month date not null,
  row_count integer not null default 0,
  rows jsonb not null default '[]'::jsonb,
  first_archived_at timestamptz not null default now(),
  last_archived_at timestamptz not null default now(),
  primary key (source, month)
);
do $$ begin
  alter table public.seika_archive_v1200c237 alter column rows set compression lz4;
exception when others then null; end $$;
alter table public.seika_archive_v1200c237 enable row level security;
revoke all on public.seika_archive_v1200c237 from anon, authenticated;

create table if not exists public.seika_housekeeping_state_v1200c237(
  id integer primary key default 1 check (id = 1),
  last_run_at timestamptz,
  last_result jsonb
);
insert into public.seika_housekeeping_state_v1200c237(id) values (1) on conflict (id) do nothing;
alter table public.seika_housekeeping_state_v1200c237 enable row level security;
revoke all on public.seika_housekeeping_state_v1200c237 from anon, authenticated;

-- QRの書き込みの見張り：自動の整理（この関数の中だけで立てる印）の削除は通す
create or replace function public.guard_seika_qr_write_v187()
returns trigger language plpgsql security definer
set search_path to 'pg_catalog', 'public'
as $function$
declare
  r text;
  old_safe jsonb;
  new_safe jsonb;
begin
  if tg_table_name = 'qr_lot_movements' and tg_op = 'UPDATE' and current_setting('seika.reprice_v1620', true) = 'on' then return new; end if;
  -- c237：データ容量の自動節約（seika_housekeeping_v1200c237 の中だけ）。古い記録を圧縮保管に移したあとの削除
  if tg_op = 'DELETE' and current_setting('seika.housekeeping_v1200c237', true) = 'on' then return old; end if;
  r := public.current_app_role();
  if r is null then
    raise exception 'AUTH_REQUIRED' using errcode='42501';
  end if;

  if tg_op='DELETE' then
    if r <> 'admin' then
      raise exception 'ADMIN_REQUIRED' using errcode='42501';
    end if;
    return old;
  end if;

  if r in ('admin','worker') then
    return new;
  end if;

  if r='clerk' then
    if tg_table_name='qr_lot_movements' and tg_op='INSERT'
       and new.movement_type='廃棄'
       and coalesce(new.qty,0)>0 then
      return new;
    end if;

    if tg_table_name='qr_lots' and tg_op='UPDATE'
       and coalesce(new.current_qty,0) < coalesce(old.current_qty,0)
       and coalesce(new.current_qty,0) >= 0 then
      old_safe := to_jsonb(old) - array['current_qty','current_weight','status','updated_at'];
      new_safe := to_jsonb(new) - array['current_qty','current_weight','status','updated_at'];
      if old_safe = new_safe then
        return new;
      end if;
    end if;
  end if;

  raise exception 'QR_WRITE_FORBIDDEN' using errcode='42501';
end
$function$;

-- 1か月分を圧縮保管に足す（同じ月がもうあれば後ろに足す）
create or replace function public.seika_archive_put_v1200c237(p_source text, p_month date, p_rows jsonb)
returns integer language plpgsql security definer
set search_path to ''
as $$
declare v_n integer := coalesce(jsonb_array_length(p_rows), 0);
begin
  if v_n = 0 then return 0; end if;
  insert into public.seika_archive_v1200c237(source, month, row_count, rows)
  values (p_source, p_month, v_n, p_rows)
  on conflict (source, month) do update
    set rows = public.seika_archive_v1200c237.rows || excluded.rows,
        row_count = public.seika_archive_v1200c237.row_count + excluded.row_count,
        last_archived_at = now();
  return v_n;
end $$;
revoke all on function public.seika_archive_put_v1200c237(text, date, jsonb) from public, anon, authenticated;

create or replace function public.seika_capacity_v1200c237(p_limit_mb numeric default 500)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare v_bytes bigint := pg_database_size(current_database());
begin
  perform public.seika_v1144_require_active_profile();
  return jsonb_build_object('ok', true, 'bytes', v_bytes, 'limit_bytes', (p_limit_mb * 1024 * 1024)::bigint,
    'percent', round(v_bytes * 100.0 / (p_limit_mb * 1024 * 1024), 1),
    'archive_months', (select count(*) from public.seika_archive_v1200c237),
    'archive_rows', (select coalesce(sum(row_count), 0) from public.seika_archive_v1200c237),
    'last_housekeeping_at', (select last_run_at from public.seika_housekeeping_state_v1200c237 where id = 1),
    'last_result', (select last_result from public.seika_housekeeping_state_v1200c237 where id = 1));
end $$;

create or replace function public.seika_housekeeping_v1200c237(p_force boolean default false, p_limit_mb numeric default 500, p_keep_months integer default 12)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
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
begin
  v_me := public.seika_v1144_require_active_profile();
  select * into v_state from public.seika_housekeeping_state_v1200c237 where id = 1 for update skip locked;
  if not found then return jsonb_build_object('ok', true, 'skipped', 'running'); end if;
  if not p_force and v_state.last_run_at is not null and v_state.last_run_at > now() - interval '20 hours' then
    return jsonb_build_object('ok', true, 'skipped', 'today', 'last_run_at', v_state.last_run_at);
  end if;
  perform set_config('seika.housekeeping_v1200c237', 'on', true);

  -- 1. QR操作の依頼の控え：90日より古い分
  delete from public.seika_qr_operation_requests_v1156 where requested_at < now() - interval '90 days';
  get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('操作の控えを消した', v_n);

  -- 2-1. QRロットの動き（在庫が残っているロット・返品から参照されている分は移さない）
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

  -- 2-2. QRの読み取りの記録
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

  -- 2-3. 日報（トリミング）：使ったロット・入替品ごと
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

  -- 2-4. 本社ロットの動き（在庫が残っている本社ロットの分は移さない）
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

  -- 2-5. 出荷予定・確定の取り込み（明細ごと）
  v_total := 0;
  for v_m in
    select distinct date_trunc('month', i.delivery_date)::date from public.ship_plan_imports_v1199c140 i where i.delivery_date < v_cut order by 1 limit 2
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
    select distinct date_trunc('month', i.delivery_date)::date from public.ship_actual_imports_v1199c142 i where i.delivery_date < v_cut order by 1 limit 2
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

  -- 3. 上限の85%を超えたら、動作記録を7日分だけにする
  v_pct := round(pg_database_size(current_database()) * 100.0 / (p_limit_mb * 1024 * 1024), 1);
  if v_pct >= 85 then
    delete from public.app_perf_logs_v1199c152 where at < now() - interval '7 days';
    get diagnostics v_n = row_count; v_res := v_res || jsonb_build_object('動作記録を7日分にした', v_n);
  end if;
  v_res := v_res || jsonb_build_object('容量（%）', v_pct, '実行した人', v_me.display_name, '保管する境目', v_cut);

  update public.seika_housekeeping_state_v1200c237 set last_run_at = now(), last_result = v_res where id = 1;
  return jsonb_build_object('ok', true, 'result', v_res);
end $$;

-- 圧縮保管の一覧・中身（管理者だけ。Excel で出し直す）
create or replace function public.seika_archive_list_v1200c237()
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare v_me public.profiles;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role <> 'admin' then raise exception '保管した古い記録は管理者だけが見られます' using errcode = '42501'; end if;
  return jsonb_build_object('ok', true, 'rows', coalesce((select jsonb_agg(jsonb_build_object('source', source, 'month', month, 'count', row_count,
           'archived_at', last_archived_at) order by month desc, source) from public.seika_archive_v1200c237), '[]'::jsonb));
end $$;

create or replace function public.seika_archive_get_v1200c237(p_source text, p_month date)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare v_me public.profiles;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role <> 'admin' then raise exception '保管した古い記録は管理者だけが見られます' using errcode = '42501'; end if;
  return jsonb_build_object('ok', true, 'rows',
    coalesce((select rows from public.seika_archive_v1200c237 where source = p_source and month = date_trunc('month', p_month)::date), '[]'::jsonb));
end $$;

revoke all on function public.seika_housekeeping_v1200c237(boolean, numeric, integer) from public, anon;
revoke all on function public.seika_capacity_v1200c237(numeric) from public, anon;
revoke all on function public.seika_archive_list_v1200c237() from public, anon;
revoke all on function public.seika_archive_get_v1200c237(text, date) from public, anon;
grant execute on function public.seika_housekeeping_v1200c237(boolean, numeric, integer) to authenticated, service_role;
grant execute on function public.seika_capacity_v1200c237(numeric) to authenticated, service_role;
grant execute on function public.seika_archive_list_v1200c237() to authenticated, service_role;
grant execute on function public.seika_archive_get_v1200c237(text, date) to authenticated, service_role;

select public.seika_mark_sql_applied('102', '102_データ容量の自動節約.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：今の容量と、1年より前の記録の数（アプリを開いた次の日から少しずつ移ります）
select pg_size_pretty(pg_database_size(current_database())) as 今の容量,
       (select count(*) from public.seika_qr_operation_requests_v1156 where requested_at < now() - interval '90 days') as "90日より古い操作の控え";
