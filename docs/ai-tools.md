# AI tools: Claude, Codex, MCP, ollama

What sysup installs and registers for coding agents, and local models.

Related: [claude-code](claude-code.md), [rag-tools](rag-tools.md), [config](config.md).

## Claude Code

- **Setup checks:** Claude setup checks `plugin list --json` at user scope
  before installing plugins; Graphify is a CLI-installed skill, checked via
  `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills/graphify/SKILL.md`, not a marketplace
  plugin. Keep installation error output visible. Empty `[once]` history does
  not prove that a system feature is unconfigured.
- **Claude plugins (2026-12-15).** `system.toml` `[claude] plugins` (`"marketplace-repo plugin-id"`, `-` = official) → plan `claude-plugins.list` → `setup_claude`. App sets add theirs:
  `obsidian-second-brain` for viridjan and viridjan_light (2026-12-24, user: not Plancia; no API keys). Its vault is `~/Projects/llm-wiki`, a private `[[repo]]` of both sets (user; sysup only clones it, it never commits or pulls notes)
  (`OBSIDIAN_VAULT_PATH` in the stowed `settings.json`; without that folder it uses the working directory). `osb` (scripts) opens Claude in the vault with the newest installed version.
- **Claude plugins.** `setup_claude` installs caveman, superpowers, ponytail
  (understand-anything dropped 2026-12-26, user: no recorded use; off in `settings.json`);
  `update_claude_plugins` (install phase + `--update`) refreshes marketplaces
  and updates every user-scope plugin except `*@builtin` (they ship with Claude Code;
  `plugin update` answers "not found", 2026-11-27). A failed marketplace refresh names its cause in the warning
  (last output line, or "timed out after 300 s"; 2026-12-15).
- **Humanizer (2026-12-26, user):** `blader/humanizer` in viridjan and viridjan_light, instruction text only (no hooks). `/humanizer`
  rewrites prose that sounds like AI. llm-wiki (`_CLAUDE.md`) and slides (`CLAUDE.md`) ask Claude to use it on what it writes, with
  their own limits: no added facts, Italian stays Italian. Not installed for Codex.
- **Web design (2026-12-26, user):** two plugins in viridjan and viridjan_light. `/impeccable` builds, critiques and polishes web pages
  and app screens; `/hallmark` makes new pages from a theme. Both can start by themselves on a new page: name the one you want.
  Hallmark has no hooks. Impeccable's hooks run at session start, after every file edit and at the end of a turn: a program (30 MB, `~/.impeccable`)
  downloaded from its GitHub releases, checked against the plugin's checksum list, not sandboxed. It comments only on web files, and
  leaves an `.impeccable/` folder in those projects. Off for one project: `/impeccable hooks off`.
- **Security audit (2026-12-26, user):** Cloudflare's `security-audit` skill, viridjan and viridjan_light. `[claude] skills`
  (`"owner/repo path"`) → plan `claude-skills.list` → `_skills`, the same function as the Codex skills: installed when missing, never
  updated (delete the folder to get the new version), ignored by git. A full audit starts dozens of agents (its README measured
  $17–31 and 1–2.6 h); "review this change" uses one. Its dependency check sends public package names to outside databases, after asking.
- **Spec Kit (2026-12-26, user):** `specify-cli` (`[uv]`, from PyPI as its README says) in viridjan and viridjan_light: spec, plan,
  tasks, then code. It works per project: `specify init . --integration claude` writes nine `/speckit-*` skills to `.claude/skills/`
  and `.specify/` there. With `--integration-options="--no-model-invocation"` the skills run only when typed and stay out of
  Claude's context. superpowers also plans before coding: use one of the two per task. New version: `uv tool upgrade specify-cli`.
- **Stowed `settings.json` (2026-12-26, user):** auto mode is the default permission mode (`permissions.defaultMode`; Claude Code
  ignores `auto` in a project's own settings). The unused `pixel-art-studio` skill is deleted (2026-12-29, user).
- **Moli (2026-12-26, user):** `moli-bin` (AUR) in every app set, a headless browser in Rust with CDP and WebDriver. Screenshots
  need `--layout`. The npm package `moli` is something else.

## Codex and MCP servers

- **Unused MCP servers stay registered (2026-12-27, user).** claude-context, godot and the ArtCraft ones serve specific tasks. Their tools load on
  demand, so they cost little context; about 30 MB of memory per open Claude session. `/mcp disable NAME` turns one off in a project.
  `wordcraft` is registered by hand on the desktop only: it needs arguments, which `[mcp.*]` entries can't have.
- **Skill list at 2% (2026-12-27, user).** `skillListingBudgetFraction` in `settings.json`: at the default 1% Claude Code shortened the skill descriptions.

- **Codex skills (2026-12-15).** `system.toml` `[codex] skills` (`"owner/repo path"`) → `_skills` (install phase, after `install_codex`): Codex's skill installer, skipped when `~/.codex/skills/<name>` exists. Were `.install-scripts.list` lines.
- **MCP servers (2026-12-15).** `[mcp.<name>]` in any layer (`command`, `env`, `codex = true`, `codex_timeout_ms`; later
  layers win) → plan `mcp.list` → `_setup_mcps` (claude action + every `--update`): `claude mcp add -s user` once the
  command is installed (one registered with another command, e.g. an old `npx …@latest`, is replaced, 2026-12-16), `codex mcp add` too with `codex`.
- **Supernote (2026-12-13, user: desktop + Surface only).** `supernote-mcp` (`[npm]`), `supernotelib` (`[uv]`) and
  `imagemagick` in `viridjan` + `viridjan_light`; `[mcp.supernote]` registers the MCP (`_setup_mcps`; claude action and, after the npm tools, every `--update`). The `/supernote` skill
  is in the supersystem repo (`.claude/skills/`). See `docs/claude-code.md`.

## Local AI

- **Whisper (2026-12-26, user; desktop only).** `python-openai-whisper` (`extra`): voice notes to text. obsidian-second-brain runs
  `whisper FILE --model base --output_format txt` and pip-installs it when missing; `whisper-cpp` has other options, so it would not be used.
  Runs on the processor; downloads its model into `~/.cache/whisper` at the first use.
- **Voxtype (2026-12-29, user; desktop only).** `voxtype-bin` (AUR, by its author; recipe and install hook read, checksums and
  signatures checked) + `wtype`: Mod+S starts dictation in any app, Mod+S again types the text. Whisper `large-v3-turbo`, Italian and
  English, on this PC. Settings: dotset `voxtype`; user service `voxtype`. By hand once: the model (`voxtype setup --download --model large-v3-turbo`,
  done 2026-12-30). Version 2 finds the graphics card by itself (the `sudo voxtype setup gpu` of 1.x is not needed): 10 words in 0.8 s, 1.9 GB of
  graphics memory, freed afterwards. `gtk4-layer-shell` gives it the recording indicator; without it `checkrebuild` flags the package at every run.
  History, meetings and cloud are off; check with `voxtype doctor`. Without a model it offers a download or a cloud service: never pick the cloud.
  Never add the user to the `input` group: every program could then read all keys. Docs: [peteonrails/voxtype](https://github.com/peteonrails/voxtype).
- **Local AI on the desktop only (2026-12-13, user).** Without feature `ollama-model`, `_no_local_ai` (every install/`--update`)
  removes OpenClaw (hand-installed npm tool + `openclaw-gateway.service`; `~/.openclaw` stays). Local AI packages
  there are unlisted (prune-unlisted). Cloud tools (Claude Code, Codex) stay everywhere.
  REA removed everywhere (2026-12-15, user): `_no_rea` (every install/`--update`) unregisters it from Claude/Codex, deletes
  its skills (`~/.claude/skills/` + `~/.agents/skills/reverse-engineer-anything`) and the npm tool; never `rea uninstall`.
  caveman-code removed everywhere too (2026-12-29, user; [why](history.md)): every `--update` uninstalls it. The caveman plugin stays;
  its `caveman-learn` skill needs `@caveman-ai/cli`, not installed (telemetry on by default).
- **Ollama (2026-10-30).** Desktop only (`ollama-model` feature); the Surface runs no Ollama (decided 2026-11-10). `setup_ollama` pulls app set viridjan's `[ollama] models` (qwen4 + nomic-embed-text; qwen4 replaced qwen3.5 2026-12-27, user; a `models=` array until 2026-12-15; DeepSeek
  and the `dsh` harness were removed the same day at user request). `ollama.service.d/sysup.conf` (`[[etc]]` in app set viridjan): `HSA_OVERRIDE_GFX_VERSION=10.3.0` (ollama-rocm lacks gfx1031 kernels since 0.40.23), `CPUQuota=800%` (8 of 16 threads), `MemoryHigh=60%` — user
  rejected `MemoryMax` because it OOM-kills — `HSA_CU_MASK=0:0-23` (24 of 40 CUs = 60% GPU
  compute, unverified with ollama's bundled ROCm), `OLLAMA_KEEP_ALIVE=1m`).
  ollama 0.40 IGNORES `OLLAMA_GPU_OVERHEAD` and `OLLAMA_MAX_LOADED_MODELS`
  (verified 2026-10-30: two runners, 11.7/12 GB VRAM, qwen warm-up hung), so
  the only VRAM cap is per model: `scripts/.local/share/ollama/qwen4.Modelfile`
  (`num_gpu 6`, 4 GB VRAM, 6.7 tok/s measured 2026-12-27; qwen4 exists only as 35B, 36 GB on disk, more than the RAM, so it reads from disk too. qwen3.5 had 24 layers, ~14 vs 55 tok/s — the user chose the cap after
  trying both; no SYSTEM prompt; if it feels slow again, ask before changing it). Every model must respect the cap: `ollama ps` shows a stray one. With one parallel request, a second one waits behind an open chat and looks hung. LightRAG uses this capped model too (2026-11-08: the
  uncapped `qwen3.5-full` it used before was dropped at user request; indexing is ~4× slower). `setup_ollama` rebuilds every `<name>.Modelfile`
  as model `<name>` after the pulls. The drop-in was a stowed link until
  2026-12-21: `/home` mounts after systemd reads units, so every boot ran without it. Never stow systemd units into `/etc`
  (a test checks); `_etc_files` replaces a link into the repo by a real file.
  `update_ollama` (install phase + `--update`, silent without the feature or a
  running service) re-runs `setup_ollama` once a day or after a Modelfile edit (stamp `ollama-models`, 2026-12-14), so tags stay current.
- **Strata (2026-12-26, user; desktop only).** `strata-terminal-bin` (AUR), [Niko1221/Strata](https://github.com/Niko1221/Strata): runs models
  bigger than the graphics card by sharing them between card, processor and RAM. `strata launch` picks and downloads the model and the engine
  (Qwen4-35B-A3B Compact is a 28 GB download, `strata launch --plan`, 2026-12-27; Linux `rx6000` package; its docs: made for gfx1031 but not tested on a real card), `strata launch --stop` ends it. It doesn't use ollama's
  models or limits: `--vram-reserve-mib 7168` leaves about the same room as the 5 GB cap. The file manager also called Strata (`strata-bin`) conflicts with it.
  Its window is `strata-app` (AUR, 2027-01-02, user; `strata-desktop`), which brings its own copy of the terminal version, so both can be
  installed. Built from source with pinned checksums, its own updater switched off; about three new versions a week, each a full build.
  Not `strata-app-bin`: still at 0.2.8 from October 2026.

## Statusline

`~/.claude/statusline.sh` aggregates the segment scripts (row 1: caveman, ponytail, model; row 2: dir, Remote Control, topic) and
gives each its own copy of stdin — piping them in sequence lets the first consume the
input and starve the rest.

It **globs the plugin paths at runtime**, because the cache dirs carry version hashes
(`caveman/25d22f864ad6`, `ponytail/4.7.0`). So `settings.json` stays a static committed
one-liner and nothing needs regenerating after a plugin update. `setup_claude`
deliberately contains no statusline wiring. Add a segment by adding one line to
`statusline.sh`.

`topic-statusline.sh` parses transcript JSONL with jq, keeping the latest
nonempty manual title ahead of automatic titles regardless of record order.
Malformed/incomplete lines are skipped. Directory abbreviation applies only to
`$HOME` itself and paths below it, never a sibling sharing the same prefix.
`[remote: on]`/`[remote: off]` next to the directory is Remote Control, in every project (2026-12-25, user). The statusline JSON
has no field for it: on means this session's record in `~/.claude/sessions/*.json` has a `bridgeSessionId` (undocumented,
seen in 2.1.358; if Claude Code renames it, the tag stays off). `refreshInterval` 10 in `settings.json` updates it while idle.
