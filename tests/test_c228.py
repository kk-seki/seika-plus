"""c228：本社の月次まとめ。先に「作成済み」を記録してからファイルを保存する（iPhone で保存画面が開くと通信が切れるため）。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C228Tests(unittest.TestCase):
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

    def test_mark_before_write(self):
        page = self.open_app("admin")
        got = page.evaluate("""async()=>{const log=[];window.__h2.excelOut=async()=>{};
          const wbw=XLSX.writeFile;XLSX.writeFile=(wb,f)=>log.push('write:'+f);
          const rpc=callRpc;callRpc=async(n,a)=>{log.push('rpc:'+n);return {ok:true}};
          await c69HqExcel('2026-11');XLSX.writeFile=wbw;callRpc=rpc;return log}""")
        self.assertEqual(got[:2], ["rpc:hq_monthly_mark_created_v1690", "write:本社_月次まとめ_2026年11月.xlsx"])

    def test_write_even_if_mark_fails(self):
        page = self.open_app("admin")
        got = page.evaluate("""async()=>{const log=[];window.__h2.excelOut=async()=>{};window.alert=m=>log.push('alert');
          const wbw=XLSX.writeFile;XLSX.writeFile=(wb,f)=>log.push('write');
          const rpc=callRpc;callRpc=async()=>{throw new TypeError('Failed to fetch')};
          await c69HqExcel('2026-11');await new Promise(r=>setTimeout(r,1000));XLSX.writeFile=wbw;callRpc=rpc;return log}""")
        self.assertEqual(got, ["write", "alert"])


if __name__ == '__main__':
    unittest.main()
