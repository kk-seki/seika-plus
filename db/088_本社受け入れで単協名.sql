/*
088_本社受け入れで単協名.sql（v1.199-c195）

目的：本社の受け入れ（品質評価と確定）の画面で、単協名を入れられるようにする。
  hq_set_lot_coop_v1199c195(p_lot_id, p_coop)：本社ロットの単協名だけを書き換える（空なら消す）。
  使える人は受け入れと同じ（admin・hq_worker・hq_receiver）。ほかの項目は変えない。
前提：なし。データは変わりません（関数を足すだけ）。何度実行しても同じ結果になります。
*/
begin;

create or replace function public.hq_set_lot_coop_v1199c195(p_lot_id uuid, p_coop text)
returns jsonb language plpgsql security definer set search_path to '' as $$
declare v public.profiles; c text := nullif(btrim(coalesce(p_coop,'')),'');
begin
  v := public.hq_actor_v1400(array['admin','hq_worker','hq_receiver']);
  if c is not null and char_length(c) > 60 then raise exception '単協名が長すぎます（60文字まで）'; end if;
  update public.hq_lots_v1400 set cooperative_name = c, updated_at = now() where id = p_lot_id;
  if not found then raise exception '原料が見つかりません'; end if;
  return jsonb_build_object('ok', true, 'cooperative_name', c);
end $$;
revoke all on function public.hq_set_lot_coop_v1199c195(uuid, text) from public, anon;
grant execute on function public.hq_set_lot_coop_v1199c195(uuid, text) to authenticated;

select public.seika_mark_sql_applied('088', '088_本社受け入れで単協名.sql');

commit;
notify pgrst, 'reload schema';

-- ===== 確認（OK なら成功） =====
select case when to_regprocedure('public.hq_set_lot_coop_v1199c195(uuid,text)') is not null then 'OK' else 'NG' end as result;
