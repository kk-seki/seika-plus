/*
079_フレコンを大型容器から外す.sql（v1.199-c179）

目的：078 で「フレコン」を大型容器（基数＋総重量）にしたが、フレコンは1つずつ量目が決まっているので、
  ダンボール・紙袋と同じ通常ロット（数量×量目）に戻す。078 で足した 'フレコン' を7関数から外すだけ（中身は文字の置き換えのみ）。
  量目が少ない「半端」は、アプリ側で別ロット（別QR）として登録するのでSQLはいりません。
前提：078 を実行済みであること。今までのデータは変わりません（フレコンのロットはまだ0件）。何度実行しても同じ結果になります。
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
    if position('フレコン' in src) = 0 then continue; end if;
    out := replace(replace(src,
      '(''網コンテナ'', ''鉄コンテナ'', ''パレテーナ'', ''フレコン'')', '(''網コンテナ'', ''鉄コンテナ'', ''パレテーナ'')'),
      '(''網コンテナ'',''鉄コンテナ'',''パレテーナ'',''フレコン'')', '(''網コンテナ'',''鉄コンテナ'',''パレテーナ'')');
    if position('フレコン' in out) > 0 then raise exception '外しきれませんでした：%', f.oid::regprocedure; end if;
    execute out;
    n := n + 1;
  end loop;
  raise notice 'フレコンを外した関数：%', n;
end
$$;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when count(*) = 7 and count(*) filter (where position('フレコン' in pg_get_functiondef(p.oid)) > 0) = 0 then 'OK' else 'NG' end as "フレコンを大型容器から外す（7関数）",
       (select public.hq_unit_for_v1400('フレコン')) as "本社の単位（ケース なら OK）"
  from pg_proc p join pg_namespace s on s.oid = p.pronamespace
 where s.nspname = 'public' and p.proname in ('confirm_qr_inventory_session','seika_inventory_count_line_kg_v1119','hq_unit_for_v1400','v188_apply_month_end_qr_adjustment',
                                               'soft_delete_mistaken_qr_lot_v1119','correct_qr_outbound_v1199c113','list_qr_outbound_history_v1144');
