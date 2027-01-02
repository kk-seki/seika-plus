/* c237：データ容量の自動節約
   ・アプリを開いたとき（ホーム）に、1日1回だけ自動の整理を頼む（SQL 102 seika_housekeeping_v1200c237）。
     QR操作の控え（90日より古い分）を消し、1年より前の記録を月ごとの圧縮保管に移す。85%を超えたら動作記録を7日分にする。
     誰が使っていても動くので、人の操作はいらない（1日1回なのはサーバー側でも決めている）。
   ・管理者のホーム：容量が70%を超えたら知らせる。
   ・データ容量の画面（管理者）：今の容量、最後に整理した日、保管した古い記録（月ごとに Excel で出し直せる）、いっぱいになったときの対応。 */
(function(){
const C237_WARN=70;
const C237={cap:null,capAt:0,err:""};
const C237_SRC={qr_lot_movements:"QRロットの動き",qr_scan_logs:"QRの読み取りの記録",trimming_jobs:"日報（トリミング）",hq_lot_movements:"本社ロットの動き",ship_plan:"出荷予定の取り込み",ship_actual:"出荷確定の取り込み"};

function c237Today(){return typeof todayKey==="function"?todayKey():new Date().toISOString().slice(0,10)}
function c237Store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(_){return null}}

/* 1日1回、自動の整理（失敗しても何もしない。次の日にまた頼む） */
async function c237Housekeeping(){
  if(!db||!db.role||c237Store("seika_c237_hk")===c237Today())return;
  c237Store("seika_c237_hk",c237Today());
  try{await callRpc("seika_housekeeping_v1200c237",{p_force:false})}catch(_){}
}
async function c237LoadCap(force=false){
  if(!force&&C237.cap&&Date.now()-C237.capAt<30*60000)return C237.cap;
  try{const a=await callRpc("seika_capacity_v1200c237",{});if(!a||a.ok===false)throw new Error(a?.message||"読み込めませんでした");C237.cap=a;C237.capAt=Date.now();C237.err=""}
  catch(e){C237.err=e&&e.message||String(e)}
  return C237.cap;
}
const mb=b=>`${Math.round((Number(b)||0)/1024/1024)}MB`;

async function c237HomeRow(){
  if(currentScreen!=="home")return;
  setTimeout(()=>c237Housekeeping(),1500);
  if(db.role!=="admin")return;
  if(C237.cap)c237HomeRowDraw(C237.cap);  /* c243：前に読んだ分をすぐ出す */
  const cap=await c237LoadCap();if(!cap||currentScreen!=="home")return;
  c237HomeRowDraw(cap);
}
function c237HomeRowDraw(cap){
  document.getElementById("c237HomeRow")?.remove();
  if(!(Number(cap.percent)>=C237_WARN))return;
  const html=`<div id="c237HomeRow" class="v1143TaskRow" style="background:#fff7ed;border-radius:8px;padding:6px"><div class="small"><b>データ容量 ${esc(String(cap.percent))}%</b>（${esc(mb(cap.bytes))}／上限${esc(mb(cap.limit_bytes))}）。対応を確認してください</div><button type="button" class="btn red" ${seikaEventAttrs("click","c237Page",[""])}>開く</button></div>`;
  const rows=document.getElementById("v1143TodayTaskRows");
  if(rows){document.getElementById("v1143TodayTaskEmpty")?.remove();rows.insertAdjacentHTML("afterbegin",html)}
  else document.querySelector(".homePrimary")?.insertAdjacentHTML("beforebegin",`<section class="card">${html}</section>`);
}
const c237HomeBase=seikaLayerCurrent("home");
seikaLayer("home","51-c237-capacity:c237HomeBase",function(...a){const r=c237HomeBase.apply(this,a);c237HomeRow();return r});

async function c237Page(msg=""){
  if(db.role!=="admin"){alert("データ容量の画面は管理者だけが見られます");return home()}
  setScreen("c237Page",[msg]);
  pageShell("データ容量","読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
  const cap=await c237LoadCap(true);let list=[];
  try{const a=await callRpc("seika_archive_list_v1200c237",{});list=(a&&a.rows)||[]}catch(_){}
  if(currentScreen!=="c237Page")return;
  if(!cap)return pageShell("データ容量","",`<div class="err">読み込めませんでした。${esc(C237.err)}<br>（SQL 102 が入っていないかもしれません）</div>`);
  const pct=Number(cap.percent)||0,color=pct>=85?"#b91c1c":pct>=70?"#c2410c":"#15803d";
  const last=cap.last_housekeeping_at?new Date(cap.last_housekeeping_at).toLocaleString("ja-JP",{month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"}):"まだ";
  const res=cap.last_result&&typeof cap.last_result==="object"?Object.entries(cap.last_result).filter(([k])=>!["実行した人","保管する境目","容量（%）"].includes(k)).map(([k,v])=>`${esc(k)} ${esc(String(v))}${typeof v==="number"?"件":""}`).join("・"):"";
  const arch=list.length?list.map(r=>`<div class="itemHead" style="padding:6px 0;border-top:1px solid #e2e8f0"><div><b>${esc(String(r.month).slice(0,7))}</b> ${esc(C237_SRC[r.source]||r.source)}<div class="small">${esc(String(r.count))}件</div></div>
    <div style="display:flex;gap:6px"><button type="button" class="btn btn2" style="width:auto;margin:0" ${seikaEventAttrs("click","c237Excel",[r.source,String(r.month)])}>Excelで出す</button><button type="button" class="btn red" style="width:auto;margin:0" ${seikaEventAttrs("click","c254Delete",[r.source,String(r.month)])}>消す</button></div></div>`).join(""):'<div class="small">まだありません（古い記録ができると、ここに月ごとに入ります）</div>';
  pageShell("データ容量","データベースの上限に届かないよう、毎日自動で整理しています",`${typeof okHtml==="function"?okHtml(msg):""}
  <div class="card"><div class="small">今の容量</div><div style="font-size:30px;font-weight:900;color:${color}">${esc(String(pct))}%</div>
    <div class="small">${esc(mb(cap.bytes))}／上限 ${esc(mb(cap.limit_bytes))}（Supabase 無料プラン）</div>
    <div class="small" style="margin-top:6px">最後に自動で整理した日時：${esc(last)}${res?`<br>${res}`:""}</div></div>
  <div class="card"><b>自動でしていること（毎日1回・人の操作はいりません）</b>
    <ul class="small" style="margin:6px 0 0 18px;padding:0">
    <li>QR操作の控え（同じ操作を2回送らないための控え）は、90日より古い分を消す</li>
    <li>古い記録を、月ごとにまとめて圧縮保管に移す（下の一覧から Excel で出せます）<br>・QRロットの動き・QRの読み取り・日報・本社ロットの動き：1年より前<br>・積込表（出荷予定）・産地報告（確定）の取り込み：6か月より前</li>
    <li>圧縮保管は3年で消す（消す前に Excel で出してください）</li>
    <li>動作記録（利用状況）は、通信3日・固まった時間14日・ほか30日で消す</li>
    <li>アプリ全体の控えは、毎日の分7日・毎週の分4週・毎月の分12か月で消す</li>
    <li>容量が70%を超えたら：動作記録を7日分・毎日の控えを3日分にし、圧縮保管の一番古い月を消す</li>
    <li>容量が85%を超えたら：動作記録を2日分・QR操作の控えを30日分・毎週の控えを2週分にする</li>
    <li>在庫・ロット・日報・廃棄などの今の記録は消しません</li></ul></div>
  <div class="card"><b>保管した古い記録</b>${arch}</div>
  <div class="card ${pct>=70?"warn":""}"><b>容量が70%を超えたときの対応</b>
    <ol class="small" style="margin:6px 0 0 18px;padding:0">
    <li>まず、この画面の「最後に自動で整理した日時」が今日か昨日になっているか見てください。古いままなら、システムの担当者に連絡してください。</li>
    <li>整理が動いているのに増え続けるときは、Supabase の有料プラン（Pro・月25ドル。上限 8GB）にすると、当分は届きません。<br>Supabase にログイン → プロジェクト「SEIKA＋」→ Settings → Billing → Upgrade to Pro。</li>
    <li>有料プランにしたあとは、この画面の上限の表示（500MB）は気にしなくて大丈夫です。</li></ol></div>`);
}
/* c254：管理者が圧縮保管を月ごとに手で消す（SQL 110） */
async function c254Delete(source,month){
  const name=`${String(month).slice(0,7)} ${C237_SRC[source]||source}`;
  if(!confirm(`${name} の保管した記録を消します。\n消すと元に戻せません。先に「Excelで出す」で出しておいてください。\n消してよろしいですか？`))return;
  try{const a=await callRpc("seika_archive_delete_v1200c254",{p_source:source,p_month:month});if(!a?.ok)throw new Error(a?.message||"消せませんでした")}
  catch(e){return alert(`消せませんでした。\n${e&&e.message||e}\n（SQL 110 が入っていないかもしれません）`)}
  return c237Page(`${name} を消しました`);
}
async function c237Excel(source,month){
  try{
    if(typeof ensureXlsxReady==="function")await ensureXlsxReady();
    if(typeof XLSX==="undefined")throw new Error("Excel機能を読み込めませんでした");
    const a=await callRpc("seika_archive_get_v1200c237",{p_source:source,p_month:month});
    const rows=(a&&a.rows)||[];if(!rows.length)return alert("記録がありません");
    const flat=r=>{const o={};for(const[k,v]of Object.entries(r||{}))o[k]=v!==null&&typeof v==="object"?JSON.stringify(v):v;return o};
    const wb=XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(rows.map(flat)),"記録");
    const sub=rows.flatMap(r=>[...(r.lots||[]).map(x=>({親:r.id,種類:"使ったロット",...flat(x)})),...(r.outputs||[]).map(x=>({親:r.id,種類:"入替品",...flat(x)})),...(r.lines||[]).map(x=>({親:r.id,種類:"明細",...flat(x)}))]);
    if(sub.length)XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(sub),"明細");
    XLSX.writeFile(wb,`SEIKA保管_${C237_SRC[source]||source}_${String(month).slice(0,7)}.xlsx`);
  }catch(e){alert(`Excelを作れませんでした。\n${e&&e.message||e}`)}
}

Object.assign(window,{c254Delete,c237Page,c237Excel,c237Housekeeping,c237LoadCap,c237HomeRow});
})();
