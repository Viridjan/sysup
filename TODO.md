# TODO

- [ ] Plancia: Dux Calendar is the calendar (2026-11-10). Sign in once:
      `dcal account add google` (browser sign-in), confirm `dcal account list` shows `ok`.
- [ ] Desktop: GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16
      (root port `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8,
      test the card straight in the slot (16 there = riser fault). Check:
      `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`. x8 costs ~1-2%, fine to leave.
- [ ] After the Surface and Plancia have both run `sysup --update` (2026-12-21 or later): delete `build-times.tsv` from
      the repo, its `.gitattributes` line and `_move_build_times`. Not before: the older sysup stops at a pull that
      deletes a file with local edits.
- [ ] After the Surface and Plancia have both run `sysup --update` (2026-12-22 or later): delete `_move_dms_config` and the
      `DankMaterialShell` plugins.lock.json checkout line in `scripts/.local/bin/sysup`, and the test of the move.
- [ ] Surface and Plancia: the git history was replaced (2026-12-21). Run `sysup --update` in a terminal and accept the forced
      pull. Don't push from there before. Then on both: `git -C ~/Projects/sysup config user.email viridjan@users.noreply.github.com`.
- [ ] GitHub Support ticket 5187844 (2026-12-21, https://support.github.com/ticket/5187844): purge the old commits of sysup and its wiki. When it is closed, check that
      `gh api repos/Viridjan/sysup/commits/c357cca7fe170074bdea9253eee197561b2461b2` answers 404, then delete
      `~/sysup-history-backup-20261221` on the desktop (after the Surface and Plancia did their forced pull).
- [ ] Leave GitHub (2026-12-22, user; see docs/working-rules.md): self-host Forgejo at home. Needs an always-on machine
      the Surface and Plancia can reach from outside, then: install.sh's download address, the `gh` steps (github-login,
      ssh-key), the wiki publishing, a one-time remote switch on every PC, and deleting the GitHub repo last (after
      the Support ticket).
