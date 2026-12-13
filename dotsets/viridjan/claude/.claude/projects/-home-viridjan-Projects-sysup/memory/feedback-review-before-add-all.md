---
name: review-before-add-all
description: Public repo + folded app config dirs - check untracked and -a files before committing; VSCodium/User/History held the user's paper drafts
metadata:
  type: feedback
---

Apps write straight into this public repo through folded links. On 2026-12-13 `git add -A` would have published drafts
of the user's paper from `VSCodium/User/History` (now ignored), and an earlier `git commit -a` had swept in VSCodium state.

**Why:** every push is public, and history rewrites are off-limits without a backup.
**How to apply:** read `git status` first and commit named paths; never `commit -a` while VSCodium state is dirty.
See [[feedback-gitignore-policy]].
