---
name: feedback-compatibility
description: User doesn't require sysup to stay backward compatible, but must be told whenever a change breaks compatibility with other machines, old flags or old configs
metadata:
  type: feedback
---

2026-12-14 (user): "does the script keep retrocompatibility with the others? if not it's ok, just let me know when retrocompatibility is lost (remember this)".

**Why:** several machines (desktop, Surface, Plancia, friends) run the same repo at different ages; the user accepts breaks but not silent ones.
**How to apply:** with every sysup change, check old flags, action IDs, local config keys and a machine that is behind (self-pull, then relaunch with the same arguments). In the final report say "compatible" or name exactly what changed meaning. Don't add compatibility code just to avoid a break. See [[push-after-changes]], [[feedback-fixes-in-sysup]].
