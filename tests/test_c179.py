"""c179：フレコンは通常ロット（数量×量目・単位は袋）。量目が少ない半端は別ロット（別QR）で同時に登録できる。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C179Tests(unittest.TestCase):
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

    def test_flecon_is_normal_lot_with_half_rows(self):
        page = self.open_app("worker")
        page.evaluate("()=>qrCreatePage()")
        page.locator("#qrContainerType").wait_for()
        page.select_option("#qrContainerType", "フレコン")
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate("()=>[qrIsLargeContainer('フレコン'),qrUnitForContainer('フレコン'),qrLotManageType('フレコン')]"), [False, "袋", "normal"])
        self.assertEqual(page.input_value("#qrUnit"), "袋")
        self.assertEqual(page.locator("#qrPackWeight").count(), 1)
        self.assertEqual(page.locator("#qrTotalWeight").count(), 0)
        self.assertEqual(page.locator("#c179HalfRows .c179HalfRow").count(), 1)
        page.click("#c179Half button")
        self.assertEqual(page.locator("#c179HalfRows .c179HalfRow").count(), 2)
        # 空欄の行は無視、入れた行だけ読む
        page.locator(".c179HalfQty").nth(0).fill("1"); page.locator(".c179HalfWeight").nth(0).fill("600")
        self.assertEqual(page.evaluate("()=>c179ReadHalves('1000kg')"), [{"qty": 1, "weight": 600}])
        # 量目が決まった量目以上なら止める
        page.evaluate("()=>{window.__m=[];window.alert=m=>window.__m.push(String(m));try{alert=window.alert}catch(_){}}")
        page.locator(".c179HalfWeight").nth(0).fill("1000")
        self.assertIsNone(page.evaluate("()=>c179ReadHalves('1000kg')"))
        page.locator(".c179HalfWeight").nth(0).fill("")
        self.assertIsNone(page.evaluate("()=>c179ReadHalves('1000kg')"))
        msgs = page.evaluate("()=>window.__m")
        self.assertEqual(len(msgs), 2)
        self.assertIn("決まった量目", msgs[0])
        # ほかの荷姿には半端の欄は出ない・大型容器は今まで通り
        page.select_option("#qrContainerType", "ダンボール"); page.wait_for_timeout(200)
        self.assertEqual(page.locator("#c179Half").count(), 0)
        self.assertTrue(page.evaluate("()=>qrIsLargeContainer('パレテーナ')"))
        hq = (ROOT / 'js/04-honsha.js').read_text(encoding='utf-8')
        self.assertIn('"パレテーナ","フレコン","紙袋"', hq)
        self.assertIn('HQ_BIG_CONTAINERS=["網コンテナ","鉄コンテナ","パレテーナ"]', hq)

    def test_half_lots_are_created_and_print_buttons_shown(self):
        page = self.open_app("worker")
        rows = page.evaluate("""async()=>{const sent=[];const base=callRpc;callRpc=async(n,a)=>{if(n==='create_qr_lot_v185'){sent.push(a.p_lot);return{ok:true}}return base(n,a)}
          ;const main={qr_key:'QRMAIN',lot_no:'じゃが-1',item_name:'じゃが芋',received_date:'2026-11-30',received_qty:10,current_qty:10,unit:'袋',container_type:'フレコン',lot_manage_type:'normal',pack_weight:'1000kg',memo:'男爵',supplier:'A'}
          ;await c179CreateHalves(main,[{qty:1,weight:600},{qty:2,weight:450}]);callRpc=base;return sent}""")
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["received_qty"] for r in rows], [1, 2])
        self.assertEqual([r["current_qty"] for r in rows], [1, 2])
        self.assertEqual([r["pack_weight"] for r in rows], ["600kg", "450kg"])
        self.assertTrue(all(r["container_type"] == "フレコン" and r["unit"] == "袋" and r["supplier"] == "A" for r in rows))
        self.assertTrue(all(r["qr_key"] != "QRMAIN" and r["qr_key"].startswith("QR") for r in rows))
        self.assertNotEqual(rows[0]["qr_key"], rows[1]["qr_key"])
        self.assertIn("半端（じゃが-1と同時入荷）", rows[0]["memo"])
        self.assertTrue(rows[0]["memo"].startswith("男爵"))
        page.evaluate("()=>v1111ShowQrPdfPanel('品質評価を登録しました。','ok','blob:x','a.pdf')")
        text = page.inner_text("#v1111QrPdfOverlay")
        self.assertIn("半端 1袋・600kg の貼り紙を作る", text)
        self.assertIn("半端 2袋・450kg の貼り紙を作る", text)
        # 半端がない入庫のあとは出ない
        page.evaluate("async()=>{await c179CreateHalves({},[]);v1111ShowQrPdfPanel('x','ok','','')}")
        self.assertEqual(page.locator("#c179HalfPrint").count(), 0)


if __name__ == '__main__':
    unittest.main()
