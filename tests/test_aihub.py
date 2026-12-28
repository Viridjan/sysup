"""aihub: opens Claude and the Obsidian vaults of three repos and stacks each set in one column, in order."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/.local/bin/aihub"
# Windows live in $T/w.json; every action is logged.
NIRI = r'''#!/usr/bin/env bash
case "$*" in
    "msg -j windows") jq -s . "$T/w.json" ;;
    "msg -j workspaces") echo '[{"idx":2,"is_focused":true}]' ;;
    "msg -j focused-window") echo "${FOCUSED:-null}" ;;
    *) echo "${*:3}" >>"$T/actions" ;;
esac
'''
WIN = r'''n=$(($(wc -l <"$T/w.json") + 1))
jq -nc --argjson i "$n" --argjson p $$ --arg a "$app" --arg t "$title" \
    '{id:$i,pid:$p,app_id:$a,title:$t,workspace_id:1,is_floating:false,layout:{pos_in_scrolling_layout:[$i,1]}}' >>"$T/w.json"
'''
KITTY = '#!/usr/bin/env bash\necho "kitty $*" >>"$T/started"\napp=kitty title=x\n' + WIN + "exec sleep 5\n"
OBSIDIAN = '#!/usr/bin/env bash\necho "obsidian $*" >>"$T/started"\napp=md.obsidian.Obsidian title="Home - ${1#*vault=key-} - Obsidian 1"\n' + WIN


class AihubTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.t = Path(d.name)
        (self.t / "bin").mkdir()
        (self.t / "w.json").touch()
        for r in ("supersystem", "llm-wiki", "sysup"):
            (self.t / "Projects" / r).mkdir(parents=True)
        for name, body in {"niri": NIRI, "kitty": KITTY, "obsidian": OBSIDIAN,
                           "pgrep": '#!/bin/sh\necho $CLAUDE_PID\n',
                           # every process: child of 1, on terminal $CLAUDE_TTY
                           "ps": '#!/bin/sh\ncase "$*" in *tty*) echo "${CLAUDE_TTY:-pts/1}" ;; *) echo " 1" ;; esac\n',
                           "notify-send": '#!/bin/sh\necho "$*" >>"$T/notes"\n'}.items():
            (self.t / "bin" / name).write_text(body)
            (self.t / "bin" / name).chmod(0o755)
        self.vaults("supersystem", "llm-wiki", "sysup")

    def vaults(self, *names):
        f = self.t / ".config/obsidian/obsidian.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"vaults": {f"key-{n}": {"path": f"{self.t}/Projects/{n}"} for n in names}}))

    def run_aihub(self, pid="", focused="null", tty="pts/1"):
        env = {**os.environ, "HOME": str(self.t), "T": str(self.t), "CLAUDE_PID": str(pid), "FOCUSED": focused, "CLAUDE_TTY": tty,
               "PATH": f"{self.t}/bin:{os.environ['PATH']}"}
        r = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
        read = lambda n: (self.t / n).read_text().splitlines() if (self.t / n).exists() else []
        return r, read("started"), read("actions")

    def test_two_stacks_in_order(self):
        r, started, actions = self.run_aihub()
        self.assertEqual(r.stderr, "")
        self.assertEqual([s.split()[2].rsplit("/", 1)[1] for s in started[:3]], ["supersystem", "llm-wiki", "sysup"])
        self.assertTrue(all("claude --continue" in s for s in started[:3]))
        self.assertEqual([s.split("key-")[1] for s in started[3:]], ["supersystem", "llm-wiki", "sysup"])
        joined = [a.split()[-1] for a in actions if a.startswith("consume-or-expel-window-left")]
        self.assertEqual(joined, ["2", "3", "5", "6"])
        self.assertEqual(actions.count("set-column-display tabbed"), 2)

    def test_lives_on_terminal_and_gives_the_focus_back(self):
        _, _, actions = self.run_aihub()
        moved = [a.split() for a in actions if a.startswith("move-window-to-workspace")]
        self.assertEqual([(m[2], m[-1]) for m in moved], [(str(i), "terminal") for i in range(1, 7)])
        after = [actions[i + 1] for i, a in enumerate(actions) if a == "set-column-display tabbed"]
        self.assertEqual(after, ["focus-workspace 2"] * 2)  # nothing had focus: back to the workspace

    def test_focus_returns_to_the_window(self):
        _, _, actions = self.run_aihub(focused='{"id":99}')
        self.assertEqual(actions.count("focus-window --id 99"), 2)
        self.assertEqual(actions[-1], "focus-window --id 99")

    def claude_in(self, repo):
        p = subprocess.Popen(["sleep", "30"], cwd=self.t / "Projects" / repo)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        return p.pid

    def test_a_terminal_already_open_joins_the_stack(self):
        # 2026-12-28, user: sysup's terminal was left out of the stack.
        pid = self.claude_in("sysup")
        (self.t / "w.json").write_text(json.dumps({"id": 1, "pid": pid, "app_id": "kitty", "title": "x", "workspace_id": 9,
                                                   "is_floating": False, "layout": {"pos_in_scrolling_layout": [1, 1]}}) + "\n")
        _, started, actions = self.run_aihub(pid)
        self.assertEqual(sum(s.startswith("kitty") for s in started), 2)
        self.assertIn("move-window-to-workspace --window-id 1 --focus false terminal", actions)
        joined = [a.split()[-1] for a in actions if a.startswith("consume-or-expel-window-left")]
        self.assertEqual(joined[:2], ["3", "1"])   # supersystem first, llm-wiki, then sysup's own
        self.assertFalse((self.t / "notes").exists())

    def test_background_claude_does_not_count(self):
        # 2026-12-28, user: llm-wiki never opened, its Remote Control service always runs.
        _, started, _ = self.run_aihub(self.claude_in("llm-wiki"), tty="?")
        self.assertEqual(sum(s.startswith("kitty") for s in started), 3)

    def test_skips_running_claude_missing_repo_and_unknown_vault(self):
        pid = self.claude_in("llm-wiki")
        (self.t / "Projects/sysup").rmdir()
        self.vaults("llm-wiki")
        r, started, _ = self.run_aihub(pid)
        self.assertEqual(len(started), 2, started)
        self.assertIn("/supersystem ", started[0])
        self.assertIn("key-llm-wiki", started[1])
        notes = (self.t / "notes").read_text()  # no terminal: notifications
        self.assertIn("already running in llm-wiki", notes)
        self.assertIn("Projects/sysup is not on this PC", notes)
        self.assertIn("supersystem is not an Obsidian vault yet", notes)


if __name__ == "__main__":
    unittest.main()
