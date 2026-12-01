/*
084_長茄子を茄子と別の品目にする.sql（v1.199-c184）

目的：QR対象品目マスターで「長茄子」が「茄子」の別名になっていたため、QR入庫の一覧で茄子にまとめられてしまう。
  長茄子と茄子は別物なので、茄子の別名から長茄子を外し、長茄子を1つの品目として足す（保管場所は茄子と同じ）。
直したこと：石岡のアプリのデータの QR対象品目マスター（qrManagedItems）だけ。版（version）を1つ上げるので、開いている端末は次の保存のときに新しいマスターを読み直す。
前提：入庫済みのロット（長茄子5件・茄子7件）の名前は変わりません。何度実行しても同じ結果になります。
*/
begin;

update public.app_state s
   set data = jsonb_set(s.data, '{qrManagedItems}', x.items, true),
       version = s.version + 1,
       updated_at = now()
  from (
    select a.id,
           (select jsonb_agg(case when e->>'name' = '茄子'
                                  then jsonb_set(e, '{aliases}', coalesce((select jsonb_agg(al) from jsonb_array_elements(e->'aliases') al where al #>> '{}' <> '長茄子'), '[]'::jsonb))
                                  else e end order by o)
              from jsonb_array_elements(a.data->'qrManagedItems') with ordinality t(e, o))
           || case when exists (select 1 from jsonb_array_elements(a.data->'qrManagedItems') e where e->>'name' = '長茄子') then '[]'::jsonb
                   else jsonb_build_array(jsonb_build_object('name','長茄子','match','exact','aliases','[]'::jsonb,
                          'storage', coalesce((select e->>'storage' from jsonb_array_elements(a.data->'qrManagedItems') e where e->>'name'='茄子'),''),
                          'storageGuess', false)) end as items
      from public.app_state a
     where a.id = 'ishioka_inventory_production_v2'
  ) x
 where s.id = x.id
   and (exists (select 1 from jsonb_array_elements(s.data->'qrManagedItems') e, jsonb_array_elements_text(e->'aliases') al where e->>'name'='茄子' and al='長茄子')
        or not exists (select 1 from jsonb_array_elements(s.data->'qrManagedItems') e where e->>'name'='長茄子'));

commit;

-- ===== 確認（OK なら成功） =====
select case when (select count(*) from jsonb_array_elements(data->'qrManagedItems') e where e->>'name'='長茄子') = 1
             and not exists (select 1 from jsonb_array_elements(data->'qrManagedItems') e, jsonb_array_elements_text(e->'aliases') al where e->>'name'='茄子' and al='長茄子')
            then 'OK' else 'NG' end as "長茄子を茄子と別の品目にする",
       (select e->'aliases' from jsonb_array_elements(data->'qrManagedItems') e where e->>'name'='茄子') as "茄子の別名"
  from public.app_state where id = 'ishioka_inventory_production_v2';
