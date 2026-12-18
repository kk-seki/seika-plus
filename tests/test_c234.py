"""c234：貼り紙の「印刷するページ」を選べる（プリンターが詰まったとき、出したいページだけ）。本社の貼り紙に石岡の規格を出す。"""
import unittest
import test_hq_pack as _hq
MOVING = _hq.MOVING


class C234Tests(_hq.HqPackBrowserTests):

    def setup_print(self, page, each="10"):
        page.evaluate("""(q)=>{window.__x.labels=[];window.__x.pdf=0;
          window.html2canvas=async pg=>{window.__x.labels.push(pg.querySelector('.sheet').innerText);window.__x.pdf++;const c=document.createElement('canvas');c.width=2;c.height=2;return c};
          const e=document.getElementById('hqSEach');e.value=q;e.dispatchEvent(new Event('input',{bubbles:true}))}""", each)

    def click_print(self, page):
        page.evaluate("()=>{window.__x.pdf=0;window.__x.labels=[];document.getElementById('hqSBtn').click()}")
        page.wait_for_function("()=>window.__x.alerts.length>0||document.querySelector('#hqPdfStatus,.ok')&&window.__x.pdf>0", timeout=10000)
        page.wait_for_timeout(300)
        return page.evaluate("()=>window.__x.labels")

    def test_hq_pick_pages(self):
        page = self.open_app("admin"); self.sheet(page); self.setup_print(page)   # 29ケース → 10・10・9 の3枚
        self.assertEqual(page.evaluate("()=>[...document.querySelectorAll('#hqSPick .c234Pg.on')].map(b=>b.textContent)"), ["1", "2", "3"])
        self.assertIn("全部（3枚）", page.inner_text("#hqSPick"))
        page.locator("#hqSPick .c234Pg", has_text="1").click()             # 1枚目は出たので外す
        self.assertIn("2〜3枚目だけ（2枚）", page.inner_text("#hqSPick"))
        labels = self.click_print(page)
        self.assertEqual(len(labels), 2)
        self.assertIn("パレット 2 / 3", labels[0]); self.assertIn("パレット 3 / 3", labels[1])
        # 「〇枚目から後ろ」
        page.locator("#hqSPick .c234All, #hqSPick button", has_text="全部").click()
        page.fill("#hqSPick .c234From", "3"); page.locator("#hqSPick button", has_text="枚目から後ろ").click()
        self.assertIn("3枚目だけ（1枚）", page.inner_text("#hqSPick"))
        # 全部外すと印刷できない
        page.locator("#hqSPick .c234Pg", has_text="3").click()
        self.assertTrue(page.evaluate("()=>document.getElementById('hqSBtn').disabled"))

    def test_hq_single_page_has_no_picker(self):
        page = self.open_app("admin"); self.sheet(page); self.setup_print(page, "29")
        self.assertEqual(page.evaluate("()=>document.getElementById('hqSPick').innerHTML"), "")

    def test_hq_label_shows_ishioka_spec(self):
        lot = dict(MOVING, item_name="南瓜", memo="規格：5玉")
        page = self.open_app("admin", lots=[lot]); self.sheet(page); self.setup_print(page, "29")
        labels = self.click_print(page)
        self.assertIn("5玉", labels[0])

    def test_qr_pdf_remake_with_picked_pages(self):
        page = self.open_app("admin")
        page.evaluate("""()=>{const d=todayKey();
          window.__T.qr_lots=[{id:'q1',qr_key:'Q1',lot_no:'L-1',item_name:'南瓜',supplier:'X',origin:'茨城県産',container_type:'ダンボール',unit:'ケース',received_qty:108,current_qty:108,pack_weight:'10kg',status:'在庫あり',active:true,received_date:d,
            memo:'5玉\\n[QR_PALLET_PRINT:'+encodeURIComponent(JSON.stringify({palletQtys:[50,50,8],totalQty:108,unit:'ケース'}))+']'}];
          window.__x.labels=[];window.html2canvas=async pg=>{window.__x.labels.push(pg.innerText);const c=document.createElement('canvas');c.width=2;c.height=2;return c}}""")
        page.evaluate("()=>qrPrintLot('Q1')")
        page.wait_for_selector("#c234QrBox .c234Pg")
        self.assertEqual(page.evaluate("()=>window.__x.labels.length"), 3)
        page.locator("#c234QrBox .c234Pg", has_text="1").click()
        page.evaluate("()=>{window.__x.labels=[]}")
        page.locator("#c234QrBox button", has_text="選んだページでPDFを作る").click()
        page.wait_for_function("()=>window.__x.labels.length===2")
        page.wait_for_selector("#c234QrBox .c234Pg")
        labels = page.evaluate("()=>window.__x.labels")
        self.assertTrue(all("50" in t or "8" in t for t in labels))
        self.assertIn("選んだページだけ", page.inner_text("#v1111QrPdfOverlay"))
        # 選んだ状態が残っている（2・3枚目）
        self.assertEqual(page.evaluate("()=>[...document.querySelectorAll('#c234QrBox .c234Pg.on')].map(b=>b.textContent)"), ["2", "3"])


for _n in [n for n in vars(_hq.HqPackBrowserTests) if n.startswith("test_")]:
    setattr(C234Tests, _n, None)   # 元の試験は test_hq_pack.py で動かす


if __name__ == "__main__":
    unittest.main()
