/*
099_仕入先・単協名の読み方.sql（v1.200-c232）

平田さんの決定（2026-12-15）：外国人スタッフが漢字の仕入先・単協名を入れやすくする。
1. qr_party_names_v1280 に reading（ひらがなの読み方）を足す。ローマ字はアプリが読み方から作る。
   読み方は AI（Edge Function seika-ai の readings）が空のものに入れる。
   人が直したいときは管理者が直せる（2）。
2. qr_party_reading_set_v1200c232(kind, name, reading)：読み方を直す（管理者）。
何度実行しても同じ結果になります。今までの名前・候補は変わりません。
*/
begin;

alter table public.qr_party_names_v1280 add column if not exists reading text not null default '';
alter table public.qr_party_names_v1280 add column if not exists reading_by text not null default '';

create or replace function public.qr_party_reading_set_v1200c232(p_kind text, p_name text, p_reading text)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog','public'
as $f$
declare v_n integer;
begin
  perform public.seika_require_role_v1240(array['admin']);
  update public.qr_party_names_v1280
     set reading = left(btrim(coalesce(p_reading, '')), 80), reading_by = 'person'
   where kind = p_kind and norm = public.seika_party_norm_v1280(p_name);
  get diagnostics v_n = row_count;
  return jsonb_build_object('ok', v_n > 0);
end
$f$;
revoke all on function public.qr_party_reading_set_v1200c232(text, text, text) from public, anon;
grant execute on function public.qr_party_reading_set_v1200c232(text, text, text) to authenticated, service_role;

select public.seika_mark_sql_applied('099', '099_仕入先・単協名の読み方.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：「OK」なら成功です（読み方の数は、AIが入れるまで 0 のままです）
select case when exists(select 1 from information_schema.columns where table_name = 'qr_party_names_v1280' and column_name = 'reading') then 'OK' else '要確認' end as 読み方の列,
       (select count(*) from public.qr_party_names_v1280 where status = 'active' and reading <> '') as 読み方が入っている数;
