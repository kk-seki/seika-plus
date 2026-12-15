"""c232：箱・伝票の写真から仕入先・単協名を読み取る／読み方（ひらがな・ローマ字）で候補を出す。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C232Tests(unittest.TestCase):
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

    SETUP = """()=>{__T.qr_party_names_v1280=[{kind:'supplier',name:'水戸中央',status:'active',reading:'みとちゅうおう'},{kind:'supplier',name:'冨田農園',status:'active',reading:'とみたのうえん'},
        {kind:'supplier',name:'ひのでや',status:'active',reading:''},{kind:'cooperative',name:'JAほこた',status:'active',reading:'じぇいえーほこた'},{kind:'cooperative',name:'JA水戸',status:'active',reading:'じぇいえーみと'}];__T.qr_lots=[];
      window.__ai=[];c165Ai=async(a,p)=>{__ai.push(a);if(a==='readings')return {ok:true,filled:1};
        return {ok:true,supplier:{text:'冨田農園',reading:'とみたのうえん',match:'冨田農園'},cooperative:{text:'JA北つくば',reading:'じぇいえーきたつくば',match:''},origin:{text:'茨城県',reading:'いばらきけん'},item:{text:'キャベツ',reading:'きゃべつ'},note:''}}}"""

    def test_romaji(self):
        p = self.open_app("worker")
        self.assertEqual(p.evaluate("()=>[c232Roma('みとちゅうおう'),c232Roma('とみたのうえん'),c232Roma('じぇいえーほこた'),c232Roma('ほっかいどう')]"),
                         ["mitochuuou", "tomitanouen", "ja hokota", "hokkaidou"])

    def test_reading_search(self):
        p = self.open_app("worker")
        p.evaluate(self.SETUP)
        p.evaluate("()=>qrCreatePage()"); p.wait_for_selector("#qrSupplier")
        for q, want in [("mito", ["水戸中央"]), ("tomita", ["冨田農園"]), ("みと", ["水戸中央"]), ("トミタ", ["冨田農園"]), ("水戸", ["水戸中央"])]:
            p.fill("#qrSupplier", q)
            p.wait_for_function("w=>{const b=document.querySelector('#c232Sug_qrSupplier [data-c232-name]');return b&&b.dataset.c232Name===w}", arg=want[0], timeout=3000)
            got = p.evaluate("()=>[...document.querySelectorAll('#c232Sug_qrSupplier [data-c232-name]')].map(b=>b.dataset.c232Name)")
            self.assertEqual(got, want, q)
        self.assertIn("みとちゅうおう / mitochuuou", p.inner_text("#c232Sug_qrSupplier"))
        p.locator("#c232Sug_qrSupplier button").first.click()
        self.assertEqual(p.input_value("#qrSupplier"), "水戸中央")
        # 単協名もローマ字で
        p.fill("#qrCooperativeName", "hokota")
        p.wait_for_function("()=>document.querySelectorAll('#c232Sug_qrCooperativeName [data-c232-name]').length>0", timeout=3000)
        self.assertEqual(p.evaluate("()=>[...document.querySelectorAll('#c232Sug_qrCooperativeName [data-c232-name]')].map(b=>b.dataset.c232Name)"), ["JAほこた"])
        # 読み方が空のものがあるので、AIに読み方を頼む（1日1回）
        self.assertIn("readings", p.evaluate("()=>__ai"))

    def test_read_label(self):
        p = self.open_app("worker")
        p.evaluate(self.SETUP)
        p.evaluate("()=>qrCreatePage()"); p.wait_for_selector("#c232ReadBtn")
        p.evaluate("()=>c232Read(new File([Uint8Array.from(atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='),c=>c.charCodeAt(0))],'a.png',{type:'image/png'}))")
        p.wait_for_selector("text=読み取った結果")
        text = p.inner_text("#c232Read")
        self.assertIn("とみたのうえん / tomitanouen", text)
        self.assertIn("冨田農園（登録済み）を入れる", text)
        self.assertIn("読み取ったとおり「JA北つくば」を入れる", text)   # 初めての名前もそのまま入れられる
        p.click("text=冨田農園（登録済み）を入れる")
        p.click("text=読み取ったとおり「JA北つくば」を入れる")
        p.click("text=読み取ったとおり「茨城県」を入れる")
        self.assertEqual([p.input_value("#qrSupplier"), p.input_value("#qrCooperativeName")], ["冨田農園", "JA北つくば"])
        self.assertTrue(p.input_value("#qrOrigin").startswith("茨城"))

    def test_not_for_buyer(self):
        p = self.open_app("buyer")
        p.evaluate(self.SETUP)
        p.evaluate("()=>qrCreatePage()")
        p.wait_for_timeout(500)
        self.assertEqual(p.locator("#c232ReadBtn").count(), 0)


if __name__ == '__main__':
    unittest.main()
