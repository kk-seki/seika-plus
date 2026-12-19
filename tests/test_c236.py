"""c236：廃棄報告書（同じ品目・同じ日の廃棄の合計が3万円を超えたら、仕入れ担当者が報告書を出す）。"""
import json
import unittest
import test_c193 as _c

GROUPS = [
    {"date": "2026-12-18", "item": "サニーレタス", "total_yen": 35000, "over": True, "unpriced": 0, "mine": True, "no_staff": False,
     "staffs": ["吉田 智彦"], "submitted_at": None, "submitted_by": None,
     "rows": [{"source": "qr", "lot_no": "20261211-サニーレタス-44189", "received_date": "2026-12-11", "supplier": "永野青果", "origin": "長崎県産",
               "qty": 66, "unit": "ケース", "weight": None, "reason": "その他:蕩けの為", "memo": "", "yen": 35000, "staff": "吉田 智彦"}]},
    {"date": "2026-12-16", "item": "トヨシロ", "total_yen": 34000, "over": True, "unpriced": 0, "mine": False, "no_staff": True,
     "staffs": [], "submitted_at": None, "submitted_by": None,
     "rows": [{"source": "trim", "lot_no": "L3", "received_date": "2026-11-20", "supplier": "藤田農園", "origin": "北海道産", "qty": None, "unit": None,
               "weight": 110, "reason": "トリミング廃棄", "memo": "", "yen": 33000, "staff": None}]},
    {"date": "2026-12-17", "item": "白菜", "total_yen": 0, "over": False, "unpriced": 1, "mine": False, "no_staff": False,
     "staffs": ["吉田 智彦"], "submitted_at": None, "submitted_by": None,
     "rows": [{"source": "qr", "lot_no": "L4", "received_date": "2026-12-03", "supplier": "X", "origin": "茨城県産", "qty": 3, "unit": "ケース",
               "weight": None, "reason": "傷み", "memo": "", "yen": None, "staff": "吉田 智彦"}]},
]


class C236Tests(_c.C193Tests):
    def app(self, role):
        page = self.open_app(role)
        page.evaluate("""(gs)=>{window.__g=gs;window.__calls=[];window.__alerts=[];window.alert=m=>__alerts.push(String(m));window.confirm=()=>true;
          window.__clip='';navigator.clipboard.writeText=async t=>{window.__clip=t};
          callRpc=async(n,a)=>{__calls.push([n,a]);
            if(n==='list_waste_reports_v1200c236')return {ok:true,groups:JSON.parse(JSON.stringify(__g))};
            if(n==='set_waste_report_v1200c236'){const g=__g.find(x=>x.date===a.p_date&&x.item===a.p_item);g.submitted_at=a.p_submitted?'2026-12-19T12:00:00Z':null;g.submitted_by=a.p_submitted?'吉田 智彦':null;return {ok:true}}
            return []}}""", GROUPS)
        return page

    def test_buyer_home_and_page(self):
        page = self.app("buyer")
        page.evaluate("()=>home()")
        page.wait_for_selector("#c236HomeRow")
        row = page.inner_text("#c236HomeRow")
        self.assertIn("廃棄報告書が必要", row); self.assertIn("1件", row); self.assertIn("12/18 サニーレタス", row)
        self.assertEqual(page.locator("#c236HomeUnp").count(), 0)          # 金額未計算は管理者だけ
        page.locator("#c236HomeRow button").click()
        page.wait_for_function("()=>currentScreen==='c236Page'&&document.body.innerText.includes('報告書がまだ（自分の担当）')")
        body = page.inner_text("#app")
        self.assertIn("35,000円", body); self.assertIn("永野青果", body); self.assertNotIn("トヨシロ", body)
        page.locator("button", has_text="LINE用の文面をコピー").first.click()
        page.wait_for_function("()=>window.__clip.length>0")
        clip = page.evaluate("()=>window.__clip")
        for s in ["吉田 智彦さん", "12/18にサニーレタスを廃棄しました", "35,000円", "20261211-サニーレタス-44189", "入荷日：12/11", "永野青果（長崎県産）", "蕩けの為"]:
            self.assertIn(s, clip)
        page.locator("button", has_text="提出済みにする").first.click()
        page.wait_for_function("()=>document.body.innerText.includes('提出済みにしました')")
        self.assertIn("提出済み（吉田 智彦）", page.inner_text("#app"))
        call = page.evaluate("()=>__calls.find(c=>c[0]==='set_waste_report_v1200c236')[1]")
        self.assertEqual(call, {"p_date": "2026-12-18", "p_item": "サニーレタス", "p_submitted": True})

    def test_admin_sees_all_and_unpriced(self):
        page = self.app("admin")
        page.evaluate("()=>home()")
        page.wait_for_selector("#c236HomeUnp")
        self.assertIn("2件", page.inner_text("#c236HomeRow"))            # サニー＋トヨシロ（担当未設定）
        self.assertIn("金額未計算の廃棄", page.inner_text("#c236HomeUnp"))
        page.evaluate("()=>c236Page()")
        page.wait_for_function("()=>document.body.innerText.includes('金額未計算の廃棄（1件）')")
        body = page.inner_text("#app")
        self.assertIn("担当：未設定（平田さんが判断して連絡）", body)
        self.assertIn("廃棄一覧を開く", body)

    def test_alert_after_waste(self):
        page = self.app("worker")
        page.evaluate("()=>c236AfterWaste('2026-12-18')")
        page.wait_for_function("()=>__alerts.length>0")
        a = page.evaluate("()=>__alerts[0]")
        self.assertIn("廃棄報告書が必要です", a); self.assertIn("サニーレタス：合計 35,000円", a); self.assertIn("担当：吉田 智彦", a)
        page.evaluate("()=>c236AfterWaste('2026-12-18')"); page.wait_for_timeout(600)
        self.assertEqual(page.evaluate("()=>__alerts.length"), 1)          # 同じものは何度も出さない

    def test_worker_cannot_open(self):
        page = self.app("worker")
        page.evaluate("()=>c236Page()")
        self.assertIn("廃棄報告書は", page.evaluate("()=>__alerts[0]||''"))

    def test_potato_has_no_buyer(self):
        page = self.app("admin")
        r = page.evaluate("""()=>({def:Object.keys(QR_PURCHASE_STAFF_BY_ITEM_DEFAULT).filter(k=>/じゃが|馬鈴|とうや|北海黄金|インカ/.test(k)),
          ib:Object.keys(ITEM_BUYER_MASTER).filter(k=>/じゃが|馬鈴|とうや|北海黄金|インカ/.test(k)),
          satsuma:QR_PURCHASE_STAFF_BY_ITEM_DEFAULT['さつま芋'],tama:QR_PURCHASE_STAFF_BY_ITEM_DEFAULT['玉葱'],
          ref:v1144FixedBuyerReference('トヨシロ'),ref2:v1144FixedBuyerReference('男爵じゃが芋')})""")
        self.assertEqual((r["def"], r["ib"], r["ref"], r["ref2"]), ([], [], None, None))
        self.assertEqual((r["satsuma"], r["tama"]), ("関（宏）", "関（宏）"))   # さつま芋・玉葱はそのまま


for _n in [n for n in vars(_c.C193Tests) if n.startswith("test_")]:
    setattr(C236Tests, _n, None)   # 元の試験は test_c193.py で動かす


if __name__ == "__main__":
    unittest.main()
