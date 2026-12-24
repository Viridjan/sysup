"""Claude's session-start hook and the osb launcher."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOOK = ROOT / "dotsets/viridjan/claude/.claude/open-todos.sh"


class SessionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {**os.environ, "HOME": tmp.name, "XDG_RUNTIME_DIR": tmp.name}
        self.env.pop("CLAUDE_CONFIG_DIR", None)

    def hook(self, cwd):
        r = subprocess.run(["bash", str(HOOK)], input=json.dumps({"session_id": cwd.name, "cwd": str(cwd)}),
                           env=self.env, capture_output=True, text=True, check=True)
        return json.loads(r.stdout)["systemMessage"] if r.stdout else ""

    def test_todos_and_suggestions_are_both_shown(self):
        # 2026-12-24, user: every Claude reads SUGGESTIONS.md alongside TODO.md.
        for name, files in {"both": ("TODO.md", "SUGGESTIONS.md"), "sug": ("SUGGESTIONS.md",), "none": ()}.items():
            d = self.home / "Projects" / name
            d.mkdir(parents=True)
            for f in files:
                (d / f).write_text("## Desk\n- [ ] a task\n" if f == "TODO.md" else "## 2026-12-24 from x\n\n### Do this\n- What: y\n")
        p = self.home / "Projects"
        both = self.hook(p / "both")
        self.assertIn("    - a task\n", both)
        self.assertIn("Suggestions in both/SUGGESTIONS.md (1, not applied yet):\n  - Do this\n", both)
        self.assertNotIn("TODO", self.hook(p / "sug"))
        self.assertEqual(self.hook(p / "none"), "")
        self.assertIn("Suggestions in ~/Projects:\n  both: 1\n  sug: 1\n", self.hook(p))

    def test_osb_runs_the_newest_plugin_version(self):
        osb = ROOT / "scripts/.local/bin/osb"
        run = lambda: subprocess.run([str(osb), "x"], env=self.env, capture_output=True, text=True)
        self.assertIn("not installed", run().stderr)
        for v in ("0.9.0", "0.24.1"):
            b = self.home / ".claude/plugins/cache/obsidian-second-brain/obsidian-second-brain" / v / "bin"
            b.mkdir(parents=True)
            (b / "osb").write_text(f'#!/bin/sh\necho {v} "$@"\n')
            (b / "osb").chmod(0o755)
        self.assertEqual(run().stdout, "0.24.1 x\n")

    @unittest.skipUnless(shutil.which("stow"), "no stow")
    def test_python_caches_do_not_stop_stow(self):
        pkg = self.home / "repo/scripts"
        for d in (pkg, self.home):
            (d / ".local/bin/__pycache__").mkdir(parents=True)
            (d / ".local/bin/__pycache__/x.pyc").write_text("x")
        (pkg / ".local/bin/tool").write_text("x")
        shutil.copy(ROOT / "scripts/.stow-local-ignore", pkg)
        subprocess.run(["stow", "--restow", "--no-folding", "-t", str(self.home), "scripts"], cwd=self.home / "repo",
                       env=self.env, check=True, capture_output=True)
        self.assertTrue((self.home / ".local/bin/tool").is_symlink())


if __name__ == "__main__":
    unittest.main()
