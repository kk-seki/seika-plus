/* c225：埼玉・深谷へ出庫するときに便を選ぶ（単発の出庫・連続出庫・まとめ出庫）
   いつもは「埼玉便」。「その他の便」を開くと 今川便・物流部便（スポット）を選べる。
   今川便・物流部便は、埼玉便とは別の伝票になり、出庫した日に納品する（c172 と同じ扱い）。
   選んだ便はメモの先頭に入れる（伝票はメモで便を見分けている。前からの「メモに今川便と書く」やり方もそのまま使える）。 */
(function(){
const C225_DESTS=["埼玉","深谷"],c225Dest=d=>C225_DESTS.includes(String(d||"").trim());
function c225Runs(){return Array.isArray(window.C172_SAME_DAY_RUNS)&&window.C172_SAME_DAY_RUNS.length?window.C172_SAME_DAY_RUNS:["今川便","物流部便"]}
function c225BoxHtml(){
  const radio=(v,label,checked)=>`<label style="display:flex;align-items:center;gap:8px;padding:6px 0;font-weight:800;cursor:pointer"><input type="radio" name="c225Run" value="${esc(v)}"${checked?" checked":""} style="width:22px;height:22px">${esc(label)}</label>`;
  return `<div id="c225RunBox" style="display:none;margin-top:12px;padding:10px;border:2px solid #0284c7;border-radius:12px;background:#f0f9ff">
   <div class="label" style="margin-top:0">埼玉・深谷への便</div>
   ${radio("","埼玉便（いつもの）",true)}
   <details id="c225More" style="margin-top:2px"><summary style="cursor:pointer;font-weight:800;color:#0369a1">その他の便（${esc(c225Runs().join("・"))}）</summary>
    ${c225Runs().map(r=>radio(r,`${r}（出庫した日に納品・別の伝票）`,false)).join("")}</details>
   <div class="small" style="margin-top:4px">${esc(c225Runs().join("・"))}を選ぶと、メモの先頭に便の名前が入り、伝票は埼玉便と別になります。</div></div>`;
}
function c225Selected(){return String(document.querySelector('input[name="c225Run"]:checked')?.value||"")}
function c225WithRun(memo,run){const m=String(memo||"").trim();if(!run||m.normalize("NFKC").includes(run))return m;return m?`${run} ${m}`:run}
function c225Toggle(destId){const box=document.getElementById("c225RunBox");if(!box)return;const on=c225Dest(document.getElementById(destId)?.value);box.style.display=on?"block":"none"}

/* 単発のQR出庫 */
const c225OpBase=seikaLayerCurrent("qrOperationLotPage");
seikaLayer("qrOperationLotPage","46-c225-sai-runs:c225OpBase",async function(kind,q){
  const r=await c225OpBase.apply(this,arguments);
  if(kind==="out"&&!document.getElementById("c225RunBox")){try{
    const at=document.getElementById("c50ShipBox")||document.getElementById("qrShipTimingBox"),d=document.getElementById("qrMoveDestination");
    if(at&&d){at.insertAdjacentHTML("afterend",c225BoxHtml());d.addEventListener("change",()=>c225Toggle("qrMoveDestination"));c225Toggle("qrMoveDestination")}
  }catch(e){console.warn("[埼玉・深谷の便]",e)}}
  return r;
});
const c225SaveBase=seikaLayerCurrent("qrSaveLotMovement");
seikaLayer("qrSaveLotMovement","46-c225-sai-runs:c225SaveBase",async function(kind,q){
  if(kind==="out"&&c225Dest(document.getElementById("qrMoveDestination")?.value)){
    const run=c225Selected(),m=document.getElementById("qrMoveMemo");
    if(run&&m)m.value=c225WithRun(m.value,run);
  }
  return c225SaveBase.apply(this,arguments);
});

/* 連続出庫・まとめ出庫（共通条件の画面） */
const c225DefHtmlBase=seikaLayerCurrent("v135DefaultsHtml");
seikaLayer("v135DefaultsHtml","46-c225-sai-runs:c225DefHtmlBase",function(kind){const h=c225DefHtmlBase.apply(this,arguments);return kind==="out"?h+c225BoxHtml():h});
const c225BatchPageBase=seikaLayerCurrent("v135BatchCreatePage");
seikaLayer("v135BatchCreatePage","46-c225-sai-runs:c225BatchPageBase",async function(kind){
  const r=await c225BatchPageBase.apply(this,arguments);
  if(kind==="out"){const d=document.getElementById("v135Destination");d?.addEventListener("change",()=>c225Toggle("v135Destination"));c225Toggle("v135Destination")}
  return r;
});
const c225ReadDefBase=seikaLayerCurrent("v135ReadDefaults");
seikaLayer("v135ReadDefaults","46-c225-sai-runs:c225ReadDefBase",function(kind){
  const d=c225ReadDefBase.apply(this,arguments);
  if(kind==="out"&&d&&c225Dest(d.destination)){const run=c225Selected();if(run)d.memo=c225WithRun(d.memo,run)}
  return d;
});

Object.assign(window,{c225BoxHtml,c225WithRun});
})();
