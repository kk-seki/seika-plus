"""c191：本番のSQLの実行記録。アプリが必要とする番号に記録が無ければ、管理者のホームに知らせる。"""
import functools, re, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C191Tests(unittest.TestCase):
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

    def test_sql_numbers_and_mark_lines(self):
        import re
        files = sorted(p.name for p in (ROOT / 'db').glob('[0-9][0-9][0-9]_*.sql'))
        nums = [f[:3] for f in files if f[:3] != '000']
        self.assertEqual(len(nums), len(set(nums)), "同じ番号のSQLがあります")
        self.assertEqual(nums, [f"{i:03d}" for i in range(1, len(nums) + 1)], "番号がとんでいます")
        js = (ROOT / 'js/43-c191-sql-check.js').read_text(encoding='utf-8')
        latest = re.search(r'SEIKA_SQL_LATEST="(\d{3})"', js).group(1)
        self.assertEqual(latest, nums[-1], "SEIKA_SQL_LATEST を いちばん新しいSQLの番号にしてください")
        for f in files:
            if f[:3] >= '086':
                body = (ROOT / 'db' / f).read_text(encoding='utf-8')
                self.assertIn(f"seika_mark_sql_applied('{f[:3]}', '{f}')", body, f"{f} の最後に実行記録の1行を入れてください")

    def test_admin_check_and_notice(self):
        page = self.open_app("admin")
        got = page.evaluate("""async()=>{const base=callRpc;let calls=0;callRpc=async(n,a)=>{if(n==='seika_sql_applied_list'){calls++;return Array.from({length:85},(_,i)=>({no:String(i+1).padStart(3,'0')}))}return base(n,a)};
          c191Missing=null;const m1=await c191Check();const m2=await c191Check();callRpc=base;return {m1,m2,calls,html:c191Html(m1)}}""")
        latest = int(re.search(r'SEIKA_SQL_LATEST="(\d{3})"', (ROOT / 'js/43-c191-sql-check.js').read_text(encoding='utf-8')).group(1))
        self.assertEqual(got["m1"], [f"{i:03d}" for i in range(86, latest + 1)])
        self.assertEqual(got["calls"], 1)
        self.assertIn(f"まだ本番で実行していないSQLがあります（{latest - 85}件）", got["html"])
        self.assertIn(f"{latest - 1:03d}・{latest:03d}", got["html"])  # いちばん新しい番号まで出る（多いときは新しい8件）
        self.assertEqual(page.evaluate("()=>c191Html([])"), "")
        # 平田以外の管理者（サーバーが hidden を返す）・読めないときは何も出さない
        for ret in ("{ok:false,hidden:true}", "(()=>{throw new Error('x')})()"):
            none = page.evaluate("async()=>{const base=callRpc;callRpc=async(n,a)=>{if(n==='seika_sql_applied_list')return %s;return base(n,a)};c191Missing=null;const m=await c191Check();callRpc=base;return m}" % ret)
            self.assertEqual(none, [])
        ok = page.evaluate("()=>c191MissingFrom(Array.from({length:Number(SEIKA_SQL_LATEST)},(_,i)=>String(i+1).padStart(3,'0')))")
        self.assertEqual(ok, [])
        # 管理者のホームのお知らせ（c69AdminNotice）に入っている
        src = (ROOT / 'js/10-c69-honsha-management.js').read_text(encoding='utf-8')
        self.assertIn('sqlHtml=c191Html(await c191Check())', src)
        self.assertIn('box.innerHTML=sqlHtml+html', src)

    def test_worker_no_check(self):
        page = self.open_app("worker")
        calls = page.evaluate("""async()=>{const base=callRpc;let c=0;callRpc=async(n,a)=>{if(n==='seika_sql_applied_list')c++;return base(n,a)};c191Missing=null;document.getElementById('c69AdminNotice')?.remove();home();await new Promise(r=>setTimeout(r,1200));callRpc=base;return c}""")
        self.assertEqual(calls, 0)


if __name__ == '__main__':
    unittest.main()
