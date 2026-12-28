"""2026-12-16: [[etc]] files, mask/disable, groups, failed units, disk health, flatpak overrides, [pacnew]."""
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_sysup_extras import ExtrasCase  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class EtcCase(ExtrasCase):
    def setUp(self):
        super().setUp()
        self.link("cmp", "tr", "rmdir")
        self.mock("sudo", '[ "$1" = -n ] && shift; "$@"')
        self.etc = self.root / "etc"
        self.env["SYSUP_ETC"] = str(self.etc)
        self.env["USER"] = "me"

    def rows(self, *entries):
        """entries: (path, mode, content, after) -> etc.list + content files."""
        lines = []
        for i, (path, mode, content, after) in enumerate(entries):
            src = self.root / f"src{i}"
            src.write_text(content)
            lines.append(f"{path}\t{mode}\t{src}\t{after}")
        self.plan("etc.list", "\n".join(lines) + "\n")

    def log(self):
        f = Path(self.env["CALLS"])
        return f.read_text() if f.exists() else ""

    def reset_log(self):
        Path(self.env["CALLS"]).unlink(missing_ok=True)


class SudoPutTests(EtcCase):
    def test_put_reports_changed_unchanged_and_mode_change(self):
        src = self.root / "s"; src.write_text("a\n")
        dst = self.etc / "x/y.conf"
        put = lambda *a: f'rc=0; _sudo_put {" ".join(map(str, a))} || rc=$?; echo "rc=$rc"; '
        r = self.shell(put(dst, src, "0644") + put(dst, src, "0644") + put(dst, src, "0600") + put(dst, src, "0600")
                       + f"echo b > {src}; " + put(dst, src, "0600") + put("/proc/nope/x", src))
        self.assertEqual(r.stdout.split(), ["rc=0", "rc=1", "rc=0", "rc=1", "rc=0", "rc=2"], r.stderr)
        self.assertEqual(oct(dst.stat().st_mode & 0o777), "0o600")
        self.assertEqual(dst.read_text(), "b\n")


class EtcFilesTests(EtcCase):
    def test_writes_runs_each_after_once_and_is_quiet_when_unchanged(self):
        self.mock("sh", 'echo "sh $*" >> "$CALLS"')
        self.rows(("/etc/a.conf", "0644", "A\n", "reload-x"), ("/etc/d/b.conf", "0600", "B\n", "reload-x"),
                  ("/etc/c.conf", "0644", "C\n", "-"))
        r = self.shell("_etc_files")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual((self.etc / "d/b.conf").read_text(), "B\n")
        self.assertEqual(oct((self.etc / "d/b.conf").stat().st_mode & 0o777), "0o600")
        self.assertEqual(self.log().count("sh -c reload-x"), 1)
        self.assertEqual(self.log().count("sh -c"), 1)
        self.reset_log()
        r = self.shell("_etc_files")
        self.assertNotIn("sh -c", self.log())
        self.assertNotIn("wrote:", r.stdout)

    def test_link_into_the_repo_becomes_a_real_file(self):
        # ollama.service.d was a stowed link into /home, not mounted yet when systemd reads units at boot:
        # ollama ran without its GPU override and caps (2026-12-21).
        repo = self.root / "repo"
        (repo / "u.service.d").mkdir(parents=True)
        (repo / "u.service.d/a.conf").write_text("A\n")
        self.env["REPO"] = str(repo)
        other = self.root / "other"; other.mkdir()
        units = self.etc / "systemd/system"; units.mkdir(parents=True)
        (units / "u.service.d").symlink_to(repo / "u.service.d")      # same content: must still be replaced
        (units / "gone.service.d").symlink_to(repo / "gone.service.d")  # package already deleted: dangling
        (self.etc / "o.d").symlink_to(other)                            # not ours: stays
        self.rows(("/etc/systemd/system/u.service.d/a.conf", "0644", "A\n", "-"),
                  ("/etc/systemd/system/gone.service.d/g.conf", "0644", "G\n", "-"), ("/etc/o.d/o.conf", "0644", "O\n", "-"))
        r = self.shell('DOTS_DIR=$REPO; _etc_files; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertNotIn("fail", r.stdout.split("STATES=")[1], r.stdout + r.stderr)
        for f, text in (("u.service.d/a.conf", "A\n"), ("gone.service.d/g.conf", "G\n")):
            self.assertFalse((units / f).parent.is_symlink())
            self.assertEqual((units / f).read_text(), text)
        self.assertEqual((repo / "u.service.d/a.conf").read_text(), "A\n")
        self.assertFalse((repo / "gone.service.d").exists())
        self.assertTrue((self.etc / "o.d").is_symlink())

    def test_no_dotset_package_links_systemd_units_into_etc(self):
        dotsets = Path(__file__).resolve().parent.parent / "dotsets"
        self.assertEqual(list(dotsets.glob("*/*/etc/systemd")), [], "dangling at boot: use [[etc]]")

    def test_changed_content_reruns_after(self):
        self.mock("sh", 'echo "sh $*" >> "$CALLS"')
        self.rows(("/etc/a.conf", "0644", "A\n", "reload-x"))
        self.shell("_etc_files"); self.reset_log()
        self.rows(("/etc/a.conf", "0644", "A2\n", "reload-x"))
        self.shell("_etc_files")
        self.assertEqual((self.etc / "a.conf").read_text(), "A2\n")
        self.assertIn("sh -c reload-x", self.log())

    def test_failed_after_is_a_warning_not_a_failure(self):
        # sysctl -p fails on a kernel missing one key; the file is still right, it applies at boot.
        self.mock("sh", "exit 1")
        self.rows(("/etc/a.conf", "0644", "A\n", "boom"))
        r = self.shell('_etc_files; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertNotIn("fail", r.stdout.split("STATES=")[1])
        self.assertIn("command after a change failed", r.stdout)

    def test_dropped_entry_is_removed_with_reload_and_first_run_removes_nothing(self):
        self.mock("sh", "exit 0")
        self.mock("udevadm", 'echo "udevadm $*" >> "$CALLS"')
        self.mock("systemctl", 'echo "systemctl $*" >> "$CALLS"')
        stray = self.etc / "stray.conf"; stray.parent.mkdir(); stray.write_text("not ours\n")
        self.rows(("/etc/systemd/system/u.d/o.conf", "0644", "S\n", "-"), ("/etc/udev/rules.d/r.rules", "0644", "R\n", "-"),
                  ("/etc/keep.conf", "0644", "K\n", "-"))
        self.shell("_etc_files")
        self.assertTrue(stray.exists(), "first run removed nothing")
        self.reset_log()
        self.rows(("/etc/keep.conf", "0644", "K\n", "-"))
        r = self.shell("_etc_files")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.etc / "systemd/system/u.d/o.conf").exists())
        self.assertFalse((self.etc / "udev/rules.d/r.rules").exists())
        self.assertTrue((self.etc / "keep.conf").exists())
        self.assertIn("systemctl daemon-reload", self.log())
        self.assertIn("udevadm control --reload-rules", self.log())
        self.assertEqual((self.state() / "managed-etc").read_text(), "/etc/keep.conf\n")

    def state(self):
        return Path(self.shell("echo -n $STAMP_DIR").stdout)


class RealPlanTests(unittest.TestCase):
    def test_migrated_files_are_in_the_plan_with_their_features(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "config.toml"
            out = Path(d) / "plan"
            env = {**os.environ, "SYSUP_DOTS": str(ROOT), "SYSUP_CONFIG": str(cfg)}
            for prof, gpu in (("vj_desktop", True), ("vj_surface", False)):
                cfg.write_text(f'profile = "{prof}"\napps = "viridjan"\n')
                subprocess.run([sys.executable, "-B", str(ROOT / "scripts/.local/lib/sysup/sysup.py"), "plan", str(out)],
                               check=True, env=env, capture_output=True)
                rows = [r.split("\t") for r in (out / "etc.list").read_text().splitlines()]
                paths = {r[0]: r for r in rows}
                for p in ("/etc/sysctl.d/99-dots-hardening.conf", "/etc/modprobe.d/dots-hardening.conf",
                          "/etc/systemd/coredump.conf.d/dots-hardening.conf", "/etc/systemd/journald.conf.d/99-dots.conf",
                          "/etc/fail2ban/jail.d/dots.local", "/etc/lynis/custom.prf",
                          "/etc/security/limits.d/dots-hardening.conf",
                          "/etc/systemd/system/cachyos-rate-mirrors.timer.d/override.conf"):
                    self.assertIn(p, paths, prof)
                self.assertEqual("/etc/udev/rules.d/99-amdgpu-performance.rules" in paths, gpu, prof)
                self.assertIn("Storage=none\n", Path(paths["/etc/systemd/coredump.conf.d/dots-hardening.conf"][2]).read_text())
                self.assertIn("sysctl -q -p /etc/sysctl.d/99-dots-hardening.conf", paths["/etc/sysctl.d/99-dots-hardening.conf"][3])
            self.assertIn("NetworkManager-wait-online", (out / "systemd-disable.list").read_text())


class UnitsGroupsTests(EtcCase):
    def test_mask_and_disable_skip_done_and_missing_units(self):
        self.plan("systemd-mask.list", "m-new.service\nm-done.service\nm-gone.service\n")
        self.plan("systemd-disable.list", "d-on.service\nd-off.service\n")
        self.mock("systemctl", '''case "$1 $2" in
  "is-enabled m-new.service") echo static ;; "is-enabled m-done.service") echo masked ;;
  "is-enabled d-on.service") echo enabled ;; "is-enabled d-off.service") echo disabled ;;
  "is-enabled"*) exit 1 ;;
  *) echo "systemctl $*" >> "$CALLS" ;;
esac''')
        r = self.shell("_mask_disable_units")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log().splitlines(), ["systemctl mask m-new.service", "systemctl disable d-on.service"])

    def test_groups_added_once_missing_group_skipped_failure_recorded(self):
        self.plan("groups.list", "have\nnew\nnone\nbad\n")
        self.mock("getent", '[ "$2" != none ]')
        self.mock("id", 'echo "me have"')
        self.mock("usermod", 'echo "usermod $*" >> "$CALLS"; [ "$2" != bad ]')
        r = self.shell('_add_groups; echo "STATES=${_RESULT_STATES[*]}"')
        self.assertEqual(self.log().splitlines(), ["usermod -aG new me", "usermod -aG bad me"])
        self.assertIn("group none does not exist", r.stdout)
        self.assertIn("fail", r.stdout.split("STATES=")[1])


class AuditTests(EtcCase):
    def test_failed_units_minus_ignored_for_system_and_user(self):
        self.plan("audit-ignore-units.list", "noisy.service\n")
        self.mock("systemctl", '[[ "$1" == --user ]] && echo "u-bad.service loaded failed failed U" || '
                               'printf "s-bad.service loaded failed failed S\\nnoisy.service loaded failed failed N\\n"')
        r = self.shell('check_failed_units; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertIn("failed system unit: s-bad.service", r.stdout)
        self.assertIn("failed user unit: u-bad.service", r.stdout)
        self.assertNotIn("noisy", r.stdout)

    def test_failed_units_clean(self):
        self.mock("systemctl", "exit 0")
        r = self.shell("check_failed_units")
        self.assertIn("background services: none failed", r.stdout)

    def disk_mocks(self, smart_rc=0, smart_out="SMART overall-health self-assessment test result: PASSED", stats=""):
        self.mock("lsblk", 'printf "sda disk\\nzram0 disk\\nloop0 loop\\nsr0 rom\\nnvme0n1 disk\\n"')
        self.mock("smartctl", f'echo "smartctl $*" >> "$CALLS"; echo "{smart_out}"; exit {smart_rc}')
        self.mock("btrfs", f'echo "btrfs $*" >> "$CALLS"; printf "%b" "{stats}"')
        # Without -l findmnt draws a tree (├─/home): the warning named "├─/home" (2026-12-18).
        self.mock("findmnt", '[[ " $* " == *" -l "* ]] && printf "/\\n/home\\n/\\n" || printf "/\\n├─/home\\n/\\n"')

    def test_disk_health_ok_checks_each_real_disk_and_mount_once(self):
        self.disk_mocks(stats="[/dev/sda2].write_io_errs   0\\n[/dev/sda2].corruption_errs 0\\n")
        r = self.shell("INTERACTIVE=true; check_disk_health </dev/null; printf '%s\\n' \"${WARNINGS[@]}\"")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        # not a terminal and sudo -n works (mock) -> runs
        self.assertEqual(self.log().count("smartctl -H /dev/sda"), 1)
        self.assertIn("smartctl -H /dev/nvme0n1", self.log())
        self.assertNotIn("zram", self.log())
        self.assertNotIn("loop0", self.log())
        self.assertNotIn("sr0", self.log())
        self.assertIn("btrfs device stats /\n", self.log())
        self.assertIn("btrfs device stats /home", self.log())
        self.assertIn("disk health: no SMART failures", r.stdout)

    def test_disk_health_warns_on_smart_failure_and_nonzero_counter(self):
        self.disk_mocks(smart_rc=8, smart_out="test result: FAILED!", stats="[/dev/sda2].write_io_errs   3\\n[/dev/sda2].flush_io_errs   0\\n")
        r = self.shell('check_disk_health </dev/null; printf "%s\\n" "${WARNINGS[@]}"')
        self.assertIn("SMART health check FAILED", r.stdout)
        self.assertIn("btrfs error counter on /: [/dev/sda2].write_io_errs   3", r.stdout)
        self.assertEqual(sum("write_io_errs   3" in l and not l.startswith("==> WARNING:") for l in r.stdout.splitlines()), 1, "same counter on two mounts is one warning")
        self.assertNotIn("flush_io_errs", r.stdout)

    def test_disk_health_waits_without_terminal_or_sudo_ticket(self):
        self.disk_mocks()
        self.mock("sudo", "exit 1")
        r = self.shell("check_disk_health </dev/null")
        self.assertIn("disk health check due — needs sudo", r.stdout)
        self.assertEqual(self.log(), "")

    def test_disk_health_skips_silently_without_tools(self):
        r = self.shell("check_disk_health")
        self.assertEqual(r.stdout.strip(), "", r.stdout)

    def test_new_checks_are_in_the_audit_list(self):
        r = self.shell('echo "${AUDIT_CHECKS[*]}"')
        self.assertIn("check_failed_units", r.stdout)
        self.assertIn("check_disk_health", r.stdout)


class FlatpakOverrideTests(EtcCase):
    def test_overrides_applied_and_dropped_app_reset(self):
        self.recorder("flatpak")
        self.plan("flatpak-override.list", "a.b\t--nofilesystem=home\t--env=X=1\n")
        r = self.shell("_flatpak_overrides")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log().splitlines(), ["flatpak override --user a.b --nofilesystem=home --env=X=1"])
        self.reset_log()
        self.plan("flatpak-override.list", "c.d\t--share=network\n")
        self.shell("_flatpak_overrides")
        self.assertEqual(self.log().splitlines(), ["flatpak override --user c.d --share=network",
                                                   "flatpak override --user --reset a.b"])
        self.reset_log()
        self.shell("_flatpak_overrides")
        self.assertNotIn("--reset", self.log())


class PacnewListTests(EtcCase):
    def test_keep_deletes_pacnew_discard_replaces_and_backs_up_missing_ignored(self):
        k, d, n = self.root / "k.conf", self.root / "d.conf", self.root / "n.conf"
        k.write_text("ours\n"); (self.root / "k.conf.pacnew").write_text("theirs\n")
        d.write_text("old\n"); (self.root / "d.conf.pacnew").write_text("new\n")
        n.write_text("x\n")
        self.plan("pacnew.list", f"keep\t{k}\ndiscard\t{d}\nkeep\t{n}\n")
        self.link("cp", "mv")
        r = self.shell("INTERACTIVE=false; _settle_pacnew </dev/null")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / "k.conf.pacnew").exists())
        self.assertEqual(k.read_text(), "ours\n")
        self.assertEqual(d.read_text(), "new\n")
        self.assertEqual((self.root / "d.conf.bak").read_text(), "old\n")
        self.assertEqual(n.read_text(), "x\n")

    def test_without_terminal_or_ticket_nothing_is_touched(self):
        k = self.root / "k.conf"; k.write_text("ours\n"); (self.root / "k.conf.pacnew").write_text("t\n")
        self.plan("pacnew.list", f"keep\t{k}\n")
        self.mock("sudo", "exit 1")
        r = self.shell("_settle_pacnew </dev/null")
        self.assertTrue((self.root / "k.conf.pacnew").exists())
        self.assertIn("needs sudo", r.stdout)


class HelperTests(EtcCase):
    def test_enable_services_runs_etc_mask_disable_and_groups(self):
        self.plan("systemd-enable.list", "")
        self.plan("systemd-user.list", "")
        self.plan("groups.list", "docker\n")
        self.plan("systemd-mask.list", "m.service\n")
        self.rows(("/etc/a.conf", "0644", "A\n", "-"))
        self.mock("getent", "exit 0")
        self.mock("id", "echo me")
        self.mock("usermod", 'echo "usermod $*" >> "$CALLS"')
        self.mock("systemctl", '[ "$1" = is-enabled ] && { echo static; exit 0; }; echo "systemctl $*" >> "$CALLS"')
        self.link("rm", "uname")
        r = self.shell("enable_services")
        self.assertTrue((self.etc / "a.conf").exists(), r.stdout + r.stderr)
        self.assertIn("usermod -aG docker me", self.log())
        self.assertIn("systemctl mask m.service", self.log())
        self.assertIn("Enabling services: 0 on", r.stdout)

    def test_sudo_edit_keeps_mode_and_reports_failure(self):
        f = self.root / "conf"; f.write_text("a=1\n"); f.chmod(0o640)
        r = self.shell(f'_sudo_edit {f} "s/a=1/a=2/" && echo rc=0; _sudo_edit {self.root}/nope "s/a/b/" || echo rc=1')
        self.assertEqual(r.stdout.split(), ["rc=0", "rc=1"], r.stderr)
        self.assertEqual(f.read_text(), "a=2\n")
        self.assertEqual(oct(f.stat().st_mode & 0o777), "0o640")

    def test_needs_run_accepts_day_and_hour_suffixes(self):
        stamp = Path(self.shell('mkdir -p "$STAMP_DIR"; echo -n "$STAMP_DIR"').stdout) / "s"
        stamp.write_text("")
        t = time.time() - 3 * 3600   # three hours old
        os.utime(stamp, (t, t))
        r = self.shell('_needs_run s 1d && echo A; _needs_run s 2h && echo B; _needs_run s 4h && echo C; _needs_run nostamp 1d && echo D')
        self.assertEqual(r.stdout.split(), ["B", "D"], r.stderr)

    def test_pkg_has_wants_the_exact_name_not_a_provider(self):
        self.mock("pacman", 'echo "wine-cachyos"')
        r = self.shell("_pkg_has wine && echo yes || echo no; _pkg_has wine-cachyos && echo yes || echo no")
        self.assertEqual(r.stdout.split(), ["no", "yes"])

    def test_can_ask_needs_interactive_and_a_terminal(self):
        r = self.shell("INTERACTIVE=true; _fix_tty() { true; }; _can_ask && echo A; INTERACTIVE=false; _can_ask && echo B; "
                       "INTERACTIVE=true; _fix_tty() { false; }; _can_ask && echo C; echo end")
        self.assertEqual(r.stdout.split(), ["A", "end"])

    def test_plan_list_is_loud_when_missing_and_empty_when_empty(self):
        self.plan("x.list", "# note\n\na\nb c\n")
        r = self.shell("_plan_list x.list && echo rc=0; _plan_list nope.list || echo rc=1")
        self.assertEqual(r.stdout.splitlines(), ["a", "b c", "rc=0", "rc=1"])
        self.assertIn("run plan has no nope.list", r.stderr)

    def test_backup_dir_is_unique_and_under_the_state_dir(self):
        r = self.shell('a=$(_backup_dir fix-backup); b=$(_backup_dir fix-backup); [[ "$a" != "$b" && -d "$a" && "$a" == "$STAMP_DIR"/fix-backup-* ]] && echo ok')
        self.assertEqual(r.stdout.strip(), "ok", r.stderr)


if __name__ == "__main__":
    unittest.main()


class NiriLauncherHideTests(EtcCase):
    """2026-12-16: clean launchers hides KDE entries from niri's launcher (DMS ignores OnlyShowIn)."""

    def setUp(self):
        super().setUp()
        self.link("diff", "mktemp", "mv", "rm", "awk")
        self.apps = self.root / "apps"; self.apps.mkdir()
        self.hide = self.root / "hide"
        self.env.update(SYSUP_SYSTEM_APPS=str(self.apps), SYSUP_NIRI_HIDE_DIR=str(self.hide),
                        XDG_CONFIG_HOME=str(self.root / "cfg"), SYSUP_DESKTOPS="niri")
        self.mock("systemctl", 'echo "systemctl $*" >> "$CALLS"; [ "$2" = -q ] && exit 0; exit 0')
        for name, extra in (("kde-only", "OnlyShowIn=KDE;\n"), ("both", "OnlyShowIn=KDE;niri;\n"),
                            ("listed", ""), ("plain", ""), ("hidden-ok", "NoDisplay=false\n")):
            (self.apps / f"{name}.desktop").write_text(f"[Desktop Entry]\nName={name}\n{extra}[Desktop Action x]\nName=x\n")
        self.plan("launcher-hide.list", "listed\nhidden-ok\n")

    def test_dms_stays_out_of_plasma(self):
        # 2026-12-17: dms.service is WantedBy=graphical-session.target, which Plasma reaches too.
        conf = self.root / "cfg/systemd/user/dms.service.d/not-in-plasma.conf"
        r = self.shell("_dms_niri_only; echo FAILED=$_FAILED")
        self.assertIn("FAILED=0", r.stdout, r.stderr)
        self.assertIn("[Unit]\nConditionEnvironment=!XDG_CURRENT_DESKTOP=KDE\n", conf.read_text())
        self.assertIn("systemctl --user daemon-reload", self.log())
        self.reset_log()
        r = self.shell("_dms_niri_only")
        self.assertNotIn("daemon-reload", self.log(), "unchanged: no reload")
        self.assertNotIn("not started in Plasma", r.stdout)

    def test_hides_kde_only_and_listed_entries_then_restarts_dms_once(self):
        r = self.shell("_niri_launcher_hide")
        out = self.hide / "applications"
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["hidden-ok.desktop", "kde-only.desktop", "listed.desktop"], r.stdout + r.stderr)
        text = (out / "hidden-ok.desktop").read_text()
        self.assertEqual(text.count("NoDisplay="), 1)
        self.assertIn("NoDisplay=true\n[Desktop Action x]", text, "the key belongs to [Desktop Entry]")
        conf = self.root / "cfg/systemd/user/dms.service.d/niri-launcher.conf"
        self.assertIn(f"XDG_DATA_DIRS={self.hide}:", conf.read_text())
        self.assertIn("systemctl --user restart dms.service", self.log())
        self.reset_log()
        r = self.shell("_niri_launcher_hide")
        self.assertNotIn("restart", self.log(), "nothing changed: no restart")
        self.assertNotIn("hidden", r.stdout)

    def test_part_of_clean_launchers(self):
        self.assertIn("_niri_launcher_hide", subprocess.run(
            ["bash", "-c", f"source {ROOT}/scripts/.local/bin/sysup; declare -f maintain_launchers"],
            capture_output=True, text=True).stdout)
