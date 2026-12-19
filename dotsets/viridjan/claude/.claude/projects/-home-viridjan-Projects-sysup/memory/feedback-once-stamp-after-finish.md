---
name: feedback-once-stamp-after-finish
description: sysup one-time steps are stamped only after they finished successfully, never when they start
metadata:
  type: feedback
---

A one-time step in sysup writes its "done" stamp only after the command returned success, never before or while it runs.

**Why:** user, 2026-12-19: an interrupted run must not leave a step marked done that never finished (e.g. `chwd -a -f` in `_chwd_once`).

**How to apply:** stamp as the last line of the success branch; a failure or kill leaves no stamp, so the next `--update` retries. Recurring setup (services, optimize) belongs in plain `--update`, not in separate actions or boxes. See [[feedback-update-does-all]].
