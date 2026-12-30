# Troubleshooting

Problems seen on these PCs, how to recognise them and what fixed them.

Related: [machines](machines.md), [packages](packages.md), [dms](dms.md), [apps](apps.md).

## A device is not detected

1. `lsusb`: is it there at all? No → cable, port, replug.
2. `uname -r` against `ls /usr/lib/modules`: after a kernel upgrade the running kernel's modules are gone and any driver not
   loaded yet fails without a message. **Reboot.** (Facecam missing in Brave, 2026-10-03: `uvcvideo` could not load.) sysup warns "reboot needed".
3. `modinfo <driver>`, and only then the app.

- **USB error -71** (`device not accepting address`, `unable to enumerate USB device` in `journalctl -k`): a line or port problem. Use another rear
  port or cable. The headphones' base station (SteelSeries Arctis Nova Pro Wireless, `1038:12e0`) did this on
  2026-11-29; replugging into the same port failed. A line for it under Settings in `wpctl status` is only the
  remembered default, not proof it is connected.
- The desktop's VIA VL813 hub (ports `1-9.x`) disconnects often: suspect it when a USB device is flaky.

## Slow start

Measured on 2026-12-07: 12.8 s in the Limine boot loader, 11.5 s in `systemd-tmpfiles-setup-dev-early`. Not investigated; start with `systemd-analyze blame`.

## Desktop: suspend ends in a black screen or power-off

RX 6700 XT: the journal ends at `Performing sleep operation 'suspend'...`; on resume `RunDcBtc failed!` and `resume of IP
block <smu> failed -62`. The LTS kernel lacks AMD's fix "Fix SMU messages after system resume for smu 11.0.x"
([CachyOS issue 1179](https://github.com/CachyOS/linux-cachyos/issues/1179)); mainline `linux-cachyos` has it since
7.3.7-1. Still failing on LTS 6.18.68 (2026-12-20); not tried on mainline. If it works there, drop
`lts-kernel` from `profiles/vj_desktop.toml`.

## Surface: Wi-Fi drops every few seconds

sysup then reports DNS failures, "failed to synchronize all databases", Flathub or git errors: the link is at fault, not the
script. Check before touching sysup:

```bash
journalctl -b -u NetworkManager | grep -c 'completed -> disconnected'
iw dev wlan0 get power_save
```

Cause on 2026-12-04 (Intel AX211, one guest network, 626 drops in 3 hours): Wi-Fi power saving. Fix, per connection:
`nmcli connection modify "<name>" 802-11-wireless.powersave 2`. No drops afterwards on another network; the guest one was not measured again.

## The disk is full

Desktop: `/` is 586 GB, `/mnt/data` 3.1 TB. Bulk files belong on `/mnt/data` (qBittorrent saves to `/mnt/data/Downloads`, the
VM and Milvus live there). `du -xh --max-depth=1 ~` finds the big folders. Space freed but not shown by `df` = a deleted file
still held open: look for `(deleted)` in `/proc/*/fd`.

Mount points are `/mnt/data` and `/mnt/ext_data` (in fstab since 2026-06-20). An app that still names
`/run/media/…/data` must be pointed there. Steam did: edit `libraryfolders.vdf` only with Steam closed, it rewrites the file on exit.

## Login and keyring

**Never turn autologin on or blank the keyring password (user, 2026-11-29).** With autologin the keyring stays locked and
asks at each login. A blank password stores secrets as plain text, and gnome-keyring 51.1 breaks its own
file on secrets of several lines: the next start says `keyring was in an invalid or unrecognized format`, logins vanish and
Brave starts a new key, losing what the old one encrypted.

- Repair used once: replace that `secret=` with its continuation lines by `binary-secret=<upper-case hex of the value>`, restart
  gnome-keyring-daemon, then set a real password.
- Before deleting a keyring collection list its items: the "Safe Storage" keys of Brave and other Chromium apps matter.

## Builds and upgrades

- **`FAILED (unknown public key <ID>)`** in an AUR build: makepkg checks sources against *your* keyring (`~/.gnupg`), not
  pacman's. sysup imports the listed keys: `PgpFetch` in our `paru.conf` for new installs (missing until 2026-12-29, so Voxtype
  failed: `~/.config/paru/paru.conf` replaces `/etc/paru.conf`, nothing is merged), `_import_aur_keys` for upgrades; by hand `gpg --recv-keys <ID>`, no sudo. After such a failure paru removes the
  build tools it had pulled in; they come back on the retry.
- **`can only be run on AMD64 processors with v4 microarchitecture support`**: a CachyOS v3 package built for v4
  (`go`, 2026-11-13). Pin it to Arch's build ([packages](packages.md#holds-and-pins)). To try a newer one without installing
  (bash; replace the paths for another package):

  ```bash
  d=$(mktemp -d) && curl -fsSL "$(pacman -Sp cachyos-v3/go | tail -1)" | tar -C "$d" --zstd -x \
    && GOROOT="$d/usr/lib/go" "$d/usr/lib/go/bin/go" version; rm -rf "$d"
  ```
- **A conflict right after `Replace X with Y?`**: the repo renamed the package. Put the new name in the list.
- **The right password is refused** ("Sorry, try again"): after 3 failed attempts in 15 minutes `pam_faillock` locks the account for
  10 minutes, and a prompt left with Ctrl-C counts as one (2026-12-26). `faillock --user $USER` lists them (`V` = counts). sysup looks
  before it asks: locked, it stops and says until when; fewer attempts, it names the number.
- **`sudo: timed out reading password`** mid-run: seen on Plancia (2026-12-08) and the desktop (2026-12-21). Run
  `sysup --update` again and type the password when it asks at the start.
- **Logs:** `~/.local/state/dots/sysup.log`. The closing section is at the end, the cause higher up:
  `grep -iE 'error|failed|WARNING'`.

## Apps

- **Vesktop opens blank or black, or crashes when streaming a detected game:** [apps](apps.md#vesktop). **Names missing in WhatSie:** [apps](apps.md#whatsie).
- **The Wi-Fi password box of the bar takes no typing:** [dms](dms.md#known-bugs).
- **A game opens on the wrong workspace or not fullscreen:** [niri](niri.md#games-and-window-rules).
- **KDE shows a black screen after login:** `plasma-meta` was uninstalled (2026-12-17, by the unlisted-apps picker while the PC
  was set to niri only). `sysup --desktop niri,kde`, then `sysup --update`.
- **An app quits silently after the hostname changed:** a stale `Singleton*` lock; every `--update` removes them ([config](config.md#renames-and-new-people)).
