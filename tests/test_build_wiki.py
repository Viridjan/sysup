"""The wiki built from README.md and docs/ (2026-12-21): every relative link must reach a page or a repo file."""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class WikiTests(unittest.TestCase):
    def test_every_page_is_built_and_links_resolve(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, "-B", ROOT / ".github/build-wiki.py", tmp], check=True)
            pages = {p.stem: p.read_text() for p in Path(tmp).glob("*.md")}
        self.assertEqual(set(pages), {"Home", "TODO", "_Sidebar", "_Footer"} | {p.stem for p in (ROOT / "docs").glob("*.md")})
        blob = "https://github.com/Viridjan/sysup/blob/main/"
        for name, text in pages.items():
            for target in re.findall(r"\]\(([^)\s]+)\)", text):
                if target.startswith(blob):
                    self.assertTrue((ROOT / target[len(blob):]).exists(), f"{name}: {target}")
                elif not re.match(r"[a-z]+:|#", target):
                    self.assertIn(target.split("#")[0], pages, f"{name}: {target}")

    def test_every_page_is_in_the_index(self):
        listed = re.findall(r"^- \[[^]]+\]\(([^)]+)\.md\): ", (ROOT / "docs/index.md").read_text(), re.M)
        self.assertEqual(sorted(listed), sorted(["../TODO"] + [p.stem for p in (ROOT / "docs").glob("*.md") if p.stem != "index"]))


if __name__ == "__main__":
    unittest.main()
