"""c237：データ容量の自動節約（1日1回の自動の整理・管理者への容量の知らせ・保管した記録のExcel）。"""
import unittest
import test_c193 as _c


class C237Tests(_c.C193Tests):
    def app(self, role, pct=40):
        page = self.open_app(role)
        page.evaluate("""(pct)=>{window.__calls=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));localStorage.removeItem('seika_c237_hk');
          window.__xlsx=null;window.XLSX={utils:{book_new:()=>({s:[]}),json_to_sheet:r=>r,book_append_sheet:(wb,ws,n)=>wb.s.push([n,ws])},writeFile:(wb,f)=>{window.__xlsx=[f,wb.s]}};
          callRpc=async(n,a)=>{__calls.push([n,a]);
            if(n==='seika_capacity_v1200c237')return {ok:true,bytes:pct*5*1024*1024,limit_bytes:500*1024*1024,percent:pct,last_housekeeping_at:'2026-12-21T03:00:00Z',last_result:{'操作の控えを消した':1239,'QRロットの動き':0}};
            if(n==='seika_housekeeping_v1200c237')return {ok:true,result:{}};
            if(n==='seika_archive_list_v1200c237')return {ok:true,rows:[{source:'trimming_jobs',month:'2025-11-01',count:2}]};
            if(n==='seika_archive_get_v1200c237')return {ok:true,rows:[{id:'J1',work_date:'2025-11-03',lots:[{lot_no:'L1'}],outputs:[{item_name:'キャベツ'}]},{id:'J2',work_date:'2025-11-04',lots:[],outputs:[]}]};
            return []}}""", pct)
        return page

    def calls(self, page, name):
        return page.evaluate("(n)=>__calls.filter(c=>c[0]===n).length", name)

    def test_housekeeping_once_a_day_for_any_role(self):
        page = self.app("worker")
        page.evaluate("()=>home()"); page.wait_for_timeout(2000)
        self.assertEqual(self.calls(page, "seika_housekeeping_v1200c237"), 1)
        page.evaluate("()=>home()"); page.wait_for_timeout(2000)
        self.assertEqual(self.calls(page, "seika_housekeeping_v1200c237"), 1)   # 同じ日は1回だけ
        self.assertEqual(self.calls(page, "seika_capacity_v1200c237"), 0)       # 容量の知らせは管理者だけ

    def test_admin_warned_over_70(self):
        page = self.app("admin", 72)
        page.evaluate("()=>home()")
        page.wait_for_selector("#c237HomeRow")
        self.assertIn("データ容量 72%", page.inner_text("#c237HomeRow"))
        page2 = self.app("admin", 40)
        page2.evaluate("()=>home()"); page2.wait_for_timeout(800)
        self.assertEqual(page2.locator("#c237HomeRow").count(), 0)

    def test_page_and_excel(self):
        page = self.app("admin", 40)
        page.evaluate("()=>c237Page()")
        page.wait_for_function("()=>document.body.innerText.includes('保管した古い記録')")
        body = page.inner_text("#app")
        for s in ["40%", "200MB", "操作の控えを消した 1239件", "2025-11", "日報（トリミング）", "Upgrade to Pro"]:
            self.assertIn(s, body)
        page.locator("button", has_text="Excelで出す").click()
        page.wait_for_function("()=>window.__xlsx")
        f, sheets = page.evaluate("()=>window.__xlsx")
        self.assertEqual(f, "SEIKA保管_日報（トリミング）_2025-11.xlsx")
        self.assertEqual([s[0] for s in sheets], ["記録", "明細"])
        self.assertEqual(len(sheets[1][1]), 2)    # 使ったロット1・入替品1

    def test_worker_cannot_open_page(self):
        page = self.app("worker")
        page.evaluate("()=>c237Page()")
        self.assertIn("管理者だけ", page.evaluate("()=>__alerts[0]||''"))


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C237Tests, _n, None)   # 元の試験は test_c193.py で動かす


if __name__ == "__main__":
    unittest.main()
