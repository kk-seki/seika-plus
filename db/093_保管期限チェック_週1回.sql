/*
093_保管期限チェック_週1回.sql（v1.199-c222）

平田さんの決定（2026-12-05〜06）：保管の目安日数を過ぎて在庫に残っているロットを、毎週月曜に管理者・青果社員が確かめる。
  ロットごとに「ある／ない」を記録する。
    ない：理由を書く。在庫を0にする（アプリの「実数調整」の画面で登録する）。
    ある：使い続ける（最長7日）／トリミングして使う（最長3日）／廃棄／返品／保留 のどれか。
  使い続ける・トリミングして使う（延長）は 1ロット2回まで。
  3回目からは、管理者が理由を書いて許可したとき（特別措置）だけ延ばせる。
  記録は消せない・直せない（監査のため）。
1. qr_lot_storage_decisions_v1199c222：判断の記録（足すだけ。直す・消すはできない）
2. qr_storage_decide_v1199c222(...)：判断を1件記録する。日数・回数・特別措置の決まりはここで確かめる。
   在庫の数はこの関数では変えない（ない・廃棄・返品の在庫は、アプリの今までの画面で登録する）。
何度実行しても同じ結果になります。今までのデータは変わりません。
*/
begin;

create table if not exists public.qr_lot_storage_decisions_v1199c222(
  id uuid primary key default gen_random_uuid(),
  lot_id uuid not null,
  qr_key text not null default '',
  lot_no text not null default '',
  item_name text not null default '',
  received_date date,
  elapsed_days integer,
  limit_days integer,
  current_qty numeric,
  unit text not null default '',
  present boolean not null,
  action text not null check (action in ('missing','continue','trim','waste','return','hold')),
  until_date date,
  reason text not null default '',
  extension_no integer not null default 0,
  special boolean not null default false,
  special_reason text not null default '',
  decided_at timestamptz not null default now(),
  decided_by uuid,
  decided_by_name text not null default '',
  decided_role text not null default ''
);
create index if not exists qr_lot_storage_decisions_v1199c222_lot on public.qr_lot_storage_decisions_v1199c222(lot_id, decided_at desc);
create index if not exists qr_lot_storage_decisions_v1199c222_at on public.qr_lot_storage_decisions_v1199c222(decided_at);

alter table public.qr_lot_storage_decisions_v1199c222 enable row level security;
drop policy if exists qr_lot_storage_decisions_v1199c222_read on public.qr_lot_storage_decisions_v1199c222;
create policy qr_lot_storage_decisions_v1199c222_read on public.qr_lot_storage_decisions_v1199c222
  for select to authenticated using (true);
revoke all on public.qr_lot_storage_decisions_v1199c222 from public, anon, authenticated;
grant select on public.qr_lot_storage_decisions_v1199c222 to authenticated;

-- 記録は直せない・消せない（監査のため。管理画面からの操作も止める）
create or replace function public.qr_storage_decision_lock_v1199c222()
returns trigger
language plpgsql
set search_path to 'pg_catalog','public'
as $l$
begin
  raise exception '保管期限チェックの記録は直したり消したりできません' using errcode = '42501';
end
$l$;
drop trigger if exists qr_storage_decision_lock_v1199c222 on public.qr_lot_storage_decisions_v1199c222;
create trigger qr_storage_decision_lock_v1199c222
  before update or delete on public.qr_lot_storage_decisions_v1199c222
  for each row execute function public.qr_storage_decision_lock_v1199c222();
drop trigger if exists qr_storage_decision_lock_trunc_v1199c222 on public.qr_lot_storage_decisions_v1199c222;
create trigger qr_storage_decision_lock_trunc_v1199c222
  before truncate on public.qr_lot_storage_decisions_v1199c222
  for each statement execute function public.qr_storage_decision_lock_v1199c222();

create or replace function public.qr_storage_decide_v1199c222(
  p_lot_id uuid,
  p_present boolean,
  p_action text,
  p_until date default null,
  p_reason text default '',
  p_elapsed integer default null,
  p_limit integer default null,
  p_special_reason text default ''
)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog','public'
as $f$
declare
  v_profile public.profiles%rowtype;
  v_lot public.qr_lots%rowtype;
  v_today date := (now() at time zone 'Asia/Tokyo')::date;
  v_action text := btrim(coalesce(p_action, ''));
  v_reason text := btrim(coalesce(p_reason, ''));
  v_special_reason text := btrim(coalesce(p_special_reason, ''));
  v_ext integer := 0;
  v_special boolean := false;
  v_max integer;
  v_row public.qr_lot_storage_decisions_v1199c222%rowtype;
begin
  perform public.seika_require_role_v1240(array['admin','worker']);
  select * into v_profile from public.profiles where id = auth.uid() and active limit 1;
  if v_profile.id is null then
    raise exception 'ログインが必要です' using errcode = '42501';
  end if;
  select * into v_lot from public.qr_lots where id = p_lot_id and coalesce(active, true);
  if v_lot.id is null then
    return jsonb_build_object('ok', false, 'message', 'ロットが見つかりません');
  end if;
  if p_present is null then
    return jsonb_build_object('ok', false, 'message', '「ある」か「ない」を選んでください');
  end if;
  if not p_present and v_action <> 'missing' then
    return jsonb_build_object('ok', false, 'message', '「ない」のときは現物なしとして記録します');
  end if;
  if p_present and v_action not in ('continue','trim','waste','return','hold') then
    return jsonb_build_object('ok', false, 'message', '使い続ける・トリミングして使う・廃棄・返品・保留から選んでください');
  end if;
  if v_action in ('missing','return','hold') and v_reason = '' then
    return jsonb_build_object('ok', false, 'message', '理由を入れてください');
  end if;

  if v_action in ('continue','trim') then
    v_max := case v_action when 'continue' then 7 else 3 end;
    if p_until is null or p_until < v_today or p_until > v_today + v_max then
      return jsonb_build_object('ok', false, 'message',
        case v_action when 'continue' then '使い続けるのは、今日から7日までです' else 'トリミングして使うのは、今日から3日までです' end);
    end if;
    select count(*) into v_ext from public.qr_lot_storage_decisions_v1199c222
     where lot_id = p_lot_id and action in ('continue','trim');
    if v_ext >= 2 then
      if v_profile.role <> 'admin' then
        return jsonb_build_object('ok', false, 'need_special', true,
          'message', '延長は2回までです。3回目からは管理者の特別措置が必要です');
      end if;
      if v_special_reason = '' then
        return jsonb_build_object('ok', false, 'need_special', true,
          'message', '延長は2回までです。特別措置の理由を入れてください');
      end if;
      v_special := true;
    end if;
  end if;

  insert into public.qr_lot_storage_decisions_v1199c222(
    lot_id, qr_key, lot_no, item_name, received_date, elapsed_days, limit_days, current_qty, unit,
    present, action, until_date, reason, extension_no, special, special_reason,
    decided_by, decided_by_name, decided_role
  ) values (
    v_lot.id, coalesce(v_lot.qr_key, ''), coalesce(v_lot.lot_no, ''), coalesce(v_lot.item_name, ''),
    v_lot.received_date, p_elapsed, p_limit, v_lot.current_qty, coalesce(v_lot.unit, ''),
    p_present, v_action,
    case when v_action in ('continue','trim') then p_until else null end,
    v_reason,
    case when v_action in ('continue','trim') then v_ext + 1 else 0 end,
    v_special,
    case when v_special then v_special_reason else '' end,
    v_profile.id, coalesce(v_profile.display_name, ''), coalesce(v_profile.role, '')
  ) returning * into v_row;

  return jsonb_build_object('ok', true, 'decision', to_jsonb(v_row));
end
$f$;
revoke all on function public.qr_storage_decide_v1199c222(uuid, boolean, text, date, text, integer, integer, text) from public, anon;
grant execute on function public.qr_storage_decide_v1199c222(uuid, boolean, text, date, text, integer, integer, text) to authenticated, service_role;

select public.seika_mark_sql_applied('093', '093_保管期限チェック_週1回.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：2行とも「OK」なら成功です
select '保管期限チェックの記録表' as 確認項目,
       case when to_regclass('public.qr_lot_storage_decisions_v1199c222') is not null then 'OK' else '要確認' end as 判定
union all
select '判断を記録する関数',
       case when to_regprocedure('public.qr_storage_decide_v1199c222(uuid,boolean,text,date,text,integer,integer,text)') is not null then 'OK' else '要確認' end;
