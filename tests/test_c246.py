"""c246：廃棄の「単価を修正」を単価の列に出す。廃棄報告書の金額未計算の行から単価を入れられる。"""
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
    def test_buttons_in_price_column(self):
        page = self.open_app("worker")
        page.evaluate(MOCK)
        page.evaluate("()=>wasteListPage()"); page.wait_for_timeout(1200)
        cells = page.evaluate("()=>[...document.querySelectorAll('#wasteListBox tbody tr')].map(tr=>tr.children[4].innerText)")
        self.assertEqual(len(cells), 2)
        for c in cells:
            self.assertIn("単価を修正", c)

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
