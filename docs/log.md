# Log

One entry per change to this wiki, newest last: `## [DATE] ingest|query|lint | title`, then the pages touched.
`grep '^## \[' docs/log.md | tail -5` shows the latest.

## [2026-12-21] ingest | CLAUDE.md split into topic pages

Its text moved word for word into layout, config, packages, stow, audit, reports, menu, engine, niri, dms, kde,
machines, apps and ai-tools; CLAUDE.md keeps commands, rules and traps. Contradictions between the old human
pages and the moved text were not checked yet.

## [2026-12-21] lint | function names against the code

Every function named in the pages exists in the code or is described as removed; rag-tools still named the old
`setup_rag` action, now `_compose_up`.

## [2026-12-21] ingest | clock and date tiles removed from the desktop widgets

niri.

## [2026-12-21] ingest | Dux's desktop widgets replace the Quickshell panel

dms (new section: widgets, bar's monitor), niri, README. Weather copy in the repo, keymap's layers on one keyboard.

## [2026-12-21] ingest | build times leave the repo

packages, layout, menu, sysup. The old file stays, unused, until every PC has run the new sysup.

## [2026-12-21] lint | rag-tools as it is now

Dropped the `rag-stack` feature flag, the old script name and the to-do wording. Scan for unused scripts, functions,
broken links and stray branches: none.

## [2026-12-21] ingest | the wiki is the whole knowledge base

Claude's 80 notes (now two pointers), the rules in CLAUDE.md, TODO.md and the 2026-11 plan moved in. New: working-rules, scripting, troubleshooting, history,
design-2026-11, TODO. Extended: machines, apps, niri, dms, packages, audit, ai-tools, claude-code, layout. Left out: private data.

## [2026-12-21] lint | contradictions between the older pages and the code

Corrected: qwen's GPU layers (24, not 26), where ollama models are listed, Steam games open fullscreen, the unlisted-apps picker runs only with `--prune`,
the Surface's window width (80%), `SYSUP_SCRIPT`, where `mirror-screen --watch` starts, `dms/` files are tracked copies.

## [2026-12-21] ingest | history replaced by one commit

history, TODO.

## [2026-12-22] ingest | DMS plugins

`.dms-plugins.list` gains the plugins installed on the desktop but missing from it: systemMonitorPlus, claudeCodeUsage,
dankGithub, dankObsidian, niriDS, dankChat.

## [2026-12-22] lint | old notes

CLAUDE.md pointed to the design plan's old path. niri's story of the unused `cfg/` files moved to history as one row
(its current rules were already in desktop); the include-order note is one sentence.

## [2026-12-22] lint | duplicates and old notes

sysup.md now points to stow (re-applying and adding packages by hand, stow conflicts) and engine (the lock) instead of
repeating them. stow.md's command comments describe what each command does, without change history. The removed
`--adopt` default, `--dry-run`, post-install checklist and `SKIP_PHASES` mistake are rows in history; the firewall
and `system_update` notes left audit and packages.

## [2026-12-22] ingest | old firewall mentions removed (user)

Every mention is gone from code, tests and pages; its `/etc` folder left the `[obsolete] paths`.

## [2026-12-22] ingest | GitHub's cached commits, DMS plugins

history: how to get GitHub to drop old commits after a force-push, and where that stands. dms: a Plugins section.

## [2026-12-22] ingest | app settings follow the app lists (user)

stow: `STOW_APP` leaves an app's settings package out where its app isn't listed (Plancia: no vesktop, VSCodium).
qt5ct/qt6ct packages, niri's `QT_QPA_PLATFORMTHEME` and Kvantum on niri removed (history, layout, sysup).

## [2026-12-22] ingest | DMS settings package renamed to dms (user)

Dux reads `~/.config/dms`; the package is `dms` now and `_move_dms_config` moves each PC once (plugin clones and their
links included). dms, layout, sysup, niri, desktop, audit, system, packages, index; stow lists the always-stowed packages.

## [2026-12-22] ingest | app settings: every install route; systemd-user always (user)

stow: `STOW_APP` covers every app package (dms, caveman, fish, paru added) and counts npm, uv, Claude plugins and
VSCodium extensions as installed; `STOW_ALWAYS` keeps `systemd-user` past `[select] dotfiles`.

## [2026-12-22] ingest | Arch wiki maintenance items (user)

engine: Arch news before upgrading, services and apps running replaced libraries, journal errors, `~/.cache` size with
the safe caches offered. Checked against the Arch wiki page, a cleanup script and a gist: nothing else was missing.

## [2026-12-22] ingest | "Cleanup space" (user)

The menu row "Clean caches" is "Cleanup space" and also runs `docker image prune -f` (dangling images only): packages,
sysup, stow, README.

## [2026-12-22] ingest | leaving big-tech platforms (user)

working-rules: prefer services not owned or hosted by Microsoft, Google, Apple or Amazon; GitHub to be left.

## [2026-12-22] ingest | replaced libraries as a table (user)

engine: the replaced-library report is a table; niri, dms and Plasma units say "log out and in" instead of a restart.

## [2026-12-22] ingest | MIT licence; hosts ruled out (user)

LICENSE (MIT). working-rules: Codeberg and sourcehut forbid mostly AI-written projects, GitLab.com runs on Google Cloud.

## [2026-12-22] ingest | TODO format (user)

TODO.md grouped by machine and topic with sub-rows; the format is a rule in the global `claude/.claude/CLAUDE.md`, so it
holds for every project.

## [2026-12-22] ingest | /sync updates the wiki (user)

The `sync` skill gained a step: update the project's wiki, if it has one, before saving memories and committing.

## [2026-12-22] ingest | replaced-library warning explains itself (user)

engine: the warning after the table counts what to restart, since the recap shows it without the table.

## [2026-12-22] ingest | warnings that explain themselves (user)

menu: the recap's summary line is in words; the most frequent warnings from the three PCs' reports (upgrade failures,
project builds, stow conflicts, sudo, Claude plugins, firewall, failed units, greeter) say what they mean and what to do.

## [2026-12-22] ingest | removed Arch repositories check (user)

engine: `check_old_repos` in `--check`; paru local-repo cleanup ruled out (no `LocalRepo`).

## [2026-12-22] query | NixOS move (user)

history: what exists for NixOS (Dux flakes, chaotic-nyx CachyOS kernel, *craft Flatpaks) and what it would cost.

## [2026-12-22] query | dankChat, NixOS packages (user)

dms: how dankChat works (setup script, wacli, Telethon, user units, data path). history: which AUR apps have NixOS packages.

## [2026-12-22] ingest | the three PCs explained (user)

README: each machine with processor, graphics and purpose; each app set and desktop explained. machines: CPUs added.

## [2026-12-22] ingest | Surface processor (user)

README, machines: the Surface has an i5-1235U.

## [2026-12-22] ingest | unlisted-package question explained (user)

menu: the unlisted-package fix lists its choices one per line with what each does.

## [2026-12-22] ingest | unlisted apps back to one list (user)

menu: the unlisted-app fix is the uninstall picker plus one keep question; logs drop the question countdown.

## [2026-12-22] ingest | menu summary grouped by step (user)

menu: warnings after a multi-step menu run are grouped by the step that raised them.

## [2026-12-22] ingest | app review opens by itself (user)

audit: no y/N/h question; the kept apps are hidden and `h` toggles them in the list. Logs drop the full countdown.

## [2026-12-22] ingest | package file check and logins (user)

audit: paccheck findings parsed in today's format, TeX Live hook files skipped, reinstall offered. engine: missing logins
are notes.

## [2026-12-22] ingest | the Surface follows the repo (user)

config, machines: feature `follow-repo` on vj_surface; its repo is reset to GitHub at each run (edits backed up), no saving
or pushing from it.

## [2026-12-22] ingest | one list for keep or uninstall (user)

audit, menu: unlisted apps join the app review; r uninstalls (a check defers it to the next update), k keeps and stops
asking; Remove unlisted uninstalls already-marked apps without offering them again.

## [2026-12-22] ingest | 15 s countdowns, also on the app review list (user)

sysup, audit, menu: `_ASK_SECS` 30 → 15; the app review closes after 15 s without a key (`_review_timer`).

## [2026-12-22] ingest | the closing section is "Report", no totals line (user)

menu, working-rules, desktop, sysup: `_recap_table` titled "Report"; the "N failed · N skipped · N warnings" line is gone.

## [2026-12-22] ingest | status and one-time steps to do close the Report (user)

menu, desktop: the check's status table moved into the end of the Report (a menu run prints it after every step);
the Report names the one-time steps never run.

## [2026-12-22] ingest | middle-click paste off in GTK and VSCodium too (user)

niri: where middle-click paste is turned off (niri, KWin, kitty, GTK settings.ini, VSCodium).

## [2026-12-22] ingest | kitty links focus the browser (user)

apps: kitty's `open_url_with open-url` focuses the default browser after opening a link; Brave is Wayland, no middle-click paste.

## [2026-12-22] ingest | UE4SS mods under Proton

apps: how a UE4SS Lua mod runs in a Proton game (works with UE4SS v4.0.0, proton-cachyos).

## [2026-12-22] ingest | weather widget shows 5 days (user)

dms: `dw_weather` `forecastDays` 3 → 5.

## [2026-12-22] ingest | weather widget taller (user)

dms: weather widget 440 px tall (was 320, then 380); sysup grows the old default sizes, keeps one moved by hand.

## [2026-12-22] ingest | weather widget: one size for small text (user)

dms: terminalWeather's small text is all 13 px.

## [2026-12-23] ingest | warnings and errors: one short sentence (user)

menu, engine, working-rules: every warning, error and upgrade hint is one sentence (what happened; what it means),
modelled on the replaced-libraries warning; instructions and commands dropped from about 35 messages.

## [2026-12-23] ingest | Queen's Domain mod removed (user)

apps: QDCompass and UE4SS are gone from the game; how to remove a UE4SS mod by hand.

## [2026-12-23] ingest | personal data out of the repo (user)

reports, setup, working-rules: no shared report address in `packages.toml`; each PC sets the same private one.
scripting: VSCodium network cache, `machineid` and other PCs' GTK bookmarks are ignored; a pull now saves and drops a
local edit of a file GitHub deleted. The three files are deleted the same day (user: the other PCs are fixed by hand).

## [2026-12-23] ingest | Queen's Domain mods

apps: which UE4SS mods are in the game now; `.pak` mods need the `_P.pak` ending to override the game's files.

## [2026-12-23] ingest | Report: most important first (user)

menu, desktop, sysup: the Report opens with this PC's status (a table of machine, apps, desktop, dotfiles and features,
then the dotset backups, then the one-time actions), then the steps in the order they ran and their warnings. The
"Status / End of status" lines are hidden on screen; features are explained as extra steps the files switch on.
Same day (user): those two lines are gone, and the one-time actions and the run's steps are one table in the one-time
actions' columns, in the order they ran.

## [2026-12-23] ingest | plain text after the marks (user)

menu: warnings, errors, notes, steps and questions print their text plain after the coloured mark (sysup, vjsurface); only
the `▶` banners are bold. The Report's table heading is "actions (sysup --actions ID):", plain like the others.

## [2026-12-23] ingest | no personal info in committed dotfiles (user)

working-rules: read each dotfile for personal data before committing it. A scan found only the Soulseek login in
the nicotine config (password never committed); the user keeps it.

## [2026-12-23] ingest | lightrag-index waits up to 6 h

rag-tools: the nightly index of 40 edited docs ran out of its 2 h wait (local model, 2-6 min a chunk) and the
unit failed; `--check` warned. The wait is now 6 h. Docs that failed when Ollama dropped a connection are retried on the next run.

## [2026-12-23] ingest | Dux Music opens on media (user)

niri: window rule sends `io.github.conava.DuxMusic` to workspace 2 (media), unfocused, like Spotify.

## [2026-12-23] ingest | three more Queen's Domain mods (user)

apps: Seekers Compass, Respawn Timer and Secret Passage Glow (UE4SS Lua, `enabled.txt`) added to Queen's Domain.

## [2026-12-23] ingest | restart question as a table, countdown on one row (user)

engine, menu: the restart fix lists its services in a table; a question's countdown no longer wraps and scrolls.

## [2026-12-23] ingest | action labels in lowercase (user)

menu: the labels of all actions start lowercase; names keep their capitals.

## [2026-12-23] ingest | --pkg brought up to date, `a` marks only steps (user)

audit, sysup, menu: `--pkg` has a `desktop` target, checks names before listing them, puts them under "Newly added",
warns about this PC's remove list and refuses repo lists on a follow-repo PC. `a` in the pickers skips the headers.

## [2026-12-23] ingest | --help rewritten to match the script (user)

engine, stow, menu: `--help` says what update, check and the modifiers do today; a test keeps it and the fish completion complete.

## [2026-12-23] lint | session sync

apps: where Proton games keep their saves. setup, desktop, README: report address, unlisted apps and `--check` as they are
now. `--help`: `--status` does show the last check. working-rules: no long pastes for another PC (user).

## [2026-12-23] ingest | hardware or wish, tests before a push, obsidian (user)

config: the test that decides between `profiles/` and `apps/`, repeated at the top of every list file; `nvme-cli` moved from the
Surface to every PC; `obsidian` added to viridjan and viridjan_light. scripting, layout: the pre-push hook.

## [2026-12-23] ingest | ollama-rocm stays in the app set (user)

config: `profiles/` is what the machine needs to run; an app's hardware variant stays with the app.

## [2026-12-23] ingest | gaming moves into the app sets (user)

config: the gaming packages left `packages.toml` for all three app sets; no PC's list changed. `nvme-cli` stays shared (user).

## [2026-12-23] ingest | packages.toml is now system.toml (user)

all pages: the list every PC gets is the base system, not "the packages"; older entries here keep the old name.

## [2026-12-23] ingest | desktops come before the machine (user)

config: the lists add up as system, desktops, machine, app set; the more specific one wins a clash.

## [2026-12-23] lint | session sync

README, layout, sysup, desktop: gaming is in the app sets, the lists' order, firewall openings are in the app sets, the pre-push hook.

## [2026-12-24] lint | wrapped lines read as bullets

config, menu: three wrapped lines started with `+`, which showed as sub-bullets.

## [2026-12-24] ingest | no minimize and maximize buttons in niri (user)

niri: `button-layout` is set to `:close` at login.

## [2026-12-24] ingest | eight apps leave the AUR (user)

packages: seven move to the CachyOS repo, WhatSie to Flathub. apps: where WhatSie keeps its data now.

## [2026-12-24] ingest | app sources check (user)

audit, menu, sysup: `--app-sources`, an option of System check, off by default.

## [2026-12-24] lint | session sync

apps: Obsidian (this wiki as a vault, its settings, the wrapped-line trap).

## [2026-12-24] ingest | menu rows are independent (user)

menu, sysup: ticking a row never changes another; options run alone too. Shorter descriptions; finished one-time steps start unmarked. New action IDs `app-sources` and `cleanup`.

## [2026-12-24] ingest | App sources can move apps (user)

audit: the question at the end of the run, what a move does, the Report rows.

## [2026-12-24] ingest | fewer one-time steps, Profile dividers (user)

menu, setup, README: Bitwarden login and YubiKey PIN are gone; the Profile screen has three groups.

## [2026-12-24] ingest | menu descriptions are plain text (user)

menu: no bullets; a new line only for an unrelated sentence.

## [2026-12-24] ingest | repo list columns (user)

menu: status, name and description of each repo.

## [2026-12-24] ingest | no guessed repo descriptions (user)

menu: a repo without a description on GitHub shows none.

## [2026-12-24] ingest | repositories live in the app sets (user)

config, layout, menu, packages, setup, sysup: `projects.toml` and `all-repos` are gone; `[[repo]]` is in `system.toml` (sysup) and the app sets. `webapp_detective` and `Plancia_menu` left the lists, `economy_of_fun` and `bethe-knight` joined.

## [2026-12-24] ingest | App sources opens a version table (user)

audit: one row per app, one column per version, no question before it.

## [2026-12-24] ingest | App sources asks for the password once (user)

engine: `_sudo_ask` + the run's grant, only when an app moves.

## [2026-12-24] ingest | review of the script (user)

audit, engine, TODO: chosen moves are always done and install together; restart table in the Report; one helper each for errors (`_err`), questions (`_q`) and the terminal width (`_term_w`); questions start with a capital, `q: back` everywhere.

## [2026-12-24] ingest | lists are tables (user)

working-rules: every list of several items on screen is a table.

## [2026-12-24] ingest | logins are never copied (user)

apps, TODO: WhatSie is linked again by hand.

## [2026-12-24] ingest | 30 s countdowns (user)

sysup, audit, menu: `_ASK_SECS` 15 → 30, for the questions, the app review and the App sources table.

## [2026-12-24] ingest | restart list: one table per action (user)

engine: the Report groups the programs by what to do, with counts, in columns.

## [2026-12-24] ingest | SUGGESTIONS.md applied (user)

niri, machines, ai-tools, layout, TODO: the keymap widget shows crosses-zmk's committed picture; Obsidian plugin in both viridjan app sets, `osb`; the session-start hook lists suggestions too.

## [2026-12-24] ingest | stow skips Python caches

stow: `scripts/.stow-local-ignore`.

## [2026-12-24] ingest | the Obsidian vault is shared with the Surface (user)

packages, ai-tools, TODO: `llm-wiki` in both viridjan app sets; a missing repo or a plain folder is a warning.

## [2026-12-24] ingest | service restarts: asked, with a table, then only failures (user)

engine: the ones in use (docker, network, sound, keyring) are not offered, they wait for a log out or reboot.

engine: units restarted because their packages changed are silent too, unless one fails.

## [2026-12-24] ingest | repo menu marks (user)

menu: only this PC's repos that are not cloned yet start marked.

## [2026-12-24] ingest | one picker for all lists (user)

menu, sysup: categories mark all their rows in Repos and Remove unlisted too.

## [2026-12-24] ingest | WhatSie zoom

apps: no way to turn zooming off in WhatSie; Ctrl+0 resets it.

## [2026-12-24] ingest | desktop widgets: equal gaps (user)

dms: 4 px from the bar too (offset 44).

## [2026-12-24] ingest | nirinit removed (user)

niri, desktop, layout: windows left open at logout no longer reopen; only the autostart apps do. Alternatives checked, none wanted.

## [2026-12-24] ingest | rofi-ykman-git removed (user)

packages: poorly maintained packages checked; this one dropped from the three app sets.

## [2026-12-25] ingest | Obsidian: bigger interface text (user)

apps: the `bigger-ui` snippet.

## [2026-12-25] ingest | Obsidian opens at 50 % width (user)

apps: the niri width rule.

## [2026-12-25] ingest | shortcut overlay on Mod+K (user)

desktop, layout: was Mod+Alt+K; the scroll and tab keys stay on Mod+Alt+arrows.

## [2026-12-25] ingest | Obsidian shortcuts (user)

app-shortcuts: new section, shown by the overlay when Obsidian has the focus.

## [2026-12-25] ingest | one style in the shortcut overlay (user)

desktop, app-shortcuts: how rows are shown; irregular rows split into one key each.

## [2026-12-25] ingest | shortcut overlay back on Mod+Alt+K (user)

desktop, layout, TODO: Mod+K lasted a few hours.

## [2026-12-25] ingest | second_brain renamed supersystem (user)

claude-code, ai-tools, app sets, TODO: new repo name and address; the Surface's old clone is a TODO row.

## [2026-12-25] ingest | tests keep off /etc/pacman.conf

scripting, TODO: the linux-surface repo test used the PC's own pacman.conf; the Surface's finished rows removed.

## [2026-12-25] ingest | hardware specs in the reports (user)

reports: `_hw_specs` adds one line to every report's header.

## [2026-12-25] ingest | shared report address back in the repo (user)

reports, setup, TODO: `system.toml` `[report] ntfy` is set again; no PC needs its own address.

## [2026-12-25] ingest | Remote Control by itself in three projects (user)

claude-code: the fish `claude` function adds the flag in supersystem, sysup and llm-wiki.

## [2026-12-25] ingest | Remote Control state in the statusline (user)

ai-tools, claude-code: `[RC: on]`/`[RC: off]` next to the directory, in every project.

## [2026-12-26] ingest | Claude settings cleanup, Moli (user)

ai-tools: auto mode by default, understand-anything and pixel-art-studio off, `moli-bin` in every app set.

## [2026-12-26] ingest | HTML files open in Brave (user)

packages, config: `[mime]` names `text/html` for Brave; an exact type beats another app's wildcard.

## [2026-12-26] ingest | glances dropped (user)

packages: off every app set.

## [2026-12-26] ingest | dux-gop dropped (user)

packages, niri, desktop: package and window rule gone; the Task Manager (`Mod+M`) is built into the Dux shell.

## [2026-12-26] ingest | tmux dropped (user)

packages: off every app set.

## [2026-12-26] ingest | duf and profile-sync-daemon dropped (user)

packages: duf off every app set, profile-sync-daemon and its `psd` unit off `system.toml`.

## [2026-12-26] ingest | Folders of uninstalled apps in "Cleanup space" (user)

packages, sysup, stow: `_ask_leftovers` asks about each folder; how it knows what was removed.

## [2026-12-26] ingest | /sync asks llm-wiki to update (user)

The `sync` skill ends by adding "Update the info about <repo>" to `~/Projects/llm-wiki/SUGGESTIONS.md`, one open entry per repo.

## [2026-12-26] ingest | Spotify off viridjan and viridjan_light (user)

packages, niri, desktop: Spotifast replaces it on the desktop; window rules and media keys cover both apps.

## [2026-12-26] ingest | Spotifast (user)

apps: new section: where it is listed, pairing Soloist, the approval behind "Made for you".

## [2026-12-26] ingest | Glass look for Dux (user)

dms, niri: background blur on, 80% opacity; how other apps would get it.

## [2026-12-26] ingest | Glass look dropped (user)

dms, niri: blur off again, opacity back to 100%.

## [2026-12-26] ingest | sysup in a window (user)

engine (how it works), sysup, working-rules, layout, README: `sysup-gui`, "sysup" in the launcher.

## [2026-12-26] ingest | Locked account named before the password (user)

troubleshooting, engine: `_check_lockout`; why the right password is sometimes refused.

## [2026-12-26] ingest | Dux Edit at half the screen width (user)

packages: the niri rule it shares with Brave and Obsidian.

## [2026-12-26] ingest | Text files open in Zed (user)

packages: Zed before Dux Edit in the shared `mimeapps.list`.

## [2026-12-26] ingest | One log row per database and download (user)

engine: pacman's row moves in the logs and in the window's Details.

## [2026-12-26] ingest | The window has the whole menu (user)

engine, sysup: check boxes, Profile, Setup and Repos pages, green Run; `--menu-rows`, `--menu-run`, `--report-url`.

## [2026-12-26] ingest | Dux 2.2 release notes checked (user)

dms, packages: overlays run on `dms qs`, `quickshell` off the niri list, dms.service restarts with `dux-qt-runtime`, `dms plugins restore`.

## [2026-12-26] ingest | Dux plugins reviewed (user)

dms: five plugins dropped, dankTranslate gets `translate-shell`, dankChat's setup and why it has no bar icon.

## [2026-12-26] ingest | Spotifast and Aquilum settings stowed (user)

layout, working-rules: two new packages, only `settings.json` in git, filtered by `.githooks/app-json-clean`.

## [2026-12-26] ingest | Suggestions applied: Whisper, understand-anything, app settings (user)

ai-tools: Whisper on the desktop, understand-anything off the list. layout: dmusic and gridcraft packages, and which apps stay out.

## [2026-12-26] ingest | Status line label (user)

ai-tools, claude-code: `[RC: …]` is now `[remote: …]`.

## [2026-12-26] ingest | Humanizer skill (user)

ai-tools: Claude plugin on the desktop and Surface lists, used by llm-wiki and slides.

## [2026-12-26] ingest | Security audit skill (user)

ai-tools: `[claude] skills`, Cloudflare's security-audit on the desktop and Surface lists.

## [2026-12-26] ingest | Spec Kit (user)

ai-tools: `specify-cli` on the desktop and Surface lists.

## [2026-12-26] ingest | Sherlock (user)

apps: `sherlock-project` on the desktop and Surface lists.

## [2026-12-26] ingest | The sysup window at login (user)

desktop: an XDG autostart entry for the Surface and Plancia app sets.

## [2026-12-26] lint | Claude's instruction files (user)

No page changed. CLAUDE.md, the sync, sysup-reports and graphify skills and caveman-code's `ollama.ts`: stale names and facts, `git add -A`
in `/sync`, capital-letter orders in graphify.

## [2026-12-26] ingest | /sync

setup, README: the sysup window at login.

## [2026-12-26] ingest | T3 Code on trial (user)

ai-tools: `t3code-bin` on the desktop's list.

## [2026-12-26] ingest | T3 Code dropped (user)

ai-tools, history: off the desktop's list before it was installed.

## [2026-12-26] ingest | Impeccable and Hallmark (user)

ai-tools: two web design plugins on the desktop and the Surface; what Impeccable's hooks run.

## [2026-12-26] ingest | Sherlock dropped (user)

apps, index: off the desktop and Surface lists, uninstalled on the desktop.

## [2026-12-26] ingest | Strata (user)

ai-tools: `strata-terminal-bin` on the desktop's list.

## [2026-12-26] ingest | Black Jacket needs GE-Proton

apps: black screen with proton-cachyos, works with GE-Proton.

## [2026-12-26] ingest | Mirror with mismatched databases

packages: a repo database with an invalid signature drops that mirror and retries.

## [2026-12-27] ingest | Aquilum removed, unused MCP servers kept (user)

layout, history: Aquilum and its settings package are gone. ai-tools: why the unused MCP servers stay, room for the skill list.

## [2026-12-27] ingest | Kitty tabs named after the repo (user)

claude-code: the `claude` function sets the tab title in a git repo.

## [2026-12-27] ingest | Noura (user)

apps: installed by hand on the desktop as an AppImage, and why.

## [2026-12-27] ingest | sysup no longer reloads niri on every run

niri: only what differs is written. dms: the three files DMS regenerates are imported only when missing.

## [2026-12-27] ingest | Noura: softer contrast (user)

apps: a niri rule makes its window 90 % opaque and sets its width.

## [2026-12-27] ingest | qwen4 replaces qwen3.5; Noura in the app set (user)

ai-tools, system, claude-code, rag-tools: the model, its cap and speed. packages, config, apps: `[appimage]`.

## [2026-12-27] ingest | Mod+Comma and Mod+Period; numbered tasks (user)

niri: a shortcut that pulls a window into the column; the two keys swapped and swapped back the same day. TODO.md: numbers and an index.

## [2026-12-27] ingest | Obsidian's sizes as in the slides vault (user)

apps: window width and side panels.

## [2026-12-27] ingest | Noura removed (user)

apps, packages, config: its parts gone. history: the row.

## [2026-12-27] ingest | hub (user)

apps: the command, and the vault list as it is now. layout: its line.

## [2026-12-27] ingest | Obsidian's default look (user)

apps: larger text and wider panel gone from every vault.

## [2026-12-27] ingest | One row per quiet check (user)

menu: `step` and `step_ok`.

## [2026-12-28] ingest | workspaces reordered: main, terminal, media, social (user)

desktop, niri. `extra` is now `terminal`; workspaces after the fourth have no name.

## [2026-12-28] ingest | hub on the terminal workspace, in the launcher and at login (user)

apps, desktop, niri.

## [2026-12-28] ingest | hub renamed to aihub (user)

apps, desktop, niri, layout.

## [2026-12-28] ingest | Shorter terminal output, full log (user)

menu, layout: `compact.py`, `_compact`, `_count`, `_ask_ok`.

## [2026-12-28] ingest | Report texts, ⌘↓ and ⌘↑ wrap around (user)

menu: the actions table says what each step is about. niri: the keybind.

## [2026-12-28] ingest | aihub takes open terminals into the stack, ignores background Claude (user)

apps.

## [2026-12-28] ingest | Record of what was installed and removed on request (user)

installed (new), index.

## [2026-12-28] ingest | The record of installs is a CSV (user)

installed.csv (was installed.md), index.

## [2026-12-28] ingest | The short terminal output no longer drifts right

menu: `compact.py` and the raw terminal.

## [2026-12-28] ingest | Every step says it finished (user)

menu: `_step_done`.

## [2026-12-28] ingest | VSCodium removed (user)

packages, layout, niri, apps, sysup, app-shortcuts, history, installed: VSCodium, its extension and its settings package are gone. Zed takes its place on the desktop and the Surface.

## [2026-12-28] ingest | Spotifast instead of Spotify in both app sets (user)

apps, packages, working-rules: Spotifast moved from the desktop's own list to `viridjan` and `viridjan_light`.

## [2026-12-28] ingest | The menu checks GitHub once (user)

menu: `_menu_run`, `--menu-run`.

## [2026-12-28] ingest | Linking dotfiles is one row (user)

menu: `deploy_dotfiles` uses `step`.

## [2026-12-28] ingest | Skipped steps say so in their place (user)

menu: `_skip`.

## [2026-12-28] ingest | Proton VPN removed (user)

history, app-shortcuts: Proton VPN is off every list.

## [2026-12-28] ingest | An upgrade with nothing to do is one row (user)

menu: the open row in `compact.py`, `_upgrade_system`.

## [2026-12-28] ingest | The "already …" rows are white (user)

menu: `_ok_flush`.

## [2026-12-28] ingest | One command row at the start of a run (user)

No page described it: `_init_runtime` writes the dated header only to `sysup.log`; no blank row above the first heading.

## [2026-12-28] ingest | "Restart them?" waits 15 s, "no answer" goes on the question's row (user)

audit: `_fix_restart`, `_ask`.

## [2026-12-28] ingest | The "already …" rows are further in (user)

menu: `_IND`.

## [2026-12-28] ingest | The compose row says what the containers are for (user)

sysup: `x-about`, `_compose_up`.

## [2026-12-28] ingest | Rows in plain words, the firewall row names the app (user)

packages: `[ufw] allow` comment. menu: row labels.

## [2026-12-28] ingest | Journal errors, ~/.cache and old libraries only in the Report (user)

engine: `_JOURNAL_ROWS`, `_CACHE_ROWS`, `check_stale_libs`.

## [2026-12-28] ingest | Refused sudo calls are one row of the journal errors (user)

engine: `check_journal_errors`.

## [2026-12-28] ingest | Bigger niri tab indicator (user)

niri: key values.

## [2026-12-28] ingest | A refused sudo password is not a stow conflict (user)

stow: conflicts.

## [2026-12-29] ingest | Nothing takes focus at login; social-order merged into `aihub --login` (user)

apps, desktop, niri, layout.

## [2026-12-29] ingest | aihub renamed to claude-obsidian-tabs; niri alone can't do its job (user)

apps, desktop, history, layout, niri.

## [2026-12-29] ingest | Enter shows its answer, no "fixes: 0 applied" and no lone "done" (user)

menu.

## [2026-12-29] ingest | A refused fix says so on the question's row (user)

menu: `_ASK_NO`.

## [2026-12-29] ingest | Voxtype dictation on the desktop, Mod+S (user)

ai-tools, layout, niri, TODO 16, installed.csv.

## [2026-12-29] ingest | Tables show their items again, columns by length; VSCodium and Proton VPN are off the desktop (user)

menu, working-rules, installed.csv.

## [2026-12-29] ingest | TODO numbers are topic.task.step (user)

TODO, ai-tools, packages, the global CLAUDE.md.

## [2026-12-29] ingest | llm-wiki's Remote Control service no longer opens a session at each boot (user)

claude-code.

## [2026-12-29] ingest | caveman-code is removed from every PC (user)

ai-tools, stow, layout, sysup, working-rules, history, installed.csv, TODO.

## [2026-12-29] ingest | Multi-Vault Navigator rejected (user)

history.

## [2026-12-29] ingest | Repo cleanup: pixel-art-studio and Vesktop's React DevTools deleted (user)

ai-tools, scripting, sysup, apps.

## [2026-12-29] ingest | New AUR packages get their signing keys; micro has no middle-click paste (user)

troubleshooting, engine, niri.

## [2026-12-30] ingest | Voxtype 2 works on the graphics card; Plancia's GTK files and crash service

ai-tools, kde, packages.

## [2026-12-30] ingest | Vesktop: the crashing "Stream <game>" button is hidden

apps, troubleshooting.

## [2026-12-31] ingest | Kitty names Claude's tabs, topics are back; beets settings (user)

claude-code, layout.

## [2027-01-01] ingest | claude-obsidian-tabs: real tabs at login (user)

apps, desktop.

## [2027-01-01] query | a home server that sysup could keep (user)

machines, TODO.

## [2027-01-01] ingest | Old libraries: one list, one action (user)

engine.

## [2027-01-02] ingest | Strata Desktop (user)

ai-tools: `strata-app` on the desktop's list, next to the terminal version.

## [2027-01-02] ingest | Services already on are no longer listed (user)

packages.
