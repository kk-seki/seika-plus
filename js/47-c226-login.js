/* c226：ログイン画面を新しくする
   ・キャッチコピー「入荷から出荷まで、一本の線で。」＋「現場の毎日を、ひとつに。」＋ 仕入れ●──●加工──●出荷 の線
   ・下に並んでいた 入庫・在庫・廃棄・出庫・QR のボタンはなくした
   ・desknet's のように「所属」を選んでから「氏名」を選ぶ（所属：石岡センター／仕入れ・営業／本社工場／事務／その他）
   ・「この端末に名前を保存する」にチェックがあれば、ログインできた人の所属と名前を次から最初に入れておく
   名前の選択欄（#loginUser）は今までどおり使う（言語の切り替えなどはこれを見ている）。中身を選んだ所属の人だけにする。 */
(function(){
const C226_LAST=()=>STORE+"_c226_last_user",C226_SAVE=()=>STORE+"_c226_save_user";
const C226_DEPTS=[
  {key:"isioka",label:"石岡センター",test:g=>g==="管理者"||g==="青果社員"},
  {key:"buy",label:"仕入れ・営業",test:g=>/仕入れ|営業/.test(g)},
  {key:"hq",label:"本社工場",test:g=>/本社/.test(g)},
  {key:"office",label:"事務",test:g=>/事務|総務/.test(g)},
  {key:"other",label:"その他（閲覧のみ）",test:()=>true}
];
let C226={dept:"",save:null};
const C226_CSS=`.opsLoginHero .c226Sub{margin-top:10px;font-size:18px;font-weight:800;color:#cbd5e1;letter-spacing:.06em}
.c226Flow{margin:22px auto 0;width:78%;max-width:340px}.c226Row{display:flex;align-items:center}
.c226Row i{width:14px;height:14px;border-radius:50%;background:#4ade80;box-shadow:0 0 12px #4ade80aa;flex:0 0 auto}
.c226Row b{flex:1;height:2px;background:linear-gradient(90deg,#4ade80,#38bdf8)}
.c226Lbl{display:flex;justify-content:space-between;margin-top:8px;font-size:13px;font-weight:800;color:#a7f3d0;letter-spacing:.1em}
.c226Lbl span{width:60px;text-align:center}.c226Lbl span:first-child{margin-left:-23px}.c226Lbl span:last-child{margin-right:-23px}
.c226Save{display:flex;align-items:center;justify-content:center;gap:8px;margin:2px 0 14px;font-size:14px;font-weight:800;color:#334155;cursor:pointer}
.c226Save input{width:20px;height:20px;accent-color:#0f766e}`;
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
function c226Users(){try{return v188LoginUsers()}catch(e){return[]}}
function c226DeptOf(id){return c226Groups(c226Users()).find(d=>d.users.some(u=>u[0]===id))?.key||""}
function c226Sel(){return document.getElementById("loginUser")}
function c226SaveOn(){if(C226.save===null){try{C226.save=localStorage.getItem(C226_SAVE())!=="0"}catch(e){C226.save=true}}return C226.save}
/* 氏名の選択欄の中身を、選んだ所属の人だけにする */
function c226FillUsers(keep){
  const sel=c226Sel();if(!sel)return;
  const g=c226Groups(c226Users()).find(d=>d.key===C226.dept);
  sel.innerHTML=`<option value="" disabled selected>${g?"名前を選ぶ":"先に所属を選ぶ"}</option>`+(g?g.users.map(([id,name])=>`<option value="${esc(id)}">${esc(name)}</option>`).join(""):"");
  sel.disabled=!g;
  sel.value=keep&&g&&g.users.some(u=>u[0]===keep)?keep:"";
}
function c226DeptChanged(){
  C226.dept=document.getElementById("c226Dept")?.value||"";
  c226FillUsers("");
  c226Sel()?.dispatchEvent(new Event("change",{bubbles:true}));   // 前の人の言語の表示を戻す
  setTimeout(()=>c226Sel()?.focus(),0);
}
function c226SaveChanged(){C226.save=!!document.getElementById("c226SaveChk")?.checked;try{localStorage.setItem(C226_SAVE(),C226.save?"1":"0")}catch(e){}}
function c226AfterLogin(uid){
  try{if(c226SaveOn())localStorage.setItem(C226_LAST(),String(uid||""));else localStorage.removeItem(C226_LAST())}catch(e){}
}
function c226Start(){
  c226Css();
  const sel=c226Sel();if(!sel)return;
  const field=sel.closest(".opsField");
  let last="";if(c226SaveOn()){try{last=localStorage.getItem(C226_LAST())||""}catch(e){}}
  if(!C226.dept&&last)C226.dept=c226DeptOf(last);
  const groups=c226Groups(c226Users());
  if(field&&!document.getElementById("c226Dept")){
    field.insertAdjacentHTML("beforebegin",`<div class="opsField"><span class="opsFieldIcon">🏢</span><select id="c226Dept" class="input" ${seikaEventAttrs("change","c226DeptChanged",[])}><option value="" disabled${C226.dept?"":" selected"}>所属を選ぶ</option>${groups.map(d=>`<option value="${esc(d.key)}"${d.key===C226.dept?" selected":""}>${esc(d.label)}</option>`).join("")}</select></div>`);
    document.getElementById("loginPass")?.closest(".opsField")?.insertAdjacentHTML("afterend",`<label class="c226Save"><input id="c226SaveChk" type="checkbox"${c226SaveOn()?" checked":""} ${seikaEventAttrs("change","c226SaveChanged",[])}>この端末に名前を保存する</label>`);
  }
  c226FillUsers(last);
  /* 前の人がフレンキさん・ヒェップさんなら、言語の切り替えを出す */
  if(last&&sel.value===last){let lang=false;try{lang=!!V200_USER_LANGS[last]}catch(e){}if(lang)sel.dispatchEvent(new Event("change",{bubbles:true}))}
}
Object.assign(window,{c226HeroHtml,c226Start,c226DeptChanged,c226SaveChanged,c226AfterLogin});
})();
