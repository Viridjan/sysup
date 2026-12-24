---
name: never-manage-logins
description: Never handle the user's logins or passwords (copy, move, enter, reset, store), and don't offer to
metadata:
  type: feedback
---

Never manage logins or passwords: no copying or moving of sessions, cookies, tokens, keyrings or app data folders that hold a login, no entering or resetting passwords. Don't offer it either.

**Why:** the user said so on 2026-12-24, when offered a copy of WhatSie's login into its Flatpak.

**How to apply:** when a task touches an app's login, leave that step to the user and say which step it is (e.g. "link WhatsApp again"). Tools and scripts written for the user don't copy logins either. See [[wiki-is-knowledge-base]] for where project facts go.
