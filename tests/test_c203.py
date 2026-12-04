"""c203：保管場所「その他」を「第4冷蔵庫」に。棚卸しは第2冷蔵庫に入れる。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C203Tests(unittest.TestCase):
    def test_js_locations(self):
        core = (ROOT / 'js/02-core.js').read_text(encoding='utf-8')
        self.assertIn('const QR_STORAGE_LOCATIONS=["第2冷蔵庫","第3冷蔵庫","片岡冷蔵庫","第4冷蔵庫"];', core)
        self.assertIn('const QR_COUNT_STORAGE_BY_ROOM={room2:["第2冷蔵庫","片岡冷蔵庫","第4冷蔵庫"],room3:["第3冷蔵庫"]};', core)
        inv = (ROOT / 'js/03-inventory.js').read_text(encoding='utf-8')
        self.assertIn('"第4冷蔵庫":{"vi":"Kho lạnh số 4"', inv)

    def test_sql(self):
        sql = (ROOT / 'db/090_保管場所その他を第4冷蔵庫に.sql').read_text(encoding='utf-8')
        self.assertIn("update public.qr_lots set storage_location = '第4冷蔵庫'", sql)
        self.assertIn("set local session_replication_role = origin;", sql)
        self.assertIn("('第2冷蔵庫','第3冷蔵庫','片岡冷蔵庫','第4冷蔵庫')", sql)
        self.assertIn("not in ('第2冷蔵庫', '片岡冷蔵庫', '第4冷蔵庫'))", sql)
        self.assertRegex(sql, r"seika_mark_sql_applied\('090'")


if __name__ == '__main__':
    unittest.main()
