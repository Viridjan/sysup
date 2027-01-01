# sysup internals

Phases, stamps, locks, sudo, helpers and input handling of the bash script.

Related: [config](config.md), [packages](packages.md), [menu](menu.md).

## Phases

Phases use stamps in `~/.local/state/dots/` — heavy phases skip automatically if run recently: keyrings within 48h, mirror ranking within 30 days. A mirror run that fails on both arch and CachyOS is not stamped, so it retries next run.

The keyrings phase leaves a good keyring alone (`_keyrings_ok`: every `*-trusted` master key and repo key is there and trusted, 2026-12-14), else repairs it (`--init`, `--populate`, keys) and wipes `/etc/pacman.d/gnupg/` only when pacman-key fails on it. Every third-party pacman repo key must be listed in `_REPO_KEYS` (repo name → `KEYID [URL]`; a URL = the repo's own key file, used instead of the keyservers, 2026-12-15): `reset_keyrings` imports the ones `_active_repo_keys` names (repo in pacman.conf, or the feature of the same name on). Each key (CachyOS `F3B607488DB35A47` + `_REPO_KEYS`) goes through `_trust_key`: populated keys are only lsigned, missing ones tried on keyserver.ubuntu.com, keys.openpgp.org, pgp.mit.edu; a failure records `keyrings` failed, the run continues and is not stamped (2026-12-08, Plancia: a keyserver outage aborted sources). `setup_linux_surface_repo` trusts its `_REPO_KEYS` entry first: no key, no repo (2026-12-14). A failed `_syy` after mirror ranking is recorded, unstamped, and the run goes on. Both `_syy` (mirror database sync) and `_syuu` (system upgrade) attempt one recovery for "unknown trust" using that map; a package name without a mapped key (the `-Syuu` case) gets `pacman-key --populate` + `_trust_key` on every known key (2026-12-09).

```
sources → install → dotfiles → configure → audit
```

| Phase | Contains |
|---|---|
| `sources` | install paru, reset keyrings, surface repo, rank mirrors (flathub remote: install; repos: repos action) |
| `install` | conflict removal, demotions, disk check, AUR review, full upgrade, install pacman/flatpak/AUR packages, flatpak update, npm/uv tools, cache cleanup |
| `dotfiles` | stow symlinks, DMS config import |
| `configure` | system services, snapper, keyboard, greeter, keyring-pam (user-prompted); DMS plugins, install scripts, fish, claude, VMs (first-run prompted) |
| `audit` | (`AUDIT_CHECKS`) orphan packages, unlisted/unused apps (report only), flatpak cleanup, rebuild check, pacnew files, modified configs, DMS owner, logins, firmware updates, AUR malware + health, pacman db, Secure Boot certs (surface), CPU vulns, arch-audit advisories, ClamAV scan (weekly), package files (60 days) |

Bare `sysup` opens the menu in a terminal (help otherwise); `--help` lists the options, `--help-actions` the action IDs. A test compares the options
the script accepts with `--help` and the fish completion (2026-12-23).
`--yes` runs the legacy full bootstrap, `--update` and `--check` stay direct.

## Input, locks and installers

- **Input and failure handling.** Package lists and installed-package queries
  must be read successfully before installation. Malware package matching reads
  definitions once per batch and fails if a required input cannot be read.
  A partial paru failure invalidates
  the installed-package index so retries query the actual installed state.
  Installer lists use a separate file descriptor, closed in child shells, so
  installers cannot consume subsequent commands. Installer stdin stays available.
- **Single instance.** An flock on `~/.local/state/dots/sysup.lock` is taken
  *before* log rotation; a second run exits with a message. `--help` skips
  runtime init entirely (no lock, no log rotation, no stamps). Main execution is guarded by a
  `BASH_SOURCE` check so tests can source the file for its functions.
- **Installer pipelines use `bash -o pipefail -c`.** Child shells do not
  inherit pipefail. Without it, a failed download piped into an empty successful
  installer was reported as done. Each installer outcome is recorded.

## Helpers

- **Helpers (2026-12-16).** `_sudo_put PATH SRC [MODE]` (0 written / 1 unchanged / 2 failed; unreadable PATH counts as changed),
  `_sudo_edit FILE SEDARGS…` (root `sed -i` through a temp copy + `sudo install`, mode kept; pacman.conf, locale.gen,
  limine/grub, mirrorlists, cpupower), `_can_ask` (= `$INTERACTIVE && _fix_tty`, every prompt gate; menu, first-run pickers,
  `--check`'s sudo prompt and prune-unlisted stay TTY-only), `_sudo_ready MSG` (terminal or valid ticket, else an info line and 1:
  paccheck, disk health, pacnew), `_pkg_has NAME` (exact name, not a provider), `_plan_list NAME` (plan list; missing file = error
  on stderr and 1, empty = empty), `_needs_run NAME 60d|2h|secs`, `_rebuild_or_warn`, `_backup_dir KIND`, `_sc system|user` for
  systemctl, `_PACMAN_CONF` (`SYSUP_PACMAN_CONF`) and `_mirrorlists` (glob at call time, `SYSUP_PACMAN_D`). Audit checks
  `check_failed_units` and `check_disk_health` (SMART via smartctl, `btrfs device stats`; needs sudo) are in `AUDIT_CHECKS`.
- **From the Arch wiki's System maintenance page (2026-12-22, user):**
  - *Arch news* (`_arch_news`, in `_upgrade_system` before `_syuu`): posts from archlinux.org/feeds/news since the
    stamp `arch-news` (a first run: the last 14 days); an interactive run asks "Upgrade now?", and `n` skips the upgrade
    and the installs after it. The stamp moves only past posts that were shown.
  - *Replaced libraries* (`check_stale_libs`, after every upgrade and in `--check`): `sysup.py stale-libs` reads every
    process's maps (as root through the run's sudo grant, else only yours) for deleted files from `/usr/lib` or
    `/usr/bin`. The Report names every program once, in columns, under the one action that fixes them all: the shared one, else "reboot" when a system service or a "reboot" row is among them, else "log out and in" (`_stale_table`, 2027-01-01, user); during the run
    nothing (2026-12-28, user). In a menu run the last step's list counts. Services get a restart offer at the end of the run (`_fix_restart`, 2026-12-24, user: a table of service, kind and reason, one short question, then nothing but the failures, as errors, also in the Report),
    apps "restart the app". Never restarted: `_STALE_KEEP_RE` (login manager, logind, dbus, polkit, `user@`, journald:
    "reboot"), `_STALE_SESSION_RE` user units (niri, dms, Plasma: "log out and in"; 2026-12-22, user: restarting niri ends
    the session), sysup's own units ("its next start") and what would cut something in use: `_STALE_BUSY_SYSTEM_RE` (docker and VMs, network, VPN,
    Bluetooth: "reboot") and `_STALE_BUSY_USER_RE` (sound, the keyring, mounts, portals, apps running as units: "log out and in"). A replaced kernel is `_warn_reboot`.
  - *Journal errors* (`check_journal_errors`, `--check`): `journalctl -b -p 3`, the count and the 5 most frequent
    messages (numbers masked, refused sudo calls as one row), in the Report (`_JOURNAL_ROWS`, 2026-12-28, user). Between `── Journal errors` and `── End of journal errors`, which `_send_report` cuts:
    lines can hold network and device names.
  - *`~/.cache`* (`check_home_cache`, `--check`): size and the 5 biggest folders, in the Report (`_CACHE_ROWS`, 2026-12-28, user); `_CACHE_SAFE` (winetricks, go-build)
    over 200 MB are offered for deletion (fix `cache`). Nothing else there is deleted.
  - *Removed repositories* (`check_old_repos`, `--check`, 2026-12-22, user): an enabled `[community]`, `[testing]`,
    `[staging]` (or their -testing/-debug) section in `pacman.conf` makes syncs fail; the warning names them and how to
    remove them. Nothing is edited. Paru local repos (`paru -Ld`) don't apply: no PC uses `LocalRepo`.

## The window: `sysup-gui`

GTK 4 + libadwaita (2026-12-26, user: for the people whose PCs the user looks after, all on CachyOS). It holds no logic: its
main page is the terminal menu (`sysup --menu-rows` = `_menu_rows`, ticks at the start = `_MENU_ON`) and Run is `sysup --menu-run A,B` = `_menu_go`,
the menu's own Run row, so a new row reaches both. Setup, Repos and Profile use the same `sysup.py` commands as the menu.

- `lib/sysup/gui_run.py` (no GTK, tested in `tests/test_sysup_gui.py`) runs sysup in a pseudo-terminal, so its terminal checks pass.
- `SYSUP_GUI` = a random token of the run. With it set, `_ask` and `_confirm` print `@@TOKEN ask TEXT@@` to `/dev/tty` and read one
  line back; `timeout` (5 minutes in the window) skips the questions after it. The lines since the last heading are the dialog's text.
  `_ask_text` (`text PROMPT<TAB>DEFAULT`) and `_menu_pick` (`pick FILE`: the window writes the marked IDs into it) go the same way.
  A new question needs nothing extra when it goes through `_ask`, `_confirm`, `_ask_text` or `_menu_pick`; a bare `read` hangs the window: `[y/N]` and `[r]epo / [s]kip` become buttons.
- Passwords go to sudo only: `SUDO_PROMPT` carries the marker, the terminal has echo off, nothing is stored or logged, and a prompt
  sudo gave up on is withdrawn. A new `sudo -p` must use `_sudo_prompt`, or the window never sees the prompt.
- `_check_lockout` runs before the first password of `_sudo_prime` and `--check` ([troubleshooting](troubleshooting.md)).
- Everything that needs a real terminal checks `_gui` and skips with a note or warning: the app review (`_has_fzf`), pacdiff, GitHub login, ssh-key (the window opens kitty for the last two).
- `_recap_table` writes the results to `SYSUP_GUI_RESULT` (`R` and `W` rows, as in `SYSUP_RECAP_FILE`).
- pacman moves between the rows of parallel downloads with `ESC[nE`/`ESC[nF`, not line breaks: `_clean_log` (logs) and `gui_run.py`
  (Details) turn those into rows and drop bars below 100% (2026-12-26, user).
- Stop sends Ctrl-C to the running command and SIGINT to sysup and the sysup it started (`--menu-run`), whose trap (window only) exits when that command is over.

## Borrowed ideas: AUR review, sudo grant, staged checks

- **Borrowed from aconfmgr/decman/metapac/dotbot/Lavender-Night (2026-10-27).**
  - *AUR update review* (`_review_aur_updates`, before every `_syuu`): paru has
    SkipReview, so each pending AUR update's `~/.cache/paru/clone/<base>` is
    fetched and `HEAD..@{u}` saved to `~/.local/state/dots/aur-review/<base>.diff`.
    Added lines matching `_AUR_REVIEW_RE` (curl/wget/`base64 -d`/eval/`| sh`…; a bare `base64` flagged Go's `encoding/base64`, 2026-12-15) put
    the package in `_AUR_FLAGGED`, which `_syuu` adds to `--ignore` unless an
    interactive run confirms. Upgrading it by hand moves HEAD and clears it.
    A failed fetch leaves that update out of the run; a package without a local clone is upgraded
    with a warning that it could not be compared (2026-12-14; since 2026-12-18 it names both versions and links the AUR
    change log). Missing clones are not refilled (user, 2026-12-18: pre-2026-12-14 cleaning left 13 gaps; each warns once).
  - *AUR source keys* (`_import_aur_keys`): `validpgpkeys` from the updated
    `.SRCINFO` are imported into the USER keyring (`gpg --recv-keys`), which
    is what makepkg checks — `pacman-key` never covered it. New installs: `PgpFetch` in `paru.conf` (2026-12-29).
  - *Staged niri validation*: `_stow_niri_cfg` builds a temp mirror of
    `~/.config/niri` with the new links (includes resolve against link paths,
    verified) and runs `niri validate` first; invalid → links unchanged,
    `niri-config` recorded failed.
  - *Unticked packages are unlinked*: `_unstow_unticked` unstows packages
    recorded in `~/.local/state/dots/stowed-pkgs` that are no longer in
    `stow.list` (never niri). Root packages now `--restow`.
  - *Dead links*: `_prune_dead_links` removes broken links under `~/.config`
    (depth 3), `~/.local/bin`, `~/.local/share/applications` — only ones
    resolving into `$DOTS_DIR`.
  - *Pinned installers*: `@sh <url>` lines in `.install-scripts.list` run only
    if the script is byte-identical to the last run's copy
    (`~/.local/state/dots/installers/`); a change shows a diff, interactive
    asks, `--yes` skips. First run records it (trust on first use).
  - *Audit additions*: `check_modified_configs` (`pacman -Qii` `[modified]`
    backup files; warns only on files new since the last audit, baseline in
    `modified-configs.txt`), `check_dms_owner` (dms.service enabled AND a niri
    spawn), `check_logins` (gh token, SSH key, claude/codex/
    vesktop credentials — only for installed tools, local checks only; a note, not a warning, 2026-12-22, user).
    `sysup --actions lostfiles` runs `pacreport --unowned-files` (~1 min, report).
    `sysup --actions lynis` (2026-11-24): `sudo lynis audit system --quick`, report copied to
    `$STAMP_DIR/lynis-report.dat` (+ `lynis.log`); warnings → warn, prints hardening index + suggestion count.
    `check_lynis_age` (audit) = info line when that copy is over 90 days old.
  - *Preflight*: refuses to run as root; warns under 5 GiB free on `/`
    (`SYSUP_MIN_FREE_GB`); keeps an existing sudo ticket alive (`sudo -n -v`
    loop, terminal runs only, killed in `_cleanup`). `--update`/`--yes` (and `--actions` with sources, install, rebuild, orphan-removal or prune-unlisted, so the first run too, 2026-12-14) in a terminal
    first ask for it once (`_sudo_prime`: `sudo -v -p`, no header line since 2026-12-19, skipped when a ticket is valid; a prompt nobody answered (`timed out reading password`) is an info line, not a warning: root steps ask again, 2026-12-15): an unattended prompt mid-run timed
    out and failed the upgrade and paccache (2026-11-08). The ticket is per terminal and
    `_paru`'s pty is a new one, so each paru call asked again: after the password
    `_sudo_run_grant` installs `/etc/sudoers.d/zz-sysup-run` (`NOPASSWD: ALL` + `verifypw=any`: paru's SudoLoop runs `sudo -v`, which otherwise still asks, 2026-12-02; visudo-checked),
    `_cleanup` removes it, a `systemd-run` 6h timer covers a killed run (no timer → revoked at once; every run removes a stale one right after taking the lock, 2026-12-12) (user choice 2026-11-27;
    a `timestamp_type=global` drop-in would need a second password). Sudo failures are named in
    the recap (App sources takes the same grant when something is chosen to move and the run has none, 2026-12-24, user): `_syuu_fail_detail` reports paru's `sudo:` line, paccache warnings append
    `_sudo_cause` (`sudo -n true` fails = no ticket).

## Automount

- **Automount paths.** Mount points must be absolute, without newlines, carriage
  returns or commas. Escape spaces, tabs and backslashes in fstab fields and
  preserve those escapes when writing bind entries. Ownership options use the
  selected user's actual UID/GID rather than assuming 1000.

- **Automount lives in `scripts/.local/lib/sysup/automount.sh`**, sourced on
  first call by the `automount_disks` stub (path `$SYSUP_LIB/automount.sh`, from the resolved
  script path: the relative `${BASH_SOURCE%/*}` broke `bash sysup` run in its own dir, 2026-12-08). Tests that need
  `_fstab_escape` first `source "$_AUTOMOUNT_LIB"`.
