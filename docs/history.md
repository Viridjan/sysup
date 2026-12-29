# History and rejected ideas

Names the repo and its tools had, where ideas came from, and what was tried or turned down, so nobody proposes it again.

Related: [working-rules](working-rules.md), [design-2026-11](design-2026-11.md), [log](log.md).

## Names

Old names appear in commits and older text:

| Old | Now | Since |
|---|---|---|
| `vjupdate` (script), `vj` (its terminal interface) | `sysup`; no TUI, a small fzf menu | 2026-11-08 |
| `~/Projects/dots`, `Viridjan/dots` | `~/Projects/sysup`, `Viridjan/sysup` | 2026-12-13 |
| profiles `desktop`, `surface` | `vj_desktop`, `vj_surface` | 2026-12-08, 2026-12-14 |
| `.paru-S-common.list` and similar | `packages.toml` and the layers | 2026-10-21 |
| CachyOS `dms-shell`, `dgop` | `dux-shell`, `dux-gop` | 2026-10-31 |
| `dux-player` | Dux Music | 2026-12 |
| `packages.toml` (shared by every PC) | `system.toml` | 2026-12-23 |

Kept on purpose: the state folder `~/.local/state/dots`, the LightRAG set `dots`, `SYSUP_DOTS`/`DOTS_DIR`.

## Milestones

- 2026-05-18: the script begins as a translation of `update.sh` from
  [pasadoorian/Linux_Hacks](https://github.com/pasadoorian/Linux_Hacks). 2026-06-18: fresh install of the desktop.
- 2026-08-15: 18 fixes, shellcheck hook, statusline, history purged. 2026-08-25: include order understood, display flicker gone.
- 2026-09-15: one run at a time, recap with exit status, first tests. 2026-09-25: `~/.local/bin` no longer a link into the repo.
- 2026-10-21: TOML layers, dotfile sets, build history. 2026-11-08: `sysup`, no TUI ([plan](design-2026-11.md)).
- 2026-12-08: Plancia, first PC set up from zero. 2026-12-14: machine, app set and desktop become three choices.
- 2026-12-21: this wiki; Dux's own desktop widgets; kitty replaces Alacritty.

## Upstreams to look at again

- **Linux_Hacks**: reviewed up to its commit `3c5109a` (2026-07-07) on 2026-11-10; next time only newer commits. Taken: AUR maintainer
  audit, npm-style installs in the review pattern, `paccheck`, Secure Boot certificates, CPU vulnerabilities. Skipped:
  mhwd-kernel (Manjaro), yay hooks, TPM/Intel ME/BIOS reports, output styling.
- **Surface**: [linux-surface](https://github.com/linux-surface/linux-surface) (kernel patches, iptsd, Secure Boot key,
  wiki) and [linux-cachyos-surface](https://github.com/jonpetersathan/linux-cachyos-surface).
- **aconfmgr, decman, metapac, dotbot, Lavender-Night**: see [engine](engine.md). **awesome-niri**: see [desktop](desktop.md).

## Tried or proposed, and turned down

| What | Why |
|---|---|
| Login windows arranged by niri's config alone, without the `claude-obsidian-tabs` script | asked 2026-12-29 (user): no window rule joins a window to another's column or sets a column's position (rules read 2026-12-29, niri 26.04 here); only the workspace, the size and the focus can be set |
| Proton VPN | removed from every PC's lists 2026-12-28 (user) |
| VSCodium and its LaTeX Workshop extension | removed from every PC's lists 2026-12-28 (user), replaced by Zed |
| Aquilum (notes app, instead of Obsidian) | tried 2026-12-26 on the desktop, removed 2026-12-27 (user) |
| Moving to NixOS (same niri + DMS + KDE), asked 2026-12-22 | not now (open, user's call). Checked 2026-12-22: DMS and Dux shell/files/calendar/greeter have official flakes with a binary cache; the CachyOS kernel exists via chaotic-nyx (updated December 2026); in nixpkgs: alvr, whatsie, quiver-launcher, dux-search, mailcraft, pdfcraft, vectorcraft, wordcraft, mpg123, sdl2-compat; own flake: dux-edit, nirinit, designcraft; nothing: dux-music, rofi-ykman, figcraft (Flatpak or own recipe). Cost: sysup, its tests and the wiki rewritten in Nix; DMS/Plasma settings stay mutable outside Nix; the other AUR apps need checking one by one. Try on a VM or the Surface first |
| An application firewall with pop-ups | too many pop-ups (removed 2026-12-02) |
| Wi-Fi passwords synced through Bitwarden | dropped 2026-11-29, code removed 2026-12-14; never rebuild |
| Autologin, blank keyring password | prompts or plain-text, breaking keyring ([troubleshooting](troubleshooting.md#login-and-keyring)) |
| Local AI outside the desktop; DeepSeek; uncapped qwen | user decisions ([ai-tools](ai-tools.md#local-ai)) |
| A knowledge graph tracked in the repo (`graphify-out/`) | 314 commits stale and trusted first (deleted 2026-12-06); `/graphify` only on request, its output is ignored |
| Boot splash (Plymouth, three dots) | removed 2026-12-07; don't add `splash` back |
| Permanent sudo changes (`timestamp_type=global`), fingerprint handling in sysup | one password per run through a run-only grant instead ([engine](engine.md)) |
| Removal lists | the unlisted-apps picker replaced them (2026-12-13) |
| KDE without niri | dropped 2026-12-17 |
| Applying received reports automatically | the topic is public: a forged one would reach every PC |
| Self-hosted Matrix with bridges, gomuks, Ferdium | never finished, removed 2026-06-22; WhatSie is WhatsApp |
| Third-party pacman repos (Sublime Text) | their keys fight the keyring repair; an AUR package instead |
| `claude-auto-retry` in tmux | fish closed the session at start; `claude` starts directly |
| ZMK on the P40S keyboard | no Bluetooth chip, too little memory; it stays on QMK (2026-11-25) |
| niri tilemod, oniri, nirius, auto-select portal | automatic stacking and maximizing unwanted; shortcuts cut ([niri](niri.md)) |
| Stricter hardening (umask 027 and others) | breaks builds or tools ([audit](audit.md#security)) |
| qt5ct/qt6ct and Kvantum on niri | never installed, so `QT_QPA_PLATFORMTHEME=qt5ct` only made Qt apps fall back; removed 2026-12-22 (user). Kvantum stays for KDE |
| `stow --adopt` on every package | a drifted live file overwrote the repo copy, seen only as an unexplained `git diff`; the repo wins since 2026-12-08 ([stow](stow.md#rules)) |
| `--dry-run` | a static preview that missed `--actions` and upgrades; removed 2026-11-14, `--plan` shows the lists |
| A post-install checklist (`print_manual_steps`) | its steps became one-time actions (2026-11-01, [menu](menu.md#actions-and-one-time-steps)) |
| `SKIP_PHASES="mirrors keyrings"` | those are stamp names, not phases: it skipped nothing (fixed 2026-09-15) |
| The old niri `cfg/` files (animation, autostart, keybinds, layout, misc, rules) | never included, so niri never read them; deleted 2026-08-24, the missing binds and rules moved to `dms/binds.kdl` and `config.kdl`; their gaps, focus ring and springs not restored (user) |
| Noura (github.com/lobbystack/noura), notes and tasks with AI agents, and an `[appimage]` list for it | installed and removed the same day (2026-12-27, user) |
| T3 Code (`t3code-bin`), a window for Claude Code and Codex | listed and dropped the same day, never installed (2026-12-26, user) |
| caveman-code (`@juliusbrussee/caveman-code`), terminal coding assistant, with its `~/.cave` settings | retired by its author, 4 known vulnerabilities, and local Qwen4 through it gave no answer in 7 minutes; removed from every PC (2026-12-29, user) |
| Multi-Vault Navigator, Obsidian plugin that searches every vault from one | never installed (2026-12-29, user): it caches the notes of all vaults inside the open one, and `slides` is public and doesn't ignore that file |

## Purging history

Done on 2026-08-15 for VSCodium's caches: `.git` went from 104 to 19 MB, every SHA changed. Rare and destructive; only
when the user asks.

On 2026-12-21 (user) the whole history, the wiki's too, was replaced by one commit, so older commit ids on these pages no longer exist on GitHub.
Commits here use the GitHub noreply address (`git config user.email` in the repo). The other PCs' next `sysup --update` offers to force the pull: accept.
Never push from a clone that still has the old history.

**A force-push doesn't remove old commits from GitHub:** they stay readable by SHA (web, API, `git fetch <sha>`) until
GitHub Support clears its cached views and runs garbage collection. Ask at support.github.com → Repositories → "Clear
cached views with our Virtual Agent" (not the "Deletes" form: that deletes the repository); give the old commit URLs,
say they hold personal data and that there are no forks or pull requests, and name the wiki repository separately.
Check afterwards with `gh api repos/Viridjan/sysup/commits/<old sha>` (422 = gone) and a `git fetch` of an old wiki SHA.
2026-12-22: the repository's old commits are gone; the wiki's were still fetchable, asked again (open in [TODO](../TODO.md)).

1. `git bundle create <file> --all` as a backup, outside the repo.
2. `git rm -r --cached <paths>` and ignore entries, commit.
3. `git filter-repo --force --path <each> --invert-paths`. It asks about a "continuation" when it ran before
   (`printf 'Y\n' |` answers), and **removes the origin remote**: add it again and set the upstream.
4. Check the commit count and that real config files are there, then force-push.
5. Every other clone: `git fetch origin && git reset --hard origin/main`, after saving its uncommitted work.
