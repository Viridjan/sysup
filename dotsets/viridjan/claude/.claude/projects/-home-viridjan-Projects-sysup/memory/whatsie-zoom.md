---
name: whatsie-zoom
description: Whatsie's page zoom is the user's hand-set choice; sysup must not manage or reset it
metadata:
  type: feedback
---

2026-12-16: user set Whatsie's zoom by hand and said "keep it like this". sysup set `view/zoomFactor` 0.9 through
`[[ini]]` for a few minutes the same day; those entries were removed so the hand-set value stays
(`~/.config/org.keshavnrj.ubuntu/WhatSie.conf`, `[view] zoomFactor` / `zoomFactorMaximized`, written on Whatsie's exit).

2026-12-17: names missing in the chat list = window too narrow for WhatsApp Web, not zoom: fixed by the niri column
width (0.3 → 0.4 in config.kdl), zoom untouched. Narrow-layout problems → width first.

2026-12-18: still ugly at 0.4 (names missing at 1355 px too, so width wasn't it). User asked for a reset: Whatsie quit,
`WhatSie.conf` + `~/.cache/org.keshavnrj.ubuntu` (1.3 GB) moved to `~/.local/state/dots/whatsie-reset-2026-12-18-0224/`;
login data (`~/.local/share/org.keshavnrj.ubuntu`) kept. Zoom and spellcheck languages gone with it. Result not confirmed yet;
next step offered = reset the WebEngine profile too (logs WhatsApp out, QR again).

**Why:** the user tunes it per screen; an enforced value would overwrite theirs on every run.

**How to apply:** never add a Whatsie zoom setting to the TOML layers or change it live. If asked to change it, ask
whether to set it once by hand or for every PC. See [[feedback-generic-tables]].
