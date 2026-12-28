# sysup reference

Command line, re-applying dotfiles, stow and package lists.

## sysup — command line

```bash
sysup --update                  # upgrade + install every missing listed package (= --actions install), link dotfiles, apply niri binds (the common one); add --clean to clean caches
sysup --check                   # audit only, report
sysup --actions install,audit   # run exactly these action IDs
sysup --plan                    # preview this machine’s resolved selections
sysup --status                  # this PC as a table (machine, apps, desktop, dotfiles, features), backups, one-time actions + dates (also at the start of --check's Report)
sysup --help                    # everything else
```

People who don't use the terminal open **sysup** from the app launcher instead (`sysup-gui`, 2026-12-26, user). It has everything the
terminal menu has: check boxes for the activities and options, pages for Profile, Setup and Repos, and a green **Run** button. Questions
and lists (apps to uninstall, app sources) are dialogs, the output is under Details. On a PC never set up it asks for the machine, the apps
and the desktop first. The GitHub login and the SSH key open a terminal; merging `.pacnew` files, the app review and `--pkg` stay there.

After initial setup, bare `sysup` opens the menu in a terminal with `fzf`. A box below the list describes the selected line.
Activities have a tick box: **System check**, **Upgrade + install** (the only one ticked at the start) and
**Dotfiles**, which Enter switches between off, **pull** (latest repo from GitHub, linked and applied) and **push** (saves
this PC's settings into the repo, sends them as a report, then shows the changes, commits and pushes; asks before each
step; runs before everything else). Options sit below their activity: **App sources** (AUR apps and flatpaks that a safer source has too), **Deep check** (Lynis and files
no package owns), **Cleanup space** (old package downloads, AUR clones of uninstalled apps, unused Flatpak runtimes, dangling Docker images; asks about each folder an uninstalled app left in your home), **Rebuild packages** (ticked at the start), **Clean launchers** (ticked at the start). Every row is
on its own (2026-12-24, user): ticking or unticking one never changes another, and an option whose activity isn't ticked runs by itself. Running options together with
their activity is still the better choice. Enter or Space ticks or unticks (Space never opens a screen or runs), a ticks everything (again: unticks), and Up on the first row jumps to the last; the **Run** row at the top, or r, starts the ticked ones one after the other, and one Report section closes them all (their online reports are sent after the last one). The first one
checks GitHub for a newer sysup again (at most once a minute), as the menu did when it opened. Entries ending in `>` open another screen.
**Remove unlisted** (off at the start) opens the unlisted-apps picker before the upgrade: nothing is marked at the start, marked
ones are uninstalled (pacman ones only if nothing needs them), the rest show up again next time.
**Setup** (its label counts the open steps) resumes the first run while it isn't finished; after that it opens one
list of every one-time step, under System, Apps and Accounts + keys headers, with its state. Steps never run start marked, finished and skipped ones don't. Enter or Space marks or unmarks a step; on a category header it
marks the whole category, or unmarks it when all of it is marked. r or the Run row starts the selection, as in every list.
Questions at the end of a run count down 30 seconds: no answer skips that question and the ones after it. The app review list counts down too: no key in 30 seconds closes it, nothing saved.
**Repos** lists
the repositories in this PC's lists plus your GitHub account's non-archived repos (✓ = cloned). A mark means "clone it": the repositories in this PC's lists (`[[repo]]` in
`system.toml` and the app set) that are not cloned yet start marked, the rest does not. Enter or Space on a
category marks all of it, as in the one-time actions. Save clones the marked ones
(`sysup --actions repos`) and remembers the choice; cloned ones stay chosen. Every `--update` clones chosen ones that
are missing: to get rid of one, delete its folder, then open **Repos**, unmark it and save;
unmarking never deletes a clone. **Profile** has the three choices of this PC (machine, apps, desktop), the fingerprint (enroll, reset, delete) and the GitHub account (default: the
`gh` login); a change takes effect with the next **Upgrade + install**. Esc goes back; a run
ends sysup with that run's exit status. Outside a terminal it prints the help.

- **Package lists** come in four kinds of files, added up in this order (where two set the same thing, the later one wins):

  | File | What it holds | How many per PC |
  |---|---|---|
  | `system.toml` | on every PC: system basics, security, sysup's own tools | 1 |
  | `desktops/<name>.toml` | what only niri or only KDE needs | 1 or 2 |
  | `profiles/<machine>.toml` | what the hardware needs: kernels, drivers, firmware, power, touch | 1 |
  | `apps/<set>.toml` | what you want on any PC: programs, games, their services, login apps | 1 |

  App sets are complete lists: an app wanted in two sets is written in both. Each file can also switch on
  features (`features = [...]`). On `plancia` the one-time action `nvidia-niri` applies the niri wiki's driver
  profile that keeps niri at ~100 MiB of VRAM instead of ~1 GiB; log out and back in after.
- **This PC's choices:** `sysup --profile MACHINE [--dotset SET]`, `sysup --apps SET`, `sysup --desktop niri|kde|niri,kde`.
  Without them: the machine whose `hostname` is part of the host name, the app set that machine suggests, niri.
  sysup asks before it uses a machine when the host name matches another one (wrong kernels may not boot).
  After a change, the next `--update` installs what is new, sets up services and login screen again and lists
  what no list names any more; nothing is uninstalled without you marking it.
- **Dotfile sets** (`dotsets/<name>/`): stow packages. `viridjan` is mine; a
  friend adds `dotsets/<their-name>/` with the same shape and picks it with
  `--dotset`; their app set can name it (`dotset = "…"`). `none` = don't touch dotfiles.
- **Local config** `~/.config/sysup/config.toml` (not in git; moved there from
  `~/.config/sysup/` on the first run): machine (`profile`), `apps`, `desktops`, `dotset`, `[paru]`/`[flatpak]`
  `add` (this machine only) and `remove` (demoted to a dependency, removed only
  if nothing needs it), `[declined]` (never install), `[ignored]` (unlisted
  installs not to report), `[once]` (one-time action dates), `[select]`
  `dotfiles`/`repos` (subsets; missing = all; `repos` + `repos_seen` are written by the
  repo menu), `github` (repo-menu account), `[display]` `text_scale`
  (e.g. `1.3`, applied by the dotfiles deploy). `[declined]`, `[select] dotfiles` and
  `[display]` are edited by hand.
- **Sorting packages:** `sysup --pkg WHERE NAME...` with WHERE `shared`
  (`system.toml`), `machine`, `apps` (this PC's app set), `all-apps` (every app set), `desktop`
  (niri or kde, asked when the PC has both), `local`, `remove` or `ignore`. App IDs with two dots (`com.x.Y`) or installed flatpaks go to the
  flatpak lists. The first five edit tracked files: commit afterwards. New names go under
  "Newly added"; names that no repo, AUR or Flathub has, or that are on the malware blocklist, are refused.
- **One-time setup:** `sysup --status` lists the one-time actions with the date
  each last ran ok; run one with `sysup --actions ID`, hide one with
  `sysup --skip-once ID`. "never run" means no successful run was recorded; the
  feature may already be configured.
- **Fixes after a run:** problems with a known fix (stow conflicts, unlisted
  packages, install conflicts, failed AUR builds, pacnew files) are
  offered one by one before the results, in a terminal only. Enter skips.
- **Update check:** as soon as sysup starts (before the menu, in a terminal), it fetches
  its own repo and, when behind, pulls and relaunches without asking.
- **Dotset backups:** two local git tags per set, `backup/<set>/1` (newest) and
  `/2`, taken before deploy, dms-import and git export; the oldest is dropped.
  Only when the set changed. Never pushed. `sysup --restore 1|2` puts one back
  (working tree only; the replaced state becomes backup 1, so it can be undone; if that backup
  fails, the restore is cancelled).
- **Removing software**: there are no removal lists. Anything installed but in no
  list is offered by the unlisted-apps picker at the start of an interactive `--update --prune` (menu: "Remove unlisted" under Upgrade + install, off by default), before the upgrade
  (`sysup --actions prune-unlisted`); nothing is pre-marked. Listed packages pacman
  calls orphans are kept and shown as warnings.
- **Conflicting packages**: a listed package that conflicts with an installed
  one replaces it in the same pacman transaction, so a failed build removes
  nothing. Protected packages (kernels, glibc, pacman…) are never swapped.


## Re-applying dotfiles (existing machine)

After pulling new changes from this repo:

```bash
sysup --actions stow-symlinks
```

By hand, and what happens when a live file is in the way (the repo copy wins, the live one goes to
`~/.local/state/dots/stow-replaced-<time>/<package>/`): [stow](stow.md). To keep this PC's version instead, use a
**Dotfiles** push (or `sysup --actions dotfiles-save`).

### Dotfiles save

Saves this PC's settings into the repo folder and sends the changes as an online report, so they can be
read on another PC and put into the repository there. Nothing is committed or pushed.

```bash
sysup --actions dotfiles-save      # or tick it in the menu, under Dotfiles
```

It covers config files that clash with the repo and the live niri/DMS settings (shortcuts, window rules; not the colors).
It always runs before the upgrade and before anything is linked or applied; if saving fails, the run stops there.
(`--adopt` with `--update` or an action does the same first.)

- A file that is only an older repo version was not changed on this PC: the newer repo version stays.
- DMS settings changed here are added to what the repo got since the last import. Where both changed the same line, this PC wins.
- The report goes to the public topic (see [setup.md](setup.md#failure-reports)): anyone can read it. Values of settings named like
  password, token or secret are masked, and new files are listed by name only.

Backups go to unique `~/.local/state/dots/adopt-backup-<timestamp>-<suffix>/`
directories, outside the tracked tree. `live/` and `repo/` preserve both versions
before anything is moved. A failed backup, missing source or unrecognised Stow
conflict cancels adoption for that package.

Common packages are restowed in one operation each. Stow checks for conflicts
before changing links, so a conflicting file does not remove that package's
already-working symlinks.

### Review and upload changes

Run actions by ID, e.g. `sysup --actions export,dotfiles-upload`, or mark them in the bare `sysup` menu.

**Refresh configuration links** starts checked so new tracked settings get linked.
It does not copy DMS overrides; in a conflict the repo version wins (see Dotfiles save). Optional **DMS settings & Git** actions are:

- **Save live DMS settings to repository** — copy overrides except curated colors.
- **Apply repository DMS settings** — overwrite the live overrides that differ, including colors (an empty repo file is skipped).
- **Review and upload Git changes** — review changes, commit and push with confirmations.
- **Install DMS plugins** — install configured plugins. Every `--update` then updates all installed ones
  (changes that add download or exec lines ask first) and restarts DMS. AUR `-git` packages, plugin packages
  included, upgrade when their source has new commits (`Devel` in `paru.conf`).

There is one DMS import entry. Save/export runs before Git upload, followed by
configuration links and DMS import. DMS import neither pulls Git nor deploys links.
Noninteractive `--yes` retains its existing dotfiles phase (links plus DMS import). `--update` does
both too: save live DMS edits first (`sysup --actions dotfiles-save`), or the repository copy replaces them.

Upload first asks whether to stage **all non-ignored repository changes**, then
shows the staged diff, asks for a commit message, and confirms commit/push to
the branch's configured upstream. Existing local commits are pushed too.
Cancelling after staging leaves changes staged. Commit failures prevent pushing;
push failures preserve local commits, and rerunning upload can retry a clean
working tree. It never force-pushes and does not run automatically with `--yes`.

### AUR build-time estimate

Bootstrap and `--update` print it right before upgrading. It shows how long pending AUR builds should take, e.g. `12 AUR builds pending — est. ~75 min (…); no history: newpkg`.
The figure is each package's last build time, recorded automatically in
`~/.local/state/dots/build-times.tsv` (each PC has its own). Nothing shows when no unheld AUR updates are pending. Held packages are excluded; packages
never built under this feature show as "no history" until their first upgrade.

### Exit status and failures

Only one run at a time ([engine](engine.md#input-locks-and-installers)). Exit status is nonzero if any requested action failed; the end-of-run summary
lists each action as succeeded, failed, or skipped (with the reason, so an
intentional skip is distinguishable from one caused by an earlier failure).
Unexpected command failures stop the run and print the failure recap. They do
not continue into dependent operations; explicitly handled recoverable failures
can still permit independent cleanup.

Installer pipelines report download failures even when the receiving shell
exits successfully. Failed cache cleanup is recorded in the recap and does not
print “space cleaned up”; independent work can continue, with a nonzero final
status. AUR sources of installed packages are kept; clones of uninstalled ones
are deleted on every cleanup (`--clean`; nothing is cleaned without it), as is Claude Code's removed-skills folder
(`~/.claude/skills/.trash`).

Kernel removal checks which package owns the running kernel image. It refuses
to remove that package, or to proceed when ownership cannot be determined.
After a kernel upgrade, reboot before trying again if the old image is gone.

Run isolated regression and preservation checks with:

```bash
python3 -B -m unittest discover -s tests -v
```

Set `SYSUP_SCRIPT=/path/to/snapshot` to run the same tests against an older
script. Tests use a temporary home and restricted PATH with mocked system tools.

### Safety checks

Borrowed from aconfmgr, decman, metapac, dotbot and other dotfile repos (2026-10-27):

- **Preflight:** refuses to run as root, warns under 5 GiB free on `/`
  (`SYSUP_MIN_FREE_GB`), keeps an existing sudo ticket alive during long runs.
- **One password per run:** `--update`/`--yes` ask once. Builds run in their own terminal,
  so for the run sysup adds `/etc/sudoers.d/zz-sysup-run` (sudo without a
  password) and removes it on exit, or after 6 h if sysup was killed.
- **Offline:** without DNS sysup waits up to 50 s, then skips every network
  step (sources, upgrade, installs, flatpak, project pulls, tool updates) with one
  `offline (DNS)` warning; only cache cleanup runs, if asked for. Rerun when online.
- **Protected packages:** kernels, firmware, microcode, limine, base, glibc,
  pacman and keyrings are never removed by any path.
- **AUR update review:** before each upgrade, every pending AUR update's
  PKGBUILD diff is saved to `~/.local/state/dots/aur-review/<pkg>.diff`.
  Diffs that add suspicious lines (curl, wget, base64, eval, `| sh`…) hold the
  package back unless an interactive run confirms it.
- **AUR source keys:** `validpgpkeys` from updated packages are imported into
  your user keyring, which is what makepkg checks.
- **niri validation:** new niri links are tested with `niri validate` in a
  temporary copy first; an invalid config leaves the live links unchanged.
- **Link cleanup:** packages left out of `[select] dotfiles` are unstowed, and broken
  links into the repo are removed from `~/.config`, `~/.local/bin` and
  `~/.local/share/applications`.
- **Pinned installers:** `@sh <url>` lines in `.install-scripts.list` run only
  if the script is unchanged since its last run. A change shows a diff and asks;
  `--yes` skips it.


## Stow operations

Adding, removing and re-applying packages by hand: [stow](stow.md#adding-a-new-config-package).

## Packages

Stow packages of the `viridjan` dotfile set (`dotsets/viridjan/<pkg>/`); `scripts` lives at the repo root.
Package *lists* (what gets installed) are in `system.toml`, `profiles/`, `apps/` and `desktops/`:
`[paru]` / `[flatpak]` packages, `[systemd]` units to enable (dropping one
disables it on the next run), `[npm]` / `[uv]` global tools and `[codium]` VSCodium extensions (one dropped from
the lists is uninstalled), and `[ufw] allow` firewall rules (one `ufw allow <rule>` each, applied with the services; add-only).
More tables in the same files:
- `[mcp.<name>]`: MCP server for Claude Code (`command`, `env`, `codex = true` for Codex too, `codex_timeout_ms`).
- `[restart.user]` / `[restart.system]`: `"unit" = [packages]`, restarted after an upgrade changed one of them.
- `[launcher] hide_in_niri`: `.desktop` ids hidden from niri's launcher by "clean launchers" (KDE's launcher still shows them; KDE-only entries are hidden without being listed).
- `[[ini]]`: app setting (`file`, `section`, `key`, `value`, `app` = process to wait for).
- `[mime]`: default app, `"app.desktop" = ["video/*"]`.
- `[input] not_joysticks`: USB `vendor:product` ids that are not game controllers.
- `[[etc]]`: a root file under `/etc` (`path`, `content`, `mode`, `after`, `feature`); written only when it differs, removed when the entry is dropped.
- `[systemd] mask` / `disable`, `[groups] add`, `[audit] ignore_units`, `[pacnew] keep` / `discard`, `[[flatpak_override]]` (`app`, `args`).
- `[claude] plugins` (`"owner/repo plugin-id"`, `-` = official marketplace), `[codex] skills` (`"owner/repo path"`).
- `[ollama] models`: pulled models. `[docker] compose`: repo folders whose `docker-compose.yml` is started; its `x-about:` line says what it is for in the `running:` row (2026-12-28, user).
A dotset package with an `etc/` folder is linked into `/` (with sudo).
`[paru].pin` takes `repo/name` entries (e.g. `extra/go`): that package is always
installed and upgraded from that repo, even when another repo has a newer build.

Software built from a git repo: give its `[[repo]]` entry (`system.toml` or an app set) a `build` command. Install and
`sysup --update` pull it (fast-forward only) and rerun the build when the
commit changed; a repo with uncommitted changes is skipped. Example:

```toml
[[repo]]
name = "my-app"
url = "https://github.com/me/my-app.git"
build = "git submodule update --init --recursive && make build && make install PREFIX=\"$HOME/.local\""
```

The tools a build needs go in the entry's `deps`: they are installed on every PC that
clones the repo, even if the app review marked one to remove.

| Package | What it stows |
|---|---|
| `niri` | `~/.config/niri/` — common kdl files (cfg/ minus display+input) |
| `vj_desktop` | `~/.config/niri/cfg/display.kdl` + `input.kdl` + `surface-layout.kdl` (empty) for the tower |
| `vj_surface` | `~/.config/niri/cfg/display.kdl` + `input.kdl` + `surface-layout.kdl` (80% default window width) for Surface Pro 9 |
| `fish` | `~/.config/fish/` |
| `kitty` | `~/.config/kitty/` |
| `micro` | `~/.config/micro/` |
| `dms` | `~/.config/dms/` (Dux Shell) |
| `gtk-3.0` | `~/.config/gtk-3.0/` |
| `gtk-4.0` | `~/.config/gtk-4.0/` |
| `vesktop` | `~/.config/vesktop/` — settings.json + settings/ (Vencord config + quickCss) |
| `mimeapps` | `~/.config/mimeapps.list` — VLC opens every video type it declares (sysup adds new ones on deploy) |
| `paru` | `~/.config/paru/paru.conf` |
| `claude` | `~/.claude/settings.json` + `statusline.sh` + skills (incl. `pixel-art-studio`) |
| `caveman` | `~/.config/caveman/config.json` — caveman plugin `defaultMode: ultra` |
| `cave` | `~/.cave/` — Cave AI agent config + ollama extension |
| `brave` | `/etc/brave/policies/managed/` — Brave managed policy (stowed to `/` with sudo): Discord loopback, spell check, Cast off, 1clickVPN extension blocked |
| `fonts` | `~/.local/share/fonts/` — user fonts (Luminari) |
| `scripts` | `~/.local/bin/{sysup,vjsurface,start-windows,gamescope-media,launcher-ws,…}` + `.desktop` launchers — stowed `--no-folding`, so installers own the rest of `~/.local/bin` |

**Per-device app config:** copy a package to `<pkg>@<profile>` (e.g.
`cp -r dotsets/viridjan/kitty dotsets/viridjan/kitty@vj_surface`), edit the copy, then
`sysup --actions stow-symlinks` on that machine. That profile uses the copy; every other
profile keeps `<pkg>`. Changes made on one side don't reach the other.

**niri note:** `cfg/display.kdl`, `cfg/input.kdl`, and `cfg/surface-layout.kdl` are NOT in the `niri` package —
they come from `dotsets/viridjan/vj_desktop/`, `…/vj_surface/` or `…/plancia/`, matching the machine name.
The files in `dms/` are copies, not links: sysup carries them between the repo and the live folder ([dms](dms.md)).


## Contributing to this repo

Shell traps, tests and what git may hold: [scripting](scripting.md). How the user wants things done: [working-rules](working-rules.md).

A `pre-commit` hook first blocks staged secrets (token/private-key patterns and
paths like `auth.json`, `.credentials.json`, `id_ed25519`; it prints only a
6-character prefix), then runs `shellcheck` on staged shell scripts and blocks
the commit on errors. A `pre-push` hook runs all tests before a push to `main` and
blocks it when one fails (`git push --no-verify` skips it once). Both are registered automatically by `sysup` (via
`core.hooksPath`), or by hand:

```bash
git -C ~/Projects/sysup config core.hooksPath .githooks
```

ShellCheck warnings are advisory; only errors block. If `shellcheck` isn't
installed that step does nothing, so commits still work on a fresh clone.

GitHub Actions (`.github/workflows/test.yml`) runs the unittest suite and
ShellCheck on every push. The CI runner has Stow 2.3, whose conflict messages
are worded differently from Stow 2.4; `sysup` parses both.

Fish completions for `sysup` (flags, and `--actions` IDs read live from the
script) ship in the `fish` package.
