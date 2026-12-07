/*
094_本社下処理_前の日の半端を引き継ぐ.sql（v1.199-c223）

平田さんの決定（2026-12-07）：
  下処理班は、半端が残ったら計量している。次の日はその半端からスタートする。
  なのにアプリが「1基目 全量 391kg使った」にしてしまう（1番目は半端だったのに）。
原因：
  日報を保存すると原料の行を作り直すので、基ごとの使用記録（hq_work_material_units_v1199c122）が一緒に消える。
  次の日の作業では、どの基も「まだ使っていない」に見えていた（12/7の「予約可能数が不足しています」もこれ）。
直し方：
  基ごとの残りを、記録とロットの本当の残り（在庫 − ほかの未確定の下処理の使用 − この作業の使用）を合わせて出す
  （hq_c223_unit_state）。多いぶんは1基目から順に使ったものとして減らす。
  → 前の日に半端（残り70kg）で終わった基は、次の日「残り70kg」から始まり、全量で70kgになる。
  候補（hq_pallet_candidates_v1199c122）と使用の記録（hq_work_pallet_use_v1199c123）の両方をこの計算にする（同じ名前のまま中身を置き換え）。
何度実行しても同じ結果になります。今までのデータは変わりません。
*/
begin;

create or replace function public.hq_c223_unit_state(p_lot_id uuid,p_work_id uuid)
returns jsonb language plpgsql stable security definer set search_path to ''
as $f$
/* パレット／基ごとの残り。
   1) 基ごとの使用記録（取消していない下処理の分）から残りを出す。
   2) 日報を保存すると、その作業の基ごとの記録は消える（原料の行を作り直すため）。
      そこで、ロットの本当の残り（在庫 − ほかの未確定の下処理の使用 − この作業の使用）より多いぶんは、
      1基目から順に使ったものとして減らす。前の日に半端で残した基は、その残り（計量した重さ）から始まる。 */
declare l public.hq_lots_v1400%rowtype; definition jsonb; x jsonb; n integer; total numeric; used numeric; mine numeric;
  nos integer[]:='{}'; totals numeric[]:='{}'; rem numeric[]:='{}'; mines numeric[]:='{}'; i integer; s numeric:=0; truth numeric; excess numeric; cut numeric; result jsonb:='[]'::jsonb;
begin
  select * into l from public.hq_lots_v1400 where id=p_lot_id;
  if not found then return '[]'::jsonb; end if;
  definition:=public.hq_c122_units(l);
  for x in select value from jsonb_array_elements(definition->'units') order by (value->>'no')::integer loop
    n:=(x->>'no')::integer; total:=(x->>'total')::numeric;
    select coalesce(sum(e.used_qty),0),coalesce(sum(e.used_qty) filter(where e.work_id=p_work_id),0) into used,mine
    from public.hq_work_material_units_v1199c122 e join public.hq_works_v1500 ew on ew.id=e.work_id
    where e.lot_id=l.id and e.unit_no=n and e.cancelled_at is null and ew.kind='下処理' and ew.status<>'取消';
    nos:=nos||n; totals:=totals||total; mines:=mines||mine; rem:=rem||greatest(round(total-used,6),0); s:=s+greatest(round(total-used,6),0);
  end loop;
  truth:=coalesce(public.hq_c117_available_qty(l.id,p_work_id),0)-coalesce((select sum(coalesce(m.qty,0)) from public.hq_work_materials_v1500 m where m.work_id=p_work_id and m.lot_id=l.id),0);
  truth:=greatest(round(truth,6),0);
  excess:=s-truth;
  if excess>0 then
    for i in 1..coalesce(array_length(nos,1),0) loop
      exit when excess<=0;
      cut:=least(rem[i],excess); rem[i]:=round(rem[i]-cut,6); excess:=excess-cut;
    end loop;
  end if;
  for i in 1..coalesce(array_length(nos,1),0) loop
    result:=result||jsonb_build_array(jsonb_build_object('no',nos[i],'total',totals[i],'remaining',rem[i],'used',round(totals[i]-rem[i],6),'mine',mines[i]));
  end loop;
  return result;
end $f$;
revoke all on function public.hq_c223_unit_state(uuid,uuid) from public, anon, authenticated;

create or replace function public.hq_work_pallet_use_v1199c123(
  p_work_id uuid,p_lot_id uuid,p_unit_no integer,p_mode text,p_unopened_cases numeric,
  p_open_box_kg numeric,p_remaining numeric,p_unit_total numeric,p_operation_id uuid
) returns jsonb language plpgsql security definer set search_path to ''
as $f$
declare v public.profiles; w public.hq_works_v1500%rowtype; l public.hq_lots_v1400%rowtype;
  mt public.hq_work_materials_v1500%rowtype; old public.hq_work_material_units_v1199c122%rowtype;
  definition jsonb; x jsonb; source text; v_unit_total numeric; before_qty numeric; used numeric; remaining numeric;
  pack numeric; v_unopened numeric; v_open numeric; v_box_remainder boolean:=false; updated timestamptz;
begin
  v:=public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  if p_operation_id is null then raise exception '操作IDが必要です'; end if;
  if p_mode not in ('全量','半端') then raise exception '使用方法は全量か半端を選んでください'; end if;
  if p_unit_total is not null and (p_unit_total<=0 or p_unit_total::text in ('NaN','Infinity','-Infinity')) then raise exception '元の量は0より大きい数で入れてください'; end if;
  if p_remaining is not null and (p_remaining<0 or p_remaining::text in ('NaN','Infinity','-Infinity')) then raise exception '残りは正しい数で入れてください'; end if;
  if p_unopened_cases is not null and (p_unopened_cases<0 or p_unopened_cases<>trunc(p_unopened_cases) or p_unopened_cases::text in ('NaN','Infinity','-Infinity')) then raise exception '開けていない箱は0以上の整数で入れてください'; end if;
  if p_open_box_kg is not null and (p_open_box_kg<0 or p_open_box_kg::text in ('NaN','Infinity','-Infinity')) then raise exception '開けた箱の残りは0以上の数字で入れてください'; end if;
  select * into w from public.hq_works_v1500 where id=p_work_id for update;
  if not found then raise exception '下処理が見つかりません'; end if;
  if w.kind<>'下処理' or w.status<>'作業中' or w.confirm_status<>'未確定' then raise exception '原料の使用は未確定の作業中の下処理だけ記録できます'; end if;
  select * into l from public.hq_lots_v1400 where id=p_lot_id for update;
  if not found then raise exception '原料が見つかりません'; end if;
  if l.item_name<>w.raw_item_name then raise exception '原料 %（%）は、この下処理の原料（%）と違います',l.lot_no,l.item_name,w.raw_item_name; end if;
  if l.status<>'在庫あり' or coalesce(l.current_qty,0)<=0 then raise exception '原料 % は在庫ありで、残数があるロットだけ追加できます',l.lot_no; end if;
  if p_mode='全量' and (p_unopened_cases is not null or p_open_box_kg is not null or p_remaining is not null) then raise exception '全量では残りを指定できません'; end if;
  if l.unit<>'kg' and p_mode='半端' and (p_unopened_cases is not null or p_open_box_kg is not null) then
    if p_unopened_cases is null or p_open_box_kg is null or p_remaining is not null then raise exception '箱の半端は未開封ケースと開けた箱の残りkgを両方入れてください'; end if;
    pack:=public.hq_c117_lot_pack_kg(l);
    if pack is null or pack<=0 then raise exception '原料 % の量目が不明です',l.lot_no; end if;
    if p_open_box_kg>=pack then raise exception '開けた箱の残りは1箱の量目より小さく入れてください'; end if;
    if p_unopened_cases=0 and p_open_box_kg=0 then raise exception '残りが0なら「全部使った」を選んでください'; end if;
    v_unopened:=p_unopened_cases; v_open:=round(p_open_box_kg,3); remaining:=round((v_unopened*pack+v_open)/pack,6); v_box_remainder:=true;
  elsif p_mode='半端' then
    if p_remaining is null then raise exception '残りは正しい数で入れてください'; end if;
    remaining:=round(p_remaining,6);
  else
    remaining:=0;
  end if;
  select * into old from public.hq_work_material_units_v1199c122 where operation_id=p_operation_id for update;
  if found then
    if old.work_id=p_work_id and old.lot_id=p_lot_id and old.unit_no is not distinct from p_unit_no and old.mode=p_mode
       and old.unopened_cases is not distinct from (case when v_box_remainder then v_unopened else null end)
       and old.open_box_kg is not distinct from (case when v_box_remainder then v_open else null end)
       and old.remaining_qty is not distinct from remaining then
      return jsonb_build_object('ok',true,'already',true,'entry_id',old.id,'material_id',old.material_id,
        'unopened_cases',old.unopened_cases,'open_box_kg',old.open_box_kg,'used_qty',old.used_qty,
        'remaining_qty',old.remaining_qty,'unit_total',old.unit_total,'unit_no',old.unit_no);
    end if;
    raise exception 'この操作IDは別の内容で使われています';
  end if;
  definition:=public.hq_c122_units(l); source:=definition->>'source';
  if source='manual' or p_unit_no is null then
    if p_unit_total is null or p_unit_total<=0 then raise exception '元の量は0より大きい数で入れてください'; end if;
    v_unit_total:=round(p_unit_total,6);
  else
    select value into x from jsonb_array_elements(definition->'units') where (value->>'no')::integer=p_unit_no;
    if x is null then raise exception 'パレット（基）の番号が正しくありません'; end if;
    v_unit_total:=round((x->>'total')::numeric,6);
  end if;
  if source<>'manual' and p_unit_no is null and (p_unit_total is null or p_unit_total<=0) then raise exception '元の量は0より大きい数で入れてください'; end if;
  select * into mt from public.hq_work_materials_v1500 where work_id=w.id and lot_id=l.id for update;
  if not found then
    insert into public.hq_work_materials_v1500(work_id,lot_id,lot_no,item_name,unit,pack_kg,qty)
    values(w.id,l.id,l.lot_no,l.item_name,l.unit,case when l.unit='kg' then null else public.hq_c117_lot_pack_kg(l) end,0)
    returning * into mt;
  end if;
  if source='manual' or p_unit_no is null then before_qty:=v_unit_total;
  else
    -- c223：前の日の半端を引き継ぐ。記録とロットの残りを合わせた、この基の残り
    select (u->>'remaining')::numeric into before_qty from jsonb_array_elements(public.hq_c223_unit_state(l.id,w.id)) u where (u->>'no')::integer=p_unit_no;
    before_qty:=round(coalesce(before_qty,0),6);
  end if;
  if before_qty<=0 then raise exception 'このパレット（基）は、もう使い切っています'; end if;
  if p_mode='全量' then used:=before_qty;
  else
    if remaining<=0 or remaining>=before_qty then
      raise exception '残りは、0より大きく%より小さい数で入れてください。残りが0なら「全部使った」を選んでください',before_qty;
    end if;
    used:=round(before_qty-remaining,6);
  end if;
  if used<=0 then raise exception '使用量は0より大きくしてください'; end if;
  insert into public.hq_work_material_units_v1199c122(work_id,material_id,lot_id,unit_no,unit_total,mode,used_qty,remaining_qty,unopened_cases,open_box_kg,operation_id,created_by_name)
  values(w.id,mt.id,l.id,p_unit_no,v_unit_total,p_mode,used,remaining,case when v_box_remainder then v_unopened end,case when v_box_remainder then v_open end,p_operation_id,v.display_name) returning * into old;
  update public.hq_work_materials_v1500 set qty=coalesce(qty,0)+used where id=mt.id returning * into mt;
  perform public.hq_c117_guard_reservations(w.id);
  update public.hq_works_v1500 set history=history||jsonb_build_array(jsonb_build_object(
    'at',now(),'by',v.display_name,'action','パレット／基の使用を記録','lot_id',l.id,'material_id',mt.id,'unit_no',p_unit_no,
    'mode',p_mode,'used',used,'remaining',remaining,'unopened_cases',case when v_box_remainder then v_unopened end,'open_box_kg',case when v_box_remainder then v_open end)),updated_at=now() where id=w.id returning updated_at into updated;
  return jsonb_build_object('ok',true,'entry_id',old.id,'material_id',mt.id,'unopened_cases',old.unopened_cases,'open_box_kg',old.open_box_kg,
    'used_qty',used,'remaining_qty',remaining,'material_qty',mt.qty,'unit_total',v_unit_total,'unit_no',p_unit_no,'updated_at',updated);
end $f$;

create or replace function public.hq_pallet_candidates_v1199c122(p_work_id uuid,p_lot_id uuid)
returns jsonb language plpgsql security definer set search_path to ''
as $f$
declare v public.profiles; w public.hq_works_v1500%rowtype; l public.hq_lots_v1400%rowtype;
  definition jsonb; x jsonb; n integer; total numeric; used numeric; mine numeric; remaining numeric;
  units jsonb:='[]'::jsonb; next_no integer; available numeric; pack numeric; unopened numeric; open_kg numeric;
begin
  v:=public.hq_actor_v1400(array['admin','hq_worker','hq_prep']);
  select * into w from public.hq_works_v1500 where id=p_work_id;
  if not found or w.kind<>'下処理' then raise exception '下処理が見つかりません'; end if;
  select * into l from public.hq_lots_v1400 where id=p_lot_id;
  if not found or l.status not in ('在庫あり','在庫なし') then raise exception 'この原料は、まだ使えません'; end if;
  definition:=public.hq_c122_units(l);
  pack:=case when l.unit='kg' then null else public.hq_c117_lot_pack_kg(l) end;
  -- c223：前の日の半端を引き継ぐ（日報を保存すると基ごとの記録が消えるため、ロットの残りと合わせる）
  for x in select value from jsonb_array_elements(public.hq_c223_unit_state(l.id,w.id)) loop
    n:=(x->>'no')::integer; total:=(x->>'total')::numeric; used:=(x->>'used')::numeric; mine:=(x->>'mine')::numeric; remaining:=(x->>'remaining')::numeric;
    unopened:=case when l.unit='kg' or pack is null or pack<=0 then null else floor(remaining) end;
    open_kg:=case when l.unit='kg' or pack is null or pack<=0 then null else round((remaining-floor(remaining))*pack,3) end;
    units:=units||jsonb_build_array(jsonb_strip_nulls(jsonb_build_object('no',n,'total',total,'used',round(used,6),'remaining',remaining,
      'mine',round(mine,6),'state',case when remaining>=total then 'unused' when remaining>0 then 'partial' else 'done' end,
      'remaining_unopened',unopened,'remaining_open_kg',open_kg)));
  end loop;
  select (value->>'no')::integer into next_no from jsonb_array_elements(units) where value->>'state'='partial' order by (value->>'no')::integer limit 1;
  if next_no is null then select (value->>'no')::integer into next_no from jsonb_array_elements(units) where value->>'state'='unused' order by (value->>'no')::integer limit 1; end if;
  available:=public.hq_c117_available_qty(l.id,p_work_id);
  return jsonb_build_object('ok',true,'lot_id',l.id,'lot_no',l.lot_no,'item_name',l.item_name,'qty_unit',case when l.unit='kg' then 'kg' else 'ケース' end,
    'large',(definition->>'source')='container','pack_kg',pack,'source',definition->>'source','units',units,'next_no',next_no,'lot_available',available);
end $f$;

select public.seika_mark_sql_applied('094', '094_本社下処理_前の日の半端を引き継ぐ.sql');

commit;
notify pgrst, 'reload schema';

-- 確認：3行とも「OK」なら成功です
select '基ごとの残り（半端の引き継ぎ）' as 確認項目, case when to_regprocedure('public.hq_c223_unit_state(uuid,uuid)') is not null then 'OK' else '要確認' end as 判定
union all select '原料の基の候補', case when pg_get_functiondef('public.hq_pallet_candidates_v1199c122(uuid,uuid)'::regprocedure) like '%hq_c223_unit_state%' then 'OK' else '要確認' end
union all select '基の使用の記録', case when pg_get_functiondef('public.hq_work_pallet_use_v1199c123(uuid,uuid,integer,text,numeric,numeric,numeric,numeric,uuid)'::regprocedure) like '%hq_c223_unit_state%' then 'OK' else '要確認' end;
