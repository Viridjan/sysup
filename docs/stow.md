# Stow and dotfile deployment

How the dotsets reach $HOME, what happens on a conflict, and how settings come back.

Related: [layout](layout.md), [dms](dms.md), [config](config.md).

## Rules

- **Stow** deploys `stow.list` (local `[select] dotfiles`, default every package in
  the set) from `SYSUP_DOTSET_DIR`; `scripts` always from the repo root.
  **Profile variants:** a package dir `<pkg>@<profile>` (e.g. `kitty@vj_surface/`) is
  stowed INSTEAD of `<pkg>/` on that profile (`stow_pkgs`); with no `<pkg>/` it is a
  profile-only package. Whole-package copy, not an overlay: stow can't put one file over
  a folded dir. `[select] dotfiles` names the base. `deploy_dotfiles` runs
  `_unstow_unticked` before stowing, so a swap drops the old links first. niri has no
  variants (machine files: `dotsets/<set>/<profile>/`). Dotset
  `none` → only `scripts`; DMS import/export warn and skip.

`niri` uses **file-level symlinks** — the `cfg/` and `dms/` directories are real, but individual `.kdl` files are symlinked. `scripts` is stowed `--no-folding`: `~/.local/bin` is a real directory with per-file links to the tracked scripts (incl. `sysup`), so installers (npm -g, uv, codex, AppImages) write there and never into the repo. All other packages use directory-level symlinks.

`claude` may need `sysup --actions dotfiles-save` on a fresh machine (absorbs existing real files, backing them up first).
`~/.claude` is unfolded (file-level links). Claude Code writing a memory file or plugin script replaces its link with a real file → `stow conflict in 'claude'`. `_warn_unfolded` skips `.claude` (unfolded on purpose). `ponytail-statusline.sh` is untracked + ignored (the plugin rewrites it every session; `statusline.sh` reads the plugin cache copy). If live is newer: `mv` it over the repo copy, then `stow --restow -t ~ claude`.

`vj_desktop/`, `vj_surface/` and `plancia/` inside a set are not stow packages: `_stow_niri_cfg` links the files of the dir named after the active profile.

- **Stow: the repo wins (2026-12-08, user).** A conflicting live file is moved to
  `$STAMP_DIR/stow-replaced-<time>/<pkg>/` by `_stow_repo_wins` and the package restowed; only
  links pointing outside the repo ("not owned by stow") go the same way (`_repo_wins_paths`). A package
  left unfolded (real dir) is refolded by `_refold` (from `_warn_unfolded`): unstow, dir to the backup,
  restow, `cp -an` the non-repo files back (they land in the repo dir); never `.claude`.
  On a folded ~/.claude this replaces newer live memory files too (backup kept).
- **Stow uses `--adopt` only in Stow settings**, which backs both live and repository versions up to
  unique `~/.local/state/dots/adopt-backup-<ts>-<suffix>/` directories first.
  Backup failures or unknown Stow conflict formats cancel adoption. Both
  conflict wordings are parsed: Stow 2.4 (`cannot stow X over existing target
  T since neither a link nor a directory…`) and Stow 2.3 on the Ubuntu CI
  runner (`existing target is neither a link nor a directory: T`). See [sysup](sysup.md).
  Common packages use a single `stow --restow` invocation per package, not
  separate unstow/install calls. Stow checks the full plan before executing it,
  so a conflict preserves that package's working links. Do not restore the
  blanket `stow -D` loop: it removed links before discovering conflicts.
- **Guards added 2026-11-01 (Surface incidents).** `_warn_unfolded` (after each
  home package stows): warns when a target is a real dir instead of a folded
  link (stow then links file by file and new files never reach git; skips
  shared parents incl. `~/.config/systemd/user`). `check_pacnew` snapshots
  `pacman.conf` + `/etc/pacman.d/*mirrorlist` before `pacdiff` and restores
  one if the merge dropped a `[repo]` section or every `Server` line (an `o`
  overwrite had removed the CachyOS repos). `check_kernel` (audit, every PC since 2026-12-15) warns when the running kernel's package
  (`/usr/lib/modules/<release>/pkgbase`) isn't one the machine lists.

## Saving settings, backups, export

- **DMS and Git actions.** One `dms-import` entry applies the seven repository
  overrides including colors. It does not pull Git or deploy links. `export`
  saves live DMS settings except colors. Git export follows it and precedes
  Stow and DMS import. It requires interactive staging, diff review, commit-message
  entry and push confirmation; normal hooks stay enabled and local commits survive
  push failures. A failed push (or no upstream) sends the changes with the online report instead
  (`_upload_by_report`, 2026-12-18, user: Plancia can't push); the push never asks for credentials (`GIT_TERMINAL_PROMPT=0`). Nothing commits or pushes without that confirmation. Noninteractive
  `--yes` retains the legacy dotfiles phase (deploy and DMS import).
- **Stow settings (2026-12-14, user: adopt + save unified; never after the repo version was applied).** `_stow_first` (start of
  `update()` and of `bootstrap`'s phases, again before the first deploy when stow was only just installed) runs `dotfiles_save` once:
  `dms_export`, `deploy_dotfiles` with `STOW_ADOPT`, `check_local_changes`, `_REPORT_STOW` (report title "sysup settings of X");
  any recorded failure → `die`. Outdated ≠ edited: `_old_repo_version` (live blob is in the file's git history) keeps the repo
  version, for adopt, DMS and niri files. `dms_export` merges three-way (`git merge-file --ours`) against `$STAMP_DIR/dms-applied/`,
  written by `dms_import`; a merge niri rejects (`_dms_valid`) falls back to the live file; an empty repo file = left to DMS.
  `_niri_keep_live`: a real file where a niri link goes is adopted or backed up (`ln -sf` silently lost it before).
  New files are reported by name only. Tests: `tests/test_sysup_stow_settings.py` (real git + stow).
- **Dotset backups (2026-11-08).** `_backup_dotset head|work|live-dms`: local
  tags `backup/<set>/1` (newest) and `/2` on snapshot commits (temp
  `GIT_INDEX_FILE` + `commit-tree`, so branch/index/tree are untouched;
  ignored files excluded). `head` before git export (last saved commit),
  `work` before deploy and restore, `live-dms` (working tree + live DMS kdl)
  before dms-import. Rotates only when the set's subtree changed. Never
  pushed (commit-tree skips the secret-scan hook). `--restore 1|2`:
  `git restore --source` of the set, working tree only; it is cancelled when the current state can't be
  snapshotted first (`_snapshot_dotset` fails, 2026-12-13); every other caller warns and continues. Tests:
  `tests/test_sysup_backup.py` (real temp git repo).

## Commands

The repo lives at `~/Projects/sysup`, so stow's default target (the parent dir) is `~/Projects`, not `~`. Always pass `-t ~`.

```bash
# Full bootstrap or re-apply everything (idempotent)
bash scripts/.local/bin/sysup

# Same, non-interactive (no prompts)
sysup --yes

# Update = the install action (upgrade + install every missing listed package/flatpak/tool),
# then stow-symlinks + dms-import (2026-12-14)
sysup --update

# Audit installed software: orphans, rebuilds, pacnew, firmware
sysup --check

# Detect internal partitions and add to /etc/fstab interactively
sysup --actions automount

# Apply CachyOS tuning (idempotent): CPU governor, mask lvm2-monitor (no LVM; NM-wait-online is
# [systemd] disable, the rate-mirrors 2h drop-in and AMD GPU udev rule are [[etc]], 2026-12-16),
# VerbosePkgLists on in pacman.conf (one package per row; was turned OFF until 2026-11-14;
# since 2026-11-24 also re-checked before every upgrade by _pacman_verbose_lists;
# _pacman_download_timeout there too (2026-11-27): comments out CachyOS's DisableDownloadTimeout,
# which let a stalled download (dead hotspot) hang paru -Syuu forever;
# _ensure_locales there too: generates locales /etc/locale.conf names but locale -a lacks;
# Lynis hardening (2026-11-24; [[etc]] in packages.toml since 2026-12-16, written by _etc_files: sysctl.d,
# modprobe.d, coredump.conf.d, journald, security/limits.d, fail2ban/jail.d, lynis/custom.prf). COPIED, not stowed:
# /home mounts after systemd-sysctl at boot. Skipped: umask 027 (AUR builds would ship
# files others can't read), modules_disabled, sysrq=0, bpf_jit_harden (OpenSnitch eBPF));
# _no_boot_splash (2026-12-07, user): drops `splash` from limine KERNEL_CMDLINE / GRUB_CMDLINE_LINUX*
# + limine-update / grub-mkconfig (stamp no-splash only after the rebuild): text boot, no Plymouth dots screen;
# every limine-update goes through _limine_update: output de-ANSI'd/one line (its WARNINGs → warn), and a config
# it reports as conflicting (/boot/EFI/limine/limine.conf, read when firmware starts \EFI\limine\limine_x64.efi)
# is moved to <file>.sysup-old, then it reruns
# _fake_joysticks_off (2026-12-12, also before every upgrade): /etc/udev/rules.d/71-dots-not-joysticks.rules drops
# ID_INPUT_JOYSTICK from the USB ids in the layers' [input] not_joysticks (vj_desktop: ASRock LED Controller 26ce:01a2,
# RGB = js0: Unity games (Silksong) took it as the gamepad); none listed = the file is removed
sysup --actions optimize

# Add pam_gnome_keyring.so to /etc/pam.d/greetd (idempotent; fixes keyring unlock prompt)
sysup --actions keyring-pam

# Save live settings → repo (then commit): DMS overrides ~/.config/niri/dms/*.kdl (not colors)
# Merged 2026-11-24 from dms-export + snitch-export (OpenSnitch removed 2026-12-02);
# old IDs (also steam-launchers/app-launchers → launchers, python-rebuild → rebuild)
# still work as ACTION_ALIASES in sysup.
sysup --actions export

# Sync DMS overrides: repo → live (skips auto-generated files)
sysup --actions dms-import

# Remove Steam game .desktop launchers (games start from Steam) + keep Big Picture off,
# then stale non-Steam app launchers (subfolders too, e.g. wine/; an entry without [Desktop Entry] = broken, 2026-12-17)
sysup --actions launchers

# Rebuild packages flagged by rebuild-detector or built for an old Python
sysup --actions rebuild

# Interactively merge .pacnew files (pacdiff; overwrites keep a .bak)
sysup --actions pacnew-merge

# Stow settings: save this PC's settings (conflicting files + live DMS kdl) into the repo, then report the diff online.
# Always before install/links/import; `--adopt` with --update or --actions does it first
sysup --actions dotfiles-save

# Cleaning is opt-in since 2026-12-14 (user): old package downloads, stale AUR clones, unused flatpak runtimes
sysup --update --clean

# Skip specific bootstrap phases (space-separated).
# ONLY these five names work — they are matched against the phase names passed
# to _run_phase. `SKIP_PHASES="mirrors keyrings"` (documented here until
# 2026-09-15) matched nothing and silently skipped no phases: mirrors/keyrings
# are stamp names, throttled by _needs_run, not phases.
SKIP_PHASES="sources install dotfiles configure audit" sysup

# Re-apply all packages at once (scripts, the chosen set incl. niri links + /etc packages)
sysup --actions stow-symlinks

# By hand
cd ~/Projects/sysup && stow --no-folding --restow -t ~ scripts   # keeps ~/.local/bin a real dir
cd ~/Projects/sysup/dotsets/viridjan && stow --restow -t ~ <pkg>
sudo stow -d ~/Projects/sysup/dotsets/viridjan --restow -t / brave   # root target

# Remove a package
cd ~/Projects/sysup/dotsets/viridjan && stow -D -t ~ <pkg>
```

`niri` is not stowed — DMS owns `~/.config/niri/`. Re-run `sysup` to refresh symlinks.

## Adding a new config package

```bash
# 1. Create package structure mirroring the target path
mkdir -p ~/Projects/sysup/dotsets/viridjan/<pkg>/.config/<pkg>

# 2. Copy live config into the package
cp -r ~/.config/<pkg>/. ~/Projects/sysup/dotsets/viridjan/<pkg>/.config/<pkg>/

# 3. Remove the real directory so stow can create the symlink
rm -rf ~/.config/<pkg>

# 4. Stow it
cd ~/Projects/sysup/dotsets/viridjan && stow -t ~ <pkg>
```

Result: `~/.config/<pkg>` becomes a directory symlink into the repo. App writes go directly into the repo from then on. sysup deploys every dir in the set unless local `[select] dotfiles` lists a subset.

## Repo and folder migrations

- **Repo rename (2026-12-13, user):** `~/Projects/dots` + `Viridjan/dots` → `~/Projects/sysup` + `Viridjan/sysup`
  (GitHub redirects the old URL). `_migrate_repo_folder` (start of every run, before the menu; skipped while another
  run holds the lock or `~/Projects/sysup` exists) moves the folder, leaves a `~/Projects/dots` → `sysup` link, updates
  origin, moves Claude's `projects/…-Projects-dots` dir (link left) and repoints every symlink (`_relink_repo`: stow
  calls a link through the old path "not owned"), then relaunches; `_deploy_root_pkg` repoints the `/etc` ones with sudo.
  `load_local` maps `dots` → `sysup` in `[select] repos`. Unchanged on purpose: `~/.local/state/dots`, the LightRAG set
  `dots` (unit `lightrag@dots`; the index timer is `lightrag-index@sysup` since 2026-12-16: the `~/Projects/dots` link was gone and `@dots` failed every day), `SYSUP_DOTS`/`DOTS_DIR`.

Before 2026-09-25 `~/.local/bin` was a folded link into `scripts/.local/bin/`, so every installer wrote into the repo. One-time migration per machine (on the Surface: run it **before** `git pull`, since the pull deletes the tracked installer links it still serves from PATH):
```bash
bash <<'EOF'
set -eu
B=~/Projects/sysup/scripts/.local/bin
KEEP=" sysup start-windows start-keep "
[ -L ~/.local/bin ] || { echo "already unfolded"; exit 0; }
T=$(mktemp -d ~/.local/bin-migrate.XXXX)
for f in "$B"/* "$B"/.[!.]*; do
  [ -e "$f" ] || [ -L "$f" ] || continue
  n=${f##*/}; case "$KEEP" in *" $n "*) continue;; esac
  mv -n -- "$f" "$T/" && [ ! -e "$f" ] && [ ! -L "$f" ] || { echo "FAILED: $n (staging: $T)"; exit 1; }
done
cd ~/Projects/sysup && stow --no-folding --restow -t ~ scripts
mv -n -- "$T"/* ~/.local/bin/ && rmdir "$T"
EOF
```
