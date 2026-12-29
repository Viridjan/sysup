# Menu, recap, fixes and output

The menu, the questions after a run, one-time actions, and how output looks.

Related: [engine](engine.md), [reports](reports.md), [audit](audit.md).

## Menu

- **Menu (2026-11-08).** Bare `sysup` with stdin+stdout on a TTY and `fzf`
  installed runs `_menu`; otherwise help (timer, pipes, tests). `_menu` loops:
  main screen (2026-12-09: no "…"; ">" marks a submenu; unlisted apps only via the update) checklist in operational order (2026-12-14, user): ▶ Run / Profile > / `[ ]` System check (`--check`; `[ ]` `--deep` = Lynis + unowned files, `[ ]` `--app-sources` = safer sources, 2026-12-24, user) / `[x]` Upgrade + install (`--update`; `[ ]` `--clean`, `[x]` `--rebuild` (on by default, 2026-12-15, user), `[ ]` `--prune` (Remove unlisted, off by default, 2026-12-19)) / Dotfiles, one row Enter cycles `[ ]` → `[pull]` (`--actions dotfiles`) → `[push]` (`--actions dotfiles-save`, own child, then `--actions dotfiles-upload`; runs first) → off (2026-12-15, user; `on` holds `pull`/`push`); `[x]` `--launchers` below it, also passed to the update / Setup (N to do) > (2026-12-15, user: no submenus; first run pending → `--first-run`, else `_menu_setup` over `sysup.py menu` (no IDs = every Setup step) = one list under category headers (`SETUP_CATEGORIES`; `setup_rows` sorts by category, open ones first), step + state; `_menu_setup_todo` counts its `never run` rows) / Repos >. Every row is on its own (2026-12-24, user; before, an option ticked its activity): an option without its activity runs in its place as `--actions` (`--deep` = lostfiles,lynis; `--app-sources` = app-sources; `--prune` = prune-unlisted; `--rebuild` = rebuild; `--clean` = cleanup; `--launchers` = launchers, last). Run does push (dotfiles-save failure ends everything), check, update, pull (skipped after an update that succeeded: same links + import);
  one recap for all children of ▶ Run (2026-12-18, user): each child's `print_recap` asks its questions, then appends rows + warnings to `SYSUP_RECAP_FILE` instead of printing; `_menu_recap` prints them once (shared warnings once);
  GitHub is checked once, when the menu starts, and not again for its runs (2026-12-28, user); the window's `--menu-run` checks when Run is pressed, `sysup` with a flag at its start; a failed one does not stop the next, the worst status is returned (q or Esc quits;
  no search line: `_MENU_FZF` = `--no-input --bind=q:abort`, 2026-11-25; single-choice screens use `_MENU_ONE`:
  rows are ID, label, description, shown in a box below for the selected row as plain text (` | ` = a new line, only for a sentence on another subject; 2026-12-24, user: no bullets) — a new row needs all three);
  first run (`_first_run_ids`) = `--actions sources,install,dotfiles,services,repos` (`dotfiles` = the
  phase, accepted by `--actions` though not in `MENU_ORDER`; also the menu's Dotfiles row on pull) +
  every one-time action whose `[once]` state is "never run" (feature-gated). 2026-12-06: `--first-run`
  starts with `_first_run_setup` (numbered pickers: machine and app set from `sysup.py choices`, desktop 1/2/3; `_pick_choice`). It stamps `first_run = "in-progress"` first and the date
  (`sysup.py first-run done`) only when nothing failed (2026-12-09); an in-progress one is resumed from the
  menu's Setup row without asking again. While `_first_run_pending` (`sysup.py first-run`: no stamp and no dated `[once]`
  entry — dated entries = machine set up before the stamp existed), bare `sysup` in a terminal runs it
  instead of the menu (checked before the menu/help branch); Setup resumes it only while
  pending;
  repos (`_menu_repos`, 2026-11-26) = `sysup.py repos`: this PC's `[[repo]]` entries + the `github`
  account's non-archived repos (`gh repo list`), columns green tick (cloned), name, GitHub's description (2026-12-24, user; none there = left empty, never a guess), a mark means "clone it": this PC's `[[repo]]` entries that are not cloned start marked, everything else unmarked (2026-12-24, user; a folder without `.git` is not a clone). Save → `sysup.py select-repos` with the marks plus the cloned repos chosen before (`k` rows), so they stay chosen
  (account repos stored as `owner/name`, `write_plan` turns them into `git@github.com:owner/name.git`)
  then `--actions repos` (`clone_projects`). Save also stores every listed repo as `[select] repos_seen`:
  a `[[repo]]`
  entry not in it (added later) is cloned by `sources`/`repos` without a menu visit (new account repos need the menu: the plan
  never calls gh). Unmarking never deletes a clone. Profile screen
  (`_menu_profile`, dividers Software lists / GitHub + reports / Fingerprint, 2026-12-24, user): machine, apps (`_menu_choice`), desktop ticks (`_menu_desktops`, the last one stays) + change the GitHub account (`sysup.py account NAME`).
  One-time actions, Repos and Remove unlisted are one list, `_menu_pick` (2026-12-24, user: the same everywhere): rows `ID, display, preview, x = starts marked`,
  an empty ID is a category. Enter/Space/Tab on a category marks all of it, or unmarks it when all of it is marked (`_MENU_GROUP_KEY`); Enter on ▶ or r runs, Space never does.
  The main menu's rows stay independent.
  each choice runs as a child `bash sysup <args>` (`_menu_run`: own lock, recap,
  self-update); sysup then exits with that run's status (no return to the menu,
  2026-11-10). Status waits for a keypress, then back. Sub-screens: q/Esc = back.
  PC setup is gone (2026-12-14, user: nothing unique left). Setup opens `_menu_setup` (`fzf --multi` over
  `sysup.py menu IDS` = `setup_rows`: by category, only the steps never run pre-marked (2026-12-24, user; before, all of them); header rows `@CATEGORY` carry
  `LINE:ID …` in field 4, Enter/Tab there = `_MENU_GROUP_KEY` (fzf `--with-shell 'bash -c'`): select all, or deselect all when all
  are marked; Enter or Space marks, the top `▶ Run` row, Ctrl-R or r runs; Space also ticks main-menu options and desktops, never runs or opens a screen; a = all (multi pickers: every step, not the headers or the Run row (2026-12-23, user), again deselect-all; main menu: every activity + option, Dotfiles kept; desktops: all, again niri alone), every list wraps (`--cycle`), 2026-12-18; r runs in every picker, uninstall and save too, 2026-12-21, headers say `r: run`). Every other ID must be covered by a main-menu row, a test checks.
  Rows toggle in place (cursor stays, `start:pos`). `MENU_ORDER` (top-level array) is the only action ID list:
  `--actions` validates against it, fish completion reads it. Labels and
  descriptions live in `ACTIONS` in `sysup.py`; a test fails when an ID lacks
  an entry. `ONCE` is the list of one-time IDs.

## Actions and one-time steps

- **`--actions A,B`** runs exactly those action IDs (`MENU_ORDER`),
  no menu; unknown IDs die. `_record` also appends `name\tstate` to
  `SYSUP_RESULT_FILE` when set. Configure actions record `action:<id> ok` via
  `_act`; `_stamp_once` (end of `bootstrap`) passes those IDs to
  `sysup.py once-done`, which stamps the one-time ones in `[once]`.
- **One-time actions** (`sysup --status`): `git-identity` (only if unset; defaults Viridjan / noreply),
  `github-login` (2026-12-18, user: asks once, `gh auth login --web --git-protocol ssh --scopes admin:public_key` + `gh auth setup-git`; skipped with `no-dev-logins`), `ssh-key` (ssh-keygen if missing, `gh ssh-key add` if not on GitHub),
  `fingerprint` (Bitwarden login and YubiKey PIN removed 2026-12-24, user: nothing needs them; GitHub stays, `ssh-key` and pushes use it),
  `surface-secureboot` (feature `linux-surface`; only with Secure Boot on:
  installs `linux-surface-secureboot-mok`). Each is ok when already done, and
  warns (so it is not stamped) when it needs a terminal or a device. The DMS
  init step is covered by stow-symlinks + dms-import; gamescope and maintenance hints were dropped.

## Recap, questions and fixes

- **Results at the end (2026-12-14, user).** `check()` holds all output in a file (`_hold_reports`), only `info` lines show live;
  then plan (terminal runs; `_send_report` cuts it from the public report), reports, questions (fixes, app review), `_show_status` (`--status`, also cut from the report), recap. A prompt inside a `--check` check would be invisible.
- **Post-run fixes + update check (2026-11-07).** Problems with a known fix are
  queued (`_queue_fix kind payload`) and offered one by one before the recap (2026-12-14, user: results last) by
  `_offer_fixes` (terminal stdin only; never `--yes`, timer, or an
  aborted run): stow conflict (identical → link; differs → diff, repo/live wins,
  backups in `$STAMP_DIR/fix-backup-*`), unlisted package (`sysup.py add`
  apps|all-apps|machine|local|ignore), install conflict (`_conflict_names`
  → `-Rdd` + retry), failed AUR build (log in `$STAMP_DIR/paru-fail.log`,
  retry), pending pacnew. Unlisted apps (2026-12-22, user: one list for keep or uninstall) are not a fix of their own:
  `_offer_fixes` hands them to the app review (`_UNLISTED_NEW`), where they come first, marked "new". Listing an app in an app set or machine file is `sysup --pkg`. To be asked
  again about an ignored app, delete it from `[ignored]` in `~/.config/sysup/config.toml`. Exit status is unchanged by fixes. New kind =
  `_fix_<kind>` + a `_queue_fix` call; prompts inside a `while read` loop must
  read the loop from another fd. Before any run with a terminal,
  `_check_repo_current` fetches — bare `sysup` (menu) does it before the menu opens (`_menu_main`), then exports `SYSUP_SELF_UPDATED` so menu runs skip it; if behind upstream it pulls without asking (`--ff-only`; diverged → `pull --rebase --autostash`, with a fallback git identity on a fresh machine (2026-12-08, Plancia's pull asked for a merge); untracked files in the pull's way are removed when identical to upstream, else moved to `$STAMP_DIR/pull-moved-<time>/` (`_pull_clear_untracked`: `--autostash` skips untracked files), a `build-times.tsv`-only conflict takes upstream's copy or deletion (`_pull_rebase`), any other conflict aborts the rebase and warns with git's first error line (2026-12-18), then asks to force the pull (`_offer_force_pull`, also when files are left unmerged, even with nothing to pull: local commits → branch `sysup-backup-<time>`, changed + untracked files copied to `$STAMP_DIR/force-pull-<time>/`, `reset --hard @{u}`; a `.git` that can't reset is swapped for a fresh clone's, never the whole folder: ignored files hold credentials and app state), declined = continues; a conflicting autostash pop, which git reports as success, stops the run, 2026-12-12) +
  `exec` relaunch (before the lock; `SYSUP_SELF_UPDATED` stops loops).
- **Small guards (2026-12-14).** `_warn_reboot` (in `print_recap`): the running kernel's `/usr/lib/modules` dir is gone → "reboot needed".
  `_warn_unused_options`: names modifiers that do nothing with the chosen action. `setup_git_identity` suggests the owner's name only
  with app sets `viridjan*`; left empty = skipped, offered again.
- **Exit status is meaningful.** Phases record ok/fail/skip; `print_recap`
  prints the table and returns non-zero if anything failed. Same layout for every
  command (2026-12-07): rows without `phase:`/`action:` prefixes, unselected phases
  omitted, a phase row only when the phase recorded nothing itself, then the warnings, all under one "Report" title
  (2026-12-14, user: no "Results"; "Report" and no totals line after it, 2026-12-22, user). The Report opens with a check's status (`_RECAP_STATUS`; in a menu run the
  check child writes a `T` line, so the status comes after every step's output, not between the check and the update): `status_lines`
  in sysup.py (`status --no-once`) = "this PC" table (machine, apps, desktop, dotfiles; features wrapped under it, explained as
  extra steps) and the dotset backups. Then one table, "actions (sysup --actions ID):" (`_report_rows`, 2026-12-23, user: no
  Status / End of status lines, one-time actions and steps merged in the one-time actions' columns): `sysup.py report-rows`
  gives every step's text (`ABOUT` and `about()`: what it is on this PC, with the Ollama version and models, the keyboard layout
  or the path that lists the plugins; 2026-12-28, user; no names or keys, the table goes online) and the one-time states; rows sort by date, this run's steps last in their order, never run and
  skipped at the end; a one-time action that ran as a step shows once. Then the warnings. `_send_report` cuts the "this PC:"
  and "dotset backups " blocks (each up to its blank line); the table stays in the online report. Without a status, the table
  has only the run's steps and the Report ends with "one-time steps not done yet: …" (`sysup.py setup` rows "never run"), 2026-12-22, user. After a menu run of several steps the warnings are grouped under the step they came from ("from sysup --check --deep:"; `S` lines in the recap file; 2026-12-22, user: only the check sends a report, so its count can be lower than the screen's). Unexpected phase
  failures abort and print a recap through the runtime ERR trap. Never wrap
  the phase invocation in `if` or `||`: that disables errexit for the whole
  call tree, allowing failed keyring operations to be stamped successful.
  Recoverable failures must be handled and recorded at their call sites.

## Output style

- Warnings and errors are one short sentence (2026-12-23, user, after explaining themselves at length on 2026-12-22): what
  happened; what it means for this PC. No commands or instructions in them: the step's own output, a table or a fix
  offered at the end does that. Model: "17 running program(s) still use the old version of libraries this upgrade
  replaced; the update reaches them only after a restart." Full-upgrade failures get a short hint per known cause
  (`_upgrade_hint`: password timeout, AUR build, missing AUR dependency, unsatisfiable dependencies, missing package,
  file already on disk, signature); new causes from the reports get a case there.
- Action labels (`ACTIONS` in `sysup.py`: the Report, Setup, `--help-actions`) start lowercase; names keep their capitals (GitHub, DMS, SSH) (2026-12-23, user).
- Output (2026-12-18, user): repeated `already installed / already connected to AI / skipped / up to date` lines go through `_ok_list LABEL ITEM` and print as one table (one item: one line) at the next section, the recap or the exit (`_ok_flush`); `_ok_items LABEL ITEM…` prints one item on its line, more as a table (2026-12-24, user): sorted by length and filled downwards, so each column is only as wide as its own names (`_cols`; 2026-12-29, user). End-of-run questions (`_ask`) and the app review list count down 30 s (2026-12-24, user) (`_ASK_SECS`, 2026-12-22, user): no answer = skip, and the questions after it are skipped too. Enter prints the default it stands for (`n` for `[y/N]`); a refused fix says `skipped` on the question's row (`_ASK_NO`), and a finished menu step prints no "done" (2026-12-29, user). The count stays on one row: without room after the question it gets its own row (2026-12-23, user). A menu run queues each step's ntfy report (`SYSUP_REPORT_QUEUE`) and sends them after the last step.
- A quiet check is one row (2026-12-27, user): `step TASK` prints `==> TASK...`, `step_ok RESULT` turns the same row into
  `==> TASK: RESULT`. If a warning or a list comes in between (`_step_end`; call it before a raw `echo`), the row stays and the
  result gets its own. Also two rows without a terminal, in the window, and when the row would wrap. Not for steps whose
  commands print (git): those keep `info` and `ok`. Every step says it finished (2026-12-28, user): packages, flatpaks, dotfiles, the upgrade and
  end with their counts, services with "done" (2026-12-29, user) (`_step_done FAILED RESULT`: a note instead of the green row after a failure).
- The terminal gets less than the log (2026-12-28, user; a 498-row update shows about 80): `compact.py` sits behind the log tee
  (`tee LOG | compact.py`) and passes everything unchanged except what comes between two marks (`_mark`, an escape
  terminals ignore; `_clean_log` drops it). `_compact CMD` (every `_paru` and pacman install or removal): the package table, the
  download size and one result row; an AUR build is `==> Building NAME: done (TIME)`; one live row shows what runs now. Only known
  noise is dropped: errors, warnings, post-install messages and unknown rows stay, a failed build prints its last 20 rows, and a row
  left open for half a second (a password question) is shown. The `already …` tables are white and 8 spaces in (2026-12-28, user), with their items (2026-12-29, user; for a day only
  their number). A step left out says so in its place, with the reason: `==> Rating mirrors: skipped (done < 30 days ago)` (`_skip`, no list; 2026-12-28, user). If the filter fails, `cat` takes over. Not in the window
  and not without a terminal. New pacman or paru call: put `_compact` before it.
  A row `step` left open (`==> Upgrading existing packages...`) stays open when the run shows nothing, so `step_ok` still finishes it.
  It writes every newline as `\r\n`: `script` keeps the terminal raw while paru runs, where a bare `\n` draws a staircase (2026-12-28).
- An answered question can turn into its result: `_ask_ok` instead of `ok` right after `_ask` ("deleted: ~/.cache/x (36 MB)",
  2026-12-28, user). Only when nothing else was printed in between.
- Colours (2026-12-18, user; `NO_COLOR` set = none, the tests set it): an `ok "task: items"` line has the task green and the items in the normal colour; marks exactly as makepkg prints them (`/usr/share/makepkg/util/message.sh`; 2026-12-20, user: sysup like the builds it runs; sysup, vjsurface, sysup.py), the text after them plain (2026-12-23, user: not bold; only the `▶` banner is bold, and headings like `dotset backups` and `actions` are plain): green `==>` = a step starts (`info`, the only output live during a check), blue `  ->` = note, no action (`note`), blue `::` = a question (`_confirm`, `_ask`, read prompts), yellow `==> WARNING:` = warning (`warn`, recap), red `==> ERROR:` = failed (`_failw`: recap row only, not also a warning) or fatal (`die`), green task = done (`ok`). One heading style (`_banner`, 2026-12-20, user): one bold `▶ title` line, no rules above/below; a block that runs an action is titled with its command (`▶ sysup --update`, `▶ sysup --actions optimize`, phases `▶ sysup --actions install`; configure = `▶ Configure`); colour = meaning (cyan section/question, blue run title, green/yellow/red recap).
