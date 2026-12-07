"""c223：前の日の半端を引き継ぐ・休憩の再開の押し忘れ（知らせ・いちばん上・作業を始めた時刻）・12/5の作業時間を戻す。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C223Tests(unittest.TestCase):
    def test_sql_094_carry_over(self):
        sql = (ROOT / 'db/094_本社下処理_前の日の半端を引き継ぐ.sql').read_text(encoding='utf-8')
        helper = sql.split('function public.hq_c223_unit_state(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn('hq_c117_available_qty(l.id,p_work_id)', helper)
        self.assertIn('excess:=s-truth', helper)
        self.assertIn('cut:=least(rem[i],excess)', helper)
        cand = sql.split('function public.hq_pallet_candidates_v1199c122(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn('hq_c223_unit_state(l.id,w.id)', cand)
        use = sql.split('function public.hq_work_pallet_use_v1199c123(', 1)[1].split('end $f$;', 1)[0]
        self.assertIn('hq_c223_unit_state(l.id,w.id)', use)
        self.assertNotIn('select v_unit_total-coalesce(sum(e.used_qty),0) into before_qty', use)
        self.assertIn("perform public.hq_c117_guard_reservations(w.id);", use)
        self.assertRegex(sql, r"seika_mark_sql_applied\('094'")

    def test_sql_095_data_fix(self):
        sql = (ROOT / 'db/095_本社下処理_12月5日キャベツの作業時間を戻す.sql').read_text(encoding='utf-8')
        self.assertIn("ecdeeedd-df4e-43d7-ba01-6804e438fd5f", sql)
        self.assertIn("'2026-12-05 12:30:00+09','2026-12-05 15:30:00+09'", sql)
        self.assertIn("start_at='2026-12-05 15:41:44+09'", sql)
        self.assertIn("12/5の作業時間を記録どおりに戻す", sql)  # 2回目は何もしない
        self.assertRegex(sql, r"seika_mark_sql_applied\('095'")
        latest = int(re.search(r'SEIKA_SQL_LATEST="(\d+)"', (ROOT / 'js/43-c191-sql-check.js').read_text(encoding='utf-8')).group(1))
        self.assertGreaterEqual(latest, 95)

    def test_app_break(self):
        js = (ROOT / 'js/04-honsha.js').read_text(encoding='utf-8')
        self.assertIn('const C223_LONG_BREAK_MIN=60;', js)
        self.assertIn('${h2C223LongBreakHtml(w,null,false)}', js)  # いま動いている作業の一覧
        self.assertIn('if(w.pause_kind)body+=h2PauseControlsHtml(w,pauses);', js)  # 休憩中はいちばん上
        self.assertIn('if(active&&h2CanPrep()&&!w.pause_kind)body+=h2PauseControlsHtml(w,pauses);', js)
        self.assertIn('id="c223ResumeAt"', js)
        self.assertIn("Object.assign(args,{p_staff_ids:people,p_at:at})}", js)


if __name__ == '__main__':
    unittest.main()
