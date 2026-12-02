/* ===== v1.199-c191 本番のSQLの実行もれを管理者に知らせる =====
   SEIKA_SQL_LATEST は、このアプリの版が必要とするSQLのいちばん新しい番号（db/ のいちばん大きい番号と同じ。テストで確かめる）。
   本番の実行記録（seika_sql_applied）に無い番号があれば、管理者のホームの上に知らせる。 */
const SEIKA_SQL_LATEST="086";
let c191Missing=null;
function c191Numbers(latest=SEIKA_SQL_LATEST){const n=Number(latest);return Array.from({length:n},(_,i)=>String(i+1).padStart(3,"0"))}
function c191MissingFrom(list,latest=SEIKA_SQL_LATEST){const have=new Set((list||[]).map(x=>String(x?.no||x)));return c191Numbers(latest).filter(n=>!have.has(n))}
function c191Html(missing){if(!missing||!missing.length)return"";const show=missing.slice(-8)
 ;return`<div class="warn" style="margin-bottom:12px;font-size:16px;line-height:1.6"><b>まだ本番で実行していないSQLがあります（${missing.length}件）</b><br>番号：${show.map(esc).join("・")}${missing.length>show.length?" ほか":""}<div class="small" style="margin-top:4px">GitHubの db フォルダの同じ番号のSQLを、Supabase で実行してください。実行するとこの表示は消えます（アプリを開き直したとき）。</div></div>`}
/* 管理者のホームのお知らせ（js/10 c69AdminNotice）から呼ぶ。1回読んだらこの画面を開いている間は覚えておく */
async function c191Check(){if(c191Missing)return c191Missing;if(typeof canAdmin!=="function"||!canAdmin())return[]
 ;try{const list=await callRpc("seika_sql_applied_list",{});c191Missing=c191MissingFrom(Array.isArray(list)?list:[])}
 catch(e){const msg=String(e?.message||e||"");if(/seika_sql_applied_list|does not exist|Could not find|schema cache/i.test(msg))c191Missing=c191Numbers().filter(n=>n>="086");else return[]}
 return c191Missing}
Object.assign(window,{c191Check,c191Html,c191MissingFrom,SEIKA_SQL_LATEST});
