source /usr/share/cachyos-fish-config/cachyos-config.fish

# CachyOS's fish_greeting runs plain `fastfetch`, which shows the CachyOS
# logo. Override it with vj-logo.txt ("Vj" in the figlet font Slant Relief) while keeping every other CachyOS default
# (info modules, layout, etc.) — a fastfetch config.jsonc file is NOT safe
# here: once ANY config.jsonc exists, an absent "modules" key means an EMPTY
# module list, not "use built-in defaults" (silently dropped all info lines
# on 2026-08-25). A CLI flag has no such trap.
function fish_greeting
    # Layout: ~/.config/fastfetch/config.jsonc. The Uptime / Age box goes under the logo, level with the Software
    # header (2026-12-18, user): title, blank and Hardware header come first, then one row per hardware line,
    # which differs per PC (disks, GPUs, screens), so they are counted.
    set -l row (math 3 + (fastfetch --pipe true -l none -s host:cpu:gpu:display:disk:memory:swap | count))
    set -l logo '' '' (cat ~/.config/fish/vj-logo.txt)  # two rows down (2026-12-18, user)
    while test (count $logo) -lt $row
        set -a logo ''
    end
    set -l age (math --scale 0 "("(date +%s)" - "(stat -c %W /)") / 86400")
    set -a logo '$2┌─────── Uptime / Age ──────' "  OS Age: $age days" "  "(fastfetch --pipe true -l none --separator ": " -s uptime)
    # Updates box (2026-12-18, user): counts from update-count (sysup-updates.timer, hourly, and after
    # every sysup --update); only read here, so the greeting stays fast. No file yet = no box.
    set -l upd ~/.cache/sysup-updates
    if test -r $upd
        set -l u (string split ' ' (cat $upd))
        set -l mins (math --scale 0 "("(date +%s)" - $u[4]) / 60")
        set -a logo '' '$2┌───────── Updates ─────────' "  Repo: $u[1]  AUR: $u[2]  Flatpak: $u[3]" "  checked $mins min ago"
    end
    set -l f (mktemp)
    printf '%s\n' $logo >$f
    fastfetch --logo-type file --logo $f
    rm -f $f
end
