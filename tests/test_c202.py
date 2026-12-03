"""c202：AIのまとめに GAP の行を出さない／予定と確定の共有文に最後の注意書きを入れない。"""
import json, re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class C202Tests(unittest.TestCase):
    def test_summary_drops_gap_lines(self):
        src = (ROOT / 'js/38-c165-ai.js').read_text(encoding='utf-8')
        fn = re.search(r'function c202NoGap\(t\)\{.*?\n', src).group(0)
        cases = ["・キャベツが足りません\n・GAP認証の期限が近いです\n・白菜 30kg 余り", "・JGAPの期限が近い", ""]
        out = subprocess.run(['node', '-e', fn + f'process.stdout.write(JSON.stringify({json.dumps(cases, ensure_ascii=False)}.map(c202NoGap)))'],
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), ["・キャベツが足りません\n・白菜 30kg 余り", "・該当するデータはありません", ""])
        self.assertIn('lines(c202NoGap(sum.body))', src)

    def test_edge_function_summary_has_no_gap(self):
        ts = (ROOT / 'supabase/functions/seika-ai/index.ts').read_text(encoding='utf-8')
        plan = ts[ts.index('const plan: Record'):ts.index('const facts')]
        self.assertNotIn("data('gap')", plan)
        self.assertIn('GAP（認証）のことは書かない', ts)

    def test_share_text_has_no_footer_note(self):
        src = (ROOT / 'js/34-c153-buyer-gap.js').read_text(encoding='utf-8')
        self.assertNotIn('本社は積み込み表に入らないので比べていません。");', src)


if __name__ == '__main__':
    unittest.main()
