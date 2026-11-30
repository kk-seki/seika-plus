/*
081_起動を軽くする_重複した記録を渡さない.sql（v1.199-c182）

目的：起動のときに読む石岡のアプリのデータ（約2.9MB）を軽くする。
  1. 在庫の記録・廃棄・在庫の動き（records・wasteRecords・movements、約1.2MB）は、同じものが履歴の表（inventory_records・waste_records・
     inventory_movements）に全部あり、アプリは起動のときにその表を読んで合わせている。なので表にあるものは二重に渡さない
     （表にまだ無いものは今までどおり渡す。事務・営業は表の一部しか読まないので全部渡す）。
  2. 本社の人（本社社員・本社事務・荷受け・下処理班）には、使わない特別品目の記録・棚卸し・操作の記録なども渡さない。
  渡さないだけで、保存されているデータは消しません。本社の人はこのデータを保存できない（保存の関数で止まる）ので消えることはありません。
直したこと：読む関数（get_app_state_v187）だけ。
前提：在庫・QRロット・伝票などのデータは変わりません。何度実行しても同じ結果になります。
元に戻すとき：下の関数の c182 の2つの if ブロックを消して実行する。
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

  /* c182：履歴の表と同じ記録は二重に渡さない（事務・営業は除く）。本社の人には使わない大きな記録も渡さない */
  select p.role into v_role from public.profiles p where p.id = auth.uid();
  if coalesce(v_role,'') not in ('clerk','sales') then
    /* 履歴の表にまだ無いもの（念のため）だけを渡す。ふだんは0件 */
    if jsonb_typeof(safe_data->'records') = 'array' then
      safe_data := jsonb_set(safe_data, '{records}', coalesce((select jsonb_agg(e order by o) from jsonb_array_elements(safe_data->'records') with ordinality x(e, o)
        where coalesce(e->>'id','') not in (select t.id::text from public.inventory_records t)), '[]'::jsonb));
    end if;
    if jsonb_typeof(safe_data->'wasteRecords') = 'array' then
      safe_data := jsonb_set(safe_data, '{wasteRecords}', coalesce((select jsonb_agg(e order by o) from jsonb_array_elements(safe_data->'wasteRecords') with ordinality x(e, o)
        where coalesce(e->>'id','') not in (select t.id::text from public.waste_records t)), '[]'::jsonb));
    end if;
    if jsonb_typeof(safe_data->'movements') = 'array' then
      safe_data := jsonb_set(safe_data, '{movements}', coalesce((select jsonb_agg(e order by o) from jsonb_array_elements(safe_data->'movements') with ordinality x(e, o)
        where coalesce(e->>'id','') not in (select t.id::text from public.inventory_movements t)), '[]'::jsonb));
    end if;
  end if;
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
select case when position('c182' in pg_get_functiondef('public.get_app_state_v187(text)'::regprocedure)) > 0 then 'OK' else 'NG' end as "起動を軽くする（重複した記録を渡さない）";
