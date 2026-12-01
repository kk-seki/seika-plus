"""c184：QR入庫の品目は正式名だけ（別名は出さない）。じゃが芋は1つにまとめ、選ぶと品種の欄が開く（よく入る品種が上）。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C184Tests(unittest.TestCase):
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

    def test_item_list_and_potato_box(self):
        page = self.open_app("worker")
        page.evaluate("""()=>{const add=[{name:'茄子',aliases:['なす','ナス']},{name:'長茄子',aliases:[]},{name:'しめじ',aliases:['シメジ']},{name:'青梗菜',aliases:['チンゲン菜']}]
          ;for(const r of add)if(!db.qrManagedItems.some(x=>x.name===r.name))db.qrManagedItems.push({...r,id:'t_'+r.name,group:'',active:true})
          ;const g=db.qrManagedItems.find(x=>x.name==='グリーンリーフ');if(g)g.aliases=['グリーンカール','リーフレタス','リーフ'];const sn=db.qrManagedItems.find(x=>x.name==='サニーレタス');if(sn)sn.aliases=['サニー']}""")
        page.evaluate("()=>qrCreatePage()")
        page.locator("#qrItemName").wait_for()
        page.wait_for_timeout(200)
        opts = page.evaluate("()=>[...document.querySelectorAll('#qrItemName option')].map(o=>o.value)")
        for official in ("グリーンリーフ", "しめじ", "茄子", "長茄子", "サニーレタス", "青梗菜"):
            self.assertIn(official, opts)
        for alias in ("リーフ", "グリーンカール", "リーフレタス", "シメジ", "ナス", "なす", "サニー", "チンゲン菜"):
            self.assertNotIn(alias, opts)
        for variety in ("男爵", "トヨシロ", "メークイン"):
            self.assertNotIn(variety, opts)
        self.assertEqual(page.locator("#qrItemName optgroup").count(), 0)
        self.assertIn("__c184_potato__", opts)
        self.assertEqual(page.evaluate("()=>[qrCanonicalNewLotItemName('ナス'),qrCanonicalNewLotItemName('シメジ'),qrCanonicalNewLotItemName('リーフ'),qrCanonicalNewLotItemName('男爵'),qrCanonicalNewLotItemName('長茄子')]"), ["茄子", "しめじ", "グリーンリーフ", "男爵", "長茄子"])
        # じゃが芋を選ぶと品種の欄が開く。よく入る品種が上
        page.evaluate("()=>{c184PotatoUse={[qrNormalizeName('とうや')]:23,[qrNormalizeName('トヨシロ')]:12}}")
        page.select_option("#qrItemName", "__c184_potato__")
        page.locator("#c184Potato").wait_for()
        vs = page.evaluate("()=>[...document.querySelectorAll('#c184Potato option')].map(o=>o.value).filter(Boolean)")
        self.assertEqual(vs[:3], ["とうや", "トヨシロ", "男爵"])
        self.assertIn("（この1年 23件）", page.inner_text("#c184Potato"))
        # 品種を選ぶと品目がその品種になる
        page.select_option("#c184Potato", "トヨシロ")
        self.assertEqual(page.input_value("#qrItemName"), "トヨシロ")
        self.assertEqual(page.locator("#c184PotatoBox").count(), 1)
        # ほかの品目を選ぶと品種の欄は閉じる
        page.select_option("#qrItemName", "茄子")
        self.assertEqual(page.locator("#c184PotatoBox").count(), 0)
        self.assertEqual(page.locator("#qrItemName option[data-c184-variety]").count(), 0)

    def test_save_without_variety_asks(self):
        page = self.open_app("worker")
        page.evaluate("()=>qrCreatePage()")
        page.locator("#qrItemName").wait_for()
        page.evaluate("()=>{window.__m=[];window.alert=m=>window.__m.push(String(m));try{alert=window.alert}catch(_){}}")
        page.select_option("#qrItemName", "__c184_potato__")
        page.evaluate("()=>qrSaveLotBase()")
        self.assertIn("じゃが芋の品種を選んでください", page.evaluate("()=>window.__m.join('|')"))


if __name__ == '__main__':
    unittest.main()
