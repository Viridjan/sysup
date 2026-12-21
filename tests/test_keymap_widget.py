import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/.local/bin/keymap-widget"


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.root = Path(self.tmp.name)
        repo = t / "kb"
        (repo / "config").mkdir(parents=True)
        (repo / "config/kb.keymap").write_text("/ { keymap { compatible = \"zmk,keymap\"; }; };\n")
        (repo / "config/info.json").write_text("{}")
        (repo / "config/west.yml").write_text("manifest:\n  remotes:\n    - name: urob\n      url-base: https://example.invalid/urob\n"
                                              "  projects:\n    - name: zmk-helpers\n      remote: urob\n      revision: v0.3\n")
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-qm", "kb"], check=True)
        bin_ = t / "bin"
        bin_.mkdir()
        # keymap parse prints raw bindings; draw records its arguments; rsvg-convert writes the -o file.
        (bin_ / "keymap").write_text('#!/bin/sh\necho "$@" >> "$CALLS"\ncase " $* " in *" parse "*) printf "a:\\n  - \'&td_shift\'\\n  - {t: \'&mkp LCLK\', h: X}\\n";;'
                                     ' *) cat "$4" >> "$CALLS"; echo "<svg/>";; esac\n')
        (bin_ / "rsvg-convert").write_text('#!/bin/sh\nwhile [ "$1" != -o ]; do shift; done; echo png > "$2"\n')
        for f in bin_.iterdir():
            f.chmod(0o755)
        self.env = patch.dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", CALLS=str(t / "calls"))
        self.env.start()
        cache = t / "cache"
        (cache / "keymap-widget/zmk-helpers-v0.3/include").mkdir(parents=True)   # already cloned: no network
        self.kw = runpy.run_path(str(SCRIPT))["main"].__globals__
        self.kw.update(CACHE=cache, OUT=cache / "keymap-widget/keymap.png", DMS=cache / "dms", KITTY=t / "kitty.conf")
        (t / "kitty.conf").write_text("# x\nbackground #101112\nbackground_opacity 0.7\ncolor0 #202122\n")
        (bin_ / "dms").write_text("#!/bin/sh\n")
        (bin_ / "dms").chmod(0o755)
        self.repo = repo

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_draws_the_chosen_layers_from_the_ref_with_tidy_labels(self):
        self.kw["render"](str(self.repo), "main", "config/kb.keymap", ["qwerty", "-1"])
        calls = (self.root / "calls").read_text()
        self.assertIn("-j", calls)
        self.assertIn("info.json -s qwerty\n", calls)
        self.assertIn("'$$mdi:apple-keyboard-shift$$'", calls)   # key names become symbols
        self.assertIn("'$$mdi:mouse-left-click-outline$$'", calls)
        self.assertNotIn("&td_", calls)
        self.assertEqual(self.kw["OUT"].read_text(), "png\n")
        self.assertIn("zmk-helpers-v0.3/include", self.kw["helpers_include"](self.repo / "config")[0])

    def test_colours_come_from_the_terminal(self):
        self.assertIn('<svg w="1"><rect width="100%" height="100%" rx="15" fill="#101112"/><g>', self.kw["card"]('<svg w="1"><g>'))
        self.assertIn("fill: #202122", self.kw["css"]())

    def test_layers_share_one_keyboard(self):
        parsed = ("layers:\n  qwerty:\n  - Q\n  - {t: A, h: LCTRL}\n  - {t: '', h: '-1'}\n"
                  "  '-1':\n  - F1\n  - {t: '=', h: X}\n  - {type: held}\n"
                  "  '+1':\n  - ''\n  - '['\n  - {t: ▽, type: trans}\ncombos:\n- p: [0, 1]\n  k: ESC\n")
        out = self.kw["overlay"](parsed, ["qwerty", "-1", "+1"])
        self.assertIn("  - {t: Q, tl: F1}\n  - {t: A, h: LCTRL, tl: '=', tr: '['}\n  - {t: '', h: '-1', type: to-tl}\n", out)
        self.assertIn("- p: [0, 1]\n  a: top\n", out)

    def test_glyphs_become_symbols_rsvg_can_draw(self):
        svg = '<defs><svg id="mdi:x">\n<svg xmlns="http://www.w3.org/2000/svg" id="mdi-x" viewBox="0 0 24 24"><path d="M0"/></svg>\n</svg></defs>'
        self.assertEqual(self.kw["rsvg_glyphs"](svg), '<defs><symbol id="mdi:x" viewBox="0 0 24 24"><path d="M0"/></symbol></defs>')

    def test_split_halves_move_half_a_key_apart(self):
        info = {"layouts": {"l": {"layout": [{"x": 0}, {"x": 1}, {"x": 2}, {"x": 6}, {"x": 7}]}}}
        xs = [k["x"] for k in self.kw["close_split"](info)["layouts"]["l"]["layout"]]
        self.assertEqual(xs, [0, 1, 2, 3.5, 4.5])

    def test_state_follows_the_ref_not_the_working_tree(self):
        before = self.kw["state"](str(self.repo), "main", "config")
        (self.repo / "config/kb.keymap").write_text("changed, not committed\n")
        self.assertEqual(self.kw["state"](str(self.repo), "main", "config"), before)


if __name__ == "__main__":
    unittest.main()


class LayerKeyTests(unittest.TestCase):
    def test_layer_names_move_to_the_hold_slot(self):
        # 2026-12-20, user: +1, -1 and game all in the lower part of the key, like &lt RAISE SPACE.
        f = runpy.run_path(str(SCRIPT))["layer_holds"]
        parsed = ("layers:\n  qwerty:\n  - TAB\n  - '-1'\n  - {t: SPACE, h: '+1'}\n  - 'game'\n"
                  "  '-1':\n  - F1\n  '+1':\n  - LT\n  game:\n  - Q\n")
        self.assertEqual(f(parsed), "layers:\n  qwerty:\n  - TAB\n  - {t: '', h: '-1'}\n  - {t: SPACE, h: '+1'}\n"
                                    "  - {t: '', h: 'game'}\n  '-1':\n  - F1\n  '+1':\n  - LT\n  game:\n  - Q\n")
