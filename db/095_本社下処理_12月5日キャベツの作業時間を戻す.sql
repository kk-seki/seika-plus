/*
095_本社下処理_12月5日キャベツの作業時間を戻す.sql（v1.199-c223・データの直し）

平田さんの決定（2026-12-07）：「戻してください」
12/5 キャベツ（ecdeeedd-df4e-43d7-ba01-6804e438fd5f・確定済み）で、昼休憩（11:32）の「再開」が押されないまま午後の作業が続き、
15:41 に再開された。下処理班が 15:47〜15:48 に作業時間を直していたが、日報の保存で休憩（11:32〜15:41）の時間が差し引かれ、消えた。
作業の記録（history の「作業時間の修正」）どおりに戻す：
  ・クリスティナ・ラクシュミ・ススミタ：12:30〜15:30 を足す
  ・大内 せつ子・根本 百合子・江橋 泰子：開始 15:41 → 15:30
  ・休憩（11:32〜15:41）の対象から、この6人を外す（あとで日報を直しても、また差し引かれないように）
在庫・原料・出来高は変えない。何度実行しても同じ結果になります（2回目は何もしない）。
*/
begin;

do $$
declare w uuid:='ecdeeedd-df4e-43d7-ba01-6804e438fd5f';
  six uuid[]:=array['65f1555e-b377-41d8-86f9-15bae8845e56','ded17ded-75c5-4d34-8cec-549ed63dd49f','426fd5a0-2727-48e9-8f58-44d04d650d25',
                    'db81a1c3-8885-4e80-8810-a307f7c205c5','af463462-666c-4cc3-8ad8-a8a8a0c22e2b','834c14a7-01d4-4bab-8491-a1a8ceef26d4']::uuid[];
  three uuid[]:=array['65f1555e-b377-41d8-86f9-15bae8845e56','ded17ded-75c5-4d34-8cec-549ed63dd49f','426fd5a0-2727-48e9-8f58-44d04d650d25']::uuid[];
  n_add integer; n_fix integer;
begin
  if exists(select 1 from public.hq_works_v1500 where id=w and history @> '[{"action":"12/5の作業時間を記録どおりに戻す"}]') then
    raise notice 'もう戻してあります'; return;
  end if;
  insert into public.hq_work_members_v1500(work_id,staff_id,staff_name,team,phase,start_at,end_at,end_reason,fixed_by_name,fixed_at)
    select w,s.id,s.name,s.team,'作業','2026-12-05 12:30:00+09','2026-12-05 15:30:00+09','日報保存','平田（記録どおりに戻す）',now()
    from public.hq_staff_v1500 s where s.id=any(three)
      and not exists(select 1 from public.hq_work_members_v1500 m where m.work_id=w and m.staff_id=s.id and m.start_at='2026-12-05 12:30:00+09');
  get diagnostics n_add=row_count;
  update public.hq_work_members_v1500 set start_at='2026-12-05 15:30:00+09',fixed_by_name='平田（記録どおりに戻す）',fixed_at=now()
   where work_id=w and staff_id=any(array['db81a1c3-8885-4e80-8810-a307f7c205c5','af463462-666c-4cc3-8ad8-a8a8a0c22e2b','834c14a7-01d4-4bab-8491-a1a8ceef26d4']::uuid[])
     and start_at='2026-12-05 15:41:44+09';
  get diagnostics n_fix=row_count;
  update public.hq_work_pauses_v1199c116 set excluded_staff_ids=array(select distinct x from unnest(excluded_staff_ids||six) x order by x)
   where work_id=w and kind='休憩' and start_at='2026-12-05 11:32:52+09';
  update public.hq_works_v1500 set report_breaks=(select jsonb_agg(case when b->>'start_at'='2026-12-05T02:32:52+00:00'
        then jsonb_set(b,'{excluded_staff_ids}',to_jsonb(array(select distinct x from unnest(array(select jsonb_array_elements_text(b->'excluded_staff_ids'))::uuid[]||six) x order by x))) else b end)
      from jsonb_array_elements(report_breaks) b),
    history=history||jsonb_build_array(jsonb_build_object('at',now(),'by','平田（SQL 095）','action','12/5の作業時間を記録どおりに戻す','added',n_add,'start_fixed',n_fix))
   where id=w;
  raise notice '足した行 %、開始を直した行 %',n_add,n_fix;
end $$;

select public.seika_mark_sql_applied('095', '095_本社下処理_12月5日キャベツの作業時間を戻す.sql');

commit;

-- 確認：「OK」なら成功です（12:30〜15:30 が3人、15:30開始が3人）
select '12/5キャベツの作業時間' as 確認項目,
  case when (select count(*) from public.hq_work_members_v1500 where work_id='ecdeeedd-df4e-43d7-ba01-6804e438fd5f' and start_at='2026-12-05 12:30:00+09' and end_at='2026-12-05 15:30:00+09')=3
        and (select count(*) from public.hq_work_members_v1500 where work_id='ecdeeedd-df4e-43d7-ba01-6804e438fd5f' and start_at='2026-12-05 15:30:00+09')=3 then 'OK' else '要確認' end as 判定;
