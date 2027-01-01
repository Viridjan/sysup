# App policies

Settings sysup forces on single apps: Steam, Brave, spell check, the Windows VM.

Related: [packages](packages.md), [desktop](desktop.md), [setup](setup.md).

## Steam

- **Steam Big Picture off (2026-11-13).** `launchers` first runs
  `_steam_no_bigpicture`: `_vdf_set` writes `StartupMode "7"` (desktop UI) in
  `~/.steam/registry.vdf` HKCU (plus `GPUAccelWebViewsV3 "0"`: GPU web views made
  the Shift+Tab overlay lag, 2026-11-21) and `Controller_CheckGuideButton "0"` in each
  `localconfig.vdf`. Skipped while Steam runs (it rewrites both on exit).

- **UE4SS mods under Proton (2026-12-22, works on vj_desktop):** Unreal games take Lua mods through UE4SS: its
  release zip (`dwmapi.dll` + `ue4ss/`) goes into `<game>/<Game>/Binaries/Win64`, the mod into `ue4ss/Mods/` (`mods.txt`
  or `enabled.txt`), and the game's launch option `WINEDLLOVERRIDES="dwmapi=n,b" %command%` loads it. Done by hand per
  game (Queen's Domain, UE4SS v4.0.0, 2026-12-23: Autoloot, Passive Mask and Fossils, Seekers Compass, Respawn Timer and Secret Passage Glow; QDCompass removed, user).
  Plain `.pak` mods go into `Content/Paks/~mods/` and need no loader, but a name without the `_P.pak` ending ranks below
  the game's own pak and does nothing: rename it (Lantern Range / Fog Distance, works once renamed, 2026-12-23). To remove UE4SS: delete
  `dwmapi.dll`, `ue4ss/` and the empty `Content/Paks/LogicMods/` it creates, and clear the launch option.

- **Where a Proton game's saves are (2026-12-23):** `<library>/steamapps/compatdata/<app id>/pfx/drive_c/users/steamuser/`,
  for Unreal games then `AppData/Local/<Game>/Saved/SaveGames/<Steam ID>/` (Queen's Domain: app id 1799840, `QueensDomain`,
  `World0.sav`). `~/.local/share/queensdomain-saves-20261223` is an old copy, not the live folder.
- **Black screen at start, mouse held by the game: try another Proton (2026-12-26, user, desktop).** Black Jacket (3100370) stopped at a black
  screen with `proton-cachyos-slr` 11.0.20261204, the default for all games, and works with `GE-Proton11-11`. Set it for that game only:
  **Properties**, **Compatibility**. Steam keeps this choice on the PC, not in the repo.

## Brave

- **Brave policy package (`brave/`, added 2026-10-11).** Stowed to `/` by the
  root-target path in `deploy_dotfiles` (any package with an `etc/` dir: `_root_pkg`, 2026-12-15). It sets
  `LoopbackNetworkAllowedForUrls: ["https://discord.com"]` so Discord invite
  pages opened in Brave can hand the invite to Vesktop's arRPC on
  `127.0.0.1:6463` without a permission prompt. Brave's `Preferences` file is
  not tracked (rewritten every session), so policy is the only declarative
  route. Side effect: Brave shows "Managed by your organisation". Policy name
  and `/etc/brave/policies` path were read from the `brave-origin-bin` binary.
  Confirmed on the desktop 2026-10-11: `brave://policy` shows the policy with
  status OK, and invite links now open the join dialog in Vesktop.
  The same file (`discord-loopback.json`) also forces spell check on with
  `SpellcheckLanguage: ["en-GB", "it"]` (2026-11-10), and `EnableMediaRouter: false` (2026-11-24: no
  Cast; stops its SSDP discovery to 239.255.255.250:1900).
  Default search engine DuckDuckGo (`DefaultSearchProvider*`, 2026-12-15, user; a policy, so Brave's setting is locked).
  `ExtensionInstallBlocklist`: 1clickVPN (`fcfhplploccackoneaefokcmbjfbkenj`, free VPN extension with
  proxy + all-site webRequest, found 2026-11-24); a blocklisted installed extension is disabled.

## Spell check

- **Italian spell check (2026-11-10).** `hunspell-it/en_gb/en_us` in `[paru].install`
  (wordcraft, enchant/GTK apps read `/usr/share/hunspell`; qt6-webengine's pacman
  hook converts them to `.bdic` in `/usr/share/qt6/qtwebengine_dictionaries`).
  Per-app language lists: Brave policy and Vesktop `spellCheckLanguages` (tracked); Joplin
  `spellChecker.languages`, Whatsie `[spellcheck] languages=en_GB, it_IT` in
  `~/.var/app/com.ktechpit.whatsie/config/ktechpit/whatsie.conf` and Telegram (Settings → Advanced → Manage
  dictionaries; encrypted `tdata`, not scriptable) are per machine.

## Windows VM

`windows/` is a standalone Docker Compose project, not a stow package. Launch via script:

```bash
start-windows   # starts Windows 11 VM, opens noVNC at http://localhost:8006
```

Opens Brave (`brave-origin --app`, own profile in `$XDG_RUNTIME_DIR`) at 75% of screen size (100% on Surface). Window size is machine-aware via `hostname` (start-windows, not the sysup profile).

**Windows storage**: VM disk lives at `/mnt/data/windows-vm-storage` (symlinked to `windows/storage`) — kept on the data partition to avoid filling root.

**Windows shared folder**: `~/Shared` on host is mounted into the VM via Samba. Inside Windows, map `\\host.lan\Data` as a network drive (This PC → Map network drive).

Stop Windows VM: `cd ~/Projects/sysup/windows && docker compose down`

## Vesktop

A transparent, then black window (2026-11-08): Vencord's override of webpack's `d()` did not handle Discord's new form with three arguments. Clearing caches
and turning hardware acceleration off changed nothing. Fixed with a local patch in `~/.config/vesktop/sessionData/vencordDesktopRenderer.js`
(`this.d` also defines the plain values; the file is not in git, its folder holds the Discord token). A Vencord update overwrites the patch: when the window is
blank again, look first whether upstream fixed it. Debug with `--remote-debugging-port`.

Crash when streaming from the detected game's card (2026-12-30): since a Discord experiment (`2026-11-cross-platform-game-bar`) the voice panel shows
the running game on Linux too, with a "Stream <game>" button. It opens the share window of Discord's own desktop app, which stops with
"Can't get desktop sources outside of native app" because Vesktop has no `DiscordNative`; the page crashes, the program keeps running, so nothing
reaches the journal. `quickCss.css` hides that button (by its English label, so another interface language would show it again). The normal
"Share Your Screen" button takes the other path (the desktop portal): pick the game's window there. Not reported upstream; remove the rule once Vesktop 1.7.4 or later handles it.

## Obsidian

- **This wiki as a vault (2026-12-24, user, desktop only):** the repo root is the vault `sysup` (`docs` alone until 2026-12-27), not a copy:
  an edit there changes the repo. Open it with `obsidian 'obsidian://open?vault=sysup&file=docs/index'`. `.obsidian/` stays out of git
  through `.git/info/exclude`.
  Every vault has Obsidian's default look (2026-12-27, user): the larger text (`bigger-ui.css`, 2026-12-25) and the 360 px left panel are gone.
- Opens at 53 % of the screen width, 1796 px on the desktop (2026-12-27, user; 50 % before; rule in niri's `config.kdl`); the Surface keeps its 80 % for every app.
- Its `app.json`: Markdown links (`useMarkdownLinks`, so they work on GitHub), `strictLineBreaks` and reading view by default: our lines wrap
  at a fixed width, and without these every wrap shows as a new line. Editing view always shows them.
- **`claude-obsidian-tabs` (named hub, then aihub until 2026-12-29, user; 2026-12-27, user, for the desktop):** Claude (`--continue`) in `supersystem`, `llm-wiki` and `sysup` as one tab stack, and their
  Obsidian vaults as a second one beside it, on workspace 2 (`terminal`), from the launcher (**Claude + Obsidian tabs**) or at login, where `claude-obsidian-tabs --login` first orders
  the social apps (one script since 2026-12-29, user); no window takes the focus (2026-12-29, user), and messages are notifications without a terminal. Where Claude already runs in a terminal of that repo, that window joins the
  stack (a second `--continue` would open the same conversation twice); Claude in the background, like llm-wiki's Remote Control service,
  doesn't count (2026-12-28). The columns are tabs without Mod+W (2027-01-01, user): niri gives a moved window's column the tab setting of the
  workspace it came from, so the script makes the first column again on `terminal`. It skips a repo that isn't on the PC and a folder that isn't a vault yet. No shortcut.
- A wrapped line must not start with `+`, `-` or `*` and a space: Markdown makes it a bullet, on GitHub too.

## WhatSie

- **Zoom is the user's (2026-12-16):** set by hand per screen, never by sysup. It is saved in `~/.var/app/com.ktechpit.whatsie/config/ktechpit/whatsie.conf` when the app closes.
  Zooming can't be turned off (6.3.0, source read 2026-12-24): Ctrl+wheel and Ctrl +/- are fixed in the code, no setting or option. Ctrl+0 is 100 %.
  A preloaded library that ignores zoom changes was offered and declined (2026-12-24, user).
- **Flatpak since 2026-12-24 (user), was AUR.** Its data is in `~/.var/app/com.ktechpit.whatsie/`; the AUR one used `~/.config/ktechpit/` and
  `~/.local/share/ktechpit/`. sysup never copies logins (2026-12-24, user): link WhatsApp again by hand.
- **Names missing in the chat list:** first the column width (0.3 → 0.4 in niri, 2026-12-17). They were missing in a wide window too, so config and cache were
  reset on 2026-12-18 (old copy deleted 2026-12-21); whether that helped was not confirmed. Next step: reset the WebEngine profile
  too, which logs WhatsApp out. The reset also dropped the spell-check languages.

## kitty

The terminal on every PC since 2026-12-21 (user), for `cursor_trail`: the cursor glides, as a full blinking block. Alacritty can't. `shell_integration no-cursor`
keeps the block at the prompt.

Links (2026-12-22, user: a click opened the tab but left Brave behind): `open_url_with open-url` (scripts): `xdg-open`, then
`niri msg action focus-window` on the default browser's (`xdg-mime query default x-scheme-handler/https`, `.desktop` = app-id)
most recently focused window. A running Brave gets the URL with no activation token, so niri doesn't focus it. Brave runs
on Wayland (not XWayland), so niri's `disable-primary` leaves it no middle-click paste ([niri](niri.md)).

## Dux Music

AUR `dux-music-git` since 2026-12-21 (user: a package beats an own build), app sets `viridjan` and `viridjan_light`. It needs mpv for its audio: removing mpv costs formats. When
`dux-music-bin` reaches the AUR, change the lists and the `[obsolete.replaced]` key.

## Spotifast

Replaces the Spotify app in the app sets `viridjan` and `viridjan_light` (2026-12-28, user; on the desktop since 2026-12-26). `spotifast-bin`
(AUR, by the app's author); it starts at login on the desktop only. Plancia keeps Spotify. Needs Spotify Premium.

- **Player:** Soloist, Spotify's own engine. Pairing it (setup step 3) needs a Spotify app on the same PC: ufw blocks the phone, and Soloist's
  port changes at each start, so no firewall rule helps. The built-in player needs no pairing.
- **No "Made for you" on Home** (Discover Weekly and the mixes): Settings → Spotify Soloist → Spotify access → Authorize. It is a separate
  approval in the browser and times out quickly.
- Logs: `~/.local/state/spotifast/spotifast.log`, and `soloist-output.log` under `soloist/accounts/`.
