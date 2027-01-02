"""c254：データ容量の画面の説明を今の仕様に・保管した記録を管理者が月ごとに消す。"""
import unittest
import test_c237 as _c


class C254Tests(_c.C237Tests):
    def test_text_is_current(self):
        page = self.app("admin", 40)
        page.evaluate("()=>c237Page()")
        page.wait_for_function("()=>document.body.innerText.includes('保管した古い記録')")
        body = page.inner_text("#app")
        for s in ["6か月より前", "3年で消す", "通信3日・固まった時間14日", "毎日の分7日・毎週の分4週", "一番古い月を消す"]:
            self.assertIn(s, body)
        self.assertNotIn("通信は7日", body)

    def test_delete_month(self):
        page = self.app("admin", 40)
        page.evaluate("()=>{const b=callRpc;callRpc=async(n,a)=>n==='seika_archive_delete_v1200c254'?(__calls.push([n,a]),{ok:true,deleted:1}):b(n,a)}")
        page.evaluate("()=>c237Page()")
        page.wait_for_function("()=>document.body.innerText.includes('保管した古い記録')")
        page.evaluate("()=>{window.confirm=()=>false}")
        page.locator("button", has_text="消す").click()
        self.assertEqual(self.calls(page, "seika_archive_delete_v1200c254"), 0)   # やめたら消さない
        page.evaluate("()=>{window.confirm=()=>true}")
        page.locator("button", has_text="消す").click()
        page.wait_for_function("()=>document.body.innerText.includes('を消しました')")
        a = page.evaluate("()=>__calls.find(c=>c[0]==='seika_archive_delete_v1200c254')[1]")
        self.assertEqual(a, {"p_source": "trimming_jobs", "p_month": "2025-11-01"})


for _n in [n for n in vars(_c.C237Tests) if n.startswith("test_")]:
    setattr(C254Tests, _n, None)


if __name__ == "__main__":
    unittest.main()
