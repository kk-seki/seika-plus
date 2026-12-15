"""c231：棚卸しの記入票。規格別ロットは品目で用紙をまとめ、規格は列で分かるようにする。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C231Tests(unittest.TestCase):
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

    def test_sheet_grouped_by_item(self):
        p = self.open_app("worker")
        got = p.evaluate("""()=>{const line=(lot,item,grade,qty)=>({lotNo:lot,itemName:grade?item+'（'+grade+'）':item,grade:grade||undefined,receivedDate:'2026-12-14',containerType:'ダンボール',packWeight:5,supplier:'水戸中央',unit:'ケース',systemQty:qty});
          const lines=[];for(let i=0;i<6;i++)for(const g of ['A','B','C'])lines.push(line('L'+i,'胡瓜',g,3));
          lines.push(line('K1','キャベツ','',10));
          const html=v186QrPages({roomLabel:'第2冷蔵庫',countNo:'202612-R2-001'},lines);
          const d=document.createElement('div');d.innerHTML=html;
          return [...d.querySelectorAll('section.printPage')].map(s=>({h:s.querySelector('h1').textContent,heads:[...s.querySelectorAll('th')].map(t=>t.textContent).join(','),rows:s.querySelectorAll('tr.dataRow').length,first:s.querySelector('tr.dataRow td:nth-child(2)')?.textContent}))}""")
        # 胡瓜は18行 → 規格ごとではなく品目で2枚（15行＋3行）。キャベツは規格の列なしで1枚
        self.assertEqual([g["h"] for g in got], ["第2冷蔵庫 QR在庫 キャベツ 記入票 1/1", "第2冷蔵庫 QR在庫 胡瓜 記入票 1/2", "第2冷蔵庫 QR在庫 胡瓜 記入票 2/2"])
        self.assertEqual([g["rows"] for g in got], [1, 15, 3])
        self.assertIn("規格", got[1]["heads"]); self.assertNotIn("規格", got[0]["heads"])
        self.assertEqual(got[1]["first"], "A")


if __name__ == '__main__':
    unittest.main()
