"""c188：原料共有MTGの資料（Excel）のいちばん右の週を読み、市場動向・産地状況メモに出す。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C188Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h = type("Q", (SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(h, directory=str(ROOT)))
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/index.html"
        cls.pw = sync_playwright().start(); cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.srv.shutdown()

    def open_app(self, role="admin"):
        ctx = self.browser.new_context(service_workers="block", timezone_id="Asia/Tokyo")
        local = urlparse(self.url).netloc
        ctx.route("**/*", lambda r: r.continue_() if urlparse(r.request.url).netloc == local else r.abort())
        page = ctx.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.goto(self.url, wait_until="load")
        page.wait_for_function("()=>typeof qrCreatePage==='function'")
        page.wait_for_timeout(500)
        page.evaluate(MOCK, role)
        self.addCleanup(ctx.close)
        self.addCleanup(lambda: self.assertEqual(errs, []))
        return page

    def make_xlsx(self):
        import openpyxl, tempfile, os
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "週間"
        ws.append(["週間予想原料価格"]); ws.append(["各取引条件有り"]); ws.append([None])
        ws.append(["担当者", "商品名", "単位", "規格", "11月契約内容", None, None, None, "市場相場", "11/16～11/22", "11/20 原料共有ミーティング　トピック", "11/23～11/29", "11/30～12/6", "原料共有MTG　内容"])
        ws.append(["坂本", "小葱", "kg", "契約", None, None, None, None, None, 650, "古い週", 700, 890, "使用量増。\n今週から復活。"])
        ws.append([None, None, None, None, None, None, None, None, None, None, None, None, None, None])
        ws.append(["斉藤（大）", "大根", "kg", "葉付き", None, None, None, None, None, 60, None, 60, 58, "拡販あるのみ"])
        ws.append([None, None, "kg", "切り", None, None, None, None, None, 50, None, 50, 52, None])
        ws.append(["吉田", "グリーンカール", "箱", "契約", None, None, None, None, None, None, None, None, "k/300", "レタスの影響がどこまで及ぶか。"])
        ws.append([None, "小松菜", "kg", None, None, None, None, None, None, None, None, 240, "-", None])
        ws.append([None, "蓮根", "kg", None, None, None, None, None, None, None, None, None, None, None])
        ws.append(["関（宏）", __import__("datetime").datetime(2026, 11, 6), None, None, None, None, None, None, None, None, None, None, None, "#VALUE!"])
        path = os.path.join(tempfile.mkdtemp(), "週間予想原料価格26.11.30（MTG用）.xlsx"); wb.save(path)
        return path

    def test_parse_and_import_and_show(self):
        page = self.open_app("admin")
        path = self.make_xlsx()
        page.evaluate("()=>c188ImportPage()")
        page.locator("#c188File").wait_for()
        page.set_input_files("#c188File", path)
        page.locator("#c188Preview table").wait_for(timeout=15000)
        text = page.inner_text("#c188Preview")
        self.assertIn("12/2の原料共有MTG（11/30～12/6）・6品目", text)
        self.assertIn("890", text); self.assertNotIn("58／切り 52", text); self.assertIn("k/300", text)
        self.assertNotIn("古い週", text); self.assertIn("240（11/23～11/29）", text); self.assertIn("蓮根", text)
        sent = page.evaluate("""async()=>{const got=[];const base=callRpc;callRpc=async(n,a)=>{got.push([n,a]);if(n==='replace_market_mtg_v1199c188')return{ok:true,count:a.p_rows.length};
          if(n==='list_market_mtg_v1199c188')return got.filter(x=>x[0]==='replace_market_mtg_v1199c188').flatMap(x=>x[1].p_rows.map((r,i)=>({mtg_date:x[1].p_mtg_date,week_label:x[1].p_week,file_name:x[1].p_file,sort_no:i+1,buyer:r.buyer,src_name:r.name,spec:r.spec,price:r.price,topic:r.topic,imported_by_name:'平田'})));return base(n,a)}
          ;window.alert=()=>{};try{alert=window.alert}catch(_){};await c188Save();return got.filter(x=>x[0]==='replace_market_mtg_v1199c188').map(x=>x[1])}""")
        self.assertEqual(len(sent), 1)
        a = sent[0]
        self.assertEqual(a["p_mtg_date"], "2026-12-02")
        self.assertEqual(a["p_week"], "11/30～12/6")
        self.assertEqual([r["name"] for r in a["p_rows"]], ["小葱", "大根", "大根", "グリーンカール", "小松菜", "蓮根"])
        self.assertEqual(a["p_rows"][0]["topic"], "使用量増。\n今週から復活。")
        self.assertEqual(a["p_rows"][1]["buyer"], "斉藤（大）")
        # 大根の「切り」はカット大根として別に出し、価格は切りの価格・内容は同じ
        self.assertEqual([(r["spec"], r["price"], r["topic"]) for r in a["p_rows"][1:3]], [("葉付き", "58", "拡販あるのみ"), ("切り", "52", "拡販あるのみ")])
        page.wait_for_function("()=>!!document.getElementById('c188Top')", timeout=15000)
        top = page.inner_text("#c188Top")
        self.assertIn("原料共有MTG 12/2（11/30～12/6）", top)
        self.assertIn("6品目", top)
        # メモのカードが無い品目も「そのほかの品目」にカードで出る
        cards = page.evaluate("()=>[...document.querySelectorAll('#app section.card h2')].map(h=>h.textContent)")
        self.assertIn("蓮根", cards)
        # 週間価格の表に入っている品目だけを表の順に出す
        import re
        self.assertEqual([re.sub(r"（.*）$", "", c) for c in cards if not c.startswith("原料共有MTG")], ["小葱", "大根", "大根", "グリーンカール", "小松菜", "蓮根"])
        keys = page.evaluate("()=>[...document.querySelectorAll('#app section.card h2')].filter(h=>!h.closest('#c188Top')).map(h=>c188Key(h.textContent.replace(/（.*）$/,'')))")
        self.assertEqual(len(keys), 6)
        self.assertIn("今週のMTGの内容はありません。", page.inner_text("#app"))

    def test_keys_and_dates(self):
        page = self.open_app("worker")
        got = page.evaluate("()=>[c188Key('グリーンカール'),c188Key('リーフ'),c188Key('国産人参'),c188Key('大根','葉付き'),c188Key('ロメイン'),c188MtgDate('11/30～12/6',new Date(2026,11,2)),c188MtgDate('12/28～1/3',new Date(2027,0,2))]")
        self.assertEqual(got[0], got[1])
        self.assertEqual(got[2], "人参"); self.assertEqual(got[3], "葉付き大根")
        self.assertEqual(got[5], "2026-12-02"); self.assertEqual(got[6], "2026-12-30")
        # 青果社員は取り込めない
        self.assertFalse(page.evaluate("()=>c188CanImport()"))


if __name__ == '__main__':
    unittest.main()
