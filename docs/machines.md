# Machines, login screen and Surface

The PCs and what is special about each, the greeter, greetd and the Surface repair script.

Related: [setup](setup.md), [config](config.md), [engine](engine.md), [troubleshooting](troubleshooting.md).

## The PCs

| Machine | Hardware | App set | Special |
|---|---|---|---|
| `vj_desktop` | tower: Core i5-13400F, Radeon RX 6700 XT 12 GB, 31 GiB RAM, 3440x1440 at 165 Hz | `viridjan` | the main PC: niri + KDE, the only one with local AI, VR and the Windows VM; receives the reports |
| `vj_surface` | Surface Pro 9: Intel Core i5-1235U (2 performance + 8 efficiency cores, 12 threads), Iris Xe | `viridjan_light` | the portable one: linux-surface kernel, GRUB, touch and pen, screen rotation; follows the repo (`follow-repo`): its own edits are put back, settings are saved from the desktop |
| `plancia` | tower: Ryzen 9 7900X (+ its iGPU), GeForce RTX 4070 SUPER | `plancia` | office and design (documents, graphics, CAD): Italian keyboard, NVIDIA setup; can't push to GitHub |

- **Desktop.** ROCm doesn't list its GPU (gfx1031): tools need `HSA_OVERRIDE_GFX_VERSION=10.3.0`; ollama's drop-in sets it ([ai-tools](ai-tools.md)). VRR stays off,
  it makes this monitor flicker ([niri](niri.md)). Webcam: Elgato Facecam (`uvcvideo`). Keyboard: the Crosses split (ZMK, repo `crosses-zmk`), drawn on the
  desktop by `keymap-widget`; that repo has its own rule "work only inside this repo": read it, never commit there from here.
- **Plancia (user).** Never logged in to GitHub or Claude (`no-dev-logins`) and Secure Boot stays off (`no-secure-boot`): suggest neither. Codex stays, Vesktop
  isn't wanted. Its settings come back as the diff in its report and are committed on the desktop, usually as `<pkg>@plancia`. It was the first PC
  set up from zero (2026-12-08): where only the text login comes up, `~/.local/bin` isn't on the PATH, so run
  `$HOME/Projects/sysup/scripts/.local/bin/sysup`. Open: with LTS and a ready-made NVIDIA module it needs `linux-cachyos-lts-nvidia-open`.
- **Surface.** Its repo had no `linux-surface-lts` on 2026-12-05, so it runs mainline `linux-surface`. Upstreams: [history](history.md#upstreams-to-look-at-again).
- **P40S keyboard** (X.Tips, STM32F072): firmware repos live only on GitHub (`Viridjan/p40-qmk`, never compiled; `Viridjan/P40S-Keyboard`, archived, with ready-made Vial
  files for recovery). It stays on QMK (user, 2026-11-25); don't add the repos to `projects.toml`. The vendor sells on Xianyu; upstream: github.com/X-Tips/QMK-Keyboard.

## Graphical login

- **Graphical login (2026-12-08).** Plancia booted to a TTY. `_ensure_graphical_login` (end of
  `enable_services`): greetd → `display-manager.service` (`enable -f`, replaces another DM), `set-default
  graphical.target`, `setup_greeter` when `/etc/greetd/config.toml` has no `dms-greeter` command; warns
  when `wayland-sessions/niri.desktop` (or plasma with feature kde) is missing. `niri` itself is in
  `desktops/niri.toml`. `_greeter_default_niri`: the DMS greeter preselects its remembered session
  (`/var/cache/dms-greeter/.local/state/memory.json`, `lastSessionId` + `userSessions.<user>`), else the
  first listed; a missing or removed one is pointed at `niri.desktop`, a remembered existing one stays.
  Overrides `SYSUP_ETC`/`SYSUP_SESSIONS`/`SYSUP_GREETER_CACHE` (tests: `GraphicalLoginTests`).
- **greetd config ownership (2026-11-28).** DMS's greeter autologin toggle (`greeterAutoLogin`,
  shared settings.json) `mv`s a user-owned 0600 temp file over `/etc/greetd/config.toml`; greetd runs
  as root, so that is a user→root path. `_greetd_config_owner` (start of `_etc_files`,
  and before `_ensure_graphical_login` reads the file) restores root:root 0644; it checked only the owner until
  2026-12-13, so a root-owned 0600 file made a configured greeter look missing and `services` ran its setup again
  (`setup_greeter` exports `DMS_PRIVESC=sudo`: no sudo/run0 question). Only the toggle writes `[initial_session]`; the setting alone doesn't.
  `fingerprint-delete` action: `fprintd-delete` only; `fingerprint-reset`: delete then `fprintd-enroll` (terminal only). Rows of the Profile screen (2026-12-14), not of Accounts + keys; the first run still enrolls.

## Surface: vjsurface

- **`vjsurface`** (2026-11-01, Surface only: machine `vj_surface` or DMI "Surface"):
  separate script, run before or after sysup (waits out sysup's flock).
  Idempotent steps — pacman.conf/mirrorlists restored from `.bak` if they lost
  repos/servers; linux-surface + headers + iptsd installed; `GRUB_TOP_LEVEL`
  → linux-surface (CachyOS pins linux-cachyos) + `grub-mkconfig` only on
  change; iptsd running on the surface kernel; refolds stow-split packages
  (moves the real dir aside, restows, copies untracked files back; skips on a
  clash or a running Claude). Never aborts, always exits 0, prints a summary.
  Paths overridable (`VJS_*`) for `tests/test_vjsurface.py`.
