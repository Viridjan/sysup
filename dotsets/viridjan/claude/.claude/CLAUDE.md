# graphify
- **graphify** (`~/.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, invoke the Skill tool with `skill: "graphify"` before doing anything else.

# TODO.md format (every project, 2026-12-22, user)
- Group open items under `## ` headings by machine or topic (the SessionStart hook shows them grouped).
- One `- [ ]` row per task; steps of the same task are indented `  - [ ]` sub-rows under it, not separate top-level rows.
- Merge items that share a trigger or a condition ("once both PCs have updated") into one row with sub-rows.
- Number the open tasks as topic.task.step: headings `## 1. Topic`, tasks `- [ ] **1.03** Task`, steps `  - [ ] **1.03.a** Step`. A new task takes the next number in its topic, a new step the next letter in its task. Numbers never change and are never reused; closed tasks keep theirs. When listing tasks to the user, show the numbers. Keep an `## Index` table at the top: one row per section, its open tasks as number plus a few words. (2026-12-29, user)
