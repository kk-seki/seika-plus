/*
091_本社下処理_作業終了の取り消しと見守り.sql（v1.199-c217）

平田さんの決定（2026-12-04）：
  A. 作業終了を取り消すボタン：下処理班も押せる。日報を保存する前まで。
     取り消すと「作業中」に戻る。作業終了のときに「作業終了」になった人は作業中に戻る（途中で抜けた人はそのまま）。
  C. 下処理の見守り画面：管理者だけ。作業中・日報待ちの下処理ごとに、いま作業している人・最後の操作と時刻、
     下処理のタブレットが最後に開いた画面（動作の重さの記録＝1分ごと）を出す。
1. hq_prep_end_undo_v1199c217(p_work_id, p_expected_updated_at)：作業終了を取り消す。
   条件：c120 の下処理・状態「入力待ち」・日報を保存していない（report_entered_at が空）・確定していない・在庫に反映していない。
   作業終了で戻す人が、いまほかの作業に入っているときは止める（名前を出す）。
2. hq_prep_watch_v1199c217()：見守り用（読むだけ・管理者だけ）。
何度実行しても同じ結果になります。
*/
begin;

create or replace function public.hq_prep_end_undo_v1199c217(p_work_id uuid, p_expected_updated_at timestamptz)
returns jsonb
language plpgsql
security definer
set search_path to ''
as $function$
declare v public.profiles; w public.hq_works_v1500%rowtype; busy text; n integer; updated timestamptz;
begin
  v:=public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  select * into w from public.hq_works_v1500 where id=p_work_id for update;
  if not found or w.kind<>'下処理' or not w.c120_flow then raise exception '下処理が見つかりません'; end if;
  if w.updated_at is distinct from p_expected_updated_at then
    return jsonb_build_object('ok',false,'conflict',true,'message','他の操作で内容が変わりました。画面を開き直してください');
  end if;
  if w.status='作業中' then raise exception 'この作業はもう作業中です'; end if;
  if w.status<>'入力待ち' or w.ended_at is null then raise exception '作業終了のすぐあと（日報を保存する前）だけ取り消せます'; end if;
  if w.report_entered_at is not null then raise exception '日報を保存したあとは、作業終了を取り消せません。日報の時刻を直してください'; end if;
  if w.confirm_status='確定' or w.stock_applied or coalesce(w.review_status,'draft') not in ('draft') then raise exception '確認・確定に進んだ作業は取り消せません'; end if;
  select string_agg(distinct m.staff_name||'さん（'||coalesce(o.task_name,'')||coalesce('・'||o.raw_item_name,'')||'）','、') into busy
    from public.hq_work_members_v1500 m
    join public.hq_work_members_v1500 om on om.staff_id=m.staff_id and om.work_id<>w.id and om.end_at is null
    join public.hq_works_v1500 o on o.id=om.work_id
   where m.work_id=w.id and m.phase='作業' and m.end_reason='作業終了' and m.end_at=w.ended_at;
  if busy is not null then raise exception '%は、いまほかの作業に入っています。先にそちらを抜けてから取り消してください',busy; end if;
  update public.hq_work_members_v1500 set end_at=null,end_reason=null,fixed_by_name=v.display_name,fixed_at=now()
   where work_id=w.id and phase='作業' and end_reason='作業終了' and end_at=w.ended_at;
  get diagnostics n=row_count;
  update public.hq_works_v1500 set status='作業中',ended_at=null,
    history=history||jsonb_build_array(jsonb_build_object('at',now(),'by',v.display_name,'actor_id',v.id,'action','作業終了を取り消し','before_ended_at',w.ended_at,'reopened',n)),
    updated_at=now()
   where id=w.id returning updated_at into updated;
  return jsonb_build_object('ok',true,'id',w.id,'updated_at',updated,'reopened',n);
end $function$;

revoke all on function public.hq_prep_end_undo_v1199c217(uuid, timestamptz) from public, anon;
grant execute on function public.hq_prep_end_undo_v1199c217(uuid, timestamptz) to authenticated, service_role;

create or replace function public.hq_prep_watch_v1199c217()
returns jsonb
language plpgsql
stable
security definer
set search_path to ''
as $function$
declare result jsonb;
begin
  perform public.seika_require_role_v1240(array['admin']);
  select jsonb_build_object(
    'now', now(),
    'works', coalesce((select jsonb_agg(jsonb_build_object(
        'id',w.id,'kind',w.kind,'task_name',w.task_name,'raw_item_name',w.raw_item_name,'product_name',w.product_name,'place',w.place,
        'status',w.status,'pause_kind',w.pause_kind,'review_status',w.review_status,'started_at',w.started_at,'ended_at',w.ended_at,
        'report_entered_at',w.report_entered_at,'updated_at',w.updated_at,
        'working',coalesce((select jsonb_agg(m.staff_name order by m.start_at) from public.hq_work_members_v1500 m where m.work_id=w.id and m.phase='作業' and m.end_at is null),'[]'::jsonb),
        'on_break',coalesce((select jsonb_agg(distinct m.staff_name) from public.hq_work_members_v1500 m where m.work_id=w.id and m.end_reason in ('休憩','中断')
             and not exists(select 1 from public.hq_work_members_v1500 x where x.work_id=w.id and x.staff_id=m.staff_id and x.end_at is null)),'[]'::jsonb),
        'last',(select h from jsonb_array_elements(coalesce(w.history,'[]'::jsonb)) h order by (h->>'at')::timestamptz desc nulls last limit 1)
      ) order by w.started_at desc)
      from public.hq_works_v1500 w
      where w.kind in ('下処理','作業','清掃') and coalesce(w.confirm_status,'')<>'取消'
        and (w.status in ('作業中','清掃中','入力待ち') or (w.status='完了' and w.review_status in ('draft','returned') and w.work_date>=((now() at time zone 'Asia/Tokyo')::date-1)))),'[]'::jsonb),
    'screens', coalesce((select jsonb_agg(jsonb_build_object('device',x.device,'screen',x.screen,'at',x.at) order by x.at desc)
      from (select distinct on (l.device) l.device,l.screen,l.at from public.app_perf_logs_v1199c152 l
            where l.role='hq_prep' and l.at>now()-interval '12 hours' and l.screen is not null order by l.device,l.at desc) x),'[]'::jsonb)
  ) into result;
  return result;
end $function$;

revoke all on function public.hq_prep_watch_v1199c217() from public, anon;
grant execute on function public.hq_prep_watch_v1199c217() to authenticated, service_role;

select public.seika_mark_sql_applied('091', '091_本社下処理_作業終了の取り消しと見守り.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：2行とも「OK」なら成功です
select '作業終了の取り消し' as 確認項目, case when to_regprocedure('public.hq_prep_end_undo_v1199c217(uuid,timestamptz)') is not null then 'OK' else '要確認' end as 判定
union all
select '下処理の見守り', case when to_regprocedure('public.hq_prep_watch_v1199c217()') is not null then 'OK' else '要確認' end;
