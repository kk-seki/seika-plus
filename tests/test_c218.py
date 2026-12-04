"""c218：利用状況の「よく開いた画面」に、英語の名前のまま出る画面がないこと。"""
import re, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C218Tests(unittest.TestCase):
    def test_every_screen_has_japanese_name(self):
        src = "\n".join(p.read_text(encoding='utf-8') for p in sorted((ROOT / 'js').glob('*.js')))
        names = set(re.findall(r"setScreen\(\s*[\"']([A-Za-z0-9_]+)[\"']", src))
        usage = (ROOT / 'js/39-c168-usage.js').read_text(encoding='utf-8')
        body = usage[usage.index('const SCREEN={'):usage.index('};', usage.index('const SCREEN={'))]
        have = set(re.findall(r'([A-Za-z0-9_]+):"', body))
        self.assertEqual(sorted(names - have), [], '利用状況で日本語の名前がない画面があります（js/39-c168-usage.js の SCREEN に足してください）')
        for n in ('v1103QualityListPage', 'hqIshiokaView', 'excessCandidatePage'):
            self.assertIn(n, have)


if __name__ == '__main__':
    unittest.main()
