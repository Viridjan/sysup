# sysup

GNU Stow dotfiles for CachyOS + niri, managed by one script, `sysup`.
Each PC is set up from three choices, made once with `sysup --first-run` and kept in `~/.config/sysup/config.toml`.

**1. Machine** (`profiles/`): the hardware, and what it needs to work (kernel, drivers, firmware, tuning).

| Machine | Processor | Graphics | What it is for |
|---|---|---|---|
| **vj_desktop** | Intel Core i5-13400F | AMD Radeon RX 6700 XT (12 GB) | A tower, the main PC: everything, including local AI, VR and a Windows VM, on a 3440x1440 165 Hz screen. It also receives the reports the other PCs send. |
| **vj_surface** | Intel Core i5-1235U (12th gen) | Intel Iris Xe | A Surface Pro 9, the portable one: a tablet with touch and pen, for the same work away from the desk, without the heavy tools. Runs the linux-surface kernel. |
| **plancia** | AMD Ryzen 9 7900X | NVIDIA GeForce RTX 4070 SUPER | A tower for office and design: documents, graphics, presentations and CAD. Italian keyboard, no developer logins (its changes come back through its reports). |

**2. App set** (`apps/`): the programs wanted on it, independent of the hardware.

- **viridjan** (vj_desktop): everything: office, graphics, LaTeX, development, local AI, VR, Windows VM.
- **viridjan_light** (vj_surface): the same without local AI, VR and the Windows VM.
- **plancia** (plancia): office, graphics, presentations and CAD; no LaTeX, no code editor.

**3. Desktop** (`desktops/`): **niri** (tiling, with the DMS bar and launcher), **KDE Plasma**, or both, chosen at the login screen.

Every PC also gets the system basics (`system.toml`). All three app sets include the gaming tools (Steam…).

Prefer a window to the terminal? Open **sysup** from the app launcher: update, check and clean up the PC with buttons. On the Surface and Plancia it opens at login.

## Install

### Before you start

- CachyOS installed (any desktop; sysup installs niri).
- Logged in as your user (not root), in a terminal, with sudo and an internet connection.

### One command (any shell: fish, zsh, bash)

```bash
curl -fsSL https://raw.githubusercontent.com/Viridjan/sysup/main/install.sh | bash
```

[`install.sh`](install.sh) clones this repo over HTTPS to `~/Projects/sysup` (or pulls it) and
runs the first run: `sysup` asks for the machine (Enter takes the one matching the hostname), the
app set and the desktop(s), then does sources, install (orphans
removed and the system upgraded before anything new is installed — every `sysup` upgrade does
this), links, DMS, services, and pending one-time actions. It attempts selected repository
clones after SSH setup. On a new machine, plain `sysup` starts setup. If setup is interrupted
or records a failure, choose **Setup** from the menu. The installer installs git/python itself
only if missing (with a full upgrade, never a partial one). Safe to re-run.

### When it's done

- Reboot, then log in at the greeter.
- `sysup --status` lists the one-time actions still open (SSH key, fingerprint…).
- If GitHub access needs manual setup, finish that step and resume setup or select **Repos**.
- To push this repo, switch it to SSH:
  `git -C ~/Projects/sysup remote set-url origin git@github.com:Viridjan/sysup.git`.
- First-run details, personal steps, optional extras: [docs/setup.md](docs/setup.md).

### Niri desktop widgets

Dux draws them (its desktop widgets, on every PC with niri), in the terminal's colours:

- **Weather**, top right: now, the next 7 hours, the next 3 days. It uses the city from Dux's weather settings, which
  each PC keeps for itself. sysup puts it in the corner on a monitor where it was never moved.
- **Keymap**, bottom right, `vj_desktop` only: the keyboard's three layers (qwerty, -1, +1) on one drawing: crosses-zmk's own
  picture (`wiki/img/main.svg`, as committed on its checked-out branch), shown by `keymap-widget` and updated when it changes.

Move, resize or turn them off in Dux's settings (Desktop Widgets).

### By hand (same result)

```bash
git clone https://github.com/Viridjan/sysup.git ~/Projects/sysup
bash ~/Projects/sysup/scripts/.local/bin/sysup --first-run   # asks the three choices, then sets up
```

KDE Plasma with a Windows 11 look can run next to niri (`sysup --desktop niri,kde`): see
[docs/setup.md](docs/setup.md#kde-plasma); problems →
[open an issue](https://github.com/Viridjan/sysup/issues/new). A failed run sends a masked
report online (no account; [details](docs/setup.md#failure-reports)).

## Daily use

```bash
sysup              # menu (in a terminal)
sysup --update     # upgrade + install everything listed (--clean: also clean up space)
sysup --check      # check packages, security, services, disks, config files; report only
sysup --status     # machine, apps, desktop, one-time actions, last check
sysup --help       # every option; sysup -ha lists the action IDs
```

## More

[docs/index.md](docs/index.md) lists every page: using the machines, and how sysup works inside. The same pages are the
[wiki](https://github.com/Viridjan/sysup/wiki).
