"""Regressions for the 2026-12-16 whole-script audit of sysup (bash side)."""
import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_sysup_extras import ExtrasCase  # noqa: E402

ERR = "set -eE; trap 'echo ERRTRAP >&2' ERR\n"


class AuditFixTests(ExtrasCase):
    def calls(self):
        f = Path(self.env["CALLS"])
        return f.read_text() if f.exists() else ""

    # 1
    def test_ini_dash_fields_mean_empty(self):
        f = self.root / "app.conf"
        self.plan("ini.list", f"{f}\t-\tFoo\t-\t-\n")
        r = self.shell("_ini_settings")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = f.read_text()
        self.assertNotIn("[-]", text)
        self.assertNotIn("Foo=-", text)
        self.assertIn("Foo=", text)

    # 2
    def test_failed_first_pinned_installer_run_still_records_baseline(self):
        self.link("sha256sum", "cmp", "diff", "cut")
        self.mock("curl", 'while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done; echo "$BODY" > "$out"')
        self.mock("sh", 'echo sh >> "$CALLS"; exit 1')
        self.env["BODY"] = "echo one"
        r = self.shell("INTERACTIVE=false; _run_pinned_sh http://x/i.sh || echo RC=$?")
        self.assertIn("RC=1", r.stdout, r.stderr)
        self.env["BODY"] = "echo two"
        r = self.shell("INTERACTIVE=false; _run_pinned_sh http://x/i.sh || echo RC=$?")
        self.assertIn("installer changed", r.stdout + r.stderr)
        self.assertEqual(self.calls().count("sh"), 1, "the changed installer must not run unattended")

    # 3
    def test_empty_finds_and_filters_do_not_fire_the_err_trap(self):
        self.link("find", "uname")
        self.mock("arch-audit", '[[ "$*" == *-f* ]] && exit 0; exit 1')
        log = self.root / "up.log"
        log.write_text("error: something broke\n")
        r = self.shell(ERR + f'DOTS_DIR=/nonexistent\n_stale_app_locks\n_prune_dead_links\n_syuu_fail_detail {log}\n'
                       'check_arch_audit >/dev/null\necho DONE')
        self.assertNotIn("ERRTRAP", r.stderr)
        self.assertIn("DONE", r.stdout, r.stderr)

    # 4
    def test_keyring_pam_never_creates_a_missing_greetd_file(self):
        etc = self.root / "etc"
        (etc / "pam.d").mkdir(parents=True)
        self.env["SYSUP_ETC"] = str(etc)
        r = self.shell('setup_keyring_pam; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((etc / "pam.d/greetd").exists())
        self.assertNotIn("fail", r.stdout.split("STATES=")[1])
        self.assertEqual(self.calls(), "")

    # 5
    def vms(self, files):
        data = self.root / "data"
        data.mkdir()
        ws = self.home / "Projects/dots/windows/storage"
        ws.mkdir(parents=True)
        for n in files:
            (ws / n).write_text("x")
        self.link("rmdir")
        self.mock("docker", "exit 0")
        self.env.update(SYSUP_FEATURES="windows-vm", SYSUP_DATA_DIR=str(data), USER="me")
        r = self.shell('mountpoint() { return 0; }; stat() { echo me; }\nsetup_vms; echo "STATES=${_RESULT_STATES[*]}"')
        return r, ws, data

    def test_vm_storage_empty_real_dir_is_replaced_by_the_link(self):
        r, ws, data = self.vms([])
        self.assertTrue(ws.is_symlink(), r.stdout + r.stderr)
        self.assertEqual(os.readlink(ws), str(data / "windows-vm-storage"))

    def test_vm_storage_real_dir_with_files_is_named_not_linked_into(self):
        r, ws, data = self.vms(["disk.img"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(ws.is_symlink())
        self.assertFalse((ws / "windows-vm-storage").exists())
        self.assertIn("fail", r.stdout.split("STATES=")[1])
        self.assertIn("real directory", r.stdout)

    # 6
    def test_caveman_code_npm_root_failure_is_recorded_not_linked(self):
        (self.home / ".local/bin").mkdir(parents=True)
        self.mock("npm", '[[ "$*" == "config get prefix" ]] && { echo "$HOME/.local"; exit 0; }; [[ "$1" == root ]] && exit 1; exit 0')
        r = self.shell('setup_caveman_code; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("fail", r.stdout.split("STATES=")[1])
        self.assertFalse((self.home / ".local/bin/caveman-code").is_symlink())

    # 7
    def test_timed_out_install_is_a_recorded_failure_and_the_run_continues(self):
        self.plan("npm-install.list", "tool-a\ntool-b\n")
        self.mock("timeout", "exit 124")
        self.mock("npm", '[[ "$1" == ls ]] && exit 0; echo "npm $*" >> "$CALLS"')
        r = self.shell('install_user_tools; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.split("STATES=")[1].split(), ["fail", "fail"])
        self.assertNotIn("npm i -g", self.calls())

    def test_timeout_helper_runs_shell_functions_as_they_are(self):
        self.mock("timeout", "exit 124")
        r = self.shell("f() { echo ran; }; _to 5 f")
        self.assertEqual(r.stdout.strip(), "ran")

    # 8
    def test_populate_alone_does_not_count_as_a_fixed_key(self):
        r = self.shell('''
sudo() { [[ "$*" == "pacman-key --populate" ]]; }
_active_repo_keys() { echo "DEADBEEF"; }
rc=0; _fix_untrusted_keys 'error: linux-firmware: signature from "x" is unknown trust' || rc=$?
echo RC=$rc''')
        self.assertIn("RC=1", r.stdout, r.stderr)

    # 9
    def test_app_launcher_links_are_not_stale_launchers(self):
        self.link("find")
        apps = self.home / ".local/share/applications"
        apps.mkdir(parents=True)
        real = self.root / "repo.desktop"
        real.write_text("[Desktop Entry]\nExec=/nonexistent/tool\n")
        (apps / "linked.desktop").symlink_to(real)
        (apps / "plain.desktop").write_text("[Desktop Entry]\nExec=/nonexistent/tool\n")
        r = self.shell("check_app_launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((apps / "linked.desktop").is_symlink())
        self.assertFalse((apps / "plain.desktop").exists())

    def test_broken_launchers_in_subfolders_are_removed(self):
        self.link("find")
        apps = self.home / ".local/share/applications"
        sub = apps / "wine/Programs/Autodesk/2"
        sub.mkdir(parents=True)
        (sub / "Fusion.desktop").write_text("[Desktop Entry]\nType=Application\nExec=/nonexistent/fusion.sh\n")
        (sub / "opener.desktop").write_text("Exec=sh -c 'wine x.exe'\n")   # no [Desktop Entry] group
        (sub / "ok.desktop").write_text("[Desktop Entry]\nType=Application\nExec=sh -c true\n")
        (apps / "hidden.desktop").write_text("[Desktop Entry]\nHidden=true\n")
        r = self.shell("check_app_launchers")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((sub / "Fusion.desktop").exists())
        self.assertFalse((sub / "opener.desktop").exists())
        self.assertTrue((sub / "ok.desktop").exists())
        self.assertTrue((apps / "hidden.desktop").exists())

    def test_missing_applications_dir_is_fine(self):
        self.link("find")
        r = self.shell("check_app_launchers; echo DONE")
        self.assertIn("DONE", r.stdout, r.stderr)

    # 10
    def test_unused_option_check_resolves_action_aliases(self):
        r = self.shell("ACTION=--actions; SYSUP_ACTIONS=dotfiles-pull; LAUNCHERS=true; _warn_unused_options; echo DONE")
        self.assertNotIn("ignored", r.stdout, r.stderr)

    # 14
    def test_malware_scan_uses_an_absolute_nice_level(self):
        d = self.root / "dl"
        d.mkdir()
        self.env["SYSUP_SCAN_DIRS"] = str(d)
        self.mock("nice", '[ $# -eq 0 ] && { echo 5; exit 0; }; echo "nice $*" >> "$CALLS"; shift 2; exec "$@"')
        self.mock("ionice", "shift 2; exec \"$@\"")
        self.mock("clamscan", "exit 0")
        self.link("touch", "date")
        r = self.shell("check_malware_scan")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("nice -n 14 ", self.calls())   # 19 - the shell's 5

    # 15
    def test_paccheck_error_output_is_not_a_clean_result(self):
        self.mock("sudo", '[ "$1" = -n ] && exit 0; "$@"')
        self.mock("paccheck", 'echo "error: cannot open database" >&2; exit 1')
        r = self.shell("check_package_files; echo STAMP=$([[ -f $STAMP_DIR/paccheck ]] && echo y)")
        self.assertIn("STAMP=\n", r.stdout, r.stderr)
        self.assertIn("package file check failed", r.stdout)
        self.mock("paccheck", "echo \"warning: zlib: '/usr/lib/libz.so' sha256 digest mismatch\" >&2; exit 1")
        r = self.shell("check_package_files; echo STAMP=$([[ -f $STAMP_DIR/paccheck ]] && echo y)")
        self.assertIn("1 changed or unreadable", r.stdout)
        # Today's paccheck: no "warning:" prefix; TeX Live's hook-made language files are not findings.
        self.mock("paccheck", "printf '%s\\n' \"texlive-basic: '/etc/texmf/tex/generic/config/language.def' sha256sum mismatch (expected c3)\" "
                              "\"zlib: '/usr/lib/libz.so' sha256sum mismatch (expected aa)\" >&2; exit 1")
        r = self.shell('rm -f "$STAMP_DIR/paccheck"; check_package_files; echo "FIXES ${_FIXES[*]}"')
        self.assertIn("package files: 1 changed or unreadable in zlib", r.stdout, r.stdout + r.stderr)
        self.assertIn("FIXES reinstall\tzlib", r.stdout)
        self.assertNotIn("check failed", r.stdout)

    # 16
    def test_greeter_default_needs_jq(self):
        (self.bin / "jq").unlink()
        self.mock("sudo", 'echo "sudo $*" >> "$CALLS"')
        niri = self.root / "niri.desktop"
        niri.write_text("")
        r = self.shell(f'_greeter_default_niri {niri}')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("jq is not installed", r.stdout)
        self.assertEqual(self.calls(), "")

    # 17
    def test_failed_plugin_listing_installs_nothing(self):
        (self.home / "Projects/dots").mkdir(parents=True)
        (self.home / "Projects/dots/.dms-plugins.list").write_text("some-plugin\n")
        self.mock("dms", '[[ "$1 $2" == "plugins list" ]] && exit 1; echo "dms $*" >> "$CALLS"')
        r = self.shell("install_dms_plugins")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("plugins install", self.calls())
        self.assertIn("plugins not checked", r.stdout)

    # 18
    def test_logins_read_the_claude_config_dir(self):
        cfg = self.root / "claude-cfg"
        cfg.mkdir()
        (cfg / ".credentials.json").write_text("{}")
        self.mock("claude", "exit 0")
        self.env["CLAUDE_CONFIG_DIR"] = str(cfg)
        r = self.shell("check_logins")
        self.assertNotIn("Claude Code", r.stdout, r.stderr)

    # 19
    def test_failed_cachyos_list_leaves_every_cachyos_list_alone(self):
        out = self.root / "lists"
        out.mkdir()
        self.mock("rate-mirrors", 'while [[ "$1" != --save ]]; do shift; done; echo "Server = https://m/\\$repo/\\$arch/x" > "$2"')
        (self.bin / "env").symlink_to("/usr/bin/env")
        self.mock("sudo", f'[[ "$1" == install ]] && {{ f=$(basename "${{@: -1}}"); case $f in cachyos-v4*) exit 1;; esac;'
                          f' cat "${{@: -2:1}}" > "{out}/$f"; }}; exit 0')
        r = self.shell('mkdir -p "$STAMP_DIR"; refresh_mirrors')
        self.assertFalse((out / "cachyos-mirrorlist").exists(), r.stdout + r.stderr)
        self.assertFalse((out / "cachyos-v3-mirrorlist").exists())
        self.assertIn("the current mirror lists were kept", r.stdout)

    # 20
    def test_report_headers_are_redacted_like_the_body(self):
        self.link("uname")
        self.mock("curl", 'printf "%s\\n" "$@" >> "$CALLS"')
        self.env.update(SYSUP_REPORT_URL="http://x/topic", SYSUP_REPORT_NAME="zorkmid", USER="zorkmid")
        r = self.shell("_py() { return 1; }\nLOG_FILE=/dev/null; _send_report 1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        calls = self.calls()
        self.assertIn("Title: sysup failed on ? (<user>)", calls)
        self.assertNotIn("zorkmid", calls.replace("sysup-", ""))

    # 21
    def test_interrupted_pacnew_merge_is_restored_on_exit(self):
        live = self.root / "etc/pacman.conf"
        live.parent.mkdir()
        live.write_text("[options]\n[core]\n")
        snap = self.root / "snap"
        snap.mkdir()
        (snap / str(live).replace("/", "%")).write_text("[options]\n[core]\n[cachyos]\n")
        self.mock("sudo", '"$@"')
        self.link("comm", "sort", "tr")
        r = self.shell(f'_PACNEW_SNAP={snap}\n_cleanup')
        self.assertIn("[cachyos]", live.read_text(), r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
