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

    def open_login(self, last=None):
        page = self.open_app("worker")
        page.set_viewport_size({"width": 390, "height": 844})
        page.evaluate("""l=>{localStorage.setItem(STORE+'_login_users_v188',JSON.stringify([['hirata','平田','管理者'],['hitomi','人見','青果社員'],['yoshida','吉田','仕入れ担当者'],
          ['sales_hamamatsu_junko','浜松','営業担当者'],['hq_a','本社A','本社 荷受け担当者'],['hq_b','本社B','本社社員'],['clerk_kase_yoko','加瀬','事務員'],['office_haga','芳賀','総務（閲覧）']]));
          if(l)localStorage.setItem(STORE+'_c226_last_user',l);else localStorage.removeItem(STORE+'_c226_last_user');login()}""", last)
        page.wait_for_selector("#c226Chosen")
        page.wait_for_timeout(100)
        return page

    def test_new_login(self):
        page = self.open_login()
        hero = page.inner_text(".opsLoginHero")
        self.assertIn("入荷から出荷まで", hero); self.assertIn("一本の線で。", hero); self.assertIn("現場の毎日を、ひとつに。", hero)
        self.assertNotIn("青果センターの毎日", hero)
        self.assertEqual(page.locator(".c226Flow .c226Row i").count(), 3)
        self.assertEqual(page.inner_text(".c226Lbl").split(), ["仕入れ", "加工", "出荷"])
        self.assertNotIn("廃棄", page.inner_text(".opsLoginScreen").replace(hero, ""))   # 下のボタンはない
        # 前の人がいないので、所属が折りたたまれて並ぶ
        self.assertTrue(page.is_visible("#c226Picker"))
        depts = page.evaluate("()=>[...document.querySelectorAll('#c226Picker details')].map(d=>[d.querySelector('summary').innerText.replace(/\\s+/g,''),d.open,[...d.querySelectorAll('[data-c226-id]')].map(b=>b.textContent)])")
        self.assertEqual(depts[0][0], "石岡センター4人")
        self.assertEqual([d[0] for d in depts], ["石岡センター4人", "仕入れ・営業2人", "本社工場2人", "事務2人", "その他（閲覧のみ）1人"])
        self.assertTrue(all(not d[1] for d in depts))
        self.assertEqual(depts[1][2], ["吉田 智彦", "浜松 淳子"])
        page.locator("#c226Picker summary", has_text="仕入れ・営業").click()
        page.locator("#c226Picker button", has_text="浜松 淳子").click()
        page.wait_for_timeout(100)
        self.assertEqual(page.input_value("#loginUser"), "sales_hamamatsu_junko")
        self.assertFalse(page.is_visible("#c226Picker"))
        self.assertIn("浜松 淳子", page.inner_text("#c226Chosen"))
        # 名前を変える
        page.click("#c226Chosen button")
        self.assertTrue(page.is_visible("#c226Picker"))

    def test_remembers_last_user(self):
        page = self.open_login("hitomi")
        self.assertEqual(page.input_value("#loginUser"), "hitomi")
        self.assertIn("人見 和之", page.inner_text("#c226Chosen"))
        self.assertFalse(page.is_visible("#c226Picker"))


if __name__ == '__main__':
    unittest.main()
