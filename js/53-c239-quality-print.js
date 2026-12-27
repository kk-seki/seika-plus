/* c239：QR入庫 → 品質評価 → 貼り紙の印刷 の流れを確実にする
   ・品質評価を登録したあと、貼り紙のPDFのパネルが出なかったとき（PDFが端末の中に残っていない・出し損ねた）は、
     その場で貼り紙のPDFを作り直してパネルを出す（印刷できないまま終わらないように）。
   ・「品質評価が未完了」の印が、取り消した（論理削除した）ロットを指したまま残っていたら消す
     （残っていると「対象ロットが見つかりません」になり、次の入庫の流れが乱れていた）。 */
(function(){
const KEY=typeof V1111_REQUIRED_QUALITY_KEY==="string"?V1111_REQUIRED_QUALITY_KEY:"seika_v1111_required_quality_qr";
const ls=(k,v)=>{try{if(v===undefined)return localStorage.getItem(k)||"";if(v===null)localStorage.removeItem(k);else localStorage.setItem(k,v)}catch(_){return ""}};
const overlayShown=()=>!!document.getElementById("v1111QrPdfOverlay");

async function c239EnsurePrintPanel(q){
  /* もとの流れ（v1111）は 350ms 後にパネルを出す。少し待って、出ていなければ出す */
  await new Promise(r=>setTimeout(r,1200));
  /* c247：入庫のときのPDFをまだ作っている途中なら、作り直さずに終わるまで待つ（作り直すと、遅い端末でずっと終わらなかった） */
  for(let i=0;i<240&&(window.c247PdfBuilding||0)>0;i++)await new Promise(r=>setTimeout(r,500));
  if(overlayShown())return "shown";
  if(typeof qrLastPdfUrl==="string"&&qrLastPdfUrl&&typeof v1111ShowQrPdfPanel==="function"){
    v1111ShowQrPdfPanel("品質評価を登録しました。QR貼り紙PDFを開いて印刷してください。","ok",qrLastPdfUrl,qrLastPdfFileName||"");
    return "reopened";
  }
  if((window.c247PdfBuilding||0)>0)return "building";
  if(typeof qrPrintLot==="function"){await qrPrintLot(q);return "remade"}
  return "none";
}
const c239SaveQualityBase=seikaLayerCurrent("v1102SaveQuality");
seikaLayer("v1102SaveQuality","53-c239-quality-print:c239SaveQualityBase",async function(q,supersedesId=""){
  const required=ls(KEY);
  const r=await c239SaveQualityBase.apply(this,arguments);
  try{
    /* 入庫の流れの品質評価（訂正ではない）で、保存できた（未完了の印が消えた）とき */
    if(!supersedesId&&required&&required===q&&!ls(KEY))c239EnsurePrintPanel(q).catch(()=>{});
  }catch(_){}
  return r;
});

/* 未完了の印が、もうないロットを指していたら消す */
let c239Checked={key:"",at:0};
async function c239CheckPending(){
  const key=ls(KEY);if(!key||typeof qrFindLot!=="function")return;
  /* c249：同じ印は1分に1回だけ調べる（画面が変わるたびにロットを読み直していた） */
  if(c239Checked.key===key&&Date.now()-c239Checked.at<60000)return;
  c239Checked={key,at:Date.now()};
  let lot=null;try{lot=await qrFindLot(key)}catch(_){return}   // 通信できないときは何もしない
  if(lot)return;
  if(ls(KEY)!==key)return;
  ls(KEY,null);
  document.querySelectorAll(".v1111PendingQuality").forEach(e=>e.remove());
}
let c239Timer=0;
new MutationObserver(()=>{
  if(!document.querySelector(".v1111PendingQuality"))return;
  clearTimeout(c239Timer);c239Timer=setTimeout(()=>c239CheckPending(),50);
}).observe(document.documentElement,{childList:true,subtree:true});

/* c247：PDFを作るとき、作る対象の外にある写真（入庫画面の容器の見分け方の写真など）は写さない。
   html2canvas は画面の写真がすべて読み込まれるまで待つ。読み込みを後回しにする写真（loading=lazy）は
   iPhoneでは読み込まれず、貼り紙のPDFがいつまでも終わらなかった（12/23〜 フレンキさんのiPhone）。 */
function c247PatchH2C(){
  const h2c=window.html2canvas;if(typeof h2c!=="function"||h2c.__c247)return;
  const MEDIA=/^(IMG|PICTURE|VIDEO|IFRAME|CANVAS|OBJECT|EMBED)$/;
  const wrapped=function(el,opts){
    const o={...(opts||{})},orig=o.ignoreElements;
    o.ignoreElements=n=>{try{if(n&&MEDIA.test(n.tagName||"")&&el&&!el.contains(n))return true}catch(_){}return orig?orig(n):false};
    if(!o.imageTimeout)o.imageTimeout=8000;
    return h2c.call(this,el,o);
  };
  wrapped.__c247=true;window.html2canvas=wrapped;
}
if(typeof seikaOnVendors==="function")seikaOnVendors(c247PatchH2C);else c247PatchH2C();
Object.assign(window,{c239EnsurePrintPanel,c239CheckPending,c247PatchH2C});
})();
