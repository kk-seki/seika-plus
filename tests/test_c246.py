"""c246：QR廃棄・トリミング廃棄の単価を、廃棄一覧の単価の列の入力欄で直す。廃棄報告書の金額未計算の行から単価を入れられる。"""
import unittest
import test_c193 as _c

MOCK = """()=>{window.__calls=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;
  window.__prompts=[];window.prompt=()=>__prompts.shift();
  callRpc=async(n,a)=>{__calls.push([n,a]);
    if(n==='list_unified_waste_records_v1144')return {ok:true,rows:[{source:'qr',source_id:'11111111-1111-1111-1111-111111111111',date:ymdKey(new Date()),item_name:'サニーレタス',qty:2,unit:'ケース',weight:8,price_match_type:'未計算',lot_no:'L1',qr_key:'Q1',user_name:'人見'}]};
    if(n==='list_trimming_waste_v1640')return {ok:true,rows:[{source:'trim',source_id:'22222222-2222-2222-2222-222222222222',job_id:'J',date:ymdKey(new Date()),item_name:'トヨシロ',weight:5,price_match_type:'未計算',lot_no:'L3',user_name:'人見'}]};
    if(n==='list_waste_reports_v1200c236')return {ok:true,groups:[{date:'2026-12-18',item:'トヨシロ',total_yen:0,over:false,unpriced:1,rows:[{source:'trim',source_id:'22222222-2222-2222-2222-222222222222',weight:5,lot_no:'L3',yen:null}]}]};
    if(n==='set_trimming_lot_price_v1200c244'||n==='recalculate_qr_waste_price_v1162')return {ok:true};
    return []}}"""


class C246Tests(_c.C193Tests):
    def test_inline_inputs_and_bulk_save(self):
        page = self.open_app("worker")
        page.evaluate(MOCK)
        page.evaluate("()=>wasteListPage()"); page.wait_for_timeout(1200)
        n = page.evaluate("()=>[...document.querySelectorAll('#wasteListBox tbody tr')].map(tr=>!!tr.children[4].querySelector('input[data-c246-key]'))")
        self.assertEqual(n, [True, True])
        self.assertNotIn("単価を修正", page.inner_text("#wasteListBox"))
        page.fill('[data-c246-key="qr:11111111-1111-1111-1111-111111111111"]', "250")
        page.fill('[data-c246-key="trim:22222222-2222-2222-2222-222222222222"]', "180")
        self.assertEqual(page.inner_text("#wastePriceDraftStatus"), "未保存 2件")
        page.click("#saveWastePricesBulkBtn")
        page.wait_for_function("()=>document.body.innerText.includes('単価を2件保存しました')")
        calls = page.evaluate("()=>__calls.filter(c=>c[0]==='set_trimming_lot_price_v1200c244'||c[0]==='recalculate_qr_waste_price_v1162')")
        self.assertEqual(calls, [
            ["recalculate_qr_waste_price_v1162", {"p_movement_id": "11111111-1111-1111-1111-111111111111", "p_manual_unit_price": 250, "p_reason": "廃棄一覧で単価を入力"}],
            ["set_trimming_lot_price_v1200c244", {"p_lot_row_id": "22222222-2222-2222-2222-222222222222", "p_price": 180, "p_reason": "廃棄一覧で単価を入力"}]])

    def test_same_price_is_not_draft(self):
        page = self.open_app("admin")
        page.evaluate(MOCK)
        page.evaluate("()=>wasteListPage()"); page.wait_for_timeout(1200)
        page.fill('[data-c246-key="trim:22222222-2222-2222-2222-222222222222"]', "-5")
        self.assertEqual(page.inner_text("#wastePriceDraftStatus"), "未保存 0件")

    def test_report_page_price_button(self):
        page = self.open_app("admin")
        page.evaluate(MOCK)
        page.evaluate("()=>c236Page()")
        page.wait_for_selector("text=単価を入れる")
        page.evaluate("()=>{__prompts=['300','市場に確認']}")
        page.locator("button", has_text="単価を入れる").first.click()
        page.wait_for_function("()=>__calls.some(c=>c[0]==='set_trimming_lot_price_v1200c244')")
        self.assertEqual(page.evaluate("()=>__calls.find(c=>c[0]==='set_trimming_lot_price_v1200c244')[1]"),
                         {"p_lot_row_id": "22222222-2222-2222-2222-222222222222", "p_price": 300, "p_reason": "市場に確認"})
        page.wait_for_function("()=>document.body.innerText.includes('300円/kgへ修正しました')")
        self.assertEqual(page.evaluate("()=>currentScreen"), "c236Page")

    def test_buyer_no_button(self):
        page = self.open_app("buyer")
        page.evaluate(MOCK)
        page.evaluate("()=>c236Page()"); page.wait_for_timeout(800)
        self.assertNotIn("単価を入れる", page.inner_text("body"))


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C246Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
