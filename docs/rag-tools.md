# RAG tools for agent coding (Claude Code + Codex)

Status: integrated 2026-11-07 (app set `viridjan`; the `rag-stack` feature became `[docker] compose = ["rag"]` + `[mcp.*]` + `[ollama] models` on 2026-12-15; steps below as implemented). Chosen for the Summit game project (now Bethe Knight, `~/Projects/bethe-knight`) but
useful for any repo. Everything runs locally through Ollama: no cloud API keys.

| Tool | What it does | Package | Runs as |
|---|---|---|---|
| graphify | Knowledge graph of code + docs (GraphRAG), `/graphify` skill | `graphifyy` (`[uv]`, already listed) | CLI + skill |
| Claude Context | Code search by meaning (hybrid keyword + vector) | `@zilliz/claude-context-mcp` (npm) | MCP server (stdio) |
| Milvus | Vector database Claude Context stores its index in | `milvusdb/milvus:v3.0.5` (Docker) | container, 127.0.0.1:19530 |
| Godot MCP | Agent runs the Godot project, reads errors, inspects scenes | `@coding-solo/godot-mcp` (npm) | MCP server (stdio) |
| LightRAG | Graph + vector RAG over design docs, incremental updates | `lightrag-hku[api]` (uv) | HTTP server per document set: summit 127.0.0.1:9621, dots :9622 |
| nomic-embed-text | Embedding model shared by Claude Context and LightRAG (768 dim) | Ollama model | ollama |

## How they are set up

1. **Where.** All in `apps/viridjan.toml`, so only PCs with that app set get them; no feature flag since 2026-12-15.
2. **Packages.** `[npm]`: `@zilliz/claude-context-mcp`, `@coding-solo/godot-mcp` (MCP servers; the installed binaries
   are registered, not `npx -y`, so nothing is downloaded at every start). `[uv]`: `lightrag-hku[api]`.
3. **Ollama model.** `nomic-embed-text` in `[ollama] models`, pulled on PCs with the `ollama-model` feature.
4. **Milvus.** Non-stow folder `rag/` beside `windows/`: `rag/docker-compose.yml` with the official standalone
   settings (`COMMON_STORAGETYPE=local`, `DEPLOY_MODE=STANDALONE`, `ETCD_ENDPOINTS=etcd:2379`: etcd runs as its
   own container `quay.io/coreos/etcd:v3.5.37`, data in `/var/lib/milvus/etcd`, and Milvus waits for it to be healthy;
   the embedded etcd made Milvus abort with `etcdserver: leader changed` at start, 2026-12-20),
   `security_opt: seccomp:unconfined`, command `milvus run standalone`), ports bound to `127.0.0.1` only
   (19530, 9091), `restart: unless-stopped`, volume under `/mnt/data/` like the Windows VM storage. First start needs the volume
   chowned to the image's `milvus` user (upstream does it with a one-shot root container). `_compose_up` (claude action and
   every `--update`) runs `docker compose up -d` (Docker is already enabled in `[systemd].enable`).
5. **LightRAG service.** Template user unit `lightrag@.service` in the `systemd-user` dotset, one instance per
   document set (2026-11-08): `ExecStart=lightrag-server`, `WorkingDirectory=%h/.local/share/lightrag/%i` (its `.env`
   holds the settings below). `apps/viridjan.toml` `[systemd].user` lists `lightrag@summit` (port 9621, Summit game
   docs from `~/Projects/bethe-knight`) and `lightrag@dots` (port 9622, this repo's wiki, code and TOML lists).
   One server can't switch data sets per request in 1.5.7, hence one instance each. Both are indexed by
   `lightrag-index <project-dir>` (`scripts/.local/bin`, 2026-11-10): it reads the project's `.lightrag.json`
   (`{"set": ..., "sources": [globs]}`; default: folder name, every git-tracked `.md`/`.txt`), starts
   `lightrag@<set>` if needed, uploads new/edited/failed docs (upload name = path with `/` → `_`), deletes removed
   ones, waits until every doc is `processed`/`failed` (at most 6 h; 2 h until 2026-12-23, when 40 queued docs on the
   local model ran out of time and the unit failed), clears the answer cache and stops the server it started.
   Scheduled (2026-12-06): template `lightrag-index@<project>.{service,timer}` (systemd-user dotset) runs it daily
   (Persistent, nice 19); `apps/viridjan.toml` enables `lightrag-index@sysup.timer` (`@dots` until 2026-12-16: `~/Projects/dots` was gone after the rename, so every daily run failed).
   A set without `.env` gets one copied from an existing set with the next free port, so it needs no profile entry
   unless it should run at boot. The `.env` files are untracked. The unit sets `TIKTOKEN_CACHE_DIR=~/.cache/tiktoken`:
   tiktoken's default cache is in `/tmp`, so every boot re-downloaded `o200k_base` before DNS was up and both sets
   hit the start limit (2026-11-09). Example (summit's,
   `~/.local/share/lightrag/summit/.env`; dots differs only in PORT and paths):
   ```
   HOST=127.0.0.1
   PORT=9621
   WORKING_DIR=/home/viridjan/.local/share/lightrag/summit/rag_storage
   INPUT_DIR=/home/viridjan/.local/share/lightrag/summit/inputs
   LLM_BINDING=ollama
   LLM_BINDING_HOST=http://127.0.0.1:11434
   LLM_MODEL=qwen3.5:latest
   OLLAMA_LLM_NUM_CTX=32768
   MAX_ASYNC_LLM=2
   EMBEDDING_BINDING=ollama
   EMBEDDING_BINDING_HOST=http://127.0.0.1:11434
   EMBEDDING_MODEL=nomic-embed-text
   EMBEDDING_DIM=768
   OLLAMA_EMBEDDING_NUM_CTX=8192
   # embeddings queue behind slow capped qwen calls (NUM_PARALLEL=1); the 30 s default failed 39/42 docs
   EMBEDDING_TIMEOUT=600
   ```
   Keep `HOST=127.0.0.1` (the server binds every interface otherwise and has no auth by default).
6. **MCP registration** (untracked `~/.claude.json` / `~/.codex/config.toml` (`_setup_mcps`)): a
   `[mcp.claude-context]` and `[mcp.godot]` in `apps/viridjan.toml`, registered by `_setup_mcps` (idempotent with `claude mcp get <name>`):
   ```
   claude mcp add -s user godot -e GODOT_PATH=/usr/bin/godot -- <godot-mcp binary>
   claude mcp add -s user claude-context -e EMBEDDING_PROVIDER=Ollama -e EMBEDDING_MODEL=nomic-embed-text \
     -e MILVUS_ADDRESS=127.0.0.1:19530 -e CUSTOM_EXTENSIONS=.gd,.tscn -- <claude-context-mcp binary>
   ```
   and the same two servers for Codex when installed (`codex mcp add …`, or `[mcp_servers.<name>]` blocks in
   `~/.codex/config.toml` with `env = { ... }` and `startup_timeout_ms = 20000` for claude-context).
7. **First index per repo.** Claude Context: ask the agent to `index_codebase` the repo. LightRAG: `lightrag-index`.

## Checks
- `claude mcp list` shows `godot` and `claude-context` connected; `codex mcp list` likewise.
- `docker ps` shows `milvus` healthy; `curl -s 127.0.0.1:9091/healthz` → `OK`.
- `systemctl --user is-active lightrag@summit lightrag@dots` → `active`; `curl -s 127.0.0.1:9621/health` (dots: 9622).
- `ollama list` includes `nomic-embed-text`.
- Ports 19530 / 9091 / 9621 / 9622 are not reachable from the LAN (`ss -tlnp` shows `127.0.0.1`).
