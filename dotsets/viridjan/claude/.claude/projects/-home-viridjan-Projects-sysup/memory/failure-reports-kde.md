---
name: failure-reports-kde
description: 2026-12-06 sysup failure reports go to a public ntfy.sh topic (no auth) received by the desktop listener; KDE = desktop next to niri, in use on vj-desktop since 2026-12-17
metadata:
  type: project
---

User 2026-12-06: failed sysup runs must report online without any authentication (sudo ok, no email/password) so the user can check other machines' failures from the desktop. Chosen: ntfy.sh topic stored in the public repo (`packages.toml` `[report] ntfy`), reports redacted (home, user, secrets.sh patterns), desktop user service `sysup-reports` saves them to ~/.local/state/dots/reports + notify-send. KDE support = "side-by-side": `sysup --desktop niri,kde` (or `kde` alone, 2026-12-14) installs `desktops/kde.toml`; not tested on a real machine, README asks for GitHub issues.

2026-12-14: the KDE option also installs a Windows 11 look (pinned theme, user-level parts only); applying it in a real Plasma session is still untested.

2026-12-15 (user): Profile > Report address sets a per-PC local `[report] url` (`new` = random private ntfy.sh topic); not set on any PC yet, every PC needs the same value or reports are lost. MTGA Tool leftovers deleted the same day.

2026-12-17: vj-desktop runs niri + KDE. KDE black screen = prune-unlisted had removed plasma-meta (user answered y while niri-only). User decisions: same shortcuts in both where both have the action (kde.toml `[[ini]]` kglobalshortcutsrc); Plasma's GTK rewrite at login is handled by matching KDE to niri (Dux colours via sysup-kde-colors, Adwaita cursor, Breeze icons), not by undoing it. Still unverified after a real KDE login: shortcuts, dark colours, whether Plasma leaves a gtk settings diff in the repo (commit its format once), Kvantum apps.

2026-12-18 (user): KDE tested and works; installs stay niri-based — KDE alone no longer exists (niri always a desktop, `with_niri`).

**Why:** user can't see failures on Surface/Plancia/friends' machines when away from them.

**How to apply:** a pasted or received report → `~/.local/state/dots/reports/*.txt` on the desktop first. KDE problems will come as issues; plasma-meta pulls plasma-login-manager (not enabled; greetd stays). See [[feedback-sysup-warning-logs]], [[feedback-shared-vs-per-device]].
