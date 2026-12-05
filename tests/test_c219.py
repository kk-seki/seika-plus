"""c219：利用状況の「困っている所」（エラーが出た回数と場所・迷っている所・重い画面）。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C219Tests(unittest.TestCase):
    def test_sql(self):
        sql = (ROOT / 'db/092_利用状況_困っている所.sql').read_text(encoding='utf-8')
        body = sql.split('function public.usage_detail_v1199c219(', 1)[1].split('$u$;', 1)[0]
        self.assertIn('if not public.can_view_usage_v1199c168() then', body)
        for key in ("'errors'", "'pingpong'", "'stay'", "'heavy'", "kind = 'screen'", "kind = 'error'", 'sec <= 1800', 'win = 3', 'ms <= 60000'):
            self.assertIn(key, body)
        self.assertIn('stable', body)
        self.assertRegex(sql, r"seika_mark_sql_applied\('092'")
        self.assertGreaterEqual(int(re.search(r'SEIKA_SQL_LATEST="(\d+)"', (ROOT / 'js/43-c191-sql-check.js').read_text(encoding='utf-8')).group(1)), 92)

    def test_logger(self):
        js = (ROOT / 'js/33-c152-perf.js').read_text(encoding='utf-8')
        self.assertIn('add("screen",s,null,null,{})', js)
        self.assertIn('add("error",t,null,null,{})', js)
        self.assertIn('window.alert=w', js)
        self.assertIn('.slice(0,120)', js)

    def test_page(self):
        js = (ROOT / 'js/39-c168-usage.js').read_text(encoding='utf-8')
        self.assertIn('困っている所を見る', js)
        self.assertIn('callRpc("usage_detail_v1199c219"', js)
        for h in ('エラー・注意の知らせ', '迷っている所', '行ったり来たり', '重い・固まった画面'):
            self.assertIn(h, js)


if __name__ == '__main__':
    unittest.main()
