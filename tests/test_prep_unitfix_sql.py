"""c223 基（パレット）ごとの使った量を直す（095）を、ローカル使い捨てPostgreSQLで確かめる。"""
import unittest
from pathlib import Path

import test_prep_box_sql as box
from test_prep_work_sql import LOT_1, PREP, OTHER

ROOT = Path(__file__).resolve().parents[1]
SQL_095 = ROOT / "db" / "095_本社下処理_基ごとの使った量を直す.sql"
W1 = box.W1


class PrepUnitFixSqlTests(box.PrepBoxSqlTests):
    # 箱の半端のテストは test_prep_box_sql で行う（ここでは 095 のあとの動きだけを確かめる）
    for _name in [n for n in dir(box.PrepBoxSqlTests) if n.startswith("test_")]:
        locals()[_name] = None
    del _name
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.pg.sql("""do $$ begin if to_regprocedure('public.seika_mark_sql_applied(text,text)') is null then
          execute 'create function public.seika_mark_sql_applied(p_no text,p_file text) returns void language sql as $s$ select $s$'; end if; end $$;""")
        cls.pg.file(SQL_095)
        cls.pg.file(SQL_095)  # 再適用でも成功する

    def fix(self, entry, qty, role=PREP):
        return self.call(role, "public.hq_work_pallet_fix_v1199c223", f"'{W1}'::uuid", f"'{entry}'::uuid", str(qty))

    def material_qty(self):
        return float(self.sql(f"select qty from public.hq_work_materials_v1500 where work_id='{W1}' and lot_id='{LOT_1}'", True))

    def test_fix_used_qty_unit_done_and_lot_cap(self):
        self.reset(); self.prepare_sheet_lot(qty=210)
        first = self.use(W1, LOT_1, 1, "全量", None, None, None, None, "72300000-0000-0000-0000-000000000001")
        self.assertEqual(first["used_qty"], 42)
        fixed = self.fix(first["entry_id"], 30)
        self.assertEqual((fixed["used_qty"], fixed["material_qty"]), (30, 30))
        self.assertEqual(self.material_qty(), 30)
        units = self.call(PREP, "public.hq_pallet_candidates_v1199c122", f"'{W1}'::uuid", f"'{LOT_1}'::uuid")
        self.assertEqual([u["state"] for u in units["units"]], ["done", "unused"])  # 全量の基は、量を直しても使い切り
        self.assertEqual(units["next_no"], 2)
        self.assertTrue(self.fix(first["entry_id"], 30)["already"])
        hist = self.sql(f"select count(*) from public.hq_works_v1500, jsonb_array_elements(history) h where id='{W1}' and h->>'action'='パレット／基の使った量を直す'", True)
        self.assertEqual(hist, "1")
        for bad in ("0", "-1"):
            self.assert_rejected(PREP, "public.hq_work_pallet_fix_v1199c223", f"'{W1}'::uuid", f"'{first['entry_id']}'::uuid", bad)
        self.assert_rejected(OTHER, "public.hq_work_pallet_fix_v1199c223", f"'{W1}'::uuid", f"'{first['entry_id']}'::uuid", "31")
        self.assert_rejected(PREP, "public.hq_work_pallet_fix_v1199c223", f"'{W1}'::uuid", f"'{first['entry_id']}'::uuid", "999")  # ロットの残りを超える

    def test_full_use_is_capped_by_lot_remaining(self):
        self.reset(); self.prepare_sheet_lot(qty=10)
        first = self.use(W1, LOT_1, 1, "全量", None, None, None, None, "72300000-0000-0000-0000-000000000011")
        self.assertEqual(first["used_qty"], 10)  # 基の平均（42）ではなく、ロットに残っている量
        self.assert_rejected(PREP, "public.hq_work_pallet_use_v1199c123", f"'{W1}'::uuid", f"'{LOT_1}'::uuid", "2", "'全量'", "null", "null", "null", "null", "'72300000-0000-0000-0000-000000000012'::uuid")


if __name__ == "__main__":
    unittest.main()
