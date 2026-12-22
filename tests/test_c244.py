"""c244：トリミング廃棄にも「単価を修正」。青果社員も単価を直せる。"""
import unittest
import test_c193 as _c

ROW = """{id:'trim:L1',source:'trim',sourceId:'30000000-0000-0000-0000-000000000001',source_id:'30000000-0000-0000-0000-000000000001',jobId:'J1',date:'2026-12-16',
  itemName:'トヨシロ',qty:5,weight:5,sourceQty:5,unit:'kg',unitPrice:0,amount:null,origin:'北海道産',supplier:'藤田農園',reason:'トリミング',memo:'製造日報から自動',
  user:'人見 和之',lotNo:'L3',qrKey:'T1',priceMatchType:'未計算',priceMatchReason:'その週の価格が未入力'}"""


class C244Tests(_c.C193Tests):
    def app(self, role):
        page = self.open_app(role)
        page.evaluate("""()=>{window.__calls=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;
          window.__prompts=['320','市場に確認'];window.prompt=()=>__prompts.shift();window.__pages=[];wasteListPage=async m=>{__pages.push(m)};
          callRpc=async(n,a)=>{__calls.push([n,a]);if(n==='set_trimming_lot_price_v1200c244')return {ok:true};return []}}""")
        return page

    def test_worker_can_fix_trim_price(self):
        page = self.app("worker")
        self.assertTrue(page.evaluate("()=>canWastePriceInput()"))
        html = page.evaluate(f"()=>wasteListHtml([{ROW}])")
        self.assertIn("単価を修正", html)
        self.assertIn("c244EditTrimWastePrice", html)
        page.evaluate("()=>c244EditTrimWastePrice('30000000-0000-0000-0000-000000000001','トヨシロ',5,'L3')")
        self.assertEqual(page.evaluate("()=>__calls.find(c=>c[0]==='set_trimming_lot_price_v1200c244')[1]"),
                         {"p_lot_row_id": "30000000-0000-0000-0000-000000000001", "p_price": 320, "p_reason": "市場に確認"})
        self.assertIn("320円/kgへ修正しました", page.evaluate("()=>__pages[0]"))

    def test_buyer_cannot(self):
        page = self.app("buyer")
        self.assertFalse(page.evaluate("()=>canWastePriceInput()"))
        self.assertNotIn("c244EditTrimWastePrice", page.evaluate(f"()=>wasteListHtml([{ROW}])"))
        page.evaluate("()=>c244EditTrimWastePrice('x','トヨシロ',5,'L3')")
        self.assertIn("管理者・青果社員・営業・事務員のみ", page.evaluate("()=>__alerts.join('|')"))


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C244Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
