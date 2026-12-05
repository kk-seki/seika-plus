/*
092_利用状況_困っている所.sql（v1.199-c219）

平田さんの決定（2026-12-05）：利用状況に「エラーが出た回数と場所」「迷っている所」「重い・固まった画面」を足す。
アプリ（js/33）が、動作の重さの記録に次の2つも送るようになる（この版から。記録は30日で消える）：
  kind='screen'：画面が変わったときの画面の名前と時刻
  kind='error' ：出た知らせ・赤い枠の文（先頭120文字）と、そのときの画面
1. usage_detail_v1199c219(p_user_id, p_days)：1人分のくわしい利用状況（読むだけ）。見られるのは利用状況を見られる人だけ。
   errors  ：画面・文ごとの回数と最後の時刻（多い順20件）
   pingpong：10分の間に同じ画面を3回以上開いたこと（行ったり来たり）。画面ごとの回数
   stay    ：画面にいた時間（次の画面に変わるまで。30分より長いのは閉じていたとみなして数えない）。
             その人の中央値と、全員の中央値。その人が全員の1.5倍以上かつ1分以上の画面に slow=true
   heavy   ：画面ごとの待った時間（固まった時間の合計・3秒以上かかった通信と画面の回数。60秒より長いのは電波が切れていたとみなして数えない）
何度実行しても同じ結果になります。今までのデータは変わりません。
*/
begin;

create or replace function public.usage_detail_v1199c219(p_user_id uuid, p_days integer default 7)
returns jsonb
language plpgsql
stable
security definer
set search_path to 'pg_catalog','public'
as $u$
declare
  v_days integer := least(greatest(coalesce(p_days, 7), 1), 30);
  v_since timestamptz;
  v_first timestamptz;
  v_out jsonb;
begin
  if not public.can_view_usage_v1199c168() then
    raise exception 'この画面は見られません' using errcode = '42501';
  end if;
  v_since := (((now() at time zone 'Asia/Tokyo')::date - (v_days - 1))::timestamp at time zone 'Asia/Tokyo');
  select min(at) into v_first from public.app_perf_logs_v1199c152 where kind = 'screen';

  with
  scr_all as (
    select user_id, screen_name, at,
           extract(epoch from (lead(at) over (partition by user_id order by at) - at)) sec
      from (select user_id, name screen_name, at from public.app_perf_logs_v1199c152 where kind = 'screen' and at >= v_since and user_id is not null) s
  ),
  stay_all as (
    select screen_name, percentile_cont(0.5) within group (order by sec) med, count(*) n
      from scr_all where sec is not null and sec <= 1800 group by screen_name
  ),
  stay_me as (
    select screen_name, percentile_cont(0.5) within group (order by sec) med, count(*) n, max(sec) mx
      from scr_all where user_id = p_user_id and sec is not null and sec <= 1800 group by screen_name
  ),
  me_scr as (
    select screen_name, at,
           count(*) over (partition by screen_name order by at range between interval '10 minutes' preceding and current row) win
      from scr_all where user_id = p_user_id
  ),
  heavy as (
    select screen,
           sum(case when kind = 'long' then ms else 0 end) long_ms,
           count(*) filter (where kind = 'long') long_n,
           count(*) filter (where kind in ('net','page') and ms >= 3000 and ms <= 60000) slow_n,
           max(ms) filter (where kind in ('net','page') and ms <= 60000) max_ms
      from public.app_perf_logs_v1199c152
     where user_id = p_user_id and at >= v_since and kind in ('long','net','page') and screen is not null and screen <> ''
     group by screen
  )
  select jsonb_build_object(
    'days', v_days,
    'since', v_since,
    'screen_log_from', v_first,
    'errors', coalesce((select jsonb_agg(jsonb_build_object('screen', screen, 'text', name, 'n', n, 'last', last) order by n desc, last desc)
        from (select screen, name, count(*) n, max(at) last from public.app_perf_logs_v1199c152
               where kind = 'error' and user_id = p_user_id and at >= v_since group by screen, name order by count(*) desc, max(at) desc limit 20) e), '[]'::jsonb),
    'errors_total', (select count(*) from public.app_perf_logs_v1199c152 where kind = 'error' and user_id = p_user_id and at >= v_since),
    'pingpong', coalesce((select jsonb_agg(jsonb_build_object('screen', screen_name, 'n', n, 'last', last) order by n desc)
        from (select screen_name, count(*) n, max(at) last from me_scr where win = 3 and screen_name not in ('home','hqHome','hqPrepHome','qrHome','login') group by screen_name order by count(*) desc limit 10) p), '[]'::jsonb),
    'stay', coalesce((select jsonb_agg(jsonb_build_object('screen', m.screen_name, 'me_sec', round(m.med), 'all_sec', round(a.med), 'n', m.n, 'max_sec', round(m.mx),
                         'slow', (m.med >= 60 and a.med > 0 and m.med >= a.med * 1.5)) order by (m.med >= 60 and a.med > 0 and m.med >= a.med * 1.5) desc, m.med desc)
        from (select * from stay_me where screen_name <> 'login' order by med desc limit 12) m join stay_all a using (screen_name)), '[]'::jsonb),
    'heavy', coalesce((select jsonb_agg(jsonb_build_object('screen', screen, 'long_sec', round(long_ms / 1000.0, 1), 'long_n', long_n, 'slow_n', slow_n, 'max_sec', round(coalesce(max_ms, 0) / 1000.0, 1))
                         order by long_ms + slow_n * 3000 desc)
        from (select * from heavy where long_ms >= 1000 or slow_n > 0 order by long_ms + slow_n * 3000 desc limit 8) h), '[]'::jsonb)
  ) into v_out;
  return v_out;
end
$u$;
revoke all on function public.usage_detail_v1199c219(uuid, integer) from public, anon;
grant execute on function public.usage_detail_v1199c219(uuid, integer) to authenticated;

create index if not exists app_perf_logs_v1199c152_user_kind_at on public.app_perf_logs_v1199c152(user_id, kind, at);

select public.seika_mark_sql_applied('092', '092_利用状況_困っている所.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：「OK」なら成功です
select '利用状況のくわしい中身' as 確認項目, case when to_regprocedure('public.usage_detail_v1199c219(uuid,integer)') is not null then 'OK' else '要確認' end as 判定;
