# Working rules and decisions

How the user wants this repo and these PCs handled. Every rule here was said or confirmed by the user; the date is when.
Claude follows them without asking again, and adds new ones here, not only in its own notes.

Related: [scripting](scripting.md), [history](history.md), [packages](packages.md), [menu](menu.md).

## Changing the repo

- **Away from Microsoft, Google, Apple and Amazon platforms (2026-12-22, user).** Prefer services that none of them own or
  host, for the repo too: GitHub (Microsoft) is to be left; where to is still open. Ruled out 2026-12-22: Codeberg and
  sourcehut (their terms forbid projects written mostly with AI tools, as this one is), GitLab.com (runs on Google
  Cloud). Left: an own Forgejo server, at home (user; a TODO item). The repo is MIT-licensed (2026-12-22, user).

- **Lowest maintenance wins.** One person pays the upkeep forever, so compare options by "what must a human do when X
  changes", not by lines of code. Prefer removing a generator to guarding it. When both options carry upkeep, look for a
  third that removes the coupling (the statusline finds plugin paths at runtime, so nothing regenerates them).
- **Delete dead files, don't annotate them (2026-08-25).** An inert file that still reads as authoritative invites the
  next person to wire it back in: `dms/outputs.kdl` was the case ([niri](niri.md)).
- **Fix scripts systematically (2026-11-01).** Root cause, every site of the same bug class, a regression test that fails
  on the old script, then the data. Never dodge a bug by editing one package list.
- **A lesson becomes a permanent step (2026-12-06)** of the normal flow, on every run, not a first-run or `install.sh` path.
  Look for an existing function to reuse or reorder before adding one; merge copies into one helper.
- **Fixes live in sysup (2026-12-08)**, not in commands handed to the user, and reach every PC through a plain
  `sysup --update` (2026-12-13). By hand only what sysup can't do: browser sign-ins, settings that exist only in a GUI.
- **`--update` does everything (2026-11-24).** No separate install or setup step to remember. Fewer, merged actions
  are better; merging greeter + keyring-pam and claude + caveman-code was declined.
- **One-time steps are stamped after they succeeded (2026-12-19)**, as the last line of the success branch. An
  interrupted or failed run leaves no stamp and retries.
- **Tables, not special cases (2026-12-15).** A new app, device or repo needs a TOML line, not a `_<app>_something`
  function: see the tables in [config](config.md) and [packages](packages.md).
- **Compatibility may break, silently never (2026-12-14).** With each sysup change check old flags, action IDs, local
  config keys and a PC that is behind; the report says "compatible" or names what broke. No code only to avoid a break.
- **Shared by default (2026-11-24).** A setting goes to every PC unless it depends on hardware (`profiles/`), is an app
  choice (every `apps/` set that wants it) or needs another config (`<pkg>@<machine>`, a full copy: use sparingly).
  One PC only: its local config. For per-PC bar or widget differences, look first for a setting that hides itself by hardware.
- **Commit and push finished work (2026-11-01)** once tests pass: an unpushed fix doesn't exist on the other PCs. Leave the
  user's own uncommitted edits alone and say so. Ask before destructive git operations.
- **Commit named paths (2026-12-13).** The repo is public and apps write into it through folded links; `git add -A` once
  nearly published private drafts. Read `git status` first; never `commit -a`.
- **No personal info in the repo (2026-12-23, user).** Before committing a dotfile, read it for personal data: emails,
  account names, IPs, home paths of other users, device or machine ids, tokens. Leave it out, ignore it or blank it with a
  clean filter (like `.githooks/nicotine-clean`; `app-json-clean` for JSON settings). The Soulseek login already committed stays (user, 2026-12-23).
- **Scripts never abort halfway (2026-11-01).** Repair helpers such as `vjsurface` check state first, warn and go on after a
  failed step, exit 0 with a summary. sysup itself stops on unexpected failures ([menu](menu.md)).

## Investigating problems

- **Evidence before "fixed".** "All items on my list" is not "all fixed". Search by bug class across the file, run
  the linter before reading by eye, simulate the failing branch when it can't be triggered (and say it was simulated), and
  name what was not run.
- **Reversible, narrow fixes first.** A package downgrade is the last resort: it needs `IgnorePkg` forever and blocks later
  fixes. When a regression appears after an upgrade, look for a config cause first (the display flicker blamed on
  mesa was an include order).
- **A pasted warning or log** gets the cause, a concrete change to sysup and the question whether to make it (2026-12-04);
  not only a diagnosis or "run it again".
- **"Report" and "log" differ (2026-12-08).** Report = what a PC sent online: read it from the report topic (local `[report] url`) or
  `~/.local/state/dots/reports/`, don't ask for a paste, don't print the address. Log = `~/.local/state/dots/sysup.log`
  (`.1` to `.3` are older) on this PC.
- **Received reports change nothing by themselves (2026-12-14).** The topic is public, so a forged one would reach every
  PC. Show the diff and apply it only when the user says so.
- **Before calling a scanner hit a false positive**, check who owns the file and `pacman -Qkk`.

## The user's screen and shell

- **No screenshots** to check the interface. Ask the user to look, or read `niri msg windows|layers`, IPC status and logs.
- **Announce moves of focus or workspace (2026-11-24)** in live tests: say it, move the user, act, move them back after a
  fixed delay. They can't switch and then confirm in the terminal.
- **Commands for the user run in fish.** Wrap anything with variables or `$(…)` in `bash -c '…'` and quote paths; ask
  them to check an `rm -rf` target before Enter (fish completed `$d` to another variable once). Through Claude's `!`
  prompt nothing can answer `[Y/n]`: add `--noconfirm` (pacman) or `-y` (flatpak).
- **No "git pull first" (2026-11-24).** sysup pulls itself; for another PC give only the `sysup …` command, never
  a long paste to save one question (2026-12-23, user). After the user
  says something was removed, check with `pacman -Q`.
- **Work for another PC or for later (2026-09-25)** becomes a self-contained script (skips what is done, backs up, logs
  to `~/.local/state/dots/`, tried in a temporary home) plus a checklist in [TODO](../TODO.md) that ends with deleting it.
- **Reports to the user** say only what changed, the commit and the push. No skipped steps, no list of untouched things
  (2026-11-29).

## Apps and look

- **One app per job (2026-12-08).** Before adding one, check what already covers it and ask which stays. Kept: SolidCraft (3D),
  Spotifast (Spotify on Plancia; 2026-12-28, user), Brave and Tor, Nautilus, MailCraft, VLC, Dolphin (emulator), Steam, sysup (no package or update GUIs; its own window for people who don't use the terminal, 2026-12-26, user).
  Different jobs are fine: 2D CADCraft beside 3D SolidCraft. The list of removals is in [packages](packages.md).
- **The lists are the whole truth (2026-12-09, 2026-12-13).** What no list names is meant to go eventually, only through the
  picker: nothing pre-marked, no automatic ignore, no removal lists, no y/N after it (2026-12-21). A new unlisted package
  is sorted into keep / machine / app sets, not ignored.
- **Decisions about an app belong in the app review (2026-12-14)** of System check, not in a new action or menu row.
- **Few niri shortcuts (2026-12-08):** no duplicates, no app-launch binds except ⌘⏎. Shortcut overlay: tabs only for the
  focused app and niri, one shortcut per row, its own keys hidden.
- **New windows never take focus (2026-11-24)** unless opened from ⌘Space or a shortcut, plus password prompts
  (2026-11-28). Not as niri app-id rules: those also catch windows opened by scripts ([niri](niri.md)).
- **No window opens maximized by itself (2026-10-31):** oniri was dropped for that.
- **sysup's output (2026-12-07 to 2026-12-20):** same layout for every command, one closing "Report" section (2026-12-22) and
  nothing after it, one item per row or columns for long lists, no line per repeated item, notifications only after the
  whole run, makepkg's marks. Details in [menu](menu.md#output-style). pacman lists stay vertical (2026-11-14).
  Every warning and error is one short sentence, what happened and what it means, no instructions (2026-12-23).
  One row per step, its result on the same row; skipped steps say so in their place; plain words that need no knowledge of
  the system (2026-12-28, user); a refused question ends its own row (2026-12-29, user).
- **kitty (2026-12-21)** on every PC for its gliding cursor: keep `cursor_trail`, the blinking block and
  `shell_integration no-cursor`.
- **The "Vj" logo** (`fish/vj-logo.txt`) is the user's own figlet text (Slant Relief). Never redraw its glyphs by hand;
  offer existing figlet fonts. Layout changes go in `fish_greeting`.
- **WhatSie's zoom is set by hand (2026-12-16)**; sysup never sets it ([apps](apps.md#whatsie)).

## Working with other agents

- **Codex edits this repo between Claude's turns.** Start from `git diff`, check its claims on the PC, and tell a stale test
  from broken code. Reviews in both directions found real bugs, so plans may be handed over as a file. It has redesigned approved
  features (the unlisted-apps picker, 2026-12-09): show such changes to the user, restore code and tests together.
- **Review agents (2026-12-06), when the user asks for them:** cheaper read-only reviewers per slice of the script, each claim checked against the code, then
  one reviewer on the fix. They must not edit shared files, use sudo or run the real `notify-send`, `xdg-open` or `niri`.
  Design trade-offs go to the user, not into a fix.
- **Lists are tables (2026-12-24, user):** more than one item is never printed with commas or one per line: `_ok_items`, `_note_items`,
  `_warn_items` (one item stays on its line, more go into `_cols`' columns). A warning keeps its items apart with `\x1f`; the online report gets commas.
