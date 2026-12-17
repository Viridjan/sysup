"""sysup-gtk-restore: undoes the GTK settings a Plasma login wrote through the repo links."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/.local/bin/sysup-gtk-restore"


class GtkRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.repo = self.tmp / "repo"
        g = self.repo / "gtk-3.0"
        g.mkdir(parents=True)
        (g / "settings.ini").write_text("[Settings]\ngtk-application-prefer-dark-theme=true\n")
        (g / "gtk.css").write_text('@import url("dank-colors.css");\n')
        git = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(git + ["add", "."], check=True)
        subprocess.run(git + ["commit", "-qm", "x"], check=True)
        self.cfg = self.tmp / "config"
        self.cfg.mkdir()
        (self.cfg / "gtk-3.0").symlink_to(g)
        bin_ = self.tmp / "bin"
        bin_.mkdir()
        (bin_ / "gsettings").write_text(f'#!/bin/sh\necho "$*" >> {self.tmp}/calls\n')
        (bin_ / "gsettings").chmod(0o755)
        self.env = dict(os.environ, XDG_CONFIG_HOME=str(self.cfg), PATH=f"{bin_}:{os.environ['PATH']}")
        self.g = g

    def run_script(self):
        return subprocess.run([str(SCRIPT)], env=self.env, capture_output=True, text=True)

    def calls(self):
        p = self.tmp / "calls"
        return p.read_text() if p.exists() else ""

    def test_kde_write_is_undone(self):
        (self.g / "settings.ini").write_text("[Settings]\ngtk-application-prefer-dark-theme=false\n")
        (self.g / "gtk.css").write_text('@import url("dank-colors.css");\n@import \'colors.css\';\n')
        (self.g / "colors.css").write_text("@define-color x #fff;\n")
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("dark-theme=true", (self.g / "settings.ini").read_text())
        self.assertNotIn("colors.css'", (self.g / "gtk.css").read_text())
        self.assertFalse((self.g / "colors.css").exists())
        self.assertIn("reset org.gnome.desktop.interface cursor-theme", self.calls())

    def test_own_edit_without_kde_marker_is_kept(self):
        (self.g / "settings.ini").write_text("[Settings]\ngtk-font-name=Mine 11\n")
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Mine 11", (self.g / "settings.ini").read_text())
        self.assertEqual(self.calls(), "")


if __name__ == "__main__":
    unittest.main()
