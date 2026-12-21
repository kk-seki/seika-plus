"""c239：QR入庫 → 品質評価 → 貼り紙の印刷。品質評価のあとにパネルが出なかったら作り直す。取り消したロットを指す未完了の印を消す。"""
import unittest
import test_c193 as _c

SETUP = """()=>{window.__log=[];window.alert=m=>__log.push('ALERT '+m);window.confirm=()=>true;__T.qr_lots=[];
  window.html2canvas=async()=>{const c=document.createElement('canvas');c.width=2;c.height=2;return c};
  callRpc=async(n,a)=>{__log.push(n);if(n==='set_qr_party_name_v1280')return {ok:true};
    if(n==='create_qr_lot_v185'){const l={id:'22222222-2222-2222-2222-222222222222',...a.p_lot,current_qty:a.p_lot.received_qty,status:'在庫あり',active:true};__T.qr_lots.push(l);return {ok:true,lot:l}}
    if(n==='create_qr_quality_evaluation_v1102')return {ok:true,evaluation_id:'e1'};
    return []}}"""
FILL = """()=>{const set=(id,v)=>{const e=document.getElementById(id);e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))};
  set('qrItemName','キャベツ');set('qrSupplier','冨田農園');set('qrOrigin','茨城');set('qrQty','100');set('qrPackWeight','15');window.qrPalletQuantities=()=>[30,30,30,10];
  for(const s of document.querySelectorAll('select'))if(!s.value&&s.options.length>1){s.value=s.options[1].value;s.dispatchEvent(new Event('change',{bubbles:true}))}}"""


class C239Tests(_c.C193Tests):
    def create_and_evaluate(self, page, lose_pdf):
        page.evaluate(SETUP)
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType"); page.wait_for_timeout(400)
        page.evaluate(FILL)
        page.evaluate("()=>qrSaveLot()")
        page.wait_for_function("()=>currentScreen==='v1102QualityPage'", timeout=10000)
        if lose_pdf:
            page.evaluate("()=>qrClearLastPdf()")      # PDF が端末に残っていない（アプリが裏に回った など）
        page.evaluate("()=>{const g=document.querySelector('input[name=v1102Grade][value=good]');g.checked=true;g.dispatchEvent(new Event('change',{bubbles:true}))}")
        page.evaluate("()=>v1102SaveQuality(localStorage.getItem('seika_v1111_required_quality_qr'))")
        page.wait_for_function("()=>!!document.getElementById('v1111QrPdfOverlay')", timeout=10000)
        page.wait_for_timeout(1500)
        return page.evaluate("()=>({screen:currentScreen,overlay:!!document.getElementById('v1111QrPdfOverlay'),pdf:!!qrLastPdfUrl,key:localStorage.getItem('seika_v1111_required_quality_qr')})")

    def test_panel_after_quality(self):
        r = self.create_and_evaluate(self.open_app("worker"), False)
        self.assertTrue(r["overlay"] and r["pdf"]); self.assertIsNone(r["key"])

    def test_panel_remade_when_pdf_lost(self):
        page = self.open_app("worker")
        r = self.create_and_evaluate(page, True)
        self.assertTrue(r["overlay"] and r["pdf"], r)       # 作り直してパネルが出る
        self.assertIn("選んだページでPDFを作る", page.inner_text("#v1111QrPdfOverlay"))   # 4パレット → ページを選べる

    def test_stale_pending_removed(self):
        page = self.open_app("worker")
        page.evaluate(SETUP)
        page.evaluate("()=>localStorage.setItem('seika_v1111_required_quality_qr','QR-DELETED')")   # 取り消したロット
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType")
        page.wait_for_function("()=>!localStorage.getItem('seika_v1111_required_quality_qr')", timeout=5000)
        page.wait_for_timeout(200)
        self.assertEqual(page.locator(".v1111PendingQuality").count(), 0)

    def test_pending_kept_for_existing_lot(self):
        page = self.open_app("worker")
        page.evaluate(SETUP)
        page.evaluate("()=>{__T.qr_lots=[{id:'1',qr_key:'QR-LIVE',lot_no:'L',item_name:'キャベツ',active:true,current_qty:5,unit:'ケース',status:'在庫あり'}];localStorage.setItem('seika_v1111_required_quality_qr','QR-LIVE')}")
        page.evaluate("()=>qrCreatePage()"); page.wait_for_selector("#qrContainerType"); page.wait_for_timeout(800)
        self.assertEqual(page.evaluate("()=>localStorage.getItem('seika_v1111_required_quality_qr')"), "QR-LIVE")
        self.assertEqual(page.locator(".v1111PendingQuality").count(), 1)


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C239Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
