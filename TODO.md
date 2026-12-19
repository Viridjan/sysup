# TODO

- [ ] Plancia: Dux Calendar is the calendar (2026-11-10). After a `sysup --update`:
      `dcal account add google` (browser sign-in), confirm `dcal account list` shows `ok`. Confirm `xdg-mime query default text/calendar` = `dev.duxlabs.calendar.desktop`.
- [ ] Desktop: GPU (RX 6700 XT, behind riser) links at PCIe 4.0 x8, not x16 (2026-11-29). BIOS PCIE1 back to x16
      (root port `max_link_width` = 16), card still trains x8. Power off, unplug, reseat both riser ends; if still 8,
      test the card straight in the slot (16 there = riser fault). Check:
      `cat /sys/bus/pci/devices/0000:00:01.0/current_link_width`. x8 costs ~1-2%, fine to leave.
- [ ] After the Surface ran `sysup --update`: delete the compatibility link `dotsets/viridjan/surface` (renamed `vj_surface`, 2026-12-14).

## Plancia, once each

- [ ] After a `sysup --update`, log out/in (`launcher-ws` binds + watcher):
      Ctrl+N in Brave opens a focused window; PiP opens floating.

No Flatpak: `alacritty` (terminal sandboxing issues), `shelly`.
