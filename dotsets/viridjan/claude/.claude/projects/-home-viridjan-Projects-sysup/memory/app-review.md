---
name: app-review
description: 2026-12-14 app evaluator + review in System check; user wants marks "to remove" (off the install list) / "to keep" (fundamental, out of the scan); reports are never auto-applied
metadata:
  type: project
---

The user shaped the app evaluator over several rounds on 2026-12-14: first an action, then part of the health check, then best 10 / worst 10, finally a review after the full scan with two marks: **to remove** (leaves the install list) and **to keep** ("those apps are fundamental": out of the scan). Both lists are near the top of every report, so the user can edit the profiles by hand. "Check system health" and "Preview the current plan" became one menu entry, **System check**.

The user asked whether the desktop could apply received lists to the profiles automatically. Advised against: the ntfy topic is public, so a forged report would change every machine. Local marks on each machine replaced the idea.

**Why:** the user wants cleanup decisions made where the results are shown, not in a separate action.
**How to apply:** put new per-app decisions into this review, not a new action or menu row. Never let received reports change anything unattended. Marks are per machine; profile edits stay manual. System check never uninstalls anything (user): it names the marked apps and the PC in the ntfy notification; uninstalling happens in Upgrade + install. Cleaning is opt-in (`--clean`). Not yet seen: a full System check with its real report. See [[feedback-unlisted-apps]], [[failure-reports-kde]], [[feedback-update-does-all]].
