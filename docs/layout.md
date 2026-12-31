# Repo layout

What every folder of the repo holds and where it is linked.

Related: [stow](stow.md), [config](config.md), [packages](packages.md).

## Tree

```
sysup/
  system.toml   ← every PC: base, snapshots, security, sysup tools, `[[repo]]`; [paru] install/keep/hold/pin/skip
  profiles/       ← one TOML per machine, hardware only: description, hostname match, suggested app set (`apps`), features, kernels/drivers/firmware
  apps/           ← app sets (complete lists, user preference): viridjan, viridjan_light, plancia; description, dotset, features, login apps, `[[repo]]` name/url cloned into ~/Projects by the repos action (first run includes it, after ssh-key)
  desktops/       ← niri.toml, kde.toml: packages, services and features of each desktop
  build-times.tsv ← unused since 2026-12-21 (times are per PC now, [packages](packages.md)); deleted once every PC has updated (TODO.md)
  dotsets/
    viridjan/     ← my dotfile set; every subdir is a stow package except profile-named dirs:
      kitty/          → ~/.config/kitty/  (the terminal since 2026-12-21, user: `cursor_trail` animates the cursor, blinking block; replaced Alacritty, now unlisted. `shell_integration no-cursor`: else a beam at the prompt)
      brave/          → /etc/brave/policies/managed/  (Brave managed policy; stow -t /)
      claude/         → ~/.claude/  (settings.json, keybindings.json, statusline.sh + segment scripts)
      dms/            → ~/.config/dms/  (Dux Shell)
      vj_desktop/     → ~/.config/niri/cfg/{display,input,surface-layout}.kdl (profile vj_desktop, renamed from desktop 2026-12-08; ln, not stow)
      fish/           → ~/.config/fish/  (fastfetch logo = vj-logo.txt, set in the fastfetch package, "Vj" in figlet Slant Relief, used as given minus each row's first and last character and with every `_` turned into a space (2026-11-29) — see fish_greeting in config.fish;
                        functions/claude.fish launches the Claude binary directly; the old tmux retry wrapper
                        used POSIX syntax that fish rejected, closing the session with [exited])
      fastfetch/      → ~/.config/fastfetch/  (an Updates box under Uptime / Age since 2026-12-18: repo/AUR/flatpak counts from ~/.cache/sysup-updates, written by `update-count` (scripts; sysup-updates.timer hourly + every --update); config.jsonc: boxed Hardware / Software / Uptime-Age layout (+ title, host, every disk; Software = OS, kernel, WM, pacman/AUR/flatpak counts, terminal + shell
                        from the process tree, local IP; no theme/icons/cursor/font/locale rows, user; pacman/AUR counts cached in
                        ~/.cache/fastfetch-pkgs until /var/lib/pacman/local changes: -Qqn/-Qqm took 0.5 s and split the greeting) + the vj-logo.txt logo; since 2026-12-18 Hardware + Software share one box and fish_greeting draws the Uptime / Age box under the logo (logo two rows down, level with the Hardware header), the box level with the Software header; no icons, a colon only after a name (separator " "), no closing lines under Software and Uptime / Age (it counts the hardware rows with a quick `fastfetch -s … --pipe`, writes logo + box to a temp file, `fastfetch --logo-type file --logo`))
      fonts/          → ~/.local/share/fonts/  (user fonts)
      gtk-3.0/ gtk-4.0/ micro/ paru/ → ~/.config/<same>/
      mimeapps/       → ~/.config/mimeapps.list  (set via `xdg-mime default`; then `kbuildsycoca6` or KDE apps keep the old handler;
                        `[mime]` `"vlc.desktop" = ["video/*"]` in the app sets → `_mime_defaults` (dotfiles deploy) adds every video type vlc.desktop declares)
      niri/           → ~/.config/niri/  (file-level links, see [stow](stow.md))
      vj_surface/     → same files, for machine vj_surface (renamed from surface 2026-12-14; compatibility link deleted 2026-12-19)
      plancia/        → same files, for profile plancia (Plancia-PC: 7900X + RTX 4070 SUPER; no output
                        block, empty xkb = system keymap, infra-only autostart; 2026-10-31)
      systemd-user/   → ~/.config/systemd/user/  (sysup-check.timer: weekly report-only --check)
      vesktop/        → ~/.config/vesktop/  (settings.json + settings/)
      caveman/        → ~/.config/caveman/  (caveman plugin defaultMode = ultra)
      nicotine/       → ~/.config/nicotine/  (nicotine+; notification popups off. `.gitattributes` clean filter
                        .githooks/nicotine-clean blanks `passw` + drops [statistics] on commit — the live file
                        keeps both; registered by deploy_dotfiles. A pull that changes it blanks the local password)
      spotifast/      → ~/.config/spotifast (2026-12-26, user). Git holds only
                        settings.json; `.githooks/app-json-clean` drops its private fields (search history, client id, device
                        names, token) on commit. The rest of the folder is live in the repo folder but ignored.
                        Never `git clean -x` here.
      voxtype/        → ~/.config/voxtype (2026-12-29, user; desktop only, STOW_APP)
      beets/          → ~/.config/beets/config.yaml only (2026-12-30, user): music folder `~/Music` and file naming; stowed --no-folding,
                        library.db stays out of the repo. `~/Music/Playlists/<name>/` is filled by hand with hard links.
      dmusic/, gridcraft/ → ~/.config/… the same way (2026-12-26, user): Dux Music without `devices.json`, GridCraft's `prefs.json`
                        without the user name. Left out: WordCraft, PdfCraft, VectorCraft, PhotoCraft (recent files with personal
                        paths in the settings file), MailCraft (accounts), Joplin (notes, key), SolidCraft and Dux Calendar (no settings file).
      torbrowser/     → Tor Browser profile user.js only (prefs.js churns; stowed --no-folding, and only once
                        ~/.local/share/torbrowser/tbb exists: a folded link would download Tor Browser into the repo).
                        Sets file-picker 0 (2026-12-12: the portal picker → Nautilus 51.2 SEGV'd on every Save)
  scripts/        → ~/.local/bin/ + ~/.local/lib/sysup/ (sysup.py, compact.py, gui_run.py, automount.sh)  (sysup, vjsurface, shortcuts (every configured shortcut: niri binds, fish, app key configs; `shortcuts REGEX` filters keys, `shortcuts --json` feeds shortcut-overlay: niri rows grouped by action type (`NIRI_GROUPS`), Craft apps by command-id prefix), shortcut-overlay (Mod+Alt+K: click-through top-right Quickshell panel `share/shortcut-overlay/shell.qml` with the focused app's docs/app-shortcuts.md section, niri binds otherwise; Mod+Alt+Down/Up page through it, Mod+Alt+Left/Right switch tabs (app / niri) over qs IPC (`shortcut-overlay down|up|left|right`); follows `niri msg event-stream` focus), pdf-overlay (click-through PDF on the overlay layer: Quickshell `share/pdf-overlay/shell.qml`, empty input mask, pages pre-rendered by pdftoppm; `pdf-overlay next|prev|goto N|opacity X|toggle|close` over qs IPC), start-windows, gamescope-media,
                    launcher-ws: Mod+Space (and `launcher-ws run [--app-id RE] CMD` shortcuts) record the workspace, `launcher-ws watch` moves the launched app back
                    unless a rule placed it; apps started by claude/codex go unfocused to the agent terminal's workspace; claude-obsidian-tabs: Claude and Obsidian
                    for three repos as two tab stacks ([apps](apps.md#obsidian)); stowed --no-folding,
                    always from the repo root — tooling, not part of a dotfile set)
                  + ~/.local/share/applications/  (.desktop launchers; NoDisplay copies hide duplicates: mpv)
                  + ~/.local/share/ollama/  (<name>.Modelfile, rebuilt by setup_ollama)
  windows/        ← NOT a stow package — Docker Compose for Windows 11 VM (dockur/windows, port 8006)
  rag/            ← NOT a stow package — Docker Compose for Milvus (`[docker] compose`, 127.0.0.1:19530)
  .claude/skills/sysup-reports/ ← repo skill: check the online reports, fix the causes in sysup (handled files: ~/.local/state/dots/reports/.reviewed)
  .githooks/      ← NOT a stow package — git hooks (pre-commit: secret scan + shellcheck; pre-push: tests); registered via core.hooksPath
  .github/        ← CI: unittest suite + shellcheck on push; `wiki.yml` rebuilds the GitHub wiki from README.md + docs/*.md (`build-wiki.py`, 2026-12-21): edit docs/, never the wiki
  tests/          ← NOT a stow package — sysup, sysup.py, backup, vjsurface unittest suites (mocked system commands)
  docs/            ← this wiki, the knowledge base ([index](index.md)); `TODO.md` at the root is published with it
```

Paths like `niri/.config/niri/…`, `vj_desktop/…`, `claude/…` in this wiki are
relative to `dotsets/viridjan/` (moved there 2026-10-21).

## TODO.md

Pending work: checklists for other PCs, package changes to come. `claude/.claude/open-todos.sh` lists its open `- [ ]` items, and the titles in `SUGGESTIONS.md` (notes left by sessions in other repos: apply, then delete the file, never commit it; 2026-12-24, user), when Claude starts,
grouped by `## ` section: put items for one PC under a heading for it.

## npm global prefix

Set to `~/.local` so global installs don't require sudo:

```bash
npm config set prefix ~/.local
```

Binaries land in `~/.local/bin/` (already in PATH). Required for the global npm tools installed by `sysup`.
`_ensure_npm_prefix` sets it before any npm install (2026-10-31: the Surface was
still on the `/usr` default, so `claude-auto-retry` failed EACCES behind hidden output).
npm 12 refuses packages from git or a remote archive (`EALLOWGIT`, `EALLOWREMOTE`): list a version published on npm.
Failed npm/uv installs now print their output tail and put the last line in the recap.
