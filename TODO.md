# TODO

Numbers are topic.task.step: **1.03.a** is topic 1, task 03, step a. A new task takes the next number in its topic, a new step the next
letter in its task, a new topic the next topic number. Numbers never change and are never reused (renumbered once, 2026-12-29, user).
When a task is added or closed, update the index too.

## Index

| Section | Open tasks |
|---|---|
| [1. Surface and Plancia](#1-surface-and-plancia) | **1.01** sysup window at login · **1.02** dropped Dux plugins · **1.03** Plancia's forced pull · **1.04** Dux Calendar sign-in · **1.05** WhatsApp link · **1.06** try the sysup window · **1.07** Spotify off the Surface · **1.08** VSCodium off the Surface |
| [2. Desktop](#2-desktop) | **2.01** new apps of 26 December · **2.02** settings of moved apps · **2.03** graphics card riser · **2.04** Voxtype dictation |
| [3. Once Plancia has updated](#3-once-plancia-has-run-sysup---update-too-the-surface-did-2026-12-23) | **3.01** one-time moves · **3.02** history backup |
| [4. GitHub](#4-github) | **4.01** support ticket · **4.02** leave GitHub |

## 1. Surface and Plancia

- [ ] **1.01** Both: after the next `sysup --update`, log in again and check that the sysup window opens, on Plancia in Plasma too (2026-12-26, user)
- [ ] **1.02** Both: uninstall the Dux plugins dropped 2026-12-26 (user): `for p in chineseCalendar amdGpuMonitor systemMonitorPlus claudeCodeUsage niriDS; do dms plugins uninstall $p; done`
- [ ] **1.03** Plancia: the git history was replaced (2026-12-21; the Surface updated 2026-12-23): run `sysup --update` in a terminal and accept the forced pull; don't
      push from there before. Then `git -C ~/Projects/sysup config user.email viridjan@users.noreply.github.com`.
- [ ] **1.04** Plancia: sign in to Dux Calendar once (2026-11-10): `dcal account add google` (browser sign-in), then check that
      `dcal account list` shows `ok`.
- [ ] **1.05** Plancia: link WhatsApp again after the update that replaces WhatSie with its Flatpak (2026-12-24; the Surface did, 2026-12-25).
- [ ] **1.06** Plancia: after its next `sysup --update`, open **sysup** from the launcher and try System check, Upgrade + install and Cleanup space once with the person who uses it (2026-12-26, user).
- [ ] **1.07** Surface: uninstall Spotify when `sysup --update` offers it as an unlisted app (2026-12-26, user). The same run installs Spotifast (2026-12-28, user): log in to it once.
- [ ] **1.08** Surface: VSCodium was removed (2026-12-28, user).
  - [ ] **1.08.a** Run `sysup --update` there and accept uninstalling `vscodium`; it installs Zed instead: check that a text file opens in it
  - [ ] **1.08.b** Delete what is left there: `~/Projects/sysup/dotsets/viridjan/VSCodium` and `~/.vscode-oss`
  - [ ] **1.08.c** Then remove from the repo the `[codium]` support, the `VSCodium` entry in `STOW_APP` and its `.gitignore` lines

## 2. Desktop

- [ ] **2.01** New on 2026-12-26 (user):
  - [ ] **2.01.a** `translate-shell` and Whisper are installed: try `>it good morning` in the launcher and `whisper --help`
  - [ ] **2.01.b** Strata: `strata launch` with Qwen4-35B-A3B Compact (28 GB), check that the RX 6700 XT works and compare the speed with ollama ([ai-tools](docs/ai-tools.md))
  - [ ] **2.01.c** caveman-code: ask its local model something (its config now names `qwen4`, the model sysup pulls)
  - [ ] **2.01.d** DankChat: link Telegram and WhatsApp by QR under **Accounts** ([dms](docs/dms.md))
  - [ ] **2.01.e** Spotifast, Dux Music, GridCraft: change one setting in each and check that it stays and `git diff` shows it
  - [ ] **2.01.f** Delete `~/.local/state/dots/stow-new-apps-20261226` (their folders before the move) once that works
- [ ] **2.02** Settings of the apps whose source moved (2026-12-24, user; all eight are swapped on the desktop):
  - [ ] **2.02.a** WhatSie (AUR to Flatpak): link WhatsApp again by hand, then check zoom and spell check
  - [ ] **2.02.b** PDFCraft, PhotoCraft, WordCraft, Dux Calendar, Dux Edit, Dux Search (`-bin` to the CachyOS package, same folders): open each
        once and check that its settings and accounts are there; WordCraft went back from 0.22.0 to 0.21.0
  - [ ] **2.02.c** Log out once: the login screen's package (`dux-greeter`) was replaced; check its theme
  - [ ] **2.02.d** Decide whether App sources should copy settings itself when an app moves to or from a Flatpak (never logins, user)
- [ ] **2.03** GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16 (root port
      `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8, test the card
      straight in the slot (16 there = riser fault). Check: `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`.
      x8 costs ~1-2%, fine to leave.
- [ ] **2.04** Voxtype, dictation with Mod+S (2026-12-29, user; [ai-tools](docs/ai-tools.md)):
  - [ ] **2.04.a** `sysup --update` installs it
  - [ ] **2.04.b** `voxtype setup --download --model large-v3-turbo` (1.6 GB), `sudo voxtype setup gpu --enable`, then `systemctl --user restart voxtype`
  - [ ] **2.04.c** Mod+S, "perché è così", Mod+S in Zed, Obsidian and the browser, then the same in English; afterwards no `voxtype` process holds graphics memory

## 3. Once Plancia has run `sysup --update` too (the Surface did, 2026-12-23)

- [ ] **3.01** Remove the one-time moves from `scripts/.local/bin/sysup`. Not before: an older sysup stops at a pull that deletes
      a file with local edits.
  - [ ] **3.01.a** `build-times.tsv` in the repo, its `.gitattributes` line and `_move_build_times`
  - [ ] **3.01.b** `_move_dms_config`, the `DankMaterialShell` plugins.lock.json checkout line and the test of the move
- [ ] **3.02** Delete `~/sysup-history-backup-20261221` on the desktop, once the Support ticket below is closed too.

## 4. GitHub

- [ ] **4.01** Support ticket 5187844 (2026-12-21, https://support.github.com/ticket/5187844): purge the old commits of sysup and
      its wiki. 2026-12-23: the repo's old commit is gone (`gh api repos/Viridjan/sysup/commits/c357cca7fe170074bdea9253eee197561b2461b2`
      answers 422); the wiki's is not (`git fetch` of `33f3b11b560599be861f01b816af667ebfd7d8a7` from sysup.wiki.git still works).
      When that fetch fails too, the ticket is done.
- [ ] **4.02** Leave GitHub: self-host Forgejo at home (2026-12-22, user; [working-rules](docs/working-rules.md)).
  - [ ] **4.02.a** An always-on machine the Surface and Plancia can reach from outside
  - [ ] **4.02.b** `install.sh`'s download address
  - [ ] **4.02.c** The `gh` steps (github-login, ssh-key) on Forgejo's API
  - [ ] **4.02.d** The wiki rebuilt there (user): a Forgejo Actions runner running `.github/build-wiki.py` into the Forgejo wiki
  - [ ] **4.02.e** A one-time switch of the repo address on every PC
  - [ ] **4.02.f** Delete the GitHub repo last, after the Support ticket
