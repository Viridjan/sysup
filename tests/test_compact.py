"""compact.py: the terminal's short version of pacman, paru and makepkg output; nothing that matters may go missing."""
import os
import pty
import re
import runpy
import select
import subprocess
import sys
import tempfile
import time
import tty
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "scripts/.local/lib/sysup/compact.py"
SYSUP = Path(os.environ.get("SYSUP_SCRIPT", ROOT / "scripts/.local/bin/sysup"))
Compact = runpy.run_path(str(LIB))["Compact"]
TX, COUNT, OFF = (f"\x1b]7777;{m}\x07" for m in ("tx", "count", "off"))
BAR = "[" + "#" * 20 + "] 100%"
UPGRADE = f""":: Synchronizing package databases...
 core
 extra is up to date
:: Starting full system upgrade...
resolving dependencies...

Package (2)  Old Version  New Version  Net Change  Download Size

extra/one    1-1          2-1            0,01 MiB       0,11 MiB
extra/two    1-1          2-1            0,01 MiB       0,11 MiB

Total Download Size:   0,22 MiB
Total Installed Size:  1,00 MiB

:: Proceed with installation? [Y/n]\x20
:: Retrieving packages...
 one-2-1-x86_64
 Total (2/2)   0,2 MiB {BAR}
(2/2) checking keys in keyring {BAR}
:: Running pre-transaction hooks...
(1/1) Performing snapper pre snapshots for the following configurations...
==> root: 1
:: Processing package changes...
(1/2) upgrading one {BAR}
(2/2) upgrading two {BAR}
==> Read this: one needs a new config
:: Running post-transaction hooks...
(1/1) Arming ConditionNeedsUpdate...
"""
BUILD = """==> Making package: foo-git r1-1 (Mon Dec 28 12:18:54 2026)
==> Retrieving sources...
==> Starting build()...
main.c:3: warning: unused variable
"""


class CompactTests(unittest.TestCase):
    def setUp(self):
        self.out, self.now = [], 0
        self.c = Compact(self.out.append, clock=lambda: self.now, color=False)

    def run_all(self, text, size=7):
        data = text.encode()
        for i in range(0, len(data), size):   # reads end anywhere, also inside a mark
            self.c.feed(data[i:i + size])
        self.c.close()
        return self.rows()

    def rows(self):
        """What stays on the screen: every live row is wiped before the next one."""
        text = b"".join(self.out).decode()
        return [r.split("\r\x1b[K")[-1] for r in text.split("\n")][:-1]

    def test_unmarked_output_is_unchanged(self):
        text = "a\r\x1b[Kb\n\x1b]0;title\x07(1/2) x\nno newline \x1b"
        for size in (1, 7, 999):
            self.setUp()
            self.run_all(text, size)
            self.assertEqual(b"".join(self.out).decode(), text)

    def test_an_upgrade_is_its_table_and_one_row(self):
        self.assertEqual(self.run_all(TX + UPGRADE + OFF + "after\n"), [
            "Package (2)  Old Version  New Version  Net Change  Download Size",
            "extra/one    1-1          2-1            0,01 MiB       0,11 MiB",
            "extra/two    1-1          2-1            0,01 MiB       0,11 MiB",
            "    Total Download Size:   0,22 MiB",
            "==> Read this: one needs a new config",
            "==> Installing packages: 2 of 2 done", "after"])

    def test_pty_output_gives_the_same_rows(self):
        plain = self.run_all(TX + UPGRADE + OFF)
        self.setUp()
        tty = "\x1b[?25l" + UPGRADE.replace("(1/2) upgrading one", "(1/2) upgrading one [---] 10%\r(1/2) upgrading one").replace("\n", "\r\n")
        self.assertEqual(self.run_all(TX + tty + OFF, 999), plain)
        self.assertNotIn(b"\x1b[?25l", b"".join(self.out))

    def test_errors_warnings_and_unknown_rows_stay(self):
        keep = ["warning: foo: local (2-1) is newer than extra (1-1)", "error: failed to commit transaction (conflicting files)",
                "foo: /usr/bin/foo exists in filesystem", "Errors occurred, no packages were upgraded."]
        self.assertEqual(self.run_all(TX + "\n".join(keep) + "\n" + OFF), keep)
        self.setUp()
        hook = ["==> ERROR: module not found: 'x'", "==> WARNING: errors were encountered during the build", "dkms: build failed"]
        self.assertEqual(self.run_all(TX + ":: Running post-transaction hooks...\n==> Building image\n" + "\n".join(hook) + "\n" + OFF), hook)

    def test_a_build_is_one_row(self):
        self.c.feed((TX + BUILD).encode())
        self.now = 95
        rows = self.run_all("==> Finished making: foo-git r1-1 (x)\n==> Cleaning up...\n"
                            "Package (1)  Old Version  New Version  Net Change\n\nfoo-git  1  2  0 MiB\n\n"
                            f":: Processing package changes...\n(1/1) upgrading foo-git {BAR}\n:: Running post-transaction hooks...\n{OFF}")
        self.assertEqual(rows, ["==> Building foo-git: done (1 min 35 s)"])

    def test_a_failed_build_shows_its_last_rows(self):
        for end in ("==> ERROR: A failure occurred in build().\n", ""):   # "" = killed
            self.setUp()
            rows = self.run_all(TX + BUILD + "".join(f"line {i}\n" for i in range(30)) + end + OFF)
            self.assertEqual(rows[0], "==> Building foo-git: stopped, its last lines:")
            self.assertEqual(rows[1:21], [f"    line {i}" for i in range(10, 30)])
            self.assertEqual(rows[21:], [end.rstrip("\n")] if end else [])

    def test_a_question_shows_while_it_waits_also_in_a_build(self):
        for before in ("", BUILD):
            self.setUp()
            self.c.feed((TX + before + "sudo password for me: ").encode())
            self.c.idle()
            self.assertTrue(b"".join(self.out).endswith(b"sudo password for me: "))
            n = len(self.out)
            self.c.idle()
            self.assertEqual(len(self.out), n)   # the live row must not wipe it

    def test_live_row_counts_a_silent_build_and_never_wraps(self):
        self.c.width = lambda: 30
        self.c.feed((TX + BUILD).encode())
        self.now = 61
        self.c.idle()
        self.assertEqual(self.out[-1], b"\r\x1b[K    Building foo-git... 1 min")

    def test_a_run_with_nothing_to_say_leaves_sysups_row_open(self):
        """2026-12-28, user: "==> Upgrading..." and a stray "multilib is up to date" were two rows."""
        self.c.feed(f"==> Upgrading...{TX}:: Synchronising package databases...\r\n core\r\n\x1b[1F core is up to date\x1b[K".encode())
        self.c.idle()   # pacman pauses here, before it moves on: not a question
        rows = self.run_all("\x1b[1E:: Starting full system upgrade...\r\n there is nothing to do\r\n" + OFF)
        self.assertEqual(rows, [])
        self.assertTrue(b"".join(self.out).endswith(b"\r\x1b[K==> Upgrading..."), self.out)
        self.c.feed(b"\r\x1b[K==> Upgrading: up to date\n")
        self.assertEqual(self.rows(), ["==> Upgrading: up to date"])

    def test_an_open_row_is_ended_once_when_something_shows(self):
        text = "==> Upgrading..." + TX + "error: real\n" + OFF
        self.assertEqual(self.run_all(text + "\nnext\n"), ["==> Upgrading...", "error: real", "next"])   # _step_end's newline
        self.setUp()
        self.assertEqual(self.run_all(text + "\r\x1b[K==> Upgrading: done\n"), ["==> Upgrading...", "error: real", "==> Upgrading: done"])

    def test_count_keeps_only_the_heading(self):
        self.assertEqual(self.run_all(COUNT + "        already installed (2):\n            a  b\n" + OFF + COUNT + "    already installed: c\n" + OFF),
                         ["        already installed (2)", "    already installed: c"])


class TerminalTests(unittest.TestCase):
    """The real script on a pseudo-terminal: short there, complete in the log."""

    def run_sysup(self, body, keys="", wait=b""):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = Path(d.name)
        env = {k: v for k, v in os.environ.items() if not k.startswith("SYSUP")}
        env |= {"HOME": d.name, "NO_COLOR": "1", "COLUMNS": "60", "XDG_STATE_HOME": d.name + "/state"}
        main, sub = pty.openpty()
        p = subprocess.Popen(["bash", "-c", f'source "{SYSUP}"\ntrap - EXIT\n{body}'], stdin=sub, stdout=sub, stderr=sub,
                             env=env, start_new_session=True)
        os.close(sub)
        out, end = b"", time.time() + 30
        while time.time() < end:
            if not select.select([main], [], [], 1)[0]:
                continue
            try:
                data = os.read(main, 4096)
            except OSError:
                break
            if not data:
                break
            out += data
            if keys and wait in out:
                os.write(main, keys.encode())
                keys = ""
        p.wait(10)
        os.close(main)
        return out.decode().replace("\r\r\n", "\r\n")   # compact.py and the terminal both add one

    def test_log_keeps_what_the_terminal_drops(self):
        log = "$HOME/run.log"
        out = self.run_sysup(f'''_FOLD=true
exec > >(tee "{log}" | {{ python3 -B "$SYSUP_LIB/compact.py" || exec cat; }}) 2>&1; pid=$!
_noise() {{ echo "resolving dependencies..."; echo "error: real"; return 3; }}
rc=0; _compact _noise || rc=$?; echo "rc=$rc"
_ok_list "already installed" one; _ok_list "already installed" two; _ok_list skipped "a (why)"; _ok_list skipped "b (why)"; _ok_flush
exec 1>&- 2>&-; wait $pid; _clean_log "{log}" || true''')
        self.assertNotIn("resolving", out)
        self.assertRegex(out, r"error: real\r\n(\r\x1b\[K)?rc=3\r\n {8}already installed \(2\)\r\n {8}skipped \(2\):\r\n +a \(why\)")
        text = (self.home / "run.log").read_text()
        self.assertIn("resolving dependencies...\nerror: real\nrc=3\n        already installed (2):\n            one  two\n", text)
        self.assertNotIn("7777", text)

    def test_an_answered_question_becomes_its_result(self):
        for n, rows in ((20, 1), (55, 2), (56, 2), (100, 2)):
            q = "q" * (n - 1) + "?"
            out = self.run_sysup(f'_ask "{q}"; _ask_ok "deleted: x"', "y\n", b"s) ")
            self.assertIn(f"\x1b[{rows}F\x1b[J    deleted: x", out, n)
        out = self.run_sysup('_ask "q?"; _ask_ok "kept: x"', "\n", b"s) ")
        self.assertIn("\r\n\x1b[1F\x1b[J    kept: x", out)

    def test_the_dated_header_is_only_in_the_log(self):
        """2026-12-28, user: the screen already names the command."""
        out = self.run_sysup('_sudo_prime() { :; }; _sudo_keepalive() { :; }; sudo() { :; }; _ARGS=--update; _init_runtime; '
                             '_banner "" "sysup --update" first; echo "LOG=$LOG_FILE"; '
                             'exec 1>&- 2>&-; wait $_TEE_PID')
        self.assertTrue(out.startswith("▶ sysup --update\r\n"), out)   # no header, no blank row
        log = Path(re.search(r"LOG=(\S+)", out)[1]).read_text()
        self.assertRegex(log, r"\A=== sysup [\d: -]+ args: --update ===\n")
        self.assertIn("▶ sysup --update\n", log)

    def test_rows_start_at_the_left_on_a_raw_terminal(self):
        """`script` puts the terminal in raw mode while paru runs: a bare newline there draws a staircase (2026-12-28)."""
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        tty.setraw(slave)
        text = "before\n" + TX + UPGRADE + OFF + "after\n"
        subprocess.run([sys.executable, "-B", LIB], input=text.encode(), stdout=slave, check=True, timeout=20)
        os.close(slave)
        out = b""
        while select.select([master], [], [], 0.5)[0]:
            try:
                out += os.read(master, 65536)
            except OSError:
                break
        self.assertIn(b"extra/two", out)
        self.assertIn(b"after", out)
        self.assertNotRegex(out, rb"(?<!\r)\n")


if __name__ == "__main__":
    unittest.main()
