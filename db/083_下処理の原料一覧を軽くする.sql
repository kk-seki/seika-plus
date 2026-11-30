/*
083_下処理の原料一覧を軽くする.sql（v1.199-c183）

目的：下処理（日報・作業）で原料を選ぶときに読む「使える原料の一覧」（hq_prep_available_lots_v1199c117・v1199c120）が、
  使い切った「在庫なし」のロット（約200件・どんどん増える）も全部返していて、1回約420KBあった。本社の電波が弱いと遅くなる。
  「在庫なし」のロットは、①この下処理ですでに使っている原料か、②まだ使える数が残っているもの（確定済みの下処理を直すときなど）だけ返す。
  使える数が0の在庫なしロットは、選んでも使えないので一覧から外れるだけです。「在庫あり」のロットは今までどおり全部返します。
直したこと：2つの関数の「どのロットを返すか」の条件だけ（文字の置き換え）。引数・戻り値・権限は同じ。
前提：データは変わりません。何度実行しても同じ結果になります。
元に戻すとき：条件を where l.status in ('在庫あり','在庫なし'); に戻す。
*/
begin;

do $$
declare src text; out text;
begin
  src := replace(pg_get_functiondef('public.hq_prep_available_lots_v1199c120(uuid)'::regprocedure), E'\r\n', E'\n');
  if position('c183' in src) = 0 then
    out := replace(src, E'from public.hq_lots_v1400 l where l.status in (''在庫あり'',''在庫なし'');',
      E'from public.hq_lots_v1400 l where l.status=''在庫あり''\n    /* c183：在庫なしは、この下処理で使っている原料か、まだ使える数が残っているものだけ */\n    or (l.status=''在庫なし'' and (l.id in (select m.lot_id from public.hq_work_materials_v1500 m where m.work_id=p_work_id)\n        or coalesce(public.hq_c120_available_qty(l.id,p_work_id,baseline,coalesce(w.stock_applied,false)),0)>0));');
    if out = src then raise exception 'v1199c120 の直す場所が見つかりません'; end if;
    execute out;
  end if;

  src := replace(pg_get_functiondef('public.hq_prep_available_lots_v1199c117(uuid)'::regprocedure), E'\r\n', E'\n');
  if position('c183' in src) = 0 then
    out := replace(src, E'  where l.status in (''在庫あり'',''在庫なし'');',
      E'  where l.status=''在庫あり''\n    /* c183：在庫なしは、この下処理で使っている原料か、まだ使える数が残っているものだけ */\n    or (l.status=''在庫なし'' and (l.id in (select m.lot_id from public.hq_work_materials_v1500 m where m.work_id=p_work_id)\n        or coalesce(public.hq_c117_available_qty(l.id,p_work_id),0)>0));');
    if out = src then raise exception 'v1199c117 の直す場所が見つかりません'; end if;
    execute out;
  end if;
end
$$;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when count(*) filter (where position('c183' in prosrc) > 0) = 2 then 'OK' else 'NG' end as "下処理の原料一覧を軽くする"
  from pg_proc where proname in ('hq_prep_available_lots_v1199c120','hq_prep_available_lots_v1199c117');
