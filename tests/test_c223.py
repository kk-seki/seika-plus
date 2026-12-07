"""c223：基ごとの使った量を直す・休憩の再開の押し忘れ（知らせ・いちばん上・作業を始めた時刻）・12/5の作業時間を戻す。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C223Tests(unittest.TestCase):
    def test_sql_095_fix_unit_qty(self):
        sql = (ROOT / 'db/095_本社下処理_基ごとの使った量を直す.sql').read_text(encoding='utf-8')
        fix = sql.split('function public.hq_work_pallet_fix_v1199c223(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn("w.status<>'作業中' or w.confirm_status<>'未確定'", fix)
        self.assertIn('set qty=greatest(coalesce(qty,0)-e.used_qty+new_used,0)', fix)
        self.assertIn('hq_c117_guard_reservations(w.id)', fix)
        self.assertIn("'パレット／基の使った量を直す'", fix)
        cand = sql.split('function public.hq_pallet_candidates_v1199c122(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn("remaining:=case when all_used then 0", cand)
        use = sql.split('function public.hq_work_pallet_use_v1199c123(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn("case when bool_or(e.mode='全量') then 0", use)
        self.assertIn("used:=least(before_qty,greatest(round(coalesce(public.hq_c117_available_qty(l.id,w.id),0)-coalesce(mt.qty,0),6),0));", use)
        self.assertNotIn('hq_c223_unit_state', sql)  # 番号順の推定はしない（基は順番に使わない）
        self.assertRegex(sql, r"seika_mark_sql_applied\('095', '095_本社下処理_基ごとの使った量を直す.sql'\)")

    def test_sql_094_data_fix(self):
        sql = (ROOT / 'db/094_本社下処理_12月5日キャベツの作業時間を戻す.sql').read_text(encoding='utf-8')
        self.assertIn("ecdeeedd-df4e-43d7-ba01-6804e438fd5f", sql)
        self.assertIn("'2026-12-05 12:30:00+09','2026-12-05 15:30:00+09'", sql)
        self.assertIn("12/5の作業時間を記録どおりに戻す", sql)
        self.assertRegex(sql, r"seika_mark_sql_applied\('094'")

    def test_app(self):
        js = (ROOT / 'js/04-honsha.js').read_text(encoding='utf-8')
        self.assertIn("btnAttr('h2C223FixOpen',[m.work_id,e.entry_id,e.used_qty,c.qty_unit])}>量を直す</button>", js)
        self.assertIn("r2('hq_work_pallet_fix_v1199c223',{p_work_id:workId,p_entry_id:entryId,p_used_qty:q})", js)
        self.assertIn('const C223_LONG_BREAK_MIN=60;', js)
        self.assertIn('${h2C223LongBreakHtml(w,null,false)}', js)
        self.assertIn('if(w.pause_kind)body+=h2PauseControlsHtml(w,pauses);', js)
        self.assertIn('id="c223ResumeAt"', js)
        self.assertIn("Object.assign(args,{p_staff_ids:people,p_at:at})}", js)


if __name__ == '__main__':
    unittest.main()
