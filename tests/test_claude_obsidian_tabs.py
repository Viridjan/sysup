"""claude-obsidian-tabs: opens Claude and the Obsidian vaults of three repos and stacks each set in one column, in order."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/.local/bin/claude-obsidian-tabs"
# Windows live in $T/w.json; every action is logged.
NIRI = r'''#!/usr/bin/env bash
case "$*" in
    "msg -j windows") jq -s . "$T/w.json" ;;
    "msg -j workspaces") echo '[{"idx":2,"is_focused":true}]' ;;
    "msg -j focused-window") echo "${FOCUSED:-null}" ;;
    *) echo "${*:3}" >>"$T/actions"
       [[ $3 != consume-or-expel-* ]] || python3 -B "$T/bin/move" "$3" "$5" ;;
esac
'''
# As in niri: a lone window joins the next column, one that shares its column leaves it into a new one. Only a column
# made on the workspace is tabbed (`tabbed` in w.json), not the one a window arrives with (2027-01-01).
MOVE = r'''import json, os, sys
f = os.environ["T"] + "/w.json"
wins = [json.loads(l) for l in open(f)]
pos = lambda w: w["layout"]["pos_in_scrolling_layout"]
step = -1 if sys.argv[1].endswith("left") else 1
me = next(w for w in wins if w["id"] == int(sys.argv[2]))
cols = [[w for w in sorted(wins, key=pos) if pos(w)[0] == c] for c in sorted({pos(w)[0] for w in wins})]
i = next(n for n, c in enumerate(cols) if me in c)
if len(cols[i]) > 1:
    cols[i].remove(me)
    me["tabbed"] = True
    cols.insert(i + (step > 0), [me])
elif 0 <= i + step < len(cols):
    me["tabbed"] = cols[i + step][0].get("tabbed", False)
    cols[i + step].append(me)
    del cols[i]
for x, c in enumerate(cols, 1):
    for y, w in enumerate(c, 1):
        w["layout"]["pos_in_scrolling_layout"] = [x, y]
open(f, "w").write("".join(json.dumps(w) + "\n" for w in wins))
'''
WIN = r'''n=$(($(wc -l <"$T/w.json") + 1))
jq -nc --argjson i "$n" --argjson p $$ --arg a "$app" --arg t "$title" \
    '{id:$i,pid:$p,app_id:$a,title:$t,workspace_id:1,is_floating:false,layout:{pos_in_scrolling_layout:[($w | map(.layout.pos_in_scrolling_layout[0]) | max // 0) + 1,1]}}' --slurpfile w "$T/w.json" >>"$T/w.json"
'''
KITTY = '#!/usr/bin/env bash\necho "kitty $*" >>"$T/started"\napp=kitty title=x\n' + WIN + "exec sleep 5\n"
OBSIDIAN = '#!/usr/bin/env bash\necho "obsidian $*" >>"$T/started"\napp=md.obsidian.Obsidian title="Home - ${1#*vault=key-} - Obsidian 1"\n' + WIN


class TabsTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.t = Path(d.name)
        (self.t / "bin").mkdir()
        (self.t / "w.json").touch()
        for r in ("supersystem", "llm-wiki", "sysup"):
            (self.t / "Projects" / r).mkdir(parents=True)
        for name, body in {"niri": NIRI, "move": MOVE, "kitty": KITTY, "obsidian": OBSIDIAN,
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

    def run_script(self, pid="", focused="null", tty="pts/1", args=()):
        env = {**os.environ, "HOME": str(self.t), "T": str(self.t), "CLAUDE_PID": str(pid), "FOCUSED": focused, "CLAUDE_TTY": tty,
               "PATH": f"{self.t}/bin:{os.environ['PATH']}"}
        r = subprocess.run(["bash", str(SCRIPT), *args], env=env, capture_output=True, text=True, timeout=60)
        read = lambda n: (self.t / n).read_text().splitlines() if (self.t / n).exists() else []
        return r, read("started"), read("actions")

    def test_two_stacks_in_order(self):
        r, started, actions = self.run_script()
        self.assertEqual(r.stderr, "")
        self.assertEqual([s.split()[2].rsplit("/", 1)[1] for s in started[:3]], ["supersystem", "llm-wiki", "sysup"])
        self.assertTrue(all("claude --continue" in s for s in started[:3]))
        self.assertEqual([s.split("key-")[1] for s in started[3:]], ["supersystem", "llm-wiki", "sysup"])
        # 2027-01-01, user: at login both columns were stacks, not tabs.
        self.assertEqual(self.layout(), {1: ([1, 1], True), 2: ([1, 2], True), 3: ([1, 3], True),
                                         4: ([2, 1], True), 5: ([2, 2], True), 6: ([2, 3], True)})

    def layout(self):
        wins = [json.loads(l) for l in (self.t / "w.json").read_text().splitlines()]
        return {w["id"]: (w["layout"]["pos_in_scrolling_layout"], w.get("tabbed", False)) for w in wins}

    def test_lives_on_terminal_and_never_takes_the_focus(self):
        # 2026-12-29, user: every window was focused in turn to stack it.
        _, _, actions = self.run_script(focused='{"id":99}')
        moved = [a.split() for a in actions if a.startswith("move-window-to-workspace")]
        self.assertEqual([(m[2], m[-1]) for m in moved], [(str(i), "terminal") for i in range(1, 7)])
        self.assertFalse([a for a in actions if a.startswith("focus-")])
        self.assertTrue(all("--focus false" in " ".join(m) for m in moved))

    def test_login_orders_the_social_apps_without_focus(self):
        apps = ("vesktop", "io.github.billsecond.mailcraft", "org.telegram.desktop", "com.ktechpit.whatsie")
        (self.t / "w.json").write_text("".join(json.dumps({"id": i, "pid": 1, "app_id": a, "title": "x", "workspace_id": 4,
            "is_floating": False, "layout": {"pos_in_scrolling_layout": [i, 1]}}) + "\n" for i, a in enumerate(apps, 1)))
        _, _, actions = self.run_script(args=["--login"])
        moved = [(a.split()[2], a.split()[-1]) for a in actions if a.startswith("move-window-to-workspace")]
        # out to the last workspace (2 in this fake), then back: the first, and the others from the last
        self.assertEqual(moved[:4], [("4", "2"), ("3", "2"), ("1", "2"), ("2", "2")])
        self.assertEqual(moved[4:8], [("4", "social"), ("2", "social"), ("1", "social"), ("3", "social")])
        self.assertFalse([a for a in actions if a.startswith("focus-")])
        _, _, plain = self.run_script()
        self.assertFalse([a for a in plain[len(actions):] if a.endswith("social")])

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
        _, started, actions = self.run_script(pid)
        self.assertEqual(sum(s.startswith("kitty") for s in started), 2)
        self.assertIn("move-window-to-workspace --window-id 1 --focus false terminal", actions)
        # supersystem first, llm-wiki, then sysup's own, which was left of them
        self.assertEqual([self.layout()[i] for i in (2, 3, 1)], [([1, 1], True), ([1, 2], True), ([1, 3], True)])
        self.assertFalse((self.t / "notes").exists())

    def test_background_claude_does_not_count(self):
        # 2026-12-28, user: llm-wiki never opened, its Remote Control service always runs.
        _, started, _ = self.run_script(self.claude_in("llm-wiki"), tty="?")
        self.assertEqual(sum(s.startswith("kitty") for s in started), 3)

    def test_skips_running_claude_missing_repo_and_unknown_vault(self):
        pid = self.claude_in("llm-wiki")
        (self.t / "Projects/sysup").rmdir()
        self.vaults("llm-wiki")
        r, started, _ = self.run_script(pid)
        self.assertEqual(len(started), 2, started)
        self.assertIn("/supersystem ", started[0])
        self.assertIn("key-llm-wiki", started[1])
        notes = (self.t / "notes").read_text()  # no terminal: notifications
        self.assertIn("already running in llm-wiki", notes)
        self.assertIn("Projects/sysup is not on this PC", notes)
        self.assertIn("supersystem is not an Obsidian vault yet", notes)


if __name__ == "__main__":
    unittest.main()
