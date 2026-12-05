"""c217：日報に、その日の「現場作業」の出庫を出す。品目を押すとロットが入り、使用原料は 出来高＋廃棄 を出庫量の割合で分ける。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C217Tests(unittest.TestCase):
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

    SETUP = """()=>{const d=todayKey(),t=new Date(d+'T09:00:00+09:00').toISOString();
      __T.qr_lots=[
        {id:'11111111-1111-1111-1111-111111111111',qr_key:'QA',lot_no:'L-A',item_name:'キャベツ',supplier:'冨田農園',container_type:'鉄コンテナ',unit:'基',received_qty:3,current_qty:1,total_weight:1500,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:d},
        {id:'22222222-2222-2222-2222-222222222222',qr_key:'QB',lot_no:'L-B',item_name:'キャベツ',supplier:'冨田農園',container_type:'鉄コンテナ',unit:'基',received_qty:3,current_qty:2,total_weight:1500,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:d},
        {id:'33333333-3333-3333-3333-333333333333',qr_key:'QC',lot_no:'L-C',item_name:'胡瓜',supplier:'A',container_type:'ダンボール',unit:'ケース',pack_weight:'5kg',received_qty:40,current_qty:10,status:'在庫あり',active:true,storage_location:'第3冷蔵庫',received_date:d}];
      __T.qr_lot_movements=[
        {lot_id:'11111111-1111-1111-1111-111111111111',qr_key:'QA',lot_no:'L-A',item_name:'キャベツ',qty:2,unit:'基',weight:1000,movement_type:'出庫',destination:'現場作業',cancelled_at:null,occurred_at:t},
        {lot_id:'22222222-2222-2222-2222-222222222222',qr_key:'QB',lot_no:'L-B',item_name:'キャベツ',qty:1,unit:'基',weight:500,movement_type:'出庫',destination:'現場作業',cancelled_at:null,occurred_at:t},
        {lot_id:'33333333-3333-3333-3333-333333333333',qr_key:'QC',lot_no:'L-C',item_name:'胡瓜',qty:30,unit:'ケース',weight:150,movement_type:'出庫',destination:'現場作業',cancelled_at:null,occurred_at:t}];
      __T.trimming_jobs=[{id:'J1',work_date:d,trimming_job_lots:[{qr_key:'QC'}]}];
      trimmingPage()}"""

    def test_field_box_pick_and_auto_fill(self):
        page = self.open_app("worker")
        page.evaluate(self.SETUP)
        page.wait_for_function("()=>document.getElementById('c217FieldBox')&&document.getElementById('c217FieldBox').innerText.includes('キャベツ')")
        box = page.locator('#c217FieldBox').inner_text()
        self.assertIn('キャベツ　2ロット・計3基', box)
        self.assertIn('日報済み', box)          # 胡瓜はもう日報に入っている
        page.locator('#c217FieldBox button', has_text='キャベツ').click()
        page.wait_for_function("()=>v1115Trimming.lots.length===2")
        out = page.evaluate("()=>v1115Trimming.outputs[0].id")
        page.fill(f'#trimOutWeight_{out}', '800')
        page.locator(f'#trimOutWeight_{out}').dispatch_event('input')
        page.fill('#trimWasteKg', '100')
        page.locator('#trimWasteKg').dispatch_event('input')
        page.wait_for_function("()=>v1115Trimming.lots.every(l=>document.getElementById('trimLotAmount_'+l.id).value!=='')")
        amounts = page.evaluate("()=>v1115Trimming.lots.map(l=>[l.qrKey,Number(document.getElementById('trimLotAmount_'+l.id).value)])")
        self.assertEqual(dict(amounts), {'QA': 600, 'QB': 300})   # 900kg を 1000:500 で分ける
        # 自分で書き換えたロットは自動で変えない
        a_id = page.evaluate("()=>v1115Trimming.lots.find(l=>l.qrKey==='QA').id")
        page.fill(f'#trimLotAmount_{a_id}', '700')
        page.locator(f'#trimLotAmount_{a_id}').dispatch_event('input')
        page.wait_for_function("()=>Number(document.getElementById('trimLotAmount_'+v1115Trimming.lots.find(l=>l.qrKey==='QB').id).value)===200")


if __name__ == '__main__':
    unittest.main()
