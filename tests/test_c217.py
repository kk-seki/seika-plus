"""c217：作業終了の取り消し（下処理班も・日報の保存前まで）、下処理の見守り（管理者だけ）、原料の言葉、入力者の表示をなくす。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / 'db/091_本社下処理_作業終了の取り消しと見守り.sql'


class C217Tests(unittest.TestCase):
    def test_sql_undo(self):
        sql = SQL.read_text(encoding='utf-8')
        body = sql.split('hq_prep_end_undo_v1199c217(p_work_id uuid', 1)[1].split('end $function$', 1)[0]
        self.assertIn("hq_actor_v1400(array['admin','hq_worker','hq_prep'])", body)
        self.assertIn("w.report_entered_at is not null then raise", body)
        self.assertIn("w.status<>'入力待ち'", body)
        self.assertIn("end_reason='作業終了' and end_at=w.ended_at", body)
        self.assertIn("いまほかの作業に入っています", body)
        self.assertIn("status='作業中',ended_at=null", body)
        self.assertIn("'作業終了を取り消し'", body)
        self.assertIn("for update", body)

    def test_sql_watch_admin_only_and_recorded(self):
        sql = SQL.read_text(encoding='utf-8')
        body = sql.split('function public.hq_prep_watch_v1199c217()', 1)[1].split('end $function$', 1)[0]
        self.assertIn("seika_require_role_v1240(array['admin'])", body)
        self.assertIn("app_perf_logs_v1199c152", body)
        self.assertRegex(sql, r"seika_mark_sql_applied\('091'")
        self.assertGreaterEqual(int(re.search(r'SEIKA_SQL_LATEST="(\d+)"', (ROOT / 'js/43-c191-sql-check.js').read_text(encoding='utf-8')).group(1)), 91)

    def test_app(self):
        hq = (ROOT / 'js/04-honsha.js').read_text(encoding='utf-8')
        self.assertNotIn('入力者：${esc(signature', hq)
        self.assertIn("hq_prep_end_undo_v1199c217", hq)
        self.assertIn("hq_prep_watch_v1199c217", hq)
        self.assertRegex(hq, r'db\.role==="admin"\?`<button[^`]*h2C217WatchPage')
        self.assertIn("if(db.role!=='admin')return alert('見守りは管理者だけ", hq)
        rep = (ROOT / 'js/25-c117-prep-report.js').read_text(encoding='utf-8')
        self.assertIn('在庫数：', rep)
        self.assertIn('残り在庫：', rep)
        self.assertNotIn('予約可能残数', rep)
        self.assertNotIn('現在数：', rep)
        self.assertIn('入荷数', rep)


if __name__ == '__main__':
    unittest.main()
