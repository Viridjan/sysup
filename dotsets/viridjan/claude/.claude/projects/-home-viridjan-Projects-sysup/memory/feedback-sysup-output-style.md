---
name: feedback-sysup-output-style
description: sysup terminal output rules from 2026-12-18 — colours, grouped lines, column lists, one recap, reports and questions at the end
metadata:
  type: feedback
---

User rules for sysup output (2026-12-18, all implemented):
- Colours, one meaning each: bold blue `==>` step starts, blue `  ->` note (no action), green done, yellow `[!]` warning, red `[✗]` failed/fatal, cyan sections + questions. In a green `task: items` line only the task is green; items in the normal colour.
- Fewer lines: same-kind lines join (`already installed: a, b`, `launchers removed: N game(s), M stale app(s)`); long lists print as columns sized to the terminal, not one wrapped line; progress spam (fwupdmgr `Downloading…: N%`) becomes one summary line, "pacman aesthetic".
- Several ticked menu steps → ONE Warnings / Errors section after the last; ntfy reports (= desktop notifications) only after the whole run.
- End-of-run questions get a visible countdown; silence = skip.
- Menu keys: Space ticks like Enter (never runs/opens), r runs.

**Why:** the user reads the output and finds noise, misplaced colours and mid-run notifications ugly.
**How to apply:** new output goes through `info`/`note`/`ok`/`warn`/`_failw`, `_ok_list`/`_ok_items` for repeated or long lists; never a line per item. Extends [[feedback-uniform-output]].
