"""c226：ログイン画面（キャッチコピー・線・所属ごとに折りたたんだ名前・前の人を覚える）。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C226Tests(unittest.TestCase):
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

    def open_login(self, last=None, save=None):
        page = self.open_app("worker")
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("""([l,sv])=>{localStorage.setItem(STORE+'_login_users_v188',JSON.stringify([['hirata','平田','管理者'],['hitomi','人見','青果社員'],['yoshida','吉田','仕入れ担当者'],
          ['sales_hamamatsu_junko','浜松','営業担当者'],['hq_a','本社A','本社 荷受け担当者'],['hq_b','本社B','本社社員'],['clerk_kase_yoko','加瀬','事務員'],['office_haga','芳賀','総務（閲覧）']]));
          if(l)localStorage.setItem(STORE+'_c226_last_user',l);else localStorage.removeItem(STORE+'_c226_last_user');
          if(sv!==null)localStorage.setItem(STORE+'_c226_save_user',sv);login()}""", [last, save])
        page.wait_for_selector("#c226Dept")
        page.wait_for_timeout(100)
        return page

    def opts(self, page, sel):
        return page.evaluate(f"()=>[...document.querySelectorAll('{sel} option')].filter(o=>o.value).map(o=>o.textContent)")

    def test_new_login(self):
        page = self.open_login()
        hero = page.inner_text(".opsLoginHero")
        self.assertIn("入荷から出荷まで", hero); self.assertIn("一本の線で。", hero); self.assertIn("現場の毎日を、ひとつに。", hero)
        self.assertNotIn("青果センターの毎日", hero)
        self.assertEqual(page.locator(".c226Flow .c226Row i").count(), 3)
        self.assertEqual(page.inner_text(".c226Lbl").split(), ["仕入れ", "加工", "出荷"])
        self.assertNotIn("廃棄", page.inner_text(".opsLoginScreen").replace(hero, ""))   # 下のボタンはない
        # 所属 → 氏名（desknet's と同じ順）
        self.assertEqual(self.opts(page, "#c226Dept"), ["石岡センター", "仕入れ・営業", "本社工場", "事務", "その他（閲覧のみ）"])
        self.assertTrue(page.evaluate("()=>document.getElementById('loginUser').disabled"))
        page.select_option("#c226Dept", "buy")
        page.wait_for_timeout(100)
        self.assertEqual(self.opts(page, "#loginUser"), ["吉田 智彦", "浜松 淳子"])
        page.select_option("#loginUser", "sales_hamamatsu_junko")
        page.wait_for_timeout(100)
        self.assertEqual(page.input_value("#loginUser"), "sales_hamamatsu_junko")
        self.assertTrue(page.is_checked("#c226SaveChk"))
        # ログインできたら覚える。チェックを外していたら覚えない
        page.evaluate("()=>c226AfterLogin('sales_hamamatsu_junko')")
        self.assertEqual(page.evaluate("()=>localStorage.getItem(STORE+'_c226_last_user')"), "sales_hamamatsu_junko")
        page.uncheck("#c226SaveChk")
        page.evaluate("()=>c226AfterLogin('sales_hamamatsu_junko')")
        self.assertIsNone(page.evaluate("()=>localStorage.getItem(STORE+'_c226_last_user')"))

    def test_remembers_last_user(self):
        page = self.open_login("hitomi")
        self.assertEqual(page.input_value("#c226Dept"), "isioka")
        self.assertEqual(page.input_value("#loginUser"), "hitomi")
        page.uncheck("#c226SaveChk")                # 保存しない設定なら、次から名前を入れない
        page.evaluate("()=>login()")
        page.wait_for_selector("#c226Dept")
        self.assertEqual(page.input_value("#loginUser"), "")
        self.assertFalse(page.is_checked("#c226SaveChk"))


if __name__ == '__main__':
    unittest.main()
