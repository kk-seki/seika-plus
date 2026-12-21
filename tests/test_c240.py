"""c240：荷姿（網コンテナ・鉄コンテナ・パレテーナの間）と容器の種類を、入庫のあとでも直せる（容器の在庫の画面・ロットの表示）。"""
import unittest
import test_c193 as _c

LOTS = """[{qr_key:'A1',lot_no:'L-A1',item_name:'キャベツ',container_type:'網コンテナ',kind:'青紫せき',qty:9,received_date:'2026-12-21',supplier:'パシオス'},
 {qr_key:'B1',lot_no:'L-B1',item_name:'男爵',container_type:'網コンテナ',kind:null,qty:4,received_date:'2026-12-20',supplier:'小河'}]"""


class C240Tests(_c.C193Tests):
    def app(self, role="worker"):
        page = self.open_app(role)
        page.evaluate("""()=>{window.__log=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;
          callRpc=async(n,a)=>{__log.push([n,a]);
            if(n==='list_container_stock_v1200c238')return {ok:true,stock:[],out:[],unset:[],lots:""" + LOTS + """};
            if(n==='set_qr_container_v1200c242')return {ok:true,changed:true};
            return []}}""")
        return page

    def test_fix_type_and_kind_on_stock_page(self):
        page = self.app()
        page.evaluate("()=>c238Page()")
        page.wait_for_function("()=>document.body.innerText.includes('在庫のロット（2ロット・種類 未設定 1）')")
        # 種類が未設定の男爵が上で、開いている
        self.assertTrue(page.evaluate("()=>document.querySelector('.c240Lot details').open"))
        self.assertIn("男爵", page.inner_text(".c240Lot >> nth=0"))
        # 網コンテナ → 鉄コンテナ に直すと、種類の選択肢が鉄コンテナのものになる
        page.select_option("#c240_B1T", "鉄コンテナ")
        self.assertEqual(page.evaluate("()=>[...document.querySelectorAll('#c240_B1K option')].map(o=>o.textContent).slice(1,-1)"), ["せき", "ニチノウ", "ASIR", "丸米", "JAようてい", "JAめまんべつ"])
        page.locator(".c240Lot >> nth=0").locator("button", has_text="保存").click()
        self.assertIn("鉄コンテナの「容器の種類」を選んでください", page.evaluate("()=>__alerts.join('|')"))
        page.select_option("#c240_B1K", "ニチノウ")
        page.locator(".c240Lot >> nth=0").locator("button", has_text="保存").click()
        page.wait_for_function("()=>document.body.innerText.includes('鉄コンテナ（ニチノウ）にしました')")
        self.assertEqual(page.evaluate("()=>__log.find(c=>c[0]==='set_qr_container_v1200c242')[1]"),
                         {"p_qr_key": "B1", "p_container_type": "鉄コンテナ", "p_kinds": [{"kind": "ニチノウ", "qty": 1}]})

    def test_fix_from_lot(self):
        page = self.app()
        page.evaluate("()=>c238EditKind('A1','網コンテナ','青紫せき')")
        page.wait_for_selector("#c240ET")
        self.assertEqual(page.evaluate("()=>document.getElementById('c240EK').value"), "青紫せき")
        page.select_option("#c240ET", "パレテーナ")
        page.select_option("#c240EK", "__other"); page.fill("#c240EKOther", "東海")
        page.locator("button", has_text="保存").click()
        page.wait_for_function("()=>__alerts.length>0")
        self.assertEqual(page.evaluate("()=>__alerts[0]"), "パレテーナ（東海）にしました")
        self.assertEqual(page.evaluate("()=>__log.find(c=>c[0]==='set_qr_container_v1200c242')[1]"),
                         {"p_qr_key": "A1", "p_container_type": "パレテーナ", "p_kinds": [{"kind": "東海", "qty": 1}]})

    def test_buyer_cannot_fix(self):
        page = self.app("buyer")
        page.evaluate("()=>c238Page()")
        page.wait_for_function("()=>document.body.innerText.includes('在庫のロット')")
        self.assertEqual(page.locator(".c240Lot details").count(), 0)


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C240Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
