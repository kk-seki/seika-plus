/*
077_GLOBALGAPの品目の確認.sql（v1.199-c177）

目的：月2回のGAPチェックの GLOBALG.A.P.（GGAP）で、品目も確かめる。
  GLOBALG.A.P. Supply Chain Portal の「Product（品目）＋Country（Japan）」の検索で、その品目の認証がある生産者・グループの一覧が
  ログインなしで見られるので、GGN（本人）か、そのグループの番号が一覧にあるときだけ延ばす（確かめるのは tools/gap_excel_update.py）。
  このSQLは、gap_ggap_apply_v1199c176 が次の結果も受け取って記録するようにする（関数の置き換え。名前・使い方は同じ）：
    item_missing：認証の品目にない（品目の一覧に本人もグループもない）→ 延ばさない
    item_unknown：品目のサイトでの英語名が決まっていない → 延ばさない
  延ばした記録の説明（jgap_items）を「品目はサイトの品目別の一覧で確認」にする。
前提：076 まで実行済みであること。今までのデータは変わりません。何度実行しても同じ結果になります。
元に戻すとき：076 をもう一度実行する。
*/
begin;

create or replace function public.gap_ggap_apply_v1199c176(p_rows jsonb, p_run_id bigint default null)
returns jsonb language plpgsql security definer set search_path to 'pg_catalog','public' as $a$
declare
  x jsonb; c record; v_run bigint; rep jsonb := '[]'::jsonb; cnt jsonb := '{}'::jsonb; st text; res text;
  names text[]; inorm text; n integer; new_exp date; v_coop text; v_item text; v_old date;
  old_sum jsonb; k text;
begin
  if p_rows is null or jsonb_typeof(p_rows) <> 'array' then raise exception '結果がありません' using errcode = '22023'; end if;
  perform pg_advisory_xact_lock(hashtext('qr_gap_certs_v1199c130'));
  if p_run_id is not null and exists (select 1 from public.qr_gap_jgap_runs_v1199c174 where id = p_run_id) then v_run := p_run_id;
  else insert into public.qr_gap_jgap_runs_v1199c174(days) values (60) returning id into v_run;
  end if;

  for x in select value from jsonb_array_elements(p_rows) loop
    v_coop := btrim(coalesce(x->>'coop_name', '')); v_item := btrim(coalesce(x->>'item_name', ''));
    res := coalesce(nullif(x->>'result', ''), 'not_searched');
    new_exp := null; v_old := null;
    if v_coop = '' or v_item = '' then continue; end if;
    names := public.gap_ggap_names_v1199c176(v_coop);
    inorm := public.seika_party_norm_v1280(v_item);
    select count(*) into n from public.qr_gap_certs_v1199c130 g
     where g.certification = 'GGAP' and g.item_norm = inorm
       and (public.gap_jgap_core_v1199c174(g.coop_name) = any(names)
            or public.gap_jgap_core_v1199c174(regexp_replace(normalize(g.coop_name, NFKC), '\([^()]*\)$', '')) = any(names));
    if n = 1 then
      select * into c from public.qr_gap_certs_v1199c130 g
       where g.certification = 'GGAP' and g.item_norm = inorm
         and (public.gap_jgap_core_v1199c174(g.coop_name) = any(names)
              or public.gap_jgap_core_v1199c174(regexp_replace(normalize(g.coop_name, NFKC), '\([^()]*\)$', '')) = any(names))
       for update;
      v_old := c.expires_on;
    end if;

    if res = 'certified' then
      begin new_exp := (x->>'valid_to')::date; exception when others then new_exp := null; end;
      if new_exp is null then st := 'not_searched';
      elsif n = 0 then st := 'not_in_list';
      elsif n > 1 then st := 'ambiguous';
      elsif new_exp > c.expires_on then
        st := 'updated';
        update public.qr_gap_certs_v1199c130 set expires_on = new_exp where coop_norm = c.coop_norm and item_norm = c.item_norm;
        insert into public.qr_gap_auto_updates_v1199c174(run_id, coop_norm, item_norm, coop_name, item_name, certification, old_expires, new_expires, jgap_name, jgap_no, jgap_items)
        values (v_run, c.coop_norm, c.item_norm, c.coop_name, c.item_name, 'GGAP', c.expires_on, new_exp,
                left(coalesce(x->>'group_name', ''), 200), coalesce(x->>'ggn', ''), 'GLOBALG.A.P. IFA（品目はサイトの品目別の一覧で確認）');
      elsif new_exp = c.expires_on then st := 'same';
      else st := 'older';
      end if;
    elsif res = 'expired' then st := 'site_expired';
    elsif res in ('not_found', 'no_ggn', 'not_searched', 'item_missing', 'item_unknown') then st := res;
    else st := 'not_searched';
    end if;

    cnt := jsonb_set(cnt, array[st], to_jsonb(coalesce((cnt->>st)::integer, 0) + 1));
    rep := rep || jsonb_build_array(jsonb_build_object(
      'coop_name', case when n = 1 then c.coop_name else v_coop end,
      'excel_name', v_coop, 'item_name', case when n = 1 then c.item_name else v_item end, 'certification', 'GGAP',
      'expires_on', v_old, 'status', st, 'new_expires', new_exp, 'jgap_name', nullif(x->>'group_name', ''), 'jgap_no', nullif(x->>'ggn', ''),
      'candidates', null));
  end loop;

  select summary into old_sum from public.qr_gap_jgap_runs_v1199c174 where id = v_run;
  old_sum := coalesce(old_sum, '{}'::jsonb);
  for k in select jsonb_object_keys(cnt) loop
    old_sum := jsonb_set(old_sum, array[k], to_jsonb(coalesce((old_sum->>k)::integer, 0) + (cnt->>k)::integer));
  end loop;
  update public.qr_gap_jgap_runs_v1199c174 set summary = old_sum, report = coalesce(report, '[]'::jsonb) || rep where id = v_run;
  return jsonb_build_object('ok', true, 'run_id', v_run, 'summary', cnt, 'report', rep);
end
$a$;
revoke all on function public.gap_ggap_apply_v1199c176(jsonb, bigint) from public, anon, authenticated;
grant execute on function public.gap_ggap_apply_v1199c176(jsonb, bigint) to service_role;

commit;

-- ===== 確認（OK なら成功） =====
select
  (select case when position('item_missing' in pg_get_functiondef('public.gap_ggap_apply_v1199c176(jsonb,bigint)'::regprocedure)) > 0
                and not has_function_privilege('authenticated', 'public.gap_ggap_apply_v1199c176(jsonb,bigint)', 'execute') then 'OK' else 'NG' end) as "GLOBALGAPの品目の確認（アプリからは呼べない）";
