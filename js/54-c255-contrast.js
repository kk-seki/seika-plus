/* c255：ダークモード・ライトモードで、文字が見えにくい所を自動で直す（平田さん 1/3）。
   ・画面を描いたあと、文字の色とうしろの色の差（コントラスト）を測り、足りない所だけ直す。
     基準：ふつうの文字 4.5、大きい文字（24px以上・太字は19px以上）3。
   ・ダークモードで白っぽい箱・表（明るい背景のまま文字だけ明るくなっていた）は、色合いを残して暗くする。
   ・色のボタンは、明るいボタンは黒い文字、濃いボタンは白い文字。白い文字で足りないときは、ボタンの色を少しだけ濃くする。
   ・ほかの文字は、色合いを残して明るく（ダーク）／暗く（ライト）して、基準に届くまで少しずつ変える。
   ・印刷・PDFの貼り紙（画面の外で作る）は変えない。モードを切りかえたら元に戻して測り直す。 */
(function(){
  "use strict";
  const SKIP=".pdfSheet,.hqPdfPage,.h2Page,.c84Page,.sheet,[data-c255-skip]";
  const DARK_BASE={r:17,g:24,b:39,a:1},LIGHT_BASE={r:255,g:255,b:255,a:1};
  const WHITE={r:255,g:255,b:255,a:1},INK={r:15,g:23,b:42,a:1};
  const NONE="__none__";
  const isDark=()=>document.documentElement.getAttribute("data-theme")==="dark";
  function parse(c){const m=String(c||"").match(/rgba?\(([^)]+)\)/);if(!m)return null;const p=m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);return{r:p[0],g:p[1],b:p[2],a:p.length>3?p[3]:1}}
  function lum(c){const f=v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)};return 0.2126*f(c.r)+0.7152*f(c.g)+0.0722*f(c.b)}
  function ratio(a,b){const x=lum(a),y=lum(b);return(Math.max(x,y)+0.05)/(Math.min(x,y)+0.05)}
  function over(top,bot){const a=top.a;return{r:top.r*a+bot.r*(1-a),g:top.g*a+bot.g*(1-a),b:top.b*a+bot.b*(1-a),a:1}}
  function mixTo(c,t,k){return{r:c.r+(t.r-c.r)*k,g:c.g+(t.g-c.g)*k,b:c.b+(t.b-c.b)*k,a:1}}
  function css(c){return`rgb(${Math.round(c.r)},${Math.round(c.g)},${Math.round(c.b)})`}
  /* 背景画像（グラデーション）は重なりごとに平均の色にする（上から順） */
  function gradLayers(img){const out=[];let depth=0,cur="";for(const ch of String(img)){if(ch==="(")depth++;if(ch===")")depth--;if(ch===","&&depth===0){out.push(cur);cur="";continue}cur+=ch}if(cur.trim())out.push(cur);
    return out.map(l=>{const m=l.match(/rgba?\([^)]+\)/g);if(!m)return null;const cs=m.map(parse).filter(Boolean);if(!cs.length)return null;
      const s=cs.reduce((a,c)=>({r:a.r+c.r,g:a.g+c.g,b:a.b+c.b,a:a.a+c.a}),{r:0,g:0,b:0,a:0});return{r:s.r/cs.length,g:s.g/cs.length,b:s.b/cs.length,a:Math.min(1,s.a/cs.length)}}).filter(Boolean)}
  /* うしろの色（重なりを合成）と、その色を持っているいちばん近い要素 */
  function backOf(el){
    const layers=[];let owner=null;
    for(let e=el;e&&e.nodeType===1;e=e.parentElement){
      const cs=getComputedStyle(e),c=parse(cs.backgroundColor),img=cs.backgroundImage,gs=img&&img!=="none"?gradLayers(img):[];
      if(gs.some(g=>g.a>0.3)||(c&&c.a>0.3)){if(!owner)owner=e}
      for(const g of gs)if(g.a>0)layers.push(g);if(c&&c.a>0)layers.push(c);
      if(layers.length&&layers[layers.length-1].a>=0.99)break;
    }
    let base=isDark()?DARK_BASE:LIGHT_BASE;for(let i=layers.length-1;i>=0;i--)base=over(layers[i],base);
    return{bg:base,owner};
  }
  function keep(el){if(!el.hasAttribute("data-c255"))el.setAttribute("data-c255",el.hasAttribute("style")?el.getAttribute("style"):NONE)}
  function restoreAll(){document.querySelectorAll("[data-c255]").forEach(el=>{const o=el.getAttribute("data-c255");if(o===NONE)el.removeAttribute("style");else el.setAttribute("style",o);el.removeAttribute("data-c255");el.removeAttribute("data-c255-dim")})}
  const isButton=e=>!!(e&&(e.tagName==="BUTTON"||e.classList.contains("btn")||e.getAttribute("role")==="button"));
  function need(cs){const size=parseFloat(cs.fontSize)||16,bold=(Number(cs.fontWeight)||400)>=700;return(size>=24||(bold&&size>=18.6))?3:4.5}
  function visible(el){if(!el.getClientRects().length)return false;const cs=getComputedStyle(el);if(cs.visibility==="hidden")return false;const r=el.getBoundingClientRect();return r.width>0&&r.height>0}
  function fixOne(el){
    const cs=getComputedStyle(el);let fg=parse(cs.color);if(!fg)return;
    const th=need(cs);let{bg,owner}=backOf(el);if(fg.a<1)fg=over(fg,bg);
    if(ratio(fg,bg)>=th)return;
    const dark=isDark();
    /* ダークで明るい箱・表：色合いを残して暗くする（ボタンは除く） */
    if(dark&&lum(bg)>0.4&&owner&&!isButton(owner)&&!owner.closest(SKIP)&&owner!==document.body&&owner!==document.documentElement){
      keep(owner);owner.style.setProperty("background-color",css(mixTo(bg,DARK_BASE,0.8)),"important");
      owner.style.setProperty("background-image","none","important");
      ({bg}=backOf(el));fg=parse(getComputedStyle(el).color);if(fg&&fg.a<1)fg=over(fg,bg);
      if(fg&&ratio(fg,bg)>=th)return;
    }
    if(!fg)return;
    keep(el);
    /* ボタン：明るいボタンは黒い文字。濃いボタンは白い文字で、足りなければボタンを少し濃くする */
    const btn=isButton(el)?el:isButton(owner)?owner:(owner===el&&lum(bg)<=0.3&&String(el.textContent||"").trim().length<=20)?el:null;  /* 色のついた小さい札（バッジ）もボタンと同じ */
    if(btn){
      if(lum(bg)>0.3){el.style.setProperty("color",css(INK),"important");return}
      el.style.setProperty("color",css(WHITE),"important");
      if(ratio(WHITE,bg)>=th)return;
      const bcs=getComputedStyle(btn),img=bcs.backgroundImage&&bcs.backgroundImage!=="none"?bcs.backgroundImage:"";
      if(btn.hasAttribute("data-c255-dim"))return;
      for(let a=0.05;a<=0.5;a+=0.05){if(ratio(WHITE,over({r:0,g:0,b:0,a},bg))>=th){
        keep(btn);btn.setAttribute("data-c255-dim","1");
        btn.style.setProperty("background-image",`linear-gradient(rgba(0,0,0,${a.toFixed(2)}),rgba(0,0,0,${a.toFixed(2)}))${img?","+img:""}`,"important");return}}
      return;
    }
    /* ほかの文字：色合いを残して、届くまで少しずつ */
    const target=lum(bg)<0.35?WHITE:INK;
    for(let k=0.1;k<=1.001;k+=0.1){const c=mixTo(fg,target,k);if(ratio(c,bg)>=th){el.style.setProperty("color",css(c),"important");return}}
    const other=target===WHITE?INK:WHITE;
    el.style.setProperty("color",css(ratio(target,bg)>=ratio(other,bg)?target:other),"important");
  }
  let checked=new WeakSet();  /* 一度測った文字は、描き直されるまで測らない（速さのため） */
  let busy=false;
  function run(){
    if(busy)return;busy=true;
    try{
      const app=document.getElementById("app");if(!app)return;
      const done=new Set(),walker=document.createTreeWalker(app,NodeFilter.SHOW_TEXT);let n,count=0;
      while((n=walker.nextNode())&&count<4000){
        if(!n.textContent.trim())continue;const el=n.parentElement;if(!el||done.has(el))continue;done.add(el);count++;
        if(el.closest("script,style,option,svg,"+SKIP))continue;
        if(checked.has(el)||!visible(el))continue;
        fixOne(el);checked.add(el);
      }
    }catch(_){}finally{busy=false}
  }
  let timer=0;
  function schedule(delay){clearTimeout(timer);timer=setTimeout(()=>{(window.requestAnimationFrame||setTimeout)(run)},delay==null?80:delay)}
  function start(){
    const app=document.getElementById("app");if(!app)return setTimeout(start,200);
    new MutationObserver(list=>{
      for(const m of list)if(m.type==="attributes"&&m.target.nodeType===1){checked.delete(m.target);m.target.querySelectorAll("*").forEach(e=>checked.delete(e))}  /* 選んだボタンの色が変わったときなど */
      schedule();
    }).observe(app,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:["class","open","hidden"]});
    new MutationObserver(()=>{restoreAll();checked=new WeakSet();schedule(0)}).observe(document.documentElement,{attributes:true,attributeFilter:["data-theme"]});
    /* 折りたたみを開いたとき・タブを切りかえたときも測り直す */
    document.addEventListener("click",()=>schedule(120),true);
    document.addEventListener("toggle",()=>schedule(0),true);
    schedule(0);
  }
  window.c255Contrast={run,restoreAll:()=>{restoreAll();checked=new WeakSet()},schedule,ratio:(a,b)=>ratio(parse(a),parse(b))};
  if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",start);else start();
})();
