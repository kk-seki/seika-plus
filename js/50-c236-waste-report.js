/* c236：廃棄報告書
   石岡の廃棄で、同じ品目・同じ日の廃棄の合計（QR廃棄＋トリミング廃棄）が3万円を超えたら、仕入れ担当者が廃棄報告書を出す。
   ① 廃棄を登録したとき：3万円を超えたら「廃棄報告書が必要です（担当：〇〇）」と知らせる
   ② ホーム：仕入れ担当は自分の担当分、管理者は全員分の「報告書がまだ」と「金額未計算の廃棄」
   ③ 報告書の画面：ロットの詳しいこと・LINE用の文面をコピー・提出済みにする
   じゃがいも類は担当者を決めない（平田さんが判断して連絡する）。SQL 101（list_waste_reports_v1200c236）。 */
(function(){
const C236_FROM="2026-12-01";            // この日より前の廃棄は数えない（使い始めの日）
const C236_LIMIT=30000;
const C236={at:0,data:null,err:"",loading:null,alerted:new Set()};

function c236Role(){return String(db?.role||"")}
function c236CanSee(){return ["admin","buyer","sales","clerk"].includes(c236Role())}
function c236CanMark(){return ["admin","buyer","sales","clerk"].includes(c236Role())}
async function c236Load(force=false){
  if(!force&&C236.data&&Date.now()-C236.at<60000)return C236.data;
  if(C236.loading)return C236.loading;
  C236.loading=(async()=>{
    try{const ans=await callRpc("list_waste_reports_v1200c236",{p_from:C236_FROM,p_to:null});
      if(!ans||ans.ok===false)throw new Error(ans?.message||"読み込めませんでした");
      C236.data=ans;C236.err="";C236.at=Date.now();
    }catch(e){C236.err=e&&e.message||String(e)}
    finally{C236.loading=null}
    return C236.data;
  })();
  return C236.loading;
}
const yen=n=>`${Math.round(Number(n)||0).toLocaleString("ja-JP")}円`;
const md=d=>{const m=String(d||"").match(/^(\d{4})-(\d{2})-(\d{2})/);return m?`${Number(m[2])}/${Number(m[3])}`:String(d||"")};
const kg=n=>{const v=Number(n);return Number.isFinite(v)&&v>0?`${Math.round(v*10)/10}kg`:""};
function c236Groups(){return (C236.data&&C236.data.groups)||[]}
function c236Need(g){return g.over&&!g.submitted_at}
function c236Mine(g){return c236Role()==="admin"?true:!!g.mine}
function c236StaffText(g){
  const s=(g.staffs||[]).filter(Boolean);
  if(g.no_staff&&!s.length)return "担当：未設定（平田さんが判断して連絡）";
  return `担当：${s.join("・")}${g.no_staff?"（一部は担当未設定）":""}`;
}
function c236RowQty(r){return r.source==="trim"?`トリミング廃棄 ${kg(r.weight)}`:`${Number(r.qty)||0}${r.unit||""}${r.weight?`（${kg(r.weight)}）`:""}`}
function c236LineText(g){
  const s=(g.staffs||[]).filter(Boolean);
  const to=s.length?s.map(x=>`${x}さん`).join("・"):"担当者様";
  const lines=[`${to}`,"お疲れ様です。","",
    `${md(g.date)}に${g.item}を廃棄しました。廃棄金額の合計が${yen(g.total_yen)}（3万円超え）のため、廃棄報告書の提出が必要です。お手数ですが、記入をお願いします。`,""];
  (g.rows||[]).forEach((r,i)=>{
    lines.push(`【${i+1}】${c236RowQty(r)}${r.yen!=null?`　${yen(r.yen)}`:"　金額未計算"}`);
    if(r.received_date)lines.push(`・入荷日：${md(r.received_date)}`);
    if(r.supplier||r.origin)lines.push(`・仕入先：${r.supplier||""}${r.origin?`（${r.origin}）`:""}`);
    if(r.lot_no)lines.push(`・ロット：${r.lot_no}`);
    const why=[r.reason&&r.reason!=="トリミング廃棄"?String(r.reason).replace(/^その他[:：]?/,""):"",r.memo||""].filter(Boolean).join(" ");
    if(why)lines.push(`・理由：${why}`);
    lines.push("");
  });
  lines.push("詳しくは、SEIKA＋の各ロットの詳細で確認できます。","よろしくお願いします。");
  return lines.join("\n");
}
/* c246：金額未計算の行から、その場で単価を入れる（QR廃棄・トリミング廃棄） */
function c246PriceButton(r){
  const args=r.source==="trim"?["c244EditTrimWastePrice",[String(r.source_id),r.item_name||r.item||"",r.weight??"",r.lot_no||""]]:["v1162EditQrWastePrice",[String(r.source_id),r.item_name||r.item||"",r.weight??null]];
  return `<button type="button" class="btn blue" style="margin-top:4px;padding:6px 10px" ${seikaEventAttrs("click",args[0],args[1])}>単価を入れる</button>`;
}
function c236Card(g){
  const done=!!g.submitted_at,key=`${g.date}|${g.item}`;
  const rows=(g.rows||[]).map(r=>`<div style="padding:6px 0;border-top:1px solid #e2e8f0">
    <div><b>${esc(c236RowQty(r))}</b>　${r.yen!=null?esc(yen(r.yen)):'<span style="color:#b91c1c;font-weight:800">金額未計算</span>'}</div>
    ${r.yen==null&&r.source_id&&typeof canWastePriceInput==="function"&&canWastePriceInput()?c246PriceButton({...r,item_name:r.item_name||g.item}):""}
    <div class="small">${r.received_date?`入荷 ${esc(md(r.received_date))}・`:""}${esc(r.supplier||"")}${r.origin?`（${esc(r.origin)}）`:""}</div>
    <div class="small">ロット：${esc(r.lot_no||"")}${r.reason?`・理由：${esc(r.reason)}`:""}${r.memo?`・${esc(r.memo)}`:""}</div></div>`).join("");
  const unp=g.unpriced>0?`<div class="small" style="color:#b91c1c;font-weight:800;margin-top:4px">金額未計算が ${g.unpriced}件あります。下の「単価を入れる」か、仕入れ価格表にその週の価格を入れてください。</div>`:"";
  const btns=g.over?`<div class="row" style="gap:8px;margin-top:10px;flex-wrap:wrap">
    <button type="button" class="btn btn2" style="flex:1" ${seikaEventAttrs("click","c236Copy",[key])}>LINE用の文面をコピー</button>
    ${c236CanMark()?(done?`<button type="button" class="btn btn2" style="flex:1" ${seikaEventAttrs("click","c236Mark",[key,false])}>提出済みを取り消す</button>`
      :`<button type="button" class="btn blue" style="flex:1" ${seikaEventAttrs("click","c236Mark",[key,true])}>提出済みにする</button>`):""}</div>`:"";
  return `<div class="card ${g.over&&!done?"warn":""}" data-c236="${esc(key)}">
    <div class="itemHead"><div><b style="font-size:18px">${esc(md(g.date))} ${esc(g.item)}</b><div class="small">${esc(c236StaffText(g))}</div></div>
    <div style="text-align:right"><b style="font-size:18px">${esc(yen(g.total_yen))}</b><div class="small">${g.over?(done?`提出済み（${esc(g.submitted_by||"")}）`:"報告書が必要"):"3万円以下（金額未計算あり）"}</div></div></div>
    ${unp}${rows}${btns}</div>`;
}
async function c236Page(msg=""){
  if(!c236CanSee()){alert("廃棄報告書は、管理者・仕入れ担当・営業・事務が見られます");return home()}
  setScreen("c236Page",[msg]);
  pageShell("廃棄報告書","読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
  await c236Load(true);if(currentScreen!=="c236Page")return;
  if(C236.err)return pageShell("廃棄報告書","",`<div class="err">読み込めませんでした。${esc(C236.err)}<br>（SQL 101 が入っていないかもしれません）</div>`);
  const gs=c236Groups(),admin=c236Role()==="admin";
  const need=gs.filter(g=>c236Need(g)&&c236Mine(g)),unp=admin?gs.filter(g=>g.unpriced>0):[],done=gs.filter(g=>g.over&&g.submitted_at&&c236Mine(g));
  const sec=(t,list,empty)=>`<h3 style="margin:16px 4px 6px">${t}（${list.length}件）</h3>${list.length?list.map(c236Card).join(""):`<div class="card"><div class="small">${empty}</div></div>`}`;
  pageShell("廃棄報告書",`同じ品目・同じ日の廃棄の合計が3万円を超えたら、仕入れ担当者が報告書を出します（${md(C236_FROM)}から）`,`${typeof okHtml==="function"?okHtml(msg):""}
    ${sec(admin?"報告書がまだ（全員分）":"報告書がまだ（自分の担当）",need,"ありません")}
    ${admin?`${sec("金額未計算の廃棄",unp,"ありません")}${unp.length?`<button type="button" class="btn blue" style="width:100%" ${seikaEventAttrs("click","c236OpenWasteList",[])}>廃棄一覧を開く（単価を入れる）</button>`:""}`:""}
    ${sec("提出済み",done,"まだありません")}`);
}
function c236Find(key){const [d,...it]=String(key).split("|");const item=it.join("|");return c236Groups().find(g=>g.date===d&&g.item===item)}
async function c236Copy(key){
  const g=c236Find(key);if(!g)return;
  const text=c236LineText(g);
  try{await navigator.clipboard.writeText(text);alert("LINE用の文面をコピーしました。LINEに貼り付けて送ってください。")}
  catch(_){window.prompt("この文面をコピーしてください",text)}
}
async function c236Mark(key,on){
  const g=c236Find(key);if(!g)return;
  if(on&&!confirm(`${md(g.date)} ${g.item} の廃棄報告書を「提出済み」にしますか？`))return;
  try{const ans=await callRpc("set_waste_report_v1200c236",{p_date:g.date,p_item:g.item,p_submitted:!!on});if(!ans||ans.ok===false)throw new Error(ans?.message||"保存できませんでした")}
  catch(e){return alert(`保存できませんでした。\n${e&&e.message||e}`)}
  return c236Page(on?`${md(g.date)} ${g.item}：提出済みにしました`:`${md(g.date)} ${g.item}：提出済みを取り消しました`);
}
function c236OpenWasteList(){if(typeof wasteListPage==="function")return wasteListPage();alert("廃棄一覧を開けませんでした")}

/* ② ホーム */
let c236HomeGen=0;
async function c236HomeRow(){
  if(currentScreen!=="home"||!["admin","buyer"].includes(c236Role()))return;
  const gen=++c236HomeGen;
  if(C236.data)c236HomeRowDraw();  /* c243：前に読んだ分をすぐ出す */
  await c236Load();
  if(gen!==c236HomeGen||currentScreen!=="home"||C236.err)return;
  c236HomeRowDraw();
}
function c236HomeRowDraw(){
  document.getElementById("c236HomeRow")?.remove();document.getElementById("c236HomeUnp")?.remove();
  const gs=c236Groups(),need=gs.filter(g=>c236Need(g)&&c236Mine(g)),unp=c236Role()==="admin"?gs.filter(g=>g.unpriced>0):[];
  let html="";
  if(need.length)html+=`<div id="c236HomeRow" class="v1143TaskRow" style="background:#fef2f2;border-radius:8px;padding:6px"><div class="small"><b>廃棄報告書が必要</b>：${need.length}件（${need.slice(0,3).map(g=>`${md(g.date)} ${esc(g.item)}`).join("・")}${need.length>3?" ほか":""}）</div><button type="button" class="btn red" ${seikaEventAttrs("click","c236Page",[""])}>開く</button></div>`;
  if(unp.length)html+=`<div id="c236HomeUnp" class="v1143TaskRow"><div class="small"><b>金額未計算の廃棄</b>：${unp.length}件（3万円を超えるか分かりません）</div><button type="button" class="btn btn2" ${seikaEventAttrs("click","c236Page",[""])}>開く</button></div>`;
  if(!html)return;
  const rows=document.getElementById("v1143TodayTaskRows");
  if(rows){document.getElementById("v1143TodayTaskEmpty")?.remove();rows.insertAdjacentHTML("afterbegin",html)}
  else document.querySelector(".homePrimary")?.insertAdjacentHTML("beforebegin",`<section class="card">${html}</section>`);
}
const c236HomeBase=seikaLayerCurrent("home");
seikaLayer("home","50-c236-waste-report:c236HomeBase",function(...a){const r=c236HomeBase.apply(this,a);c236HomeRow();return r});

/* ① 廃棄を登録したとき（QR廃棄の金額が決まったあと／日報を保存したあと） */
async function c236AfterWaste(dateKey){
  await new Promise(r=>setTimeout(r,300));
  await c236Load(true);if(C236.err)return;
  const hit=c236Groups().filter(g=>g.date===dateKey&&c236Need(g)&&!C236.alerted.has(`${g.date}|${g.item}`));
  if(!hit.length)return;
  hit.forEach(g=>C236.alerted.add(`${g.date}|${g.item}`));
  alert(`廃棄報告書が必要です\n\n${hit.map(g=>`${md(g.date)} ${g.item}：合計 ${yen(g.total_yen)}（3万円超え）\n${c236StaffText(g)}`).join("\n\n")}\n\n仕入れ担当者に記入をお願いしてください（ホームの「廃棄報告書」から文面をコピーできます）。`);
}
const c236RpcBase=seikaRpcCurrent();
seikaRpcLayer("c236-廃棄報告書",async function(name,args){
  const ans=await c236RpcBase.apply(this,arguments);
  try{
    if(ans&&ans.ok!==false){
      if(name==="finalize_qr_waste_price_v1118")setTimeout(()=>c236AfterWaste(todayKey()),0);
      else if(name==="create_trimming_job"||name==="replace_trimming_job_v1203"){const d=String(args?.p_work_date||ans?.job?.work_date||todayKey()).slice(0,10);setTimeout(()=>c236AfterWaste(d),0)}
    }
  }catch(_){}
  return ans;
});

/* じゃがいも類の仕入れ担当者は決めない（品種によって違うため、平田さんが都度判断） */
(function c236NoPotatoBuyer(){
  const isPotato=k=>/さつま|薩摩/.test(k)?false:(/じゃが|ジャガ|馬鈴薯/.test(k)||(typeof qrIsPotatoVarietyName==="function"&&qrIsPotatoVarietyName(k)));
  for(const m of [typeof QR_PURCHASE_STAFF_BY_ITEM_DEFAULT==="object"?QR_PURCHASE_STAFF_BY_ITEM_DEFAULT:null,typeof ITEM_BUYER_MASTER==="object"?ITEM_BUYER_MASTER:null]){
    if(!m)continue;for(const k of Object.keys(m))if(isPotato(k))delete m[k];
  }
})();

Object.assign(window,{c236Page,c236Copy,c236Mark,c236OpenWasteList,c236Load,c236LineText,c236AfterWaste,c236HomeRow});
})();
