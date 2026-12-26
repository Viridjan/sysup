#!/bin/bash
# Prints the working directory, Remote Control state and session topic as statusline tags.
# The latest nonempty manual title wins over any automatic title.
INPUT=$(cat)
TRANSCRIPT=$(printf '%s' "$INPUT" | jq -r '.transcript_path // empty' 2>/dev/null)
DIR=$(printf '%s' "$INPUT" | jq -r '.workspace.current_dir // .cwd // empty' 2>/dev/null)

if [[ -f "$TRANSCRIPT" ]]; then
    # Parse JSONL independently of whitespace, retaining only two title strings.
    # Ignore incomplete/malformed lines while a transcript is being appended.
    TOPIC=$(jq -nRr '
        reduce inputs as $line ({manual: null, auto: null};
            (try ($line | fromjson) catch null) as $entry |
            if ($entry | type) != "object" then .
            elif $entry.type == "custom-title" and
                ($entry.customTitle | type) == "string" and $entry.customTitle != ""
            then .manual = $entry.customTitle
            elif $entry.type == "ai-title" and
                ($entry.aiTitle | type) == "string" and $entry.aiTitle != ""
            then .auto = $entry.aiTitle
            else . end
        ) | .manual // .auto // empty
    ' "$TRANSCRIPT" 2>/dev/null)
    # Titles derive from conversation content: never pass escape sequences
    # (e.g. OSC 52 clipboard writes) through to the terminal.
    TOPIC=$(printf '%s' "$TOPIC" | tr -d '[:cntrl:]')
fi
DIR=$(printf '%s' "$DIR" | tr -d '[:cntrl:]')
case "$DIR" in
    "$HOME") DIR='~' ;;
    "$HOME"/*) DIR="~${DIR#"$HOME"}" ;;
esac
[[ -n "$DIR" ]] && printf ' \033[38;5;146m[DIR: %s]\033[0m' "$DIR"
# The statusline JSON has no Remote Control field: a connected session has a
# bridgeSessionId in Claude Code's own record of running sessions.
SESSION=$(printf '%s' "$INPUT" | jq -r '.session_id // empty' 2>/dev/null)
if [[ -n "$SESSION" ]] && cat "$HOME"/.claude/sessions/*.json 2>/dev/null |
    jq -ne --arg id "$SESSION" 'any(inputs; .sessionId == $id and (.bridgeSessionId // "") != "")' >/dev/null 2>&1; then
    printf ' \033[38;5;114m[remote: on]\033[0m'
else
    printf ' \033[38;5;245m[remote: off]\033[0m'
fi
[[ -n "$TOPIC" ]] && printf ' \033[38;5;180m[TOPIC: %s]\033[0m' "$TOPIC"
exit 0
