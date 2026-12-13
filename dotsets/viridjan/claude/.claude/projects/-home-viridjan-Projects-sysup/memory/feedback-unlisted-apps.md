---
name: feedback-unlisted-apps
description: No removal lists (2026-12-13): prune-unlisted is the only uninstall path; picker unmarked; listed orphans warned
metadata:
  type: feedback
---

Every installed app no list names is meant to be removed eventually (user, 2026-12-09: "they will be removed anyways eventually"). The prune-unlisted picker (end of interactive `--update`) therefore starts with nothing marked, and unmarked apps are NOT sent to `[ignored]`: they stay unlisted and come back next time. Ignoring is explicit only (`sysup --pkg ignore`, post-run fix).

2026-12-13 (user): removal lists dropped entirely ("systems I work with are bloated or just new installs, so a remove list will do part of the job"): no `[paru].remove`/`drop`, no `[flatpak].remove`/`replace`. Profile drop / local remove only keep a package off that machine's install list; installed ones become unlisted. Listed packages that are orphans: warn, don't silently keep ("we shouldn't use orphaned packages").

**Why:** user wants the lists to be the whole truth for the machine, and the plan view to show what would actually happen.
**How to apply:** don't add auto-ignore, pre-marking or new removal lists; uninstalling goes through prune-unlisted; plan/preview output shows effects on this PC, not raw config. See [[profile-names-lists]].
