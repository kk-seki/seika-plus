/* ===== v1.199-c217 日報：その日の「現場作業」の出庫を上に出す。品目を押すとロットが入り、使用原料は「出来高＋廃棄」を出庫した量の割合で自動で分ける =====
   ・作業日に「現場作業」へ出庫したQRロット（取り消したものは除く）を、品目ごとにまとめて ② 使用原料 の上に出す。
   ・品目を押すと、その品目のロットが全部 使用原料 に入る（使用量は空のまま）。
   ・③ 出来高 と ④ 廃棄 を入れると、使用原料の kg に「出来高＋廃棄」が自動で入る。ロットが2つ以上なら、出庫した重さの割合で分ける。
   ・自分で使用量を書き換えたロットは、そのロットだけ自動で入れない（手で入れた数を守る）。
   ・その作業日の日報にもう入っているロットの品目には「日報済み」と出す。
   ・日報は在庫を動かさない（今までどおり）。候補の一覧・QRキーでの追加も今までどおり使える。 */
(function(){
let C217={date:'',loading:false,rows:[],done:new Set(),err:'',seq:0};

function c217Date(){
 const v=String(document.getElementById('trimWorkDate')?.value||'').slice(0,10);
 return /^\d{4}-\d{2}-\d{2}$/.test(v)?v:todayKey();
}
function c217Num(v){const n=Number(v);return Number.isFinite(n)?n:0}
function c217Round(v){return Math.round(v*100)/100}

/* その日の現場作業の出庫と、日報に入っているロットを読む */
async function c217Load(date){
 const seq=++C217.seq;
 C217={date,loading:true,rows:[],done:new Set(),err:'',seq};
 try{
  const start=new Date(`${date}T00:00:00+09:00`),end=new Date(start.getTime()+86400000);
  const rows=await qrSelect('qr_lot_movements',`select=lot_id,qr_key,lot_no,item_name,qty,unit,weight,occurred_at&movement_type=eq.${encodeURIComponent('出庫')}&destination=eq.${encodeURIComponent('現場作業')}&cancelled_at=is.null&occurred_at=gte.${encodeURIComponent(start.toISOString())}&occurred_at=lt.${encodeURIComponent(end.toISOString())}&order=occurred_at.asc&limit=500`);
  let jobs=[];
  try{jobs=await qrSelect('trimming_jobs',`select=id,trimming_job_lots(qr_key)&work_date=eq.${date}&limit=300`)}catch(e){jobs=[]}
  if(seq!==C217.seq)return;
  C217.rows=Array.isArray(rows)?rows:[];
  for(const j of jobs||[])for(const l of j.trimming_job_lots||[])if(l.qr_key)C217.done.add(String(l.qr_key));
 }catch(e){if(seq===C217.seq)C217.err=String(e?.message||e||'読み込めませんでした')}
 if(seq!==C217.seq)return;
 C217.loading=false;
 c217PaintBox();
}

/* 品目ごとにまとめる（同じロットを2回出庫していれば足す） */
function c217Groups(){
 const items=new Map();
 for(const r of C217.rows){
  const name=String(r.item_name||'（品名なし）'),key=String(r.qr_key||r.lot_no||r.lot_id||'');
  if(!key)continue;
  if(!items.has(name))items.set(name,{name,lots:new Map(),unit:r.unit||''});
  const g=items.get(name),cur=g.lots.get(key)||{key,qrKey:r.qr_key||'',lotNo:r.lot_no||'',lotId:r.lot_id||'',qty:0,weight:0,unit:r.unit||''};
  cur.qty+=c217Num(r.qty);cur.weight+=c217Num(r.weight);g.lots.set(key,cur);
 }
 return [...items.values()].map(g=>{
  const lots=[...g.lots.values()],units=new Set(lots.map(l=>l.unit).filter(Boolean));
  const qty=lots.reduce((s,l)=>s+l.qty,0),done=lots.length>0&&lots.every(l=>C217.done.has(String(l.qrKey)));
  return {name:g.name,lots,qtyText:units.size===1?`${fmt(c217Round(qty))}${[...units][0]}`:`${lots.length}ロット`,done};
 }).sort((a,b)=>(a.done-b.done)||a.name.localeCompare(b.name,'ja'));
}

function c217BoxHtml(){
 const date=C217.date,md=date?`${Number(date.slice(5,7))}/${Number(date.slice(8,10))}`:'';
 let body='';
 if(C217.loading)body='<div class="small">読み込んでいます…</div>';
 else if(C217.err)body=`<div class="small" style="color:#b91c1c">現場作業の出庫を読み込めませんでした（${esc(C217.err)}）。下の候補から選んでください。</div>`;
 else{
  const groups=c217Groups();
  body=groups.length?groups.map(g=>`<button class="btn ${g.done?'btn2':''}" style="width:100%;text-align:left;margin-top:6px;display:flex;justify-content:space-between;gap:8px" ${seikaEventAttrs('click','c217PickItem',[g.name])}><span><b>${esc(g.name)}</b>　${g.lots.length}ロット・計${esc(g.qtyText)}</span>${g.done?'<span class="small">日報済み</span>':''}</button>`).join('')
   :'<div class="small">この日の「現場作業」の出庫はありません。下の候補から選んでください。</div>';
 }
 return `<div class="card" id="c217FieldBox" style="border:2px solid #0f766e"><b>${esc(md)} の現場作業の出庫</b><div class="small" style="margin:2px 0 4px">品目を押すと、その品目のロットが使用原料に入ります。使用原料のkgは、出来高と廃棄を入れると自動で入ります（ロットが2つ以上なら、出庫した量の割合で分けます）。</div>${body}</div>`;
}
function c217PaintBox(){
 const box=document.getElementById('c217FieldBox');
 if(box){box.outerHTML=c217BoxHtml();return}
 const anchor=document.getElementById('trimLotList');
 const card=anchor&&anchor.closest('.card');
 if(card)card.insertAdjacentHTML('beforebegin',c217BoxHtml());
}

/* 品目を押したとき：その品目のロットを全部入れる */
async function c217PickItem(name){
 const g=c217Groups().find(x=>x.name===name);if(!g)return;
 if(v1115Trimming.lots.length&&v1115Trimming.lots[0].itemName!==name){
  if(!confirm(`使用原料に「${v1115Trimming.lots[0].itemName}」が入っています。消して「${name}」に入れ替えますか？`))return;
  v1115Trimming.lots=[];
 }
 const missing=[];
 for(const l of g.lots){
  if(v1115Trimming.lots.some(x=>x.qrKey===l.qrKey))continue;
  let lot=(v195TrimLots||[]).find(x=>String(x.qr_key||'')===String(l.qrKey))||null;
  if(!lot){try{lot=await qrFindLot(l.qrKey||l.lotNo)}catch(e){lot=null}}
  if(!lot){missing.push(l.lotNo||l.qrKey);continue}
  try{v195AddTrimLotObject(lot)}catch(e){missing.push(`${l.lotNo||l.qrKey}（${e.message||e}）`);continue}
  const line=v1115Trimming.lots[v1115Trimming.lots.length-1];
  /* 出庫した重さ（なければ 数×1単位の重さ）を割合に使う */
  const share=l.weight>0?l.weight:(line.unitWeight>0?l.qty*line.unitWeight:l.qty);
  line.c217Share=share>0?share:1;line.c217Auto=true;line.mode='weight';line.amount='';
 }
 v1115RenderTrimming();
 c217Fill();
 if(missing.length)alert(`次のロットは入れられませんでした：\n${missing.join('\n')}`);
}

/* 出来高＋廃棄 を、自動のロットに割合で入れる */
function c217Fill(){
 const auto=v1115Trimming.lots.filter(l=>l.c217Auto);
 if(!auto.length)return;
 let output=0;
 for(const o of v1115Trimming.outputs){output+=c217Num(document.getElementById(`trimOutWeight_${o.id}`)?.value)}
 /* c233：廃棄は手で入れたときだけ足す。自動の廃棄（使用原料−出来高）を足すと、使用原料と廃棄がお互いを大きくしていく */
 const waste=(typeof window.c64WasteTouched!=='function'||window.c64WasteTouched())?c217Num(document.getElementById('trimWasteKg')?.value):0;
 let manual=0;
 for(const l of v1115Trimming.lots)if(!l.c217Auto)manual+=c217Num(document.getElementById(`trimLotAmount_${l.id}`)?.value);
 const total=Math.max(0,output+waste-manual),sum=auto.reduce((s,l)=>s+l.c217Share,0)||1;
 let left=c217Round(total);
 auto.forEach((l,i)=>{
  const v=i===auto.length-1?left:c217Round(total*l.c217Share/sum);left=c217Round(left-v);
  const text=total>0?String(c217Round(v)):'';
  l.amount=text;
  const el=document.getElementById(`trimLotAmount_${l.id}`);
  if(el&&el.value!==text&&document.activeElement!==el)el.value=text;
 });
 try{v1115RefreshTrimmingSummary()}catch(e){}
}

document.addEventListener('input',e=>{
 const id=String(e.target&&e.target.id||'');
 if(id.startsWith('trimLotAmount_')){
  const line=v1115Trimming.lots.find(l=>`trimLotAmount_${l.id}`===id);
  if(line){line.c217Auto=false;setTimeout(c217Fill,0)}   // c233：手で入れている間は毎回、残りの自動のロットを合わせ直す
  return;
 }
 if(/^trimOutWeight_/.test(id)||id==='trimWasteKg')setTimeout(c217Fill,0);
});
document.addEventListener('change',e=>{
 const id=String(e.target&&e.target.id||'');
 if(id==='trimWorkDate'&&currentScreen==='v1200Trimming'){c217Load(c217Date());c217PaintBox()}
});

const c217RenderBase=seikaLayerCurrent("v1115RenderTrimming");
seikaLayer("v1115RenderTrimming","44-c217-trim-field:c217RenderBase",function(...args){
 const r=c217RenderBase.apply(this,args);
 try{
  const date=c217Date();
  if(C217.date!==date&&!C217.loading)c217Load(date);
  c217PaintBox();
  setTimeout(c217Fill,0);
 }catch(e){console.warn('[v1.199-c217]',e)}
 return r;
});
const c217ResetBase=seikaLayerCurrent("v1115TrimmingReset");
seikaLayer("v1115TrimmingReset","44-c217-trim-field:c217ResetBase",function(...args){C217.date='';return c217ResetBase.apply(this,args)});

Object.assign(window,{c217PickItem,c217Fill});
})();
