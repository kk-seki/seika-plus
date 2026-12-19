/*
101_廃棄報告書.sql（v1.200-c236）

石岡の廃棄で、同じ品目・同じ日の廃棄の合計金額が3万円を超えたら、仕入れ担当者が廃棄報告書を出す（平田さん 2026-12-19）。
・数えるもの：石岡のQR廃棄（ロットの「廃棄」）とトリミング廃棄（日報の廃棄。ロットごとに使用原料の割合で分けた金額）。
・同じ品目で同じ日なら全部の合計。別の日はそれぞれ別に数える。
・金額がまだ出ていない廃棄（仕入価格表に価格がない）は「金額未計算」として管理者に知らせる。
・じゃがいも類は品種によって担当が違うため、担当者を決めない（平田さんが判断して連絡する）。本社直接入荷の担当者の自動決定（SQL 097）でも、じゃがいも類は石岡の入荷から決めない。

1. waste_reports_v1200c236：廃棄報告書の「提出済み」（日付×品目）。
2. seika_is_potato_v1200c236(品目名)：じゃがいも類か。
3. list_waste_reports_v1200c236(p_from, p_to)：報告書が必要な廃棄（合計3万円超え）と、金額未計算がある廃棄の一覧。
4. set_waste_report_v1200c236(p_date, p_item, p_submitted)：提出済みにする／取り消す。
在庫・廃棄の記録そのものは変えません。何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.waste_reports_v1200c236(
  waste_date date not null,
  item_name text not null,
  submitted_at timestamptz,
  submitted_by uuid,
  submitted_by_name text,
  primary key (waste_date, item_name)
);
alter table public.waste_reports_v1200c236 enable row level security;
revoke all on public.waste_reports_v1200c236 from anon, authenticated;

create or replace function public.seika_is_potato_v1200c236(p_name text)
returns boolean language sql immutable
set search_path to ''
as $$
  select coalesce(p_name, '') !~ 'さつま|薩摩'
     and coalesce(p_name, '') ~ '(じゃが|ジャガ|馬鈴薯|男爵|さやか|トヨシロ|オホーツクチップ|キタカムイ|メークイン|とうや|北海黄金|キタアカリ|北あかり|きたあかり|インカのめざめ|シャドークイーン|ながさき黄金|スノーマーチ|十勝こがね|キタムラサキ|インカのひとみ|ニシユタカ|アイユタカ|デジマ|はるか|ピルカ)'
$$;

-- じゃがいも類は、本社の直接入荷でも石岡の入荷から担当者を決めない（固定の担当者を入れたときだけ）
create or replace function public.hq_buyer_for_item_v1200c229(p_item text)
returns table(purchase_staff text, purchase_staff_profile_id uuid)
language sql stable security definer
set search_path to ''
as $fn$
  select x.purchase_staff, x.purchase_staff_profile_id from (
    select p.display_name as purchase_staff, p.id as purchase_staff_profile_id, 0 as pri, 0::bigint as n, null::date as last
      from public.hq_item_buyer_v1200c229 f join public.profiles p on p.legacy_user_id = f.legacy_user_id and p.active
     where f.item_name = btrim(coalesce(p_item, ''))
    union all
    select q.purchase_staff, q.purchase_staff_profile_id, 1, count(*), max(q.received_date)
      from public.qr_lots q
     where btrim(q.item_name) = btrim(coalesce(p_item, ''))
       and not public.seika_is_potato_v1200c236(p_item)
       and coalesce(q.purchase_staff, '') <> ''
       and q.purchase_staff_profile_id is not null
       and q.received_date >= (now() at time zone 'Asia/Tokyo')::date - 365
     group by q.purchase_staff, q.purchase_staff_profile_id
  ) x
  order by x.pri, x.n desc, x.last desc nulls last
  limit 1
$fn$;

create or replace function public.list_waste_reports_v1200c236(p_from date, p_to date default null)
returns jsonb language plpgsql stable security definer
set search_path to ''
as $$
declare
  v_me public.profiles;
  v_to date := coalesce(p_to, (now() at time zone 'Asia/Tokyo')::date);
  v_from date;
  v_trim jsonb;
  v_out jsonb;
begin
  v_me := public.seika_v1144_require_active_profile();
  v_from := greatest(coalesce(p_from, v_to - 60), v_to - 366);
  v_trim := coalesce(public.list_trimming_waste_v1640(v_from, v_to) -> 'rows', '[]'::jsonb);

  with qr as (
    select (m.occurred_at at time zone 'Asia/Tokyo')::date d, m.item_name item, 'qr'::text src, m.id::text src_id,
           m.lot_no, l.received_date, l.supplier, l.origin, l.cooperative_name,
           m.qty, m.unit, nullif(m.weight, 0) weight, m.reason, m.memo, m.waste_amount_yen yen,
           l.purchase_staff staff, l.purchase_staff_profile_id staff_id, m.user_name
      from public.qr_lot_movements m
      left join public.qr_lots l on l.id = m.lot_id
     where m.movement_type = '廃棄' and m.cancelled_at is null and m.reversed_operation_id is null
       and not coalesce(public.seika_qr_operation_cancelled_v1162(m.operation_id::text), false)
       and (m.occurred_at at time zone 'Asia/Tokyo')::date between v_from and v_to
  ), tr as (
    select (r ->> 'date')::date d, r ->> 'item_name' item, 'trim'::text src, r ->> 'source_id' src_id,
           r ->> 'lot_no' lot_no, l.received_date, l.supplier, l.origin, l.cooperative_name,
           null::numeric qty, null::text unit, (r ->> 'weight')::numeric weight, 'トリミング廃棄'::text reason,
           r ->> 'memo' memo, (r ->> 'waste_amount_yen')::numeric yen,
           l.purchase_staff staff, l.purchase_staff_profile_id staff_id, r ->> 'user_name' user_name
      from jsonb_array_elements(v_trim) r
      left join public.qr_lots l on l.qr_key = r ->> 'qr_key'
  ), allr as (
    select x.*, public.seika_is_potato_v1200c236(x.item) potato from (select * from qr union all select * from tr) x
  ), g as (
    select d, item,
           sum(coalesce(yen, 0)) total,
           count(*) filter (where yen is null) unpriced,
           coalesce(bool_or(staff_id = v_me.id and not potato), false) mine,
           bool_or(potato or coalesce(btrim(staff), '') = '') no_staff,
           array_remove(array_agg(distinct case when potato then null else nullif(btrim(staff), '') end), null) staffs,
           jsonb_agg(jsonb_build_object(
             'source', src, 'source_id', src_id, 'lot_no', lot_no, 'received_date', received_date,
             'supplier', supplier, 'origin', origin, 'cooperative_name', cooperative_name,
             'qty', qty, 'unit', unit, 'weight', weight, 'reason', reason, 'memo', memo,
             'yen', yen, 'staff', case when potato then null else staff end, 'user_name', user_name
           ) order by src, lot_no) rows
      from allr group by d, item
  )
  select jsonb_agg(jsonb_build_object(
           'date', g.d, 'item', g.item, 'total_yen', round(g.total), 'over', g.total > 30000,
           'unpriced', g.unpriced, 'mine', g.mine, 'no_staff', g.no_staff, 'staffs', to_jsonb(g.staffs),
           'rows', g.rows, 'submitted_at', w.submitted_at, 'submitted_by', w.submitted_by_name
         ) order by g.d desc, g.item)
    into v_out
    from g left join public.waste_reports_v1200c236 w on w.waste_date = g.d and w.item_name = g.item
   where g.total > 30000 or g.unpriced > 0;

  return jsonb_build_object('ok', true, 'threshold', 30000, 'from', v_from, 'to', v_to,
                            'me', v_me.display_name, 'groups', coalesce(v_out, '[]'::jsonb));
end $$;

create or replace function public.set_waste_report_v1200c236(p_date date, p_item text, p_submitted boolean)
returns jsonb language plpgsql security definer
set search_path to ''
as $$
declare v_me public.profiles;
begin
  v_me := public.seika_v1144_require_active_profile();
  if v_me.role not in ('admin', 'buyer', 'sales', 'clerk') then
    raise exception '廃棄報告書の提出を記録できるのは、管理者・仕入れ担当・営業・事務です' using errcode = '42501';
  end if;
  if p_date is null or btrim(coalesce(p_item, '')) = '' then
    raise exception '日付と品目が必要です' using errcode = '22023';
  end if;
  if p_submitted then
    insert into public.waste_reports_v1200c236(waste_date, item_name, submitted_at, submitted_by, submitted_by_name)
    values (p_date, btrim(p_item), now(), v_me.id, v_me.display_name)
    on conflict (waste_date, item_name) do update
      set submitted_at = now(), submitted_by = excluded.submitted_by, submitted_by_name = excluded.submitted_by_name;
  else
    delete from public.waste_reports_v1200c236 where waste_date = p_date and item_name = btrim(p_item);
  end if;
  return jsonb_build_object('ok', true);
end $$;

revoke all on function public.list_waste_reports_v1200c236(date, date) from public, anon;
revoke all on function public.set_waste_report_v1200c236(date, text, boolean) from public, anon;
grant execute on function public.list_waste_reports_v1200c236(date, date) to authenticated, service_role;
grant execute on function public.set_waste_report_v1200c236(date, text, boolean) to authenticated, service_role;
grant execute on function public.seika_is_potato_v1200c236(text) to authenticated, service_role;

select public.seika_mark_sql_applied('101', '101_廃棄報告書.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：関数ができていること
select proname as 関数 from pg_proc
 where proname in ('list_waste_reports_v1200c236', 'set_waste_report_v1200c236', 'seika_is_potato_v1200c236') order by 1;
