# graphify
- **graphify** (`~/.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, invoke the Skill tool with `skill: "graphify"` before doing anything else.

# TODO.md format (every project, 2026-12-22, user)
- Group open items under `## ` headings by machine or topic (the SessionStart hook shows them grouped).
- One `- [ ]` row per task; steps of the same task are indented `  - [ ]` sub-rows under it, not separate top-level rows.
- Merge items that share a trigger or a condition ("once both PCs have updated") into one row with sub-rows.
- Number every open task through the whole file: `- [ ] **1.** Task`, its steps `**1a.**`, `**1b.**`. A number never changes and is never reused; keep "Next free number: N" under the title. When listing tasks to the user, show the numbers. Keep an `## Index` table at the top: one row per section, its open tasks as number plus a few words. (2026-12-27, user)
