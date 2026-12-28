# Audit, security and app review

The checks of `sysup --check`, the supply-chain guards, unlisted and unused apps.

Related: [packages](packages.md), [reports](reports.md), [menu](menu.md).

## Checks

- **Audit list.** `AUDIT_CHECKS` is the one list `phase_audit` and `--check`
  run (`_run_audit_checks`). Checks uninstall nothing (2026-12-14, user):
  `_warn_to_remove` names the apps marked to remove and still installed (`review-pending`) in the recap and the ntfy message. `--check` saves its
  results (`name\tstate` + `@warnings\tN`) to `$STAMP_DIR/last-check.tsv`;
  `sysup --status` shows it (`last_check` in sysup.py).
- **Weekly check timer.** Dotset package `systemd-user` ships
  `sysup-check.{service,timer}` (weekly, Persistent, nice/idle);
  `system.toml` `[systemd].user` enables the timer. On failure it calls
  `notify-send`. The service sets `SYSUP_LOCK_WAIT=7200`: `_init_runtime` then
  `flock -w`s instead of dying on a held lock (2026-12-08: a check started with an --update
  skipped its week). `AUDIT_CHECKS` runs `check_aur_malware_report` (`_MALWARE_SOFT`): its
  `_malware_fail` records `aur-malware` failed and returns; the update/bootstrap gates still `die`.
- **Audit results.** Pacman database errors record failed results. Firmware
  refresh/query failures are reported separately; fwupdmgr exit 2 means successful
  execution with nothing to do. Independent checks continue, but the recap exits
  nonzero for failed checks. Update and bootstrap both show AUR failure details.
- **Audit-dependent actions live in one table** (`AUDIT_ACTIONS`, top of the
  file) mapping checklist name → flag var. `_enable_audit_action` sets the flag
  *and* un-skips the audit phase, so an action can't be selected into a phase
  that never runs. Add new ones there only — the checklist and the CLI flag
  both read from it.
- **Skip-when-unchanged (2026-12-02).** `_unchanged_since STAMP PATH` (stamp newer than PATH):
  `check_rebuilds`/`check_python_rebuilds` skip while `/var/lib/pacman/local` (`SYSUP_PACMAN_LOCAL`)
  is unchanged since the last clean result (findings are never stamped; the `rebuild` action never
  skips); paccache skips while `/var/cache/pacman/pkg` (`SYSUP_PKG_CACHE`) is unchanged.
  `update_claude_plugins` runs at most once a day (stamp `claude-plugins`). `paru -Qua` runs once per
  run (`_load_pending_aur`, main shell). `_mark_done` is builtin and best effort.

## Security

- **aur_check systemd false positive (2026-11-24).** aur_check flags every
  `/etc/systemd` unit with `Restart=always` + `RestartSec=30`; some repo packages ship such a unit,
  so enabling one aborted every run. `check_aur_malware` treats exit 2 as clean only when the hits
  are all systemd hits and each passes `_benign_systemd_hit`: a link → `/usr/lib/systemd/…`
  (`SYSUP_UNIT_ROOT`), owned by a non-foreign package, not listed by `pacman -Qkk`.
- **Supply chain, from pasadoorian/Linux_Hacks (2026-11-10).** `check_aur_health`:
  one `paru -Sai` over `pacman -Qmq` (`_aur_info`); warns on maintainers in the
  aur-malware-check `accounts.json` files (aur_check ignores them), packages gone
  from the AUR, and maintainer changes (`_aur_maint_changes`, snapshot
  `$STAMP_DIR/aur-maintainers.tsv`: pkg, maintainer, installed version; a change
  warns until the package is rebuilt). Orphan/out-of-date = info lines.
  `_review_aur_updates` also flags pending updates whose maintainer changed.
  `_AUR_REVIEW_RE` includes `npm|pnpm|yarn|bun install/add/ci/i` + `npx` (the
  Atomic Arch vector). `check_package_files`: `sudo paccheck --sha256sum` at most
  every 60 days (stamp `paccheck`, report `$STAMP_DIR/paccheck.txt`; without a
  terminal or sudo ticket it waits). Findings are `pkg: '/path' sha256sum mismatch` lines (the `warning:` prefix
  is gone in current paccheck, 2026-12-22); `_PACCHECK_REGEN_RE` leaves out files a pacman hook rewrites on purpose
  (TeX Live `language.dat/.def/.dat.lua`); the rest queue fix `reinstall` (`sudo pacman -S`, asked). `check_secureboot_certs` (`linux-surface`,
  Secure Boot on): mokutil KEK/db lack the 2023 Microsoft CAs → warn.
  `check_cpu_vulns`: `/sys/devices/system/cpu/vulnerabilities/*` saying `Vulnerable`.
  `check_arch_audit` (2026-11-24): `arch-audit -u` = advisories with a fixed version →
  warn per package; the rest (`-q -q` minus fixable) = one info line. Offline → warn.
  `check_malware_scan` (2026-11-24): `clamscan -r -i` (nice/ionice) of `~/Downloads`,
  `~/Shared`, `/mnt/data/Downloads` (`SYSUP_SCAN_DIRS`) at most every 6 days (stamp
  `clamscan`, report `$STAMP_DIR/clamscan.txt`); FOUND → warn; exit 2 without FOUND (an unreadable file) warns and still stamps. No clamd; signatures from
  `clamav-freshclam-once.timer` ([systemd].enable). No signatures yet → waits, unstamped.
- **App sources (2026-12-24, user):** `sysup --check --app-sources` (menu: under System check, off by default) → `report_app_sources`: installed AUR packages
  that the pacman repos or Flathub have too, and flatpaks the repos have. It compares names (without `-bin`/`-git`) and shows both versions.
  At the end of the run a table opens without a question first (`_fix_sources`, 2026-12-24, user): one row per app, a column per version
  (installed, pacman, Flathub), ● = chosen, everything starts on installed, no key in 30 s closes it. Move installs the new one, removes the old one, then renames it in the lists
  (`sysup.py move-app`; this PC's own added and keep marks too). A chosen move is done even when it is a downgrade or the package is on the
  skip list (2026-12-24, user); protected packages are not offered. The pacman ones install in one transaction, failed ones again alone. The Report has a `move:NAME` row for each, and names the list files to commit. Settings don't move along to or from a Flatpak. PCs with follow-repo only get the list.
- **Lynis** runs only on request: `sysup --actions lynis`. No application firewall ([history](history.md#tried-or-proposed-and-turned-down)).

- **What is on (2026-11-24, user):** ufw, arch-audit, ClamAV without a daemon, fail2ban for SSH only, Lynis on request, hardening files copied to
  `/etc` (copied, because `/home` mounts after systemd-sysctl). Lynis' `custom.prf` skips every test decided against, so a new
  suggestion is really new. Lines such as NONE or NOT FOUND on its screen are inventory, not findings.
- **Turned down; needs a new reason:** umask 027 (AUR builds would ship files others can't read), `modules_disabled`, `sysrq=0`, `bpf_jit_harden`,
  blocking USB storage, rkhunter (false alarms on Arch; `paccheck` covers it), password ageing, a `/var` partition.
- **Docker bypasses ufw (2026-11-24).** A published port (`"8000:8000"`) listens on every interface and Docker's rules run before ufw's, so the LAN reaches it. Write
  `127.0.0.1:HOST:CONTAINER` in compose files unless the LAN should; check with `docker ps --format '{{.Names}} {{.Ports}}'` for `0.0.0.0`.

## Unlisted, unused and scored apps

- **Unlisted packages:** explicit installs (`pacman -Qeq` + flatpak apps) in
  no list, not skipped/removed/ignored. Sorted with `sysup --pkg
  {shared,machine,apps,all-apps,desktop,local,remove,ignore} NAME…` (`_pkg_cmd` → `sysup.py add`), or uninstalled or ignored
  in the app review. A name to install is looked up first (`_pkg_known`, 2026-12-23, user): refused when it is on the malware
  blocklist or in no repo, AUR or Flathub, added with a warning when the lookup fails. A PC with `follow-repo` refuses the
  repo lists (its next run would undo the edit); a name on this PC's `remove` list gives a warning. The first five go through `add_to_list`, which keeps comments, puts new names under
  the heading "Newly added" (move them into a group by hand) and refuses to write TOML that doesn't parse — commit afterwards; local/remove/
  ignore edit the local config (remove = demote, paru only).
- **App evaluator** (2026-12-14, user): audit check `check_app_scores` → `sysup.py evaluate`: per app with a launcher,
  score = focused hours + DMS launcher launches − days not opened (`usage()`, shared with `last_seen`). Report only.
  `_send_report` cuts the tables from the log (public topic) by the first title and the `Hours since` line: keep both.
  Best + worst 10. `_offer_app_review` (before the recap, terminal + fzf; opens by itself, no question (2026-12-22, user); it has the questions' countdown (`_ASK_SECS`, 30 s, 15 s for "Restart them?" and "no answer" on the question's row (2026-12-28, user), since 2026-12-24,
  user): the header counts down until the first key (arrows, page keys, r/k/h), at 0 `_review_timer` closes it through
  fzf's socket (`--listen`), nothing saved, the later questions skipped; the apps kept when it opens are hidden, h shows/hides them in the same list;
  the unlisted apps of the run are in it too, first, "new" (2026-12-22, user: one list instead of two): k = keep and stop
  asking (also local `[ignored]`), r = uninstall now (`_uninstall_apps`, the code Remove unlisted uses), except in a check,
  where the next Upgrade + install's Remove unlisted uninstalls every app marked r without offering it again; keys r/k edit a rows file, `_review_mark`) → `review-save`:
  to remove = local `[paru]/[flatpak] remove` (so prune-unlisted offers it; protected → kept), to keep = `[evaluator] ignore`, on top of the layers' `[evaluator] keep`
  (out of the scores and the unused check). Every report shows both near the top (`review-list`).
- **Unlisted/unused apps** (`check_unused_apps` → `sysup.py unused PLANDIR [DAYS]`)
  warns, never removes. Bulk cleanup = action `prune-unlisted` (2026-12-08, Plancia; since 2026-12-09 also an
interactive `--update --prune` (menu option "Remove unlisted" under Upgrade + install, off by default; 2026-12-19, user): `_prune_before_update`, before `install_all` (2026-12-18, user: no downloads for apps about to go), only with a terminal + fzf, not `--yes`/timer, silent when nothing is unlisted): `sysup.py unlisted`
  rows in `_menu_pick`, nothing pre-marked (2026-12-09, user) and no y/N after it (2026-12-21, user), `_SYSTEM_PKG_RE` matches in their own group, protected skipped; marked paru →
  `_demote_packages` (temp plan dir), flatpak → uninstall; unmarked stay unlisted (offered again; ignoring = `sysup --pkg ignore` or the post-run fix). Unlisted = every explicit package/flatpak
  in no plan list (incl. remove/demote/`ignore.list`); idle = only apps with a
  visible launcher. Usage = DMS's `~/.local/state/dms/appusage.json`
  (launcher) + `wellbeing/db` (focused seconds per window app_id, BoltDB read
  by regex). Root is `noatime`, so file access times are useless. Idle verdicts
  wait until wellbeing has DAYS (60) of history (began 2026-10-24); terminal apps
  are never judged idle.
