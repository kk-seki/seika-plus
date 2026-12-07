(()=>{
'use strict';
const X=window.__h2;
const {r2,sel2,h2CanBoss,h2Masters,h2Materials,h2Works,h2Err,h2Val,num2,btnAttr,h2UsedKg}=X;
const key=ids=>[...ids].sort().join(',');
let standards=[],masters=[];
function c117StandardBadge(w,mats){
 const used=h2UsedKg(mats),rate=!used.unknown&&used.kg>0&&w.yield_kg!=null?Number(w.yield_kg)/used.kg*100:null;
 const standard=w.standard_rate==null?null:Number(w.standard_rate),tolerance=Number(w.tolerance_points??5);
 const known=standard!=null&&Number.isFinite(standard),outside=known&&rate!=null&&Math.abs(rate-standard)>tolerance+1e-9;
 const color=!known||rate==null?'#64748b':outside?'#b91c1c':'#15803d';
 const label=!known?'標準未設定':rate==null?'歩留まり未計算':outside?'標準範囲外':'標準範囲内';
 return `<div class="c117StandardBadge" style="padding:10px;border:2px solid ${color};border-radius:10px;margin-top:8px;color:${color}"><b>歩留まり ${rate==null?'—':`${Math.round(rate*10)/10}%`} ／ ${label}</b>${known?`<div class="small">標準 ${standard}% ／ 許容差 ±${tolerance}ポイント（${Math.max(0,standard-tolerance)}〜${Math.min(100,standard+tolerance)}%）</div>`:''}</div>`;
}
function standardForm(ids,title){
 const saved=standards.find(s=>key(s.master_ids)===key(ids));
 return `<div class="card c117StandardForm" data-masters="${esc(JSON.stringify(ids))}"><b>${esc(title)}</b><div class="row" style="margin-top:8px"><div><label class="label">標準歩留まり率（%・空欄は未設定）</label><input class="input c117StandardRate" inputmode="decimal" value="${saved?.standard_rate==null?'':esc(String(saved.standard_rate))}"></div><div><label class="label">許容差（ポイント）</label><input class="input c117StandardTolerance" inputmode="decimal" value="${esc(String(saved?.tolerance_points??5))}"></div></div><button class="btn btn2" style="width:100%;margin-top:8px" ${btnAttr('c117StandardSave',[ids])}>標準歩留まりを保存</button></div>`;
}
async function c117StandardSave(ids){
 if(!h2CanBoss()||X.H2.busy)return;
 const host=[...document.querySelectorAll('.c117StandardForm')].find(el=>key(JSON.parse(el.dataset.masters))===key(ids));if(!host)return;
 const raw=host.querySelector('.c117StandardRate').value.trim(),rate=raw?num2(raw):null,tolerance=num2(host.querySelector('.c117StandardTolerance').value);
 if(rate!=null&&(!Number.isFinite(rate)||rate<0||rate>100)||!Number.isFinite(tolerance)||tolerance<0||tolerance>100)return alert('標準歩留まり率と許容差は0〜100の数字で入れてください');
 X.H2.busy=true;
 try{const result=await r2('hq_prep_standard_save_v1199c117',{p_master_ids:ids,p_standard_rate:rate,p_tolerance_points:tolerance});if(!result?.ok)throw new Error(result?.message||'標準歩留まりを保存できませんでした');alert('標準歩留まりを保存しました。次に日報を保存すると、この標準が記録されます。')}
 catch(e){alert(h2Err(e))}finally{X.H2.busy=false}
}
const masterBase=hqPrepMasterPage;
hqPrepMasterPage=async function(...args){
 const result=await masterBase.apply(this,args);if(!h2CanBoss()||currentScreen!=='hqPrepMasterPage')return result;
 const host=document.querySelector('main.wrap');if(!host)return result;
 const panel=document.createElement('section');panel.id='c117Standards';host.append(panel);
 try{
  [masters,standards]=await Promise.all([h2Masters(true),sel2('hq_prep_standards_v1199c117','select=*')]);
  if(currentScreen!=='hqPrepMasterPage'||!panel.isConnected)return result;
  const pair=masters.filter(m=>m.active&&m.item_name==='キャベツ'&&['1/4芯','1/4葉'].includes(String(m.name).replace(/[\s　]/g,'')));
  panel.innerHTML=`<div class="card"><b>標準歩留まりの設定</b><div class="small">本社社員・管理者が仕掛品ごとに設定します。範囲内は緑、範囲外は赤、未設定は灰色です。範囲外でも内容を確認して確定できます。標準は日報の保存時に記録し、設定変更だけで過去の日報の基準は変えません。</div></div>${masters.filter(m=>m.active).map(m=>standardForm([m.id],`${m.item_name} → ${m.name}`)).join('')}${pair.length===2?standardForm(pair.map(m=>m.id),'キャベツ → 1/4芯＋1/4葉（合計出来高の標準）'):''}`;
 }catch(e){panel.innerHTML=`<div class="err">標準歩留まりを読み込めません：${esc(h2Err(e))}</div>`}
 return result;
};
window.hqPrepMasterPage=hqPrepMasterPage;
const confirmBase=hqPrepConfirmPage;
hqPrepConfirmPage=async function(id,...args){
 try{const probe=(await h2Works(`select=id,c120_flow&id=eq.${id}&limit=1`))[0];if(probe?.c120_flow===true)return typeof window.c117ReportPage==='function'?window.c117ReportPage(id):undefined}catch(e){return typeof window.c117ReportPage==='function'?window.c117ReportPage(id):undefined}
 const result=await confirmBase.call(this,id,...args);if(currentScreen!=='hqPrepConfirmPage'||!h2CanBoss())return result;
 const [works,mats]=await Promise.all([h2Works(`select=*&id=eq.${id}`),h2Materials([id])]);
 if(!works[0]||currentScreen!=='hqPrepConfirmPage')return result;
 const work=works[0],host=document.querySelector('main.wrap');if(!host)return result;
 host.insertAdjacentHTML('afterbegin',`${c117StandardBadge(work,mats)}<button class="btn btn2" style="width:100%;margin-top:8px" ${btnAttr('c117ReportPage',[id])}>日報全体を確認・編集する</button>`);

 const waste=document.getElementById('h2CfW');
 const update=()=>{
  const changed=mats.map(m=>({...m,qty:document.querySelector(`.h2CfQty[data-id="${CSS.escape(m.id)}"]`)?.value.trim()?num2(document.querySelector(`.h2CfQty[data-id="${CSS.escape(m.id)}"]`).value):NaN}));
  const inputs=[...document.querySelectorAll('.h2OutputQty')],yieldKg=inputs.length?inputs.reduce((n,el)=>n+num2(el.value),0):num2(h2Val('h2CfY'));
  const used=h2UsedKg(changed),difference=used.kg-yieldKg;
  if(waste&&(!waste.dataset.manual))waste.value=!used.unknown&&Number.isFinite(difference)&&difference>=0?String(Math.round(difference*1000000)/1000000):'';
  const badge=host.querySelector('.c117StandardBadge');if(badge)badge.outerHTML=c117StandardBadge({...work,yield_kg:yieldKg},changed);
  const state=used.kg-yieldKg-num2(waste?.value),diff=host.querySelector('#h2CfDiff');if(diff)diff.innerHTML=Number.isFinite(state)?`<span class="${state<-.0005||state>used.kg*.05?'h2Red':''}">計量差 ${X.kg2(state)}kg（使用原料−出来高−廃棄）${state>used.kg*.05?'　数字を確認してください':''}</span>`:'計量差 —';
 };
 host.querySelectorAll('.h2CfQty,.h2OutputQty,#h2CfY').forEach(el=>el.addEventListener('input',update));waste?.addEventListener('input',e=>{e.currentTarget.dataset.manual='1';update()});update();
 return result;
};
window.hqPrepConfirmPage=hqPrepConfirmPage;
Object.assign(window,{c117StandardBadge,c117StandardSave});
const shared={title:'下処理日報を確認して社員へ送る',where:'下処理の作業終了後 → 日報を入力・編集',steps:['作業終了後に、作業日・開始／終了時刻・場所・原料・仕掛品・出来高・作業者を確認します。時刻は日本時間です。','仕掛品は、選んだ原料と同じ品目から複数選べます。マスタにない仕掛品は名前を入力できます。手入力した仕掛品は今回の作業だけに使われ、使用期限は2日です。','出来高kgを入れると、使用原料kg・出来高・歩留まり率が表示されます。ケースの原料は、使った箱の数（開けた箱も1箱。前に開けた残りの箱は数えない）を入れ、「使った原料の重さ（合計kg）」に量った重さを入れます（必須）。在庫は箱の数で引き、歩留まり・廃棄は量った重さで計算します。','廃棄を量る品目は「廃棄の重さ（kg）」に量った重さを入れます（必須）。量らない品目（キャベツ・白菜・紫キャベツなど）は入力はなく、使った原料−出来高で自動計算します（推定）。出来高と廃棄の合計が使った原料より多いときは保存できません。','入っていないところ・直すところがあると、「内容を確認する」の下に赤い枠で全部まとめて出ます（何か所あるか、どこか）。「ここを直す」を押すと、その場所へ移ります。','確認画面で時刻、全作業者、原料ロットとkg、出来高、廃棄、歩留まり、差し戻し理由を確認します。「戻って編集する」なら入力内容は残ります。','まず「下書きを保存する」を押し、内容が正しければ「この内容で社員の確認待ちにする」を押します。下処理班はサインを書いてから送ります（名前を選ぶ必要はありません）。社員は入力者サインを確認し、確認または理由付きで差し戻します。'],check:'下処理班は社員の確認前と差し戻し後に編集できます。差し戻し後は同じ確認手順で再送します。在庫は社員の確定時にだけ反映されます。',caution:'清掃時間は日報の対象外です。休憩・中断と後から入力した休憩は日報で確認・保存します。確定後の訂正と差し戻しは本社社員・管理者が行います。'};
const standardGuide={title:'標準歩留まりを設定して日報を確認する',where:'下処理マスタ → 標準歩留まりの設定／下処理の確認',steps:['仕掛品ごとに標準歩留まり率と許容差を設定します。許容差の初期値は±5ポイントです。','キャベツ1/4芯＋1/4葉は、合計出来高の専用標準を設定します。','日報の歩留まりは、出来高÷合計使用原料kg×100です。範囲内は緑、範囲外は赤、未設定は灰色で説明も表示されます。','原料の詳細・入力内容・標準からの差を確認して確定します。標準範囲外でも自動で確定を禁止しません。'],check:'標準は日報の保存時に記録され、設定変更だけで過去の日報の基準は変わりません。',caution:'設定は本社社員・管理者だけが変更できます。この確認で使うのは歩留まり率で、歩留まり原価ではありません。'};
const c124Guide={title:'下処理の休憩・時刻・削除',where:'下処理の作業画面',steps:['休憩中に遅れて休む人は「休憩に入る人を追加」を押し、人と時刻を選んで保存します。','再開は、再開待ちの人を選びます。人ごとに休憩に入った時刻が表示されます。','「抜ける」は時刻を確認して保存します。確定前は「時間を直す」で入った時刻と抜けた時刻を直せます。休憩の時間は休憩の操作から直します。','確定前の下処理は「この記録を完全に削除する」から2回確認して消せます。下処理班は確定後は削除できません。'],check:'時刻が別の作業と重なると保存できません。表示された理由を確認して時刻を直してください。',caution:'削除した記録は元に戻せません。確定後の時刻は日報（社員の訂正）から直してください。'};
const c223Break={title:'休憩から戻ったとき（再開の押し忘れ）',where:'作業の画面のいちばん上（休憩中だけ）',steps:['休憩中は、作業の画面のいちばん上に「休憩から再開する」が出ます。','休憩から戻ったら押して、戻る人を選び、「作業を始めた時刻」を確かめてから再開します。','押し忘れたときは、本当に作業を始めた時刻に直してから再開してください。','休憩に入ってから60分たつと、一覧と作業の画面に赤い知らせが出ます。']};
const c223Pallet={title:'基（パレット）ごとに使った量を直す',where:'作業の画面 → 作業中の原料・使用数 →「量を直す」',steps:['基の重さは、入荷の合計を基の数で割った平均です。前の日の半端から使ったときや、重さが違うときは直してください。','記録した基の「量を直す」を押し、その基で使った量を入れて「この量にする」を押します。','前の日の半端から使ったときは、計量した残りの重さを入れます。','作業終了のあとは、日報で直します。']};
const c217Undo={title:'作業終了をまちがえて押したとき',where:'日報の画面のいちばん上／作業の画面の「日報・確認」',steps:['まだ作業が終わっていないのに「作業終了」を押してしまったときは、「作業終了を取り消して作業に戻る」を押します。','日報を保存する前だけ押せます。保存したあとは、日報の時刻を直してください。','取り消すと「作業中」に戻ります。作業終了のときに作業していた人は作業中に戻ります。途中で抜けた人はそのままです。','戻す人が、いまほかの作業に入っているときは止まります。名前が出るので、先にそちらを抜けてください。']};
const c217Watch={title:'下処理の見守り（管理者）',where:'下処理のホーム → 下処理の見守り（管理者）',steps:['作業中・日報待ちの下処理ごとに、いま作業している人、休憩・中断中の人、最後の操作（時刻と押した人）が出ます。','下処理のタブレットがいま開いている画面（ホーム・作業の画面・日報の入力など）が出ます。アプリの記録（1分ごと）から出しているので、少し遅れることがあります。','10分以上 記録がないときは、画面が閉じているかスリープ中かもしれません。','画面は1分ごとに自動で更新されます。']};
for(const role of ['admin','hq_worker','hq_prep']){
 const guide=V195_ROLE_GUIDES[role];if(!guide?.sections)continue;
 guide.sections=guide.sections.map(section=>section?.title==='パレットごとに原料を記録する（パートさん）'?{...section,steps:['作業中は「原料のQRを読む」を押し、使うパレット（大型容器は1基）の貼り紙を読みます。','残りがあるパレットが先に選ばれます。違うときは「別のパレットにする」を押します。','「全部使った」または「半端が残った」を選び、半端なら残りの数を入れて「これで記録する」を押します。','間違いは一覧の「取り消す」を押してから、もう一度記録します。手で数を直す必要があるときだけ「数を手で直す」を開きます。']}:section);
 if(!guide.sections.some(s=>s.title===shared.title))guide.sections.push({...shared});
 if(!guide.sections.some(s=>s.title===c124Guide.title))guide.sections.push({...c124Guide});
 if(!guide.sections.some(s=>s.title===c217Undo.title))guide.sections.push({...c217Undo});
 if(!guide.sections.some(s=>s.title===c223Break.title))guide.sections.push({...c223Break});
 if(!guide.sections.some(s=>s.title===c223Pallet.title))guide.sections.push({...c223Pallet});
 if(role==='admin'&&!guide.sections.some(s=>s.title===c217Watch.title))guide.sections.push({...c217Watch});
 if(role!=='hq_prep'&&!guide.sections.some(s=>s.title===standardGuide.title))guide.sections.push({...standardGuide});
 guide.sections=guide.sections.map(section=>{
  if(section.title==='下処理を終える（パートさん）')return {...section,steps:['使用数を保存し、終了時刻を確認して「作業終了して日報へ」を押します。','日報で原料ごとの使った箱の数（開けた箱も1箱）、使った原料の重さ（合計kg・必須）、出来高を入れます。廃棄を量る品目は、量った廃棄の重さを入れます。量らない品目は自動で計算します。','「内容を確認する」から下書きを保存し、「この内容で社員の確認待ちにする」を押します。清掃時間は日報に記録しません。','社員の確定前と差し戻し後は、下処理班でも作業日・原料・出来高・作業者・時刻・休憩を編集できます。'],check:'送ると、作業は「確認待ち」になります。',caution:'確定は本社社員がします。確定後の訂正は本社社員・管理者だけです。'};
  if(section.title==='下処理を確認して確定する（本社社員）')return {...section,steps:['下処理の確認待ちの作業を開き、日報の時刻・原料・出来高・廃棄・歩留まり率を確認します。廃棄を量った品目は「不明ロス」（使用原料−出来高−廃棄）も出ます（下処理班の画面には出ません）。','不備は日報を編集して保存するか、理由を入れて下処理班へ差し戻します。','提出された内容が正しければ「確認済みにする」を押します。下書きのままの日報は、内容確認の画面で「このまま確認済みにする」を押すと、保存・確認待ち・確認済みをまとめて行えます。','確定後も本社社員・管理者は理由を入れて時刻と内容を訂正できます。差し戻し後は下処理班が訂正して再提出します。']};
  return section;
 });
}
})();
