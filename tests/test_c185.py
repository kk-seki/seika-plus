"""c185：月次Excel・履歴管理で、3か月たって整理できる月（保管確認済み）は折りたたまずに出し、削除ボタンが見える。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C185Tests(unittest.TestCase):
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

    def test_purge_eligible_months_are_open(self):
        page = self.open_app("admin")
        res = page.evaluate("""()=>{const m=n=>{const d=new Date();const x=new Date(d.getFullYear(),d.getMonth()-n,1);return `${x.getFullYear()}-${String(x.getMonth()+1).padStart(2,'0')}`}
          const rows=[{target_month:m(4),status:'excel_saved'},{target_month:m(2),status:'excel_saved'},{target_month:m(5),status:'deleted'},{target_month:m(1),status:'excel_created'},{target_month:m(6),status:'excel_saved',purge_eligible:false}]
          const html=c75ArchiveList(rows,a=>`<i data-k="${a.target_month}"></i>`),box=document.createElement('div');box.innerHTML=html
          const open=[...box.children].filter(e=>e.tagName==='I').map(e=>e.dataset.k),folded=[...box.querySelectorAll('details i')].map(e=>e.dataset.k)
          return {open,folded,want:{four:m(4),two:m(2),five:m(5),one:m(1),six:m(6)}}}""")
        w = res["want"]
        self.assertEqual(sorted(res["open"]), sorted([w["four"], w["one"]]))
        self.assertEqual(sorted(res["folded"]), sorted([w["two"], w["five"], w["six"]]))
        # ホームのお知らせと同じ条件（4か月前の月から整理できる）
        self.assertTrue(page.evaluate("(k)=>v1101Deletable(k)", w["four"]))
        self.assertFalse(page.evaluate("(k)=>v1101Deletable(k)", w["two"]))
        # 管理者でなければ削除できないので折りたたむ
        page.evaluate("()=>{window.__ca=canAdmin;canAdmin=()=>false}")
        self.assertFalse(page.evaluate("(k)=>!c75ArchiveDone({target_month:k,status:'excel_saved'})", w["four"]))


if __name__ == '__main__':
    unittest.main()
