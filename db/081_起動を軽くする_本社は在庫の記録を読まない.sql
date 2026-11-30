/*
081_起動を軽くする_本社は在庫の記録を読まない.sql（v1.199-c182）

目的：起動のときに読む石岡のアプリのデータ（約2.7MB）のうち、本社の人（本社社員・本社事務・荷受け・下処理班）が使わない
  在庫の記録・特別品目の記録・廃棄・棚卸し・操作の記録などを、本社の人には渡さない。本社の人の起動が軽くなる。
  本社の人はこのデータを保存できない（保存の関数で止まる）ので、渡さなくてもデータが消えることはありません。
直したこと：読む関数（get_app_state_v187）だけ。石岡の人（管理者・青果社員・仕入れ・事務・営業・閲覧）には今までどおり全部渡す。
前提：在庫・QRロット・伝票などのデータは変わりません。何度実行しても同じ結果になります。
元に戻すとき：下の関数の「本社の人には渡さない」の if ブロックを消して実行する。
*/
begin;

create or replace function public.get_app_state_v187(p_id text)
 returns jsonb
 language plpgsql
 stable security definer
 set search_path to 'pg_catalog', 'public'
as $function$
declare
  r public.app_state%rowtype;
  safe_data jsonb;
  v_role text;
begin
  if not public.is_active_user() then
    raise exception 'AUTH_REQUIRED' using errcode = '42501';
  end if;

  select * into r
  from public.app_state
  where id = p_id;

  if not found then
    return jsonb_build_object('ok', false, 'code', 'NOT_FOUND');
  end if;

  safe_data := coalesce(r.data, '{}'::jsonb);
  safe_data := jsonb_set(
    safe_data,
    '{users}',
    coalesce((
      select jsonb_agg(
        (u - 'password' - 'passwordBaseReset')
        order by u->>'id'
      )
      from jsonb_array_elements(coalesce(safe_data->'users', '[]'::jsonb)) u
    ), '[]'::jsonb),
    true
  );

  /* c182：本社の人には、使わない大きな記録を渡さない（本社の人は保存できないので消えることはない） */
  select p.role into v_role from public.profiles p where p.id = auth.uid();
  if v_role in ('hq_worker','hq_clerk','hq_receiver','hq_prep') then
    safe_data := safe_data - 'records' - 'specialRecords' - 'wasteRecords' - 'inventoryCounts' - 'operationLogs'
                           - 'movements' - 'monthlyArchives' - 'historyCleanups' - 'duplicateDeleteLogs' - 'optimalStockChangeLogs';
  end if;

  return jsonb_build_object(
    'ok', true,
    'id', r.id,
    'data', safe_data,
    'version', r.version,
    'updated_at', r.updated_at
  );
end
$function$;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when position('hq_receiver' in pg_get_functiondef('public.get_app_state_v187(text)'::regprocedure)) > 0 then 'OK' else 'NG' end as "本社の人は大きな記録を読まない";
