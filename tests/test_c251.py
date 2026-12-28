"""c251：保管期限チェックのまとめて延長（実物は「ある」・使い続ける／トリミング）。"""
import unittest
import test_c222 as _c


class C251Tests(_c.C222Tests):
    def test_worker_bulk_skips_third_extension(self):
        page = self.open_check("worker")
        page.wait_for_selector("#c251Box")
        self.assertEqual(page.inner_text("#c251N"), "2")
        self.assertIn("1件は延長がもう2回のため、まとめて延長に入りません", page.inner_text("#c251Note"))
        page.evaluate("()=>{window.confirm=()=>true}")
        page.locator("#c251Box button", has_text="件を「ある」で延長する").click()
        page.wait_for_function("()=>__calls.length===1")
        call = page.evaluate("()=>__calls[0]")
        mx = page.evaluate("()=>c222AddDays(todayKey(),7)")
        self.assertEqual((call['p_lot_id'], call['p_action'], call['p_present'], call['p_until'], call['p_reason']), ('a1', 'continue', True, mx, 'まとめて延長'))
        page.wait_for_selector("text=1件を「使い続ける")

    def test_admin_bulk_with_special_and_unchecked(self):
        page = self.open_check("admin")
        page.wait_for_selector("#c251Box")
        page.select_option("#c251Mode", "trim")
        self.assertEqual(page.evaluate("()=>document.getElementById('c251Until').value"), page.evaluate("()=>c222AddDays(todayKey(),3)"))
        page.evaluate("()=>{window.__al=[];window.alert=m=>__al.push(m);window.confirm=()=>true}")
        page.locator("#c251Box button", has_text="件を「ある」で延長する").click()
        self.assertIn("特別措置の理由を書いてください", page.evaluate("()=>__al.join('|')"))
        page.fill("#c251Special", "根菜で状態が良い")
        # 1件外す
        page.uncheck("#c222Lot_a1 .c251Pick")
        self.assertEqual(page.inner_text("#c251N"), "1")
        page.locator("#c251Box button", has_text="件を「ある」で延長する").click()
        page.wait_for_function("()=>__calls.length===1")
        call = page.evaluate("()=>__calls[0]")
        self.assertEqual((call['p_lot_id'], call['p_action'], call['p_special_reason']), ('a3', 'trim', '根菜で状態が良い'))


for _n in [n for n in vars(_c.C222Tests) if n.startswith("test_")]:
    setattr(C251Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
