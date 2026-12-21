"""sysup-kde-colors: Dux's DankMatugen colours into kdeglobals before Plasma starts."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/.local/bin/sysup-kde-colors"


class KdeColorsTests(unittest.TestCase):
    def setUp(self):
        t = Path(tempfile.mkdtemp())
        (t / "data/color-schemes").mkdir(parents=True)
        (t / "cfg").mkdir()
        self.src = t / "data/color-schemes/DankMatugen.colors"
        self.dst = t / "cfg/kdeglobals"
        self.env = dict(os.environ, XDG_DATA_HOME=str(t / "data"), XDG_CONFIG_HOME=str(t / "cfg"))

    def run_script(self):
        r = subprocess.run([str(SCRIPT)], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return self.dst.read_text()

    def test_colour_groups_replaced_rest_kept(self):
        self.src.write_text("[General]\nName=Dank\n\n[Colors:Window]\nBackgroundNormal=1,1,1\n\n[WM]\nactiveBackground=2,2,2\n")
        self.dst.write_text("[General]\nColorScheme=WindowsModernLight\nfont=Noto Sans\n\n"
                            "[Colors:Window]\nBackgroundNormal=9,9,9\n\n[Colors:Header][Inactive]\nX=1\n\n[Icons]\nTheme=breeze\n")
        out = self.run_script()
        self.assertIn("ColorScheme=DankMatugen", out)
        self.assertNotIn("WindowsModernLight", out)
        self.assertIn("font=Noto Sans", out)
        self.assertIn("[Icons]\nTheme=breeze", out)
        self.assertIn("BackgroundNormal=1,1,1", out)
        self.assertNotIn("9,9,9", out)
        self.assertNotIn("[Colors:Header][Inactive]", out)
        self.assertIn("activeBackground=2,2,2", out)
        self.assertNotIn("Name=Dank", out)
        self.assertEqual(self.run_script(), out)   # a second run changes nothing

    def test_no_scheme_file_leaves_kdeglobals_alone(self):
        self.dst.write_text("[General]\nColorScheme=X\n")
        self.assertEqual(self.run_script(), "[General]\nColorScheme=X\n")


if __name__ == "__main__":
    unittest.main()
