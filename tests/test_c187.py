"""c187：操作ガイドを c167〜c186 の機能に合わせた（見出しで探して直す・足す）。"""
import json, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class C187Tests(unittest.TestCase):
    def test_guide_patch(self):
        js = (ROOT / 'js/41-c187-guide-update.js').read_text(encoding='utf-8')
        prog = """
        const mk=t=>({title:t,steps:[]});
        var V195_ROLE_GUIDES={admin:{sections:[{title:'QRを入庫する',steps:['入庫日と品名を選びます。品名はマスター候補から選択してください。','数量を入力します。ダンボール・コンテナ・紙袋は量目も入力します。','x']},
          {title:'下処理で休憩・中断・再開する',steps:['戻ったら「再開」を押して、この作業に戻る人を選びます。','y']},mk('伝票（納品書・請求書）を発行する'),mk('出荷予定と確定のちがいを担当者に送る'),
          mk('GAP一覧を取り込む・有効期限を確認する'),mk('管理機能と不具合報告を確認する'),{title:'下処理日報を確認して社員へ送る',steps:['まず「下書きを保存する」を押し、内容が…']}]},
          worker:{sections:[{title:'QRを入庫する',steps:['入庫日と品名を選びます。品名はマスター候補から選択してください。','数量を入力します。ダンボール・コンテナ・紙袋は量目も入力します。']}]}};
        """ + js + js + """
        console.log(JSON.stringify(V195_ROLE_GUIDES));
        """
        res = subprocess.run(['node', '-e', prog], capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        g = json.loads(res.stdout)
        a = {s['title']: s for s in g['admin']['sections']}
        qr = a['QRを入庫する']['steps']
        self.assertIn('じゃが芋（選ぶと品種が出ます）', qr[0])
        self.assertIn('長茄子は茄子とは別の品目', qr[0])
        self.assertIn('フレコン', qr[1])
        self.assertTrue(qr[2].startswith('フレコンで量目が少ないもの（半端）'))
        self.assertIn('半端 〇袋・〇kg の貼り紙を作る', qr[-1])
        self.assertEqual(len(qr), 5)  # 2回読んでも増えない
        p = a['下処理で休憩・中断・再開する']['steps']
        self.assertIn('この人たちで再開する', p[1])
        self.assertIn('戻ったのを取り消す', p[2])
        self.assertEqual(len(p), 4)
        self.assertIn('今川便', a['伝票（納品書・請求書）を発行する']['steps'][0])
        gap = a['出荷予定と確定のちがいを担当者に送る']['steps']
        self.assertTrue(any('別便' in x for x in gap) and any('レタスの重量のブレ' in x for x in gap))
        self.assertIn('朝8時', a['GAP一覧を取り込む・有効期限を確認する']['steps'][0])
        self.assertIn('「戻って編集する」だけが出る', a['下処理日報を確認して社員へ送る']['steps'][0])
        titles = [s['title'] for s in g['admin']['sections']]
        self.assertEqual(titles.count('アカウント別の利用状況を見る（見られる人だけ）'), 1)
        self.assertEqual(titles.index('アカウント別の利用状況を見る（見られる人だけ）'), titles.index('管理機能と不具合報告を確認する') + 1)
        self.assertIn('じゃが芋', g['worker']['sections'][0]['steps'][0])


if __name__ == '__main__':
    unittest.main()
