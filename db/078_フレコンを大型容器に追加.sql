/*
078_フレコンを大型容器に追加.sql（v1.199-c178）

目的：じゃが芋などがフレコン（フレキシブルコンテナ）で入ることがあるので、荷姿に「フレコン」を足し、
  網コンテナ・鉄コンテナ・パレテーナと同じ「大型容器」（基数で数え、重さは実測の総重量）として扱う。
直したこと：大型容器の一覧（'網コンテナ','鉄コンテナ','パレテーナ'）を持っているデータベースの関数7つに、'フレコン' を足す。
  関数の中身はそのままで、一覧の文字だけを置き換える（棚卸し、月末の調整、間違いロットの削除、出庫の訂正、出庫履歴の重さ、本社の単位）。
前提：今までの番号を実行済みであること。今までのデータは変わりません。何度実行しても同じ結果になります（もう入っている関数は飛ばします）。
元に戻すとき：同じやり方で 'フレコン' を外す（下の do ブロックの置き換えを逆にする）。
*/
begin;

do $$
declare
  f record; src text; out text; n integer := 0;
  names text[] := array['confirm_qr_inventory_session','seika_inventory_count_line_kg_v1119','hq_unit_for_v1400','v188_apply_month_end_qr_adjustment',
                        'soft_delete_mistaken_qr_lot_v1119','correct_qr_outbound_v1199c113','list_qr_outbound_history_v1144'];
begin
  for f in select p.oid from pg_proc p join pg_namespace s on s.oid = p.pronamespace
            where s.nspname = 'public' and p.proname = any(names) loop
    src := pg_get_functiondef(f.oid);
    if position('フレコン' in src) > 0 then continue; end if;
    out := replace(replace(src,
      '(''網コンテナ'', ''鉄コンテナ'', ''パレテーナ'')', '(''網コンテナ'', ''鉄コンテナ'', ''パレテーナ'', ''フレコン'')'),
      '(''網コンテナ'',''鉄コンテナ'',''パレテーナ'')', '(''網コンテナ'',''鉄コンテナ'',''パレテーナ'',''フレコン'')');
    if out = src then raise exception '大型容器の一覧が見つかりません：%', f.oid::regprocedure; end if;
    execute out;
    n := n + 1;
  end loop;
  raise notice 'フレコンを足した関数：%', n;
end
$$;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when count(*) = 7 and count(*) filter (where position('フレコン' in pg_get_functiondef(p.oid)) > 0) = 7 then 'OK' else 'NG' end as "フレコンを大型容器に追加（7関数）",
       (select public.hq_unit_for_v1400('フレコン')) as "本社の単位（kg なら OK）"
  from pg_proc p join pg_namespace s on s.oid = p.pronamespace
 where s.nspname = 'public' and p.proname in ('confirm_qr_inventory_session','seika_inventory_count_line_kg_v1119','hq_unit_for_v1400','v188_apply_month_end_qr_adjustment',
                                               'soft_delete_mistaken_qr_lot_v1119','correct_qr_outbound_v1199c113','list_qr_outbound_history_v1144');
