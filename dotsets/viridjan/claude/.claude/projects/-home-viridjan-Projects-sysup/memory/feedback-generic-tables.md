---
name: feedback-generic-tables
description: sysup — per-app/package/repo special cases become TOML tables read by one generic loop (2026-12-15)
metadata:
  type: feedback
---
User asked (2026-12-15) to broaden every per-item special case in sysup, and approved all 7:
etc/ packages → root, `[mcp.<name>]`, managed-tools uninstall, `[restart.*]`, `[[ini]]` + `[mime]`,
`[input] not_joysticks`, `_REPO_KEYS` "KEYID [URL]" (surface key); then `[claude] plugins`, `[codex] skills`,
`[ollama] models`, `[docker] compose`, `check_kernel` for every PC. REA removed everywhere (`_no_rea` cleanup only).
LightRAG `dots` set indexes sysup code + TOML since 2026-12-15 (first index: timer, night of 2026-12-15).

**Why:** a new app/device/repo should need a TOML line, not new bash.

**How to apply:** before adding a `_<app>_something` function, check if an existing table covers it or
add a table (layers → sysup.py plan list → one loop in sysup). Machine-only data goes in the profile.
Tell the user what compatibility breaks ([[feedback-compatibility]]).
