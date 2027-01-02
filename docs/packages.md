# Packages, upgrades and projects

Package lists and where an app belongs, how an upgrade runs, what it survives.

Related: [config](config.md), [audit](audit.md), [engine](engine.md).

## Where a package goes

Package install priority: **pacman > flatpak > paru**. If a package is available in official Arch/CachyOS repos, prefer pacman. Flatpak over AUR when both exist, except terminals (`kitty`: the sandbox breaks it). AUR only as last resort. Moved off the AUR on 2026-12-24 (user): the Dux calendar, editor, search and greeter, pdfcraft, photocraft and wordcraft to the CachyOS repo, WhatSie to Flathub. Within AUR, `-bin` is fine (user, 2026-10-25: it updates through paru like
any AUR package; source builds only cost build time). Never list a package and its `-bin` together, and avoid third-party pacman repos (one that can't be avoided needs its key in `_REPO_KEYS`, [engine](engine.md)). Swapping an installed
package for its `-bin`/source twin usually needs no entry: `--ask=4` accepts
the conflict in the same transaction. Never install a name on the malware blocklist: install aborts if any listed package
appears in `~/.local/share/aur-malware-check/data/campaigns/*/packages*.txt`
(refreshed each run; e.g. `alvr`, hijacked June 2026). Check new AUR names there first.

Package lists are TOML (`#` comments inside the arrays are fine):

| Where | Purpose |
|---|---|
| `system.toml` `[paru].install` | Every PC |
| `profiles/` / `apps/` / `desktops/` `[paru].install`, `[flatpak].install` | Machine (hardware) / app set (wishes, complete list) / desktop |
| `system.toml` `[paru].keep` | Base system from the OS installer (base, firmware, ucode, bootloader, keyrings…): only known — never installed, not reported unlisted, never offered by prune-unlisted; an orphaned one is removed like any orphan (plan `listed-packages.list` = install names only, 2026-12-18: Plancia's jfsutils warned every run) |
| `system.toml` `[paru].skip` | Skipped by install + audit even if listed above |
| `system.toml` `[paru].hold` | Installed normally but excluded from automatic upgrades and rebuilds |
| `system.toml` `[paru].pin` | `repo/name`: held from `-Syuu`, then `pacman -S --needed repo/name` (fixed source repo) |
| any layer `[flatpak].install` | Flatpak apps |
| any layer `[systemd].enable` / `.user` | Units enabled by "Enable system services"; dropping one disables it next time (state: `~/.local/state/dots/managed-units`; first run disables nothing) |
| any layer `[[etc]]` (2026-12-16) | Root file under /etc: `path`, `content`, `mode` (0644), `after` (shell command run once as root after a change), `feature`. `_etc_files` (services action, every upgrade and `--update`) writes it only when content or mode differ (`_sudo_put`); an entry dropped later removes the file (state `managed-etc`, first run removes nothing). Systemd drop-ins: `after = "systemctl daemon-reload"`. Hardening, rate-mirrors timer and AMD udev rule live in `system.toml` |
| any layer `[systemd].mask` / `.disable` | Units masked / disabled by the services action (only when present and not already) |
| any layer `[groups].add` | Groups the user joins (services action; missing group skipped) — docker in the app sets that install it (libvirt dropped 2026-12-18: nothing installs it) |
| any layer `[[flatpak_override]]` | `app`, `args`: `flatpak override --user` after the flatpak installs; a dropped app is `--reset` (state `managed-flatpak-overrides`). Installs use `--system`: with a second, per-user `flathub` flatpak asks which one and an unattended install fails (2026-12-24) |
| any layer `[audit].ignore_units` | Failed systemd units `check_failed_units` does not warn about (KDE: `drkonqi-coredump-pickup`, crash dumps are off) |
| `system.toml` `[pacnew]` `keep` / `discard` | `.pacnew` settled before pacdiff (`_settle_pacnew`, needs sudo): keep deletes the .pacnew, discard saves the file as `.bak` and takes the .pacnew |
| any layer `[ufw].allow` | `sudo ufw allow <rule>` per entry (words split; `comment NAME` at the end, one word, names the app in the row, 2026-12-28, user) in "Enable system services"; add-only, `ufw delete allow <rule>` to drop one |
| any layer `[npm].install` / `[uv].install` | Global npm / uv tools, installed if missing (install phase); one an earlier run listed and the lists dropped is uninstalled (state `managed-tools`, like `managed-units`; same for `[codium]`) |
| any layer `[codium].install` | VSCodium extensions (Open VSX IDs, `codium --install-extension`), installed if missing (install phase; IDs compared case-insensitively). No list uses it since VSCodium went (2026-12-28, user); it stays until the Surface has uninstalled its extension (TODO 1.08) |
| `~/.config/sysup/config.toml` | This machine's add/remove/declined/ignored (`sysup --pkg` or by hand) |
| `.dms-plugins.list` | DMS plugins |
| `.install-scripts.list` | Scripts run during bootstrap |

`[[repo]]` entries (name + SSH URL) in `system.toml` (every PC: only `sysup`) and the app sets (2026-12-24, user: no `projects.toml`, no feature `all-repos`; a repo wanted in two sets is written in both) are cloned into `~/Projects/` by `clone_projects` (missing ones only; `listed_repos`; local `[select] repos` limits which, and adds `owner/name` repos picked in the menu's repo list). Every install/`--update` clones the missing ones too (`clone_projects missing`, 2026-12-13, user), so a deleted clone comes back unless unmarked in the menu; a plain folder of that name is left alone, and a repo GitHub does not know gives a warning, not a failure (2026-12-24: `llm-wiki`, the Obsidian vault, is listed before it exists); deferred when the `repos` action follows (first run: SSH key first).
Optional `build = "<cmd>"` → plan `project-builds.list` (`name\tcmd`) →
`update_projects` (install phase + `--update`): `git fetch`, `HEAD..@{u}` checked against `_AUR_REVIEW_RE` (`_review_project`: a hit asks in a terminal, is skipped unattended; diff in `aur-review/project-<name>.diff`), fast-forward merge, then runs
the command in the repo at lowest priority when HEAD differs from
`~/.local/state/dots/builds/<name>`. A dirty tree is skipped with a warning
(neither pulled nor built); a failed pull/build records `build:<name>` and
doesn't stamp. Software built from a git repo goes here, not `.install-scripts.list`; no entry has a `build` since 2026-12-21:
Dux Music (ex dux-player) is AUR `dux-music-git` (user: a package beats an own build), `dux-music-bin` once it is in the AUR. `system.toml`
`[obsolete.replaced]` `"pkg" = [~/.local files]` → plan `replaced-files.list` → `_remove_replaced` (`--update`): own-build files go once the package is installed. The review skips `*.md` (prose quoting `sh -c` was flagged).
Its build tools are the entry's `deps` (2026-12-15): installed only where the repo is cloned, and they win over a local
remove (the app review had marked cmake), which `review-pending` then skips.

## What --update does

- **`--update` = install action (2026-11-24).** `update()` = `check_aur_malware`,
  `refresh_mirrors`, `install_all` (the `install` action), `deploy_dotfiles`, `enable_services` (units already enabled and running are not listed, 2027-01-02, user), `optimize_system`, `_chwd_once` (`sudo chwd -a -f` once per machine, CachyOS 2026-11 release; stamp `chwd-applied` written only after chwd returned 0, so an interrupted run retries; `_nvidia_setup` clears it while mkinitcpio still has `kms`), `_remove_obsolete` (`system.toml` `[obsolete] paths` → plan `obsolete-paths.list`: /etc paths only, removed when present and owned by no package), `dms_import`, `check_held_updates` (2026-12-19, user: what the services and optimize actions set up reaches every PC through `--update`; one-time steps are stamped only once finished). Links + DMS import since 2026-12-14 (a pulled `Mod+P` never reached machines that only
  run `--update`): unexported live DMS edits are overwritten (backup `live-dms` first). `dms_import` copies and
  backs up only files that differ, and skips an empty repo file (`cursor.kdl`: DMS generates the live one). So newly listed packages and conflict replacements land in
  `--update`.
  `_remove_orphans` (2026-12-06: orphans broke upgrades on stale machines; never protected or
  `known-packages.list` names; shared with the audit and the post-run fix) runs inside
  `_upgrade_system`, before `_syuu`.
- **Offline gate (2026-12-04).** `_wait_online` (`getent hosts archlinux.org github.com`, 6 tries
  10 s apart: `SYSUP_NET_TRIES`/`SYSUP_NET_WAIT`, result cached per run) runs before update()'s
  malware pull + mirror ranking, at the top of `install_all` and `phase_sources` (offline,
  `reset_keyrings` could not fetch missing keys), and as the last condition of
  bootstrap's malware gate (it dies without fresh definitions). Offline → one `network` failure
  (`offline (DNS): skipped …`), only `clean_caches` runs (with `--clean`). Tests mock `getent` (fixture default: online).
- **Plugin updates (2026-12-21, user).** Every `--update`: `_update_dms_plugins` (git clones under DMS's `plugins/`: fetch, `_review_change`, `dms plugins update ID`,
  one dms.service restart; folders without their own clone are skipped), the Windows skin (`_setup_kde_theme`) and AUR `-git` packages (`Devel` in paru.conf;
  `_devel_db` fills paru's commit database once, stamp `paru-devel`, with zeroed commits, so each `-git` package rebuilds once). `_review_change` is shared with `_review_project`;
  for `-git` packages only the PKGBUILD is reviewed, not their source. `plugins.lock.json` stays tracked (untracking it would stop the pull on PCs with a changed copy); `_check_repo_current` drops local edits to it before pulling. Other niri/KDE add-ons are packages.
- **Unit restart after upgrades (2026-11-08 DMS, any unit 2026-12-15).** Layers' `[restart.user]` / `[restart.system]`
  `"unit" = [packages]` → plan `restart.list`; `_upgrade_system` snapshots `pacman -Q` of those packages before `_syuu`
  and restarts each running unit whose packages changed (also after a partial failure). `desktops/niri.toml`: dms.service
  ← dux-shell, dux-qt-runtime (what the shell runs on since 2.2). New DMS plugins restart it too.

## Failures and recovery

- **Package failures:** conflict removal/demotion require an exact installed
  package name, not merely a provider. Install conflicts skip mirror retries;
  other failures retain the retry and include the last package error in the
  recap. The CachyOS package name is `dux-shell`; binaries/service
  names such as `dms` remain unchanged.
- **Breaking downgrade (2026-12-15).** `-Syuu` takes a lower version from an earlier repo; cachyos-v3 kept `pcre2`
  10.49 after core-v3 + multilib moved to 10.50, so it broke `lib32-pcre2` and failed every upgrade. `_syuu`: a failure with
  `breaks dependency` and `downgrading from` lines prints an info line `kept <pkg>` (not a warning, user) and retries once with `-Syu` (no downgrades).
- **Failing mirror (2026-11-16).** A mirror that answers a missing file with an HTML
  error page aborts the transaction (`Maximum file size exceeded` on a `.sig`) instead of
  falling through. `_drop_failed_mirrors` (in `_syuu` and `_install_list`) comments out each
  host named in `failed retrieving file … from HOST` in `/etc/pacman.d/*mirrorlist` (never a
  list's last `Server`) and retries once; the next mirror ranking rewrites the lists.
  Since 2026-12-26 also the first server of a repo whose database has an invalid signature (`error: cachyos: signature from … is invalid`; also in
  `_syy`): mirror5.krfoss.org had old databases beside newer signatures, and pacman doesn't try the next mirror for that. Signatures are still checked
  on the next one. While those databases are invalid, pacman counts the repo's packages as AUR ones: "upgraded unchecked" warnings for `linux-cachyos` are that.
- **A failed `paru -Syuu` names its cause in the recap.** `_syuu` tees both the
  first attempt *and* the untrusted-key retry (the retry used to run unlogged, so
  its failure reported nothing), then `_syuu_fail_detail` pulls
  `error: packages failed to build: <pkgs>` out of the log into
  `SYUU_FAIL_DETAIL` — falling back to the last `error:` line when no package
  failed to build. `install_all` folds that into both the `full-upgrade` recap
  note and the `warn`, so one broken AUR package is visible at the end instead of
  buried in 2000 lines of upgrade output.
- **Provider names (2026-10-31).** `pacman -Qq X` answers for a package that
  *provides* X (`vectorcraft` → `vectorcraft-bin`, `wine` → `wine-cachyos`), so
  `_demote_packages` compares the printed name to X before
  acting; otherwise `-Rdd X` fails with "target not found". Same day CachyOS
  renamed DMS: `dms-shell` → `dux-shell`, `dgop` → `dux-gop` (same `dms` binary
  and `dms.service`); listing the old name made the install phase fail on the
  conflict.

## Holds and pins

- **Held packages.** `[paru].hold` (system.toml) excludes named packages from system
  upgrades (including retries) and both rebuild paths. First installation is
  unchanged. Audit and update runs warn about pending held AUR updates with
  review and manual upgrade commands.
- **Pinned repo packages (2026-11-13).** `[paru].pin` entries are `repo/name` →
  plan `paru-pin.list`. The name joins the holds (`--ignore` on `-Syuu`, rebuilds),
  then `_sync_pinned` (end of `_upgrade_system`) runs `sudo pacman -S --needed
  --noconfirm repo/name`, replacing a build from another repo. Nothing pinned now (dux-shell/dux-gop pinned to extra 2026-12-18, dropped the same day once cachyos-extra-v3 had 2.2.0). `extra/go` was
  (2026-11-13 → 11-24): cachyos-v3 `go 1.27.4-2` shipped an x86-64-v4 binary ("can only
  be run on AMD64 processors with v4 microarchitecture support"); `1.27.4-3` runs on v3.

## AUR builds and caches

- **AUR build-time estimate.** `_aur_estimate_text` is printed by
  `_estimate_aur_builds` before each `_syuu`. It sums past build durations for pending `paru -Qua` upgrades (holds excluded)
  and names packages with no history. `_syuu` runs paru with `LC_TIME=C` so
  makepkg's `%c` timestamps parse; `_record_build_times` stores the first
  `Making package` → `Finished making` span per package (latest wins) as
  `aur:<pkg>` in `~/.local/state/dots/build-times.tsv`, including from failed runs.
  `_install_list` / the flatpak loop also record `@pacman-per-pkg` /
  `@flatpak-per-pkg` (one average per call). Per PC since 2026-12-21 (user): the file was in the repo, changed at every build and conflicted
  between PCs. `_move_build_times` takes the old copy over once.
- **Builds run at the lowest priority.** Every building `paru` call goes
  through `_paru` (`nice` to an absolute 19 + `ionice -c 3`). Shells from
  the terminal inherit ananicy-cpp's nice −4, so an unwrapped AUR build (rustc on
  all cores) outranked games — MTG Arena lagged during an update (2026-10-21).
  Use `_paru` for any new build call; plain `nice -n 19` is relative (→ 15).
  With a terminal, `_paru` runs paru in a pty (`script -qefc`, `SHELL=/bin/bash`) so
  pacman draws progress bars/colour despite the log tee (2026-11-24). Logs then hold
  ANSI codes and `\r` redraws: `_paru_log LOG args…` tees and `_clean_log`s before any
  grep (`_syuu_fail_detail`, build times, mirrors, conflicts); `_cleanup` cleans the
  main log. Ctrl-C in a pty build goes to paru only, recorded as a failure.
- **Cache cleanup keeps the AUR sources of installed packages.** `~/.cache/paru/clone`
  holds the checkouts paru reuses and `_review_aur_updates` diffs against.
  `clean_caches` also deletes `${CLAUDE_CONFIG_DIR:-~/.claude}/skills/.trash` (Claude Code's removed
  skills; on a folded ~/.claude it showed up untracked in the repo, 2026-12-04).
  `_prune_aur_clones` (every `clean_caches`) deletes clone dirs none of whose
  `.SRCINFO` pkgnames (dir name if none) is installed — e.g. unsloth's 823 MB,
  2026-11-14. `clean_caches` (menu row "Cleanup space", 2026-12-22, user; incl. `check_flatpak_orphans` and `_docker_prune`:
  `docker image prune -f`, dangling images only, never `-a`, which would delete named images no container runs now, like
  the Windows VM's) runs only with `--clean`, which no longer wipes the paru/yay caches (2026-12-14: one cleaning option).
  **Folders of uninstalled apps** (2026-12-26, user: "ask every time the script wants to delete a folder"): `_ask_leftovers`
  asks about each one, only `y` deletes, and without a terminal it is skipped. `sysup.py leftovers` finds them: names marked
  `removed` in `/var/log/pacman.log` that are not in `pacman -Qq`, not a flatpak and not a command in `PATH`, matched to folders in
  `~/.config`, `~/.local/share`, `~/.local/state`, `~/.cache` and `~/.*`; plus `~/.var/app` folders whose flatpak is not
  installed. Links are never offered. It matches by name, so Firefox's `mozilla` is missed.
  Failed cleanup commands record `cache-cleanup` as failed and suppress the
  success message. Independent work can continue; the final recap returns
  nonzero. Both paccache operations are attempted even if the first fails.

## Past clean-ups

**LibreOffice removal (2026-10-30).** Neither edition belongs in `[paru].install`; an
installed one is unlisted (prune-unlisted). The LibreOffice window rule was removed from niri's `config.kdl`.

**Unused-app cleanup (2026-10-30).** Judged by DMS launcher `lastUsed` + newest
mtime of each app's config/data dirs (the unused report's idle verdicts need 60 days of
wellbeing, from 2026-12-22). Dropped from the lists and uninstalled: kicad +
kicad-library, goverlay, protonup-qt, meld, gwenview,
zathura(-pdf-poppler), btop, unsloth, nicotine+ (re-added 2026-11-03), kolourpaint, firefox, geany,
vial-appimage, flatpaks xemu/Supermodel/melonDS/RetroArch/PPSSPP/ScummVM/
protonmail-bridge/xclicker (+ unlisted OrcaSlicer). Kept on purpose:
pavucontrol, the `*craft-bin` suite. Dropped 2026-12-26 (user): Spotify (flatpak) off viridjan and viridjan_light; both use Spotifast (`spotifast-bin`, in the lists since 2026-12-28, user), Plancia keeps Spotify; glances and `dux-gop` (`dgop`), unused: the Dux shell has the same monitoring code built in (Task Manager, `Mod+M`), and KDE has its own; tmux, unused (kitty has splits and tabs); duf, unused (`df -h`); profile-sync-daemon + `psd` (every PC): it doesn't support Brave and only kept dead Chromium and Firefox profiles in RAM. Dropped 2026-12-24 (user): rofi-ykman-git, stale recipe (2023) and near-dead project; nothing used it. Dropped 2026-12-14 after the app review: gparted, kid3, yad, cmake, ghidra, flatpaks Dolphin/nomacs/Craft Anything (images open in Brave: `mimeapps`). **One app per scope (2026-12-08, user):** removed (via the removal lists, gone since 2026-12-13) — freecad (SolidCraft), spotify-player (Spotify app),
chromium (start-windows uses `brave-origin --app`), dux-files-bin (Nautilus), thunderbird
(MailCraft), shelly + cachy-update + cachyos-hello/-kernel-manager/-packageinstaller (sysup),
emudeck-bin + PrimeHack, rmpc + mpd + hand-installed cliamp (Dux Player; mpv stays as
its audio backend, launcher entry hidden by `scripts/.local/share/applications/mpv.desktop`), Bottles + the Battle.net umu prefix launcher (Steam).
Before adding an app, check nothing installed already covers its scope. (Dolphin file manager dropped
2026-11-10. Nautilus is the file manager everywhere since 2026-12-02 (unlisted: hard
dependency of `xdg-desktop-portal-gnome`): `inode/directory` + `x-directory/normal` default,
and `scripts/.local/share/dbus-1/services/org.freedesktop.FileManager1.service` (user dir beats
`/usr`) so "show in folder" opens it. Pickers: the GNOME portal delegates
FileChooser to Nautilus; a cold D-Bus start for a picker SEGVs it (GTK fallback picker), so
`config.kdl` starts `nautilus --gapplication-service` at login.
Dux Edit (`dedit`, `dux-edit`, app sets viridjan*) is the text editor since 2026-12-17 (user): `[mime]` makes it the default for every
`text/*` and `application/*` type its launcher lists, except `text/html`: Brave, in every app set (2026-12-26, user). Zed comes first (2026-12-26, user): the shared `mimeapps.list` says
`dev.zed.Zed.desktop;dev.duxlabs.edit.desktop` for those types and a PC opens the first one it has, so the desktop and the
Surface use Zed (in both app sets since 2026-12-28, user, instead of VSCodium); Plancia has neither and opens them in its own default. `_mime_defaults` leaves a type alone when its app is anywhere in that list. Dux Edit opens at 50 % of the screen, like Brave and Obsidian (2026-12-26, user; rule in niri's `config.kdl`). Dux Calendar (`dcal`) is the calendar: calendar mime types pinned in `mimeapps`,
`dsearch` + `dcal` in `[systemd].user`; Google account added with `dcal account add google`.)

**Tools of an own build** (`deps`): Dux Music's broke twice on the Surface because only the first missing tool was added. Read the
upstream packaging and list the whole set at once.

## Config files from upgrades (`.pacnew`)

Merging stays a decision per file: `sysup --actions pacnew-merge`, or the question after a run. Never overwrite in bulk.
`system.toml` `[pacnew]` settles the known ones.

| File | Verdict | Why |
|---|---|---|
| `pacman.conf` | keep ours | the new one drops the CachyOS repos and turns `[multilib]` off |
| mirrorlists | keep ours | ranked by rate-mirrors, ranked again every 30 days |
| `locale.gen` | keep ours | en_GB, en_US and it_IT are enabled |
| `limine-snapper-sync.conf` | keep ours | only comments and the system's name differ |
| `resolv.conf` | keep ours | NetworkManager writes it |
| `tpm2-tss/fapi-profiles/*.json` | take the new one | never edited here |
