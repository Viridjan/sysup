# dots

GNU Stow dotfiles for CachyOS + niri, managed by one script, `sysup`.
Each PC has three choices:

- **Machine** (what its hardware needs): **vj_desktop** (tower, RX 6700 XT), **vj_surface** (Surface Pro 9), **plancia** (7900X + RTX 4070 SUPER).
- **App set** (what you want on it): **viridjan**, **viridjan_light**, **plancia**.
- **Desktop**: **niri**, **KDE Plasma** or both.

Gaming tools (Steam…) and the system basics are on every PC.

## Install

### Before you start

- CachyOS installed with the **niri** desktop picked in the installer (niri itself is not in the
  package lists).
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
- `sysup --status` lists the one-time actions still open (SSH key, fingerprint, Bitwarden…).
- If GitHub access needs manual setup, finish that step and resume setup or select **Repos**.
- To push this repo, switch it to SSH:
  `git -C ~/Projects/sysup remote set-url origin git@github.com:Viridjan/sysup.git`.
- First-run details, personal steps, optional extras: [docs/setup.md](docs/setup.md).

### Niri desktop widgets

The `vj_desktop` and `vj_surface` profiles start a clock, calendar and weather panel
in the top-right corner at login. On an existing installation, run
`sysup --actions stow-symlinks` after pulling, then log back in or run
`qs -n -p ~/.config/niri/widgets.qml` to start it immediately.

The panel follows Dux colors and sends the coordinates from Dux weather settings
to Open-Meteo every 15 minutes. The five-day outlook shortens on smaller screens.
To disable the panel at login, add `qs -n -p ~/.config/niri/widgets.qml` to the
local `[autostart]` remove list and redeploy the links.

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
sysup --update     # upgrade + install everything listed (--clean: also clean caches)
sysup --check      # audit: orphans, rebuilds, pacnew, security
sysup --status     # machine, apps, desktop, one-time actions, last check
sysup --help       # every option; sysup -ha lists the action IDs
```

## More

| Doc | Covers |
|---|---|
| [docs/setup.md](docs/setup.md) | first run, personal setup, calendar, Windows VM, Surface, KDE, failure reports |
| [docs/sysup.md](docs/sysup.md) | sysup command line, re-applying dotfiles, stow, package lists, contributing |
| [docs/desktop.md](docs/desktop.md) | niri workspaces, helpers, gaming |
| [docs/system.md](docs/system.md) | local AI (ollama), Btrfs snapshots, CachyOS optimisations |
| [docs/claude-code.md](docs/claude-code.md) | Claude Code setup |
| [docs/rag-tools.md](docs/rag-tools.md) | Milvus, LightRAG, Claude Context |
| [docs/app-shortcuts.md](docs/app-shortcuts.md) | built-in keyboard shortcuts of the apps in use |
