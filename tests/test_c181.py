"""c181：Excel・PDFの部品は起動のときに読まず、あとから読む。読み終わる前に押したボタンは、読み終わってから動く。"""
import functools, threading, time, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


class C181Tests(unittest.TestCase):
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

    def open_app(self, delay_vendor=0.0):
        ctx = self.browser.new_context(service_workers="block")
        ctx.add_init_script("Object.defineProperty(Navigator.prototype,'webdriver',{get:()=>false})")
        local = urlparse(self.url).netloc
        def route(r):
            u = urlparse(r.request.url)
            if u.netloc != local:
                return r.abort()
            if delay_vendor and '/vendor/' in u.path and 'html5-qrcode' not in u.path:
                time.sleep(delay_vendor)
            return r.continue_()
        ctx.route("**/*", route)
        page = ctx.new_page(); errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        self.addCleanup(ctx.close)
        self.addCleanup(lambda: self.assertEqual(errs, []))
        return page

    def test_vendors_not_loaded_at_start_then_loaded(self):
        page = self.open_app()
        page.goto(self.url, wait_until="domcontentloaded")
        html = (ROOT / 'index.html').read_text(encoding='utf-8')
        for name in ('xlsx-js-style', 'exceljs', 'html2canvas', 'jspdf'):
            self.assertNotIn(f'vendor/{name}', html)
        self.assertIn('vendor/html5-qrcode', html)
        self.assertEqual(page.evaluate("()=>typeof Html5Qrcode"), "function")
        self.assertEqual(page.locator("script[src*='vendor/']:not([data-seika-vendor])").count(), 1)
        page.wait_for_function("()=>seikaVendorsReady()", timeout=15000)
        self.assertEqual(page.evaluate("()=>[typeof XLSX.utils.book_new,typeof ExcelJS.Workbook,typeof html2canvas,typeof window.jspdf.jsPDF]"),
                         ["function", "function", "function", "function"])

    def test_click_before_loaded_waits_for_vendors(self):
        page = self.open_app(delay_vendor=0.4)
        page.goto(self.url, wait_until="domcontentloaded")
        page.evaluate("""()=>{window.c181T=()=>{window.__r=[typeof XLSX,typeof window.jspdf]};
          const b=document.createElement('button');b.id='c181b';b.setAttribute('data-seika-click-action','c181T');b.setAttribute('data-seika-click-args','%5B%5D');document.body.appendChild(b)}""")
        self.assertFalse(page.evaluate("()=>seikaVendorsReady()"))
        page.evaluate("()=>document.getElementById('c181b').click()")
        page.wait_for_function("()=>!!window.__r", timeout=15000)
        self.assertEqual(page.evaluate("()=>window.__r"), ["object", "object"])

    def test_webdriver_loads_vendors_up_front(self):
        ctx = self.browser.new_context(service_workers="block")
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto(self.url, wait_until="domcontentloaded")
        self.assertTrue(page.evaluate("()=>seikaVendorsReady()"))


if __name__ == '__main__':
    unittest.main()
