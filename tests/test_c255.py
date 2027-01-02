"""c255：ダークモード・ライトモードで文字が見えにくい所を自動で直す。"""
import unittest
import test_c193 as _c

MEASURE = r"""(theme)=>{
 const parse=c=>{const m=String(c).match(/rgba?\(([^)]+)\)/);if(!m)return null;const p=m[1].split(/[ ,\/]+/).filter(Boolean).map(Number);return {r:p[0],g:p[1],b:p[2],a:p.length>3?p[3]:1}};
 const lum=c=>{const f=v=>{v/=255;return v<=0.03928?v/12.92:Math.pow((v+0.055)/1.055,2.4)};return 0.2126*f(c.r)+0.7152*f(c.g)+0.0722*f(c.b)};
 const mix=(top,bot)=>({r:top.r*top.a+bot.r*(1-top.a),g:top.g*top.a+bot.g*(1-top.a),b:top.b*top.a+bot.b*(1-top.a),a:1});
 const gradLayers=img=>{const out=[];let d=0,cur="";for(const ch of String(img)){if(ch==="(")d++;if(ch===")")d--;if(ch===","&&d===0){out.push(cur);cur="";continue}cur+=ch}if(cur.trim())out.push(cur);return out.map(l=>{const m=l.match(/rgba?\([^)]+\)/g);if(!m)return null;const cs=m.map(parse).filter(Boolean);if(!cs.length)return null;const s=cs.reduce((a,c)=>({r:a.r+c.r,g:a.g+c.g,b:a.b+c.b,a:a.a+c.a}),{r:0,g:0,b:0,a:0});return {r:s.r/cs.length,g:s.g/cs.length,b:s.b/cs.length,a:Math.min(1,s.a/cs.length)}}).filter(Boolean)};
 const bgOf=el=>{const layers=[];let e=el;while(e&&e.nodeType===1){const cs=getComputedStyle(e);let c=parse(cs.backgroundColor);const gs=cs.backgroundImage&&cs.backgroundImage!=='none'?gradLayers(cs.backgroundImage):[];
   for(const g of gs)if(g.a>0)layers.push(g);if(c&&c.a>0)layers.push(c);if(layers.length&&layers[layers.length-1].a>=0.99)break;e=e.parentElement}
   let base=theme==='dark'?{r:17,g:24,b:39,a:1}:{r:255,g:255,b:255,a:1};for(let i=layers.length-1;i>=0;i--)base=mix(layers[i],base);return base};
 const out=[];const seen=new Set();
 const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);let n;
 while((n=walker.nextNode())){const t=n.textContent.trim();if(!t)continue;const el=n.parentElement;if(!el||seen.has(el))continue;seen.add(el);
  if(el.closest('script,style,option,[hidden]'))continue;
  const r=el.getBoundingClientRect();if(r.width<1||r.height<1)continue;const cs=getComputedStyle(el);if(cs.visibility==='hidden'||cs.display==='none'||Number(cs.opacity)<0.1)continue;
  let hid=false;for(let e=el;e;e=e.parentElement){const s=getComputedStyle(e);if(s.display==='none'||Number(s.opacity)===0){hid=true;break}}if(hid)continue;
  let fg=parse(cs.color);if(!fg)continue;const bg=bgOf(el);if(fg.a<1)fg=mix(fg,bg);
  const L1=lum(fg),L2=lum(bg),ratio=(Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
  const size=parseFloat(cs.fontSize),bold=Number(cs.fontWeight)>=700,large=size>=24||(bold&&size>=18.6);
  const need=large?3:4.5;
  if(ratio<need){let sel=el.tagName.toLowerCase();if(el.id)sel+='#'+el.id;if(el.className&&typeof el.className==='string')sel+='.'+el.className.trim().split(/\s+/).join('.');
   const st=el.getAttribute('style')||'';const pst=(el.parentElement&&el.parentElement.getAttribute('style'))||'';
   out.push({text:t.slice(0,40),ratio:Math.round(ratio*100)/100,need,sel,style:st.slice(0,160),pstyle:pst.slice(0,120),fg:cs.color,bg:`rgb(${Math.round(bg.r)},${Math.round(bg.g)},${Math.round(bg.b)})`})}}
 return out}"""


class C255Tests(_c.C193Tests):
    def app(self, role="admin"):
        page = self.open_app(role)
        page.evaluate("()=>{window.alert=()=>{};window.confirm=()=>false}")
        return page

    def show(self, page, fn, theme):
        page.evaluate("(t)=>document.documentElement.setAttribute('data-theme',t)", theme)
        page.evaluate(f"()=>{{try{{const p={fn}();p&&p.catch&&p.catch(()=>{{}})}}catch(e){{}}}}")
        page.wait_for_timeout(500)
        return page.evaluate(MEASURE, theme)

    def test_screens_readable_in_both_modes(self):
        page = self.app("admin")
        for fn in ["home", "hqWorkTimePage", "v195RoleGuidePage", "qrCreatePage", "c83ViaPage", "wasteManagementPage", "qrLotListPage", "itemsPage"]:
            for theme in ["dark", "light"]:
                bad = self.show(page, fn, theme)
                self.assertEqual(bad, [], f"{fn} {theme}")

    def test_light_box_in_dark_and_restore_on_light(self):
        page = self.app("admin")
        page.evaluate("()=>{document.documentElement.setAttribute('data-theme','dark');pageShell('試し','',`<div id=\"box\" style=\"background:#fef9c3;padding:8px\"><b id=\"t\">大きさの見分け方</b></div><button id=\"o\" class=\"btn\" style=\"background:#f29112\">オレンジ</button><button id=\"g\" class=\"btn\" style=\"background:#14905b\">みどり</button><div class=\"pdfSheet\" style=\"background:#fff;color:#000\"><span id=\"p\">貼り紙</span></div>`)}")
        page.wait_for_timeout(400)
        self.assertEqual(page.evaluate(MEASURE, "dark"), [])
        self.assertIn("background-color", page.get_attribute("#box", "style"))     # 明るい箱は暗くした
        self.assertIn("rgb(15, 23, 42)", page.evaluate("()=>getComputedStyle(document.getElementById('o')).color"))  # 明るいボタンは黒い文字
        self.assertIn("linear-gradient", page.evaluate("()=>document.getElementById('g').style.backgroundImage"))   # 濃いボタンは少し濃く・白い文字
        self.assertIsNone(page.get_attribute("#p", "style"))                        # 貼り紙は変えない
        page.evaluate("()=>document.documentElement.setAttribute('data-theme','light')")
        page.wait_for_timeout(300)
        self.assertEqual(page.get_attribute("#box", "style"), "background:#fef9c3;padding:8px")   # 元に戻して測り直す
        self.assertEqual(page.evaluate(MEASURE, "light"), [])

    def test_fast_second_time(self):
        page = self.app("admin")
        self.show(page, "v195RoleGuidePage", "dark")
        ms = page.evaluate("()=>{const t=performance.now();c255Contrast.run();return performance.now()-t}")
        self.assertLess(ms, 30)


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C255Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
