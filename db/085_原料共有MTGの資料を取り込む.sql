/*
085_原料共有MTGの資料を取り込む.sql（v1.199-c188）

目的：毎週水曜の「原料共有MTG」の資料（週間予想原料価格のExcel。デスクネッツの回覧・文書管理で共有）を、
  SEIKA＋の「市場動向・産地状況メモ」に取り込む。いちばん右の週の「価格」と「原料共有MTG 内容」を品目ごとに保存し、
  メモの画面に品目ごとに出す。過去の週も残すので、価格の動きも見られる。担当者が手で書いたメモはそのまま。
作るもの：
  表 market_mtg_notes_v1199c188（MTGの日・週・品目・担当者・価格・内容）
  replace_market_mtg_v1199c188(p_mtg_date, p_week, p_file, p_rows)：管理者・仕入れ担当者だけ。同じMTGの日の分は入れ替え。
  list_market_mtg_v1199c188(p_weeks)：メモを見られる人（管理者・仕入れ担当者・青果社員・営業・事務）。新しいMTGの日から p_weeks 回分。
前提：今までのデータは変わりません。何度実行しても同じ結果になります。
*/
begin;

create table if not exists public.market_mtg_notes_v1199c188(
  id uuid primary key default gen_random_uuid(),
  mtg_date date not null,
  week_label text not null default '',
  file_name text not null default '',
  sort_no integer not null default 0,
  buyer text not null default '',
  src_name text not null,
  spec text not null default '',
  price text not null default '',
  topic text not null default '',
  imported_by_name text not null default '',
  imported_at timestamptz not null default now()
);
create index if not exists market_mtg_notes_v1199c188_date on public.market_mtg_notes_v1199c188(mtg_date desc, sort_no);
alter table public.market_mtg_notes_v1199c188 enable row level security;
revoke all on public.market_mtg_notes_v1199c188 from anon, authenticated;

create or replace function public.replace_market_mtg_v1199c188(p_mtg_date date, p_week text, p_file text, p_rows jsonb)
returns jsonb language plpgsql security definer set search_path = public as $$
declare v_name text; v_n integer;
begin
  perform public.seika_require_role_v1240('{admin,buyer}'::text[]);
  if p_mtg_date is null then raise exception 'MTGの日がありません'; end if;
  if jsonb_typeof(p_rows) <> 'array' or jsonb_array_length(p_rows) = 0 then raise exception '取り込む行がありません'; end if;
  if jsonb_array_length(p_rows) > 500 then raise exception '行が多すぎます'; end if;
  select coalesce(nullif(display_name,''), '') into v_name from public.profiles where id = auth.uid();
  delete from public.market_mtg_notes_v1199c188 where mtg_date = p_mtg_date;
  insert into public.market_mtg_notes_v1199c188(mtg_date, week_label, file_name, sort_no, buyer, src_name, spec, price, topic, imported_by_name)
  select p_mtg_date, left(coalesce(p_week,''),40), left(coalesce(p_file,''),200), o::int,
         left(coalesce(r->>'buyer',''),40), left(btrim(r->>'name'),60), left(coalesce(r->>'spec',''),200),
         left(coalesce(r->>'price',''),300), left(coalesce(r->>'topic',''),3000), coalesce(v_name,'')
    from jsonb_array_elements(p_rows) with ordinality t(r, o)
   where nullif(btrim(r->>'name'),'') is not null;
  get diagnostics v_n = row_count;
  return jsonb_build_object('ok', true, 'mtg_date', p_mtg_date, 'count', v_n);
end $$;

create or replace function public.list_market_mtg_v1199c188(p_weeks integer default 8)
returns jsonb language plpgsql stable security definer set search_path = public as $$
begin
  perform public.seika_require_role_v1240('{admin,buyer,worker,sales,clerk}'::text[]);
  return coalesce((
    select jsonb_agg(to_jsonb(n) - 'id' order by n.mtg_date desc, n.sort_no)
      from public.market_mtg_notes_v1199c188 n
     where n.mtg_date in (select distinct mtg_date from public.market_mtg_notes_v1199c188 order by mtg_date desc limit greatest(1, least(coalesce(p_weeks,8), 30)))
  ), '[]'::jsonb);
end $$;

revoke all on function public.replace_market_mtg_v1199c188(date, text, text, jsonb) from public, anon;
revoke all on function public.list_market_mtg_v1199c188(integer) from public, anon;
grant execute on function public.replace_market_mtg_v1199c188(date, text, text, jsonb) to authenticated;
grant execute on function public.list_market_mtg_v1199c188(integer) to authenticated;

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when to_regclass('public.market_mtg_notes_v1199c188') is not null
             and to_regprocedure('public.replace_market_mtg_v1199c188(date,text,text,jsonb)') is not null
             and to_regprocedure('public.list_market_mtg_v1199c188(integer)') is not null then 'OK' else 'NG' end as "原料共有MTGの取り込み";
