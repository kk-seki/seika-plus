/*
098_本社の品目の仕入れ担当者_固定.sql（v1.200-c229）

平田さんの決定（2026-12-11）：本社直接入荷の 里芋・セロリ の仕入れ担当者は坂本さん。
青葱は本社の事務員が発注しているので、決まった仕入れ担当者はいない（品質評価は今までどおり管理者が確認）。
1. hq_item_buyer_v1200c229：品目ごとに決めた仕入れ担当者（石岡の記録より先に使う）。里芋・セロリ＝坂本 美穂。
2. hq_buyer_for_item_v1200c229(品目)：1 にあればそれ、なければ石岡のQRロットでいちばん多い担当者（097 のまま）。
3. もう登録されている直接入荷の 里芋・セロリ（担当者が空のもの）に坂本さんを入れる。
何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.hq_item_buyer_v1200c229(
  item_name text primary key,
  legacy_user_id text not null,
  updated_at timestamptz not null default now()
);
alter table public.hq_item_buyer_v1200c229 enable row level security;
drop policy if exists hq_item_buyer_v1200c229_read on public.hq_item_buyer_v1200c229;
create policy hq_item_buyer_v1200c229_read on public.hq_item_buyer_v1200c229 for select to authenticated using (true);
revoke all on public.hq_item_buyer_v1200c229 from public, anon, authenticated;
grant select on public.hq_item_buyer_v1200c229 to authenticated;

insert into public.hq_item_buyer_v1200c229(item_name, legacy_user_id) values ('里芋','sakamoto'),('セロリ','sakamoto')
on conflict (item_name) do update set legacy_user_id = excluded.legacy_user_id, updated_at = now();

create or replace function public.hq_buyer_for_item_v1200c229(p_item text)
returns table(purchase_staff text, purchase_staff_profile_id uuid)
language sql stable security definer
set search_path to ''
as $$
  select x.purchase_staff, x.purchase_staff_profile_id from (
    select p.display_name as purchase_staff, p.id as purchase_staff_profile_id, 0 as pri, 0::bigint as n, null::date as last
      from public.hq_item_buyer_v1200c229 f join public.profiles p on p.legacy_user_id = f.legacy_user_id and p.active
     where f.item_name = btrim(coalesce(p_item, ''))
    union all
    select q.purchase_staff, q.purchase_staff_profile_id, 1, count(*), max(q.received_date)
      from public.qr_lots q
     where btrim(q.item_name) = btrim(coalesce(p_item, ''))
       and coalesce(q.purchase_staff, '') <> ''
       and q.purchase_staff_profile_id is not null
       and q.received_date >= (now() at time zone 'Asia/Tokyo')::date - 365
     group by q.purchase_staff, q.purchase_staff_profile_id
  ) x
  order by x.pri, x.n desc, x.last desc nulls last
  limit 1
$$;
revoke all on function public.hq_buyer_for_item_v1200c229(text) from public, anon;
grant execute on function public.hq_buyer_for_item_v1200c229(text) to authenticated, service_role;

update public.hq_lots_v1400 h
   set purchase_staff = b.purchase_staff, purchase_staff_profile_id = b.purchase_staff_profile_id
  from (select distinct item_name from public.hq_lots_v1400 where coalesce(purchase_staff, '') = '' and source_lot_id is null) i
  cross join lateral public.hq_buyer_for_item_v1200c229(i.item_name) b
 where h.item_name = i.item_name and coalesce(h.purchase_staff, '') = '' and h.source_lot_id is null;

select public.seika_mark_sql_applied('098', '098_本社の品目の仕入れ担当者_固定.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：品目ごとの直接入荷のロットと担当者（青葱は担当者なし＝管理者）
select item_name as 品目, coalesce(nullif(purchase_staff, ''), '（なし＝管理者）') as 仕入れ担当者, count(*) as ロット数
  from public.hq_lots_v1400 where source_lot_id is null group by 1, 2 order by 3 desc;
