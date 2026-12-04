/* 構造の整理（c194〜）：同じ関数の上書き（const X=f; f=function…; window.f=f）を、
   seikaLayer("f","X",function…) の登録に機械的に書き換える道具。中身は変えない。
   使い方：node tools/fold_layers.js <関数名>
   - 宣言（function f(…){…}）は seikaBase_f に名前を変え、すぐ後ろに入口 function f(...a){return seikaLayerCall("f",this,a)} を置く。
   - const X=f（または window.f）は seikaLayerCurrent("f") に置き換える（その時点の層ぜんぶ＝前の版の f と同じ）。
   - f=function…（または window.f=function…）は seikaLayer("f","X",function…) に置き換える（X は直前に取った名前）。
   - window.f=f の文は不要なので消す。
   - （c216）f=X の戻しは、その時の X をそのまま層にする（あとで X が入れ替わっても、前と同じくその時の X のまま）。
   - （c215）f=window.X（別の名前の関数を入れる）は、その時の X をそのまま層にする。
   - （c205）f=window.f のような同じ関数どうしの代入も消す。
   - （c204）X=f の取り置きも seikaLayerCurrent("f") に。f=X（前の版に戻す）は X を呼ぶだけの層にする。 */
const fs=require('fs');const path=require('path');
const R=p=>{for(const b of ['/opt/npm-tools/node_modules/','/opt/node-tools/node_modules/',''])try{return require(b+p)}catch(e){}};
const acorn=R('acorn'),walk=R('acorn-walk');if(!acorn||!walk){console.error('acorn がありません');process.exit(2)}
const fname=process.argv[2];if(!fname){console.error('関数名を指定してください');process.exit(2)}
const dir=path.join(__dirname,'..','js');const html=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const order=[...html.matchAll(/src="\.\/js\/([^"]+)"/g)].map(m=>m[1]);
let decls=0;const report=[];
for(const f of order){const file=path.join(dir,f);let src=fs.readFileSync(file,'utf8');const ast=acorn.parse(src,{ecmaVersion:'latest'});const edits=[];let lastCapture=null;
 const isName=n=>n&&((n.type==='Identifier'&&n.name===fname)||(n.type==='MemberExpression'&&!n.computed&&n.object.type==='Identifier'&&n.object.name==='window'&&n.property.name===fname));
 const nodes=[];
 /* c216：安全のため、使い中に入れ替える書き方（関数の中で f=… や window.f=…）と、名前の文字で window[名前]=… と入れ替える書き方がある関数は扱わない */
 const loadTime=anc=>anc.every((a,i)=>!/Function/.test(a.type)||(i>0&&anc[i-1].type==='CallExpression'&&anc[i-1].callee===a));
 if(/window\[[^\]]+\]\s*=(?!=)/.test(src)&&(src.includes('"'+fname+'"')||src.includes("'"+fname+"'")))throw new Error(`${f}: 名前の文字で window[…] を入れ替える書き方があります（手で直してください）`);
 walk.ancestor(ast,{
  FunctionDeclaration(n,anc){if(n.id&&n.id.name===fname&&anc.length<=2)nodes.push({t:'decl',n})},
  VariableDeclarator(n){if(isName(n.init))nodes.push({t:'cap',n})},
  AssignmentExpression(n,anc){
   /* c204：X=f（宣言でない取り置き）も const X=f と同じ。f=X（前に取り置いた版に戻す）は、その版を呼ぶだけの層にする */
   if(!isName(n.left)){if(isName(n.right)&&n.left.type==='Identifier')nodes.push({t:'cap2',n});return}
   if(!loadTime(anc))throw new Error(`${f}: 使い中に入れ替える書き方があります（手で直してください）`);
   if(isName(n.right)){const p=anc[anc.length-2];nodes.push({t:'drop',n,stmt:p&&p.type==='ExpressionStatement'&&p.expression===n?p:null})}
   else if(/Function/.test(n.right.type))nodes.push({t:'layer',n});
   else if(n.right.type==='Identifier')nodes.push({t:'reset',n});
   else if(n.right.type==='MemberExpression'&&!n.right.computed)nodes.push({t:'reset2',n});
   else throw new Error(`${f}: 形の違う代入があります（手で直してください）`)}
 });
 nodes.sort((a,b)=>a.n.start-b.n.start);
 for(const x of nodes){
  if(x.t==='decl'){decls++;const n=x.n;edits.push({s:n.id.start,e:n.id.end,rep:`seikaBase_${fname}`});edits.push({s:n.end,e:n.end,rep:`;function ${fname}(...a){return seikaLayerCall(${JSON.stringify(fname)},this,a)}`});report.push(f+': 宣言')}
  else if(x.t==='cap'){lastCapture=x.n.id.name;edits.push({s:x.n.init.start,e:x.n.init.end,rep:`seikaLayerCurrent(${JSON.stringify(fname)})`})}
  else if(x.t==='layer'){const n=x.n;const id=f.replace(/\.js$/,"")+":"+(lastCapture||"");edits.push({s:n.start,e:n.end,rep:`seikaLayer(${JSON.stringify(fname)},${JSON.stringify(id)},${src.slice(n.right.start,n.right.end)})`});report.push(f+': 層 '+id);lastCapture=null}
  else if(x.t==='cap2'){lastCapture=x.n.left.name;edits.push({s:x.n.right.start,e:x.n.right.end,rep:`seikaLayerCurrent(${JSON.stringify(fname)})`})}
  else if(x.t==='reset'){const n=x.n,X=n.right.name;const id=f.replace(/\.js$/,"")+":reset:"+X;edits.push({s:n.start,e:n.end,rep:`seikaLayer(${JSON.stringify(fname)},${JSON.stringify(id)},${X})`});report.push(f+': 層 '+id);lastCapture=null}
  else if(x.t==='reset2'){const n=x.n,X=src.slice(n.right.start,n.right.end);const id=f.replace(/\.js$/,"")+":reset:"+X.replace(/^window\./,"");edits.push({s:n.start,e:n.end,rep:`seikaLayer(${JSON.stringify(fname)},${JSON.stringify(id)},${X})`});report.push(f+': 層 '+id);lastCapture=null}
  else if(x.t==='drop'){if(x.stmt)edits.push({s:x.stmt.start,e:x.stmt.end,rep:''});else edits.push({s:x.n.start,e:x.n.end,rep:'void 0'})}
 }
 if(!edits.length)continue;
 for(const e of edits.sort((a,b)=>b.s-a.s||b.e-a.e))src=src.slice(0,e.s)+e.rep+src.slice(e.e);
 fs.writeFileSync(file,src)}
if(decls!==1){console.error(`宣言が ${decls} 個です（1個のときだけ使えます）`);process.exit(1)}
console.log(report.join('\n'));
