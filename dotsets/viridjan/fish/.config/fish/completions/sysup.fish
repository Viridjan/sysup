# sysup completions. Flags mirror `sysup --help`; --actions IDs are read
# from the script's MENU_ORDER at completion time, so they never go stale.
function __sysup_action_ids
    set -l script (command -s sysup); or return
    string replace -rf '^\s*MENU_ORDER=\((.*)\)\s*$' '$1' <(realpath $script) | string split ' '
end
# Comma-separated list: keep what is typed up to the last comma, offer the rest.
function __sysup_actions_arg
    set -l tok (commandline -ct | string replace -r '^--actions=' '')
    set -l done (string match -r '^.*,' -- $tok)
    for id in (__sysup_action_ids)
        printf '%s%s\n' "$done" $id
    end
end

complete -c sysup -f
complete -c sysup -s y -l yes -d 'Full bootstrap, no prompts'
complete -c sysup -s a -l actions -x -a '(__sysup_actions_arg)' -d 'Run these action IDs'
complete -c sysup -s u -l update -d 'Update packages + link dotfiles'
complete -c sysup -s c -l check -d 'Audit only'
complete -c sysup -l profile -x -a '(path basename -E .toml ~/Projects/sysup/profiles/*.toml)' -d 'Which machine this is'
complete -c sysup -l apps -x -a '(path basename -E .toml ~/Projects/sysup/apps/*.toml)' -d 'App set'
complete -c sysup -l desktop -x -a '(path basename -E .toml ~/Projects/sysup/desktops/*.toml) niri,kde' -d 'Desktop(s)'
complete -c sysup -l dotset -x -a '(path basename ~/Projects/sysup/dotsets/*) none' -d 'Dotfile set (with --profile)'
complete -c sysup -l pkg -x -a 'shared machine apps all-apps desktop local remove ignore' -d 'Put packages in a list'
complete -c sysup -l status -d 'Machine, apps, desktop, one-time actions, backups'
complete -c sysup -l plan -d 'Preview resolved selections'
complete -c sysup -l report-name -x -d 'Name in online reports (none = anonymous)'
complete -c sysup -l report-url -x -a 'new off default' -d 'Where online reports go'
complete -c sysup -l menu-rows -d 'The rows of the menu, for the window'
complete -c sysup -l menu-run -x -d 'Run the ticked rows of the menu, for the window'
complete -c sysup -l first-run -d 'Start or resume machine setup'
complete -c sysup -l skip-once -x -a '(__sysup_action_ids)' -d 'Mark one-time action skipped'
complete -c sysup -l restore -x -a '1 2' -d 'Restore dotset from backup'
complete -c sysup -l adopt -d 'Stow settings first (save + report)'
complete -c sysup -l deep -d 'With --check: Lynis + unowned files'
complete -c sysup -l app-sources -d 'With --check: AUR apps and flatpaks a safer source has'
complete -c sysup -l rebuild -d 'With --update: rebuild flagged packages'
complete -c sysup -l prune -d 'With --update: offer unlisted apps to uninstall'
complete -c sysup -l launchers -d 'Also clean app launchers'
complete -c sysup -l clean -d 'Also clean caches'
complete -c sysup -s h -l help -d 'Show help'
complete -c sysup -o ha -l help-actions -d 'List action IDs'
