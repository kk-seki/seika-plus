/*
097_本社直接入荷の仕入れ担当者.sql（v1.200-c229）

本社に直接入荷したロット（石岡を通らない）には仕入れ担当者が入らず、品質評価が「管理者の確認待ち」になっていた。
石岡を通ったロットは石岡のQRロットの担当者を引き継ぐが、直接入荷にはもとのロットがないため。
平田さんの指摘（2026-12-11）：「石岡の品目と同じ担当者にしてほしい」。
1. hq_buyer_for_item_v1200c229(品目)：石岡のQRロットで、その品目にいちばん多く付いている仕入れ担当者（この1年）。
2. 本社のロットを登録するとき（hq_fill_purchase_staff_v1500）、もとのロットがなければ 1 の担当者を入れる。
3. もう登録されている直接入荷のロットで、担当者が空のものに 1 の担当者を入れる（石岡に入荷のない品目は空のまま＝管理者）。
在庫・評価の内容は変わりません。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.hq_buyer_for_item_v1200c229(p_item text)
returns table(purchase_staff text, purchase_staff_profile_id uuid)
language sql stable security definer
set search_path to ''
as $$
  select q.purchase_staff, q.purchase_staff_profile_id
    from public.qr_lots q
   where btrim(q.item_name) = btrim(coalesce(p_item, ''))
     and coalesce(q.purchase_staff, '') <> ''
     and q.purchase_staff_profile_id is not null
     and q.received_date >= (now() at time zone 'Asia/Tokyo')::date - 365
   group by q.purchase_staff, q.purchase_staff_profile_id
   order by count(*) desc, max(q.received_date) desc
   limit 1
$$;
revoke all on function public.hq_buyer_for_item_v1200c229(text) from public, anon;
grant execute on function public.hq_buyer_for_item_v1200c229(text) to authenticated, service_role;

create or replace function public.hq_fill_purchase_staff_v1500()
returns trigger language plpgsql security definer set search_path to ''
as $$
begin
  if new.source_lot_id is not null and new.purchase_staff is null then
    select q.purchase_staff, q.purchase_staff_profile_id into new.purchase_staff, new.purchase_staff_profile_id
    from public.qr_lots q where q.id = new.source_lot_id;
  end if;
  /* c229：本社直接入荷（もとのロットがない）は、石岡で同じ品目にいちばん多く付いている担当者 */
  if coalesce(new.purchase_staff, '') = '' then
    select b.purchase_staff, b.purchase_staff_profile_id into new.purchase_staff, new.purchase_staff_profile_id
    from public.hq_buyer_for_item_v1200c229(new.item_name) b;
  end if;
  return new;
exception when others then
  return new;
end $$;

update public.hq_lots_v1400 h
   set purchase_staff = b.purchase_staff, purchase_staff_profile_id = b.purchase_staff_profile_id
  from (select distinct item_name from public.hq_lots_v1400 where coalesce(purchase_staff, '') = '' and source_lot_id is null) i
  cross join lateral public.hq_buyer_for_item_v1200c229(i.item_name) b
 where h.item_name = i.item_name and coalesce(h.purchase_staff, '') = '' and h.source_lot_id is null;

select public.seika_mark_sql_applied('097', '097_本社直接入荷の仕入れ担当者.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：品目ごとの直接入荷のロットと担当者（担当者が空の品目は、石岡に入荷がない品目です）
select item_name as 品目, coalesce(nullif(purchase_staff, ''), '（なし＝管理者）') as 仕入れ担当者, count(*) as ロット数
  from public.hq_lots_v1400 where source_lot_id is null group by 1, 2 order by 3 desc;
