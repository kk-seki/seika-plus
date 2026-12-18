/* c234：貼り紙の「印刷するページ」を選べるようにする
   プリンターが途中で詰まったとき、最初から全部出し直さなくてよいように、出したいページだけ選んで印刷する。
   ・本社移動用／本社入荷の貼り紙（js/04-honsha.js の hqSheetCheck・hqSheetPrint から使う）
   ・QR入庫の貼り紙PDF（js/02-core.js の qrPrintLot から使う。PDFを作ったあとに選んで作り直す）
   最初は全部選ばれている（今までどおり）。番号を押すと外れる／入る。「〇枚目から後ろ」も選べる。
   ページの中身（何基目・パレット何枚目・QR）は変わらない。 */
(function(){
const C234={};   // key -> {n, sel:Set(1始まり)}

function c234State(key,n){
  let s=C234[key];
  if(!s||s.n!==n){s={n,sel:new Set(Array.from({length:n},(_,i)=>i+1))};C234[key]=s}
  return s;
}
function c234Reset(key){delete C234[key]}
function c234Picked(key,n){const s=c234State(key,n);return [...s.sel].filter(i=>i>=1&&i<=n).sort((a,b)=>a-b)}
function c234Filter(key,pages){
  if(!Array.isArray(pages)||pages.length<=1)return pages;
  const p=c234Picked(key,pages.length);return pages.filter((_,i)=>p.includes(i+1));
}
function c234Ranges(list){
  const out=[];let a=null,b=null;
  for(const i of list){if(a===null){a=b=i}else if(i===b+1){b=i}else{out.push(a===b?`${a}`:`${a}〜${b}`);a=b=i}}
  if(a!==null)out.push(a===b?`${a}`:`${a}〜${b}`);
  return out.join("・");
}
function c234Summary(key,n){
  const p=c234Picked(key,n);
  if(!p.length)return '<span style="color:#b91c1c;font-weight:800">印刷するページを選んでください</span>';
  if(p.length===n)return `全部（${n}枚）を印刷します`;
  return `<b style="color:#1d4ed8">${c234Ranges(p)}枚目だけ（${p.length}枚）を印刷します</b>`;
}
function c234Html(key,n){
  if(!(n>1))return "";
  const s=c234State(key,n),btn=(i)=>{const on=s.sel.has(i);
    return `<button type="button" class="c234Pg${on?" on":""}" aria-pressed="${on}" ${seikaEventAttrs("click","c234Toggle",[key,i])}>${i}</button>`};
  return `<div class="c234Box" data-c234-key="${esc(key)}"><div class="c234Head">印刷するページ<span class="small">（押すと外せます・もう一度押すと戻ります）</span></div>
  <div class="c234Pages">${Array.from({length:n},(_,i)=>btn(i+1)).join("")}</div>
  <div class="c234Tools"><button type="button" class="btn btn2" ${seikaEventAttrs("click","c234All",[key])}>全部</button>
  <input class="input c234From" inputmode="numeric" placeholder="例：4" aria-label="何枚目から"><button type="button" class="btn btn2" ${seikaEventAttrs("click","c234From",[key])}>枚目から後ろ</button></div>
  <div class="c234Sum small">${c234Summary(key,n)}</div></div>`;
}
const C234_HOOKS={};   // key -> 選び直したあとに呼ぶ関数
function c234Changed(key){
  const f=C234_HOOKS[key]||(String(key).startsWith("qr:")?C234_HOOKS["qr:*"]:null);
  if(typeof f==="function")f(key);
}
function c234Toggle(key,i){const s=C234[key];if(!s)return;i=Number(i);if(s.sel.has(i))s.sel.delete(i);else s.sel.add(i);c234Changed(key)}
function c234All(key){const s=C234[key];if(!s)return;s.sel=new Set(Array.from({length:s.n},(_,i)=>i+1));c234Changed(key)}
function c234From(key){
  const s=C234[key];if(!s)return;
  const box=document.querySelector(`.c234Box[data-c234-key="${CSS.escape(String(key))}"]`);
  const v=Math.floor(Number(String(box?.querySelector(".c234From")?.value||"").normalize("NFKC")));
  if(!(v>=1&&v<=s.n))return alert(`1〜${s.n} の数を入れてください`);
  s.sel=new Set(Array.from({length:s.n-v+1},(_,i)=>v+i));c234Changed(key);
}

/* ---------- 見た目 ---------- */
(function css(){
  if(document.getElementById("c234Css"))return;
  const st=document.createElement("style");st.id="c234Css";
  st.textContent=`.c234Box{margin-top:12px;padding:10px;border:2px solid #cbd5e1;border-radius:12px;background:#f8fafc}
.c234Head{font-weight:800;font-size:16px}.c234Head .small{font-weight:400;margin-left:6px}
.c234Pages{display:flex;flex-wrap:wrap;gap:8px;margin-top:8px}
.c234Pg{min-width:52px;height:52px;font-size:20px;font-weight:800;border-radius:10px;border:2px solid #94a3b8;background:#fff;color:#94a3b8;text-decoration:line-through}
.c234Pg.on{background:#1d4ed8;border-color:#1d4ed8;color:#fff;text-decoration:none}
.c234Tools{display:flex;gap:8px;align-items:center;margin-top:10px;flex-wrap:wrap}.c234Tools .btn{width:auto;margin:0}.c234Tools .c234From{width:90px;margin:0}
.c234Sum{margin-top:8px;font-size:15px}`;
  document.head.appendChild(st);
})();

/* ---------- QR入庫の貼り紙PDF：作ったあとに、選んだページだけで作り直す ---------- */
function c234AfterQrPdf(qrKey,n,picked){
  /* PDFを作ったあとのパネル（閉じるボタンの上）。パネルがないときは画面上のお知らせの下 */
  const key="qr:"+qrKey,dialog=document.querySelector("#v1111QrPdfOverlay .v1111QrPdfDialog"),host=dialog||document.getElementById("qrPdfStatus");
  if(!host||!(n>1))return;
  const s=c234State(key,n);
  if(Array.isArray(picked)&&picked.length)s.sel=new Set(picked);
  let box=host.querySelector("#c234QrBox");
  if(!box){box=document.createElement("div");box.id="c234QrBox";
    const close=dialog?dialog.querySelector("[data-seika-click-action=v1111CloseQrPdfPanel]"):null;
    if(close)close.parentNode.insertBefore(box,close);else host.appendChild(box)}
  box.innerHTML=`<div class="notice" style="margin-top:10px;text-align:left"><b>プリンターが途中で詰まったとき</b>
  <div class="small">出したいページだけ選んで、PDFを作り直せます。</div>${c234Html(key,n)}
  <button type="button" class="btn blue" style="width:100%;margin-top:10px" ${seikaEventAttrs("click","c234QrRemake",[qrKey])}>選んだページでPDFを作る</button></div>`;
}
C234_HOOKS.hq=()=>{if(typeof window.hqSheetCheck==="function")window.hqSheetCheck()};
C234_HOOKS["qr:*"]=(key)=>{const s=C234[key];if(s)c234AfterQrPdf(String(key).slice(3),s.n,null)};
async function c234QrRemake(qrKey){
  const s=C234["qr:"+qrKey];if(!s)return;
  const p=c234Picked("qr:"+qrKey,s.n);if(!p.length)return alert("印刷するページを選んでください");
  return window.qrPrintLot(qrKey,{pages:p});
}

Object.assign(window,{c234State,c234Reset,c234Picked,c234Filter,c234Html,c234Summary,c234Toggle,c234All,c234From,c234AfterQrPdf,c234QrRemake,C234_HOOKS});
})();
