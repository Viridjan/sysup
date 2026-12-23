# TODO

## Surface and Plancia

- [ ] The git history was replaced (2026-12-21): run `sysup --update` in a terminal and accept the forced pull; don't
      push from there before. Then `git -C ~/Projects/sysup config user.email viridjan@users.noreply.github.com`.
- [ ] Plancia: sign in to Dux Calendar once (2026-11-10): `dcal account add google` (browser sign-in), then check that
      `dcal account list` shows `ok`.

## Desktop

- [ ] GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16 (root port
      `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8, test the card
      straight in the slot (16 there = riser fault). Check: `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`.
      x8 costs ~1-2%, fine to leave.

## Once the Surface and Plancia have both run `sysup --update` (2026-12-22 or later)

- [ ] Remove the one-time moves from `scripts/.local/bin/sysup`. Not before: an older sysup stops at a pull that deletes
      a file with local edits.
  - [ ] `build-times.tsv` in the repo, its `.gitattributes` line and `_move_build_times`
  - [ ] `_move_dms_config`, the `DankMaterialShell` plugins.lock.json checkout line and the test of the move
- [ ] Delete the three files with personal data (already in `.gitignore`, 2026-12-23, user): `git rm --cached` of VSCodium's
      `Network Persistent State` and `machineid`, `git rm` of `dotsets/viridjan/gtk-3.0@plancia/.config/gtk-3.0/bookmarks`.
      Not before: until a PC runs the 2026-12-23 sysup, a pull that deletes a file it edited stops the run.
- [ ] Set the report address on the Surface and on Plancia: menu Profile > Report address, the desktop's address
      (`python3 -B ~/.local/lib/sysup/sysup.py report-url` there). Until then they send no reports (2026-12-23).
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
