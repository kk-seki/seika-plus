/* c232：外国人スタッフが漢字の仕入先・単協名を入れやすくする
   A. 入庫入力の「📷 箱・伝票を読み取る」：写真をAI（seika-ai の label）に読ませて、仕入先・単協名・産地を出す。
      読み取った文字と読み方（ひらがな・ローマ字）、登録済みの近い名前を出し、押すと欄に入る。
      初めての名前は「読み取ったとおりに入れる」。保存のときに今までどおり「マスタに登録しますか？」が出る。写真は保存しない。
   C. 仕入先・単協名の欄で、読み方（ひらがな・カタカナ・ローマ字）でも候補が出る。候補には読み方を小さく出す。
      読み方は qr_party_names_v1280.reading（SQL 099）。空のものは AI（seika-ai の readings）が入れる（1日1回、管理者・青果社員の端末から）。 */
(function(){
const C232_CAN=()=>["admin","worker"].includes(String(db?.role||""));
let C232M={at:0,rows:null,loading:null},c232ReadingsAsked=false;

/* ---------- 読み方 ---------- */
const KANA_ROMA={あ:"a",い:"i",う:"u",え:"e",お:"o",か:"ka",き:"ki",く:"ku",け:"ke",こ:"ko",さ:"sa",し:"shi",す:"su",せ:"se",そ:"so",た:"ta",ち:"chi",つ:"tsu",て:"te",と:"to",な:"na",に:"ni",ぬ:"nu",ね:"ne",の:"no",は:"ha",ひ:"hi",ふ:"fu",へ:"he",ほ:"ho",ま:"ma",み:"mi",む:"mu",め:"me",も:"mo",や:"ya",ゆ:"yu",よ:"yo",ら:"ra",り:"ri",る:"ru",れ:"re",ろ:"ro",わ:"wa",を:"o",ん:"n",が:"ga",ぎ:"gi",ぐ:"gu",げ:"ge",ご:"go",ざ:"za",じ:"ji",ず:"zu",ぜ:"ze",ぞ:"zo",だ:"da",ぢ:"ji",づ:"zu",で:"de",ど:"do",ば:"ba",び:"bi",ぶ:"bu",べ:"be",ぼ:"bo",ぱ:"pa",ぴ:"pi",ぷ:"pu",ぺ:"pe",ぽ:"po",ぁ:"a",ぃ:"i",ぅ:"u",ぇ:"e",ぉ:"o",ゔ:"vu"};
const KANA_YOON={きゃ:"kya",きゅ:"kyu",きょ:"kyo",しゃ:"sha",しゅ:"shu",しょ:"sho",ちゃ:"cha",ちゅ:"chu",ちょ:"cho",にゃ:"nya",にゅ:"nyu",にょ:"nyo",ひゃ:"hya",ひゅ:"hyu",ひょ:"hyo",みゃ:"mya",みゅ:"myu",みょ:"myo",りゃ:"rya",りゅ:"ryu",りょ:"ryo",ぎゃ:"gya",ぎゅ:"gyu",ぎょ:"gyo",じゃ:"ja",じゅ:"ju",じょ:"jo",びゃ:"bya",びゅ:"byu",びょ:"byo",ぴゃ:"pya",ぴゅ:"pyu",ぴょ:"pyo",ふぁ:"fa",ふぃ:"fi",ふぇ:"fe",ふぉ:"fo",てぃ:"ti",でぃ:"di",しぇ:"she",じぇ:"je",ちぇ:"che",うぃ:"wi",うぇ:"we",うぉ:"wo"};
function c232Hira(s){return String(s||"").normalize("NFKC").replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-0x60))}
function c232Roma(kana){
  const s=c232Hira(kana).replace(/じぇいえー/g,"ジェイエー").replace(/[\s・]/g," ");let out="";
  if(s.includes("ジェイエー"))return c232Roma(s.replace(/ジェイエー/g,"")).replace(/^/,"ja ").trim();
  for(let i=0;i<s.length;i++){
    const two=s.slice(i,i+2);if(KANA_YOON[two]){out+=KANA_YOON[two];i++;continue}
    const c=s[i];
    if(c==="っ"){const next=KANA_YOON[s.slice(i+1,i+3)]||KANA_ROMA[s[i+1]]||"";out+=next?next[0]:"";continue}
    if(c==="ー"){out+=out.slice(-1);continue}
    out+=KANA_ROMA[c]??(c===" "?" ":"");
  }
  return out.replace(/\s+/g," ").trim();
}
/* 比べるとき：小文字、空白・記号なし、長い音をまとめる（tomita nouen / tomitanoen / tomita nooen を同じに） */
function c232RomaKey(s){return String(s||"").normalize("NFKC").toLowerCase().replace(/[^a-z]/g,"").replace(/ou|oo|oh/g,"o").replace(/uu/g,"u").replace(/ei/g,"e").replace(/ii/g,"i").replace(/aa/g,"a").replace(/([kstnhmrgzdbpf])\1/g,"$1")}
function c232KanaKey(s){return c232Hira(s).replace(/[\sー・]/g,"")}
function c232Kind(q){const t=String(q||"").normalize("NFKC").trim();if(/^[a-zA-Z\s\-]+$/.test(t))return"roma";if(/^[ぁ-ゖァ-ヶー\s]+$/.test(t))return"kana";return"name"}

/* ---------- マスタ（読み方つき） ---------- */
async function c232Master(force=false){
  if(!force&&C232M.rows&&Date.now()-C232M.at<60000)return C232M.rows;
  if(C232M.loading)return C232M.loading;
  C232M.loading=(async()=>{
    try{
      let rows;
      try{rows=await qrSelect("qr_party_names_v1280","select=kind,name,status,reading&status=eq.active&limit=5000")}
      catch(e){rows=await qrSelect("qr_party_names_v1280","select=kind,name,status&status=eq.active&limit=5000")}   // SQL 099 の前
      C232M.rows=(rows||[]).filter(r=>r.status==="active").map(r=>({kind:r.kind,name:String(r.name||""),reading:String(r.reading||"")}));C232M.at=Date.now();
    }catch(e){C232M.rows=C232M.rows||[]}
    finally{C232M.loading=null}
    c232AskReadings();
    return C232M.rows;
  })();
  return C232M.loading;
}
/* 読み方が空のものを AI に入れてもらう（この端末で1日1回まで） */
async function c232AskReadings(){
  if(c232ReadingsAsked||!C232_CAN()||!C232M.rows)return;
  c232ReadingsAsked=true;
  const missing=C232M.rows.filter(r=>!r.reading).length;if(!missing)return;
  const key=STORE+"_c232_readings_day";
  try{if(localStorage.getItem(key)===todayKey())return;localStorage.setItem(key,todayKey())}catch(e){}
  try{const a=await c165Ai("readings",{});if(a?.filled)C232M.at=0}catch(e){console.warn("[読み方] 入れられませんでした",e)}
}
function c232Match(rows,kind,q){
  const k=c232Kind(q),nq=qrNormalizeName(q),out=[];
  for(const r of rows){
    if(r.kind!==kind)continue;
    let hit=false,byReading=false;
    if(nq&&qrNormalizeName(r.name).includes(nq))hit=true;
    else if(r.reading&&k==="kana"&&c232KanaKey(q)&&c232KanaKey(r.reading).includes(c232KanaKey(q))){hit=true;byReading=true}
    else if(r.reading&&k==="roma"&&c232RomaKey(q).length>=2&&c232RomaKey(c232Roma(r.reading)).includes(c232RomaKey(q))){hit=true;byReading=true}
    if(hit)out.push({...r,byReading});
  }
  return out.sort((a,b)=>(a.byReading?1:0)-(b.byReading?1:0)||a.name.length-b.name.length).slice(0,12);
}
function c232ReadingText(reading){if(!reading)return"";const r=c232Roma(reading);return `${reading}${r?` / ${r}`:""}`}

/* ---------- C：候補（読み方つき・読み方でも探せる） ---------- */
const C232_FIELDS={qrSupplier:"supplier",qrCooperativeName:"cooperative",qrEditCooperativeName:"cooperative",qrEditSupplier:"supplier"};
let c232Timer=null;
function c232BoxFor(input){
  const id="c232Sug_"+input.id;let box=document.getElementById(id);
  if(!box){
    box=document.createElement("div");box.id=id;box.className="c232Sug";
    const old=input.id==="qrCooperativeName"||input.id==="qrEditCooperativeName"?document.getElementById("qrCooperativeSuggestions"):null;
    (old||input).insertAdjacentElement("afterend",box);
  }
  return box;
}
async function c232Suggest(input){
  const kind=C232_FIELDS[input?.id];if(!kind)return;
  c232Css();const q=String(input.value||"").trim(),box=c232BoxFor(input);
  const old=document.getElementById("qrCooperativeSuggestions");
  if(!q){box.innerHTML="";if(old&&kind==="cooperative")old.style.display="";return}
  const rows=await c232Master(),list=c232Match(rows,kind,q);
  if(String(input.value||"").trim()!==q)return;
  if(kind==="cooperative"&&old)old.style.display="none";   // 単協名は、読み方つきのこちらの候補に置きかえる
  box.innerHTML=list.length?list.map(r=>`<button type="button" class="c232SugBtn" data-c232-name="${esc(r.name)}"><b>${esc(r.name)}</b>${r.reading?`<small>${esc(c232ReadingText(r.reading))}</small>`:""}</button>`).join(""):(c232Kind(q)!=="name"?'<span class="small">読み方で見つかりません（読み方がまだ入っていない名前もあります）</span>':"");
  box.querySelectorAll("[data-c232-name]").forEach(b=>b.addEventListener("click",()=>{input.value=b.dataset.c232Name;input.dispatchEvent(new Event("change",{bubbles:true}));box.innerHTML="";if(old)old.innerHTML=""}));
}
document.addEventListener("input",e=>{const t=e.target;if(!t||!C232_FIELDS[t.id]||e.isComposing)return;clearTimeout(c232Timer);c232Timer=setTimeout(()=>c232Suggest(t),180)},true);
document.addEventListener("compositionend",e=>{const t=e.target;if(!t||!C232_FIELDS[t.id])return;clearTimeout(c232Timer);c232Timer=setTimeout(()=>c232Suggest(t),180)},true);

/* ---------- A：写真で読み取る ---------- */
function c232Css(){
  if(document.getElementById("c232Css"))return;const s=document.createElement("style");s.id="c232Css";
  s.textContent=`.c232Sug{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.c232SugBtn{display:flex;flex-direction:column;align-items:flex-start;border:1.5px solid #cbd5e1;background:#fff;border-radius:10px;padding:6px 10px;font-size:15px;text-align:left}
.c232SugBtn small{font-size:12px;color:#64748b;font-weight:600}.c232Read{margin:8px 0 10px;padding:10px;border:2px solid #0284c7;border-radius:12px;background:#f0f9ff}
.c232Row{border-top:1px solid #bae6fd;padding:8px 0}.c232Row:first-of-type{border-top:0}.c232Row .t{font-size:18px;font-weight:900}.c232Row .r{font-size:13px;color:#475569;font-weight:700}
.c232Row .btns{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}.c232Row button{border-radius:999px;padding:7px 12px;font-size:14px;font-weight:800;border:1.5px solid #0284c7;background:#fff;color:#075985}
.c232Row button.main{background:#0284c7;color:#fff}`;document.head.appendChild(s);
}
function c232Inject(tries=0){
  if(!C232_CAN())return;
  const sup=document.getElementById("qrSupplier");
  if(!sup){if(tries<30)setTimeout(()=>c232Inject(tries+1),100);return}
  if(document.getElementById("c232ReadBtn"))return;
  c232Css();
  const sec=sup.closest(".qrFormSection")||sup.parentElement,h=sec.querySelector("h2")||sup;
  h.insertAdjacentHTML("afterend",`<label id="c232ReadBtn" class="btn btn2" style="display:flex;align-items:center;justify-content:center;gap:8px;margin:6px 0;cursor:pointer">📷 箱・伝票の文字を読み取る<input id="c232File" type="file" accept="image/*" capture="environment" style="display:none"></label><div id="c232Read"></div>`);
  document.getElementById("c232File").addEventListener("change",e=>{const f=e.target.files?.[0];e.target.value="";if(f)c232Read(f)});
}
function c232Shrink(file){
  return new Promise((ok,ng)=>{
    const img=new Image(),url=URL.createObjectURL(file);
    img.onload=()=>{try{const max=1600,sc=Math.min(1,max/Math.max(img.width,img.height));const c=document.createElement("canvas");c.width=Math.round(img.width*sc);c.height=Math.round(img.height*sc);c.getContext("2d").drawImage(img,0,0,c.width,c.height);URL.revokeObjectURL(url);
      let q=0.82,data=c.toDataURL("image/jpeg",q);while(data.length>1300000&&q>0.4){q-=0.12;data=c.toDataURL("image/jpeg",q)}ok(data)}catch(e){ng(e)}};
    img.onerror=()=>{URL.revokeObjectURL(url);ng(new Error("写真を開けませんでした"))};img.src=url;
  });
}
const C232_PARTS=[["supplier","仕入先","qrSupplier"],["cooperative","単協名","qrCooperativeName"],["origin","産地","qrOrigin"]];
async function c232Read(file){
  const box=document.getElementById("c232Read");if(!box)return;
  box.innerHTML='<div class="c232Read"><b>読み取っています…</b><div class="small">10秒ほどかかります。</div></div>';
  let res;
  try{const image=await c232Shrink(file);res=await c165Ai("label",{image})}
  catch(e){box.innerHTML=`<div class="err">読み取れませんでした。${esc(String(e?.message||e))}</div>`;return}
  const rows=C232_PARTS.map(([key,label,field])=>{
    const p=res?.[key]||{},text=String(p.text||"").trim(),match=String(p.match||"").trim();
    if(!text&&!match)return `<div class="c232Row"><div class="small">${label}：読み取れませんでした</div></div>`;
    const btns=[];
    if(match)btns.push(`<button type="button" class="main" data-c232-set="${field}" data-c232-val="${esc(match)}">${esc(match)}（登録済み）を入れる</button>`);
    if(text&&text!==match)btns.push(`<button type="button" class="${match?"":"main"}" data-c232-set="${field}" data-c232-val="${esc(text)}">読み取ったとおり「${esc(text)}」を入れる</button>`);
    return `<div class="c232Row"><div class="small">${label}</div><div class="t">${esc(text||match)}</div>${p.reading?`<div class="r">${esc(c232ReadingText(p.reading))}</div>`:""}${match&&match!==text?`<div class="small">登録済みの「${esc(match)}」と同じだと思います</div>`:""}<div class="btns">${btns.join("")}</div></div>`;
  }).join("");
  box.innerHTML=`<div class="c232Read"><b>読み取った結果</b><div class="small">合っているものを押すと欄に入ります。違うときは欄で直してください。初めての名前は、保存のときにマスタに登録できます。</div>${res?.note?`<div class="small" style="color:#b45309">${esc(res.note)}</div>`:""}${rows}<button type="button" class="btn btn2" style="width:100%;margin-top:6px" data-c232-close="1">閉じる</button></div>`;
  box.querySelectorAll("[data-c232-set]").forEach(b=>b.addEventListener("click",()=>{
    const el=document.getElementById(b.dataset.c232Set);if(!el)return;el.value=b.dataset.c232Val;
    el.dispatchEvent(new Event("change",{bubbles:true}));if(el.id==="qrOrigin"&&typeof qrNormalizeOriginField==="function")qrNormalizeOriginField(el);
    b.closest(".c232Row").querySelectorAll("button").forEach(x=>x.disabled=true);b.textContent="✓ 入れました";
  }));
  box.querySelector("[data-c232-close]")?.addEventListener("click",()=>{box.innerHTML=""});
}
const c232CreateBase=seikaLayerCurrent("qrCreatePage");
seikaLayer("qrCreatePage","48-c232-label-read:c232CreateBase",async function(...a){const r=await c232CreateBase.apply(this,a);setTimeout(()=>{c232Inject();c232Css();c232Master()},0);return r});

Object.assign(window,{c232Roma,c232Match,c232Master,c232Read,c232Suggest,c232RomaKey});
})();
