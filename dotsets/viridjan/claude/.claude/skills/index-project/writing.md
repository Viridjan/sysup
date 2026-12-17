# Map the ideas

Use the selected prose as primary evidence. Read headings and the outline
first to identify the work's central question or premise. Follow the author's
chapter order. For long works, process one chapter or scene at a time.
For non-text formats use available local extraction tools and verify readable
text and page boundaries. Flag inaccessible, scanned or unsupported material.
Do not upload binary files as renamed text. Never modify a manuscript.

## Write the map

Create `.idea-map.md` at the project root. Only update an existing file
bearing the marker below. Preserve manual annotations. If the file belongs
to the author or a source glob would ingest it, return the map inline instead.
Keep private draft details out of tracked public outputs. Do not stage files.

Start with this structure, replacing the example with the work's own ideas.
Use a Mermaid mindmap with plain labels and two-space indentation. Include
a readable Markdown key with relative links so no renderer is required.

~~~markdown
<!-- index-project:ideas:v1 -->
# The last ferry

```mermaid
mindmap
  root((Who owns the crossing))
    Inheritance
      A1 The deed names Mara
    Public access
      A2 The town paid for the ferry
    Open questions
      A3 Does the deed cover the landing
```

## Evidence
- **A1** [Chapter 1, The letter](chapters/01.md#the-letter), lines 8–12. Mara inherits the boat.
- **A2** [Council notes](notes.md#funding), lines 3–7. The town funded its purchase.
- **A3** Author question inferred from A1 and A2. The landing's ownership remains unclear.

## Connections
- A2 complicates A1 because funding and legal ownership may differ.
~~~

For fiction trace motives, relationships, turning points and unresolved
threads. For nonfiction trace claims, evidence, objections and implications.
Choose meaningful branches over filenames. Keep the overview small and put
detail in linked sections. Reuse stable IDs across branches and revisions.
Label inferences, alternate drafts and contradictions explicitly. Never turn
a brainstorm into canon. Include precise citations for both ends of a
connection. Omit unsupported branches. Escape link destinations as needed.

## Incremental refresh and checks

Keep a final Markdown source register in the map with relative path, SHA-256
of the source bytes and supported IDs for every processed source. Use
`sha256sum -- <path>` with quoted paths. Compare with the prior register.
Reuse unchanged evidence. For renamed files with matching hashes update
links. Read new or changed files, remove deleted citations, then reconsider
dependent links, questions and the central premise. Preserve evidence still
supported elsewhere. If nothing changed leave the file untouched. Never
record unread material as processed.

Check every ID resolves, links and cited passages exist, and no removed
source remains. Spot-check a cross-chapter connection against both sources.
Report the map location, missing material and any unresolved contradictions.
For LightRAG coverage gaps suggest a project-specific .lightrag.json, e.g.
`{"set":"last-ferry-book","sources":["chapters/**/*.md","notes/**/*.txt"]}`.
Use the project's actual paths and a distinct set name. The map can be
complete even when the search index is partial. Report them separately.
