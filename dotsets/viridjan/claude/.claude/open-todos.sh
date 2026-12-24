#!/usr/bin/env bash
# SessionStart/CwdChanged hook: show the open "- [ ]" items of the project's TODO.md and the "### " titles of
# its SUGGESTIONS.md (notes other sessions left for it; 2026-12-24, user: every Claude reads both).
# In ~/Projects itself: one count line per project with open items.
# Prints once per project per session (CwdChanged inside the same repo stays quiet).
set -u
in=$(cat)
event=$(jq -r '.hook_event_name // "SessionStart"' <<<"$in")
# After a compaction the list was already shown this session.
[ "$(jq -r '.source // empty' <<<"$in")" = compact ] && exit 0
sid=$(jq -r '.session_id // "x"' <<<"$in")
dir=$(jq -r '.new_cwd // .cwd // empty' <<<"$in")
dir=${dir:-$PWD}
projects="$HOME/Projects"

root=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null) || root=$dir

state="${XDG_RUNTIME_DIR:-/tmp}/claude-open-todos-$sid"
[ "$(cat "$state" 2>/dev/null)" = "$root" ] && exit 0
printf '%s' "$root" >"$state"

open_items() { grep -E '^[[:space:]]*[-*] \[ \]' "$1" 2>/dev/null | sed -E 's/^[[:space:]]*[-*] \[ \] //' | cut -c1-140; }
# Open items under their "## " section heading (items before the first heading stay top level).
grouped_items() {
  awk '/^## /{h=substr($0,4); shown=0; next}
    /^[[:space:]]*[-*] \[ \]/{
      sub(/^[[:space:]]*[-*] \[ \] /, "")
      if (h == "") { print "  - " substr($0,1,140); next }
      if (!shown) { print "  " h ":"; shown=1 }
      print "    - " substr($0,1,140) }' "$1" 2>/dev/null
}

suggestions() { sed -n 's/^### /  - /p' "$1" 2>/dev/null | cut -c1-140; }

msg='' sug=''
if [ "$root" = "$projects" ]; then
  for f in "$projects"/*/TODO.md; do
    n=$(open_items "$f" | wc -l)
    [ "$n" -gt 0 ] && msg+="  $(basename "$(dirname "$f")"): $n open"$'\n'
  done
  [ -n "$msg" ] && msg="Open TODOs in ~/Projects:"$'\n'"$msg"
  for f in "$projects"/*/SUGGESTIONS.md; do
    n=$(suggestions "$f" | wc -l)
    [ "$n" -gt 0 ] && sug+="  $(basename "$(dirname "$f")"): $n"$'\n'
  done
  [ -n "$sug" ] && sug="Suggestions in ~/Projects:"$'\n'"$sug"
else
  items=$(open_items "$root/TODO.md")
  [ -n "$items" ] && msg="Open TODOs in $(basename "$root") ($(wc -l <<<"$items")):"$'\n'"$(grouped_items "$root/TODO.md")"$'\n'
  sug=$(suggestions "$root/SUGGESTIONS.md")
  [ -n "$sug" ] && sug="Suggestions in $(basename "$root")/SUGGESTIONS.md ($(wc -l <<<"$sug"), not applied yet):"$'\n'"$sug"$'\n'
fi
msg+=$sug
[ -z "$msg" ] && exit 0

jq -n --arg m "$msg" --arg e "$event" '{systemMessage: $m,
  hookSpecificOutput: {hookEventName: $e,
    additionalContext: ("Tell the user these open TODO items and suggestions at the start of your first reply; read SUGGESTIONS.md itself before working on one:\n" + $m)}}'
