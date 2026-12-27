# DMS (Dux Shell, formerly DankMaterialShell)

Which DMS files are generated, how overrides travel, and its IPC.

Related: [niri](niri.md), [stow](stow.md), [kde](kde.md).

## Overrides and generated files

- **DMS overrides** — direction depends on whether DMS regenerates the file:
  - `DMS_MANUAL` (`alttab` `binds` `cursor` `layout` `windowrules` `wpblur`): edit **live** under `~/.config/niri/dms/`, then `sysup --actions export` to copy into the repo and commit. Note the array name overstates things — only `binds`, `cursor` and `windowrules` are truly hand-editable; `layout`, `alttab` and `wpblur` get regenerated from `settings.json` at every DMS start, so hand edits there are lost (change the DMS setting instead). They stay in this list because regeneration is deterministic, so exporting them is a harmless no-op.
  - `DMS_AUTO` (`colors.kdl`): edit the **repo** copy, then `sysup --actions dms-import` to push it live. Export skips it on purpose — see "Why that matters".
  - Either way, reload with `niri msg action load-config-file`.
- **Do not** hand-edit `dms/colors.kdl` *live* — DMS regenerates it and your edit is lost. To change colors, edit the **repo** copy and run `sysup --actions dms-import` (pushes repo→live) + `niri msg action load-config-file`. The export action deliberately skips `colors.kdl` so DMS's regenerated version can't overwrite your curated one.

  **Why that matters (2026-08-25 audit):** `dms_export` used to blanket-`cp` every live `*.kdl` into the repo, including auto-generated ones. That silently reverted the repo's green focus-ring (`#4caf50`) and forest shadow (`#0d3320CC`) to DMS defaults in commit `ff2cd4e` (2026-06-17) — a commit whose message was about unrelated sysup changes — and it went unnoticed for two months while this file kept documenting green as current. `dms_export` is now restricted to `DMS_MANUAL`, and `dms_import` additionally pushes `DMS_AUTO` (`colors.kdl`) back live. Current colors are DMS-default purple; that's the deliberate choice as of 2026-08-25, not drift.

  **⚠ The one-click trap (verified 2026-08-25):** with `include "dms/outputs.kdl"` removed, `dms config resolve-include niri outputs.kdl` reports `included:false`, so DMS's **Settings → Display** shows a *"First Time Setup"* box: *"Click 'Setup' to create the outputs config and add include to your compositor config."* That button calls `fixOutputsInclude()`, which backs up `config.kdl`, **re-adds the include**, and regenerates a full `output` block. Since keyed nodes take the FIRST occurrence, the re-added include lands before `cfg/display.kdl` and silently makes it inert — **one click restores the flicker bug**. Don't press it; if pressed, delete the include line again. It is only ever triggered by that button, never automatically.

  **Which files DMS actually regenerates (measured by restarting `dms.service`, not assumed):**

  | Regenerated every start | Only on settings change | Never (truly hand-edited) |
  |---|---|---|
  | `layout.kdl`, `alttab.kdl`, `wpblur.kdl` (journal logs "Generated … config at …"), plus `outputs.kdl` as a 0-byte stub | `colors.kdl` (theme change), `outputs.kdl` content (Display panel) | `binds.kdl`, `cursor.kdl`, `windowrules.kdl` |

  The three regenerated files are rebuilt **deterministically from `dms/settings.json`** — after a restart they came back byte-identical to the repo copies, so the export action round-trips them harmlessly. But editing them by hand is pointless: the next DMS start overwrites your edit. Since 2026-12-27 `dms_import` copies these three (`DMS_REGEN`) only when they are missing: a DMS update had added a rule to `layout.kdl` (notification popups hidden from screen recordings), and the first run after each login put the older repo copy back. The older blanket claim that DMS rewrites its files "within seconds of every session start regardless of content" was too broad — `binds.kdl` and `cursor.kdl` are genuinely untouched.

## IPC and settings

DMS actions from keybinds spawn `dms ipc call <target> <fn>` — the `call` subcommand is required (e.g. `dms ipc call powermenu toggle`, `dms ipc call lock lock`). Omitting `call` silently no-ops.

DMS bar and settings-panel state live in `~/.config/dms/settings.json` (stow-symlinked, `dms` package; named `DankMaterialShell` until 2026-12-22, `_move_dms_config` renames it once per PC) — e.g. `barConfigs[0].enabled` toggles the top bar (bound to Mod+Shift+Space, so this shouldn't need hand-editing again — see below). `dms ipc call settings set <key> <value>` only supports scalar top-level keys (`SETTINGS_SET_FAILURE`/`Setting Objects and Arrays not supported` for anything nested); array/object fields like `barConfigs` must be hand-edited in `settings.json` directly. Stop `systemctl --user stop dms.service` before editing, then start it again — editing live risks the running shell overwriting your edit on its own next write.

The `bar` IPC target's `selector` arg is a type keyword, not the target itself: it must be literally `"id"`, `"name"`, or `"index"`, with the actual match value as the next arg (e.g. `dms ipc call bar toggle "id" "default"` — passing an output name like `"DP-1"` as the selector gives `BAR_INVALID_SELECTOR`).

**Glass look: tried and dropped the same day** (2026-12-26, user: not needed). `blurEnabled` stays off and the opacities at 1. The bar would also have
needed `islandHighContrast` off: high contrast keeps it solid.

## Plugins (2026-12-22)

`.dms-plugins.list` names every plugin from the DMS registry that this setup uses; the dms-plugins action installs the
missing ones and every `--update` updates them (`_update_dms_plugins`, changes reviewed). Install a new one, then add
its ID (`dms plugins list`) to the list. `terminalWeather` is not in it: it is our copy, tracked in the settings folder.
Enabled or not is in `plugin_settings.json`, the versions in `plugins.lock.json`.

Kept after the review of 2026-12-26 (user): mediaFrame, terminalWeather, dankGithub (`gh` in the launcher), dankObsidian (`\obs`),
dankTranslate, dankChat. Dropped: chineseCalendar, niriDS, amdGpuMonitor, systemMonitorPlus (Dux has its own monitor and display
settings), claudeCodeUsage. Taking a plugin off the list does not uninstall it on the other PCs: `dms plugins uninstall ID` there.

**dankTranslate:** `>text` in the launcher, `>it text` for another language (default English); Enter copies. It needs `trans`
(`translate-shell`, niri list), which sends the text to Google Translate by default.

**dankChat** (v0.6.3): Telegram and WhatsApp in a Dux window, opened with **DankChat** in the launcher (`dms ipc call dankChat open`). It
needs its own setup, once per PC and again after a plugin update (run on the desktop 2026-12-26):

```bash
ln -s dms ~/.config/DankMaterialShell    # its installer still uses the old folder name; without this it leaves a second plugin folder
python3 ~/.config/dms/plugins/dankChat/scripts/setup && systemctl --user restart dms
rm ~/.config/DankMaterialShell           # the link only
```

- It makes a `.venv` in the plugin folder (Telethon and friends, pinned hashes), downloads `wacli` 0.19.0 into `~/.local/bin` (checksum
  checked) and adds the `dankchat-whatsapp(@).service` user units. It stops when `qs` is missing, though nothing uses it: install `quickshell` for the run.
- No bar icon: the bar's widgets are the same on every PC, and the others have no accounts in it.
- Accounts link by QR under **Accounts**. Both are unofficial clients: WhatsApp through wacli as a linked device, Telegram through Telethon
  with Telegram Desktop's API id unless `~/.config/dankchat/telegram/config.json` sets your own `api_id`/`api_hash`. Sessions are in
  `~/.config/dankchat/telegram` and `~/.local/state/dankchat/whatsapp` (never into the repo).

## Desktop widgets and the bar's monitor (2026-12-21, user)

- `settings.json` `desktopWidgetInstances` (shared): `dw_weather` on every PC, `dw_keymap` on `DP-1` (the desktop's
  monitor). Positions are per PC and monitor, in `session.json` `desktopWidgetInstancePositions`. Dux centres a widget it
  has no position for, so every `--update` runs `_place_desktop_widgets`: weather top right where it was never moved.
  The offset 44 is the bar's 40 px panel (measured on a screenshot; its setting says 38) + 4 px, the same gap as at the top and bottom
  (2026-12-24, user; 42 before, moved by the next update, a place changed by hand stays): widgets ignore the bar's reserved space.
- **Weather** is `plugins/terminalWeather`, our recoloured copy of Dux's DankDesktopWeather (MIT) and the one plugin
  folder in git (`.gitignore` there). The colours are fixed values (kitty's Nord) and it does not follow upstream: when a
  Dux update breaks it, compare it with `/usr/share/quickshell/dux-shell/plugins/DankDesktopWeather`. It shows 7 hours and 5 days
  (`dw_weather` `forecastDays`, 2026-12-22, user; was 3), 578×440 px (`_widget_positions`; the old
  defaults 320 and 380 px grow at the next update, a size changed by hand stays). All its small text (detailed view, hours, days,
  rain chance, metric labels) is 13 px, the forecast's size (2026-12-22, user: one size, the biggest).
- **Keymap** is the `mediaFrame` plugin showing the picture from `keymap-widget` ([niri](niri.md)).
- **City:** `useAutoLocation` is off (shared); the city is per PC (`session.json`, never in git). A PC where none was
  picked shows Dux's default, New York.
- **The bar is only on the main monitor:** `barConfigs[0].screenPreferences` = `GF340C` (the desktop's monitor by
  model), `eDP-1`, `eDP-2` (built-in screens), plus `showOnLastDisplay`: a PC with a single monitor always has the bar.
  A PC with several monitors and none of these names has no bar: add its monitor. Picking monitors in Dux's settings
  replaces the list.

## Runtime and plugin copies

- Since 2.2 (2026-12) Dux runs on `dux-qt-runtime`, not Quickshell; it stays compatible. Our own QML (`shortcut-overlay`, `pdf-overlay`)
  runs with `dms qs -p FILE` and `dms qs ipc -p FILE call …`, so `quickshell` left the niri list (2026-12-26, user).
- `dms plugins restore` puts back the plugins of `plugins.lock.json` at their recorded commits: for when the untracked
  `plugins/` folder is lost (2026-12-26, the repo folder was deleted by accident).

## Known bugs

- **The Wi-Fi password box opened from the bar or island takes no typing** (dux-shell 2.1.2, 2026-11-27): island and box are both exclusive
  layers and niri gives the keyboard to the island. Use Dux Settings → Network, or `nmcli --ask device wifi connect SSID`. Try again after Dux updates.
- Dux's QML is embedded in `/usr/bin/dms` and unpacked to `/run/user/1000/dms-shell/<hash>/` at each start: good for reading widget code
  (also with `strings`), but a local patch doesn't last.

## Bar and island

- The bar's widgets have no per-PC filter, and its `battery` widget shows even without a battery. Use a setting that hides itself by hardware, not a second
  bar (user, 2026-12-08). The battery of interest is the Surface's own, never the desktop's mouse.
- The island shows clock and status (`islandHomeLayout`); status is `connectivity` (it was `battery` from 2026-12-08). Its media group is off (user): with nothing playing it was a search icon.
