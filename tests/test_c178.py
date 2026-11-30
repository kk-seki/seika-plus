"""c168：アカウント別の利用状況。見られる人だけメニューにボタンが出て、画面に最後に使った日・画面・操作の件数が出る。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C178Tests(unittest.TestCase):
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

    def test_flecon_on_qr_receive(self):
        page = self.open_app("worker")
        page.evaluate("()=>qrCreatePage()")
        page.locator("#qrContainerType").wait_for()
        opts = page.evaluate("()=>[...document.querySelectorAll('#qrContainerType option')].map(o=>o.value||o.textContent)")
        self.assertIn("フレコン", opts)
        page.select_option("#qrContainerType", "フレコン")
        page.wait_for_timeout(200)
        # 大型容器と同じ（基数で数える・重さは総重量）
        self.assertEqual(page.evaluate("()=>[qrIsLargeContainer('フレコン'),qrUnitForContainer('フレコン')]"), [True, "基"])
        self.assertIn("基", page.inner_text("#qrContainerFields"))

    def test_flecon_on_hq_direct(self):
        page = self.open_app("admin")
        self.assertIn("フレコン", page.evaluate("()=>window.c83Hq?.HQ_CONTAINERS||HQ_CONTAINERS"))
        self.assertIn("フレコン", page.evaluate("()=>window.c83Hq?.HQ_BIG_CONTAINERS||HQ_BIG_CONTAINERS"))


if __name__ == '__main__':
    unittest.main()
