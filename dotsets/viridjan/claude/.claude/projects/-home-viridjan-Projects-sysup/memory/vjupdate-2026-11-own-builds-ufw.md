---
name: vjupdate-2026-11-own-builds-ufw
description: "2026-11-01..03 vjupdate additions — projects.toml `build` (dux-player), [ufw].allow, AUR conflict swaps via --useask"
metadata:
  node_type: memory
  type: project
  originSessionId: 60db854a-0e54-4caf-9051-0350d88829db
  modified: 2026-11-03T18:46:15.380Z
---

- **Own software:** `projects.toml` `[[repo]]` may carry `build = "<cmd>"` → `project-builds.list` → `update_projects` (install + `--update`): ff-only pull, rebuild when HEAD ≠ `~/.local/state/dots/builds/<name>`, dirty tree skipped. Current user: dux-player. 7000bar (Rust music player) was the first; removed 2026-11-16, GitHub repo archived. Put new own-git software there, not in `.install-scripts.list`.
- **Build deps (2026-12-15):** a project build's tools are the projects.toml entry's `deps` (installed only where it is cloned, beat a local remove). dux-player broke twice on the Surface (ninja, then CLI11) because only the first missing tool was added: read the upstream packaging and list the whole set at once. User chose 2026-12-15: `dux-qt-base-bin` (prebuilt runtime) instead, so dux-player builds Go only; if a dux-player update needs a newer runtime than the AUR has, the build fails until the AUR catches up.
- **Firewall:** `[ufw] allow = [...]` (packages.toml/profiles) → `ufw_allow` at end of the services action; add-only. 2234/tcp for nicotine+ (re-added 2026-11-03).
- **AUR conflict swaps:** `_install_list` passes `--useask --ask=4`; without `--useask` paru refuses AUR conflicts under `--noconfirm`. Swapped greetd-dms-greeter-git → dux-greeter-git this way 2026-11-01. `install_all` returns 0 (recorded failures must not trip ERR trap).

Related: [[vjupdate-2026-10-27-cleanup]], [[feedback-fix-script-systematically]], [[working-with-codex-in-dots]].
