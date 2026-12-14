---
name: feedback-uniform-output
description: sysup output (Results recap) must look the same whatever command ran
metadata:
  type: feedback
---

User wants sysup's end-of-run output identical in layout for every command (`--update`, `--check`, `--actions`, first run, `--yes`). Done 2026-12-07 (6dbddb0): no `phase:`/`action:` prefixes, no "not selected" rows, one `N ok · N skipped · N failed · N warnings` line always.

**Why:** different commands printed different recap shapes (internal phase rows vs step names), confusing to read.
**How to apply:** new output paths go through `print_recap`/`_record`/`warn`; don't add per-command summary formats. Related: [[feedback-sync-report]].

2026-12-14 (user): System check runs every check first, then shows reports; questions come before the ending; every command ends with ONE section titled "Warnings / Errors" (steps, warnings, totals), no separate "Results". Nothing may print after it.
