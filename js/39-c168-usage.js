/* ===== v1.199-c168 アカウント別の利用状況 =====
   見られるのは平田 祐希さんのアカウントだけ（SQL 071 の usage_viewers_v1199c168。管理者のほかの人も見られない）。
   メニュー（アカウントのメニュー）に「アカウント別の利用状況」ボタン。サーバーで見られる人か確かめてから出す。
   中身（SQL 071 の usage_by_account_v1199c168。読むだけ）：
   ・最後に使った日、期間中に使った日数
   ・よく開いた画面（開いた日数の多い順）。画面の記録は「動作の重さの記録」からなので最大30日
   ・操作の件数（入荷・出庫・廃棄・棚卸し・スキャン・下処理の日報・本社の操作・返品・そのほか）
   期間は 7日／30日／90日。石岡・本社で絞れる。 */
(()=>{
const ROLE={admin:"管理者",worker:"青果社員",buyer:"仕入れ担当",sales:"営業",clerk:"事務",viewer:"閲覧",office_viewer:"事務所の閲覧",
 hq_worker:"本社 作業",hq_receiver:"本社 受け入れ",hq_prep:"本社 下処理",hq_clerk:"本社 事務"};
const SCREEN={home:"ホーム",hqHome:"本社ホーム",hqPrepHome:"本社 下処理ホーム",accountMenu:"メニュー",settings:"設定",changePasswordPage:"パスワード変更",
 qrHome:"QR",qrCameraPage:"QR読み取り",qrCreatePage:"QR作成（入荷）",qrEditLotPage:"ロットの修正",qrLotDetail:"ロットの詳細",qrLotListPage:"ロット一覧",
 qrManagedItemsPage:"QR管理品目",qrManualSearchPage:"ロットを探す",qrOperationCompletePage:"操作の完了",qrOperationLotPage:"ロットの操作",
 qrScannedLotActionPage:"読み取ったロットの操作",qrTotalsPage:"QR在庫の合計",v1144QrOutboundHistoryPage:"出庫の履歴",v1102QualityPage:"品質評価",
 inventory:"在庫表",inventoryManagementPage:"在庫の管理",weeklyData:"週のデータ",purchasePrices:"仕入れ価格",wasteListPage:"廃棄の一覧",wasteManagementPage:"廃棄の管理",
 meshContainerPage:"網コン",lineCopyPage:"LINE用コピー",v194DestinationsPage:"出庫先",c81AnalysisPage:"分析",c83ViaPage:"経由",c84SlipPage:"伝票",
 c113CorrectPage:"出庫の訂正",c117ReportList:"日報の一覧",c117ReportPage:"日報",c130GapPage:"GAP",c222Page:"保管期限チェック",c236Page:"廃棄報告書",c237Page:"データ容量",c238Page:"容器の在庫",c238EditKind:"容器の種類を直す",c130BackfillPage:"GAPの後付け",c130MergePage:"GAPのまとめ",
 c140ShipPlanPage:"出荷予定（積み込み表）",c140AliasPage:"品目の読み替え",c142ImportPage:"産地報告書の取り込み",c142PreviewPage:"産地報告書の確認",
 c153GapPage:"出荷予定と確定のちがい",c154SalesCustomersPage:"営業担当の客先",c165AskPage:"AIに聞く",c168UsagePage:"利用状況",c219UsageDetailPage:"利用状況 困っている所",
 v1200ProductionHome:"生産ホーム",v1200Trimming:"下処理（トリミング）",v1200DailyReport:"下処理の日報",v1208CandidatePage:"候補",
 hqDirectPage:"本社 直送",hqHistoryPage:"本社 履歴",hqIshiokaPendingPage:"本社 石岡からの未受入",hqLotPage:"本社 ロット",hqNormalPage:"本社 通常在庫",
 hqPendingPage:"本社 未受入",hqPrepCheckPage:"本社 下処理の確認",hqPrepNew:"本社 下処理の登録",hqPricePage:"本社 価格",hqQualityPage:"本社 品質",
 hqScanPage:"本社 読み取り",hqSheetPage:"本社 表",hqStockHub:"本社 在庫",hqStockPage:"本社 在庫表",hqStocktakePage:"本社 棚卸し",hqTablePage:"本社 一覧",
 hqTraceView:"本社 トレース",hqUsagePage:"本社 使用量",hqWastePage:"本社 廃棄",hqWorkPage:"本社 作業",hqWorkTimePage:"本社 作業時間",hqYieldPage:"本社 歩留まり",
 /* c218：名前がなかった画面（画面のいちばん上の見出しに合わせる） */
 login:"ログイン画面",qrOperationSelectPage:"QRの操作を選ぶ",wasteEntryPage:"廃棄入力",inventoryCountGuidePage:"棚卸しモードの使い方",qrCountCameraPage:"QR棚卸し・連続読取",
 inventoryCountReviewPage:"棚卸し・管理者確認",displaySettingsPage:"表示設定",inventoryQuickItemPage:"新しい品目を追加",specialStockPage:"在庫入力",orderCandidatePage:"発注候補",
 excessCandidatePage:"過多品目",stocks:"在庫修正",moveForm:"入出庫の入力",moveHistory:"修正履歴",optimalStockLogsPage:"適正在庫変更履歴",itemSortPage:"品目順変更",
 duplicateAdminPage:"重複データ確認・削除",oldHistoryCleanupPage:"90日超 修正履歴整理",itemsPage:"品目設定",itemFormPage:"品目の追加・編集",specialItemFormPage:"品目の追加・編集（特別在庫）",
 monthlyArchivePage:"月次Excel・履歴管理",monthlyDeleteConfirmPage:"履歴削除の確認",userAdminPage:"ユーザー登録・管理",newUserPage:"新規ユーザー登録",editUserPage:"ユーザー編集",
 v195RoleGuidePage:"操作ガイド",v195FeedbackPage:"不具合・エラー報告",v195AdminFeedbackPage:"不具合・エラー報告 管理",v199QrExcelPage:"QR在庫 Excel出力",v1101ArchivePage:"月次Excel・履歴管理",
 v1102AddPhotosPage:"品質写真を追加",v1103QualityListPage:"品質評価一覧",v1105MenuGroupPage:"メニューのまとまり",yieldReport:"品目別歩留まり表",v119InventoryCountPricePage:"棚卸し単価入力",
 v123NormalPage:"通常在庫 棚卸し入力",v123QrPage:"QR在庫 棚卸し入力",inventoryCountHome:"棚卸しモード",v124SectionPage:"棚卸し入力（場所別）",v124PricePage:"棚卸し単価入力",
 v1127PriceEdit:"仕入価格を編集",v133InstallGuidePage:"アプリとして追加",v200AdminNoticePage:"管理者お知らせ",v200DiagnosticPage:"管理者診断",
 v135BatchCreatePage:"まとめて操作",v135BatchScanPage:"まとめて操作（読み取り）",v135BatchReviewPage:"まとめて操作（確認）",v135PersonalWorkPage:"保留中の作業",
 v136AnalysisHome:"分析・判断支援",v136LossPage:"在庫ロス分析",v136SupplierQualityPage:"品質レポート",v136DecisionPage:"判断支援",v136SettingsPage:"分析の設定",
 optimalStockReviewPage:"適正在庫の週次見直し",marketMemoFullPage:"市場動向・産地状況メモ",marketMemoPage:"市場動向・産地状況メモ",
 v171SectionPage:"棚卸し入力（場所別）",v177SectionPage:"棚卸し入力",v177CameraPage:"棚卸し QR読取",v177ManualQrPage:"棚卸し QRコード入力",v188CountPage:"棚卸し",v188HistoryPage:"棚卸しの編集履歴",
 v193WeeklyReportPage:"週次廃棄レポート",v1205CountArchivePage:"棚卸し履歴",v1205CountArchiveDetail:"棚卸し履歴（くわしく）",c22ErrorLogPage:"エラー記録・保存点検",
 qrStorageLimitsPage:"保管期限マスタ",qrMoveLocationPage:"保管場所を移動",v1310FixGradesPage:"規格の内訳を直す",qrGradeSettingsPage:"規格別ロットの設定",
 hqEntryHub:"本社 入荷登録・品目",hqIshiokaView:"本社から石岡の在庫を見る",hqOutPage:"本社 使用出庫",hqItemsPage:"本社 品目の追加・変更",hqNormalItemsPage:"本社 品目の追加・変更",
 hqBulkPage:"本社の初期アカウント",hqOpScanPage:"本社 下処理 QRを読む",h2C217WatchPage:"本社 下処理の見守り",h2CorrectPrepPage:"本社 下処理の入力訂正",hqPrepConfirmPage:"本社 下処理の確定",
 hqPrepMasterPage:"本社 下処理マスタ",hqStaffPage:"本社 スタッフ登録",hqStaffPrintPage:"本社 スタッフQRの印刷",hqTaskPlacePage:"本社 作業名・作業場所",hqWorkComparePage:"本社 個人の比較",
 hqStocktakeEdit:"本社 棚卸しの修正",hqExcelPage:"本社 Excel出力",hqReceiveHub:"本社 入荷・受け入れ",hqOperationsHub:"本社 在庫操作",hqRecordsHub:"本社 履歴・帳票・設定",
 hqItemRulesPage:"本社 原料の使用期限・呼び方",c50ShipRunsPage:"本社への便の設定",c50LotPickPage:"本社へ送るロットを選ぶ",c50BatchPrintPage:"本社移動用の貼り紙を印刷",
 c68ExchangeRegPage:"入替品登録",c120SignaturePage:"下処理 入力者のサイン",c140ImportPage:"積み込み表の取り込み",c140PreviewPage:"積み込み表の取り込み（確認）",
 c148ImportPage:"仕入れ価格表の取り込み",c148PreviewPage:"仕入れ価格表の取り込み（確認）",c163ReturnsPage:"返品を石岡の在庫に戻す",c175LettucePage:"レタスの重量のブレ",
 c188ImportPage:"原料共有MTGの資料を取り込む"};
const OPS=["入荷","出庫","廃棄","棚卸し","スキャン","下処理の日報","本社の操作","返品","そのほか"];
const st={can:null,checking:null,data:{},days:7,area:"all"};
const isHq=r=>String(r||"").startsWith("hq_");
const roleLabel=r=>ROLE[r]||r||"";
const screenLabel=s=>SCREEN[s]||s;
const jstDay=v=>v?new Date(v).toLocaleDateString("sv-SE",{timeZone:"Asia/Tokyo"}):"";
function ago(v){
 if(!v)return "期間中は使っていません";
 const d=jstDay(v),t=new Date().toLocaleDateString("sv-SE",{timeZone:"Asia/Tokyo"});
 const n=Math.round((new Date(t+"T00:00:00Z")-new Date(d+"T00:00:00Z"))/864e5);
 const hm=new Date(v).toLocaleTimeString("ja-JP",{timeZone:"Asia/Tokyo",hour:"2-digit",minute:"2-digit"});
 const md=new Date(v).toLocaleDateString("ja-JP",{timeZone:"Asia/Tokyo",month:"numeric",day:"numeric"});
 return n<=0?`今日 ${hm}`:n===1?`昨日 ${hm}`:`${n}日前（${md}）`;
}

async function c168CanView(force=false){
 if(db?.role!=="admin")return false;
 if(st.can!==null&&!force)return st.can;
 if(st.checking)return st.checking;
 st.checking=(async()=>{try{st.can=(await callRpc("can_view_usage_v1199c168",{}))===true}catch(_){st.can=false}return st.can})();
 try{return await st.checking}finally{st.checking=null}
}

function cardHtml(r,days){
 const ops=OPS.filter(k=>r.ops?.[k]).map(k=>`<span class="c168Op">${esc(k)} <b>${Number(r.ops[k]).toLocaleString()}</b></span>`).join("");
 const scr=(r.top_screens||[]).map(s=>`<span class="c168Scr">${esc(screenLabel(s.screen))}<span class="small">（${s.days}日）</span></span>`).join("");
 const none=!r.last_seen;
 return `<div class="card c168Card${none?" c168None":""}">
  <div class="c168Head"><b>${esc(r.name||"")}</b><span class="small">${esc(roleLabel(r.role))}</span></div>
  <div class="c168Row"><span>最後に使った</span><b class="${none?"c168Warn":""}">${esc(ago(r.last_seen))}</b></div>
  ${none?"":`<div class="c168Row"><span>使った日数</span><b>${r.days}日 / ${days}日</b></div>
  <div class="small" style="margin-top:6px">よく開いた画面${days>30?"（30日分）":""}</div><div class="c168Wrap">${scr||'<span class="small">記録なし</span>'}</div>
  <div class="small" style="margin-top:6px">操作の件数（合計 ${Number(r.ops_total||0).toLocaleString()}）</div><div class="c168Wrap">${ops||'<span class="small">操作なし（見るだけ）</span>'}</div>
  <button class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c219UsageDetailPage",[r.id,r.name||"",r.role||""])}>困っている所を見る</button>`}
 </div>`;
}

async function c168UsagePage(days,area){
 if(days)st.days=days;if(area)st.area=area;
 setScreen("c168UsagePage",[st.days,st.area]);
 pageShell("アカウント別の利用状況","読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
 if(!(await c168CanView())){
  if(currentScreen!=="c168UsagePage")return;
  return pageShell("アカウント別の利用状況","",`<div class="err">この画面は見られません。</div><button class="btn btn2" style="width:100%" ${seikaEventAttrs("click","home",[])}>ホームへ</button>`);
 }
 let d;
 try{d=await callRpc("usage_by_account_v1199c168",{p_days:st.days});st.data[st.days]=d}
 catch(e){if(currentScreen!=="c168UsagePage")return;
  const m=String(e?.message||e);
  return pageShell("アカウント別の利用状況","",`<div class="err">${esc(/usage_by_account|PGRST202/.test(m)?"利用状況の機能（SQL 071）がまだ実行されていません。":m)}</div><button class="btn btn2" style="width:100%" ${seikaEventAttrs("click","home",[])}>ホームへ</button>`)}
 if(currentScreen!=="c168UsagePage")return;
 const all=Array.isArray(d?.rows)?d.rows:[];
 const rows=all.filter(r=>st.area==="all"||(st.area==="hq"?isHq(r.role):!isHq(r.role)));
 const used=rows.filter(r=>r.last_seen),unused=rows.filter(r=>!r.last_seen);
 const btn=(label,on,fn,args)=>`<button class="btn ${on?"blue":"btn2"}" ${seikaEventAttrs("click",fn,args)}>${label}</button>`;
 const nav=`<div class="row" style="gap:6px;flex-wrap:wrap">${[7,30,90].map(n=>btn(`${n}日`,st.days===n,"c168UsagePage",[n,st.area])).join("")}</div>
  <div class="row" style="gap:6px;flex-wrap:wrap;margin-top:6px">${[["all","全員"],["ishioka","石岡"],["hq","本社"]].map(([k,l])=>btn(l,st.area===k,"c168UsagePage",[st.days,k])).join("")}</div>`;
 const sum=`<div class="c168Sum"><div><b>${used.length}</b><span class="small">人が使った</span></div><div><b class="${unused.length?"c168Warn":""}">${unused.length}</b><span class="small">人が使っていない</span></div></div>
  ${unused.length?`<div class="small c168Warn" style="margin-top:4px">使っていない：${esc(unused.map(r=>r.name).join("、"))}</div>`:""}`;
 const note=`<div class="small" style="margin-top:6px">${esc(d.from)}〜${esc(d.to)}。画面の記録は最大30日分（それより前は残っていません）。操作の件数は、入荷・出庫・廃棄・棚卸し・スキャン・下処理の日報・本社の操作・返品の記録から数えています。</div>`;
 pageShell("アカウント別の利用状況",`この${st.days}日間・あなただけが見られます`,`<div class="card">${nav}${sum}${note}</div>${rows.map(r=>cardHtml(r,st.days)).join("")||'<div class="card"><div class="small">アカウントがありません。</div></div>'}
  <button class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c237Page",[""])}>データ容量を見る</button>
  <button class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","home",[])}>ホームへ</button>`);
}

/* c219：1人分の「困っている所」（エラーが出た回数と場所・迷っている所・重い画面）。SQL 092 の usage_detail_v1199c219 */
const secText=s=>{s=Math.round(Number(s)||0);return s<60?`${s}秒`:`${Math.floor(s/60)}分${s%60?s%60+"秒":""}`};
const dayTime=v=>v?new Date(v).toLocaleString("ja-JP",{timeZone:"Asia/Tokyo",month:"numeric",day:"numeric",hour:"2-digit",minute:"2-digit"}):"";
async function c219UsageDetailPage(id,name,role){
 setScreen("c219UsageDetailPage",[id,name,role]);
 const title=`${name||""}さん 困っている所`,days=Math.min(st.days||7,30);
 const back=`<button class="btn btn2" style="width:100%;margin-top:8px" ${seikaEventAttrs("click","c168UsagePage",[st.days,st.area])}>利用状況に戻る</button>`;
 pageShell(title,"読み込んでいます",'<div class="card"><div class="notice">読み込んでいます。</div></div>');
 let d;
 try{d=await callRpc("usage_detail_v1199c219",{p_user_id:id,p_days:days})}
 catch(e){if(currentScreen!=="c219UsageDetailPage")return;const m=String(e?.message||e);
  return pageShell(title,"",`<div class="err">${esc(/usage_detail|PGRST202/.test(m)?"この機能（SQL 092）がまだ実行されていません。":m)}</div>${back}`)}
 if(currentScreen!=="c219UsageDetailPage")return;
 const box=(h,body,note)=>`<div class="card"><b style="font-size:18px">${h}</b>${note?`<div class="small">${note}</div>`:""}<div style="margin-top:6px">${body}</div></div>`;
 const none=t=>`<div class="small">${t}</div>`;
 const line=(main,sub)=>`<div style="padding:8px 0;border-top:1px solid #e2e8f0">${main}${sub?`<div class="small">${sub}</div>`:""}</div>`;
 const errs=(d.errors||[]).map(e=>line(`<b>${esc(screenLabel(e.screen))}</b>で <b class="c168Warn">${e.n}回</b>`,`「${esc(e.text)}」 最後：${esc(dayTime(e.last))}`)).join("");
 const pp=(d.pingpong||[]).map(p=>line(`<b>${esc(screenLabel(p.screen))}</b> <b class="c168Warn">${p.n}回</b>`,`最後：${esc(dayTime(p.last))}`)).join("");
 const slow=(d.stay||[]).filter(x=>x.slow),stayAll=(d.stay||[]).slice(0,8);
 const stay=stayAll.map(x=>line(`<b>${esc(screenLabel(x.screen))}</b>：ふだん <b class="${x.slow?"c168Warn":""}">${esc(secText(x.me_sec))}</b>（みんなは ${esc(secText(x.all_sec))}）${x.slow?' <span class="c168Warn">← 長い</span>':""}`,`開いた回数 ${x.n}回・いちばん長いとき ${esc(secText(x.max_sec))}`)).join("");
 const heavy=(d.heavy||[]).map(h=>line(`<b>${esc(screenLabel(h.screen))}</b>`,`固まった時間 合計${esc(secText(h.long_sec))}（${h.long_n}回）・3秒以上待った ${h.slow_n}回`)).join("");
 const from=d.screen_log_from?dayTime(d.screen_log_from):"";
 const fromNote=`エラーと画面の移り変わりは、この版（c219）から記録しています${from?`（${esc(from)}から）`:"（まだ記録がありません）"}。記録は30日で消えます。`;
 pageShell(title,`${esc(roleLabel(role))}・この${days}日間`,`<div class="card small">${fromNote}</div>
  ${box(`エラー・注意の知らせ（${Number(d.errors_total||0)}回）`,errs||none("出ていません。"),"出た知らせと赤い枠の文。同じ所で何回も出ていたら、そこで困っています。")}
  ${box(`迷っている所${slow.length?`（長い画面 ${slow.length}）`:""}`,`<div class="small" style="margin-top:2px"><b>行ったり来たり</b>（10分の間に同じ画面を3回以上開いた）</div>${pp||none("ありません。")}<div class="small" style="margin-top:10px"><b>画面にいた時間</b>（みんなの1.5倍以上・1分以上は「長い」）</div>${stay||none("記録がありません。")}`)}
  ${box("重い・固まった画面",heavy||none("ありません。"),"固まった時間：画面が反応しなかった時間の合計。3秒以上待った：通信や画面の表示に3秒以上かかった回数（60秒より長いのは電波が切れていたとみなして数えない）。")}
  ${back}`);
}

/* メニューにボタン（見られる人だけ） */
try{
 const menuBase=seikaLayerCurrent("accountMenu");
 seikaLayer("accountMenu","39-c168-usage:menuBase",function(...a){const r=menuBase.apply(this,a);
  c168CanView().then(ok=>{const m=document.querySelector(".menu");if(!ok||!m||document.getElementById("c168MenuUsage"))return;
   m.insertAdjacentHTML("beforeend",`<button id="c168MenuUsage" class="btn btn2" ${seikaEventAttrs("click","c168UsagePage",[])}>アカウント別の利用状況</button>`)}).catch(()=>{});
  return r});
 
}catch(e){}

Object.assign(window,{c219UsageDetailPage,c168UsagePage,c168CanView,c168Lib:{ago,screenLabel,roleLabel,isHq,state:st}});
{const s=document.createElement("style");s.textContent=`.c168Card .c168Head{display:flex;align-items:baseline;gap:8px;font-size:17px}
.c168Row{display:flex;justify-content:space-between;margin-top:4px}.c168Wrap{display:flex;flex-wrap:wrap;gap:4px;margin-top:2px}
.c168Op,.c168Scr{background:#f1f5f9;border-radius:6px;padding:2px 6px;font-size:14px}.c168None{opacity:.8;border-left:4px solid #dc2626}
.c168Warn{color:#dc2626}.c168Sum{display:flex;gap:16px;margin-top:10px}.c168Sum b{font-size:22px;margin-right:4px}`;document.head.appendChild(s)}
})();
