"""c245：本社のロット画面で、まだ確定していない下処理で使う分を知らせる。"""
import unittest
import test_c193 as _c


class C245Tests(_c.C193Tests):
    def test_notice_on_lot_page(self):
        page = self.open_app("admin")
        page.evaluate("""()=>{window.__calls=[];
          qrSelect=async(t,q)=>t==='hq_lots_v1400'?[{id:'L1',unit:'kg'}]:[];
          callRpc=async(n,a)=>{__calls.push([n,a]);if(n==='hq_lot_prep_reserved_v1200c245')return {ok:true,unit:'kg',current_qty:2279,free_qty:87,
            works:[{work_date:'2026-12-22',item:'半割芯取り',qty:1192},{work_date:'2026-12-23',item:'白菜',qty:1000}]};return []};
          setScreen('hqLotPage',['K1']);
          document.getElementById('app').innerHTML='<div class="card"><b>使用出庫</b><select id="hqDest"><option>原料出し</option></select><input id="hqOutQty"></div>'}""")
        page.evaluate("()=>c245PrepReserveNotice('K1')")
        txt = page.inner_text("#c245Reserve")
        self.assertIn("下処理で 2192kg 使う予定", txt)
        self.assertIn("半割芯取り：1192kg", txt)
        self.assertIn("出庫できるのは 87kg まで", txt)
        self.assertEqual(page.get_attribute("#hqOutQty", "placeholder"), "最大 87kg")
        self.assertEqual(page.evaluate("()=>__calls[0]"), ["hq_lot_prep_reserved_v1200c245", {"p_lot_id": "L1"}])

    def test_no_notice_without_reserve(self):
        page = self.open_app("admin")
        page.evaluate("""()=>{qrSelect=async()=>[{id:'L1',unit:'kg'}];callRpc=async()=>({ok:true,unit:'kg',current_qty:10,free_qty:10,works:[]});
          setScreen('hqLotPage',['K1']);document.getElementById('app').innerHTML='<div class="card"><select id="hqDest"></select><input id="hqOutQty"></div>'}""")
        page.evaluate("()=>c245PrepReserveNotice('K1')")
        self.assertEqual(page.locator("#c245Reserve").count(), 0)


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C245Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
