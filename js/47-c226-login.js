/* c226：ログイン画面を新しくする
   ・キャッチコピー「入荷から出荷まで、一本の線で。」＋「現場の毎日を、ひとつに。」＋ 仕入れ●──●加工──●出荷 の線
   ・下に並んでいた 入庫・在庫・廃棄・出庫・QR のボタンはなくした
   ・この端末で前にログインできた人の名前を最初から選んでおく（パスワードを入れるだけ）
   ・名前は所属ごとに折りたたむ（石岡センター／仕入れ・営業／本社工場／事務／その他）。開いて自分を押す
   名前の選択欄（#loginUser）は今までどおり裏に置いて使う（言語の切り替えなどはこれを見ている）。 */
(function(){
const C226_LAST=()=>STORE+"_c226_last_user";
const C226_DEPTS=[
  {key:"isioka",label:"石岡センター",test:g=>g==="管理者"||g==="青果社員"},
  {key:"buy",label:"仕入れ・営業",test:g=>/仕入れ|営業/.test(g)},
  {key:"hq",label:"本社工場",test:g=>/本社/.test(g)},
  {key:"office",label:"事務",test:g=>/事務|総務/.test(g)},
  {key:"other",label:"その他（閲覧のみ）",test:()=>true}
];
const C226_CSS=`.c226Select{display:none!important}
.opsLoginHero .c226Sub{margin-top:10px;font-size:18px;font-weight:800;color:#cbd5e1;letter-spacing:.06em}
.c226Flow{margin:22px auto 0;width:78%;max-width:340px}.c226Row{display:flex;align-items:center}
.c226Row i{width:14px;height:14px;border-radius:50%;background:#4ade80;box-shadow:0 0 12px #4ade80aa;flex:0 0 auto}
.c226Row b{flex:1;height:2px;background:linear-gradient(90deg,#4ade80,#38bdf8)}
.c226Lbl{display:flex;justify-content:space-between;margin-top:8px;font-size:13px;font-weight:800;color:#a7f3d0;letter-spacing:.1em}
.c226Lbl span{width:60px;text-align:center}.c226Lbl span:first-child{margin-left:-23px}.c226Lbl span:last-child{margin-right:-23px}
.c226Chosen{flex:1;display:flex;align-items:center;gap:8px;min-height:44px}
.c226Chosen .c226Name{flex:1;font-size:19px;font-weight:900;color:#0f172a;text-align:center}
.c226Chosen .c226Empty{flex:1;font-size:17px;font-weight:800;color:#64748b;text-align:center}
.c226Chosen button{flex:0 0 auto;border:1.5px solid #94a3b8;background:#fff;border-radius:999px;padding:6px 12px;font-size:13px;font-weight:800;color:#334155}
.c226Picker{margin:6px 0 12px}.c226Picker details{border:1.5px solid #cbd5e1;border-radius:12px;background:#fff;margin-top:6px;overflow:hidden}
.c226Picker summary{padding:11px 14px;font-weight:900;font-size:16px;color:#0f172a;cursor:pointer;list-style:none;display:flex;justify-content:space-between}
.c226Picker summary::-webkit-details-marker{display:none}.c226Picker summary:after{content:"＋";color:#0f766e}.c226Picker details[open] summary:after{content:"－"}
.c226Picker summary small{font-weight:700;color:#64748b;margin-left:6px}
.c226Names{display:grid;grid-template-columns:1fr 1fr;gap:6px;padding:0 10px 10px}
.c226Names button{border:1.5px solid #e2e8f0;background:#f8fafc;border-radius:10px;padding:10px 6px;font-size:15px;font-weight:800;color:#0f172a}
.c226Names button.on{border-color:#0f766e;background:#ecfdf5}`;
function c226Css(){if(document.getElementById("c226Css"))return;const s=document.createElement("style");s.id="c226Css";s.textContent=C226_CSS;document.head.appendChild(s)}
function c226HeroHtml(){
  return `<h1>入荷から出荷まで、<br>一本の線で。</h1><div class="c226Sub">現場の毎日を、ひとつに。</div>
  <div class="c226Flow" aria-hidden="true"><div class="c226Row"><i></i><b></b><i></i><b></b><i></i></div><div class="c226Lbl"><span>仕入れ</span><span>加工</span><span>出荷</span></div></div>`;
}
function c226Groups(users){
  const out=C226_DEPTS.map(d=>({...d,users:[]}));
  for(const [id,name,group] of users||[]){const g=String(group||"");(out.find(d=>d.test(g))||out[out.length-1]).users.push([id,name])}
  return out.filter(d=>d.users.length);
}
function c226UserHtml(){return `<div id="c226Chosen" class="c226Chosen"></div>`}
function c226PickerHtml(users){
  return `<div id="c226Picker" class="c226Picker" style="display:none">${c226Groups(users).map(d=>`<details data-c226-dept="${esc(d.key)}"><summary><span>${esc(d.label)}<small>${d.users.length}人</small></span></summary><div class="c226Names">${d.users.map(([id,name])=>`<button type="button" data-c226-id="${esc(id)}" ${seikaEventAttrs("click","c226Pick",[id])}>${esc(name)}</button>`).join("")}</div></details>`).join("")}</div>`;
}
function c226Sel(){return document.getElementById("loginUser")}
function c226NameOf(id){const o=[...(c226Sel()?.options||[])].find(x=>x.value===id);return o?o.textContent:""}
function c226Paint(open){
  const sel=c226Sel(),box=document.getElementById("c226Chosen"),pick=document.getElementById("c226Picker");if(!sel||!box||!pick)return;
  const id=sel.value||"",name=id?c226NameOf(id):"";
  box.innerHTML=name?`<span class="c226Name">${esc(name)}</span><button type="button" ${seikaEventAttrs("click","c226Change",[])}>名前を変える</button>`:`<span class="c226Empty">下から自分の名前を選んでください</span>`;
  const show=open===true||!name;pick.style.display=show?"":"none";
  pick.querySelectorAll("[data-c226-id]").forEach(b=>b.classList.toggle("on",b.dataset.c226Id===id));
  if(show&&id){const d=pick.querySelector(`[data-c226-id="${CSS.escape(id)}"]`)?.closest("details");if(d)d.open=true}
}
function c226Change(){c226Paint(true);document.getElementById("c226Picker")?.scrollIntoView({behavior:"smooth",block:"nearest"})}
function c226Pick(id){
  const sel=c226Sel();if(!sel)return;sel.value=id;
  sel.dispatchEvent(new Event("change",{bubbles:true}));   // 言語の切り替えなどが画面を描き直すことがある
  setTimeout(()=>{const s=c226Sel();if(s&&s.value!==id)s.value=id;c226Paint(false);document.getElementById("loginPass")?.focus()},0);
}
function c226Start(){
  c226Css();
  const sel=c226Sel();if(!sel)return;
  let last="";try{last=localStorage.getItem(C226_LAST())||""}catch(e){}
  if(!sel.value&&last&&[...sel.options].some(o=>o.value===last)){sel.value=last;let lang=false;try{lang=!!V200_USER_LANGS[last]}catch(e){}if(lang)sel.dispatchEvent(new Event("change",{bubbles:true}))}
  setTimeout(()=>c226Paint(false),0);
}
Object.assign(window,{c226HeroHtml,c226UserHtml,c226PickerHtml,c226Start,c226Pick,c226Change,c226Paint});
})();
