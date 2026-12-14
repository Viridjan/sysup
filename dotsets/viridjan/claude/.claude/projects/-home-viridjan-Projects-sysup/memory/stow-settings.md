---
name: stow-settings
description: 2026-12-14 "Stow settings" = adopt + save DMS + online report in one menu option; must run before the repo version is applied
metadata:
  type: project
---

The user wanted one menu option (under Dotfiles) that saves a PC's settings into the repo and sends a report online, to read
it on the desktop and update the repo from there. Menu position and run order are separate things: it is shown under
Dotfiles, but runs before check, update and links, because applying the repo first would defeat the purpose.
"Clean launchers" is also under Dotfiles and on by default. "Upload to GitHub" is an option there too. "PC setup" (was "Advanced actions") was removed at user request; its one-time steps are three list screens below Dotfiles (System setup, App setup, Accounts + keys).

**Why:** the other PCs can't push (Plancia has no GitHub login); their settings were overwritten by updates.
**How to apply:** when a "sysup settings of X" report arrives, read the diff in `~/.local/state/dots/reports/`, show it and only
put it into the repo when the user says so (public topic, anyone can post). Never add a step that applies repo files before
`_stow_first`. See [[feedback-stow-repo-wins]], [[failure-reports-kde]], [[app-review]].
