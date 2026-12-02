/*
087_SQLの通知は平田だけ.sql（v1.199-c191）

目的：「まだ本番で実行していないSQLがあります」の知らせを、管理者の中でも平田のアカウントだけに出す（SQLを扱う人だけ）。
  見られる人は「アカウント別の利用状況」と同じ（usage_viewers_v1199c168、今は平田だけ）。ほかの管理者には一覧を返さない（アプリは何も出さない）。
直したこと：seika_sql_applied_list() だけ。記録の表・記録の付け方は同じ。
前提：086 を実行済みであること。データは変わりません。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.seika_sql_applied_list()
returns jsonb language plpgsql stable security definer set search_path = public as $$
begin
  perform public.seika_require_role_v1240('{admin}'::text[]);
  /* 平田（利用状況を見られる人）だけ。ほかの管理者には知らせない */
  if not coalesce(public.can_view_usage_v1199c168(), false) then
    return jsonb_build_object('ok', false, 'hidden', true);
  end if;
  return coalesce((select jsonb_agg(jsonb_build_object('no', no, 'file_name', file_name, 'applied_at', applied_at, 'last_run_at', last_run_at) order by no) from public.seika_sql_applied), '[]'::jsonb);
end $$;
revoke all on function public.seika_sql_applied_list() from public, anon;
grant execute on function public.seika_sql_applied_list() to authenticated;

select public.seika_mark_sql_applied('087', '087_SQLの通知は平田だけ.sql');

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when position('can_view_usage_v1199c168' in pg_get_functiondef('public.seika_sql_applied_list()'::regprocedure)) > 0
             and exists (select 1 from public.seika_sql_applied where no = '087') then 'OK' else 'NG' end as "SQLの通知は平田だけ";
