"""c222：保管期限チェック（週1回）の画面・ホーム・出庫の保留注意。"""
import functools, threading, unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
MOCK = (ROOT / 'tests' / 'mock_hq.js').read_text(encoding='utf-8')
class C222Tests(unittest.TestCase):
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

    SETUP = """()=>{const d=todayKey(),ago=n=>{const x=new Date(d+'T12:00:00+09:00');x.setUTCDate(x.getUTCDate()-n);return x.toLocaleDateString('sv-SE',{timeZone:'Asia/Tokyo'})};
      const mon=c222Monday(),lastWeek=new Date(mon+'T10:00:00+09:00');lastWeek.setUTCDate(lastWeek.getUTCDate()-3);const thisWeek=new Date(mon+'T10:00:00+09:00').toISOString();
      const lot=(id,key,item,age,qty)=>({id,qr_key:key,lot_no:'L-'+key,item_name:item,supplier:'冨田農園',container_type:'ダンボール',unit:'ケース',pack_weight:'10kg',received_qty:qty,current_qty:qty,status:'在庫あり',active:true,storage_location:'第2冷蔵庫',received_date:ago(age)});
      __T.qr_storage_limits_v1250=[{item_name:'牛蒡',limit_days:30,sort_order:1},{item_name:'キャベツ',limit_days:14,sort_order:2}];
      __T.qr_lots=[lot('a1','QA','牛蒡',40,3),lot('a2','QB','キャベツ',3,5),lot('a3','QC','キャベツ',20,2),lot('a4','QD','牛蒡',35,1),lot('a5','QE','牛蒡',33,4)];
      const dec=(lot_id,action,at,extra={})=>({id:'D'+Math.random(),lot_id,action,present:action!=='missing',decided_at:at,decided_by_name:'青果',reason:'',until_date:null,extension_no:0,special:false,...extra});
      __T.qr_lot_storage_decisions_v1199c222=[
        dec('a3','continue',new Date(lastWeek.getTime()-7*864e5).toISOString(),{extension_no:1,until_date:ago(10)}),
        dec('a3','trim',lastWeek.toISOString(),{extension_no:2,until_date:ago(2)}),
        dec('a4','hold',thisWeek,{reason:'産地に確認中'}),
        dec('a5','waste',thisWeek)];
      qrFindLot=async q=>JSON.parse(JSON.stringify(__T.qr_lots.find(l=>l.qr_key===q||l.lot_no===q)||null));
      window.__calls=[];
      callRpc=async(n,a)=>{if(n!=='qr_storage_decide_v1199c222')return [];__calls.push(a);const prev=__T.qr_lot_storage_decisions_v1199c222.filter(x=>x.lot_id===a.p_lot_id&&['continue','trim'].includes(x.action)).length;
        const row=dec(a.p_lot_id,a.p_action,new Date().toISOString(),{reason:a.p_reason,until_date:a.p_until,extension_no:['continue','trim'].includes(a.p_action)?prev+1:0});__T.qr_lot_storage_decisions_v1199c222.push(row);return {ok:true,decision:row}};
      v1250LoadLimits(true)}"""

    def open_check(self, role):
        page = self.open_app(role)
        page.evaluate(self.SETUP)
        page.wait_for_timeout(200)
        page.evaluate("()=>c222Page('')")
        page.wait_for_selector("#c222Lot_a1")
        return page

    def test_list_and_continue(self):
        page = self.open_check("worker")
        text = page.inner_text("#app")
        self.assertIn("まだ 2件・処理が終わっていない 1件・済み 1件", text)
        self.assertIn("40日（目安30日・10日こえ）", text)
        self.assertEqual(page.locator("#c222Lot_a2").count(), 0)            # 目安内は出ない
        self.assertIn("延長 2回済み", page.inner_text("#c222Lot_a3"))
        page.locator("#c222Lot_a1 button", has_text="ある").click()
        page.locator("#c222Lot_a1 button", has_text="使い続ける").click()
        mx = page.evaluate("()=>document.getElementById('c222Until_a1').max")
        self.assertEqual(page.evaluate("()=>document.getElementById('c222Until_a1').value"), mx)
        page.locator("#c222Lot_a1 button", has_text="使い続けるで記録する").click()
        page.wait_for_function("()=>__calls.length===1")
        call = page.evaluate("()=>__calls[0]")
        self.assertEqual((call['p_action'], call['p_present'], call['p_until'], call['p_elapsed'], call['p_limit']), ('continue', True, mx, 40, 30))
        page.wait_for_selector("text=まだ 1件・処理が終わっていない 1件・済み 2件")
        # 3回目の延長：青果社員はできない
        page.locator("#c222Lot_a3 button", has_text="ある").click()
        page.locator("#c222Lot_a3 button", has_text="使い続ける").click()
        self.assertIn("管理者の特別措置が必要", page.inner_text("#c222Lot_a3"))
        self.assertEqual(page.locator("#c222Lot_a3 button", has_text="で記録する").count(), 0)
        # 保留のロットは、出庫の画面で注意が出る
        page.evaluate("()=>qrOperationLotPage('out','QD')")
        page.wait_for_selector("#c222HoldWarn")
        self.assertIn("産地に確認中", page.inner_text("#c222HoldWarn"))

    def test_admin_special_and_missing_follow(self):
        page = self.open_check("admin")
        page.locator("#c222Lot_a3 button", has_text="ある").click()
        page.locator("#c222Lot_a3 button", has_text="使い続ける").click()
        self.assertEqual(page.locator("#c222Special_a3").count(), 1)
        page.locator("#c222Lot_a3 button", has_text="使い続けるで記録する").click()
        self.assertEqual(page.evaluate("()=>__calls.length"), 0)              # 理由がないと送らない
        # ない → 実数調整の画面（残り0）へ
        page.locator("#c222Lot_a3 button", has_text="ない").click()
        page.select_option("#c222Reason_a3", "見つからない")
        page.locator("#c222Lot_a3 button", has_text="ないで記録する").click()
        page.wait_for_selector("#c222FollowNote")
        self.assertEqual(page.evaluate("()=>__calls[0].p_action"), "missing")
        self.assertEqual(page.evaluate("()=>document.getElementById('qrMoveQty').value"), "0")
        self.assertIn("見つからない", page.evaluate("()=>document.getElementById('qrMoveMemo').value"))

    def test_home_row_and_month_rows(self):
        page = self.open_app("worker")
        page.evaluate(self.SETUP)
        page.wait_for_timeout(200)
        page.evaluate("()=>home()")
        page.wait_for_selector("#c222HomeRow")
        self.assertIn("まだ 2件・処理が終わっていない 1件", page.inner_text("#c222HomeRow"))
        rows = page.evaluate("()=>c222MonthRows(c222Monday().slice(0,7)).then(r=>r.length)")
        self.assertGreaterEqual(rows, 1)
        buyer = self.open_app("buyer")
        buyer.evaluate(self.SETUP)
        buyer.evaluate("()=>home()")
        buyer.wait_for_timeout(500)
        self.assertEqual(buyer.locator("#c222HomeRow").count(), 0)


if __name__ == '__main__':
    unittest.main()
