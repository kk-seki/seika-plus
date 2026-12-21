"""c243：ホームとQRホームを1回で出す（あとから少しずつ出て画面が動かない）。押したボタンが直前に動いたら、その押しは無視する。"""
import unittest
import test_c193 as _c

TIMELINE = r"""async (k)=>{
  const st=window.setTimeout,log=[];let t0=0,app=null;
  const mo=new MutationObserver(l=>{for(const m of l)if([...m.addedNodes].some(n=>n.nodeType===1)||[...m.removedNodes].some(n=>n.nodeType===1))log.push(Math.round(performance.now()-t0))});
  mo.observe(document.body,{childList:true,subtree:true});
  const cr=window.callRpc;window.callRpc=async(n,a)=>{await new Promise(r=>st(r,300));return cr(n,a)};
  t0=performance.now();await eval(k);await new Promise(r=>st(r,1500));mo.disconnect();window.callRpc=cr;
  return {log,renders:0}}"""


QOK = """()=>{const b=callRpc;callRpc=async(n,a)=>n==='list_my_unacknowledged_low_quality_evaluations_v1103'?{ok:true,evaluations:[{id:1},{id:2}]}:b(n,a)}"""


class C243Tests(_c.C193Tests):
    def open_app(self, role="admin"):
        page = super().open_app(role)
        page.evaluate(QOK)
        return page

    def count_renders(self, page, k):
        return page.evaluate("""async(k)=>{const app=document.getElementById('app');let n=0;const mo=new MutationObserver(l=>{for(const m of l)if(m.target===app)n++});
          mo.observe(app,{childList:true});await eval(k);await new Promise(r=>setTimeout(r,1500));mo.disconnect();return n}""", k)

    def test_home_renders_once(self):
        for role in ["admin", "worker"]:
            page = self.open_app(role)
            page.evaluate("()=>home()"); page.wait_for_timeout(1500)   # 1回目でQR在庫を覚える
            self.assertEqual(self.count_renders(page, "home()"), 1, role)
            self.assertEqual(self.count_renders(page, "qrHome()"), 1, role)
            self.assertEqual(self.count_renders(page, "home()"), 1, role)

    def test_nothing_pops_in_late(self):
        """2回目以降：通信を待ってから画面のかたちが変わらない（遅い通信でも、最初の描画のあと 50ms 以降の変化なし）"""
        page = self.open_app("admin")
        for k in ["home()", "qrHome()", "home()"]:
            page.evaluate(k); page.wait_for_timeout(1500)
        for k in ["qrHome()", "home()"]:
            r = page.evaluate(TIMELINE, k)
            late = [t for t in r["log"] if t > 50]
            self.assertEqual(late, [], f"{k} で後から変わった：{r['log']}")

    def test_quality_count_remembered(self):
        page = self.open_app("admin")
        page.evaluate("()=>home()"); page.wait_for_timeout(1000)
        page.evaluate("""()=>{const b=callRpc;callRpc=async(n,a)=>n==='list_my_unacknowledged_low_quality_evaluations_v1103'?new Promise(()=>{}):b(n,a)}""")
        page.evaluate("()=>qrHome()"); page.wait_for_timeout(300)
        page.evaluate("()=>home()")
        txt = page.inner_text("#v1143TodayTasks")
        self.assertNotIn("確認中", txt)
        self.assertIn("未確認の低評価", txt)

    def test_tap_guard(self):
        page = self.open_app("admin")
        page.evaluate("()=>{window.SEIKA_TAP_GUARD_MS=400;window.__hit=[];window.c243A=()=>__hit.push('A');window.c243B=()=>__hit.push('B')}")
        page.evaluate("""()=>{const app=document.getElementById('app');app.innerHTML='<div id="top"></div><button id="bA" style="display:block;height:60px;width:200px" data-seika-click-action="c243A" data-seika-click-args="%5B%5D">A</button><button id="bB" style="display:block;height:60px;width:200px" data-seika-click-action="c243B" data-seika-click-args="%5B%5D">B</button>'}""")
        page.wait_for_timeout(500)
        page.mouse.click(50, page.evaluate("()=>document.getElementById('bA').getBoundingClientRect().top+30"))
        self.assertEqual(page.evaluate("()=>__hit"), ["A"])
        # 上に表示が増えてボタンがずれた直後に押すと、無視される
        page.evaluate("()=>document.getElementById('top').insertAdjacentHTML('beforeend','<div style=\"height:60px\">お知らせ</div>')")
        y = page.evaluate("()=>document.getElementById('bA').getBoundingClientRect().top+30")
        page.mouse.click(50, y)
        self.assertEqual(page.evaluate("()=>__hit"), ["A"])
        # 少し待てば押せる
        page.wait_for_timeout(500)
        page.mouse.click(50, y)
        self.assertEqual(page.evaluate("()=>__hit"), ["A", "A"])
        # 下に増えても、上のボタンは動かないので押せる
        page.evaluate("()=>document.getElementById('app').insertAdjacentHTML('beforeend','<div>下のお知らせ</div>')")
        page.mouse.click(50, y)
        self.assertEqual(page.evaluate("()=>__hit"), ["A", "A", "A"])
        # 画面が切り替わった直後のボタンも、0.4秒は押せない
        page.evaluate("""()=>{document.getElementById('app').innerHTML='<button id="bC" style="display:block;height:60px;width:200px" data-seika-click-action="c243B" data-seika-click-args="%5B%5D">C</button>'}""")
        page.mouse.click(50, page.evaluate("()=>document.getElementById('bC').getBoundingClientRect().top+30"))
        self.assertEqual(page.evaluate("()=>__hit"), ["A", "A", "A"])

for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C243Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
