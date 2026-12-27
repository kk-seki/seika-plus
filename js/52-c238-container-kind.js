/* c238：容器の種類（網コンテナ・鉄コンテナ・パレテーナ）
   ・QR入庫：この3つの容器のときは「容器の種類」を選ぶ（必須）。「その他」は記入が必須。
   ・張り紙・ロットの表示：荷姿の横に種類を出す（js/02-core.js）。
   ・容器の在庫の画面：容器ごと・種類ごとの「石岡にある（中身入り）」と「期間の出庫先別」。種類が未設定の在庫ロットはその場で入れられる。
   SQL 103（qr_lots.container_kind、create_qr_lot_v185、set_qr_container_kind_v1200c238、list_container_stock_v1200c238）。
   c242：1つのロットに種類が混ざっているとき（例：青紫せき6・オレンジせき4）。入庫・直す画面で「種類が混ざっている」を押して種類ごとの基数を入れる（合計＝入庫数）。
   混ざっているロットの出庫・廃棄では、種類ごとの基数を入れる（出庫の記録に内訳が残る）。SQL 105。 */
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

/* c242：種類が混ざっているとき（種類ごとの基数） */
function c242KindsText(kinds){return (kinds||[]).map(k=>`${k.kind}${fmt(Number(k.qty)||0)}`).join("・")}
function c242PickHtml(type,prefix,cur="",kinds=null){
  const mixed=Array.isArray(kinds)&&kinds.length>=2,opts=C238_KINDS[type]||[];
  const q=k=>{const x=mixed&&kinds.find(e=>e.kind===k);return x?esc(String(x.qty)):""};
  const others=mixed?kinds.filter(e=>!opts.includes(e.kind)):[];
  const otherRow=(i)=>`<div class="row" style="gap:6px;margin-top:4px;align-items:center"><input id="${prefix}MixON${i}" class="input" maxlength="40" placeholder="その他の種類" value="${others[i]?esc(others[i].kind):""}" style="margin:0;flex:1"><input id="${prefix}MixOQ${i}" class="input c242Q" type="number" inputmode="numeric" min="0" step="1" placeholder="基" value="${others[i]?esc(String(others[i].qty)):""}" style="margin:0;width:90px" ${seikaEventAttrs("input","c242MixSum",[prefix])}></div>`;
  return `<div id="${prefix}One"${mixed?' style="display:none"':""}>${c238KindSelectHtml(type,prefix,mixed?"":cur)}</div>
    <label class="small" style="display:flex;gap:6px;align-items:center;margin-top:6px;font-weight:800"><input id="${prefix}Mix" type="checkbox"${mixed?" checked":""} ${seikaEventAttrs("change","c242MixToggle",[prefix])} style="width:22px;height:22px"> 種類が混ざっている（種類ごとに基数を入れる）</label>
    <div id="${prefix}MixBox" style="${mixed?"":"display:none;"}margin-top:4px;padding:6px;border:2px solid #94a3b8;border-radius:8px">
      ${opts.map((k,i)=>`<div class="row" style="gap:6px;margin-top:4px;align-items:center"><span style="flex:1;font-weight:800">${esc(k)}</span><input id="${prefix}MixQ${i}" class="input c242Q" type="number" inputmode="numeric" min="0" step="1" placeholder="基" value="${q(k)}" style="margin:0;width:90px" ${seikaEventAttrs("input","c242MixSum",[prefix])}></div>`).join("")}
      ${otherRow(0)}${otherRow(1)}
      <div id="${prefix}MixSum" class="small" style="margin-top:6px;font-weight:800"></div></div>`;
}
function c242MixToggle(prefix){
  const on=!!document.getElementById(prefix+"Mix")?.checked;
  const one=document.getElementById(prefix+"One"),box=document.getElementById(prefix+"MixBox");
  if(one)one.style.display=on?"none":"";if(box)box.style.display=on?"":"none";
  c242MixSum(prefix);
}
function c242ReadMix(prefix,type){
  const out=[],opts=C238_KINDS[type]||[];
  opts.forEach((k,i)=>{const n=Number(document.getElementById(`${prefix}MixQ${i}`)?.value||0);if(n>0)out.push({kind:k,qty:n})});
  for(const i of [0,1]){const k=String(document.getElementById(`${prefix}MixON${i}`)?.value||"").trim(),n=Number(document.getElementById(`${prefix}MixOQ${i}`)?.value||0);if(n>0)out.push({kind:k,qty:n})}
  return out;
}
function c242MixSum(prefix){
  const el=document.getElementById(prefix+"MixSum");if(!el)return;
  const type=el.closest("[data-c242-type]")?.dataset.c242Type||document.getElementById("qrContainerType")?.value||"";
  const rows=c242ReadMix(prefix,type),sum=rows.reduce((a,r)=>a+r.qty,0);
  el.textContent=`合計 ${fmt(sum)}基`;
}
/* 選んだ種類を読む。total＝入庫数（混ざっているとき、合計がこれと同じか確かめる） */
function c242ReadPick(prefix,type,total){
  if(document.getElementById(prefix+"Mix")?.checked){
    const rows=c242ReadMix(prefix,type);
    if(rows.some(r=>!r.kind)){alert("「その他の種類」に基数を入れたときは、種類の名前も書いてください。");return null}
    if(rows.length<2){alert("種類が混ざっているときは、2つ以上の種類に基数を入れてください。\n（1種類だけなら、「種類が混ざっている」を外してください）");return null}
    const sum=rows.reduce((a,r)=>a+r.qty,0);
    if(Number(total)>0&&sum!==Number(total)){alert(`種類ごとの基数の合計（${fmt(sum)}基）を、入庫数（${fmt(Number(total))}基）と同じにしてください。`);return null}
    return {kind:c242KindsText(rows),kinds:rows};
  }
  if(!document.getElementById(prefix)?.value){document.getElementById(prefix)?.focus();alert(`${type}の「容器の種類」を選んでください。`);return null}
  const kind=c238ReadKind(prefix);
  if(!kind){document.getElementById(prefix+"Other")?.focus();alert("「その他」のときは、容器の種類を記入してください。");return null}
  return {kind,kinds:null};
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
      <img src="${g.img}" alt="${esc(g.name)}の写真" decoding="async" style="display:block;width:100%;height:auto">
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
  box.insertAdjacentHTML("afterend",`<div id="c238KindBox" style="margin-top:8px"><label class="label">容器の種類（必須）</label><div data-c242-type="${esc(type)}">${c242PickHtml(type,"c238Kind",C238.keep[type]||"")}</div></div>`);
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
    const v=c242ReadPick("c238Kind",type,Number(document.getElementById("qrQty")?.value||0));
    if(!v)return;
    C238.pending={type,kind:v.kind,kinds:v.kinds};
  }
  try{return await c238SaveBase.apply(this,a)}finally{C238.pending=null}
});
/* QR入庫の保存（create_qr_lot_v185）に、選んだ容器の種類を足す */
function c238WithKind(name,args){
  if(name==="create_qr_lot_v185"&&C238.pending&&args&&args.p_lot&&args.p_lot.container_type===C238.pending.type)
    return {...args,p_lot:{...args.p_lot,container_kind:C238.pending.kind,...(C238.pending.kinds?{container_kinds:C238.pending.kinds}:{})}};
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
  const lotRow=u=>{C240_TOTAL["c240_"+u.qr_key]=Number(u.received_qty)||0;return `<div class="c240Lot" style="padding:8px 0;border-top:1px solid #e2e8f0">
      <div class="itemHead"><div><b>${esc(u.item_name||"")}</b> <span class="small">${esc(u.container_type)}・${u.kind?esc(u.kind):'<b style="color:#c2410c">種類 未設定</b>'}</span>
        <div class="small">${fmt(Number(u.qty)||0)}基・入荷 ${esc(md(u.received_date))}・${esc(u.supplier||"")}・ロット：${esc(u.lot_no||"")}</div>
        ${Array.isArray(u.kinds)&&u.kinds.length>=2&&Array.isArray(u.remaining)?`<div class="small">いま残っている内訳：<b>${esc(c242KindsText(u.remaining.filter(r=>Number(r.qty)>0))||"なし")}</b></div>`:""}</div></div>
      ${can?`<details${u.kind?"":" open"}><summary class="small" style="cursor:pointer;color:#1d4ed8;font-weight:800">${u.kind?"荷姿・種類を直す":"種類を入れる（荷姿も直せます）"}</summary>
        ${c240EditorHtml("c240_"+u.qr_key,u.container_type,u.kind||"",u.kinds,u.received_qty)}
        <button type="button" class="btn blue" style="width:100%;margin-top:6px" ${seikaEventAttrs("click","c240SaveInline",[u.qr_key,from,to])}>保存</button></details>`:""}</div>`};
  const unsetCount=lots.filter(u=>!u.kind).length;
  const unsetHtml=lots.length?`<div class="card ${unsetCount?"warn":""}"><b>在庫のロット（${lots.length}ロット${unsetCount?`・種類 未設定 ${unsetCount}`:""}）</b>
    <div class="small">${can?"荷姿（網コンテナ・鉄コンテナ・パレテーナ）や容器の種類を間違えたときは、ここで直せます。ロット情報にも反映されます。":"管理者・青果社員が直せます。"}</div>
    ${lots.map(lotRow).join("")}</div>`:"";
  pageShell("容器の在庫",`網コンテナ・鉄コンテナ・パレテーナ（中身が入っているもの）。出庫先は ${md(from)}〜${md(to)} に出した数`,`${typeof okHtml==="function"?okHtml(msg):""}<div class="card">${nav}</div>${sec}${unsetHtml}`);
}
function c238Apply(){const f=document.getElementById("c238From")?.value,t=document.getElementById("c238To")?.value;if(!f||!t)return alert("期間を入れてください");return c238Page(f<=t?f:t,f<=t?t:f,"")}
/* c240：荷姿（網・鉄・パレテーナの間）と容器の種類を、いっしょに直す */
const C240_TOTAL={};
function c240EditorHtml(prefix,type,kind,kinds=null,total=0){
  C240_TOTAL[prefix]=Number(total)||0;
  return `<div style="margin-top:6px"><label class="label">荷姿</label>
    <select id="${prefix}T" class="input" ${seikaEventAttrs("change","c240TypeChanged",[prefix])}>${C238_TYPES.map(t=>`<option value="${esc(t)}"${t===type?" selected":""}>${esc(t)}</option>`).join("")}</select>
    <label class="label" style="margin-top:6px">容器の種類</label><div id="${prefix}KBox" data-c242-type="${esc(type)}">${c242PickHtml(type,prefix+"K",kind,kinds)}</div></div>`;
}
function c240TypeChanged(prefix){
  const t=document.getElementById(prefix+"T")?.value||"",box=document.getElementById(prefix+"KBox");
  if(box){box.dataset.c242Type=t;box.innerHTML=c242PickHtml(t,prefix+"K","")}
}
function c240Read(prefix){
  const type=document.getElementById(prefix+"T")?.value||"";
  const v=c242ReadPick(prefix+"K",type,C240_TOTAL[prefix]||0);
  return v?{type,...v}:null;
}
async function c240Save(qrKey,v){
  const a=await callRpc("set_qr_container_v1200c242",{p_qr_key:qrKey,p_container_type:v.type,p_kinds:v.kinds||[{kind:v.kind,qty:1}]});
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
  const lot=typeof qrFindLot==="function"?await qrFindLot(qrKey).catch(()=>null):null;
  if(currentScreen!=="c238EditKind")return;
  pageShell("容器を直す","荷姿（網コンテナ・鉄コンテナ・パレテーナ）と容器の種類",`<div class="card">${c240EditorHtml("c240E",lot?.container_type||type,lot?.container_kind??cur,lot?.container_kinds,lot?.received_qty)}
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
seikaLayer("qrHome","52-c238-container-kind:c238QrHomeBase",async function(...a){const r=await c238QrHomeBase.apply(this,a);c238InjectQrHome();return r});

/* c242：種類が混ざっているロットの出庫・廃棄。種類ごとの基数を入れる（合計＝出す数） */
const C242={busy:"",pending:null,seen:typeof WeakSet==="function"?new WeakSet():null};
async function c242InjectOut(){
  const btn=document.querySelector('[data-seika-click-action="qrSaveLotMovement"]');
  if(!btn||document.getElementById("c242OutBox"))return;
  /* c249：同じ画面（同じ保存ボタン）は1回だけ調べる。調べ直すと、画面が少し変わるたびにロットを読み直していた */
  if(C242.seen){if(C242.seen.has(btn))return;C242.seen.add(btn)}
  let args;try{args=JSON.parse(decodeURIComponent(btn.getAttribute("data-seika-click-args")||""))}catch(e){return}
  const [kind,q]=args||[];if(kind!=="out"&&kind!=="waste")return;
  const tag=kind+"|"+q;if(C242.busy===tag)return;C242.busy=tag;
  try{
    const lot=typeof qrFindLot==="function"?await qrFindLot(q).catch(()=>null):null;
    if(!lot||!Array.isArray(lot.container_kinds)||lot.container_kinds.length<2)return;
    let rem=null;try{rem=await callRpc("seika_lot_kinds_v1200c242",{p_lot_id:lot.id})}catch(e){}
    if(!Array.isArray(rem))rem=lot.container_kinds;
    const b=document.querySelector('[data-seika-click-action="qrSaveLotMovement"]');
    if(!b||document.getElementById("c242OutBox"))return;
    b.insertAdjacentHTML("beforebegin",`<div id="c242OutBox" class="card warn" style="margin-top:12px" data-qr="${esc(lot.qr_key)}">
      <b>容器の種類が混ざっています（必須）</b><div class="small">${kind==="out"?"出庫":"廃棄"}する基数を、種類ごとに入れてください。合計を上の数と同じにします。</div>
      ${rem.map((r,i)=>`<div class="row" style="gap:6px;margin-top:6px;align-items:center"><span style="flex:1"><b>${esc(r.kind)}</b> <span class="small">残り ${fmt(Number(r.qty)||0)}基</span></span>
        <input id="c242OutQ${i}" class="input" type="number" inputmode="numeric" min="0" step="1" placeholder="基" data-kind="${esc(r.kind)}" data-max="${Number(r.qty)||0}" style="margin:0;width:90px"></div>`).join("")}</div>`);
  }finally{if(C242.busy===tag)C242.busy=""}
}
function c242ReadOut(){
  const box=document.getElementById("c242OutBox");if(!box)return {none:true};
  const rows=[...box.querySelectorAll("input[data-kind]")].map(e=>({kind:e.dataset.kind,qty:Number(e.value||0),max:Number(e.dataset.max||0),el:e}));
  const qty=Number(document.getElementById("qrMoveQty")?.value||0),sum=rows.reduce((a,r)=>a+(r.qty>0?r.qty:0),0);
  const over=rows.find(r=>r.qty>r.max);
  if(over){over.el.focus();return {error:`${over.kind}は残り${fmt(over.max)}基です。`}}
  if(!(sum>0)){rows[0]?.el.focus();return {error:"容器の種類ごとに、基数を入れてください。"}}
  if(sum!==qty)return {error:`種類ごとの基数の合計（${fmt(sum)}基）を、数量（${fmt(qty)}基）と同じにしてください。`};
  return {qr:box.dataset.qr,kinds:rows.filter(r=>r.qty>0).map(r=>({kind:r.kind,qty:r.qty}))};
}
if(typeof MutationObserver==="function"&&document.body){
  new MutationObserver(()=>{if(document.querySelector('[data-seika-click-action="qrSaveLotMovement"]')&&!document.getElementById("c242OutBox"))c242InjectOut()}).observe(document.body,{childList:true,subtree:true});
}
const c242MoveBase=seikaLayerCurrent("qrSaveLotMovement");
seikaLayer("qrSaveLotMovement","52-c238-container-kind:c242MoveBase",async function(kind,q){
  if(kind!=="out"&&kind!=="waste")return c242MoveBase.apply(this,arguments);
  const v=c242ReadOut();
  if(v.error)return alert(v.error);
  const r=await c242MoveBase.apply(this,arguments);
  /* 保存できたら（画面が変わったら）、いま登録した出庫・廃棄に内訳を付ける */
  if(v.kinds&&!document.getElementById("c242OutBox")){
    try{await callRpc("record_container_out_v1200c242",{p_qr_key:v.qr,p_kinds:v.kinds})}catch(e){console.warn("容器の内訳を記録できませんでした",e)}
  }
  return r;
});

Object.assign(window,{c242MixToggle,c242MixSum,c242PickHtml,c242ReadOut,c242InjectOut,C238_KINDS,c241InjectGuide,c238WithKind,c238KindChanged,c238Page,c238Apply,c238EditKind,c238SaveEdit,c240TypeChanged,c240SaveInline,c240EditorHtml,c238InjectForm});
})();
