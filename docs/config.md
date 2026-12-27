# Layers, run plan and local config

How the three choices per PC, the TOML layers and the local config become the run plan.

Related: [packages](packages.md), [engine](engine.md), [stow](stow.md), [machines](machines.md).

## Three choices and the run plan

- **Three choices per PC (2026-12-14, user).** Local `profile` (machine), `apps`, `desktops`; `layers()` = `system.toml` +
  desktops + machine + app set, in that order (2026-12-23, user; the later one wins a clash), `layered()` merges any list over them (packages, flatpak, systemd, npm, uv, codium, ufw,
  autostart, features, evaluator keep). "Common" app lists are not wanted: an app in two sets is written in both;
  `system.toml` only holds what every PC gets. Hardware need → `profiles/`, wish → `apps/`. The test (2026-12-23, user):
  replace the PC with a different one; a program you would still want is a wish, one you would not need any more is hardware.
  Hardware means the machine needs it to run: `ollama-rocm` stays in `apps/viridjan.toml` although it only suits AMD graphics; decide
  again when a PC without AMD graphics uses that set (2026-12-23, user).
  Gaming (Steam, Wine, gamescope…) is a wish too: it moved from `system.toml` into every app set (2026-12-23, user).
  Only niri or only KDE needs it → `desktops/`; an exception on one PC → its local config. Every list file says so at the top. Unset: machine by hostname,
  its suggested app set, the set's dotset (`suggested_dotset`; a hand-picked dotset survives a set change), `["niri"]`.
  `ONCE_FEATURE` values may also name a desktop. niri is always a desktop (2026-12-17, user: KDE tested, KDE alone dropped):
  `with_niri()` (sysup.py) puts it first in `load_local`, `effective` and `choose-desktops`, so a saved `["kde"]` becomes `["niri", "kde"]`.
  Every `--update` runs `enable_services` (2026-12-19; `_apply_choices` and its `choices-applied` stamp are gone). `_machine_ok` asks when the hostname matches another machine. No `drop` lists any more.
- **Run plan.** `sysup.py plan DIR` resolves the layers +
  local config into `paru-install.list paru-hold.list
  paru-skip.list flatpak-install.list projects.list stow.list env`. sysup
  reads only these (`SYSUP_PLAN_DIR`). `_ensure_plan` builds a temporary one
  unless `SYSUP_PLAN_DIR` is given, choosing the machine from
  `config.toml`, else the profile whose `hostname` is a substring of the host,
  else dies with "run 'sysup --profile NAME'". `env` sets `SYSUP_PROFILE` (= `MACHINE`),
  `SYSUP_DOTSET_DIR` (empty for `none`), `SYSUP_FEATURES`, `SYSUP_APPS`, `SYSUP_DESKTOPS`.
- **Resolution:** install = all layers + local add − local remove
  − declined − skip. **No removal lists (2026-12-13, user):** `[paru].remove`/`.drop`,
  `[flatpak].remove`/`.replace`, the forced pre-upgrade removal, cache restore and demotion of
  local removes are gone. A local remove only leaves a package out of this machine's
  install list and out of `known-packages.list`, so an installed one is unlisted → offered by
  prune-unlisted (and removed by `_remove_orphans` if it is an orphan). Everything installed and
  unlisted is uninstalled only through prune-unlisted. Direct conflicts: `_install_list`
  passes `--useask --ask=4`, so pacman removes the conflicting package in the same
  transaction, after the new one built (2026-11-01). `--useask` is required for
  AUR targets: paru checks their conflicts itself and, under `--noconfirm`, fails
  with "can not install conflicting packages" without it. A swap whose new package doesn't
  declare the conflict now needs a manual `pacman -R` (or the install-conflict post-run fix). A recorded package
  failure never aborts the phase (`install_all` returns 0; the recap sets the exit). Skipped, with a warning,
  when `_protected_conflicts` (`paru -Si` "Conflicts With") hits a protected
  package. A failed repo upgrade skips new installs; an AUR failure (`SYUU_FAIL_DETAIL` "AUR build failed:", or "AUR dependency missing:" = paru's `could not find all required packages` after `Looking for AUR upgrades`, 2026-12-17) doesn't, and one during the installs isn't retried behind a mirror refresh. The detail keeps the indented lines under paru's last error.
  Listed packages pacman reports as orphans are kept but warned once per run (`_warn_listed_orphans`,
  2026-12-13: "we shouldn't use orphaned packages"; `_mark_listed_explicit` removed). `_PROTECTED_PKG_RE` (kernels, firmware,
  ucode, limine, base, glibc, pacman, keyrings…) is never removed by any path.

## Plan lists and tables

- **Other plan lists:** `systemd-enable.list`/`systemd-user.list` (`[systemd]
  enable/user`), `npm-install.list` (`[npm]`), `uv-install.list` (`[uv]`), `codium-install.list` (`[codium]`), `appimage-install.list` (`[appimage]`),
  `ufw-allow.list` (`[ufw] allow`, applied by `ufw_allow` at the end of the
  services action; add-only) —
  layers only, no local overrides. `ignore.list` = local `[ignored]`.
  `known-packages.list` contains all declared install
  names before declined selections are filtered out. The audit reads it to
  treat declined packages as known, not unlisted.
- **App settings (2026-12-15).** `[[ini]]` entries (`file`, `section`, `key`, `value`, optional `app` = process to wait
  for) → plan `ini.list` → `_ini_settings` (dotfiles deploy, `_ini_set`). vj_desktop: qBittorrent's
  `Session\DefaultSavePath` = `/mnt/data/Downloads` (was feature `data-partition`). `[mime]` → `_mime_defaults` (a type named exactly beats another app's `text/*`). Output: one `app settings changed: file (N), …` line, changed keys only; stow: one `stowed: a, b, …` line (2026-12-18, user).

## Features

- **Features** (union over the layers) replace every old `MACHINE == desktop|surface` check:
  `linux-surface`, `desktop-services`, `cpu-performance`, `amd-gpu-tuning`,
  `ollama-model`, `windows-vm`, RAG tools (desktop, no feature since 2026-12-15: app set viridjan's `[docker] compose = ["rag"]` → `_compose_up` in the claude action and every `--update` starts
  Milvus from `rag/`; the claude-context + godot MCPs are `[mcp.*]` entries of app set viridjan; npm/uv/
  `lightrag@summit` (:9621) + `lightrag@dots` (:9622) user units from template `lightrag@.service`, one per document set; docs indexed by `lightrag-index <project>` (scripts; set + sources from the project's `.lightrag.json`; a file whose suffix the server can't parse is uploaded as `<name>.sh`/`.py` (shebang) or `<name>.txt`, so the `dots` set also holds sysup, sysup.py and the TOML lists since 2026-12-15; unknown flags and two files mapping to one upload name (`a/b.md`, `a_b.md`) exit before any upload; waiting for an idle pipeline has the same deadline as indexing); `lightrag-index@dots.timer` (desktop `[systemd].user`) re-indexes daily (`lightrag-hku[api] --with ollama`: [npm]/[uv] entries may carry installer args); `nomic-embed-text` pulled; see `docs/rag-tools.md`),
  `lts-kernel` (desktop, plancia, 2026-12-05: optimize's `_limine_lts_default` puts `*lts` first in
  `/etc/default/limine` `BOOT_ORDER` (`SYSUP_LIMINE_DEFAULT`) + `limine-update`; both kernels listed in
  the profile, mainline = fallback entry. Surface: `vjsurface` picks `linux-surface-lts` when
  `pacman -Si` finds it, else `linux-surface`),
  keyboard layout: profile `keyboard = "layout [variant]"` (default `us intl`; plancia `it`, 2026-12-18) → plan env `SYSUP_KEYBOARD` →
  `_keyboard_layout` (keyboard action + every `--update`, only on a change): `localectl set-x11-keymap` (niri's empty xkb follows it) and, with KDE, `kxkbrc`,
  `no-dev-logins` (plancia, 2026-12-08: `check_logins` skips GitHub, SSH key and Claude),
  `follow-repo` (vj_surface, 2026-12-22, user: "the repo files should be updated on the Surface, not the other way"):
  `_follow_repo` at the start of every terminal run backs up this PC's edits of tracked files and local commits
  (`$STAMP_DIR/follow-repo-<time>/`, branch `sysup-backup-<time>`) and resets the repo to GitHub; files apps create
  there are not touched or reported; `check_local_changes` is a note; Dotfiles save/push are skipped,
  `no-secure-boot` (plancia, 2026-12-08: Secure Boot stays off — `check_firmware` drops dbx/KEK/db/UEFI CA
  updates, `check_secureboot_certs` skips),
  `nvidia` (plancia; every install/--update runs `_nvidia_setup`: the niri VRAM profile + `sudo chwd -a -f` while
  mkinitcpio still has `kms` and no `10-chwd-kms.conf` drop-in, then warns "reboot needed" (2026-12-08); also the one-time
  `nvidia-niri` action — niri wiki's GLVidHeapReuseRatio=0 app profile in
  `/etc/nvidia/nvidia-application-profiles-rc.d/`; `sysup --status` hides one-time
  actions whose `ONCE_FEATURE` (sysup.py) this PC lacks). New machine-dependent behaviour → new feature
  name in the right layer + `_has_feature <name>` in sysup.

## Flags and local config

- **Config flags** (no lock, no plan run): `--profile NAME [--dotset SET]`
  (`sysup.py choose`), `--apps` (`choose-apps`), `--desktop` (`choose-desktops`), `--pkg WHERE NAME…`, `--status` (+ backup tags),
  `--skip-once ID`. Bare `sysup` opens the menu (TTY + fzf), else prints help.
- **Display** (2026-11-01): local `[display]` `text_scale` (hand-edited) → plan env
  `SYSUP_TEXT_SCALE` → `_apply_display` (in `_stow_niri_cfg`) sets
  `gsettings … text-scaling-factor`.
- **Local config** keys: `profile`, `apps`, `desktops`, `dotset`, `github` (repo-menu account; unset = `gh api user` login), `[display]`, `[paru]/[flatpak] add/remove`,
  `[declined]`, `[ignored]` (unlisted installs not to report), `[once]` (date
  or "skip"), `[select]` (`dotfiles`/`repos` subsets; missing = all). Path
  `~/.config/sysup/config.toml`, override with `SYSUP_CONFIG`. `sysup.py`
  moves `~/.config/sysup/config.toml` there once (`migrate_config`; `[last]`
  dotfiles/repos → `[select]`), never over an existing new file; `vjsurface`
  reads the old path until then. Saved atomically, whole file: comments are not kept (header says so).

## Renames and new people

- **Profile renames:** `desktop` → `vj_desktop` (2026-12-08), `surface` → `vj_surface` (2026-12-14). `PROFILE_RENAMES` in sysup.py rewrites a local
  config's old name (`effective`); the compatibility symlink `dotsets/viridjan/desktop` was deleted 2026-12-13,
  after the desktop relinked (symlinked dirs are never stow packages); profile `set_hostname = "vj-desktop"` → plan env
  `SYSUP_SET_HOSTNAME` → `_set_hostname` (start of the services action, `hostnamectl hostname`).
  Chromium/Electron apps lock their profile as `<hostname>-<pid>`, so after a rename they quit silently (Spotify,
  2026-12-14): `_stale_app_locks` (every `--update`) removes `Singleton*` links with another hostname, only those
  older than this boot (a running app may still hold one).
- **Adding a friend:** `profiles/<name>.toml` for their hardware, `apps/<name>.toml` for their apps (`dotset = "<name>"`) and/or
  `dotsets/<name>/` with their stow packages (+ `<profile>/` dirs for niri
  machine files). `.gitignore` secret rules use `dotsets/*/`, so they apply to
  every set.
