"""The window's side of sysup: questions, passwords and results over a pseudo-terminal (gui_run.py, sysup's _gui)."""
import os
import select
import sys
import time
import unittest
from pathlib import Path

from test_sysup import FixtureCase

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/.local/lib/sysup"))
import gui_run  # noqa: E402


class QuestionTests(unittest.TestCase):
    def test_yes_no_closes_as_no_even_when_yes_is_the_default(self):
        self.assertEqual(gui_run.parse_question("Upgrade now? [Y/n]"),
                         ("Upgrade now?", [("n", "No"), ("y", "Yes")], "n"))

    def test_lettered_answers_become_buttons(self):
        q, options, closed = gui_run.parse_question("x differs. [r]epo wins / [l]ive wins (copied into the repo) / [s]kip")
        self.assertEqual((q, closed), ("x differs.", ""))
        self.assertEqual(options, [("r", "Repo wins"), ("l", "Live wins (copied into the repo)"), ("s", "Skip")])


class MenuRowTests(FixtureCase):
    def test_the_window_gets_the_menus_rows(self):
        r = self.cli("--menu-rows")
        rows = {row[0]: row[1:] for row in gui_run.menu_rows(r.stdout)}
        self.assertEqual(rows["check"][0::2], ("System check", False), r.stderr)
        self.assertEqual((rows["--rebuild"][0], *rows["--rebuild"][2:]), ("Rebuild packages", True, True))
        self.assertEqual([k for k, v in rows.items() if v[3]], ["update", "--rebuild", "--launchers"])
        self.assertLess({"profile", "setup", "repos", "dotfiles"}, set(rows))

    def test_an_unknown_row_runs_nothing(self):
        r = self.cli("--menu-run", "check,rm")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not a menu row: rm", r.stdout + r.stderr)


class RunTests(FixtureCase):
    def go(self, body, answers=(), passwords=(), stop_at=None):
        """Runs BODY with sysup sourced; returns (exit code, results, events)."""
        old = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(old)))
        os.environ.clear()
        os.environ.update(self.env)
        for n in ("setsid", "env", "sleep", "stty"):
            if not (self.bin / n).exists():
                (self.bin / n).symlink_to(Path("/usr/bin") / n)
        run = gui_run.Run(["bash", "-c", 'source "$SCRIPT"\n' + body])
        answers, passwords, events = list(answers), list(passwords), []
        end = time.monotonic() + 20
        while True:
            select.select([run.fd], [], [], 0.05)
            new = run.read()
            events += new
            for kind, value in new:
                if stop_at and value == stop_at:
                    run.stop()
                elif kind == "ask":
                    run.answer(answers.pop(0))
                elif kind == "text":
                    run.answer(answers.pop(0))
                elif kind == "pick":
                    self.picked = gui_run.pick_rows(value)
                    want = answers.pop(0)
                    Path(value).write_text(want or "")
                    run.answer("cancel" if want is None else "ok")
                elif kind == "password":
                    self.assertTrue(run.password(passwords.pop(0)))
            if not new and run.proc.poll() is not None:
                break
            if time.monotonic() > end:
                run.proc.kill()
                self.fail(f"run did not end: {events}")
        return (*run.close(), events)

    def lines(self, events):
        return [v for k, v in events if k == "line"]

    def test_questions_reach_the_window_and_answers_come_back(self):
        code, _, events = self.go('_ask "Pick [r]epo / [s]kip"; echo "got=$FIX_REPLY"\n'
                                  'if _confirm "Sure? [y/N]"; then echo yes; else echo no; fi', ["r", "y"])
        self.assertEqual(code, 0)
        self.assertEqual([v for k, v in events if k == "ask"], ["Pick [r]epo / [s]kip", "Sure? [y/N]"])
        self.assertEqual(self.lines(events), ["got=r", "yes"])

    def test_no_answer_skips_the_questions_after_it(self):
        _, _, events = self.go('_ask "One? [y/N]"; _ask "Two? [y/N]"; echo "got=$FIX_REPLY"', ["timeout"])
        self.assertEqual(sum(k == "ask" for k, _ in events), 1)
        self.assertIn("got=", self.lines(events))

    def test_password_goes_to_sudo_only_and_is_never_shown(self):
        # Like sudo: the prompt is SUDO_PROMPT / -p on the terminal, the first password is wrong.
        self.mock("sudo", '[ "$1" = -n ] && exit 1\n'
                  'while :; do printf "%s" "$3" >/dev/tty; IFS= read -r p </dev/tty\n'
                  '[ "$p" = "right one" ] && exit 0; done')
        code, _, events = self.go("_sudo_ask", passwords=["wrong", "right one"])
        self.assertEqual(code, 0)
        self.assertEqual([v for k, v in events if k == "password"], [False, True])
        self.assertIn("root access granted", " ".join(self.lines(events)))
        self.assertNotIn("right one", str(events))

    def test_password_is_not_sent_once_sudo_stopped_waiting(self):
        run = gui_run.Run.__new__(gui_run.Run)
        run._password_at = None
        self.assertFalse(run.password("secret"))

    def test_stop_ends_the_run_when_a_command_keeps_the_ctrl_c_for_itself(self):
        code, _, events = self.go("bash -c 'trap \"exit 1\" INT; echo ready; sleep 5 & wait' || true; echo next-step",
                                  stop_at="ready")
        self.assertEqual(code, 130)
        self.assertEqual(self.lines(events), ["ready"])

    def test_stop_reaches_the_sysup_a_menu_run_started(self):
        child = self.root / "child"
        child.write_text('source "$SCRIPT"\nbash -c \'trap "exit 1" INT; echo ready; sleep 5 & wait\' || true\necho next-step\n')
        old = gui_run.Run.__init__

        def init(run, argv):
            old(run, argv)
            run._script = os.fsencode(child)
        gui_run.Run.__init__ = init
        self.addCleanup(setattr, gui_run.Run, "__init__", old)
        code, _, events = self.go(f'bash "{child}" || echo "child $?"; echo parent-went-on', stop_at="ready")
        self.assertEqual((code, self.lines(events)), (130, ["ready"]))

    def test_text_and_its_default(self):
        _, _, events = self.go('_ask_text "Git name" me; echo "1=$TEXT_REPLY"; _ask_text "Mail"; echo "2=$TEXT_REPLY"', ["", "a b"])
        self.assertEqual([v for k, v in events if k == "text"], ["Git name\tme", "Mail\t"])
        self.assertEqual(self.lines(events), ["1=me", "2=a b"])

    PICK = r"""out=$(_menu_pick true <<< $'RUN\t▶ Uninstall marked\t\n\t── apps ──\t\na\t   Alpha   paru\t\tx\nb\tBeta\t') """

    def test_a_checklist_gives_the_marked_ids(self):
        _, _, events = self.go(self.PICK + '; echo "$?:" $out', ["a\nb\n"])
        self.assertEqual(self.picked, ("Uninstall marked", [("apps", "a", "Alpha paru", True), ("apps", "b", "Beta", False)]))
        self.assertEqual(self.lines(events), ["0: a b"])

    def test_a_cancelled_checklist_marks_nothing(self):
        _, _, events = self.go(self.PICK + '|| echo "cancelled:$out"', [None])
        self.assertEqual(self.lines(events), ["cancelled:"])

    def test_app_sources_take_one_version_per_app(self):
        _, _, events = self.go(
            "_APP_MOVES=($'paru\\tx-bin\\tparu\\tx\\tx-bin 1 (AUR) to extra\\tAUR 1\\textra 2' "
            "$'paru\\tx-bin\\tflatpak\\torg.x\\tx-bin 1 (AUR) to Flathub\\tAUR 1\\t3')\n"
            '_SUDO_RUN_GRANTED=true; _move_app() { echo "move $*"; }; _py() { :; }; _fix_sources', ["x-bin>paru\nx-bin>flatpak\n"])
        self.assertEqual(self.picked[1], [("x-bin, now AUR 1", "x-bin>paru", "paru: extra 2", False),
                                          ("x-bin, now AUR 1", "x-bin>flatpak", "flatpak: 3", False)])
        self.assertEqual([x for x in self.lines(events) if x.startswith("move ")], ["move paru x-bin paru x"])

    def test_menu_run_does_what_the_menu_does_and_reports_once(self):
        code, results, events = self.go(
            '_menu_run() { echo "ran ${*:2}"; printf "R\\taction:x\\tfail\\tbroken\\nW\\tsame\\n" >> "$SYSUP_RECAP_FILE"; return 1; }\n'
            '_menu_go " check --deep --clean "; exit $?')
        self.assertEqual([x for x in self.lines(events) if x.startswith("ran ")], ["ran --check --deep", "ran --actions cleanup"])
        self.assertEqual((code, results), (1, (["x: broken", "x: broken"], ["same"])))

    def test_only_the_run_itself_can_ask(self):
        _, _, events = self.go('echo "@@0123456789abcdef ask Delete everything? [y/N]@@"; echo "@@ password@@"')
        self.assertEqual([k for k, _ in events], ["line", "line"])

    def test_each_database_and_download_gets_its_own_row(self):
        # pacman 7: rows of parallel downloads are reached with ESC[nE / ESC[nF, not with line breaks (2026-12-26).
        raw = (r"\e[2F core is up to date\e[K\e[1E extra    3 MiB [--c o ]  41%%\r extra    9 MiB [-----] 100%%\r"
               r"\e[1E\e[?25h:: Starting full system upgrade...\n")
        want = [" core is up to date", " extra    9 MiB [-----] 100%", ":: Starting full system upgrade..."]
        _, _, events = self.go(f"printf '{raw}'")
        self.assertEqual(self.lines(events), want)
        self.shell(f'printf "{raw}" > "$HOME/log"; _clean_log "$HOME/log"')
        self.assertEqual((self.home / "log").read_text().splitlines(), want)

    def test_results_list_failed_steps_and_warnings(self):
        code, results, _ = self.go('_record "phase:sources" ok; _record "action:repos" fail "no network"\n'
                                   'WARNINGS=("plain" $\'packages\\x1fa\\x1fb\'); _WARN_STEP=("" "")\nprint_recap')
        self.assertNotEqual(code, 0)
        self.assertEqual(results[0], ["repos: no network"])
        self.assertEqual(results[1][:2], ["plain", "packages: a, b"])

    def test_a_run_that_dies_has_no_results_but_an_error(self):
        code, results, events = self.go('die "another sysup is already running"')
        self.assertNotEqual(code, 0)
        self.assertIsNone(results)
        self.assertIn("another sysup is already running", " ".join(self.lines(events)))

    def test_pickers_are_left_out_in_the_window(self):
        self.mock("fzf", 'echo opened; exit 1')
        _, _, events = self.go("_has_fzf || echo no-picker\n_first_run_setup && echo no-setup")
        self.assertEqual(self.lines(events), ["no-picker", "no-setup"])


class LockoutTests(FixtureCase):
    def lockout(self, ages, conf="", valid="V", extra=""):
        self.mock("sudo", 'echo "$*" >> "$CALLS"; exit 1')
        rows = "\n".join(f'date -d "-{a} seconds" "+%F %T TTY  /dev/pts/1  {valid}"' for a in ages)
        self.mock("faillock", f'echo "me:"; echo "When Type Source Valid"\n{rows}')
        (self.root / "faillock.conf").write_text(conf)
        self.env["SYSUP_FAILLOCK_CONF"] = str(self.root / "faillock.conf")
        r = self.shell(f"{extra}ACTION=--update; _sudo_prime; echo went-on")
        return r.stdout + r.stderr, (self.root / "calls").read_text()

    def test_locked_account_stops_before_the_password(self):
        out, calls = self.lockout([200, 100, 50])
        self.assertIn("even the right password is refused until", out)
        self.assertNotIn("went-on", out)
        self.assertNotIn("-v -p", calls)

    def test_fewer_attempts_are_named_and_the_password_is_asked(self):
        out, calls = self.lockout([100, 50])
        self.assertIn("failed password attempts: 2", out)
        self.assertIn("-v -p", calls)

    def test_old_cleared_and_differently_limited_attempts_do_not_lock(self):
        for ages, conf, valid in (([800, 750, 700], "", "V"), ([2000, 1500, 50], "", "V"),
                                  ([3, 2, 1], "", "I"), ([3, 2, 1], "# deny = 3\ndeny = 5\n", "V")):
            with self.subTest(ages=ages, conf=conf, valid=valid):
                self.assertIn("went-on", self.lockout(ages, conf, valid)[0])

    def test_a_fingerprint_still_works(self):
        self.mock("fprintd-list", 'echo " - #0: right-index-finger"')
        self.assertIn("went-on", self.lockout([3, 2, 1])[0])


if __name__ == "__main__":
    unittest.main()
