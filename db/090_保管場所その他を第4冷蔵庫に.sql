/*
090_保管場所その他を第4冷蔵庫に.sql（v1.199-c203）

目的：QRロットの保管場所「その他」を「第4冷蔵庫」に名前を変える（どこか分かるように）。
変えること：
  1) 保管場所が「その他」のQRロットを「第4冷蔵庫」に書き換える（在庫あり・在庫なしとも。移動の履歴には残さない＝名前の付け替え）。
  2) 保管場所の一覧 qr_storage_locations の「その他」を「第4冷蔵庫」に。
  3) 保管場所の移動 move_qr_lot_location_v1260：選べる場所の「その他」を「第4冷蔵庫」に。
  4) 棚卸しの確定 confirm_qr_inventory_session：第2冷蔵庫の棚卸しに第4冷蔵庫のロットも入れる（アプリと同じ。片岡冷蔵庫と同じあつかい）。
前提：なし。何度実行しても同じ結果になります。
元に戻すとき：上の逆（第4冷蔵庫→その他）を同じ手順で。
*/
begin;

-- QRロットの書き込みの見張り（アプリの人のための決まり）はこのSQLの実行者（データベースの持ち主）には当てはまらないので、
-- この1行のあいだだけ見張りを止める（transaction の中だけ・終わると自動で元に戻る）。
-- 見張りの代わりに、更新日時と同期の日時はここで入れる（ほかの端末にも名前の変更が届くように）。
set local session_replication_role = replica;
update public.qr_lots set storage_location = '第4冷蔵庫', updated_at = now(), synced_at = clock_timestamp() where storage_location = 'その他';
set local session_replication_role = origin;

update public.qr_storage_locations set name = '第4冷蔵庫', updated_at = now()
 where name = 'その他' and not exists (select 1 from public.qr_storage_locations where name = '第4冷蔵庫');

do $do$
declare d text; n text;
begin
  d := pg_get_functiondef('public.move_qr_lot_location_v1260(uuid,text,text)'::regprocedure);
  n := replace(d, $q$('第2冷蔵庫','第3冷蔵庫','片岡冷蔵庫','その他')$q$, $q$('第2冷蔵庫','第3冷蔵庫','片岡冷蔵庫','第4冷蔵庫')$q$);
  if n <> d then execute n; end if;

  select pg_get_functiondef(p.oid) into d from pg_proc p join pg_namespace s on s.oid = p.pronamespace
   where s.nspname = 'public' and p.proname = 'confirm_qr_inventory_session';
  n := replace(d, $q$not in ('第2冷蔵庫', '片岡冷蔵庫'))$q$, $q$not in ('第2冷蔵庫', '片岡冷蔵庫', '第4冷蔵庫'))$q$);
  if n <> d then execute n; end if;
end $do$;

select public.seika_mark_sql_applied('090', '090_保管場所その他を第4冷蔵庫に.sql');

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when not exists (select 1 from public.qr_lots where storage_location = 'その他')
  and exists (select 1 from public.qr_storage_locations where name = '第4冷蔵庫')
  and pg_get_functiondef('public.move_qr_lot_location_v1260(uuid,text,text)'::regprocedure) like '%''片岡冷蔵庫'',''第4冷蔵庫''%'
  and (select pg_get_functiondef(p.oid) from pg_proc p join pg_namespace s on s.oid = p.pronamespace where s.nspname = 'public' and p.proname = 'confirm_qr_inventory_session') like '%''片岡冷蔵庫'', ''第4冷蔵庫''%'
  then 'OK' else 'NG' end as result;
