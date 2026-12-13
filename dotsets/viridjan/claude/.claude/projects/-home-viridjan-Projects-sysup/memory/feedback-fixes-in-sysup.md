---
name: feedback-fixes-in-sysup
description: Fixes found in reports (sysup or Codex) go into sysup itself, not into manual commands for the user
metadata:
  type: feedback
---

User 2026-12-08, on Codex's optimization report from Plancia: "all the fix should be done by sysup".
Turn a finding into an idempotent sysup step (with a test), gated by profile feature when machine-specific,
instead of handing the user `sudo ...` lines. Manual steps only when sysup can't do them (browser sign-ins,
GUI-only settings).

User 2026-12-13, on the greetd permission fix: "remember this has to be replicated on every machine".
A fix must reach every machine through a plain `sysup --update`: hook it into a step that run includes
(e.g. `_upgrade_system`), not only into `services`/`configure` actions, which run only when picked.

**Why:** machines like Plancia are reached only through sysup runs and ntfy reports.
**How to apply:** e.g. `_nvidia_setup` (chwd + niri VRAM profile) runs on every install/update with feature
nvidia. See [[feedback-report-vs-log]], [[feedback-fix-script-systematically]].
