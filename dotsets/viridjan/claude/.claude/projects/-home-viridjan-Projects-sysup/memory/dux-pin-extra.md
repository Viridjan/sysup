---
name: dux-pin-extra
description: dux-shell + dux-gop pinned to extra (2.2.0) on 2026-12-18 because cachyos-extra-v3 lagged at 2.1.2; remove when CachyOS catches up
metadata:
  type: project
---

2026-12-18 (user: "y"): `packages.toml` `[paru].pin` = `extra/dux-shell`, `extra/dux-gop`. cachyos-extra-v3 (first repo, wins) had 2.1.2 while extra had 2.2.0.

**Why:** the user wanted the new Dux Shell now; the cost is losing CachyOS's CPU-tuned builds of those two.
**How to apply:** when `pacman -Si dux-shell` shows cachyos-extra-v3 ≥ 2.2.0, drop both pins (and the CLAUDE.md "Pinned now" note). DMS = Dux Shell since the rename; search packages as `dux-*`. Related: [[go-pinned-extra]].
