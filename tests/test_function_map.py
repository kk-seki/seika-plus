"""c135：完全に置き換わって使われない古い関数の定義が、また増えていないかを確かめる（tools/function_map.js）。"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class FunctionMapTests(unittest.TestCase):
    def run_tool(self, *args):
        if not shutil.which("node"):
            self.skipTest("node がありません")
        r = subprocess.run(["node", str(ROOT / "tools" / "function_map.js"), *args], capture_output=True, text=True, cwd=ROOT, timeout=120)
        if r.returncode and "が見つかりません" in r.stderr:
            self.skipTest("acorn がありません")
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_no_dead_definitions(self):
        dead = json.loads(self.run_tool("--dead"))
        self.assertEqual(dead, [], "使われていない古い定義があります。node tools/function_map.js --dead で確認し、削除してください。")

    def test_override_counts_do_not_grow(self):
        """c192：同じ関数の上書きの回数を増やさない（ラチェット）。新しい機能は上書きでなく、本体に足すか新しい名前の関数にする。
        整理して回数が減ったら、tools/override_baseline.json を node tools/function_map.js --counts で作り直す。"""
        now = json.loads(self.run_tool("--counts"))
        base = json.loads((ROOT / "tools" / "override_baseline.json").read_text(encoding="utf-8"))
        grew = {k: (base.get(k, 1), v) for k, v in now.items() if v > base.get(k, 1)}
        self.assertEqual(grew, {}, "関数の上書きが増えています（前→今）。上書きせずに本体へ足してください。")
        shrank = {k: (v, now.get(k, 1)) for k, v in base.items() if now.get(k, 1) < v}
        self.assertEqual(shrank, {}, "上書きが減りました。node tools/function_map.js --counts > tools/override_baseline.json で基準を下げてください。")


if __name__ == "__main__":
    unittest.main()
