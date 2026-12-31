# Claude Code

How Claude Code is set up on these machines.

## Claude Code

The Claude setup action checks user-scope plugins before installing them.
Graphify is managed as a Claude skill: the `graphifyy` CLI comes from the uv
package list, and setup runs `graphify install --platform claude` only when
the Graphify skill is missing. Installation failures retain their error output.

**RAG tools** (desktop: app set viridjan, `[docker] compose = ["rag"]`; details in `docs/rag-tools.md`):
the same action starts Milvus (`rag/docker-compose.yml`, 127.0.0.1:19530, data in
`/mnt/data/milvus`) and registers the `claude-context` and `godot` MCP servers for
Claude Code and Codex. The ollama action pulls `nomic-embed-text`; LightRAG runs one
server per document set from the template `lightrag@.service`: `lightrag@summit`
(127.0.0.1:9621) and `lightrag@dots` (127.0.0.1:9622), settings in
`~/.local/share/lightrag/<set>/.env`. It uses the capped `qwen4`, so set
`EMBEDDING_TIMEOUT=600`. Index a project's docs with `lightrag-index <project-dir>` (starts the set's server, syncs, waits, stops; `--dry-run`, `--keep-running`). The dots docs re-index daily by themselves (`lightrag-index@dots.timer`; log: `journalctl --user -u lightrag-index@dots`).
First index per repo, by hand: ask the agent to `index_codebase` the repo (Claude
Context); for LightRAG upload docs at http://127.0.0.1:9621 or drop them in
`~/.local/share/lightrag/summit/inputs/` and scan.

**Supernote tablet** (app sets `viridjan` and `viridjan_light`): `supernotelib` (uv, command
`supernote-tool`) converts `.note` notebooks for the `/supernote` skill in the supersystem
repo, and setup registers the `supernote` MCP server (`supernote-mcp`, npm) for Claude Code.
The MCP needs Screen Mirroring or Browse & Access open on the tablet, same Wi-Fi, no VPN.
`sysup --update` installs the tools, registers the MCP and clones supersystem. The skill copies notebooks with the rclone `gdrive` remote: run `rclone config` once on each
machine (its token is not in this repo). The Joplin plugin "Supernote Sync" goes on the
desktop only: on two machines it would create every note twice.

Open Claude Code in the repo it is to work on (`cd ~/Projects/sysup && claude`): project rules, conversations and memory notes belong to the
folder it starts in. (Until 2026-12 the rule was to start from `~/Projects`.)

**Where knowledge goes.** Everything lasting about this repo and these PCs is in this wiki; Claude's own notes
(`~/.claude/projects/…/memory/`) hold only pointers to it. They are links to files in `dotsets/viridjan/claude/`: write a new one there, then
`stow --restow -t ~ claude`; `sed -i` on a link replaces it with a file outside git. On a PC where `~/.claude` itself is a link (Surface), deleting the "live
copy" deletes the tracked file: look at `readlink -f ~/.claude` first.

**What Claude can't do itself here:** `sudo` needs a password, and auto mode blocks running downloaded programs and enabling user services: hand the user the command.
System flatpaks do uninstall without sudo (`flatpak uninstall --system --noninteractive -y`). When the user asks a short question, answer it first.

### Launching Claude

The fish `claude` function launches the Claude Code binary directly and passes
all arguments through. The former `claude-auto-retry` wrapper built a POSIX shell
command for tmux that fish rejected (`rc=$?`), causing an immediate `[exited]`.
In `supersystem`, `sysup` and `llm-wiki` (subfolders too) it adds `--remote-control=<project>`, so the session can be
followed and steered from the Claude mobile app (2026-12-25, user). Not for subcommands (`claude mcp …`) or `-p`; a one-word
prompt (`claude hello`) counts as a subcommand. It is here because a project's own settings can only turn Remote Control off.
Each conversation has one entry in the app's session list, and `--continue` reuses it; a new conversation adds one, and old ones stay as
offline until archived. llm-wiki's background service (`claude-remote-llm-wiki.service`, desktop only, not in this repo) added one at almost
every boot: since 2026-12-29 (user) it runs with `--no-create-session-in-dir`, so it opens none by itself and archives its own when it stops.
A kitty tab running Claude shows the folder name, not the conversation's topic (2026-12-27, user): `tab_title_template` in `kitty.conf`.
In a subfolder it shows the subfolder; two sessions in one folder have the same tab name; the window title is the topic.
Never set `CLAUDE_CODE_DISABLE_TERMINAL_TITLE`: Claude Code then generates no session title, and `[TOPIC: …]` stays empty (2026-12-29, user).
Existing fish sessions can reload the function with:

```fish
source ~/Projects/sysup/dotsets/viridjan/fish/.config/fish/functions/claude.fish
```

For a one-off direct launch, use `command claude` in fish.

### Statusline

The statusline is assembled by `~/.claude/statusline.sh`, which runs each segment
script (caveman, ponytail, model, directory + Remote Control + topic) and glues the output together.
`[TOPIC: …]` uses the latest nonempty manual `/rename` title, falling back to
an automatic title only when no manual title exists. Transcript JSON spacing
is irrelevant; incomplete or malformed lines are skipped.
`[DIR: …]` abbreviates the home directory and its descendants with `~`, while
similarly named sibling directories retain their full paths. `[remote: on]` or `[remote: off]` says whether
Remote Control is connected ([ai-tools](ai-tools.md#statusline)). All these tags need `jq`. Plugin paths are
resolved at runtime, so a plugin update never requires touching `settings.json`.

To add a segment, add one line to `statusline.sh` — nothing else needs changing.
