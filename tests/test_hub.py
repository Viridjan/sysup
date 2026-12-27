"""hub: opens Claude and the Obsidian vaults of three repos and stacks each set in one column, in order."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts/.local/bin/hub"
# Windows live in $T/w.json; every action is logged.
NIRI = r'''#!/usr/bin/env bash
case "$*" in
    "msg -j windows") jq -s . "$T/w.json" ;;
    "msg -j workspaces") echo '[{"idx":2,"is_focused":true}]' ;;
    *) echo "${*:3}" >>"$T/actions" ;;
esac
'''
WIN = r'''n=$(($(wc -l <"$T/w.json") + 1))
jq -nc --argjson i "$n" --argjson p $$ --arg a "$app" --arg t "$title" \
    '{id:$i,pid:$p,app_id:$a,title:$t,workspace_id:1,is_floating:false,layout:{pos_in_scrolling_layout:[$i,1]}}' >>"$T/w.json"
'''
KITTY = '#!/usr/bin/env bash\necho "kitty $*" >>"$T/started"\napp=kitty title=x\n' + WIN + "exec sleep 5\n"
OBSIDIAN = '#!/usr/bin/env bash\necho "obsidian $*" >>"$T/started"\napp=md.obsidian.Obsidian title="Home - ${1#*vault=key-} - Obsidian 1"\n' + WIN


class HubTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.t = Path(d.name)
        (self.t / "bin").mkdir()
        (self.t / "w.json").touch()
        for r in ("supersystem", "llm-wiki", "sysup"):
            (self.t / "Projects" / r).mkdir(parents=True)
        for name, body in {"niri": NIRI, "kitty": KITTY, "obsidian": OBSIDIAN,
                           "pgrep": '#!/bin/sh\necho $CLAUDE_PID\n'}.items():
            (self.t / "bin" / name).write_text(body)
            (self.t / "bin" / name).chmod(0o755)
        self.vaults("supersystem", "llm-wiki", "sysup")

    def vaults(self, *names):
        f = self.t / ".config/obsidian/obsidian.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps({"vaults": {f"key-{n}": {"path": f"{self.t}/Projects/{n}"} for n in names}}))

    def run_hub(self, pid=""):
        env = {**os.environ, "HOME": str(self.t), "T": str(self.t), "CLAUDE_PID": str(pid),
               "PATH": f"{self.t}/bin:{os.environ['PATH']}"}
        r = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, timeout=60)
        read = lambda n: (self.t / n).read_text().splitlines() if (self.t / n).exists() else []
        return r, read("started"), read("actions")

    def test_two_stacks_in_order(self):
        r, started, actions = self.run_hub()
        self.assertEqual(r.stderr, "")
        self.assertEqual([s.split()[2].rsplit("/", 1)[1] for s in started[:3]], ["supersystem", "llm-wiki", "sysup"])
        self.assertTrue(all("claude --continue" in s for s in started[:3]))
        self.assertEqual([s.split("key-")[1] for s in started[3:]], ["supersystem", "llm-wiki", "sysup"])
        joined = [a.split()[-1] for a in actions if a.startswith("consume-or-expel-window-left")]
        self.assertEqual(joined, ["2", "3", "5", "6"])
        self.assertEqual(actions.count("set-column-display tabbed"), 2)

    def test_skips_running_claude_missing_repo_and_unknown_vault(self):
        p = subprocess.Popen(["sleep", "30"], cwd=self.t / "Projects/llm-wiki")
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        (self.t / "Projects/sysup").rmdir()
        self.vaults("llm-wiki")
        r, started, _ = self.run_hub(p.pid)
        self.assertEqual(len(started), 2, started)
        self.assertIn("/supersystem ", started[0])
        self.assertIn("key-llm-wiki", started[1])
        self.assertIn("already running in llm-wiki", r.stderr)
        self.assertIn("Projects/sysup is not on this PC", r.stderr)
        self.assertIn("supersystem is not an Obsidian vault yet", r.stderr)


if __name__ == "__main__":
    unittest.main()
