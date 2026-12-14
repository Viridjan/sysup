# Setup details

What the first run does, the one-time personal steps, optional extras, KDE and failure reports. Start from the [README](../README.md).

## What sysup sets up

`sysup` does everything:
- installs the package lists of the machine, app set and desktop(s) via paru / flatpak
- installs missing npm or Flatpak prerequisites when their tools/apps are selected,
  and configures Flathub before installing Flatpak apps
- deploys the chosen dotfile set via stow (it comes with the app set)
- installs Codex CLI with the official standalone installer (then run `codex login`)
- enables systemd services
- boots into the DMS login screen with niri preselected (greetd, `graphical.target`, the DMS
  shell enabled for the session); Hyprland and Sway are uninstalled when nothing needs them,
  so niri and Plasma are the only sessions (KDE alone boots into Plasma's login screen)
- replaces live config files that clash with the repo (old ones kept in
  `~/.local/state/dots/stow-replaced-<time>/`)
- clones every `projects.toml` repo with the app sets `viridjan` and `viridjan_light`, only `sysup` elsewhere
- sets up Claude Code plugins

## Personal setup (after the script)

The old printed checklist is now a set of one-time actions (`sysup --status`). Each
entry checks first and does nothing when already done; one that needs you
(a passphrase, a plugged-in device, a login) stays offered until it's done:

| Entry | Does |
|---|---|
| Set Git name and email | only if unset (default `Viridjan` / noreply address) |
| Create SSH key and add it to GitHub | `ssh-keygen` if missing, `gh ssh-key add` (after `gh auth login`) |
| Enroll fingerprint | `fprintd-enroll` if there is a reader and nothing enrolled |
| Delete fingerprint | deletes your enrolled fingerprints |
| Reset fingerprint | deletes your enrolled fingerprints, then enrolls again (terminal only) |
| Log in to Bitwarden | opens the app until it is logged in |
| Set YubiKey FIDO PIN | `ykman fido access change-pin` if the key has no PIN |
| Enroll linux-surface Secure Boot key | Surface only, only with Secure Boot on (password `surface` at the next boot) |

**Wifi passwords** travel between machines through a Bitwarden secure note
(`sysup wifi`), never through git. Once per machine: `bw login` (the
`bitwarden-cli` package). Then `sysup --actions wifi-export` on a machine that has
the networks, `sysup --actions wifi-import` on the others. Open, WPA-PSK and SAE
networks only (no 802.1x/WEP). Both need Bitwarden reachable: with a failed sync they stop and change nothing. Connecting by hand: `nmcli --ask device wifi connect
SSID`, which keeps the password off the command line and out of the journal.

DMS needs no separate init: Dotfiles copies any missing `dms/*.kdl` from the
repo and "Apply repository DMS settings" imports the overrides.

Optional, by hand:

```bash
# Windows VM — desktop only (web UI: http://localhost:8006, RDP: localhost:3389)
cd ~/Projects/sysup/windows && docker compose up -d
# Shared folder: ~/Shared on host → \\host.lan\Data inside Windows (map as network drive)
```

**Calendar: Dux Calendar.** Set as default in `mimeapps`; `dsearch` and `dcal`
user services are enabled by sysup. Per machine, by hand: sign in with
`dcal account add google`, then check `dcal account list`.

**Surface only — `vjsurface`.** Run it before or after `sysup`, as often as
you like. It restores `pacman.conf`/mirrorlists that lost repos to a pacnew
overwrite, installs `linux-surface` + headers + `iptsd`, makes GRUB boot
linux-surface (CachyOS pins `GRUB_TOP_LEVEL` to linux-cachyos), checks the
touchscreen daemon and relinks dotfile folders that stow split. Every step is
a no-op when done, a failure never stops the others, and it always ends with a
summary (log: `~/.local/state/dots/vjsurface.log`).

## KDE Plasma (experimental)

Plasma can run **next to** niri (you choose at the login screen) or **alone**. The first run asks; later:

```bash
sysup --desktop niri,kde && sysup --update     # both
sysup --desktop kde && sysup --update          # KDE alone
sysup --desktop niri && sysup --update         # back to niri
```

Same switch in the menu: **Profile > Desktop**. It installs `desktops/kde.toml` (`plasma-meta`) and the Windows 11 look from
[KDE-Windows-Modern](https://github.com/Jeysef/KDE-Windows-Modern), fixed to a reviewed commit.

**KDE alone** boots into Plasma's own login screen and leaves out niri, DankMaterialShell and their settings.
It is **not tested on a real PC yet**: try it where you can reach a text console (Ctrl+Alt+F3). If the login screen does not come
up, log in there and run `sysup --desktop niri && sysup --update`, then reboot. niri stays installed until you remove it from the unlisted apps,
so keep it until Plasma has worked after a reboot. Apps can't be scored or reported as unused there (DankMaterialShell records the use).

To apply the look, choose Plasma at the login screen and run `sysup --update` there: it asks once,
then replaces the Plasma panel. KDE's own tray, taskbar, lock and login screens stay.

- Plasma does not sync its theme to GTK apps: those settings are shared with niri through the repo.
- Login apps from `[autostart]` open in niri only; in Plasma choose them in System Settings > Autostart.
- Back to the standard look: `bash ~/.local/share/windows-modern/src/uninstall.sh all`.
- Leaving a desktop out uninstalls nothing by itself: the next `--update` lists its packages under unlisted apps.

If something breaks, please [open an issue](https://github.com/Viridjan/sysup/issues/new)
with the failing step (the failure report below has it).

## Failure reports

When a `sysup` run fails, it sends a short report (failed steps, warnings, last 200 log lines)
to the ntfy.sh topic in `packages.toml` `[report]`, with no account. Every audit (`sysup --check`,
the weekly check, the audit action) sends one too, failed or not, so its warnings reach you. An audit also
adds the repo changes that machine has and GitHub doesn't (edited dotfiles, new files), as a diff:
changes made on a machine that can't push still reach the repo that way. **Stow settings** (`sysup --actions stow-settings`) saves that PC's settings first, then sends the same diff. Same masking applies, and
the topic is public, so don't keep private notes in tracked config files. Reports are anonymous (home path, user
name and host name masked; add a name with `sysup --report-name NAME`), and values are masked when they look like a key or belong to a setting named like password, token, secret or API key; a password under another name is not recognised. The topic is public: anyone who reads this repo can
read the reports. Receive them on the desktop (`sysup-reports` user service: saves to
`~/.local/state/dots/reports/` and shows a notification), in the ntfy phone app, or at
https://ntfy.sh/app (subscribe to the topic). In `~/.config/sysup/config.toml`, `[report]`:

- `url = ""` turns reports off on that PC.
- `url = "https://ntfy.sh/<long random name>"`, the same on every PC, makes them readable only by who knows that name
  (on the receiving desktop also `systemctl --user restart sysup-reports`). Keep it out of this repo.
