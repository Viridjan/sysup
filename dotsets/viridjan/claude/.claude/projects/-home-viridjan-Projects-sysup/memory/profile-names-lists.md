---
name: profile-names-lists
description: PC = machine + app set + desktop(s) (2026-12-14); machines vj_desktop, vj_surface, plancia; app sets viridjan, viridjan_light, plancia; Plancia no GitHub/Claude logins
metadata:
  type: project
---

- 2026-12-14 (user): three separate choices per PC. Machine = only what the hardware needs; app set = the user's wishes;
  desktop = niri, kde or both. `viridjan` (desktop) and `viridjan_light` (Surface) stay separate files; no "common"
  app list: repeat an app in every set that wants it. Steam and gaming tools are on every PC (`packages.toml`).
  `surface` renamed `vj_surface`. KDE alone is supported but untested on a real PC (TODO.md).
- Profile `desktop` renamed `vj_desktop` (user); hostname set to `vj-desktop` by sysup (`set_hostname`;
  "_" invalid in hostnames). `PROFILE_RENAMES` migrates local configs; the temporary
  symlink `dotsets/viridjan/desktop` was deleted 2026-12-13 (desktop relinked, hostname set).
- Plancia: never logged in to GitHub or Claude (user) → feature `no-dev-logins`; don't suggest gh/ssh/claude
  logins there. Secure Boot stays off (user) → feature `no-secure-boot`; never suggest enabling it.
- Unlisted packages are sorted into shared lists, not local ignores: installer base system → `[paru].keep`,
  hardware → `profiles/`, apps → `apps/` (every set that wants it). `drop` lists are gone. The Surface's local
  [ignored] was emptied 2026-12-08.

**Why:** user asked to put every unlisted app "in all lists where needed" and to automate the rename.
**How to apply:** new unlisted package in a report → classify into keep / machine / app set, not ignore. See
[[feedback-one-app-per-scope]], [[plancia-first-run]].
