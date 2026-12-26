# TODO

## Surface and Plancia

- [ ] Both: after the next `sysup --update`, log in again and check that the sysup window opens, on Plancia in Plasma too (2026-12-26, user)
- [ ] Both: uninstall the Dux plugins dropped 2026-12-26 (user): `for p in chineseCalendar amdGpuMonitor systemMonitorPlus claudeCodeUsage niriDS; do dms plugins uninstall $p; done`
- [ ] Plancia: the git history was replaced (2026-12-21; the Surface updated 2026-12-23): run `sysup --update` in a terminal and accept the forced pull; don't
      push from there before. Then `git -C ~/Projects/sysup config user.email viridjan@users.noreply.github.com`.
- [ ] Plancia: sign in to Dux Calendar once (2026-11-10): `dcal account add google` (browser sign-in), then check that
      `dcal account list` shows `ok`.
- [ ] Plancia: link WhatsApp again after the update that replaces WhatSie with its Flatpak (2026-12-24; the Surface did, 2026-12-25).
- [ ] Plancia: after its next `sysup --update`, open **sysup** from the launcher and try System check, Upgrade + install and Cleanup space once with the person who uses it (2026-12-26, user).
- [ ] Surface: uninstall Spotify when `sysup --update` offers it as an unlisted app (2026-12-26, user).

## Desktop

- [ ] New on 2026-12-26 (user):
  - [ ] `sysup --update` installs `translate-shell` and Whisper; then try `>it good morning` in the launcher and `whisper --help`
  - [ ] Strata: `strata launch` with Qwen4-35B-A3B Compact (11.5 GB), check that the RX 6700 XT works and compare the speed with ollama ([ai-tools](docs/ai-tools.md))
  - [ ] caveman-code: ask its local model something (its config now names `qwen3.5`, the model sysup pulls)
  - [ ] DankChat: link Telegram and WhatsApp by QR under **Accounts** ([dms](docs/dms.md))
  - [ ] Aquilum, Spotifast, Dux Music, GridCraft: change one setting in each and check that it stays and `git diff` shows it
  - [ ] Delete `~/.local/state/dots/stow-new-apps-20261226` (their folders before the move) once that works
- [ ] Settings of the apps whose source moved (2026-12-24, user; all eight are swapped on the desktop):
  - [ ] WhatSie (AUR to Flatpak): link WhatsApp again by hand, then check zoom and spell check
  - [ ] PDFCraft, PhotoCraft, WordCraft, Dux Calendar, Dux Edit, Dux Search (`-bin` to the CachyOS package, same folders): open each
        once and check that its settings and accounts are there; WordCraft went back from 0.22.0 to 0.21.0
  - [ ] Log out once: the login screen's package (`dux-greeter`) was replaced; check its theme
  - [ ] Decide whether App sources should copy settings itself when an app moves to or from a Flatpak (never logins, user)
- [ ] GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16 (root port
      `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8, test the card
      straight in the slot (16 there = riser fault). Check: `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`.
      x8 costs ~1-2%, fine to leave.

## Once Plancia has run `sysup --update` too (the Surface did, 2026-12-23)

- [ ] Remove the one-time moves from `scripts/.local/bin/sysup`. Not before: an older sysup stops at a pull that deletes
      a file with local edits.
  - [ ] `build-times.tsv` in the repo, its `.gitattributes` line and `_move_build_times`
  - [ ] `_move_dms_config`, the `DankMaterialShell` plugins.lock.json checkout line and the test of the move
- [ ] Delete `~/sysup-history-backup-20261221` on the desktop, once the Support ticket below is closed too.

## GitHub

- [ ] Support ticket 5187844 (2026-12-21, https://support.github.com/ticket/5187844): purge the old commits of sysup and
      its wiki. 2026-12-23: the repo's old commit is gone (`gh api repos/Viridjan/sysup/commits/c357cca7fe170074bdea9253eee197561b2461b2`
      answers 422); the wiki's is not (`git fetch` of `33f3b11b560599be861f01b816af667ebfd7d8a7` from sysup.wiki.git still works).
      When that fetch fails too, the ticket is done.
- [ ] Leave GitHub: self-host Forgejo at home (2026-12-22, user; [working-rules](docs/working-rules.md)).
  - [ ] An always-on machine the Surface and Plancia can reach from outside
  - [ ] `install.sh`'s download address
  - [ ] The `gh` steps (github-login, ssh-key) on Forgejo's API
  - [ ] The wiki rebuilt there (user): a Forgejo Actions runner running `.github/build-wiki.py` into the Forgejo wiki
  - [ ] A one-time switch of the repo address on every PC
  - [ ] Delete the GitHub repo last, after the Support ticket
