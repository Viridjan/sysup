#!/usr/bin/env python3
"""build-wiki.py OUT: write the GitHub wiki pages from README.md (Home), TODO.md and docs/*.md.

The repo is the only source: the wiki workflow overwrites the wiki on every push, so never edit it there.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BLOB = "https://github.com/Viridjan/sysup/blob/main/"


def convert(text, src):
    """Relative links: a page becomes its wiki name, any other repo file its GitHub address."""
    def link(m):
        target, _, anchor = m[1].partition("#")
        if not target or re.match(r"[a-z]+:", target):
            return m[0]
        path = (src.parent / target).resolve().relative_to(ROOT)
        if path == Path("README.md"):
            page = "Home"
        elif path == Path("TODO.md"):
            page = "TODO"
        elif path.parent == Path("docs") and path.suffix == ".md":
            page = path.stem
        else:
            page = BLOB + str(path)
        return f"]({page}{'#' + anchor if anchor else ''})"
    return re.sub(r"\]\(([^)\s]+)\)", link, text)


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    docs = {p.stem: p for p in sorted((ROOT / "docs").glob("*.md"))} | {"TODO": ROOT / "TODO.md"}
    for name, page in docs.items():
        (out / f"{name}.md").write_text(convert(page.read_text(), page))
    # Sidebar = the index without its summaries.
    side = ["**[Home](Home)** · **[Index](index)**"]
    for line in docs["index"].read_text().splitlines():
        if line.startswith("## "):
            side += ["", f"**{line[3:]}**", ""]
        elif m := re.match(r"- \[([^]]+)\]\(([^)]+)\.md\)", line):
            side.append(f"- [{m[1]}]({Path(m[2]).name})")
    readme = ROOT / "README.md"
    (out / "Home.md").write_text(convert(readme.read_text(), readme))
    (out / "_Sidebar.md").write_text("\n".join(side) + "\n")
    (out / "_Footer.md").write_text(f"Built from [README.md]({BLOB}README.md) and [docs/]({BLOB}docs): edit them there, not here.\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
