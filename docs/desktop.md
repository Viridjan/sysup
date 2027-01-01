# Desktop: niri and gaming

Workspaces, window placement, helpers and game launching.

## niri workspaces and helpers

| # | Workspace | Gets |
|---|---|---|
| 1 | main | Brave at login (last session's tabs); games open here without taking focus |
| 2 | terminal | `claude-obsidian-tabs` at login (Claude and Obsidian, [apps](apps.md#obsidian)); other terminals have no rule, ⌘⏎ still opens one where you are. Windows opened here and put in one column are tabs (`default-column-display`, 2026-12-29, user); a window moved here keeps the setting of the workspace it came from (niri 26.12, 2027-01-01) |
| 3 | media | Spotify or Spotifast, Dux Music, Steam, Quiver Launcher |
| 4 | social | MailCraft, WhatSie, Telegram, Vesktop |

Any workspace after these four is extra and has no name (2026-12-28, user).

Names and order are shared by every machine (`workspace` lines in `config.kdl`; their order is the
order on the monitor). `niri-ws-order` (run at login) moves them back into that order — run it by hand
after a config reload shuffled them. Which apps open at login: `[autostart] apps` in
the app set (`apps/<set>.toml`), the machine (`profiles/`), `desktops/niri.toml`, and local `~/.config/sysup/config.toml` `[autostart]`
`add`/`remove`; sysup writes them to `~/.config/niri/cfg/autostart.kdl` (`sysup --actions stow-symlinks`).
The sysup window opens at login in `viridjan_light` and `plancia` (2026-12-26, user), in niri and Plasma: their `ini` entries write
`~/.config/autostart/sysup-gui.desktop`. Dropping the entries leaves that file: delete it too.

New windows never take focus (a global `open-focused false` rule; click or
use a keybind to focus them), except kitty and Brave opened from ⌘Space or ⌘⏎, and password prompts (polkit, gcr, pinentry).
Telegram's media viewer opens floating, never fullscreen. Windows never stack vertically on their own: there are no consume/expel binds
except `Mod+.` (expel, to undo a drag-and-drop stack). Helpers from
[awesome-niri](https://github.com/niri-wm/awesome-niri), installed via
`system.toml` and started in `config.kdl`:

- **iio-niri** (Surface) — rotates the screen with the accelerometer.

Where new apps open (`launcher-ws`, started in `config.kdl`):

- **⌘Space launcher, ⌘⏎** — the app opens on the workspace where you pressed ⌘Space, even if you
  switched away while it loaded. Apps with their own workspace (above) still go there.
  A terminal or browser opened this way also takes focus; opened by scripts, it doesn't.
  So does a new Brave/terminal window you open from inside the app (Ctrl+N, Ctrl+Shift+N), except in the first minute
  after login (Brave restoring its windows looks the same; 2026-12-29, user: nothing takes focus at login);
  Picture-in-Picture and dialogs stay unfocused.
- **Started by Claude Code or Codex** — the app opens unfocused on the workspace of the agent's
  terminal, rules included. An app that is already running opens its new window where you are.

**Shortcut and PDF overlays** (top-right, above every window, clicks and keys pass through):

- **⌘⌥K** toggles `shortcut-overlay`: the shortcuts of the focused app from
  [app-shortcuts.md](app-shortcuts.md), with "edit"/"fixed" for whether the app lets you change
  each one; niri's own shortcuts when the app isn't listed. It follows focus;
  ⌘⌥↓ / ⌘⌥↑ scroll a long list a page at a time; ⌘⌥← / ⌘⌥→ switch between the app and niri tabs.
  One style for every row (2026-12-25, user): keys as `Ctrl+Alt+Shift+Key` (Cmd = the niri key; the Craft apps' Mod/Cmd is Ctrl), actions
  in sentence case, bold only for titles, doubtful ones marked "(unverified)". `shortcuts` does it (`tidy`), so the page may write them
  freely; it leaves out prose rows and guessed keys (`Ctrl+B?`).
- `pdf-overlay FILE.pdf [--opacity 0.85] [--size 1000] [--corner tr|tl|br|bl]`, then
  `pdf-overlay next | prev | goto N | opacity X | toggle | close`.
- `shortcuts [REGEX]` lists every configured shortcut (niri, fish, app key configs).

### Projector / second screen

niri can't mirror screens itself. **⌘P** (or the laptop's Display key, or "Mirror screen" in the
launcher) shows the built-in screen full screen on the other one, using `wl-mirror`; press it again
to stop. You keep working on the built-in screen.

It also starts by itself: plugging in a second screen (or logging in with one connected) mirrors
straight away, and unplugging it stops. ⌘P still turns it off while the screen stays connected.
The watcher is `mirror-screen --watch`, started at login from `desktops/niri.toml` `[autostart]`; to turn
it off on one machine, add it to `[autostart] remove` in `~/.config/sysup/config.toml`.

## Gaming

### Steam game launchers

Games stay out of the app launcher: this removes every Steam game `.desktop`
entry in `~/.local/share/applications/` (sysup's old `steam_app_*` ones, the ones
Steam creates on install, Discord's). Tracked launchers stay.
Start games from Steam; re-run after installing a game:

```bash
sysup --actions launchers
```

The same action keeps Big Picture off (no Big Picture at launch, Guide button doesn't
open it); it only edits Steam's config while Steam is closed.

### App launcher cleanup

Removes non-Steam `.desktop` launchers whose target no longer exists (uninstalled
app, deleted script). One line counts them with the removed Steam game launchers:

```bash
sysup --actions launchers   # same action as the Steam cleanup above
```

### Weekly health check

The `systemd-user` package installs `sysup-check.timer`: once a week it runs
`sysup --check` (report only, lowest priority) and shows a desktop
notification if anything failed. `sysup --status` shows the last result,
e.g. `check 2d ago: 1 failed (pacman-db)`. Run it now with
`systemctl --user start sysup-check.service`.
If another sysup is running (an `--update`), it waits up to 2 hours for it instead of skipping
the week. A malware scan that can't run (offline, definitions not updated) counts as one failed
check; the other checks still run and the results are saved.

### Security tools

- **ufw** — inbound firewall; openings in the app sets, `[ufw] allow`.
- **arch-audit** — part of `sysup --check`: warns when an installed package has a security
  fix waiting (run `sysup --update`); advisories without a fix are one info line.
- **ClamAV** — part of `sysup --check`, once a week: scans `~/Downloads`, `~/Shared` (Windows
  VM share) and `/mnt/data/Downloads`; warns on a hit (report in
  `~/.local/state/dots/clamscan.txt`). Signatures update daily; no always-on daemon.
- **Lynis** — `sysup --actions lynis` (menu: health): hardening index, warnings, suggestions
  (report only). `sysup --check` reminds you after 90 days without one.
- **Hardening** (from Lynis): the services action, every upgrade and `--update` write stricter
  kernel settings (`/etc/sysctl.d/99-dots-hardening.conf`), blocks unused network protocols
  (dccp, sctp, rds, tipc) and turns core dumps off. Delete those files to undo.
- **fail2ban** — bans an address after 5 failed logins in 10 minutes (1 hour, through ufw).
  Only SSH is watched, and no SSH server runs now, so it only matters if one is enabled.
  Config: `/etc/fail2ban/jail.d/dots.local` (written by sysup); `sudo fail2ban-client status`.

### Unlisted and unused apps

The audit (`sysup --check`, or action `audit`) reports, never removes:

- explicitly installed packages and flatpaks that are in no package list
  (`system.toml`, machine, app set, desktop, local config, ignored). Sort them with `sysup --pkg`, or uninstall or ignore them in the app review after the run.
  The run plan includes `known-packages.list`, so declined packages declared in
  any of those lists are not falsely reported as unlisted.
- apps with a launcher and no recorded use in 60 days

`sysup --update --prune` in a terminal (menu: "Remove unlisted", off by default) starts with this list when unlisted apps exist (Esc keeps
everything; the weekly timer and `--yes` never remove anything). On its own: `sysup --actions
prune-unlisted`. One list of every unlisted app, nothing marked: apps first, then system-looking packages (drivers,
bootloader, CachyOS settings, audio, firmware tools); kernels and other protected packages are
never offered. Marked ones are uninstalled (pacman packages only when nothing needs them, then
their unused dependencies); the rest stay as they are and show up again next time.

**System check** (menu, or `sysup --check`) runs every check first and shows only its progress. Then come the
plan (what an update would do here; left out of the online report), the details, the questions and, last, one **Report** section: first this PC's status (what `sysup --status` prints: machine, app set, desktop, dotfile set and features as a table, the dotset backups), then one table of the one-time actions and this run's steps in the order they ran (id, state and date, label), then the warnings (2026-12-23, user). **Features** are extra steps the machine, app set and desktop files switch on (for example `amd-gpu-tuning`, `lts-kernel`).

**App evaluator** (part of **System check** in the menu, or `sysup --check`) shows the 10 best and 10 worst
scoring apps: +1 per hour used, +1 per launch, -1 per day not opened. It removes nothing.
Launches count only the app launcher, not login apps or shortcuts; an app never opened counts its days from
its install or the start of tracking, the later one. It then says how many apps are left to review and how many are marked
to keep, and asks `[y/N/h]`: `y` lists the ones to review, `h` the hidden ones marked to keep, worst first:

- `r` = **to remove**: the app leaves this machine's install list (`remove` in `~/.config/sysup/config.toml`),
  and the next `sysup --update` offers to uninstall it. System packages cannot be marked to remove.
- `k` = **to keep**: the app is no longer scored or reported as unused. Apps kept on every machine are in
  `system.toml` and the app set, `[evaluator] keep`; take an app out there to have it scored again.

The check itself uninstalls nothing. Apps marked to remove that are still installed are named in the last section and
in the report's notification, with the PC's machine name.

The same key again clears the mark; marks are shown again at the next check. Both lists are at the top of every
online report from that machine, which is public. The scores themselves are never sent.

The audit also reports package config files you changed in `/etc` (only ones
new since the last audit), DMS started twice (service plus niri spawn), and
missing logins for installed tools (gh, SSH key, Claude, Codex,
Vesktop). `sysup --actions lostfiles` lists files no package owns
(takes about a minute).

Supply-chain checks (after the June 2026 "Atomic Arch" AUR attack):

- AUR packages whose maintainer changed since you built them, maintained by a
  known-malicious account, or gone from the AUR. A maintainer change also holds
  the pending update back; it clears once you upgrade by hand (`paru -S <pkg>`).
- AUR updates whose diff adds `npm`/`bun`/`pnpm`/`yarn` installs or `npx` are held
  for review like `curl | sh` lines.
- Package files vs. their sha256 sums (`paccheck`), every 60 days, needs sudo
  (report: `~/.local/state/dots/paccheck.txt`).
- Surface with Secure Boot on: firmware missing the 2023 Microsoft certificates.
- Firmware updates fwupd offers (BIOS, SSD, devices): each listed in the report; after a run in a
  terminal sysup asks before installing them. Plancia keeps Secure Boot off, so its Secure Boot
  key-list updates (dbx, KEK) are left out there.
- On NVIDIA machines every install/update applies CachyOS's driver setup (`chwd`) when it is
  missing, and niri's graphics-memory profile; it says when a reboot is needed.
- CPU vulnerabilities the kernel reports as unmitigated.

Usage comes from DMS (launcher history + per-window focus time in
`~/.local/state/dms/`). Focus tracking began 2026-10-24, so the
unused check prints its start date until 60 days of history exist. Terminal apps
are never flagged. Standalone: `python3 scripts/.local/lib/sysup/sysup.py unused PLANDIR [DAYS]`.

### Keyboard shortcut pass-through

`Mod+Escape` toggles keyboard shortcut inhibition — when active, all keys pass through to the focused app (useful in games where niri intercepts shortcuts like `Mod+F`). Press `Mod+Escape` again to restore normal keybinds.

### Gamescope launch options

Steam games (`steam_app_*`) open fullscreen on the `main` workspace without
taking focus, via window rules in `config.kdl` (MTG Arena opens windowed; ⌘⇧F toggles). Games run through gamescope
can't match those rules: gamescope sets no app-id and its title arrives after
the window opens. For those, use the `gamescope-media` wrapper in Steam →
right-click game → Properties → Launch Options:

```
gamescope-media %command%
```

It runs `gamescope -f --adaptive-sync --expose-wayland` at the focused
output's native size (3440×1440 desktop, 2880×1920 Surface; same line on both
machines), then moves gamescope's windows to `main` (workspace 1) without focus. It watches
for 120 s after launch; the window may flash on the current workspace first.
MTG Arena no longer uses it (2026-10-30): its launch options are
`niri msg action focus-workspace media; %command%`, so it opens as
`steam_app_2141910`. Every other Steam game (and Dota 2) opens fullscreen (niri rule, 2026-12-15);
MTG Arena stays windowed. Steam games get no focus ring or border: the ring showed as a strip along the top.

For other gamescope options (e.g. upscaling from 1080p), call gamescope directly:
```
gamescope -f -W 3440 -H 1440 -w 1920 -h 1080 -r 165 -- %command%
```
