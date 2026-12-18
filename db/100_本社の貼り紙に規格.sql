/*
100_本社の貼り紙に規格.sql（v1.200-c234）

石岡のロットに規格（例：南瓜の「5玉」「6玉」、メークインの「M」「LM」）を入れていても、
本社へ移動したロット（本社移動用の貼り紙）には規格が出なかった。
同じ品目で貼り紙が2枚に分かれる理由が分からない（平田さんの指摘 2026-12-18）。

本社の貼り紙は、本社ロットのメモにある「規格：〇〇」を品名の横に出す（本社直接入荷はすでにそうなっている）。
1. hq_spec_from_qr_memo_v1200c234(メモ)：石岡のQRロットのメモから、見えている規格（パレット印刷の印を除いた文字）を取り出す。
2. 本社ロットを登録するとき、もとの石岡のロットに規格があれば、本社ロットのメモに「規格：〇〇」を足す（トリガー）。
3. もう登録されている「石岡から」の本社ロットで、規格が入っていないものにも足す。
在庫・数量・評価は変わりません。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.hq_spec_from_qr_memo_v1200c234(p_memo text)
returns text language sql immutable
set search_path to ''
as $$
  select nullif(left(replace(btrim(regexp_replace(
           regexp_replace(coalesce(p_memo, ''), '\n?\[QR_PALLET_PRINT:[^\]]+\]', '', 'g'),
           '\s+', ' ', 'g')), ' / ', '／'), 20), '')
$$;
grant execute on function public.hq_spec_from_qr_memo_v1200c234(text) to authenticated, service_role;

create or replace function public.hq_fill_spec_v1200c234()
returns trigger language plpgsql security definer set search_path to ''
as $$
declare v_spec text;
begin
  if new.source_lot_id is not null and position('規格：' in coalesce(new.memo, '')) = 0 then
    select public.hq_spec_from_qr_memo_v1200c234(q.memo) into v_spec
      from public.qr_lots q where q.id = new.source_lot_id;
    if v_spec is not null then
      new.memo := case when coalesce(btrim(new.memo), '') = '' then '規格：' || v_spec
                       else new.memo || ' / 規格：' || v_spec end;
    end if;
  end if;
  return new;
exception when others then
  return new;
end $$;

drop trigger if exists hq_fill_spec_v1200c234 on public.hq_lots_v1400;
create trigger hq_fill_spec_v1200c234 before insert on public.hq_lots_v1400
  for each row execute function public.hq_fill_spec_v1200c234();

update public.hq_lots_v1400 h
   set memo = case when coalesce(btrim(h.memo), '') = '' then '規格：' || s.spec
                   else h.memo || ' / 規格：' || s.spec end
  from (select h2.id, public.hq_spec_from_qr_memo_v1200c234(q.memo) spec
          from public.hq_lots_v1400 h2 join public.qr_lots q on q.id = h2.source_lot_id
         where h2.source_lot_id is not null) s
 where s.id = h.id and s.spec is not null and position('規格：' in coalesce(h.memo, '')) = 0;

select public.seika_mark_sql_applied('100', '100_本社の貼り紙に規格.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：規格が入った本社ロット（新しい順）
select item_name as 品目, memo as メモ, status as 状態, created_at::date as 登録日
  from public.hq_lots_v1400 where position('規格：' in coalesce(memo, '')) > 0 order by created_at desc limit 20;
