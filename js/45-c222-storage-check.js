/* c222：保管期限チェック（週1回・管理者と青果社員）
   保管の目安日数を過ぎて在庫に残っているロットを、ロットごとに「ある／ない」で記録する。
   ない：理由を選ぶ → 記録したあと「実数調整」の画面で在庫を0にする。
   ある：使い続ける（最長7日）／トリミングして使う（最長3日）／廃棄／返品／保留。
         延長（使い続ける・トリミング）は2回まで。3回目からは管理者の特別措置（理由が必要）。
   廃棄・返品は、記録したあと今までの廃棄・出庫（返品）の画面で在庫を減らす。
   記録は消せない（SQL 093）。月ごとの一覧を Excel と印刷（PDF）で出せる。
   週は月曜から。月曜にはホームの「今日やること」に出る（月曜以外も、まだ残っていれば出る）。 */
(function(){
const C222_TABLE="qr_lot_storage_decisions_v1199c222",C222_RPC="qr_storage_decide_v1199c222";
const C222_ACT={missing:"ない（現物なし）",continue:"使い続ける",trim:"トリミングして使う",waste:"廃棄",return:"返品",hold:"保留"};
const C222_MAX={continue:7,trim:3},C222_EXT_LIMIT=2;
const C222_MISSING_REASONS=["使い切った（記録もれ）","廃棄した（記録もれ）","出庫した（記録もれ）","見つからない","その他"];
let C222={lots:[],dec:new Map(),at:0,loading:null,form:{},needSql:false,err:""};

function c222CanUse(){return["admin","worker"].includes(db?.role)}
function c222Ymd(d){return d.toLocaleDateString("sv-SE",{timeZone:"Asia/Tokyo"})}
function c222Jst(ts){const d=new Date(ts);return isNaN(d)?"":c222Ymd(d)}
function c222AddDays(ymd,n){const d=new Date(ymd+"T00:00:00+09:00");d.setUTCDate(d.getUTCDate()+n);return c222Ymd(d)}
function c222Monday(ymd=todayKey()){const dow=new Date(ymd+"T12:00:00+09:00").getUTCDay();return c222AddDays(ymd,-((dow+6)%7))}
function c222IsMonday(ymd=todayKey()){return c222Monday(ymd)===ymd}
function c222Md(ymd){const m=String(ymd||"").match(/^\d{4}-(\d{2})-(\d{2})/);return m?`${Number(m[1])}/${Number(m[2])}`:""}
function c222QtyText(l){return`${fmt(Number(l.current_qty||0))}${esc(l.unit||"")}`}

async function c222LoadDecisions(ids){
  const out=new Map;
  for(let i=0;i<ids.length;i+=80){
    const part=ids.slice(i,i+80);
    const rows=await qrSelect(C222_TABLE,`select=*&lot_id=in.(${part.join(",")})&order=decided_at.desc&limit=2000`);
    for(const r of rows||[]){const k=String(r.lot_id);if(!out.has(k))out.set(k,[]);out.get(k).push(r)}
  }
  for(const list of out.values())list.sort((a,b)=>String(b.decided_at).localeCompare(String(a.decided_at)));
  return out;
}
async function c222Load(force=false){
  if(!force&&C222.at&&Date.now()-C222.at<300000)return C222;
  if(C222.loading)return C222.loading;
  C222.loading=(async()=>{
    try{
      await v1250LoadLimits();
      const all=await qrSelect("qr_lots","select=*&active=eq.true&current_qty=gt.0&order=received_date.asc&limit=3000");
      const lots=[];
      for(const l of all||[]){if(l.active===false||Number(l.current_qty||0)<=0)continue;const info=v1250Info(l);if(info&&info.elapsed>=info.limit)lots.push({...l,c222Info:info})}
      lots.sort((a,b)=>(b.c222Info.elapsed-b.c222Info.limit)-(a.c222Info.elapsed-a.c222Info.limit)||String(a.item_name).localeCompare(String(b.item_name),"ja"));
      C222.lots=lots;C222.err="";C222.needSql=false;
      try{C222.dec=await c222LoadDecisions(lots.map(l=>String(l.id)))}
      catch(e){C222.dec=new Map;C222.needSql=true;console.warn("[保管期限チェック] 記録を読めません（SQL 093）",e)}
      C222.at=Date.now();
    }catch(e){C222.err=String(e?.message||e)}
    finally{C222.loading=null}
    return C222;
  })();
  return C222.loading;
}
function c222Decs(lot){return C222.dec.get(String(lot.id))||[]}
function c222ExtCount(lot){return c222Decs(lot).filter(d=>d.action==="continue"||d.action==="trim").length}
function c222ThisWeek(lot){const w=c222Monday();return c222Decs(lot).find(d=>c222Jst(d.decided_at)>=w)||null}
function c222State(lot){const d=c222ThisWeek(lot);if(!d)return"todo";return["missing","waste","return"].includes(d.action)?"pending":"done"}
function c222DecText(d){
  if(!d)return"";
  const until=d.until_date?` ${c222Md(d.until_date)}まで`:"",ext=d.extension_no?`（延長${d.extension_no}回目${d.special?"・特別措置":""}）`:"";
  const why=[d.reason,d.special?`特別措置：${d.special_reason}`:""].filter(Boolean).join("／");
  return`${C222_ACT[d.action]||d.action}${until}${ext}${why?`：${why}`:""}（${c222Md(c222Jst(d.decided_at))}・${d.decided_by_name||""}）`;
}
function c222Counts(){const c={todo:0,pending:0,done:0};for(const l of C222.lots)c[c222State(l)]++;return c}

/* ===== ロットごとの入力 ===== */
function c222Btn(on,label,fn,args,extra=""){return`<button type="button" class="btn ${on?"blue":"btn2"}" style="flex:1;min-width:120px" ${extra} ${seikaEventAttrs("click",fn,args)}>${label}</button>`}
function c222FormHtml(lot){
  const id=String(lot.id),f=C222.form[id]||{},today=todayKey(),ext=c222ExtCount(lot),admin=db?.role==="admin";
  let h=`<div style="display:flex;gap:8px;margin-top:10px">${c222Btn(f.present===true,"ある","c222Set",[id,"present",true])}${c222Btn(f.present===false,"ない","c222Set",[id,"present",false])}</div>`;
  if(f.present===false){
    h+=`<label class="label" style="margin-top:10px">ない理由</label><select id="c222Reason_${id}" class="input"><option value="">選んでください</option>${C222_MISSING_REASONS.map(r=>`<option>${esc(r)}</option>`).join("")}</select>
      <input id="c222ReasonMore_${id}" class="input" style="margin-top:6px" placeholder="くわしく（その他のときは必ず）">
      <div class="small" style="margin-top:6px">記録したあと「実数調整」の画面が開きます（残りを0にしてあります）。内容を見て登録してください。</div>
      <button type="button" class="btn red" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Save",[id])}>ないで記録する</button>`;
  }else if(f.present===true){
    h+=`<div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px">${["continue","trim","waste","return","hold"].map(a=>c222Btn(f.action===a,C222_ACT[a],"c222Set",[id,"action",a])).join("")}</div>`;
    const a=f.action;
    if(a==="continue"||a==="trim"){
      const max=c222AddDays(today,C222_MAX[a]),need=ext>=C222_EXT_LIMIT;
      h+=`<label class="label" style="margin-top:10px">何日まで${a==="trim"?"（トリミングしたものを使い切る日）":"使うか"}：最長 ${C222_MAX[a]}日（${c222Md(max)}）</label><input id="c222Until_${id}" type="date" class="input" min="${today}" max="${max}" value="${max}">`;
      if(need&&!admin)h+=`<div class="err" style="margin-top:8px">延長はもう${ext}回しています（2回まで）。3回目は管理者の特別措置が必要です。管理者に頼むか、廃棄・返品・保留を選んでください。</div>`;
      else{
        if(need)h+=`<div class="warn" style="margin-top:8px;padding:8px;border-radius:8px"><b>特別措置</b>：延長はもう${ext}回しています（2回まで）。延ばす理由を書くと、管理者の特別措置として記録します。<textarea id="c222Special_${id}" class="textarea" style="margin-top:6px" placeholder="例：根菜で状態が良い。今週中に本社で使い切る"></textarea></div>`;
        if(a==="trim")h+=`<div class="small" style="margin-top:6px">トリミングした量は、いつもどおり日報（使用原料）に入れてください。</div>`;
        h+=`<button type="button" class="btn blue" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Save",[id])}>${C222_ACT[a]}で記録する</button>`;
      }
    }else if(a==="waste"){
      h+=`<input id="c222Reason_${id}" class="input" style="margin-top:10px" placeholder="メモ（任意。例：傷みが広い）"><div class="small" style="margin-top:6px">記録したあと「廃棄」の画面が開きます（残り全部を入れてあります）。数を直して登録してください。</div><button type="button" class="btn red" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Save",[id])}>廃棄で記録する</button>`;
    }else if(a==="return"){
      h+=`<input id="c222Reason_${id}" class="input" style="margin-top:10px" placeholder="返品の理由（必ず。例：品質不良で産地へ返品）"><div class="small" style="margin-top:6px">記録したあと「出庫」の画面が開きます（出庫先は返品、残り全部を入れてあります）。</div><button type="button" class="btn red" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Save",[id])}>返品で記録する</button>`;
    }else if(a==="hold"){
      h+=`<input id="c222Reason_${id}" class="input" style="margin-top:10px" placeholder="保留の理由（必ず。例：産地に確認中）"><div class="small" style="margin-top:6px">保留のロットは、出庫するときに注意が出ます。次の月曜のチェックにまた出ます。</div><button type="button" class="btn orange" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Save",[id])}>保留で記録する</button>`;
    }
  }
  return h;
}
function c222LotHead(lot){
  const i=lot.c222Info,over=i.elapsed-i.limit,ext=c222ExtCount(lot),last=c222Decs(lot)[0];
  return`<div style="display:flex;gap:8px;align-items:baseline;flex-wrap:wrap"><b style="font-size:18px">${esc(lot.item_name||"")}</b><span class="small">${esc(lot.lot_no||"")}</span><span class="small" style="margin-left:auto">${esc(lot.storage_location||"")}</span></div>
    <div class="small">入荷 ${esc(c222Md(lot.received_date))}・<b style="color:#b91c1c">${i.elapsed}日（目安${i.limit}日・${over}日こえ）</b>・残り ${c222QtyText(lot)}${lot.supplier?`・${esc(lot.supplier)}`:""}</div>
    ${ext?`<div class="small">延長 ${ext}回済み</div>`:""}${last?`<div class="small">前回：${esc(c222DecText(last))}</div>`:""}`;
}
function c222LotHtml(lot){const id=esc(String(lot.id));return`<div class="card" id="c222Lot_${id}"><label class="small" style="display:flex;gap:6px;align-items:center;font-weight:800;margin-bottom:4px"><input type="checkbox" class="c251Pick" value="${id}" ${C222.bulkOff?.has(String(lot.id))?"":"checked"} style="width:22px;height:22px" ${seikaEventAttrs("change","c251Count",[])}> まとめて延長に入れる</label>${c222LotHead(lot)}${c222FormHtml(lot)}</div>`}
/* c251：まとめて延長（実物は「ある」・使い続ける／トリミングして使う）。ロットが多いと1件ずつは大変なため（平田さん 12/28） */
function c251Picked(){return[...document.querySelectorAll(".c251Pick")].filter(e=>e.checked).map(e=>e.value)}
function c251Count(){
  C222.bulkOff=new Set([...document.querySelectorAll(".c251Pick")].filter(e=>!e.checked).map(e=>e.value));
  const ids=c251Picked(),lots=C222.lots.filter(l=>ids.includes(String(l.id))),admin=db?.role==="admin";
  const over=lots.filter(l=>c222ExtCount(l)>=C222_EXT_LIMIT).length;
  const n=document.getElementById("c251N");if(n)n.textContent=String(lots.length);
  const sp=document.getElementById("c251SpecialBox");if(sp)sp.style.display=over&&admin?"":"none";
  const note=document.getElementById("c251Note");
  if(note)note.textContent=over?(admin?`このうち${over}件は延長がもう2回です。特別措置の理由を書いてください（全部に同じ理由で記録します）。`:`このうち${over}件は延長がもう2回のため、まとめて延長に入りません（管理者の特別措置が必要）。`):"";
}
function c251ModeChanged(){
  const a=document.getElementById("c251Mode")?.value||"continue",max=c222AddDays(todayKey(),C222_MAX[a]),u=document.getElementById("c251Until");
  if(u){u.max=max;u.value=max}
  const l=document.getElementById("c251UntilLabel");if(l)l.textContent=`何日まで：最長 ${C222_MAX[a]}日（${c222Md(max)}）`;
}
function c251AllPick(on){document.querySelectorAll(".c251Pick").forEach(e=>{e.checked=!!on});c251Count()}
function c251Html(todo){
  if(todo.length<2)return"";
  const max=c222AddDays(todayKey(),C222_MAX.continue);
  return`<div class="card" id="c251Box"><b>まとめて延長</b><div class="small">実物が「ある」ロットを、同じ内容でまとめて延長します。外したいロットは、下の「まとめて延長に入れる」のチェックを外してください。</div>
    <div style="display:flex;gap:8px;margin-top:8px"><button type="button" class="btn btn2" style="flex:1" ${seikaEventAttrs("click","c251AllPick",[true])}>全部チェック</button><button type="button" class="btn btn2" style="flex:1" ${seikaEventAttrs("click","c251AllPick",[false])}>全部外す</button></div>
    <label class="label" style="margin-top:8px">どうするか</label><select id="c251Mode" class="input" ${seikaEventAttrs("change","c251ModeChanged",[])}><option value="continue">使い続ける（最長7日）</option><option value="trim">トリミングして使う（最長3日）</option></select>
    <label class="label" id="c251UntilLabel" style="margin-top:8px">何日まで：最長 ${C222_MAX.continue}日（${c222Md(max)}）</label><input id="c251Until" type="date" class="input" min="${todayKey()}" max="${max}" value="${max}">
    <div id="c251SpecialBox" style="display:none;margin-top:8px"><textarea id="c251Special" class="textarea" placeholder="特別措置の理由（例：根菜で状態が良い。今週中に使い切る）"></textarea></div>
    <div id="c251Note" class="small" style="margin-top:6px;color:#b45309;font-weight:800"></div>
    <button type="button" class="btn blue" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c251Save",[])}>チェックした <span id="c251N">${todo.length}</span>件を「ある」で延長する</button></div>`;
}
async function c251Save(){
  if(!c222CanUse())return alert("保管期限チェックは管理者・青果社員だけが使えます");
  const action=document.getElementById("c251Mode")?.value||"continue",until=c222Val("c251Until"),max=c222AddDays(todayKey(),C222_MAX[action]),admin=db?.role==="admin";
  if(!until||until<todayKey()||until>max)return alert(`${C222_ACT[action]}は、今日から${C222_MAX[action]}日（${c222Md(max)}）までです`);
  const ids=c251Picked();let lots=C222.lots.filter(l=>ids.includes(String(l.id))&&c222State(l)==="todo");
  const over=lots.filter(l=>c222ExtCount(l)>=C222_EXT_LIMIT),special=c222Val("c251Special");
  if(over.length&&!admin)lots=lots.filter(l=>c222ExtCount(l)<C222_EXT_LIMIT);
  if(over.length&&admin&&!special)return alert(`延長がもう2回のロットが${over.length}件あります。特別措置の理由を書いてください。`);
  if(!lots.length)return alert("延長できるロットがありません");
  if(!confirm(`${lots.length}件を「ある・${C222_ACT[action]}（${c222Md(until)}まで）」で記録します。${over.length&&admin?`\nうち${over.length}件は特別措置として記録します。`:""}${over.length&&!admin?`\n延長がもう2回の${over.length}件は入りません。`:""}\n記録はあとから消せません。よろしいですか？`))return;
  const failed=[];let ok=0;
  v161ShowProcessing(`まとめて延長しています（0/${lots.length}）`);
  for(const lot of lots){
    try{
      const ans=await callRpc(C222_RPC,{p_lot_id:lot.id,p_present:true,p_action:action,p_until:until,p_reason:"まとめて延長",p_elapsed:lot.c222Info.elapsed,p_limit:lot.c222Info.limit,p_special_reason:c222ExtCount(lot)>=C222_EXT_LIMIT?special:""});
      if(!ans?.ok)throw new Error(ans?.message||"記録できませんでした");
      const d=ans.decision||{lot_id:lot.id,action,until_date:until,reason:"まとめて延長",decided_at:new Date().toISOString(),decided_by_name:db.user};
      const list=C222.dec.get(String(lot.id))||[];list.unshift(d);C222.dec.set(String(lot.id),list);delete C222.form[String(lot.id)];ok++;
    }catch(e){failed.push(`${lot.item_name||""} ${lot.lot_no||""}：${v161ErrorText(e)}`)}
    v161ShowProcessing(`まとめて延長しています（${ok+failed.length}/${lots.length}）`);
  }
  v161HideProcessing();
  if(failed.length)alert(`記録できなかったロットがあります（${failed.length}件）。\n${failed.slice(0,10).join("\n")}`);
  return c222Page(`${ok}件を「${C222_ACT[action]}（${c222Md(until)}まで）」で記録しました`);
}
function c222Set(id,key,val){
  const f=C222.form[id]||(C222.form[id]={});f[key]=val;
  if(key==="present")delete f.action;
  const lot=C222.lots.find(l=>String(l.id)===String(id)),el=document.getElementById("c222Lot_"+id);
  if(lot&&el)el.outerHTML=c222LotHtml(lot);
}

/* ===== 保存と続きの処理 ===== */
function c222Val(id){return String(document.getElementById(id)?.value||"").trim()}
async function c222Save(id){
  if(!c222CanUse())return alert("保管期限チェックは管理者・青果社員だけが使えます");
  const lot=C222.lots.find(l=>String(l.id)===String(id));if(!lot)return;
  const f=C222.form[id]||{},present=f.present,action=present===false?"missing":f.action;
  if(present==null||!action)return alert("「ある」か「ない」、どうするかを選んでください");
  let reason="",until=null,special="";
  if(action==="missing"){
    const r=c222Val("c222Reason_"+id),more=c222Val("c222ReasonMore_"+id);
    if(!r)return alert("ない理由を選んでください");
    if(r==="その他"&&!more)return alert("その他のときは、くわしく書いてください");
    reason=more?`${r}：${more}`:r;
  }else reason=c222Val("c222Reason_"+id);
  if((action==="return"||action==="hold")&&!reason)return alert("理由を入れてください");
  if(action==="continue"||action==="trim"){
    until=c222Val("c222Until_"+id);const max=c222AddDays(todayKey(),C222_MAX[action]);
    if(!until||until<todayKey()||until>max)return alert(`${C222_ACT[action]}は、今日から${C222_MAX[action]}日（${c222Md(max)}）までです`);
    if(c222ExtCount(lot)>=C222_EXT_LIMIT){special=c222Val("c222Special_"+id);if(!special)return alert("特別措置の理由を書いてください")}
  }
  if(action==="missing"&&!confirm(`${lot.item_name} ${lot.lot_no||""} を「ない」で記録します。\nこのあと実数調整の画面で残りを0にします。よろしいですか？`))return;
  v161ShowProcessing("記録しています");
  let ans;
  try{ans=await callRpc(C222_RPC,{p_lot_id:lot.id,p_present:present,p_action:action,p_until:until,p_reason:reason,p_elapsed:lot.c222Info.elapsed,p_limit:lot.c222Info.limit,p_special_reason:special})}
  catch(e){v161HideProcessing();return alert(`記録できませんでした。\n${v161ErrorText(e)}`)}
  v161HideProcessing();
  if(!ans?.ok)return alert(ans?.message||"記録できませんでした");
  const d=ans.decision||{lot_id:lot.id,action,until_date:until,reason,decided_at:new Date().toISOString(),decided_by_name:db.user};
  const list=C222.dec.get(String(lot.id))||[];list.unshift(d);C222.dec.set(String(lot.id),list);delete C222.form[id];
  if(["missing","waste","return"].includes(action))return c222Follow(String(lot.id));
  return c222Page(`${lot.item_name} ${lot.lot_no||""}：${C222_ACT[action]}で記録しました`);
}
async function c222Follow(id){
  const lot=C222.lots.find(l=>String(l.id)===String(id));if(!lot)return c222Page();
  const d=c222ThisWeek(lot)||c222Decs(lot)[0];if(!d)return c222Page();
  const kind=d.action==="missing"?"adjust":d.action==="waste"?"waste":"out";
  await qrOperationLotPage(kind,lot.qr_key);
  const set=(el,v)=>{const x=document.getElementById(el);if(!x)return null;x.value=v;x.dispatchEvent(new Event("input",{bubbles:true}));x.dispatchEvent(new Event("change",{bubbles:true}));return x};
  const memo=`保管期限チェック：${C222_ACT[d.action]}${d.reason?`（${d.reason}）`:""}`;
  if(kind==="adjust"){set("qrMoveQty","0");const r=document.getElementById("qrMoveReason");if(r)r.value="実数合わせ"}
  else set("qrMoveQty",String(Number(lot.current_qty||0)));
  if(kind==="waste"){const s=document.getElementById("qrWasteReason");if(s){const opts=[...s.options].map(o=>o.value||o.textContent);const hit=opts.find(o=>/期限/.test(o));s.value=hit||"その他";if(typeof qrToggleWasteOther==="function")qrToggleWasteOther();if(!hit)set("qrWasteReasonOther","保管期限切れ")}}
  if(kind==="out"){set("qrMoveDestination","返品");if(typeof qrToggleShipTiming==="function")qrToggleShipTiming()}
  set("qrMoveMemo",memo);
  if(typeof qrCalcOperation==="function")qrCalcOperation(kind,lot.qr_key);
  const first=document.querySelector("#app .card");
  if(first&&!document.getElementById("c222FollowNote"))first.insertAdjacentHTML("beforebegin",`<div id="c222FollowNote" class="notice"><b>保管期限チェックの続き</b><div class="small">「${esc(C222_ACT[d.action])}」で記録しました。数を確かめて、下の登録ボタンを押してください。登録しないと在庫は減りません（チェックの画面の「処理が終わっていない」に残ります）。</div></div>`);
  C222.at=0;
}

/* ===== 画面 ===== */
async function c222Page(msg=""){
  if(!c222CanUse()){alert("保管期限チェックは管理者・青果社員だけが使えます");return home()}
  setScreen("c222Page",[msg]);
  pageShell("保管期限チェック","読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
  await c222Load(!msg);if(currentScreen!=="c222Page")return;
  if(C222.err)return pageShell("保管期限チェック","",`<div class="err">読み込めませんでした。${esc(C222.err)}</div>`);
  const mon=c222Monday(),c=c222Counts(),by=s=>C222.lots.filter(l=>c222State(l)===s);
  const todo=by("todo"),pending=by("pending"),done=by("done");
  const pendHtml=pending.map(l=>`<div class="card warn">${c222LotHead(l)}<div class="small" style="margin-top:4px">今週：${esc(c222DecText(c222ThisWeek(l)))}</div><button type="button" class="btn blue" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c222Follow",[String(l.id)])}>続きの処理をする（在庫を減らす）</button></div>`).join("");
  const doneHtml=done.map(l=>`<div style="padding:6px 0;border-top:1px solid #e2e8f0"><b>${esc(l.item_name||"")}</b> <span class="small">${esc(l.lot_no||"")}・${l.c222Info.elapsed}日（目安${l.c222Info.limit}日）・残り ${c222QtyText(l)}</span><div class="small">${esc(c222DecText(c222ThisWeek(l)))}</div></div>`).join("");
  const month=todayKey().slice(0,7);
  pageShell("保管期限チェック",`週1回（月曜）。保管の目安日数を過ぎて在庫に残っているロットを確かめます`,`${okHtml(msg)}
   ${C222.needSql?`<div class="err">記録の表がまだありません。SQL 093 を実行してください。</div>`:""}
   <div class="card ${c.todo?"warn":"ok"}"><b>今週（${c222Md(mon)}〜）</b>　まだ ${c.todo}件・処理が終わっていない ${c.pending}件・済み ${c.done}件
    <div class="small" style="margin-top:4px">ロットごとに、実物が「ある」か「ない」かを選びます。延長（使い続ける 最長7日・トリミングして使う 最長3日）は2回まで。3回目からは管理者の特別措置です。記録はあとから消せません。</div></div>
   ${pending.length?`<h3 style="margin:14px 0 6px">処理が終わっていない（${pending.length}件）</h3><div class="small">ない・廃棄・返品で記録しましたが、在庫がまだ残っています。</div>${pendHtml}`:""}
   <h3 style="margin:14px 0 6px">まだ確かめていない（${todo.length}件）</h3>
   ${c251Html(todo)}
   ${todo.length?todo.map(c222LotHtml).join(""):'<div class="card"><div class="small">ありません。今週のチェックは終わりです。</div></div>'}
   <div class="card"><details><summary style="font-weight:800;cursor:pointer">今週 済み（${done.length}件）</summary>${doneHtml||'<div class="small">まだありません</div>'}</details></div>
   <div class="card"><b>月ごとの記録</b><div class="small">監査のときに見せる一覧です。</div>
    <input id="c222Month" type="month" class="input" style="margin-top:8px" value="${month}">
    <div style="display:flex;gap:8px;margin-top:8px"><button type="button" class="btn blue" style="flex:1" ${seikaEventAttrs("click","c222Excel",[])}>Excelで出す</button><button type="button" class="btn btn2" style="flex:1" ${seikaEventAttrs("click","c222Print",[])}>印刷する（PDF）</button></div></div>`);
  if(todo.length>1)c251Count();
}

/* ===== 月ごとの記録 ===== */
const C222_HEAD=["判断した日時","品目","ロット番号","入荷日","経過日数","目安日数","そのときの残り","実物","どうするか","何日まで","延長の回数","特別措置","理由","判断した人"];
async function c222MonthRows(month){
  const [y,m]=String(month||todayKey().slice(0,7)).split("-").map(Number);
  const from=`${y}-${String(m).padStart(2,"0")}-01T00:00:00+09:00`,ny=m===12?y+1:y,nm=m===12?1:m+1,to=`${ny}-${String(nm).padStart(2,"0")}-01T00:00:00+09:00`;
  const enc=s=>encodeURIComponent(s);
  const rows=await qrSelect(C222_TABLE,`select=*&decided_at=gte.${enc(from)}&decided_at=lt.${enc(to)}&order=decided_at.asc&limit=5000`);
  return(rows||[]).filter(r=>{const d=c222Jst(r.decided_at);return d>=from.slice(0,10)&&d<to.slice(0,10)});
}
function c222Aoa(rows){return rows.map(r=>[new Date(r.decided_at).toLocaleString("ja-JP",{timeZone:"Asia/Tokyo"}),r.item_name||"",r.lot_no||"",r.received_date||"",r.elapsed_days??"",r.limit_days??"",`${r.current_qty??""}${r.unit||""}`,r.present?"ある":"ない",C222_ACT[r.action]||r.action,r.until_date||"",r.extension_no||"",r.special?`あり：${r.special_reason||""}`:"",r.reason||"",r.decided_by_name||""])}
async function c222Excel(){
  const month=c222Val("c222Month")||todayKey().slice(0,7);
  if(!ensureXlsxReady())return;
  let rows;try{rows=await c222MonthRows(month)}catch(e){return alert(`読み込めませんでした。\n${v161ErrorText(e)}`)}
  if(!rows.length)return alert(`${month} の記録はありません`);
  const wb=XLSX.utils.book_new(),ws=aoaSheet([C222_HEAD,...c222Aoa(rows)],[20,12,16,11,8,8,10,6,16,11,8,24,30,12]);
  XLSX.utils.book_append_sheet(wb,ws,"保管期限チェック");downloadWorkbookXlsx(wb,`保管期限チェック_${month}.xlsx`);
}
async function c222Print(){
  const month=c222Val("c222Month")||todayKey().slice(0,7);
  const win=window.open("","_blank");if(!win)return alert("新しい画面を開けませんでした（ポップアップを許可してください）");
  win.document.write('<!doctype html><meta charset="utf-8"><p style="font-family:sans-serif">準備しています。</p>');
  let rows;try{rows=await c222MonthRows(month)}catch(e){win.close();return alert(`読み込めませんでした。\n${v161ErrorText(e)}`)}
  const cell=v=>`<td>${esc(String(v))}</td>`;
  win.document.open();
  win.document.write(`<!doctype html><html lang="ja"><meta charset="utf-8"><title>保管期限チェック ${esc(month)}</title><style>body{font-family:"Yu Gothic","Hiragino Sans",sans-serif;font-size:10pt;margin:12mm}h1{font-size:14pt;margin:0 0 4px}table{border-collapse:collapse;width:100%}th,td{border:1px solid #999;padding:3px 4px;vertical-align:top}th{background:#e8eef5}@page{size:A4 landscape;margin:10mm}</style>
   <h1>保管期限チェックの記録　${esc(month.replace("-","年"))}月</h1><div>石岡青果センター　件数 ${rows.length}件　出力 ${esc(new Date().toLocaleString("ja-JP",{timeZone:"Asia/Tokyo"}))}（${esc(db.user||"")}）</div>
   <table style="margin-top:8px"><tr>${C222_HEAD.map(h=>`<th>${esc(h)}</th>`).join("")}</tr>${c222Aoa(rows).map(r=>`<tr>${r.map(cell).join("")}</tr>`).join("")||`<tr><td colspan="${C222_HEAD.length}">記録はありません</td></tr>`}</table>
   <div style="margin-top:16px">確認者：＿＿＿＿＿＿＿＿　　日付：＿＿＿＿＿＿</div></html>`);
  win.document.close();win.focus();setTimeout(()=>win.print(),300);
}

/* ===== ホーム：「今日やること」に出す ===== */
let c222HomeGen=0;
async function c222HomeRow(){
  if(!c222CanUse()||currentScreen!=="home")return;
  const g=++c222HomeGen;
  if(C222.at&&!C222.err)c222HomeRowDraw();  /* c243：前に読んだ分をすぐ出す */
  await c222Load();
  if(g!==c222HomeGen||currentScreen!=="home"||C222.err)return;
  c222HomeRowDraw();
}
function c222HomeRowDraw(){
  const c=c222Counts(),n=c.todo+c.pending;
  document.getElementById("c222HomeRow")?.remove();
  if(!n)return;
  const mon=c222IsMonday();
  const html=`<div id="c222HomeRow" class="v1143TaskRow"${mon?' style="background:#fef2f2;border-radius:8px;padding:6px"':""}><div class="small"><b>保管期限チェック${mon?"（今日は月曜：チェックの日）":""}</b>：まだ ${c.todo}件${c.pending?`・処理が終わっていない ${c.pending}件`:""}</div><button type="button" class="btn ${mon?"red":"btn2"}" ${seikaEventAttrs("click","c222Page",[""])}>開く</button></div>`;
  const rows=document.getElementById("v1143TodayTaskRows");
  if(rows){document.getElementById("v1143TodayTaskEmpty")?.remove();rows.insertAdjacentHTML("afterbegin",html)}
  else document.querySelector(".homePrimary")?.insertAdjacentHTML("beforebegin",`<section class="card">${html}</section>`);
}
const c222HomeBase=seikaLayerCurrent("home");
seikaLayer("home","45-c222-storage-check:c222HomeBase",function(...a){const r=c222HomeBase.apply(this,a);c222HomeRow();return r});

/* ===== QR在庫管理ホームに入口 ===== */
function c222InjectQrHome(tries=0){
  if(currentScreen!=="qrHome"||!c222CanUse())return;
  const box=document.querySelector(".homePrimary");
  if(!box){if(tries<40)setTimeout(()=>c222InjectQrHome(tries+1),100);return}
  if(document.getElementById("c222QrBtn"))return;
  box.insertAdjacentHTML("beforeend",`<button id="c222QrBtn" type="button" class="btn orange" ${seikaEventAttrs("click","c222Page",[""])}>保管期限チェック（週1回）</button>`);
}
const c222QrHomeBase=seikaLayerCurrent("qrHome");
seikaLayer("qrHome","45-c222-storage-check:c222QrHomeBase",async function(...a){const r=await c222QrHomeBase.apply(this,a);c222InjectQrHome();return r});

/* ===== ロットの表示：延長中・保留中 ===== */
function c222LotNote(l){
  const d=(C222.dec.get(String(l?.id))||[])[0];if(!d)return"";
  if(d.action==="hold")return`<div class="v1250Stop">保留中（保管期限チェック）：${esc(d.reason||"")}（${esc(c222Md(c222Jst(d.decided_at)))}・${esc(d.decided_by_name||"")}）</div>`;
  if((d.action==="continue"||d.action==="trim")&&String(d.until_date||"")>=todayKey())return`<div class="v1250Checked">保管期限チェック：${esc(C222_ACT[d.action])} ${esc(c222Md(d.until_date))}まで（${esc(d.decided_by_name||"")}）</div>`;
  return"";
}
const c222LotCardBase=seikaLayerCurrent("qrLotCard");
seikaLayer("qrLotCard","45-c222-storage-check:c222LotCardBase",function(l,showDetail=true,showAge=false){
  const html=c222LotCardBase.apply(this,arguments);
  if(!showAge)return html;
  const extra=c222LotNote(l);if(!extra)return html;
  const i=html.lastIndexOf("</div>");
  return i<0?html+extra:html.slice(0,i)+extra+html.slice(i);
});

/* ===== 出庫：保留のロットは注意を出す ===== */
let c222HoldKey="";
async function c222LatestFor(lot){
  try{const rows=await qrSelect(C222_TABLE,`select=*&lot_id=eq.${lot.id}&order=decided_at.desc&limit=1`);return(rows||[])[0]||null}catch(e){return null}
}
const c222OpPageBase=seikaLayerCurrent("qrOperationLotPage");
seikaLayer("qrOperationLotPage","45-c222-storage-check:c222OpPageBase",async function(kind,q){
  const r=await c222OpPageBase.apply(this,arguments);
  c222HoldKey="";
  if(kind!=="out")return r;
  try{
    const lot=await qrFindLot(q);if(!lot)return r;
    const d=await c222LatestFor(lot);
    if(d?.action!=="hold"||currentScreen!=="qrOperationLotPage")return r;
    c222HoldKey=String(q);
    const first=document.querySelector("#app .card");
    if(first&&!document.getElementById("c222HoldWarn"))first.insertAdjacentHTML("beforebegin",`<div id="c222HoldWarn" class="err"><b>このロットは保留中です</b>（保管期限チェック）<div class="small">理由：${esc(d.reason||"")}（${esc(c222Md(c222Jst(d.decided_at)))}・${esc(d.decided_by_name||"")}）。出庫してよいか確かめてください。</div></div>`);
  }catch(e){}
  return r;
});
const c222SaveMoveBase=seikaLayerCurrent("qrSaveLotMovement");
seikaLayer("qrSaveLotMovement","45-c222-storage-check:c222SaveMoveBase",async function(kind,q){
  if(kind==="out"&&c222HoldKey&&c222HoldKey===String(q)&&!confirm("このロットは保留中です（保管期限チェック）。\n出庫してよいですか？"))return;
  return c222SaveMoveBase.apply(this,arguments);
});

Object.assign(window,{c222AddDays,c251Count,c251ModeChanged,c251AllPick,c251Save,c222Page,c222Set,c222Save,c222Follow,c222Excel,c222Print,c222Load,c222Monday,c222State,c222MonthRows,C222_STATE:()=>C222});
})();
