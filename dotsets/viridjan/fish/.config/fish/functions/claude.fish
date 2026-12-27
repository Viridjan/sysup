# Launch Claude Code directly. The retry launcher's POSIX tmux command fails
# when tmux uses fish as its default shell, closing the session at startup.
function claude --wraps claude --description "Claude Code"
    # Remote Control on by itself in these projects: a project's own settings can only turn it off.
    # Not for subcommands (claude mcp ...) and one-shot runs.
    set -l root (command git rev-parse --show-toplevel 2>/dev/null)
    if contains -- "$root" ~/Projects/{supersystem,sysup,llm-wiki}
        and not string match -qr '^[a-z][a-z-]*$' -- "$argv[1]"
        and not contains -- -p $argv; and not contains -- --print $argv
        set -p argv --remote-control=(path basename $root)
    end
    # Tab title = repo name instead of the conversation's topic; not when the output goes to a file or a pipe.
    if test -n "$root"; and isatty stdout
        set -lx CLAUDE_CODE_DISABLE_TERMINAL_TITLE 1
        printf '\e]2;%s\a' (path basename $root)
        command claude $argv
        return
    end
    command claude $argv
end
