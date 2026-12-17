# TODO

- [ ] Plancia: Dux Calendar is the calendar (2026-11-10). After `sysup --actions install,stow-symlinks,services`:
      `dcal account add google` (browser sign-in), confirm `dcal account list` shows `ok`. Confirm `xdg-mime query default text/calendar` = `dev.duxlabs.calendar.desktop`.
- [ ] Desktop: GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16
      (root port `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8,
      test the card straight in the slot (16 there = riser fault). Check:
      `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`. x8 costs ~1-2%, fine to leave.
- [ ] rclone `gdrive` remote: own Google client ID (2026-12-13). Scope already set to `drive` (was `drive.readonly`),
      but `rclone config reconnect gdrive:` fails: shared client_id hits `Error 403: rate_limit_exceeded` and is being
      retired. In https://console.cloud.google.com/: new project, enable Google Drive API, OAuth consent screen External
      (scope `.../auth/drive`, own Gmail as test user), Credentials → OAuth client ID → Desktop app. Then in a terminal:
      `rclone config update gdrive client_id <ID> client_secret <SECRET>` and `rclone config reconnect gdrive:`
      (refresh token: y, browser: y, "unverified app" → Advanced → continue, Shared Drive: n). Check:
      `rclone copy "Supernote/Document/Economy of Fun.pdf" gdrive:Supernote/Document/ --dry-run` in `~/Projects/economy_of_fun`.

- [ ] KDE alone (2026-12-14): never tested on a real PC. Where a text console is reachable: `sysup --desktop kde && sysup --update`,
      reboot: Plasma's login screen, session starts, no niri/DMS. Back: `sysup --desktop niri && sysup --update`, reboot: DMS greeter.
- [ ] Add an update counter to the terminal screen (2026-12-17, user).

- [ ] After the Surface ran `sysup --update`: delete the compatibility link `dotsets/viridjan/surface` (renamed `vj_surface`, 2026-12-14).

## Plancia, once each

- [ ] `pacman -Q python-textual` — no longer listed; remove with `sudo pacman -Rns python-textual` if nothing else needs it.
- [ ] Italian spell check: `sysup --actions install` (hunspell-it/en_gb/en_us); Joplin: add `"it"` to
      `spellChecker.languages` in `~/.config/joplin-desktop/settings.json` (Joplin closed; create the file if missing);
      Whatsie: append `[spellcheck]` / `enabled=true` / `languages=en_GB, it_IT` to
      `~/.config/org.keshavnrj.ubuntu/WhatSie.conf` (Whatsie closed); Telegram: Settings → Advanced →
      Spell checker → Manage dictionaries → Italiano.
- [ ] `sysup --actions install`: swaps `dsearch-bin` for `dux-search-bin`; next `--update` generates `it_IT.UTF-8` if missing.
- [ ] `sysup --actions stow-symlinks,dms-import`, then log out/in: `launcher-ws` binds + watcher.
      Ctrl+N in Brave opens a focused window; PiP opens floating.
- [ ] Security (2026-11-24): `sysup --actions install,services,optimize,stow-symlinks` (arch-audit,
      lynis, ClamAV + freshclam timer, /etc hardening), then `sysup --actions lynis` once.
      OpenSnitch removed 2026-12-02; if present: `sudo rm -rf /etc/opensnitchd`.
- [ ] If present: Open Notebook (`cd ~/Projects/open_notebook && docker compose down --rmi all; cd ~ && sudo rm -rf ~/Projects/open_notebook`).

No Flatpak: `alacritty` (terminal sandboxing issues), `shelly`.

## CachyOS 2026-11 release (2026-11-27) — desktop and Plancia

- [ ] `sysup --update`, then `sudo chwd -a -f` (cachyos-drm-awaiter replaces early KMS; NVIDIA profiles drop the
      `kms` mkinitcpio hook, Intel/AMD keep it), reboot. Plancia: sysup does it (`_nvidia_setup`), reboot when it says so. Desktop: check the new cachyos-recovery entry in the boot menu.
- [ ] One sudo password per run: after an `--update`, `bash -c 'sudo ls /etc/sudoers.d/'` lists no `zz-sysup-run`.
      Plancia if present: `sudo rm -f /etc/sudoers.d/sysup-askpass /etc/pam.d/sudo-nofinger`.
