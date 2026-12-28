# Index

The knowledge base of this repo and its PCs: anything lasting that is missing belongs here. Pages under "Using it" are for people; "How it
works" holds the details and past decisions needed when changing the repo. [log](log.md) says when the wiki changed.

## Using it

- [setup](setup.md): first run, personal setup, Windows VM, Surface, KDE, failure reports
- [sysup](sysup.md): the command line, re-applying dotfiles, stow by hand, package lists, contributing
- [desktop](desktop.md): niri workspaces, helpers, projector, gaming, launchers
- [system](system.md): local AI, Btrfs snapshots, CachyOS tuning, login
- [troubleshooting](troubleshooting.md): devices, suspend, Wi-Fi, full disk, keyring, failed builds
- [claude-code](claude-code.md): Claude Code on these machines
- [rag-tools](rag-tools.md): Milvus, LightRAG, Claude Context
- [app-shortcuts](app-shortcuts.md): built-in keyboard shortcuts of the apps in use
- [installed](installed.csv): what the user asked to install or remove on the desktop, with dates (CSV); add a row, or change its state, with each new request

## Rules

- [working-rules](working-rules.md): how the user wants the repo, the PCs and the apps handled
- [scripting](scripting.md): shell traps, linting, tests, what git holds

## How it works: sysup

- [layout](layout.md): every folder of the repo and where it is linked
- [config](config.md): machine / app set / desktop, run plan, plan lists, features, local config, renames
- [packages](packages.md): where a package goes, what `--update` does, failed upgrades, holds, AUR builds, clean-ups, `.pacnew`
- [stow](stow.md): deploying dotsets, conflicts, saving settings, backups, stow commands
- [audit](audit.md): `--check`, supply-chain guards, unlisted apps, app scores
- [reports](reports.md): the masked online reports and their listener
- [menu](menu.md): menu, one-time actions, recap, fixes, output style
- [engine](engine.md): phases, stamps, lock, sudo grant, helpers, automount

## How it works: desktop and apps

- [niri](niri.md): which file to edit, include order and merge traps, window rules, current values
- [dms](dms.md): DMS (Dux Shell) overrides, generated files, IPC, plugins
- [kde](kde.md): Plasma next to niri, Windows 11 look, shortcuts, GTK
- [machines](machines.md): the PCs and what is special about each, greeter, greetd, `vjsurface`
- [apps](apps.md): Steam, Brave policy, spell check, Windows VM, Vesktop, Obsidian, WhatSie, kitty, Dux Music, Spotifast
- [ai-tools](ai-tools.md): Claude plugins, Codex skills, MCP servers, ollama, statusline

## About

- [TODO](../TODO.md): pending work
- [history](history.md): old names, milestones, upstreams, rejected ideas, purging history
- [design-2026-11](design-2026-11.md): the plan sysup was built from, kept as written
- [log](log.md): what changed in this wiki, newest last
