"""c252：ログイン画面の「＋」を大きく（「SEIKA」の文字の約7割）。"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class C252Tests(unittest.TestCase):
    def test_logo_plus_is_large(self):
        css = (ROOT / "css" / "01-base.css").read_text(encoding="utf-8")
        rules = re.findall(r"\.opsLogoPlus\{([^}]*)\}", css)
        self.assertTrue(rules)
        last = rules[-1]
        self.assertIn("clamp(38px, 11.2vw, 52px) !important", last)
        self.assertIn("margin-left:2px !important", last)

    def test_cache_name_bumped(self):
        sw = (ROOT / "sw.js").read_text(encoding="utf-8")
        self.assertIn('CACHE_NAME="seika-static-v1.200-c252-r1"', sw)


if __name__ == "__main__":
    unittest.main()
