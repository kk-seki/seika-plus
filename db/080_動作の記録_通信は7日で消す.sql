/*
080_動作の記録_通信は7日で消す.sql（v1.199-c180）

目的：動作の重さの記録（app_perf_logs_v1199c152）のうち、全体の約9割を占める「通信の記録」（kind='net'）を7日で消す。
  画面を開いた記録・固まった時間・起動の時間は今までどおり30日残す（アカウント別の利用状況はそのまま使える）。
  表は30日分ためると約60MBの見込みだったが、これで約20MBで止まる。
直したこと：送る関数（log_app_perf_v1199c152）の「古い記録を消す」ところだけ。送る中身・権限は同じ。
  実行したときに、7日より古い通信の記録をすぐに消す。
前提：063 を実行済みであること。在庫・QRロット・伝票などのデータは変わりません。何度実行しても同じ結果になります。
元に戻すとき：063 の送る関数をもう一度実行する（30日で消す）。
*/
begin;

create or replace function public.log_app_perf_v1199c152(p_rows jsonb)
returns integer
language plpgsql
security definer
set search_path = public
as $fn$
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
  /* c180：通信の記録（net）は7日、それ以外（画面・固まった時間・起動）は30日より古いものを消す */
  delete from public.app_perf_logs_v1199c152
   where at < now() - interval '30 days'
      or (kind = 'net' and at < now() - interval '7 days');
  return v_n;
end;
$fn$;

revoke all on function public.log_app_perf_v1199c152(jsonb) from public, anon;
grant execute on function public.log_app_perf_v1199c152(jsonb) to authenticated;

delete from public.app_perf_logs_v1199c152 where kind = 'net' and at < now() - interval '7 days';

commit;

-- ===== 確認（OK なら成功） =====
select case when position('7 days' in prosrc) > 0 then 'OK' else 'NG' end as "通信の記録は7日で消す",
       (select count(*) from public.app_perf_logs_v1199c152 where kind = 'net' and at < now() - interval '7 days') as "7日より古い通信の記録（0 なら OK）"
  from pg_proc where oid = 'public.log_app_perf_v1199c152(jsonb)'::regprocedure;
