# Scripts, tests and repo hygiene

Shell traps of `sysup`, linting, tests, what git may hold.

Related: [engine](engine.md), [working-rules](working-rules.md), [layout](layout.md).

## Shell traps

The scripts run with `set -euo pipefail`, sysup also with `set -E` and an ERR trap.

- **`var=$(cmd)` exits before any `rc=$?` or error branch below it.** The most common bug class here: 18 fixes on 2026-08-15,
  among them a malware check that stopped without printing its warning. Where the failure is the signal (`pacman -Dk`,
  `aur_check`), guard with `|| true` or `|| rc=$?`.
- **`< <(…)` inherits the ERR trap.** A grep in it that matches nothing fires the trap, whose recap lands in the pipe as
  data. End such greps in `|| true` (`{ grep … || true; }` in the middle of a pipeline).
- **`cmd | head` under pipefail** kills `cmd` with SIGPIPE when it writes more than head reads (exit 141, seen with 11
  incoming commits). Limit at the source: `git log -n 10`, `sed '10q'`.
- **Never wrap a phase in `if` or `||`**: errexit goes off for the whole call tree, and a failed step is stamped as done.
- **`warn()` records only its own text** in `WARNINGS[]`. Put the detail in the `warn` call; a line `echo`ed after it
  is missing from the closing section.
- **`checkrebuild` prints `<repo>\tpkgname`** (`repo` is `foreign` for AUR packages): take column 2 with
  `awk -F'\t' '{print $2}'`; the first column is not a package.
- **Never edit sysup in place while it runs** (`pgrep -af sysup`): bash reads by byte offset. Write a temp file and `mv` it.
- **`pkill -f PATTERN` also matches the shell that runs it** when the pattern is in the command (exit 144). Match the exact
  command line per pid, or close a test window with `niri msg action close-window --id N`.
- **Claude's Bash tool runs zsh:** `$VAR` lists don't split into words; wrap loops in `bash -c`.
- **"No callers" lists for bash are mostly wrong** (functions are called by name): grep before deleting.

## Linting

`.githooks/pre-commit` first blocks staged secrets (token/key patterns and paths like `auth.json`,
`.credentials.json`, `id_ed25519`; it scans the staged blob and prints only a 6-char prefix), then runs
`shellcheck -S error` on staged shell scripts and blocks the commit on errors. It selects files by **shebang, not
path**, and does nothing without shellcheck, so a fresh clone can still commit. `deploy_dotfiles` registers it
(`core.hooksPath .githooks`); by hand: `git -C ~/Projects/sysup config core.hooksPath .githooks`.
`.githooks/pre-push` (2026-12-23, user) runs all tests before a push to `main` and blocks it when one fails: every PC pulls
`main` by itself and GitHub tests only after the push. It tests a clean export of the pushed commit, one process per test
class on half the cores. Skip once: `git push --no-verify`.

- **A comment line starting with `# shellcheck ` parses as a directive.** It caused SC1072/SC1073 and made shellcheck skip
  all of `sysup` while looking like it ran. If the output is only SC1072/SC1073, nothing was checked.
- `sysup` carries a file-level `# shellcheck disable=SC2015`: all ~28 sites are the `cmd && ok "..." || warn "..."`
  idiom, where the middle command is a plain `echo`.

## Tests

- `python3 -B -m unittest discover -s tests -v` runs all; `.github/workflows/test.yml` runs them and shellcheck on every push.
- Tests `source` sysup (main is behind a `BASH_SOURCE` check) with a restricted `PATH` where pacman, paru, sudo, stow and git
  are mocks. A command a test newly needs must be linked into that `PATH`.
- A new regression test must fail on the old script: `SYSUP_SCRIPT=/path/to/snapshot` pointing at
  `git show HEAD:scripts/.local/bin/sysup`. Keep system-changing commands mocked and fixtures temporary.
- Tests must never call the real `notify-send`, `xdg-open` or `niri`.
- Tests never read this PC's system files: point `SYSUP_PACMAN_CONF` at a temp file. One that read `/etc/pacman.conf`
  passed on the desktop and failed only on the Surface, whose file has `[linux-surface]` (2026-12-25).
- `tests/test_build_wiki.py` checks this wiki: links, and every page in the [index](index.md).

## What git holds

Ignore **secrets**, plus **artifacts that regenerate continuously**. Everything else is tracked, so a fresh clone carries
the most config and state: machine-specific state, themes, app settings. Before adding an ignore entry ask: is it a
secret, or does it rewrite itself every session? If neither, track it. `.gitignore` has no inline comments: a `#` after a
path is part of the path.

The second test is **churn, not size** (2026-08-15). Something written once may be big and still be tracked.
React DevTools (2.8 MB in `vesktop/ExtensionCache/`) is gone because nobody used it (2026-12-29, user): `enableReactDevtools` stays off, or Vesktop downloads it again. VSCodium's Chromium caches, about as big but rewritten at every launch, are ignored: they had grown to 41.5 of 60 MB of
history. Exception (2026-07-28): binaries of tens of MB that their own installer brings back stay out; ask first.

Ignored:

- Credentials: `claude/.claude/.credentials.json`, `cave/.cave/agent/auth.json`
- Session and login tokens: `cave/.cave/agent/sessions/`, `vesktop/.config/vesktop/sessionData/` (Discord token)
- VSCodium: cookie, token and web-storage stores, `workspaceStorage` (an extension token leaked from it, 2026-07-28),
  `User/History/` (full copies of files edited in any project, 2026-12-13); also `fish_history` and `Crashpad/` (memory dumps)
- Regenerated: VSCodium's `Cache`, `CachedData`, `CachedProfilesData`, `CachedExtensionVSIXs`, `GPUCache`,
  `DawnGraphiteCache`, `DawnWebGPUCache`, `Code Cache`; `User/` keeps the real config
- Claude Code's synced account skills: `claude/.claude/skills/synced/`
- Personal, not secret (2026-12-23, user): VSCodium's `Network Persistent State` (home network address) and `machineid`,
  other PCs' GTK `bookmarks` (`gtk-3.0@*`: their login name in the paths)
- Not secret, still ignored: `vesktop/Singleton*` (a stale lock stops the launch) and `vesktop/state.json` (window position)

**Don't untrack a file other PCs may have changed**: their next pull conflicts and stops the run. Since 2026-12-23 sysup
saves such an edit to `$STAMP_DIR/pull-deleted-<time>/` and drops it before the pull, but only once a PC runs that
version: delete the file in a later push, after every PC has updated.

If bloat gets in again: `git rm -r --cached` plus an ignore entry stops the growth; `git filter-repo --invert-paths` purges
the history, rewrites every SHA and needs a force-push ([history](history.md#purging-history)).
