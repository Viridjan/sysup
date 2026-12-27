# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

GNU Stow dotfiles for CachyOS + niri. All config files live here and are
symlinked into `$HOME` via stow. `sysup` (bash, `scripts/.local/bin/sysup`)
does everything; its TOML side is one stdlib helper,
`scripts/.local/lib/sysup/sysup.py`. No TUI; `sysup-gui` is a window for people who don't use the terminal. A PC = machine (`profiles/*.toml`) + app set (`apps/*.toml`) + desktop(s) (`desktops/*.toml`), configs are
**dotfile sets** (`dotsets/<name>/`), per-machine choices live in
`~/.config/sysup/config.toml` (not in git). Original plan:
`docs/design-2026-11.md`.

## Commands

```bash
sysup --update / --check / --status / --plan / --help              # --plan: resolved lists as tables, changes nothing; installs grouped by the `# Heading` comments in install arrays (`usage_types`; `# pkg: why` lines are notes); removal lists only show what is installed now
sysup --first-run                                               # new-machine setup (machine, app set, desktop questions, then the run); install.sh ends with it
sysup --profile MACHINE | --apps SET | --desktop niri,kde       # this PC's three choices (local config)
python3 -B scripts/.local/lib/sysup/sysup.py plan /tmp/plan      # write the run plan sysup reads
sysup --actions sources,install                                   # run exactly these action IDs
python3 -B -m unittest discover -s tests -v                      # all tests (mocked; no system changes); .githooks/pre-push runs them in parallel, a failure blocks the push to main
python3 -B -m unittest tests.test_sysup.HoldTests             # one class
python3 -B -m unittest tests.test_sysup.HoldTests.test_upgrade_holds_on_first_attempt_and_retry
SYSUP_SCRIPT=/path/to/snapshot python3 -B -m unittest ...     # run tests against a saved script copy
shellcheck -S warning scripts/.local/bin/sysup                 # pre-commit enforces -S error
bash -n scripts/.local/bin/sysup
niri validate -c ~/.config/niri/config.kdl; echo $?               # check exit code before reloading
```

Tests `source` sysup (main is guarded by a `BASH_SOURCE` check) with a
restricted `PATH` where pacman/paru/sudo/stow/git are mocks.

**Don't edit sysup in place while it runs** (`pgrep -af sysup`): bash reads
scripts by byte offset and `~/.local/bin/sysup` links to the repo file, so an
in-place write corrupts a live upgrade. Write a temp file and `mv` it over.

## Claude Code launch

Open Claude Code in the repo (`cd ~/Projects/sysup && claude`): this file, the conversations and the memory notes belong to the folder it starts in.

## Qwen

When a task that uses Qwen (local, through Ollama) finishes or fails, quit the model it used: `ollama ps` shows the name,
`ollama stop <name>` quits it (for example `qwen4` or `qwen4:35b-a3b`); check with `ollama ps` again. If another session or LightRAG is still using it, leave it running and tell the user. (2026-12-27, user.)

## The wiki is the knowledge base: `docs/`

Everything lasting about this repo, the PCs and the user's decisions lives there, once; this file, code comments and
Claude's memory notes only point to it. Read [docs/index.md](docs/index.md) first, then
[working-rules](docs/working-rules.md) (how the user wants things done) and the pages for the area you change. On a
contradiction the code wins, then the wiki, then notes: correct what was wrong. Claude writes and maintains the pages.

| Changing | Read |
|---|---|
| package lists, upgrades, projects | [packages](docs/packages.md) |
| profiles, app sets, features, the run plan | [config](docs/config.md) |
| dotsets, stow, saving settings | [stow](docs/stow.md), [layout](docs/layout.md) |
| niri, keybinds, window rules, widgets | [niri](docs/niri.md) |
| DMS settings, colours, bar, plugins | [dms](docs/dms.md) |
| Plasma | [kde](docs/kde.md) |
| the sysup script: phases, sudo, helpers | [engine](docs/engine.md) |
| menu, recap, output, one-time actions | [menu](docs/menu.md) |
| `--check`, security, unlisted apps | [audit](docs/audit.md), [reports](docs/reports.md) |
| Claude, Codex, MCP, ollama | [ai-tools](docs/ai-tools.md) |
| login screen, Surface | [machines](docs/machines.md) |
| Steam, Brave, spell check, Windows VM, Vesktop, WhatSie, kitty | [apps](docs/apps.md) |
| any script or test, .gitignore, commits | [scripting](docs/scripting.md) |
| a problem on a PC | [troubleshooting](docs/troubleshooting.md) |
| anything that may have been tried or rejected before | [history](docs/history.md) |

Upkeep, in the same commit as the change it describes:

- **Ingest:** sources are the code, TOML lists, commits and what the user decides; never copy secrets or private data
  into a page (public repo). Update every page the change touches, correct or delete what it made wrong (git keeps the
  history), keep the date and "user" mark on decisions, link related pages (`[niri](niri.md)`). New page: add it to
  `docs/index.md` with one line.
- **Remember:** a new preference, decision or finding goes into its page first (dated, "user" when they decided). A memory
  note is only for what isn't about this repo or these PCs; never keep the same fact in both. Private data goes in neither
  (the notes are in this public repo too).
- **Query:** an answer that took real digging and will be needed again goes into the page of its topic.
- **Lint** (when asked, or when a page looks wrong): compare claims with the code, look for contradictions, stale
  claims, missing links. `tests/test_build_wiki.py` checks links and that every page is in the index.
- **Log:** append one entry to `docs/log.md` for each ingest or lint that changes what a page says.
- A new trap that can break a machine or lose data also gets one line under "Traps" here. Nothing else is added here.
- `.github/workflows/wiki.yml` publishes README.md, TODO.md + `docs/*.md` to the GitHub wiki on push: never edit the wiki there.

## Repo layout

```
system.toml        every PC            desktops/   niri.toml, kde.toml
profiles/          one TOML per machine (hardware)     apps/   app sets (wishes); lists add up in this order; `[[repo]]` = repos cloned into ~/Projects
dotsets/<name>/    dotfile set: each subdir is a stow package, except dirs named after a profile (niri machine files)
scripts/           ~/.local/bin + ~/.local/lib/sysup; always stowed --no-folding from the repo root
windows/ rag/      Docker Compose projects, not stow packages
tests/ .githooks/ .github/ docs/ TODO.md
```

Paths like `niri/.config/niri/…` or `claude/…` in the docs are relative to `dotsets/viridjan/`.
`TODO.md` — pending work tracked in the repo (manual-confirm checklists for other-machine work, pending package migrations); `claude/.claude/open-todos.sh` (SessionStart hook) lists open `- [ ]` items grouped by `## ` section and the titles in an uncommitted `SUGGESTIONS.md` — put machine-specific items under a machine heading).

## Traps

- **Stow by hand always needs `-t ~`** (the default target is `~/Projects`). Never `stow */` and never stow `niri`: DMS owns
  `~/.config/niri/`, sysup links its files one by one. Never stow systemd units into `/etc` (`/home` mounts later).
- **Most `~/.config` dirs are links into this public repo.** Apps write their state here: commit named paths, never `git add -A` unread.
- **niri: keyed nodes (`output`) take the FIRST occurrence across includes, singletons (`layout`, `input`) the LATER one.**
  Never re-add `include "dms/outputs.kdl"`, never press "Setup" in DMS's Display settings: both bring the flicker back.
- **A duplicate keybind or parse error makes niri keep the old config silently.** Check `niri validate`'s exit code, and `shortcuts KEY` before adding a bind.
- **DMS regenerates `layout.kdl`, `alttab.kdl`, `wpblur.kdl` and live `colors.kdl`**: change its settings, or the repo copy of `colors.kdl`.
  Stop `dms.service` before editing its `settings.json`. IPC is `dms ipc call …`; without `call` it does nothing.
- **Runs hold a NOPASSWD sudo grant.** Third-party code that `--update` runs goes through `_review_change` / the AUR review first.
- **Never install a name on the malware blocklist**; look new AUR names up there first ([packages](docs/packages.md)).
- **Uninstalling happens only through prune-unlisted**; `_PROTECTED_PKG_RE` packages are never removed by any path.
- **Never wrap a phase call in `if` or `||`**: errexit goes off for the whole call tree. Handle failures where they happen and `_record` them.
- **`pacman -Qq X` also answers for a package that provides X**: compare the printed name (`_pkg_has`).
- **Every build goes through `_paru`** (lowest priority, pty); logs need `_clean_log` before a grep.
- **`_send_report` posts to a public topic**: nothing unmasked goes into it.
- **Prompts inside a `--check` check are invisible**, and inside a `while read` loop they need another fd.
- **Don't untrack a file other PCs may have changed**: their next pull conflicts and stops the run.
- **.gitignore holds secrets and what rewrites itself every session, nothing else**; no inline comments after a path. Purging
  history needs a bundle backup and the user's word ([scripting](docs/scripting.md#what-git-holds), [history](docs/history.md#purging-history)).
- **`var=$(cmd)` under `set -e` exits before its own error branch; greps in `< <(…)` need `|| true`**; a comment starting with
  `# shellcheck ` is a directive ([scripting](docs/scripting.md)).
- **New regression tests fail on the old script** (`SYSUP_SCRIPT` = `git show HEAD:scripts/.local/bin/sysup`), system commands mocked.
