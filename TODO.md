# TODO

Numbers never change and are never reused: a new task takes the next one, a new step the next letter. Next free number: 17.
When a task is added or closed, update the index too.

## Index

| Section | Open tasks |
|---|---|
| [Surface and Plancia](#surface-and-plancia) | **1** sysup window at login · **2** dropped Dux plugins · **3** Plancia's forced pull · **4** Dux Calendar sign-in · **5** WhatsApp link · **6** try the sysup window · **7** Spotify off the Surface · **15** VSCodium off the Surface |
| [Desktop](#desktop) | **8** new apps of 26 December · **9** settings of moved apps · **10** graphics card riser · **16** Voxtype dictation |
| [Once Plancia has updated](#once-plancia-has-run-sysup---update-too-the-surface-did-2026-12-23) | **11** one-time moves · **12** history backup |
| [GitHub](#github) | **13** support ticket · **14** leave GitHub |

## Surface and Plancia

- [ ] **1.** Both: after the next `sysup --update`, log in again and check that the sysup window opens, on Plancia in Plasma too (2026-12-26, user)
- [ ] **2.** Both: uninstall the Dux plugins dropped 2026-12-26 (user): `for p in chineseCalendar amdGpuMonitor systemMonitorPlus claudeCodeUsage niriDS; do dms plugins uninstall $p; done`
- [ ] **3.** Plancia: the git history was replaced (2026-12-21; the Surface updated 2026-12-23): run `sysup --update` in a terminal and accept the forced pull; don't
      push from there before. Then `git -C ~/Projects/sysup config user.email viridjan@users.noreply.github.com`.
- [ ] **4.** Plancia: sign in to Dux Calendar once (2026-11-10): `dcal account add google` (browser sign-in), then check that
      `dcal account list` shows `ok`.
- [ ] **5.** Plancia: link WhatsApp again after the update that replaces WhatSie with its Flatpak (2026-12-24; the Surface did, 2026-12-25).
- [ ] **6.** Plancia: after its next `sysup --update`, open **sysup** from the launcher and try System check, Upgrade + install and Cleanup space once with the person who uses it (2026-12-26, user).
- [ ] **7.** Surface: uninstall Spotify when `sysup --update` offers it as an unlisted app (2026-12-26, user). The same run installs Spotifast (2026-12-28, user): log in to it once.
- [ ] **15.** Surface: VSCodium was removed (2026-12-28, user).
  - [ ] **15a.** Run `sysup --update` there and accept uninstalling `vscodium`; it installs Zed instead: check that a text file opens in it
  - [ ] **15b.** Delete what is left there: `~/Projects/sysup/dotsets/viridjan/VSCodium` and `~/.vscode-oss`
  - [ ] **15c.** Then remove from the repo the `[codium]` support, the `VSCodium` entry in `STOW_APP` and its `.gitignore` lines

## Desktop

- [ ] **8.** New on 2026-12-26 (user):
  - [ ] **8a.** `translate-shell` and Whisper are installed: try `>it good morning` in the launcher and `whisper --help`
  - [ ] **8b.** Strata: `strata launch` with Qwen4-35B-A3B Compact (28 GB), check that the RX 6700 XT works and compare the speed with ollama ([ai-tools](docs/ai-tools.md))
  - [ ] **8c.** caveman-code: ask its local model something (its config now names `qwen4`, the model sysup pulls)
  - [ ] **8d.** DankChat: link Telegram and WhatsApp by QR under **Accounts** ([dms](docs/dms.md))
  - [ ] **8e.** Spotifast, Dux Music, GridCraft: change one setting in each and check that it stays and `git diff` shows it
  - [ ] **8f.** Delete `~/.local/state/dots/stow-new-apps-20261226` (their folders before the move) once that works
- [ ] **9.** Settings of the apps whose source moved (2026-12-24, user; all eight are swapped on the desktop):
  - [ ] **9a.** WhatSie (AUR to Flatpak): link WhatsApp again by hand, then check zoom and spell check
  - [ ] **9b.** PDFCraft, PhotoCraft, WordCraft, Dux Calendar, Dux Edit, Dux Search (`-bin` to the CachyOS package, same folders): open each
        once and check that its settings and accounts are there; WordCraft went back from 0.22.0 to 0.21.0
  - [ ] **9c.** Log out once: the login screen's package (`dux-greeter`) was replaced; check its theme
  - [ ] **9d.** Decide whether App sources should copy settings itself when an app moves to or from a Flatpak (never logins, user)
- [ ] **10.** GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16 (root port
      `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8, test the card
      straight in the slot (16 there = riser fault). Check: `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`.
      x8 costs ~1-2%, fine to leave.
- [ ] **16.** Voxtype, dictation with Mod+S (2026-12-29, user; [ai-tools](docs/ai-tools.md)):
  - [ ] **16a.** `sysup --update` installs it
  - [ ] **16b.** `voxtype setup --download --model large-v3-turbo` (1.6 GB), `sudo voxtype setup gpu --enable`, then `systemctl --user restart voxtype`
  - [ ] **16c.** Mod+S, "perché è così", Mod+S in Zed, Obsidian and the browser, then the same in English; afterwards no `voxtype` process holds graphics memory

## Once Plancia has run `sysup --update` too (the Surface did, 2026-12-23)

- [ ] **11.** Remove the one-time moves from `scripts/.local/bin/sysup`. Not before: an older sysup stops at a pull that deletes
      a file with local edits.
  - [ ] **11a.** `build-times.tsv` in the repo, its `.gitattributes` line and `_move_build_times`
  - [ ] **11b.** `_move_dms_config`, the `DankMaterialShell` plugins.lock.json checkout line and the test of the move
- [ ] **12.** Delete `~/sysup-history-backup-20261221` on the desktop, once the Support ticket below is closed too.

## GitHub

- [ ] **13.** Support ticket 5187844 (2026-12-21, https://support.github.com/ticket/5187844): purge the old commits of sysup and
      its wiki. 2026-12-23: the repo's old commit is gone (`gh api repos/Viridjan/sysup/commits/c357cca7fe170074bdea9253eee197561b2461b2`
      answers 422); the wiki's is not (`git fetch` of `33f3b11b560599be861f01b816af667ebfd7d8a7` from sysup.wiki.git still works).
      When that fetch fails too, the ticket is done.
- [ ] **14.** Leave GitHub: self-host Forgejo at home (2026-12-22, user; [working-rules](docs/working-rules.md)).
  - [ ] **14a.** An always-on machine the Surface and Plancia can reach from outside
  - [ ] **14b.** `install.sh`'s download address
  - [ ] **14c.** The `gh` steps (github-login, ssh-key) on Forgejo's API
  - [ ] **14d.** The wiki rebuilt there (user): a Forgejo Actions runner running `.github/build-wiki.py` into the Forgejo wiki
  - [ ] **14e.** A one-time switch of the repo address on every PC
  - [ ] **14f.** Delete the GitHub repo last, after the Support ticket
