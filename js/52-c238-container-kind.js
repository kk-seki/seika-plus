/* c238：容器の種類（網コンテナ・鉄コンテナ・パレテーナ）
   ・QR入庫：この3つの容器のときは「容器の種類」を選ぶ（必須）。「その他」は記入が必須。
   ・張り紙・ロットの表示：荷姿の横に種類を出す（js/02-core.js）。
   ・容器の在庫の画面：容器ごと・種類ごとの「石岡にある（中身入り）」と「期間の出庫先別」。種類が未設定の在庫ロットはその場で入れられる。
   SQL 103（qr_lots.container_kind、create_qr_lot_v185、set_qr_container_kind_v1200c238、list_container_stock_v1200c238）。 */
(function(){
const C238_KINDS={
  "網コンテナ":["青紫せき","オレンジせき","新オレンジせき","新シルバーせき","日建せき","WAKO"],
  "鉄コンテナ":["せき","ニチノウ","ASIR","丸米","JAようてい","JAめまんべつ"],
  "パレテーナ":["せき","ニチノウ"]
};
const C238_TYPES=Object.keys(C238_KINDS);
const C238={pending:null,keep:{}};

function c238KindSelectHtml(type,idPrefix,cur=""){
  const opts=C238_KINDS[type]||[],isOther=cur&&!opts.includes(cur);
  return `<select id="${idPrefix}" class="input" ${seikaEventAttrs("change","c238KindChanged",[idPrefix])}>
    <option value="">選んでください</option>${opts.map(k=>`<option value="${esc(k)}"${cur===k?" selected":""}>${esc(k)}</option>`).join("")}
    <option value="__other"${isOther?" selected":""}>その他（記入）</option></select>
    <input id="${idPrefix}Other" class="input" maxlength="40" placeholder="その他の種類を記入（必須）" value="${isOther?esc(cur):""}" style="margin-top:6px;${isOther?"":"display:none"}">`;
}
function c238KindChanged(idPrefix){
  const sel=document.getElementById(idPrefix),o=document.getElementById(idPrefix+"Other");
  if(o){o.style.display=sel&&sel.value==="__other"?"":"none";if(sel&&sel.value==="__other")o.focus()}
  if(idPrefix==="c238Kind")C238.keep[document.getElementById("qrContainerType")?.value||""]=c238ReadKind("c238Kind",true);
}
function c238ReadKind(idPrefix,loose=false){
  const v=document.getElementById(idPrefix)?.value||"";
  if(v==="__other"){const t=String(document.getElementById(idPrefix+"Other")?.value||"").trim();return t||(loose?"":null)}
  return v||(loose?"":null);
}

/* QR入庫の画面：容器の種類 */
function c238InjectForm(){
  const type=document.getElementById("qrContainerType")?.value||"",box=document.getElementById("qrContainerFields");
  document.getElementById("c238KindBox")?.remove();
  if(!box||!C238_KINDS[type])return;
  box.insertAdjacentHTML("afterend",`<div id="c238KindBox" style="margin-top:8px"><label class="label">容器の種類（必須）</label>${c238KindSelectHtml(type,"c238Kind",C238.keep[type]||"")}</div>`);
}
if(typeof qrRenderContainerFields==="function"){
  const c238RenderBase=seikaLayerCurrent("qrRenderContainerFields");
  seikaLayer("qrRenderContainerFields","52-c238-container-kind:c238RenderBase",function(...a){const r=c238RenderBase.apply(this,a);c238InjectForm();return r});
}
const c238SaveBase=seikaLayerCurrent("qrSaveLot");
seikaLayer("qrSaveLot","52-c238-container-kind:c238SaveBase",async function(...a){
  const type=document.getElementById("qrContainerType")?.value||"";
  C238.pending=null;
  if(C238_KINDS[type]){
    if(!document.getElementById("c238Kind"))c238InjectForm();
    const sel=document.getElementById("c238Kind")?.value||"";
    if(!sel){document.getElementById("c238Kind")?.focus();return alert(`${type}の「容器の種類」を選んでください。`)}
    const kind=c238ReadKind("c238Kind");
    if(!kind){document.getElementById("c238KindOther")?.focus();return alert("「その他」のときは、容器の種類を記入してください。")}
    C238.pending={type,kind};
  }
  try{return await c238SaveBase.apply(this,a)}finally{C238.pending=null}
});
/* QR入庫の保存（create_qr_lot_v185）に、選んだ容器の種類を足す */
function c238WithKind(name,args){
  if(name==="create_qr_lot_v185"&&C238.pending&&args&&args.p_lot&&args.p_lot.container_type===C238.pending.type)
    return {...args,p_lot:{...args.p_lot,container_kind:C238.pending.kind}};
  return args;
}
const c238RpcBase=seikaRpcCurrent();
seikaRpcLayer("c238-容器の種類",async function(name,args){
  const next=c238WithKind(name,args);
  return next===args?c238RpcBase.apply(this,arguments):c238RpcBase.call(this,name,next);
});

/* 容器の在庫の画面 */
function c238MonthRange(offset=0){
  const t=todayKey(),y=Number(t.slice(0,4)),m=Number(t.slice(5,7))-1+offset;
  const d=new Date(Date.UTC(y,m,1)),e=new Date(Date.UTC(y,m+1,0));
  const f=x=>x.toISOString().slice(0,10);
  return offset===0?[f(d),t]:[f(d),f(e)];
}
const md=d=>{const m=String(d||"").match(/^(\d{4})-(\d{2})-(\d{2})/);return m?`${Number(m[2])}/${Number(m[3])}`:String(d||"")};
async function c238Page(from="",to="",msg=""){
  if(!from||!to)[from,to]=c238MonthRange(0);
  setScreen("c238Page",[from,to,msg]);
  pageShell("容器の在庫","読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
  let d;try{d=await callRpc("list_container_stock_v1200c238",{p_from:from,p_to:to});if(!d||d.ok===false)throw new Error(d?.message||"読み込めませんでした")}
  catch(e){return pageShell("容器の在庫","",`<div class="err">読み込めませんでした。${esc(e&&e.message||e)}<br>（SQL 103 が入っていないかもしれません）</div>`)}
  if(currentScreen!=="c238Page")return;
  const stock=d.stock||[],out=d.out||[],unset=d.unset||[],can=typeof qrCanEdit==="function"&&qrCanEdit();
  const [tf,tt]=c238MonthRange(0),[lf,lt]=c238MonthRange(-1);
  const nav=`<div class="row" style="gap:6px;flex-wrap:wrap">
    <button type="button" class="btn ${from===tf&&to===tt?"blue":"btn2"}" style="width:auto;margin:0" ${seikaEventAttrs("click","c238Page",[tf,tt,""])}>今月</button>
    <button type="button" class="btn ${from===lf&&to===lt?"blue":"btn2"}" style="width:auto;margin:0" ${seikaEventAttrs("click","c238Page",[lf,lt,""])}>先月</button></div>
    <div class="row" style="gap:6px;margin-top:8px;align-items:center"><input id="c238From" type="date" class="input" value="${esc(from)}" style="margin:0"><span>〜</span><input id="c238To" type="date" class="input" value="${esc(to)}" style="margin:0">
    <button type="button" class="btn btn2" style="width:auto;margin:0" ${seikaEventAttrs("click","c238Apply",[])}>表示</button></div>`;
  const sec=C238_TYPES.map(type=>{
    const kinds=[...new Set([...(C238_KINDS[type]||[]),...stock.filter(s=>s.container_type===type).map(s=>s.kind),...out.filter(o=>o.container_type===type).map(o=>o.kind)])];
    const rows=kinds.map(k=>{
      const s=stock.find(x=>x.container_type===type&&x.kind===k),os=out.filter(x=>x.container_type===type&&x.kind===k);
      if(!s&&!os.length)return "";
      const outTxt=os.length?os.map(o=>`${esc(o.destination)} ${fmt(Number(o.qty)||0)}基`).join("・"):"なし";
      const total=os.reduce((a,o)=>a+(Number(o.qty)||0),0);
      return `<tr><td><b>${esc(k)}</b></td><td style="text-align:right"><b>${fmt(Number(s?.qty)||0)}基</b><div class="small">${s?`${s.lots}ロット`:""}</div></td><td class="small">${total?`計 ${fmt(total)}基：`:""}${outTxt}</td></tr>`;
    }).join("");
    const st=stock.filter(x=>x.container_type===type).reduce((a,x)=>a+(Number(x.qty)||0),0);
    return `<div class="card"><div class="itemHead"><b style="font-size:18px">${esc(type)}</b><span class="small">石岡にある 計 ${fmt(st)}基</span></div>
      ${rows?`<table class="table" style="width:100%;margin-top:6px"><thead><tr><th>種類</th><th style="text-align:right">石岡にある（中身入り）</th><th>この期間の出庫先</th></tr></thead><tbody>${rows}</tbody></table>`:'<div class="small">在庫も出庫もありません</div>'}</div>`;
  }).join("");
  const unsetHtml=unset.length?`<div class="card warn"><b>容器の種類が未設定の在庫（${unset.length}ロット）</b><div class="small">${can?"選んで「保存」を押すと入ります。":"管理者・青果社員が入れられます。"}</div>
    ${unset.map(u=>`<div style="padding:8px 0;border-top:1px solid #e2e8f0"><div><b>${esc(u.item_name||"")}</b> <span class="small">${esc(u.container_type)}・${fmt(Number(u.qty)||0)}基・入荷 ${esc(md(u.received_date))}・${esc(u.supplier||"")}</span></div>
      <div class="small">ロット：${esc(u.lot_no||"")}</div>
      ${can?`<div class="row" style="gap:6px;align-items:flex-start;margin-top:4px"><div style="flex:1">${c238KindSelectHtml(u.container_type,"c238K_"+u.qr_key,"")}</div><button type="button" class="btn blue" style="width:auto;margin:0" ${seikaEventAttrs("click","c238SetKind",[u.qr_key,from,to])}>保存</button></div>`:""}</div>`).join("")}</div>`:"";
  pageShell("容器の在庫",`網コンテナ・鉄コンテナ・パレテーナ（中身が入っているもの）。出庫先は ${md(from)}〜${md(to)} に出した数`,`${typeof okHtml==="function"?okHtml(msg):""}<div class="card">${nav}</div>${sec}${unsetHtml}`);
}
function c238Apply(){const f=document.getElementById("c238From")?.value,t=document.getElementById("c238To")?.value;if(!f||!t)return alert("期間を入れてください");return c238Page(f<=t?f:t,f<=t?t:f,"")}
async function c238SetKind(qrKey,from,to){
  const id="c238K_"+qrKey,sel=document.getElementById(id)?.value||"";
  if(!sel)return alert("容器の種類を選んでください");
  const kind=c238ReadKind(id);if(!kind)return alert("「その他」のときは、容器の種類を記入してください");
  try{const a=await callRpc("set_qr_container_kind_v1200c238",{p_qr_key:qrKey,p_kind:kind});if(!a||a.ok===false)throw new Error(a?.message||"保存できませんでした")}
  catch(e){return alert(`保存できませんでした。\n${e&&e.message||e}`)}
  return c238Page(from,to,`容器の種類を「${kind}」にしました`);
}
/* ロットから直す（ロットの表示の「容器の種類を直す」） */
async function c238EditKind(qrKey,type,cur=""){
  setScreen("c238EditKind",[qrKey,type,cur]);
  pageShell("容器の種類を直す",esc(type),`<div class="card"><label class="label">容器の種類</label>${c238KindSelectHtml(type,"c238KE",cur)}
    <button type="button" class="btn blue" style="width:100%;margin-top:10px" ${seikaEventAttrs("click","c238SaveEdit",[qrKey])}>保存</button>
    <button type="button" class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","goBack",[])}>戻る</button></div>`);
}
async function c238SaveEdit(qrKey){
  const sel=document.getElementById("c238KE")?.value||"";if(!sel)return alert("容器の種類を選んでください");
  const kind=c238ReadKind("c238KE");if(!kind)return alert("「その他」のときは、容器の種類を記入してください");
  try{const a=await callRpc("set_qr_container_kind_v1200c238",{p_qr_key:qrKey,p_kind:kind});if(!a||a.ok===false)throw new Error(a?.message||"保存できませんでした")}
  catch(e){return alert(`保存できませんでした。\n${e&&e.message||e}`)}
  alert(`容器の種類を「${kind}」にしました`);
  if(typeof qrScannedLotActionPage==="function")return qrScannedLotActionPage(qrKey);return home();
}

/* QR在庫管理ホームに入口 */
function c238InjectQrHome(tries=0){
  if(currentScreen!=="qrHome")return;
  const box=document.querySelector(".homePrimary");
  if(!box){if(tries<40)setTimeout(()=>c238InjectQrHome(tries+1),100);return}
  if(document.getElementById("c238QrBtn"))return;
  box.insertAdjacentHTML("beforeend",`<button id="c238QrBtn" type="button" class="btn btn2" ${seikaEventAttrs("click","c238Page",["","",""])}>容器の在庫（網・鉄コンテナ・パレテーナ）</button>`);
}
const c238QrHomeBase=seikaLayerCurrent("qrHome");
seikaLayer("qrHome","52-c238-container-kind:c238QrHomeBase",async function(...a){const r=await c238QrHomeBase.apply(this,a);setTimeout(()=>c238InjectQrHome(),0);return r});

Object.assign(window,{C238_KINDS,c238WithKind,c238KindChanged,c238Page,c238Apply,c238SetKind,c238EditKind,c238SaveEdit,c238InjectForm});
})();
