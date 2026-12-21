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

/* c241：パレテーナ・網コンテナ・鉄コンテナの見分け方（写真）。荷姿の選択の下に、いつも出す（押すと開く） */
const C241_GUIDE=[
  {img:"./img/container-ami.jpg",name:"網コンテナ（小）",text:"3つの中でいちばん小さい。銀色の金網のかご"},
  {img:"./img/container-paletena.jpg",name:"パレテーナ（中）",text:"網コンテナを大きくしたもの。網コンテナより背が高い・横に長い"},
  {img:"./img/container-tetsu.jpg",name:"鉄コンテナ（大）",text:"いちばん大きい。金網のかごではなく、太い鉄の枠でできている。重くて、がっしりしている"}
];
function c241GuideHtml(){
  return `<details id="c241Guide" class="c241Guide" style="margin-top:8px"><summary style="cursor:pointer;font-weight:800;color:#1d4ed8">パレテーナ・網コンテナ・鉄コンテナの見分け方（写真）</summary>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin-top:8px">
    ${C241_GUIDE.map(g=>`<figure style="margin:0;border:2px solid #94a3b8;border-radius:10px;overflow:hidden;background:#fff">
      <img src="${g.img}" alt="${esc(g.name)}の写真" loading="lazy" style="display:block;width:100%;height:auto">
      <figcaption style="padding:6px"><b>${esc(g.name)}</b>${g.text?`<div class="small">${esc(g.text)}</div>`:""}</figcaption></figure>`).join("")}
    </div><div class="small" style="margin-top:6px;padding:6px;background:#fef9c3;border-radius:8px"><b>大きさ：網コンテナ ＜ パレテーナ ＜ 鉄コンテナ</b><br>同じ名前でも種類があり、形が少しちがいます。<b style="color:#b91c1c">黒いネットはどれにも付いていることがあるので、ネットでは見分けない。</b><br>わからない時は、入力する前に聞いてください。</div></details>`;
}
function c241InjectGuide(){
  const sel=document.getElementById("qrContainerType");
  if(!sel||document.getElementById("c241Guide"))return;
  sel.insertAdjacentHTML("afterend",c241GuideHtml());
}

/* QR入庫の画面：容器の種類 */
function c238InjectForm(){
  c241InjectGuide();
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
  /* c240：在庫のロットごとに、荷姿（網・鉄・パレテーナの間）と容器の種類を直せる。種類が未設定のロットを上に */
  const lots=(d.lots&&d.lots.length?d.lots:unset.map(u=>({...u,kind:null}))).slice().sort((a,b)=>(a.kind?1:0)-(b.kind?1:0));
  const lotRow=u=>`<div class="c240Lot" style="padding:8px 0;border-top:1px solid #e2e8f0">
      <div class="itemHead"><div><b>${esc(u.item_name||"")}</b> <span class="small">${esc(u.container_type)}・${u.kind?esc(u.kind):'<b style="color:#c2410c">種類 未設定</b>'}</span>
        <div class="small">${fmt(Number(u.qty)||0)}基・入荷 ${esc(md(u.received_date))}・${esc(u.supplier||"")}・ロット：${esc(u.lot_no||"")}</div></div></div>
      ${can?`<details${u.kind?"":" open"}><summary class="small" style="cursor:pointer;color:#1d4ed8;font-weight:800">${u.kind?"荷姿・種類を直す":"種類を入れる（荷姿も直せます）"}</summary>
        ${c240EditorHtml("c240_"+u.qr_key,u.container_type,u.kind||"")}
        <button type="button" class="btn blue" style="width:100%;margin-top:6px" ${seikaEventAttrs("click","c240SaveInline",[u.qr_key,from,to])}>保存</button></details>`:""}</div>`;
  const unsetCount=lots.filter(u=>!u.kind).length;
  const unsetHtml=lots.length?`<div class="card ${unsetCount?"warn":""}"><b>在庫のロット（${lots.length}ロット${unsetCount?`・種類 未設定 ${unsetCount}`:""}）</b>
    <div class="small">${can?"荷姿（網コンテナ・鉄コンテナ・パレテーナ）や容器の種類を間違えたときは、ここで直せます。ロット情報にも反映されます。":"管理者・青果社員が直せます。"}</div>
    ${lots.map(lotRow).join("")}</div>`:"";
  pageShell("容器の在庫",`網コンテナ・鉄コンテナ・パレテーナ（中身が入っているもの）。出庫先は ${md(from)}〜${md(to)} に出した数`,`${typeof okHtml==="function"?okHtml(msg):""}<div class="card">${nav}</div>${sec}${unsetHtml}`);
}
function c238Apply(){const f=document.getElementById("c238From")?.value,t=document.getElementById("c238To")?.value;if(!f||!t)return alert("期間を入れてください");return c238Page(f<=t?f:t,f<=t?t:f,"")}
/* c240：荷姿（網・鉄・パレテーナの間）と容器の種類を、いっしょに直す */
function c240EditorHtml(prefix,type,kind){
  return `<div style="margin-top:6px"><label class="label">荷姿</label>
    <select id="${prefix}T" class="input" ${seikaEventAttrs("change","c240TypeChanged",[prefix])}>${C238_TYPES.map(t=>`<option value="${esc(t)}"${t===type?" selected":""}>${esc(t)}</option>`).join("")}</select>
    <label class="label" style="margin-top:6px">容器の種類</label><div id="${prefix}KBox">${c238KindSelectHtml(type,prefix+"K",kind)}</div></div>`;
}
function c240TypeChanged(prefix){
  const t=document.getElementById(prefix+"T")?.value||"",box=document.getElementById(prefix+"KBox");
  if(box)box.innerHTML=c238KindSelectHtml(t,prefix+"K","");
}
function c240Read(prefix){
  const type=document.getElementById(prefix+"T")?.value||"";
  if(!document.getElementById(prefix+"K")?.value){alert("容器の種類を選んでください");return null}
  const kind=c238ReadKind(prefix+"K");if(!kind){alert("「その他」のときは、容器の種類を記入してください");return null}
  return {type,kind};
}
async function c240Save(qrKey,v){
  const a=await callRpc("set_qr_container_v1200c240",{p_qr_key:qrKey,p_container_type:v.type,p_kind:v.kind});
  if(!a||a.ok===false)throw new Error(a?.message||"保存できませんでした");
  return a;
}
async function c240SaveInline(qrKey,from,to){
  const v=c240Read("c240_"+qrKey);if(!v)return;
  try{const a=await c240Save(qrKey,v);return c238Page(from,to,a.changed?`${v.type}（${v.kind}）にしました`:"変わったところはありません")}
  catch(e){alert(`保存できませんでした。\n${e&&e.message||e}`)}
}
/* ロットの表示の「容器を直す」 */
async function c238EditKind(qrKey,type,cur=""){
  setScreen("c238EditKind",[qrKey,type,cur]);
  pageShell("容器を直す","荷姿（網コンテナ・鉄コンテナ・パレテーナ）と容器の種類",`<div class="card">${c240EditorHtml("c240E",type,cur)}
    <div class="small" style="margin-top:8px">直すと、ロット情報に反映され、「ロット情報訂正」の履歴が残ります。数量は変わりません。</div>
    <button type="button" class="btn blue" style="width:100%;margin-top:10px" ${seikaEventAttrs("click","c238SaveEdit",[qrKey])}>保存</button>
    <button type="button" class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","goBack",[])}>戻る</button></div>`);
}
async function c238SaveEdit(qrKey){
  const v=c240Read("c240E");if(!v)return;
  try{const a=await c240Save(qrKey,v);alert(a.changed?`${v.type}（${v.kind}）にしました`:"変わったところはありません")}
  catch(e){return alert(`保存できませんでした。\n${e&&e.message||e}`)}
  if(typeof qrLotDetail==="function")return qrLotDetail(qrKey);return home();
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

Object.assign(window,{C238_KINDS,c241InjectGuide,c238WithKind,c238KindChanged,c238Page,c238Apply,c238EditKind,c238SaveEdit,c240TypeChanged,c240SaveInline,c240EditorHtml,c238InjectForm});
})();
