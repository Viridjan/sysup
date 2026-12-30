# KDE Plasma

Plasma next to niri: theme, shortcuts, colours, GTK settings.

Related: [niri](niri.md), [dms](dms.md), [config](config.md).

## KDE

- **KDE.** Desktop `kde` (feature `kde`, `plasma-meta`, `kvantum`), next to niri only (2026-12-17). Replaced `--feature kde`
  and `[feature.<name>]` (2026-12-14; `load_local` converts a local `features = ["kde"]`). Local `features = [...]` still adds
  to the layers' (by hand). dms.service is WantedBy `graphical-session.target`, which Plasma reaches too: `_dms_niri_only` (services action + every `--update`, niri on) writes the drop-in `dms.service.d/not-in-plasma.conf` (`ConditionEnvironment=!XDG_CURRENT_DESKTOP=KDE`), 2026-12-17 (the DMS bar came up on top of Plasma).
  Windows 11 look (2026-12-14, user): `_setup_kde_theme` (`install_all`) clones Jeysef/KDE-Windows-Modern at
  `_KDE_THEME_REV` (starting point of a new PC) into `~/.local/share/windows-modern/src` and runs its user-level parts with `WM_BATCH=1` (stamp
  `kde-theme` = commit). Since 2026-12-21 (user) every `--update` moves to upstream's newest commit after `_review_change` (the run holds a NOPASSWD sudo grant). Never its
  `all`: that adds root plugins, lock screen, fonts and mimeapps changes. `_apply_kde_theme` (end of `--update`, only in
  a Plasma session with a terminal) asks once, stamp `kde-theme-applied`. `desktops/kde.toml` `[[ini]]`: kdeglobals
  `TerminalApplication`/`TerminalService` = kitty (no Konsole). Wallpaper: a layer's `[kde] wallpaper` (file in `scripts/.local/share/wallpapers`, plan env
  `SYSUP_KDE_WALLPAPER`) → `_kde_wallpaper` (end of `--update`, only inside Plasma, once per value: stamp `kde-wallpaper`);
  Plancia: `sysup-bloom.svg`, an original Windows 11-style look-alike (2026-12-18, user; Microsoft's image can't go in a public repo). `scripts/.config/environment.d/10-local-bin.conf` puts
  `~/.local/bin` on the session PATH (2026-12-17: KDE's launcher could not find `dplayer`; only fish had it); `${PATH:-…}` fallback since 2026-12-18: a user manager without PATH left Plancia's KDE session with `~/.local/bin:` alone (no journalctl, no panel). Shortcuts (2026-12-17, user): KDE gets niri's keys through `[[ini]]` in `kglobalshortcutsrc` (⌘Space KRunner, ⌘⏎ kitty,
  close ⌘Q + Alt+F4 and power menu ⌘X + Ctrl+Alt+Del on both, ⌘⇧F fullscreen, Print/Ctrl+Print/Alt+Print screenshots); workspace
  and activity keys unbound in KDE, maximize only in KDE, KDE overview on ⌘D, no taskbar-entry keys; ⌘⇧←/→ moves a niri column
  to the other monitor at the edge. Plasma rewrites the GTK settings at every KDE login (kde-gtk-config's kded module loads on
  demand despite `autoload=false`) through the folded gtk links into the repo, so KDE is configured to produce niri's values
  (2026-12-17, user): `sysup-kde-colors` (scripts; `~/.config/plasma-workspace/env/`, before Plasma starts) copies the colour
  groups of DMS's `DankMatugen.colors` into kdeglobals (plasma-apply-colorscheme skips a scheme already set by name), `[[ini]]`
  sets the Adwaita 24 cursor and KDE's default Breeze icons. Repo `gtk.css` imports KDE's `colors.css` (gitignored) BEFORE
  `dank-colors.css`, so DMS's current colours win in niri; no newline at its end, because Plasma strips it (2026-12-30). `kded6rc` Module-gtkconfig is off: Plasma
  would write gtk-3.0/4.0 settings through the folded links into the repo.
