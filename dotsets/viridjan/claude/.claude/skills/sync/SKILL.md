---
name: sync
description: "Use when ending a session in any git project — refreshes CLAUDE.md, README and the wiki, saves session memories, commits the session's changes, pushes to remote, and asks llm-wiki to update its info about the repo. Trigger: /sync"
trigger: /sync
---

# /sync — End-of-session sync for the current project

Wraps up a working session in the project it is launched in.

## 0. Find the project
The project is the git repo of the current working directory:

```bash
ROOT=$(git rev-parse --show-toplevel)
```

If the cwd is not inside a repo (e.g. Claude was opened in `~/Projects`), use the repo this
session worked in (the one holding the files edited this session). If that is more than one
repo, or none can be told apart, ask which one. Every step below runs in `$ROOT`.

## Steps

### 1. Refresh CLAUDE.md
Update `$ROOT/CLAUDE.md` for what changed this session (new commands, rules, behaviour,
layout). Edit only the affected parts; if the project has no CLAUDE.md, invoke the `init`
skill. Skip silently when nothing it documents changed. When it describes a wiki (pages with an index and
a log), the details go there by its upkeep rules (ingest, lint, log) and CLAUDE.md stays short.

### 2. Update README.md
If `$ROOT/README.md` exists, update it when user-visible behaviour changed this session
(install steps, commands, packages, manual steps, setup). Remove stale entries. The README
(and any human docs it points to, e.g. `docs/`) is human-facing: update only what changed.
Skip if no user-visible changes were made.

### 3. Update the wiki
If the project keeps a wiki (a `docs/` folder or `wiki/` with an index page, or a wiki its
CLAUDE.md names), bring every page this session's changes touch up to date: new facts in, wrong
or stale claims corrected or deleted, dated decisions marked "user" when the user made them,
new pages added to the index. Follow the wiki's own rules in CLAUDE.md (e.g. a `log.md` entry)
and run its checks if it has any. Skip when nothing it describes changed.

### 4. Save memories
Review the conversation and save anything worth keeping across sessions:
- User preferences or feedback given this session
- Project state changes (new rules, workflows, decisions)
- Anything that would change how you'd approach this project next time

Use the memory types `user`, `feedback`, `project`, `reference`, in the memory directory of
this session. Skip ephemeral task details. If that directory is a link into a git repo (e.g.
the sysup repo's `claude` stow package), write the file there and follow that repo's rules
(sysup: `stow --restow -t ~ claude` afterwards).

### 5. Commit
```bash
cd "$ROOT"
git status --short  # read it first: other sessions and apps may have changed files too
git add -- <paths this session changed>   # never secrets, files .gitignore should cover, or SUGGESTIONS.md
git diff --cached --stat                  # confirm what's staged
git commit -m "$(cat <<'EOF'
<type>(<scope>): <summary of session changes>

<Co-Authored-By line from the current attribution instructions>
EOF
)"
```
Conventional commits format. Respect the repo's hooks (no `--no-verify`).

### 6. Push
```bash
git push            # current branch to its upstream
```
No upstream → `git push -u origin "$(git branch --show-current)"`. On the default branch
of a repo that works through pull requests, ask before pushing.

### 7. Ask llm-wiki to update its info
`~/Projects/llm-wiki` (the Obsidian vault) describes the user's repos. For each repo this session
changed and pushed, whether in step 6 or earlier, leave a request in `~/Projects/llm-wiki/SUGGESTIONS.md`:

```markdown
## <YYYY-MM-DD> from <repo> (/sync)

### Update the info about <repo>
- What: update the vault's notes about `~/Projects/<repo>` (<note paths, usually `Projects/Repos/<repo> README.md` and `Projects/Projects Inventory.md`>).
- Changed: <one line per change that makes a note wrong or incomplete, with its commit>
- Read: <the repo's own pages that hold the details>
- Done when: the notes match the repo at `<short hash>`.
```

- Read the file first. If it already has an open `### Update the info about <repo>`, add to that
  entry and refresh its date and hash; never add a second one. Leave the other entries alone.
- No file: create it, starting with `# Suggestions` and the line "Apply what fits, then delete this
  file. Do not commit it."
- Only write the request: do not edit the vault's notes, and do not commit or push llm-wiki for it.
- No secrets or private data in it.
- Skip when the repo is llm-wiki itself, llm-wiki is not on this PC, or nothing the vault could
  describe changed (typos, formatting, tests only).

## Notes
- If nothing changed (`git status` clean) and nothing is unpushed, skip commit/push and say so
- If the memory lives in another repo (sysup), commit and push that repo too
- Confirm the push succeeded (`git status -sb` shows no `ahead`) before reporting done
