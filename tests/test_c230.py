"""c230：入庫入力の仕入先・単協名の候補（部分一致）が出なくなっていた不具合。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C230Tests(unittest.TestCase):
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

    def test_supplier_and_coop_suggestions(self):
        p = self.open_app("worker")
        p.evaluate("""()=>{__T.qr_party_names_v1280=[{kind:'supplier',name:'水戸中央',status:'active'},{kind:'supplier',name:'水戸大同',status:'active'},{kind:'supplier',name:'冨田農園',status:'active'},
          {kind:'cooperative',name:'JA水戸',status:'active'},{kind:'cooperative',name:'JAほこた',status:'active'},{kind:'cooperative',name:'消した単協',status:'deleted'}];__T.qr_lots=[]}""")
        p.evaluate("()=>qrCreatePage()")
        p.wait_for_selector("#qrSupplier")
        p.click("#qrSupplier"); p.keyboard.type("水戸")
        p.wait_for_function("()=>document.querySelectorAll('#qrSupplierList option').length>0", timeout=3000)
        self.assertEqual(sorted(p.evaluate("()=>[...document.querySelectorAll('#qrSupplierList option')].map(o=>o.value)")), ["水戸中央", "水戸大同"])
        p.click("#qrCooperativeName"); p.keyboard.type("JA")
        p.wait_for_function("()=>document.querySelectorAll('#qrCooperativeSuggestions [data-qr-coop]').length>0", timeout=3000)
        self.assertEqual(sorted(p.evaluate("()=>[...document.querySelectorAll('#qrCooperativeSuggestions [data-qr-coop]')].map(b=>b.dataset.qrCoop)")), ["JAほこた", "JA水戸"])
        # 候補を押すと入る
        # c232から画面に出るのは読み方つきの候補（#c232Sug_qrCooperativeName）。そちらを押して入る
        p.wait_for_selector("#c232Sug_qrCooperativeName [data-c232-name='JAほこた']", timeout=3000)
        p.locator("#c232Sug_qrCooperativeName [data-c232-name='JAほこた']").click()
        self.assertEqual(p.input_value("#qrCooperativeName"), "JAほこた")
        # 日本語入力（変換中）が終わったときにも候補が出る
        p.fill("#qrSupplier", "")
        p.evaluate("""()=>{const i=document.getElementById('qrSupplier');i.dispatchEvent(new CompositionEvent('compositionstart',{bubbles:true}));i.value='冨田';
          i.dispatchEvent(new Event('input',{bubbles:true}));i.dispatchEvent(new CompositionEvent('compositionend',{bubbles:true}))}""")
        p.wait_for_function("()=>[...document.querySelectorAll('#qrSupplierList option')].some(o=>o.value==='冨田農園')", timeout=3000)


if __name__ == '__main__':
    unittest.main()
