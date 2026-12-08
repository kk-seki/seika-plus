/* ===== v1.199-c187 操作ガイドを最新の機能に合わせる（c167〜c186） =====
   アプリ内の操作ガイド（V195_ROLE_GUIDES）の各役割の項目を、見出しで探して直す・足す。
   操作マニュアルPDF（21 青果社員・22 管理者など）は、この操作ガイドから作り直す。 */
(function(){
 if(typeof V195_ROLE_GUIDES==="undefined")return;
 const G=V195_ROLE_GUIDES;
 function sec(role,title){const g=G[role];return g&&Array.isArray(g.sections)?g.sections.find(s=>s&&s.title===title):null}
 function each(roles,title,fn){for(const r of roles){const s=sec(r,title);if(s&&!s.c187)fn(s)}}
 function done(roles,title){for(const r of roles){const s=sec(r,title);if(s)s.c187=true}}
 function addAfter(role,afterTitle,section){const g=G[role];if(!g||!Array.isArray(g.sections))return;if(g.sections.some(s=>s&&s.title===section.title))return
  ;const i=g.sections.findIndex(s=>s&&s.title===afterTitle);const copy={...section,steps:[...section.steps]};if(i<0)g.sections.push(copy);else g.sections.splice(i+1,0,copy)}
 function replStep(s,from,to){s.steps=(s.steps||[]).map(x=>x===from?to:x)}

 /* QR入庫：品目は正式名だけ・じゃが芋は品種の欄・フレコンと半端（c179・c184） */
 const QR_IN=["admin","worker"];
 each(QR_IN,"QRを入庫する",s=>{
  replStep(s,"入庫日と品名を選びます。品名はマスター候補から選択してください。","入庫日と品名を選びます。品名は正式名だけが出ます（リーフ・グリーンカール→グリーンリーフ、シメジ→しめじ、ナス・なす→茄子のような別名は出ません。長茄子は茄子とは別の品目です）。じゃが芋は「じゃが芋（選ぶと品種が出ます）」を選ぶと品種の欄が開くので、品種を選びます（この1年によく入った品種ほど上に出ます）。");
  replStep(s,"数量を入力します。ダンボール・コンテナ・紙袋は量目も入力します。","数量を入力します。ダンボール・コンテナ・紙袋・フレコンは量目も入力します（網コンテナ・鉄コンテナ・パレテーナは基数と総重量）。");
  const i=s.steps.findIndex(x=>x.startsWith("数量を入力します。"));
  const half="フレコンで量目が少ないもの（半端）が混ざっているときは、上の数量・量目には決まった量目のものだけを入れ、「半端（量目が少ないフレコン）」の欄に数量と量目を入れます（量目が違うものは「＋半端の行を足す」で行を足します）。半端は量目ごとに別のQRで同時に登録され、メモに「半端（本体のロット番号と同時入荷）」と入ります。";
  if(!s.steps.includes(half))s.steps.splice(i<0?s.steps.length:i+1,0,half);
  const p="登録して品質評価を終えると貼り紙PDFの画面が出ます。半端があるときは、その画面の「半端 〇袋・〇kg の貼り紙を作る」で半端の貼り紙も印刷します。";
  if(!s.steps.includes(p))s.steps.push(p);
 });done(QR_IN,"QRを入庫する");

 /* 伝票：今川便は別の伝票・当日納品（c172） */
 const SLIP=["admin","worker","clerk"];
 each(SLIP,"伝票（納品書・請求書）を発行する",s=>{
  const t="埼玉・深谷への出庫では、便を選びます（いつもは埼玉便。「その他の便」を開くと今川便・物流部便）。今川便・物流部便は、埼玉便とは別の伝票（「今川便（当日納品）」「物流部便（当日納品）」）になり、納品日は出庫した日です。選んだ便はメモの先頭に入ります（メモに「今川便」「物流部便」と書いても同じです）。";
  if(!s.steps.includes(t))s.steps.push(t);
 });done(SLIP,"伝票（納品書・請求書）を発行する");

 /* 下処理：中断からメンバーを入れ替えて再開・再開の取り消し（c169・c171） */
 const PREP=["admin","hq_worker","hq_prep"];
 each(PREP,"下処理で休憩・中断・再開する",s=>{
  const a="中断から再開するときは、中断前のメンバーのうち戻る人と、新しく入る人を選んで「この人たちで再開する」を押します（メンバーが全員入れ替わってもかまいません）。戻らない人は、中断した時刻で作業を抜けたことになります。";
  const b="まちがえて「再開」したときは、作業中の画面でその人の「戻ったのを取り消す」を押すと、休憩・中断に戻せます（作業中でも取り消せます。その人がまだ作業中のままのときだけ。作業終了後は日報で直します）。";
  const i=s.steps.findIndex(x=>x.startsWith("戻ったら「再開」を押して"));
  if(!s.steps.includes(a))s.steps.splice(i<0?s.steps.length:i+1,0,a);
  if(!s.steps.includes(b))s.steps.splice((s.steps.indexOf(a)>=0?s.steps.indexOf(a):s.steps.length-1)+1,0,b);
 });done(PREP,"下処理で休憩・中断・再開する");
 each(PREP,"下処理日報を確認して社員へ送る",s=>{
  replStep(s,s.steps.find(x=>x.startsWith("まず「下書きを保存する」を押し"))||"",
   "まず「下書きを保存する」を押します。保存したあとは「この内容で社員の確認待ちにする」と「戻って編集する」だけが出るので、内容が正しければ「この内容で社員の確認待ちにする」を押します。下処理班はサインを書いてから送ります（名前を選ぶ必要はありません）。社員は入力者サインを確認し、確認または理由付きで差し戻します。");
 });done(PREP,"下処理日報を確認して社員へ送る");

 /* 出荷予定と確定のちがい：別便・レタスの重量のブレ（c167・c175） */
 const GAP=["admin","worker"];
 each(GAP,"出荷予定と確定のちがいを担当者に送る",s=>{
  const a="産地報告書には載せずに別便で出している客先×品目（例：フジフーズの土付きじゃが芋）は、比べません。画面の「別便（産地報告書に入れない）」に一覧が出ます。登録・外すのは管理者だけで、ちがいの一覧の行の「別便にする」で登録します。";
  const b="「レタスの重量のブレ（相模原・龍ヶ崎・日本デリカ）」で、積み込み表の予定（kg）と産地報告書の確定を比べ、決まった量目なら何ケースで足りたか、何ケース・何kg多く（少なく）使ったかを見られます。期間を選んで「表示」、「Excelで出力」で客先ごと・日ごとのExcelを出せます。";
  if(!s.steps.includes(a))s.steps.push(a);if(!s.steps.includes(b))s.steps.push(b);
 });done(GAP,"出荷予定と確定のちがいを担当者に送る");

 /* GAP一覧：月2回の自動チェック（c174・c176） */
 each(["admin"],"GAP一覧を取り込む・有効期限を確認する",s=>{
  const t="毎月1日・15日の朝8時に、JGAP（日本GAP協会）とGLOBALG.A.P.のサイトで認証の期限を自動で確かめます（事務所のパソコンのChromeを使います）。サイトに新しい期限があり、名前と品目がはっきり合うものは、GAP一覧の期限を自動で延ばします。結果（延ばしたもの・確かめてほしいもの）は、この画面の自動チェックの欄と通知で確認します。";
  if(!s.steps.includes(t))s.steps.push(t);
 });done(["admin"],"GAP一覧を取り込む・有効期限を確認する");

 /* 月次Excel：3か月たった月は上に出る（c185） */
 each(["admin"],"廃棄・QRの月次Excelを保存して履歴を整理する",s=>{
  replStep(s,"対象月から3か月分の保持期間が終わると削除ボタンが表示されます。対象月と件数を再確認してDB履歴を削除します。","対象月から3か月分の保持期間が終わった月は、保管が済んでいても一覧の上に出て、削除ボタンが表示されます（ホームにも「3か月たった月の整理ができます」と出ます）。対象月と件数を再確認してDB履歴を削除します。");
 });done(["admin"],"廃棄・QRの月次Excelを保存して履歴を整理する");

 /* 利用状況（c168）：見られる人だけ */
 addAfter("admin","管理機能と不具合報告を確認する",{title:"アカウント別の利用状況を見る（見られる人だけ）",where:"メニュー → 利用状況",
  steps:["メニューの「利用状況」を押します（見られる人にだけボタンが出ます）。","「7日」「30日」「90日」で期間を選びます。","アカウントごとに、最後に使った日、期間中に使った日数、よく開いた画面、操作の件数が出ます。","「困っている所を見る」を押すと、その人のエラー・注意の知らせ（どの画面で何回）、迷っている所（行ったり来たり・画面に長くいた）、重い・固まった画面が出ます。"],
  check:"使っていないアカウントや、使い方が少ない人を見つけて、声かけや操作説明に使います。",
  caution:"見られる人は決められています（今は平田のアカウントだけ）。画面の記録は最大30日分です。"});
})();
