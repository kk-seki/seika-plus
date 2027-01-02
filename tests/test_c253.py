"""c253：ホーム画面（上の見出し）の「＋」が「SEIKA」から離れていたのを近づける。"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class C253Tests(unittest.TestCase):
    def test_title_plus_is_close(self):
        css = (ROOT / "css" / "01-base.css").read_text(encoding="utf-8")
        rules = re.findall(r"\.softLogoTitle \.titleLogoPlus\{([^}]*)\}", css)
        self.assertTrue(rules)
        self.assertIn("margin-left:-0.22em !important", rules[-1])

    def test_cache_name_bumped(self):
        sw = (ROOT / "sw.js").read_text(encoding="utf-8")
        m = __import__('re').search(r'CACHE_NAME="seika-static-v1\.200-c(\d+)-r\d+"', sw)
        self.assertTrue(m and int(m.group(1)) >= 253)  # c254以降は番号が上がる


if __name__ == "__main__":
    unittest.main()
