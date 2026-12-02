/* ===== v1.199-c188 原料共有MTGの資料を市場動向・産地状況メモに取り込む =====
   毎週水曜の原料共有MTGの資料（週間予想原料価格のExcel）の、いちばん右の週の「価格」と「原料共有MTG 内容」を品目ごとに保存し、
   メモの画面に出す。担当者が手で書いたメモはそのまま（その上に出す）。取り込めるのは管理者・仕入れ担当者。 */
let c188Notes=null,c188Pending=null;
const C188_ALIAS={"国産人参":"人参","グリーンカール":"グリーンリーフ","リーフ":"グリーンリーフ","リーフレタス":"グリーンリーフ","サニー":"サニーレタス","ロメイン":"ロメインレタス","なす":"茄子","ナス":"茄子","チンゲン菜":"青梗菜","さつまいも":"さつま芋","玉ねぎ":"玉葱"};
function c188CanImport(){return db.role==="admin"||db.role==="buyer"}
function c188Norm(s){return String(s||"").normalize("NFKC").replace(/[\s　]+/g,"")}
function c188Key(name,spec=""){let n=c188Norm(name);if(n==="大根"){const sp=c188Norm(spec);if(/葉付/.test(sp))n="葉付き大根";else if(/切/.test(sp))n="カット大根"}
 n=C188_ALIAS[n]||n;try{if(typeof c184CanonicalItem==="function")n=c184CanonicalItem(n)}catch(_){}return c188Norm(n).toLowerCase()}
function c188Cell(v){if(v==null)return"";if(v instanceof Date)return`${v.getMonth()+1}/${v.getDate()}`;const s=String(v).trim();return s==="#VALUE!"||s==="#N/A"?"":s}
/* 週の見出し「11/30～12/6」から、その週の水曜（MTGの日）を出す。年は今日にいちばん近い年 */
function c188MtgDate(week,today=new Date()){const m=String(week||"").normalize("NFKC").match(/(\d{1,2})\/(\d{1,2})/);if(!m)return null
 ;let best=null;for(const y of[today.getFullYear()-1,today.getFullYear(),today.getFullYear()+1]){const d=new Date(y,Number(m[1])-1,Number(m[2]));if(!best||Math.abs(d-today)<Math.abs(best-today))best=d}
 best.setDate(best.getDate()+((3-best.getDay()+7)%7));return`${best.getFullYear()}-${String(best.getMonth()+1).padStart(2,"0")}-${String(best.getDate()).padStart(2,"0")}`}
/* Excelの表（行の配列）から、いちばん右の週を読む */
function c188ParseRows(rows,today=new Date()){
 const hi=rows.findIndex(r=>Array.isArray(r)&&r.some(v=>c188Cell(v)==="担当者")&&r.some(v=>c188Cell(v)==="商品名"));if(hi<0)throw new Error("「担当者」「商品名」の見出しが見つかりません");
 const h=rows[hi].map(c188Cell),nameCol=h.indexOf("商品名"),buyerCol=h.indexOf("担当者"),specCol=h.indexOf("規格");
 let topicCol=-1;for(let c=h.length-1;c>nameCol;c--){if(/MTG|トピック|ミーティング/.test(h[c])){topicCol=c;break}}if(topicCol<0)throw new Error("「原料共有MTG 内容」の列が見つかりません");
 const priceCol=topicCol-1,week=h[priceCol]||"",mtgDate=c188MtgDate(week,today);if(!mtgDate)throw new Error(`週の見出し（例：11/30～12/6）が読めません：${week||"空欄"}`);
 /* c189：今週の価格が空欄の品目は、左の週の列（近い12週）からいちばん新しい価格を探して「（週）」をつけて出す */
 const weekCols=[];for(let c=nameCol+1;c<priceCol;c++){if(/\d{1,2}\/\d{1,2}\s*[～~〜-]\s*\d{1,2}\/\d{1,2}/.test(h[c].normalize("NFKC")))weekCols.push(c)}weekCols.reverse();weekCols.splice(12)
 ;const blank=v=>!v||/^[-－ー―]+$/.test(v);const prevPrice=r=>{for(const c of weekCols){const v=c188Cell(r[c]);if(!blank(v))return`${v}（${h[c]}）`}return""}
 ;const out=[];let buyer="",cur=null;
 for(let i=hi+1;i<rows.length;i++){const r=rows[i]||[];const b=c188Cell(r[buyerCol]),rawName=r[nameCol],name=rawName instanceof Date?"":c188Cell(rawName),spec=c188Cell(r[specCol]),price=c188Cell(r[priceCol]),topic=c188Cell(r[topicCol]);
  if(b)buyer=b;if(rawName instanceof Date||/^次回/.test(topic))continue
  ;if(name){cur={buyer,name,spec,price:blank(price)?prevPrice(r):price,topic,key:c188Key(name,spec)};out.push(cur);continue}
  /* c190：続きの行の規格が別の品目になるとき（大根の「切り」→カット大根）は、同じ内容で別の品目として出し、価格はその行の価格 */
  ;if(cur&&spec&&c188Key(cur.name,spec)!==cur.key&&c188Key(cur.name,spec)!==c188Key(cur.name)){const e={buyer:cur.buyer,name:cur.name,spec,price:blank(price)?prevPrice(r):price,topic:cur.topic,key:c188Key(cur.name,spec),parent:cur};out.push(e);(cur.children||(cur.children=[])).push(e);continue}
  ;if(cur&&(price||topic)){if(price)cur.price=cur.price?`${cur.price}／${spec?spec+" ":""}${price}`:price;if(topic){cur.topic=cur.topic?`${cur.topic}\n${topic}`:topic;for(const c of cur.children||[])c.topic=cur.topic}}}
 return{week,mtgDate,rows:out.map(({parent,children,...x})=>x)}}
async function c188LoadNotes(force=false){if(c188Notes&&!force)return c188Notes;try{const r=await callRpc("list_market_mtg_v1199c188",{p_weeks:8});c188Notes=Array.isArray(r)?r:[]}catch(_){c188Notes=c188Notes||[]}return c188Notes}
function c188Latest(notes){const d=(notes||[])[0]?.mtg_date;return d?(notes||[]).filter(n=>n.mtg_date===d):[]}
function c188Md(d){const m=String(d||"").match(/^\d{4}-(\d{2})-(\d{2})/);return m?`${Number(m[1])}/${Number(m[2])}`:String(d||"")}
function c188Text(s){return esc(String(s||"")).replace(/\n/g,"<br>")}
function c188ForName(notes,name){const k=c188Key(name);return(notes||[]).filter(n=>c188Key(n.src_name,n.spec)===k)}
function c188Line(n){return`<div class="notice" style="margin-top:8px;font-size:15px;line-height:1.6"><b>原料共有MTG ${esc(c188Md(n.mtg_date))}</b>（${esc(n.week_label)}）${n.price?`　価格：<b>${esc(n.price)}</b>`:""}${n.topic?`<div style="margin-top:4px">${c188Text(n.topic)}</div>`:'<div class="small" style="margin-top:4px">今週のMTGの内容はありません。</div>'}</div>`}
function c188TopCard(notes){const latest=c188Latest(notes),imp=c188CanImport()?`<button class="btn green" style="margin-top:8px" ${seikaEventAttrs("click","c188ImportPage",[])}>原料共有MTGの資料を取り込む</button>`:""
 ;if(!latest.length)return`<section class="card" id="c188Top"><h2 style="margin:0 0 4px">原料共有MTG</h2><div class="small">まだ取り込まれていません。毎週の原料共有MTGの資料（デスクネッツの回覧・文書管理のExcel）を取り込むと、品目ごとの価格とMTGの内容がここと各品目に出ます。</div>${imp}</section>`
 ;const f=latest[0];return`<section class="card" id="c188Top"><div class="itemHead"><div><h2 style="margin:0 0 4px">原料共有MTG ${esc(c188Md(f.mtg_date))}（${esc(f.week_label)}）</h2><div class="small">${esc(f.file_name||"")}　取り込み：${esc(f.imported_by_name||"")} ${f.imported_at?dt(f.imported_at):""}</div></div><span class="badge normal">${latest.length}品目</span></div>
 <details style="margin-top:8px"><summary style="font-size:16px;cursor:pointer">全品目の価格と内容を見る</summary><table class="table" style="margin-top:8px"><tr><th>担当</th><th>品目</th><th>価格</th><th>MTGの内容</th></tr>${latest.map(n=>`<tr><td>${esc(n.buyer)}</td><td>${esc(n.src_name)}${n.spec?`<div class="small">${esc(n.spec)}</div>`:""}</td><td>${esc(n.price)}</td><td style="text-align:left">${c188Text(n.topic)}</td></tr>`).join("")}</table></details>${imp}</section>`}
/* メモの一覧：上に原料共有MTGのカード、各品目のカードにその品目のMTGの内容 */
(function(){if(typeof marketMemoPage!=="function")return;const base=marketMemoPage
 ;marketMemoPage=async function(...a){const r=await base.apply(this,a);if(currentScreen!=="marketMemoPage")return r
  const notes=await c188LoadNotes();if(currentScreen!=="marketMemoPage")return r;const main=document.getElementById("app")||document.querySelector("main");if(!main||document.getElementById("c188Top"))return r
  ;const first=main.querySelector("section.card,div.card");const latest=c188Latest(notes);if(first)first.insertAdjacentHTML("beforebegin",c188TopCard(notes));else main.insertAdjacentHTML("beforeend",c188TopCard(notes))
  /* c190：原料共有MTGを取り込んだあとは、週間価格の表に入っている品目だけを表の順に出す（メモのカードがある品目はそのカードに内容を足す） */
  ;const cards=[...main.querySelectorAll("section.card")].filter(c=>c.id!=="c188Top"&&c.querySelector("h2"));const used=new Set();const anchor=document.getElementById("c188Top")
  ;let prev=anchor;for(const n of latest){const k=c188Key(n.src_name,n.spec);let card=cards.find(c=>!used.has(c)&&c188Key(c.querySelector("h2").textContent)===k)
   ;if(card){used.add(card);const h=card.querySelector("h2");(card.querySelector(".memo")||h).insertAdjacentHTML("beforebegin",c188Line(n))}
   else{const t=document.createElement("div");t.innerHTML=`<section class="card c189Card"><div class="itemHead"><div><h2 style="margin:0 0 4px">${esc(n.src_name)}${n.spec?`<span class="small">（${esc(n.spec)}）</span>`:""}</h2><div class="small">仕入れ担当者：${esc(n.buyer||"-")}</div></div><span class="badge unset">MTGのみ</span></div>${c188Line(n)}</section>`;card=t.firstElementChild}
   ;prev.insertAdjacentElement("afterend",card);prev=card}
  ;if(latest.length)for(const c of cards)if(!used.has(c))c.remove()
  return r};window.marketMemoPage=marketMemoPage})();
/* メモの全文：その品目の原料共有MTG（直近8回）を下に出す */
(function(){if(typeof marketMemoFullPage!=="function")return;const base=marketMemoFullPage
 ;marketMemoFullPage=function(key){const r=base.apply(this,arguments);(async()=>{const notes=await c188LoadNotes();if(currentScreen!=="marketMemoFullPage")return;const h=document.querySelector("#app h2,main h2");if(!h||document.getElementById("c188Hist"))return
  ;const list=c188ForName(notes,h.textContent);if(!list.length)return;const card=h.closest(".card")
  ;const html=`<section class="card" id="c188Hist"><h2 style="margin:0 0 6px">原料共有MTGの記録（直近${list.length}回）</h2>${list.map(n=>`<div style="border-top:1px solid #e2e8f0;padding:8px 0"><b>${esc(c188Md(n.mtg_date))}</b>（${esc(n.week_label)}）${n.price?`　価格：<b>${esc(n.price)}</b>`:""}${n.topic?`<div style="margin-top:4px;font-size:16px;line-height:1.6">${c188Text(n.topic)}</div>`:'<div class="small">内容なし</div>'}</div>`).join("")}</section>`
  ;card?card.insertAdjacentHTML("afterend",html):null})();return r};window.marketMemoFullPage=marketMemoFullPage})();
/* 取り込みの画面 */
function c188ImportPage(){if(!c188CanImport()){alert("取り込めるのは管理者・仕入れ担当者です");return}setScreen("c188ImportPage");c188Pending=null
 ;pageShell("原料共有MTGの資料を取り込む","市場動向・産地状況メモ",`<div class="card"><div class="notice">デスクネッツの回覧・文書管理にある原料共有MTGの資料（週間予想原料価格のExcel）を選んでください。いちばん右の週の「価格」と「原料共有MTG 内容」を読みます。</div><input id="c188File" type="file" accept=".xlsx,.xlsm,.xls" class="input" style="margin-top:10px" ${seikaEventAttrs("change","c188PickFile",[])}><div id="c188Preview" style="margin-top:12px"></div><button class="btn secondary" style="margin-top:10px" ${seikaEventAttrs("click","marketMemoPage",[])}>メモに戻る</button></div>`)}
async function c188PickFile(){const f=document.getElementById("c188File")?.files?.[0],box=document.getElementById("c188Preview");if(!f||!box)return;box.innerHTML='<div class="small">読み込み中…</div>'
 ;try{if(typeof seikaLoadVendors==="function")await seikaLoadVendors();const wb=XLSX.read(await f.arrayBuffer(),{type:"array",cellDates:true})
  ;let parsed=null,err=null;for(const sn of wb.SheetNames){try{parsed=c188ParseRows(XLSX.utils.sheet_to_json(wb.Sheets[sn],{header:1,raw:true,defval:null}));break}catch(e){err=e}}if(!parsed)throw err||new Error("読める表がありません")
  ;c188Pending={...parsed,file:f.name};const notes=await c188LoadNotes();const again=(notes||[]).some(n=>n.mtg_date===parsed.mtgDate)
  ;box.innerHTML=`<div class="notice"><b>${esc(c188Md(parsed.mtgDate))}の原料共有MTG（${esc(parsed.week)}）・${parsed.rows.length}品目</b>${again?'<div class="warn" style="margin-top:6px">この日の分はもう取り込んであります。登録すると入れ替わります。</div>':""}</div><table class="table" style="margin-top:8px"><tr><th>担当</th><th>品目</th><th>価格</th><th>MTGの内容</th></tr>${parsed.rows.map(x=>`<tr><td>${esc(x.buyer)}</td><td>${esc(x.name)}${x.spec?`<div class="small">${esc(x.spec)}</div>`:""}</td><td>${esc(x.price)}</td><td style="text-align:left">${c188Text(x.topic)}</td></tr>`).join("")}</table><button class="btn green" style="width:100%;margin-top:10px" ${seikaEventAttrs("click","c188Save",[])}>この内容で登録する</button>`}
 catch(e){c188Pending=null;box.innerHTML=`<div class="warn">読めませんでした：${esc(e?.message||e)}</div>`}}
async function c188Save(){const p=c188Pending;if(!p||!p.rows.length){alert("先にExcelを選んでください");return}
 try{const r=await callRpc("replace_market_mtg_v1199c188",{p_mtg_date:p.mtgDate,p_week:p.week,p_file:p.file,p_rows:p.rows.map(x=>({buyer:x.buyer,name:x.name,spec:x.spec,price:x.price,topic:x.topic}))})
  ;if(!r?.ok)throw new Error(r?.message||"登録できませんでした");alert(`${c188Md(p.mtgDate)}の原料共有MTGを${r.count}品目登録しました`);c188Pending=null;await c188LoadNotes(true);marketMemoPage()}
 catch(e){alert("登録できませんでした："+(e?.message||e))}}
Object.assign(window,{c188ImportPage,c188PickFile,c188Save,c188ParseRows,c188Key,c188MtgDate});
/* 操作ガイド：市場動向・産地状況メモに、原料共有MTGの取り込みを足す */
(function(){if(typeof V195_ROLE_GUIDES==="undefined")return;for(const r of Object.keys(V195_ROLE_GUIDES)){const s=(V195_ROLE_GUIDES[r]?.sections||[]).find(x=>x&&x.title==="市場動向・産地状況メモを共有する");if(!s||s.c188)continue;s.c188=true;s.steps=[...(s.steps||[])]
 ;if(r==="admin"||r==="buyer")s.steps.push("毎週の原料共有MTGの資料（デスクネッツの回覧・文書管理にある週間予想原料価格のExcel）は、メモの画面の「原料共有MTGの資料を取り込む」で選ぶと、いちばん右の週の価格とMTGの内容が品目ごとに入ります。内容を確かめて「この内容で登録する」を押します（同じ週をもう一度取り込むと入れ替わります）。")
 ;s.steps.push("メモの画面のいちばん上に、最新の原料共有MTG（全品目の価格と内容）が出ます。各品目のカードにもその品目のMTGの内容が出て、全文の画面では直近8回分の記録が見られます。手で書いたメモはそのまま残ります。")}})();
(function(){if(typeof V195_ROLE_GUIDES==="undefined")return;const g=V195_ROLE_GUIDES.admin;if(g&&Array.isArray(g.sections)&&!g.sections.some(s=>s&&s.title==="原料共有MTGの資料を市場動向メモに取り込む")){
 const i=g.sections.findIndex(s=>s&&s.title==="仕入れ価格を登録する");const sec={title:"原料共有MTGの資料を市場動向メモに取り込む",where:"ホーム → 産地状況・市場動向メモ → 原料共有MTGの資料を取り込む",
  steps:["デスクネッツの回覧・文書管理から、その週の原料共有MTGの資料（週間予想原料価格のExcel）を端末に保存します。","市場動向メモの画面で「原料共有MTGの資料を取り込む」を押し、Excelを選びます。","いちばん右の週の価格と「原料共有MTG 内容」が品目ごとに出るので、確かめて「この内容で登録する」を押します。","メモの画面の上に最新の原料共有MTGが、各品目のカードにその品目の内容が出ます。全文の画面では直近8回分の記録が見られます。"],
  check:"MTGの日（週の水曜）と週（例：11/30～12/6）が合っているか確かめます。",caution:"同じ週をもう一度取り込むと、その週の分は入れ替わります。手で書いたメモは消えません。取り込めるのは管理者・仕入れ担当者です。"};
 if(i<0)g.sections.push(sec);else g.sections.splice(i+1,0,sec)}
 const s=(V195_ROLE_GUIDES.sales?.sections||[]).find(x=>x&&x.title==="市場・産地情報と候補を確認する");if(s&&!s.c188){s.c188=true;s.steps=[...(s.steps||[]),"市場動向メモの画面のいちばん上に、最新の原料共有MTG（品目ごとの価格と内容）が出ます。"]}})();
