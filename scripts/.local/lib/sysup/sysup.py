"""sysup's TOML side: repo lists + per-machine config → run plan, plus the small
config edits sysup's flags make. Stdlib only. Called by bash as
`python3 -B sysup.py <command> ...`; exit 2 = usage or config error (one line on stderr).

Commands:
  plan DIR                            write the run plan sysup reads
  preview                             show selections without changing config
  unused PLANDIR [DAYS]               unlisted / unused apps (default 60 days)
  report-rows                         the Report's table: L id - label of every action, O id state label of the one-time ones
  evaluate                            app evaluator: best and worst 10 (hours, launches, days not opened, score)
  score-rows                          app review rows, worst first (TSV: app mark label; mark: keep, remove or empty)
  review-save                         score-rows on stdin: save their marks
  review-pending                      apps marked to remove that are still installed (one line)
  review-list                         this machine's own apps to remove and to keep (not the shared keep list)
  unlisted PLANDIR                    source<TAB>name of explicit installs in no list
  leftovers                           home folders of uninstalled apps: path<TAB>MB<TAB>what was removed
  news SINCE                          Arch news RSS on stdin: epoch<TAB>title<TAB>link of posts after SINCE
  stale-libs                          services and apps still running replaced libraries (all of them as root)
  report-name NAME                    name shown in this machine's reports ("" = anonymous)
  add WHERE SRC NAME [TARGET]         WHERE: shared machine apps all-apps desktop local remove ignore;
                                      SRC: paru flatpak; TARGET: the machine or app set name
  move-app SRC OLD DST NEW            rename an app in every list that has it (prints the files changed)
  choose MACHINE [DOTSET]             set this PC's machine profile (and dotfile set)
  choose-apps SET                     set this PC's app set (and its dotfile set, unless another was picked)
  choose-desktops NAME...             set this PC's desktops (niri kde)
  report-url                          where failure reports go (empty = off)
  choices machines|apps|desktops      picker rows (TSV: name description current-mark hostname-mark)
  first-run [start|done]              show or record setup progress
  status                              machine, app set, desktop, features, one-time actions, last check
  setup [ID...]                       Setup rows (TSV: id category label state description; no IDs: every Setup step)
  once-done ID...                     stamp one-time actions done today
  once-skip ID                        mark a one-time action skipped
  account [NAME]                      print (or set) the GitHub account the repo menu lists
  repos                               repo menu rows (TSV: key group mark status name description)
  select-repos KEY... [--seen KEY...] save the repos to clone (names in the lists, owner/name);
                                      --seen = every repo shown, so later additions start ticked
"""
import copy
import datetime
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# scripts/.local/lib/sysup/sysup.py → repo root (resolve() follows the stow link).
DOTS = Path(os.environ["SYSUP_DOTS"]) if os.environ.get("SYSUP_DOTS") else Path(__file__).resolve().parents[4]

DEFAULTS = {
    "profile": None,   # machine: profiles/<name>.toml
    "apps": None,      # app set: apps/<name>.toml; unset = the machine's suggestion
    "desktops": None,  # desktops/<name>.toml, one or more; unset = niri
    "dotset": None,
    "paru": {"add": [], "remove": []},
    "flatpak": {"add": [], "remove": []},
    "declined": {"paru": [], "flatpak": []},
    "ignored": {"paru": [], "flatpak": []},  # unlisted installs the audit stops reporting
    "once": {},
    "select": {},   # dotfiles / repos: subsets to deploy / clone; missing = all
    "first_run": None,  # date the first run finished; unset = bare `sysup` starts it
    "features": [],  # switches on top of the machine's and app set's (by hand)
    "report": {},    # url: where failure reports go; "" = off (default: system.toml [report] ntfy); name: shown in reports (default anonymous)
    "autostart": {"add": [], "remove": []},  # login commands on top of the repo + profile lists
    "display": {},  # text_scale (applied by the dotfiles deploy)
    "evaluator": {"ignore": []},  # apps marked "to keep": never scored or reported unused
    "github": None,  # account the repo menu lists; unset = the gh login
}

# Menu groups, in display order.
GROUPS = ["packages", "health", "dotfiles", "launchers", "system", "apps", "accounts"]
# Every ID in sysup's MENU_ORDER: (group, label, description) for the menu and --status.
ACTIONS = {
    "sources": ("packages", "refresh package sources", "Package keys, mirrors and paru."),
    "install": ("packages", "upgrade and install packages", "Upgrades packages and installs the listed ones."),
    "services": ("system", "enable system services", "Turns on the listed services and firewall rules."),
    "snapper": ("system", "configure filesystem snapshots", "Snapshots of the system disk, to go back after a bad upgrade."),
    "automount": ("system", "configure disk automounting", "Choose which disks mount at startup."),
    "optimize": ("system", "apply system tuning", "CPU, GPU and system performance settings."),
    "keyboard": ("system", "configure keyboard layout", "This machine's keyboard layout."),
    "greeter": ("system", "configure login screen", "Installs and themes the login screen."),
    "keyring-pam": ("system", "configure login keyring", "Unlocks saved passwords at login."),
    "nvidia-niri": ("system", "apply niri NVIDIA VRAM fix", "Lowers niri's graphics memory use on NVIDIA."),
    "install-scripts": ("apps", "run custom installers", "Runs the listed installers; they may download and run code."),
    "fish": ("apps", "configure fish and tide", "The shell's prompt and theme."),
    "dms-plugins": ("apps", "install DMS plugins", "The listed plugins of the desktop shell."),
    "export": ("dotfiles", "save live settings to repository", "Copies live DMS settings (not colors) into the repo."),
    "claude": ("apps", "install Claude Code plugins", "Plugins, skills and MCP servers."),
    "caveman-code": ("apps", "install caveman-code", "Installs the caveman-code command."),
    "ollama": ("apps", "download Ollama model", "Downloads the local AI models."),
    "repos": ("apps", "clone selected repos", "Clones the chosen repos into ~/Projects."),
    "vms": ("apps", "prepare Windows virtual machine", "Downloads the Windows virtual machine."),
    "launchers": ("launchers", "maintain application launchers", "Removes launchers of Steam games and uninstalled apps."),
    "lostfiles": ("health", "report files owned by no package", "About a minute, report only."),
    "lynis": ("health", "run a Lynis security audit", "A few minutes, report only."),
    "app-sources": ("health", "look for safer app sources", "Finds AUR apps and flatpaks that have a safer source, and opens a table to choose each version."),
    "cleanup": ("packages", "clean up space", "Deletes old package downloads, unused Flatpak runtimes and unnamed Docker images; asks about each folder an uninstalled app left in your home."),
    "dotfiles-save": ("dotfiles", "save dotfiles", "Saves this PC's settings into the repo and reports the changes online."),
    "dotfiles-upload": ("dotfiles", "upload dotfiles to GitHub", "Commits and pushes the repo, asking before each step."),
    "stow-symlinks": ("dotfiles", "refresh configuration links", "Links the config files again."),
    "dms-import": ("dotfiles", "apply repository DMS settings", "The repo's DMS settings replace the live ones."),
    "audit": ("health", "system check (without the plan)", "Packages, firmware, malware, unused apps."),
    "prune-unlisted": ("packages", "uninstall unlisted apps", "Choose which apps in no list to uninstall."),
    "orphan-removal": ("packages", "remove orphan packages", "Removes dependencies nothing needs; runs the system check too."),
    "rebuild": ("packages", "rebuild affected packages", "Reinstalls packages that need a rebuild."),
    "pacnew-merge": ("health", "merge pending configuration files", "Compare new config files with yours; runs the system check too."),
    "git-identity": ("accounts", "set Git name and email", "The name and email on your commits."),
    "github-login": ("accounts", "log in to GitHub", "Lets this PC push to GitHub; opens the browser."),
    "ssh-key": ("accounts", "create SSH key and add it to GitHub", "Creates a key if missing and adds it to GitHub."),
    "fingerprint": ("accounts", "enroll fingerprint", "Needs a fingerprint reader."),
    "fingerprint-delete": ("accounts", "delete fingerprint", "Deletes the saved ones."),
    "fingerprint-reset": ("accounts", "reset fingerprint", "Deletes the saved ones, then adds a new one."),
    "surface-secureboot": ("accounts", "enroll linux-surface Secure Boot key", "Lets the Surface kernel start with Secure Boot on."),
}
# One-time setup actions, stamped in [once].
ONCE = ["services", "snapper", "automount", "optimize", "keyboard", "greeter", "keyring-pam",
        "nvidia-niri", "install-scripts", "fish", "claude", "caveman-code", "dms-plugins", "ollama",
        "vms", "git-identity", "github-login", "ssh-key", "fingerprint", "surface-secureboot"]
# Offered only when this PC has every feature (or desktop) named.
ONCE_FEATURE = {"nvidia-niri": "nvidia niri", "ollama": "ollama-model", "vms": "windows-vm", "surface-secureboot": "linux-surface",
                # The DMS greeter and shell run on niri; KDE alone has its own.
                "greeter": "niri", "keyring-pam": "niri", "dms-plugins": "niri"}


class ConfigError(Exception):
    """A TOML file cannot be parsed or an argument is invalid; message says what to do."""


# ─── Repo + local config ─────────────────────────────────

def _toml(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} is not valid TOML ({e}) — fix or delete it") from None


@dataclass
class Repo:
    root: Path
    packages: dict = field(default_factory=dict)
    profiles: dict = field(default_factory=dict)   # machines
    apps: dict = field(default_factory=dict)       # app sets
    desktops: dict = field(default_factory=dict)
    dotsets: list = field(default_factory=list)

    def stow_pkgs(self, dotset, profile=None):
        """Stow packages in a set; profile-named dirs hold machine files, not packages.
        `<pkg>@<profile>` replaces `<pkg>` on that profile (alone if no `<pkg>`);
        variants for other profiles are skipped."""
        d = self.root / "dotsets" / str(dotset)
        if dotset in (None, "none") or not d.is_dir():
            return []
        # A symlinked dir is a renamed profile's old name (desktop → vj_desktop), not a package.
        names = [p.name for p in d.iterdir() if p.is_dir() and not p.is_symlink() and p.name not in self.profiles]
        mine = {n.split("@", 1)[0]: n for n in names if n.endswith(f"@{profile}")}
        return sorted(mine.get(n, n) for n in names if "@" not in n) \
            + sorted(v for b, v in mine.items() if b not in names)


def load_repo(dots: Path = DOTS) -> Repo:
    load = lambda d: {p.stem: _toml(p) for p in sorted((dots / d).glob("*.toml"))}
    sets = dots / "dotsets"
    return Repo(
        root=dots,
        packages=_toml(dots / "system.toml"),
        profiles=load("profiles"),
        apps=load("apps"),
        desktops=load("desktops"),
        dotsets=sorted(p.name for p in sets.iterdir() if p.is_dir()) if sets.is_dir() else [],
    )


def config_path() -> Path:
    if os.environ.get("SYSUP_CONFIG"):
        return Path(os.environ["SYSUP_CONFIG"])
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "sysup/config.toml"


def _merge_defaults(raw: dict) -> dict:
    """Values of a config file over DEFAULTS."""
    cfg = copy.deepcopy(DEFAULTS)
    for k, v in raw.items():
        if isinstance(cfg.get(k), dict) and isinstance(v, dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    return cfg


def load_local(path: Path | None = None) -> dict:
    """Full-shape config: file values over defaults, so callers never KeyError."""
    cfg = _merge_defaults(_toml(path or config_path()))
    for k in ("repos", "repos_seen"):  # this repo was called dots until 2026-12-13
        if isinstance(cfg["select"].get(k), list):
            cfg["select"][k] = ["sysup" if r == "dots" else r for r in cfg["select"][k]]
    if "kde" in cfg["features"]:   # KDE was a feature until 2026-12-14
        cfg["features"].remove("kde")
        cfg["desktops"] = cfg["desktops"] or ["niri", "kde"]
    if cfg["desktops"]:
        cfg["desktops"] = with_niri(cfg["desktops"])
    return cfg


def with_niri(desktops) -> list:
    """niri is always installed (2026-12-17, user: no KDE alone); other desktops come next to it."""
    return ["niri", *sorted({d for d in desktops if d != "niri"})]


def _val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float, datetime.date)):
        return v.isoformat() if isinstance(v, datetime.date) else str(v)
    if isinstance(v, list):
        return "[" + ", ".join(_val(x) for x in v) + "]"
    if isinstance(v, dict):   # inline table (a nested table below the first level)
        return "{" + ", ".join(f"{_key(k)} = {_val(x)}" for k, x in v.items() if x is not None) + "}"
    # JSON strings are valid TOML basic strings, except a raw DEL (TOML rejects it)
    return json.dumps(str(v), ensure_ascii=False).replace("\x7f", "\\u007f")


def _key(k) -> str:
    return k if re.fullmatch(r"[A-Za-z0-9_-]+", k) else json.dumps(k, ensure_ascii=False).replace("\x7f", "\\u007f")


def dumps(d: dict) -> str:
    """Minimal TOML writer: top-level scalars, then one level of tables. None is omitted."""
    out = [f"{_key(k)} = {_val(v)}" for k, v in d.items() if v is not None and not isinstance(v, dict)]
    for k, v in d.items():
        if isinstance(v, dict):
            out += ["", f"[{_key(k)}]"] + [f"{_key(sk)} = {_val(sv)}" for sk, sv in v.items() if sv is not None]
    return "\n".join(out) + "\n"


# sysup rewrites the whole file, so hand-written comments would vanish without notice.
CONFIG_HEADER = "# Written by sysup (sysup --pkg/--profile/--apps...). Values edited by hand stay; comments are not kept.\n"


def save_local(cfg: dict, path: Path | None = None) -> None:
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(CONFIG_HEADER + dumps(cfg))
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def migrate_config() -> str:
    """Move the pre-sysup config (~/.config/vjupdate/config.toml) once.
    vj's [last] ticks become [select]; other [last] keys are dropped."""
    new = config_path()
    if os.environ.get("SYSUP_CONFIG") or new.exists():
        return ""
    old = new.parent.parent / "vjupdate/config.toml"
    if not old.exists():
        return ""
    raw = _toml(old)
    last = raw.pop("last", {})
    sel = {k: last[k] for k in ("dotfiles", "repos") if k in last}
    if sel:
        raw["select"] = sel
    save_local(_merge_defaults(raw), new)
    old.unlink()
    return f"moved {old} → {new}"


# usage_types reads the part before the parenthesis: "Newly added" in --plan.
NEW_HEADING = "# Newly added (sysup --pkg): move into a group"


def add_to_list(path: Path, section: str, name: str) -> None:
    """Append name to `[section] install` in a hand-written TOML file, keeping its
    comments. Writes only if the result parses and contains the name."""
    text = path.read_text() if path.exists() else ""
    try:
        if name in tomllib.loads(text).get(section, {}).get("install", []):
            return
    except tomllib.TOMLDecodeError:
        pass   # the post-edit parse check below reports it
    head = re.search(rf"^\[{re.escape(section)}\][ \t]*$", text, re.M)
    item = json.dumps(name)
    if not head:
        new = text.rstrip("\n") + f"\n\n[{section}]\ninstall = [\n    {item},\n]\n"
    else:
        nxt = re.compile(r"^\[", re.M).search(text, head.end())
        end = nxt.start() if nxt else len(text)
        key = re.compile(r"^install[ \t]*=[ \t]*\[", re.M).search(text, head.end(), end)
        if not key:
            new = text[:head.end()] + f"\ninstall = [\n    {item},\n]" + text[head.end():]
        elif (rest := text[key.end():].split("\n", 1)[0].strip()) == "" or rest.startswith("#"):
            close = re.compile(r"^\][ \t]*$", re.M).search(text, key.end())  # multi-line array
            if not close:
                raise ConfigError(f"{path}: cannot find the end of [{section}] install")
            # Under its own heading, else it counts as the last group (2026-12-23, user).
            own = re.compile(rf"^    {re.escape(NEW_HEADING)}\n(?:[ \t]*\".*\n)*", re.M).search(text, key.end(), close.start())
            at = own.end() if own else close.start()
            new = text[:at] + ("" if own else f"    {NEW_HEADING}\n") + f"    {item},\n" + text[at:]
        else:   # single-line array: items follow `[` on the same line
            new = text[:key.end()] + f"{item}, " + text[key.end():]
    try:
        ok = name in tomllib.loads(new).get(section, {}).get("install", [])
    except tomllib.TOMLDecodeError:
        ok = False
    if not ok:
        raise ConfigError(f"{path}: could not add {name} to [{section}] install — edit it by hand")
    tmp = path.with_name(path.name + ".tmp")   # a cut-off write must not truncate the repo list
    tmp.write_text(new)
    os.replace(tmp, path)


def host_profile(repo: Repo, host: str):
    """First profile whose `hostname` is a substring of host."""
    for name, prof in repo.profiles.items():
        if prof.get("hostname") and prof["hostname"].lower() in host.lower():
            return name
    return None


# ─── Resolution + run plan ───────────────────────────────

def _uniq(items):
    return list(dict.fromkeys(items))


def layers(repo: Repo, cfg: dict) -> list:
    """The TOML files this PC's lists add up from, the base first: every PC, desktops, machine, app set
    (2026-12-23, user). Where two set the same thing, the later one wins."""
    return [repo.packages, *(repo.desktops.get(d, {}) for d in cfg.get("desktops") or ["niri"]),
            repo.profiles.get(cfg.get("profile"), {}), repo.apps.get(cfg.get("apps"), {})]


def layered(repo: Repo, cfg: dict, src: str, fld: str) -> list:
    """`[src] fld` of every layer, deduped."""
    return _uniq(x for layer in layers(repo, cfg) for x in layer.get(src, {}).get(fld, []))


def _field(v) -> str:
    """A plan-file field: empty is `-`, bools are TOML-style, the rest str()."""
    if v is None or v == "":
        return "-"
    return ("true" if v else "false") if isinstance(v, bool) else str(v)


def _layer_files(repo: Repo, cfg: dict):
    """(file name, layer) pairs, in the order of layers()."""
    names = ["system.toml", *(f"desktops/{d}.toml" for d in cfg.get("desktops") or ["niri"]),
             f"profiles/{cfg.get('profile')}.toml", f"apps/{cfg.get('apps')}.toml"]
    return zip(names, layers(repo, cfg))


def _wanted(entry: dict, feats) -> bool:
    return not entry.get("feature") or entry["feature"] in feats


def resolve(repo: Repo, cfg: dict) -> dict:
    """install = every layer + local add − local remove − declined − skip."""
    out = {}
    skip = layered(repo, cfg, "paru", "skip")
    feats = features(repo, cfg)
    for src in ("paru", "flatpak"):
        # Nothing uninstalls a local remove: an installed one shows up in prune-unlisted.
        drop = set(cfg[src]["remove"]) | set(cfg["declined"][src]) | (set(skip) if src == "paru" else set())
        out[f"{src}_install"] = [p for p in _uniq(layered(repo, cfg, src, "install") + cfg[src]["add"]) if p not in drop]
    out["ignore"] = _uniq(cfg["ignored"]["paru"] + cfg["ignored"]["flatpak"])
    # Audit membership ignores [declined]: a declined package is still known. A local remove is
    # not: installed here, it is unlisted, so prune-unlisted offers it.
    out["listed"] = _uniq([p for src in ("paru", "flatpak")
                           for p in layered(repo, cfg, src, "install") + cfg[src]["add"] if p not in cfg[src]["remove"]])
    # keep names are known (never unlisted) but not wanted: an orphaned one is removed (2026-12-18, Plancia jfsutils).
    out["known"] = _uniq(out["listed"] + [p for src in ("paru", "flatpak")
                                          for p in layered(repo, cfg, src, "keep") if p not in cfg[src]["remove"]])
    out["paru_hold"] = layered(repo, cfg, "paru", "hold")
    out["paru_pin"] = layered(repo, cfg, "paru", "pin")
    out["paru_skip"] = skip
    # Lists with no local overrides.
    for key, (src, fld) in {"systemd_enable": ("systemd", "enable"), "systemd_user": ("systemd", "user"),
                            "npm_install": ("npm", "install"), "uv_install": ("uv", "install"),
                            "codium_install": ("codium", "install"), "ufw_allow": ("ufw", "allow"),
                            "not_joysticks": ("input", "not_joysticks"), "claude_plugins": ("claude", "plugins"),
                            "codex_skills": ("codex", "skills"), "claude_skills": ("claude", "skills"), "ollama_models": ("ollama", "models"),
                            "compose": ("docker", "compose"), "systemd_mask": ("systemd", "mask"),
                            "systemd_disable": ("systemd", "disable"), "audit_ignore_units": ("audit", "ignore_units"),
                            "groups": ("groups", "add"), "launcher_hide": ("launcher", "hide_in_niri"),
                            "obsolete_paths": ("obsolete", "paths")}.items():
        out[key] = layered(repo, cfg, src, fld)
    # App settings: [[ini]] entries (file, section, key, value, app) and [mime] "<app>.desktop" = [types].
    ini = [e for layer in layers(repo, cfg) for e in layer.get("ini", [])]
    bad = [e for e in ini if not isinstance(e, dict) or not e.get("file") or not e.get("key")]
    if bad:
        raise ConfigError(f"[[ini]] entry needs file and key: {bad[0]}")
    out["ini"] = _uniq("\t".join(_field(e.get(f)) for f in ("file", "section", "key", "value", "app")) for e in ini)
    out["mime"] = _uniq(f"{app}\t{t}" for layer in layers(repo, cfg) for app, types in layer.get("mime", {}).items()
                        for t in types)
    # Units restarted when their packages change ([restart.user] / [restart.system]): kind, unit, packages.
    restart = {}
    for layer in layers(repo, cfg):
        for kind in ("system", "user"):
            for unit, pkgs in layer.get("restart", {}).get(kind, {}).items():
                restart[(kind, unit)] = _uniq(restart.get((kind, unit), []) + list(pkgs))
    out["restart"] = [f"{k}\t{u}\t{' '.join(p)}" for (k, u), p in restart.items()]
    # MCP servers ([mcp.<name>], later layers win): name, command, codex 0/1, Codex startup ms ("-": none), env…
    servers = {}
    for layer in layers(repo, cfg):
        servers.update(layer.get("mcp", {}))
    bad = [n for n, m in servers.items() if not isinstance(m, dict) or not m.get("command")]
    if bad:
        raise ConfigError(f"[mcp.{bad[0]}] needs a command")
    out["mcp"] = ["\t".join([n, m["command"], "1" if m.get("codex") else "0", str(m.get("codex_timeout_ms") or "-"),
                              *m.get("env", [])]) for n, m in servers.items()]
    # [[etc]] files (later layers win per path): path, mode, content file (written by write_plan), after. src = content here.
    etc = {}
    for fname, layer in _layer_files(repo, cfg):
        for e in layer.get("etc", []):
            if not isinstance(e, dict):
                raise ConfigError(f"{fname}: [[etc]] entry must be a table: {e}")
            path, mode, after = str(e.get("path", "")), str(e.get("mode", "0644")), str(e.get("after", ""))
            if not re.fullmatch(r"/etc/[^\0\t\n]+", path) or ".." in path.split("/"):
                raise ConfigError(f"{fname}: [[etc]] path must be absolute under /etc, no '..': {path!r}")
            if not re.fullmatch(r"0?[0-7]{3,4}", mode) or not isinstance(e.get("content"), str) or re.search(r"[\t\n]", after):
                raise ConfigError(f"{fname}: [[etc]] {path} needs string content, an octal mode (0644) and a one-line after: {mode!r}")
            if _wanted(e, feats):
                etc[path] = (mode, e["content"], after)
    out["etc"] = [(p, m, c, a) for p, (m, c, a) in etc.items()]
    # [[flatpak_override]]: app, then its `flatpak override --user` args (later layers win per app).
    ov = {}
    for fname, layer in _layer_files(repo, cfg):
        for e in layer.get("flatpak_override", []):
            if not isinstance(e, dict) or not e.get("app") or not isinstance(e.get("args", []), list):
                raise ConfigError(f"{fname}: [[flatpak_override]] needs app and args = [...]: {e}")
            if _wanted(e, feats):
                ov[e["app"]] = [str(a) for a in e.get("args", [])]
    out["flatpak_override"] = ["\t".join([a, *args]) for a, args in ov.items()]
    # [pacnew] keep / discard: files whose .pacnew sysup settles without pacdiff.
    out["pacnew"] = [f"{k}\t{p}" for k in ("keep", "discard") for p in layered(repo, cfg, "pacnew", k)]
    # Login commands (niri spawn-sh-at-startup).
    auto = cfg["autostart"]
    out["autostart"] = [c for c in _uniq(layered(repo, cfg, "autostart", "apps") + auto["add"])
                        if c not in auto["remove"]]
    return out


def features(repo: Repo, cfg: dict) -> list:
    """Switches of every layer plus this PC's own (local `features`)."""
    return _uniq([f for layer in layers(repo, cfg) for f in layer.get("features", [])] + cfg["features"])


def report_url(repo: Repo, cfg: dict) -> str:
    """Failure-report topic: local [report] url (may be "" = off) over system.toml [report] ntfy."""
    return cfg["report"].get("url", repo.packages.get("report", {}).get("ntfy", ""))


def listed_repos(repo: Repo, cfg: dict) -> list:
    """[[repo]] entries of every layer, one per name (the later layer wins): cloned without a repo-menu choice."""
    return list({p["name"]: p for layer in layers(repo, cfg) for p in layer.get("repo", [])}.values())


def selected_projects(repo: Repo, cfg: dict, repos_selected, repos_seen) -> tuple:
    # [[repo]] entries added after the last repo-menu save (not in seen) count as selected.
    projects = [p for p in listed_repos(repo, cfg) if repos_selected is None or p["name"] in repos_selected
                or repos_seen is not None and p["name"] not in repos_seen]
    picked = [(s.split("/", 1)[1], GH_URL.format(s)) for s in repos_selected or [] if "/" in s]
    repo_entries = [(p["name"], p["url"]) for p in projects] + picked
    clone_destinations = {}
    for name, url in repo_entries:
        if not re.fullmatch(r"[a-zA-Z0-9._-]+", name) or name in (".", ".."):
            raise ConfigError(f"invalid project directory: {name}")
        if clone_destinations.setdefault(name, url) != url:
            raise ConfigError(f"selected repositories share a clone directory: {name}")
    return projects, clone_destinations


def _grid(title: str, names: list, width: int) -> list:
    """One table: a title rule with the count, then the names in as many columns as fit."""
    if not names:
        return []
    return [f"── {title} ({len(names)}) " + "─" * max(0, width - len(title) - len(str(len(names))) - 7),
            *("  " + line for line in _columns(names, width - 2)), ""]


def _columns(names: list, width: int) -> list:
    """The names in as many columns as fit."""
    col = max(map(len, names)) + 2
    nrows = -(-len(names) // max(1, width // col))
    return ["".join(n.ljust(col) for n in names[r::nrows]).rstrip() for r in range(nrows)]


def _table(title: str, header: tuple, rows: list, width: int) -> list:
    """One table with aligned columns (rows are tuples)."""
    if not rows:
        return []
    w = [max(len(str(x)) for x in col) for col in zip(header, *rows)]
    line = lambda r: "  " + "  ".join(str(x).ljust(n) for x, n in zip(r, w)).rstrip()
    out = [f"── {title} ({len(rows)}) " + "─" * max(0, width - len(title) - len(str(len(rows))) - 7),
           line(header), "  " + "  ".join("─" * n for n in w)]
    return out + [line(r) for r in rows] + [""]


def usage_types(*files: Path) -> dict:
    """{name: heading} from the `# Heading` comment above each item of every `install = [`
    array (the usage groups in the repo lists). First comment line wins."""
    out = {}
    for f in files:
        if not f.exists():
            continue
        head, inside, prev_comment = "Other", False, False
        for line in f.read_text().splitlines():
            t = line.strip()
            if m := re.match(r"install\s*=\s*\[(.*)", t):
                head = "Other"
                body = m.group(1).split("#", 1)[0]
                for name in re.findall(r'"([^"]+)"', body.split("]")[0]):
                    out.setdefault(name, head)
                inside = "]" not in body   # a same-line `]` ends the block
            elif inside and t.startswith("["):   # next [section]: array was never closed
                inside = False
            elif inside and t.startswith("]"):
                inside = False
            elif inside and t.startswith("#"):
                text = t.lstrip("# ").strip()
                # A block's first line is the heading; `# pkg: why` and `# app.id …` are item notes.
                if not prev_comment and text and not (text[0].islower() and re.match(r"[\w.+@-]+:\s|\S*\.\S*\s", text)):
                    head = re.split(r"\s+[—(-]\s*|:\s|\s*\(", text, maxsplit=1)[0] or head
                prev_comment = True
                continue
            elif inside:
                for name in re.findall(r'"([^"]+)"', t.split("#", 1)[0]):
                    out.setdefault(name, head)
            prev_comment = False
    return out


def preview_text(plan: Path, choice: str, feats: list, width: int = 100,
                 groups: dict | None = None) -> str:
    """`sysup --plan`: the resolved plan as one table per use (install, services...)."""
    rd = lambda n: [r for r in (plan / f"{n}.list").read_text().splitlines() if r] if (plan / f"{n}.list").exists() else []
    out = [choice, f"Features: {', '.join(feats) or 'none'}", ""]
    groups = groups or {}
    by = {}
    for n in rd("paru-install") + rd("flatpak-install"):
        by.setdefault(groups.get(n, "Added on this machine"), []).append(n)
    for head in sorted(by, key=lambda h: (h == "Added on this machine", h.lower())):
        out += _grid(head, sorted(by[head]), width)
    tools = [(n, "npm") for n in rd("npm-install")] + [(n, "uv") for n in rd("uv-install")] \
        + [(n, "codium") for n in rd("codium-install")]
    out += _table("Command-line tools", ("tool", "installer"), tools, width)
    out += _grid("System services enabled", rd("systemd-enable"), width)
    out += _grid("User services enabled", rd("systemd-user"), width)
    out += _grid("Dotfile packages linked", rd("stow"), width)
    out += _table("Repositories cloned into ~/Projects", ("name", "url"),
                  [tuple(r.split("\t", 1)) if "\t" in r else (r.rsplit("/", 1)[-1].removesuffix(".git"), r)
                   for r in rd("projects")], width)
    return "\n".join(out).rstrip() + "\n"


# Local AI configs, deployed only where local models run (user, 2026-12-13: vj_desktop only).
STOW_FEATURE = {"cave": "ollama-model"}
# A settings package goes only to PCs whose lists install its app, however it is installed: pacman/AUR,
# flatpak, npm, uv, Claude plugin or VSCodium extension (2026-12-22, user). No entry = every PC.
# VSCodium is gone (2026-12-28); its entry unlinks the folder that ignored files keep alive on other PCs (TODO 1.08).
STOW_APP = {"brave": "brave-origin-bin", "vesktop": "vesktop-bin", "VSCodium": "vscodium", "nicotine": "nicotine+",
            "torbrowser": "torbrowser-launcher", "kitty": "kitty", "fastfetch": "fastfetch", "claude": "claude-code",
            "micro": "micro", "caveman": "caveman", "dms": "dux-shell", "fish": "fish",
            "paru": "paru", "spotifast": "spotifast-bin", "voxtype": "voxtype-bin",
            "dmusic": "dux-music-git", "gridcraft": "gridcraft-bin"}
# Stowed even when [select] dotfiles leaves it out: sysup's own user units (2026-12-22, user).
STOW_ALWAYS = {"systemd-user"}


def installed_apps(r: dict) -> set:
    """Names of everything this PC's lists install or keep, by any route."""
    return (set(r["known"]) | set(r["codium_install"])   # known = listed + keep (what the OS installer put in)
            | {re.split(r"[\s\[]", e, maxsplit=1)[0] for e in r["npm_install"] + r["uv_install"]}
            | {e.split()[-1].split("@", 1)[0] for e in r["claude_plugins"]})


def _deps(projects) -> list:
    return _uniq([d for p in projects if p.get("build") for d in p.get("deps", [])])


def project_deps(repo: Repo) -> set:
    """Build tools of the projects this PC clones; empty when no machine is chosen yet."""
    try:
        cfg = effective(repo, persist=False)
    except ConfigError:
        return set()
    return set(_deps(selected_projects(repo, cfg, cfg["select"].get("repos"), cfg["select"].get("repos_seen"))[0]))


def write_plan(repo: Repo, cfg: dict, outdir: Path, stow_selected=None, repos_selected=None,
               repos_seen=None) -> None:
    """The list files sysup reads, plus a sourceable `env`."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    r = resolve(repo, cfg)
    dotset = cfg.get("dotset")
    feats = features(repo, cfg)
    base = lambda p: p.split("@", 1)[0]
    apps = installed_apps(r)
    stow = [p for p in repo.stow_pkgs(dotset, cfg.get("profile"))
            if STOW_FEATURE.get(base(p)) in (None, *feats) and STOW_APP.get(base(p)) in (None, *apps)]
    if stow_selected is not None:   # selections name the base package
        stow = [p for p in stow if base(p) in stow_selected or base(p) in STOW_ALWAYS]
    projects, clone_destinations = selected_projects(repo, cfg, repos_selected, repos_seen)
    # Build tools of the projects cloned here ([[repo]] `deps`): only PCs that build them get them,
    # even when the app review marked one to remove (cmake, 2026-12-15).
    deps = _deps(projects)
    drop = set(cfg["declined"]["paru"]) | set(r["paru_skip"])
    files = {
        "known-packages.list": _uniq(r["known"] + deps),
        "listed-packages.list": _uniq(r["listed"] + deps),
        "paru-install.list": _uniq(r["paru_install"] + [d for d in deps if d not in drop]),
        "paru-hold.list": r["paru_hold"], "paru-pin.list": r["paru_pin"], "paru-skip.list": r["paru_skip"],
        "ignore.list": r["ignore"],
        "systemd-enable.list": r["systemd_enable"], "systemd-user.list": r["systemd_user"],
        "npm-install.list": r["npm_install"], "uv-install.list": r["uv_install"],
        "codium-install.list": r["codium_install"], "ufw-allow.list": r["ufw_allow"], "not-joysticks.list": r["not_joysticks"], "claude-plugins.list": r["claude_plugins"], "obsolete-paths.list": r["obsolete_paths"],
        "codex-skills.list": r["codex_skills"], "claude-skills.list": r["claude_skills"], "ollama-models.list": r["ollama_models"], "compose.list": r["compose"], "mcp.list": r["mcp"], "restart.list": r["restart"], "ini.list": r["ini"], "mime.list": r["mime"],
        "systemd-mask.list": r["systemd_mask"], "systemd-disable.list": r["systemd_disable"],
        "audit-ignore-units.list": r["audit_ignore_units"], "groups.list": r["groups"],
        "launcher-hide.list": r["launcher_hide"],
        "flatpak-override.list": r["flatpak_override"], "pacnew.list": r["pacnew"],
        "etc.list": [f"{p}\t{m}\t{outdir / 'etc' / str(n)}\t{a or '-'}" for n, (p, m, _, a) in enumerate(r["etc"])],
        "flatpak-install.list": r["flatpak_install"],
        "projects.list": [f"{name}\t{url}" for name, url in clone_destinations.items()], "stow.list": stow,
        "project-builds.list": [f'{p["name"]}\t{p["build"]}' for p in projects if p.get("build")],
        "replaced-files.list": [f"{pkg}\t{f}" for pkg, paths in
                                repo.packages.get("obsolete", {}).get("replaced", {}).items() for f in paths],
    }
    for name, items in files.items():
        (outdir / name).write_text("".join(f"{i}\n" for i in items))
    (outdir / "etc").mkdir(exist_ok=True)
    for old in (outdir / "etc").iterdir():
        old.unlink()
    for n, (_, _, content, _) in enumerate(r["etc"]):
        (outdir / "etc" / str(n)).write_text(content)
    # Included by config.kdl as cfg/autostart.kdl; json.dumps escapes " and \\ the KDL way.
    (outdir / "autostart.kdl").write_text("// Generated by sysup from [autostart] (desktop, app set, machine, local config).\n"
        + "".join(f"spawn-sh-at-startup {json.dumps(c, ensure_ascii=False)}\n" for c in r["autostart"]))
    set_dir = "" if dotset in (None, "none") else str(repo.root / "dotsets" / dotset)
    env = {"SYSUP_PROFILE": cfg.get("profile") or "", "SYSUP_APPS": cfg.get("apps") or "",
           "SYSUP_DESKTOPS": " ".join(cfg.get("desktops") or ["niri"]), "SYSUP_DOTSET": dotset or "none",
           "SYSUP_DOTSET_DIR": set_dir, "SYSUP_FEATURES": " ".join(feats),
           "SYSUP_TEXT_SCALE": str(cfg["display"].get("text_scale", "")),
           # Failure reports (ntfy topic); a local `[report] url = ""` turns them off.
           "SYSUP_REPORT_URL": report_url(repo, cfg),
           "SYSUP_REPORT_NAME": str(cfg["report"].get("name", "")),  # reports are anonymous unless set
           # profile set_hostname: the services action makes it this machine's hostname
           "SYSUP_SET_HOSTNAME": str(repo.profiles.get(cfg.get("profile"), {}).get("set_hostname", "")),
           # profile keyboard = "layout [variant]": system keymap + KDE (_keyboard_layout)
           "SYSUP_KEYBOARD": str(repo.profiles.get(cfg.get("profile"), {}).get("keyboard", "us intl")),
           # [kde] wallpaper (later layers win): a file in ~/.local/share/wallpapers, set in Plasma (_kde_wallpaper)
           "SYSUP_KDE_WALLPAPER": next((str(l["kde"]["wallpaper"]) for l in reversed(layers(repo, cfg))
                                        if l.get("kde", {}).get("wallpaper")), "")}
    (outdir / "env").write_text("".join(f"{k}={shlex.quote(v)}\n" for k, v in env.items()))


# Renamed profiles: a local config naming the old one is moved to the new name.
PROFILE_RENAMES = {"desktop": "vj_desktop", "surface": "vj_surface"}  # 2026-12-08, 2026-12-14


def suggested_dotset(repo: Repo, apps) -> str:
    name = repo.apps.get(apps, {}).get("dotset", "none")
    return name if name in repo.dotsets else "none"


def effective(repo: Repo, persist=True) -> dict:
    """Local config with every unset or stale choice filled in: the machine from the hostname,
    the app set from the machine, the dotfile set from the app set."""
    cfg = load_local()
    new = PROFILE_RENAMES.get(cfg.get("profile"))
    if new and new in repo.profiles:
        cfg["profile"] = new
        if persist:
            raw = load_local()
            raw["profile"] = new
            save_local(raw)
    if cfg.get("profile") not in repo.profiles:
        host = os.environ.get("HOSTNAME") or socket.gethostname()
        cfg["profile"] = host_profile(repo, host)
        if not cfg["profile"]:
            raise ConfigError(f"no profile for host '{host}' — run 'sysup --profile NAME' "
                              f"({', '.join(repo.profiles)})")
    if cfg["apps"] not in repo.apps:
        cfg["apps"] = repo.profiles[cfg["profile"]].get("apps")
    cfg["desktops"] = with_niri(d for d in cfg["desktops"] or [] if d in repo.desktops)
    if cfg["dotset"] != "none" and cfg["dotset"] not in repo.dotsets:
        cfg["dotset"] = suggested_dotset(repo, cfg["apps"])
    return cfg


# ─── Unlisted / unused apps (report only) ────────────────
# Usage comes from DMS (Dux), which already records it:
#   appusage.json  last launch per desktop ID (DMS launcher only)
#   wellbeing/db   focused seconds per window app_id per day (all windows)

STATE = Path.home() / ".local/state/dms"
DAY = re.compile(rb'\{"date":"(\d{4}-\d{2}-\d{2})","active":\d+,"apps":(\{[^{}]*\})\}')


def _run(*cmd) -> list:
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.split()


def detect_explicit() -> dict:
    """{name: source} for explicitly installed pacman packages and flatpak apps."""
    found = {}
    for src, cmd in (("paru", ["pacman", "-Qeq"]), ("flatpak", ["flatpak", "list", "--app", "--columns=application"])):
        try:
            found |= dict.fromkeys(subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.split(), src)
        except (OSError, subprocess.SubprocessError):
            pass
    return found


def usage(state: Path = STATE) -> dict:
    """What DMS recorded, by lowercased id: `seen` (unix seconds), `launches` (count),
    `secs` ({id: {day: focused seconds}}); `first` = first tracked day or None."""
    out = {"seen": {}, "launches": {}, "secs": {}, "first": None}

    def put(key, t):
        out["seen"][key] = max(out["seen"].get(key, 0), t)

    try:
        rank = json.loads((state / "appusage.json").read_text()).get("appUsageRanking", {})
    except (OSError, ValueError):
        rank = {}
    for key, v in rank.items():
        key = key.lower()
        put(key, v.get("lastUsed", 0) / 1000)
        out["launches"][key] = out["launches"].get(key, 0) + v.get("usageCount", 0)
    try:
        # ponytail: regex over the BoltDB file instead of a bolt reader; values
        # are plain JSON. Breaks if DMS changes the record shape → empty result.
        raw = (state / "wellbeing/db").read_bytes()
    except OSError:
        raw = b""
    for date, apps_json in DAY.findall(raw):
        date = date.decode()
        try:   # a stale bolt page can hold a cut-off record: skip it, don't fail the audit
            day = time.mktime(time.strptime(date, "%Y-%m-%d")) + 86399
            rec = json.loads(apps_json)
        except ValueError:
            continue
        out["first"] = min(out["first"] or date, date)
        for app, secs in rec.items():
            put(app.lower(), day)
            # Old pages repeat a day with smaller totals: the largest is the final one.
            days = out["secs"].setdefault(app.lower(), {})
            days[date] = max(days.get(date, 0), secs)
    return out


def last_seen(state: Path = STATE) -> tuple:
    """({lowercased id: unix seconds}, first tracked day or None)."""
    u = usage(state)
    return u["seen"], u["first"]


def desktop_keys(path: Path) -> set | None:
    """Names a window or launcher entry may use for this app. None if hidden;
    empty for terminal apps (they never get their own window)."""
    keys = {path.stem, path.stem.rsplit(".", 1)[-1]}  # org.gnome.Nautilus → Nautilus
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:  # dangling link or vanished file
        return None
    for line in lines:
        if line.startswith("[") and line != "[Desktop Entry]":
            break
        k, _, v = line.partition("=")
        v = v.strip()
        if (k == "NoDisplay" and v.lower() == "true") or (k == "Hidden" and v.lower() == "true"):
            return None
        if k == "Terminal" and v.lower() == "true":
            return set()
        if k == "StartupWMClass":
            keys.add(v)
        if k == "Exec" and v.split() and Path(v.split()[0]).name != "flatpak":
            keys.add(Path(v.split()[0]).name)
    return {k.lower() for k in keys}


def apps() -> dict:
    """{package or flatpak ID: keys} for everything with a visible launcher."""
    out = {}
    explicit = _run("pacman", "-Qeq")
    for line in subprocess.run(["pacman", "-Ql", *explicit] if explicit else ["true"],
                               capture_output=True, text=True, check=True).stdout.splitlines():
        pkg, _, f = line.partition(" ")
        p = Path(f)
        if p.parent == Path("/usr/share/applications") and p.suffix == ".desktop":
            keys = desktop_keys(p)
            if keys is not None:
                out.setdefault(pkg, set()).update(keys | ({pkg} if keys else set()))
    try:
        fl = _run("flatpak", "list", "--app", "--columns=application")
    except (OSError, subprocess.CalledProcessError):
        fl = []
    for app in fl:
        keys = {app.lower(), app.rsplit(".", 1)[-1].lower()}
        for root in ("/var/lib/flatpak", str(Path.home() / ".local/share/flatpak")):
            d = Path(root, "exports/share/applications", app + ".desktop")
            if d.exists():
                keys |= desktop_keys(d) or set()
        out[app] = keys
    return out


def listed_names(plan: Path) -> set:
    """Every package/flatpak name a plan list mentions (installed, skipped, ignored...)."""
    listed = set()
    for name in ("known-packages.list", "paru-install.list", "paru-skip.list",
                 "flatpak-install.list", "ignore.list"):
        try:
            listed |= set((plan / name).read_text().split())
        except OSError:
            pass
    return listed


def unlisted_rows(plan: Path, explicit=None) -> list:
    """`source<TAB>name` for each explicit install no list mentions (prune-unlisted action)."""
    explicit = detect_explicit() if explicit is None else explicit
    listed = listed_names(plan)
    return [f"{src}\t{n}" for n, src in sorted(explicit.items()) if n not in listed]


def report(plan: Path, days: int, now: float | None = None, installed=None, seen=None, explicit=None, keep=(),
           marked=()) -> list:
    """Lines to print; empty when nothing to report. `explicit`: every explicitly
    installed package/flatpak (unlisted check); `installed`: apps with a launcher."""
    explicit = set(detect_explicit()) if explicit is None else explicit
    seen, first = last_seen() if seen is None else seen
    now = time.time() if now is None else now
    listed = listed_names(plan)
    lines = []
    unlisted = sorted(a for a in explicit if a not in listed and a not in marked)   # marked to remove: own warning
    if unlisted:
        lines.append(f"{len(unlisted)} installed but in no package list: " + " ".join(unlisted))
    cutoff = now - days * 86400
    if not first or time.mktime(time.strptime(first, "%Y-%m-%d")) > cutoff:
        # Launcher data alone misses keybind/autostart launches: wait for a full window.
        ready = time.strftime("%Y-%m-%d", time.localtime(
            (time.mktime(time.strptime(first, "%Y-%m-%d")) if first else now) + days * 86400))
        lines.append(f"Unused-app check starts {ready} (needs {days} days of DMS window tracking)")
        return lines
    installed = apps() if installed is None else installed   # pacman -Ql over everything: only when used
    idle = []
    for app, keys in sorted(installed.items()):
        if not keys or app in keep:
            continue  # terminal app: not trackable; or marked to keep in the app review
        t = max(seen.get(k, 0) for k in keys)
        if t < cutoff:
            idle.append(f"{app} ({time.strftime('%Y-%m-%d', time.localtime(t)) if t else 'never'})")
    if idle:
        lines.append(f"Not used in {days} days (last seen): " + ", ".join(idle))
    return lines


def _app_key(name: str) -> str:
    """Folder and package names compared: proton-mail-bin = "Proton Mail"."""
    return re.sub(r"[-_ ]", "", re.sub(r"-(bin|git|appimage)$", "", name.lower().lstrip(".")))


def leftovers(home: Path, log: Path = Path("/var/log/pacman.log")) -> list:
    """TSV rows (path, MB, what was removed): home folders named after a package pacman's log says was
    removed, and data of flatpaks not installed. Only reports.
    shortcut: matches by name, so firefox's "mozilla" is missed; add an alias table if that matters."""
    found = {}
    installed = set(_run("pacman", "-Qq"))   # a failing command raises: never "nothing is installed"
    flatpaks = set(_run("flatpak", "list", "--columns=application")) if shutil.which("flatpak") else None
    here = {_app_key(n) for n in installed}
    for app in flatpaks or ():
        here |= {_app_key(app), _app_key(app.rsplit(".", 1)[-1])}
    # Still runs without its package (cargo, npm, own build).
    for d in [*os.environ.get("PATH", "").split(":"), home / ".local/bin", home / ".cargo/bin"]:
        if d and os.path.isdir(d):
            here |= {_app_key(n) for n in os.listdir(d)}
    gone = {}
    for day, name in re.findall(r"^\[(\d{4}-\d\d-\d\d)[^]]*\] \[ALPM\] removed (\S+) ",
                                log.read_text(errors="replace"), re.M):
        gone[_app_key(name)] = f"{name}, removed {day}"
    for base in (".config", ".local/share", ".local/state", ".cache", "."):
        for p in sorted((home / base).glob(".*" if base == "." else "*")):
            key = _app_key(p.name)
            if len(key) > 2 and key in gone and key not in here:
                found[p] = gone[key]
    if flatpaks is not None:
        for p in sorted((home / ".var/app").glob("*.*")):
            if p.name not in flatpaks:
                found[p] = "Flatpak, not installed"
    rows = []
    for p, why in found.items():
        # Links go to the dotfiles repo; a name with control characters would break the row.
        if p.is_symlink() or not p.is_dir() or not str(p).isprintable():
            continue
        du = subprocess.run(["du", "-sm", "--", str(p)], capture_output=True, text=True).stdout.split()
        rows.append(f"{p}\t{du[0] if du else '?'}\t{why}")
    return rows


def install_days(log: Path = Path("/var/log/pacman.log")) -> dict:
    """{package: "YYYY-MM-DD" of its latest install} (upgrades don't count)."""
    try:
        text = log.read_text(errors="replace")
    except OSError:
        return {}
    return {m[2]: m[1] for m in re.finditer(r"^\[(\d{4}-\d\d-\d\d)[^\]]*\] \[ALPM\] installed (\S+) ", text, re.M)}


def score_rows(used: dict, installed: dict, since: dict, today: datetime.date) -> list:
    """(score, app, hours, launches, idle days, note), best first: +1 per hour used, +1 per launch,
    -1 per day not opened. A never-opened app counts its days from its install or the first
    tracked day, the later one."""
    rows = []
    for app, keys in installed.items():
        if not keys or not used["first"]:
            continue  # terminal app: no window of its own to track
        hours = sum(sum(used["secs"].get(k, {}).values()) for k in keys) / 3600
        launches = sum(used["launches"].get(k, 0) for k in keys)
        last = max(used["seen"].get(k, 0) for k in keys)
        day = datetime.date.fromtimestamp(last) if last else \
            datetime.date.fromisoformat(max(used["first"], since.get(app, "")))
        idle = max(0, (today - day).days)
        rows.append((hours + launches - idle, app, hours, launches, idle, "" if last else "never opened"))
    return sorted(rows, key=lambda r: (-r[0], r[1]))


def evaluate(rows: list, ignored: list, first: str | None, top: int = 10) -> list:
    """Lines to print: the best and the worst `top` apps, without the ignored ones."""
    if not first:
        return ["No usage data yet: DMS window tracking has not recorded a day."]
    rows = [(a, f"{h:10.1f}", f"{n:8}", f"{i:15}", f"{s:5.0f}", note)
            for s, a, h, n, i, note in rows if a not in ignored]
    header = ("App", "Hours used", "Launches", "Days not opened", "Score", "")
    best, worst = rows[:top], rows[top:][-top:]
    # sysup's _send_report finds this block by its first title and its last line.
    return _table("App evaluator: best", header, best, 90) + _table("App evaluator: worst", header, worst, 90) + [
        f"Score = hours used + launches - days not opened. {len(rows)} apps scored, {len(ignored)} marked to keep.",
        f"Hours since {first}; launches count only the app launcher. Terminal apps are not tracked."]


def shared_keep() -> list:
    """[evaluator] keep of every layer: apps never scored, whatever this PC marked."""
    repo = load_repo()
    return layered(repo, effective(repo, persist=False), "evaluator", "keep")


def review_save(rows: list, explicit: dict, shared=()) -> None:
    """Store [app, mark] rows. Apps not in rows (uninstalled since) keep what was saved;
    a "keep" the shared list already has is not stored again."""
    cfg = load_local()
    cleared = [app for app, mark in rows if app in shared and not mark]
    if cleared:
        print("still kept, on every machine (system.toml [evaluator] keep):",
              *("  " + line for line in _columns(cleared, 78)), sep="\n")
    rows = [(app, "" if mark == "keep" and app in shared else mark) for app, mark in rows]
    for app, mark in rows:
        if app not in explicit:
            raise ConfigError(f"{app} is not installed")
        for names, want in ((cfg[explicit[app]]["remove"], "remove"), (cfg["evaluator"]["ignore"], "keep")):
            if mark == want and app not in names:
                names.append(app)
            elif mark != want and app in names:
                names.remove(app)
    save_local(cfg)


# ─── Status ──────────────────────────────────────────────

def last_check(path=None, now=None) -> str:
    """One line summarising the last `sysup --check` (last-check.tsv), or ""."""
    path = Path(path or Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "dots/last-check.tsv")
    try:
        lines, mtime = path.read_text().splitlines(), path.stat().st_mtime
    except OSError:
        return ""
    rows = dict(line.split("\t", 1) for line in lines if "\t" in line)
    failed = [n for n, st in rows.items() if st == "fail"]
    warns = int(rows.get("@warnings", "0") or 0)
    days = int(((now or time.time()) - mtime) // 86400)
    age = "today" if days <= 0 else f"{days}d ago"
    if failed:
        return f"check {age}: {len(failed)} failed ({', '.join(failed[:3])})"
    if warns:
        return f"check {age}: {warns} warning{'' if warns == 1 else 's'}"
    return f"check {age}: ok"


def once_tasks(repo: Repo, cfg: dict) -> list:
    return [(i, ACTIONS[i][1]) for i in ONCE if offered(repo, cfg, i)]


# The Report's table: what each step is about on this PC (2026-12-28, user); the ACTIONS label where none is given.
# Steps that aren't actions too. The table goes into the online report: no names, addresses or keys here.
ABOUT = {
    "services": "system services and firewall rules, on at startup",
    "snapper": "snapshots of the system disk before and after each upgrade, to go back (not /home)",
    "automount": "disks mounted at startup, listed in /etc/fstab",
    "optimize": "CPU, GPU and startup settings",
    "greeter": "login screen (greetd) with the desktop's theme",
    "keyring-pam": "logging in also unlocks the saved passwords",
    "fish": "terminal shell fish, with the tide prompt",
    "claude": "Claude plugins: ~/.claude/settings.json (enabledPlugins)",
    "caveman-code": "terminal coding assistant, command caveman-code",
    "dms-plugins": "desktop shell plugins: ~/.config/dms/plugins",
    "vms": "Windows virtual machine in Docker: windows/ in the repo",
    "git-identity": "name and email written on your commits",
    "github-login": "lets this PC push to GitHub (gh)",
    "ssh-key": "this PC's key for GitHub: ~/.ssh",
    "fingerprint": "fingerprint accepted instead of the password (sudo)",
    "firmware": "looked for new firmware (BIOS, disks, devices)",
    "pacman-database": "checked that no installed package misses a dependency",
    "unowned-files": "system files no package owns: ~/.local/state/dots/unowned-files.txt",
    "lynis": "security audit: ~/.local/state/dots/lynis.log",
    "full-upgrade": "all installed packages, AUR included, to their newest version",
    "packages": "installed what the lists ask for and was missing",
    "cache-cleanup": "deleted old package downloads and unused Flatpak runtimes",
    "rebuild": "rebuilt packages that used an old library",
    "orphans": "removed packages nothing needs any more",
    "claude-plugins": "updated the Claude plugins: ~/.claude/settings.json (enabledPlugins)",
    "aur-malware": "compared the AUR packages with the malware list",
    "keyrings": "keys that verify the packages",
    "mirrors": "fastest download servers",
}


def about(repo: Repo, cfg: dict) -> dict:
    """ABOUT plus what only this PC knows: its layout, its models, its installers."""
    out = {i: a[1] for i, a in ACTIONS.items()} | ABOUT
    out["keyboard"] = "layout " + str(repo.profiles.get(cfg.get("profile"), {}).get("keyboard", "us intl"))
    scripts = repo.root / ".install-scripts.list"
    n = sum(1 for l in scripts.read_text().splitlines() if l.strip() and not l.startswith("#")) if scripts.exists() else 0
    out["install-scripts"] = f"installers in .install-scripts.list: {n or 'none now'}"
    try:
        said = subprocess.run(["ollama", "--version"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        said = ""
    version = re.search(r"\d+(\.\d+)+", said)
    models = [m.split()[0] for m in layered(repo, cfg, "ollama", "models")]
    out["ollama"] = f"Ollama{' ' + version[0] if version else ''}, local AI models: {', '.join(models) or 'none'}"
    return out


def offered(repo: Repo, cfg: dict, i: str) -> bool:
    return set(ONCE_FEATURE.get(i, "").split()) <= {*features(repo, cfg), *(cfg.get("desktops") or ["niri"])}


def once_state(cfg: dict, i: str) -> str:
    v = cfg["once"].get(i)
    return "never run" if v is None else "skipped" if v == "skip" else f"done {v}"


def setup_rows(repo: Repo, cfg: dict, ids) -> list:
    """TSV rows id, category, label, state, description of the one-time steps among `ids` (none: Setup's), by category
    (2026-12-15, user), open ones first in each. The other actions have their own rows in the main menu."""
    if not ids:   # Setup: every one-time step but the fingerprint (Profile has its rows)
        ids = [i for i in ONCE if ACTIONS[i][0] in SETUP_CATEGORIES and i != "fingerprint"]
    unknown = [i for i in ids if i not in ACTIONS]
    if unknown:
        raise ConfigError(f"no menu entry for: {' '.join(unknown)}")
    steps = [i for i in ONCE if i in ids and offered(repo, cfg, i)]
    order = list(SETUP_CATEGORIES)
    steps.sort(key=lambda i: (order.index(ACTIONS[i][0]) if ACTIONS[i][0] in order else len(order), i in cfg["once"]))
    return ["\t".join((i, SETUP_CATEGORIES.get(ACTIONS[i][0], ACTIONS[i][0]), ACTIONS[i][1], once_state(cfg, i), ACTIONS[i][2]))
            for i in steps]


# Setup counts and lists the one-time steps of these ACTIONS groups, under these category headers.
SETUP_CATEGORIES = {"system": "System", "apps": "Apps", "accounts": "Accounts + keys"}


def actions_table(ids) -> list:
    """Help text: action IDs by group, one per row with its label (needs no config)."""
    width = max(len(i) for i in ids)
    out = []
    for g in GROUPS:
        rows = [f"    {i.ljust(width)}  {ACTIONS[i][1]}" for i in ids if ACTIONS.get(i, ("",))[0] == g]
        out += [f"  {g}:", *rows] if rows else []
    return out + [f"    {i}" for i in ids if i not in ACTIONS]


def choice_line(cfg: dict) -> str:
    return (f"machine: {cfg['profile']}   apps: {cfg['apps'] or 'none'}   "
            f"desktop: {' + '.join(cfg['desktops'])}   dotfiles: {cfg['dotset']}")


def backup_lines(repo: Repo) -> list:
    try:
        out = subprocess.run(["git", "-C", str(repo.root), "for-each-ref", "refs/tags/backup/",
                              "--format=  %(refname:short)  %(creatordate:short)  %(subject)"],
                             capture_output=True, text=True, check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        out = ""
    return out.splitlines() or ["  none yet"]


def status_lines(repo: Repo, cfg: dict, once: bool = True) -> list:
    # This PC first, as a table; then its backups, then the one-time actions (2026-12-23, user).
    p, a, d, desks = cfg["profile"], cfg["apps"], cfg["dotset"], cfg["desktops"]
    rows = [("machine", p, f"the hardware: profiles/{p}.toml"),
            ("apps", a or "none", f"the app set: apps/{a}.toml" if a else "no app set"),
            ("desktop", " + ".join(desks), ", ".join(f"desktops/{x}.toml" for x in desks)),
            ("dotfiles", d, f"the config files: dotsets/{d}/" if d not in (None, "none") else "no dotfile set")]
    w = max(len(str(v)) for _, v, _ in rows)
    feats = _columns(features(repo, cfg) or ["-"], 68)
    out = ["this PC:", *(f"  {k.ljust(8)}  {str(v).ljust(w)}  {m}" for k, v, m in rows),
           "  features  extra steps the files above switch on:", *(f"            {f}" for f in feats),
           "", "dotset backups (sysup --restore 1|2):", *backup_lines(repo)]
    if not once:   # the Report: its own table holds the one-time actions, with the run's steps
        return out
    out += ["", "one-time actions (sysup --actions ID):"]
    width = max(len(i) for i in ONCE)
    for i, label in once_tasks(repo, cfg):
        state = once_state(cfg, i)
        out.append(f"  {i.ljust(width)}  {state.ljust(16)} {label}")
    chk = last_check()
    if chk:
        out += ["", chk]
    return out


# ─── Repo menu ───────────────────────────────────────────
# Choices: [[repo]] entries of this PC's lists (by name) + repos of one GitHub account (by
# owner/name), saved as [select] repos. Missing selection = all listed ones.

GH_URL = "git@github.com:{}.git"
_ACCOUNT = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
_OWNER_NAME = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")


def github_account(cfg: dict) -> str:
    if cfg.get("github"):
        return cfg["github"]
    try:
        return subprocess.run(["gh", "api", "user", "--jq", ".login"], capture_output=True,
                              text=True, check=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def gh_repos(account: str) -> list:
    """Non-archived repos of ACCOUNT: [(owner/name, description)]. Raises ConfigError."""
    try:
        out = subprocess.run(["gh", "repo", "list", account, "--limit", "1000", "--no-archived",
                              "--json", "nameWithOwner,description"],
                             capture_output=True, text=True, check=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError) as e:
        detail = getattr(e, "stderr", "") or str(e)
        raise ConfigError(f"gh repo list {account} failed: {detail.strip().splitlines()[-1] if detail.strip() else e}")
    return sorted((r["nameWithOwner"], r.get("description") or "") for r in json.loads(out))


def repo_rows(repo: Repo, cfg: dict, listing, home: Path | None = None) -> list:
    """TSV rows key, group, mark, status (cloned/blank), name, GitHub's description. Marks (2026-12-24, user):
    x = starts ticked, in this PC's lists and not cloned yet; k = cloned and chosen: starts unticked, a save keeps it.
    listing = gh_repos() result or a ConfigError (shown as one unselectable row)."""
    home = home or Path.home() / "Projects"
    sel, seen = cfg["select"].get("repos"), cfg["select"].get("repos_seen")
    def is_cloned(name):   # a plain folder of that name is no clone
        return (home / name / ".git").exists()
    def kept(key, name, default):   # chosen before (or never saved: default; or added since the last save)
        chosen = default if sel is None else key in sel or seen is not None and key not in seen
        return "k" if is_cloned(name) and chosen else " "
    def columns(name, desc):
        return "\t".join(("cloned" if is_cloned(name) else "", name, " ".join(desc.split())))
    def on_github(p):   # owner/name, lowercase
        m = re.search(r"github\.com[:/](.+?)(?:\.git)?/?$", p["url"])
        return m[1].lower() if m else ""
    about = {} if isinstance(listing, ConfigError) else {nwo.lower(): desc for nwo, desc in listing}
    mine = listed_repos(repo, cfg)
    rows = ["\t".join((p["name"], "this PC's lists", kept(p["name"], p["name"], True) if is_cloned(p["name"]) else "x",
                       columns(p["name"], about.get(on_github(p), "")))) for p in mine]
    acct = f"github: {github_account(cfg) or '?'}"
    if isinstance(listing, ConfigError):
        return rows + ["\t".join(("", acct, " ", "", f"(not listed: {listing})", ""))]
    listed = {on_github(p) for p in mine}
    return rows + ["\t".join((nwo, acct, kept(nwo, name, True), columns(name, desc)))
                   for nwo, desc in listing if nwo.lower() not in listed for name in [nwo.split("/", 1)[1]]]


def select_repos(repo: Repo, keys, seen=None) -> None:
    resolved = effective(repo, persist=False)
    names = {p["name"] for p in listed_repos(repo, resolved)}
    bad = [k for k in [*keys, *(seen or [])] if k not in names and not _OWNER_NAME.fullmatch(k)]
    if bad:
        raise ConfigError(f"not a listed repo or owner/name: {' '.join(bad)}")
    cfg = load_local()
    cfg["select"]["repos"] = list(dict.fromkeys(keys))
    if seen is not None:
        cfg["select"]["repos_seen"] = list(dict.fromkeys([*seen, *keys]))
    selected_projects(repo, resolved, cfg["select"]["repos"],
                      cfg["select"].get("repos_seen"))
    save_local(cfg)


# ─── CLI ─────────────────────────────────────────────────

def _once_ids(ids) -> list:
    known = set(ONCE)
    return [i for i in ids if i in known]


def _known(what: str, name: str, names) -> None:
    if name not in names:
        raise ConfigError(f"unknown {what} '{name}' — choose one of: {', '.join(names)}")


def move_app(src: str, old: str, dst: str, new: str) -> list:
    """An app changed source: name it NEW in [DST] in every list that has OLD in [SRC]. Files changed."""
    if not {src, dst} <= {"paru", "flatpak"}:
        raise ConfigError("source must be paru or flatpak")
    changed, was = [], re.escape(json.dumps(old))
    for path in [DOTS / "system.toml", *(p for d in ("desktops", "profiles", "apps") for p in sorted((DOTS / d).glob("*.toml")))]:
        before = path.read_text()
        listed = tomllib.loads(before).get(src, {}).get("install", [])
        if old in listed and new not in tomllib.loads(before).get(dst, {}).get("install", []) and src != dst:
            add_to_list(path, dst, new)
        drop = src != dst or new in listed
        section, out = "", []
        for line in path.read_text().splitlines(keepends=True):
            if head := re.match(r"\[+([^\]]+)\]+", line):
                section = head[1]
            if section == src and drop:
                if re.match(rf"\s*{was},?\s*(#.*)?$", line):
                    continue
                line = re.sub(rf"{was},?[ \t]*", "", line)
            elif section in (src, "evaluator") or section.startswith("restart"):
                line = re.sub(was, lambda _: json.dumps(new), line)
            elif section == "autostart" and dst == "flatpak":
                line = re.sub(was, lambda _: json.dumps(f"flatpak run {new}"), line)
            out.append(line)
        after = "".join(out)
        data = tomllib.loads(after)
        if old in data.get(src, {}).get("install", []) or old in listed and new not in data.get(dst, {}).get("install", []):
            raise ConfigError(f"{path}: could not rename {old} to {new} — edit it by hand")
        if after != path.read_text():
            tmp = path.with_name(path.name + ".tmp")
            tmp.write_text(after)
            os.replace(tmp, path)
        if after != before:
            changed.append(str(path.relative_to(DOTS)))
    # This PC's own choices too: the added apps, and the keep marks (else the moved app was offered for uninstall).
    cfg = load_local()
    before_cfg = dumps(cfg)
    for a, b in ((cfg[src], cfg[dst]), (cfg["evaluator"], cfg["evaluator"])):
        k = "ignore" if a is cfg["evaluator"] else "add"
        if old in a[k]:
            a[k].remove(old)
            b[k] = _uniq(b[k] + [new])
    if old in cfg["ignored"][src]:
        cfg["ignored"][src].remove(old)
        cfg["ignored"][dst] = _uniq(cfg["ignored"][dst] + [new])
    for d, k in ((cfg[dst], "remove"), (cfg["declined"], dst)):   # chosen now, whatever was said before
        d[k] = [x for x in d[k] if x != new]
    if dumps(cfg) != before_cfg:
        save_local(cfg)
    return changed


def cmd_add(where: str, src: str, name: str, to: str = "") -> None:
    if src not in ("paru", "flatpak"):
        raise ConfigError(f"source must be paru or flatpak, not '{src}'")
    if where in ("shared", "machine", "apps", "all-apps", "desktop"):
        if where in ("machine", "apps", "desktop") and not to:
            raise ConfigError(f"no {'app set' if where == 'apps' else where} chosen — run: sysup --profile NAME")
        repo = load_repo()
        try:
            cfg = effective(repo, persist=False)
            feats = features(repo, cfg)
        except ConfigError:   # no machine chosen yet
            cfg, feats = load_local(), []
        if "follow-repo" in feats:   # the next run would put the file back
            raise ConfigError(f"this PC follows the repo, edits of its lists don't last — add {name} on another PC, "
                              f"or only here: sysup --pkg local {name}")
        paths = {"shared": [DOTS / "system.toml"], "machine": [DOTS / "profiles" / f"{to}.toml"],
                 "desktop": [DOTS / "desktops" / f"{to}.toml"],
                 "apps": [DOTS / "apps" / f"{to}.toml"], "all-apps": sorted((DOTS / "apps").glob("*.toml"))}[where]
        for path in paths:
            if not path.exists():
                raise ConfigError(f"{path} does not exist")
            add_to_list(path, src, name)
        if name in cfg[src]["remove"] + cfg["declined"][src]:
            print(f"==> WARNING: {name} is on this PC's own remove list, so it is not installed here "
                  f"(to undo: sysup --pkg local {name})", file=sys.stderr)
        return
    cfg = load_local()
    target = {"local": cfg[src]["add"], "remove": cfg[src]["remove"],
              "ignore": cfg["ignored"][src]}.get(where)
    if target is None:
        raise ConfigError(f"unknown target '{where}' (shared machine apps all-apps desktop local remove ignore)")
    # local and remove undo each other (and a decline), so `--pkg local X` after `--pkg remove X` installs X.
    undo = {"local": [cfg[src]["remove"], cfg["declined"][src]], "remove": [cfg[src]["add"]]}.get(where, [])
    changed = name not in target
    if changed:
        target.append(name)
    for lst in undo:
        if name in lst:
            lst.remove(name)
            changed = True
    if changed:
        save_local(cfg)


def news_rows(rss: str, since: int) -> list:
    """Arch news RSS: "epoch<TAB>title<TAB>link" of posts newer than `since`, oldest first."""
    import xml.etree.ElementTree as ET
    from email.utils import parsedate_to_datetime
    rows = []
    for item in ET.fromstring(rss).iter("item"):
        try:
            t = int(parsedate_to_datetime(item.findtext("pubDate", "")).timestamp())
        except (TypeError, ValueError):
            continue
        if t > since:
            title = " ".join(item.findtext("title", "").split())
            rows.append((t, f"{t}\t{title}\t{item.findtext('link', '').strip()}"))
    return [r for _, r in sorted(rows)]


def stale_libs(proc: Path = Path("/proc")) -> list:
    """Processes still mapping replaced files from /usr/lib or /usr/bin, by systemd unit:
    "system|user<TAB>unit.service<TAB>" or "app<TAB>scope<TAB>command" (wiki: restart after upgrades)."""
    found = {}
    for maps in proc.glob("[0-9]*/maps"):
        try:
            gone = any(line.rstrip().endswith("(deleted)") and line.split(None, 5)[5].startswith(("/usr/lib/", "/usr/bin/"))
                       for line in maps.read_text(errors="replace").splitlines() if len(line.split(None, 5)) == 6)
            if not gone:
                continue
            cgroup = (maps.parent / "cgroup").read_text().strip().splitlines()[-1].split("::", 1)[-1]
            comm = (maps.parent / "comm").read_text().strip()
        except OSError:   # gone or not ours to read
            continue
        unit = cgroup.rsplit("/", 1)[-1]
        if unit.endswith(".service"):
            key = ("user" if "/user@" in cgroup else "system", unit, "")
        elif unit.endswith(".scope") and unit != "init.scope":
            key = ("app", unit, comm)
        else:
            continue
        found.setdefault(key, None)
    return ["\t".join(k) for k in sorted(found)]


def main(argv) -> int:
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    # Read-only commands that may run as root (stale-libs) or need no config: before the migration.
    if cmd == "news" and len(args) == 1 and args[0].isdigit():
        print("\n".join(news_rows(sys.stdin.read(), int(args[0]))))
        return 0
    if cmd == "stale-libs" and not args:
        print("\n".join(stale_libs(Path(os.environ.get("SYSUP_PROC", "/proc")))))   # override: tests
        return 0
    if cmd == "leftovers" and not args:
        try:
            print("\n".join(leftovers(Path.home())))
        except (OSError, subprocess.SubprocessError) as e:
            raise ConfigError(f"leftover folders not checked: {e}") from None
        return 0
    # Every command: one that writes first (feature, first-run) would create the new
    # file and strand the old config for good.
    msg = migrate_config()
    if msg:
        print(msg, file=sys.stderr)
    if (cmd == "plan" and len(args) == 1) or (cmd == "preview" and not args):
        repo = load_repo()
        cfg = effective(repo, persist=cmd == "plan")
        selection = cfg["select"]
        picks = (selection.get("dotfiles"), selection.get("repos"), selection.get("repos_seen"))
        if cmd == "plan":
            write_plan(repo, cfg, Path(args[0]), *picks)
        else:
            with tempfile.TemporaryDirectory(prefix="sysup-preview.") as directory:
                plan = Path(directory)
                write_plan(repo, cfg, plan, *picks)
                files = [repo.root / f for f, _ in _layer_files(repo, cfg)]
                print(preview_text(plan, choice_line(cfg), features(repo, cfg),
                                   shutil.get_terminal_size((100, 24)).columns, usage_types(*files)))
        return 0
    if cmd == "unlisted" and len(args) == 1:
        print("\n".join(unlisted_rows(Path(args[0]))))
        return 0
    if cmd == "evaluate" and not args:
        used = usage()
        print("\n".join(evaluate(score_rows(used, apps(), install_days(), datetime.date.today()),
                                 _uniq(load_local()["evaluator"]["ignore"] + shared_keep()), used["first"])))
        return 0
    if cmd == "score-rows" and not args:
        cfg = load_local()
        marks = dict.fromkeys(cfg["evaluator"]["ignore"] + shared_keep(), "keep") | \
            dict.fromkeys(cfg["paru"]["remove"] + cfg["flatpak"]["remove"], "remove")
        for score, app, _, _, _, note in reversed(score_rows(usage(), apps(), install_days(), datetime.date.today())):
            print(f"{app}\t{marks.get(app, '')}\t{score:5.0f}  {app}  {note}".rstrip())
        return 0
    if cmd == "review-save" and not args:
        review_save([line.rstrip("\n").split("\t")[:2] for line in sys.stdin], detect_explicit(), shared_keep())
        return 0
    if cmd == "review-pending" and not args:
        cfg = load_local()
        explicit = detect_explicit() if cfg["paru"]["remove"] + cfg["flatpak"]["remove"] else {}
        needed = project_deps(load_repo()) if explicit else set()
        print(" ".join(a for src in ("paru", "flatpak") for a in cfg[src]["remove"]
                       if explicit.get(a) == src and a not in needed))
        return 0
    if cmd == "review-list" and not args:
        cfg = load_local()
        for label, names in (("to remove", cfg["paru"]["remove"] + cfg["flatpak"]["remove"]),
                             ("to keep", cfg["evaluator"]["ignore"])):
            if names:
                print(f"{label}: {' '.join(names)}")
        return 0
    if cmd == "unused" and len(args) in (1, 2) and (len(args) == 1 or args[1].isdigit()):
        cfg = load_local()
        print("\n".join(report(Path(args[0]), int(args[1]) if len(args) == 2 else 60,
                               keep=cfg["evaluator"]["ignore"] + shared_keep(),
                               marked=cfg["paru"]["remove"] + cfg["flatpak"]["remove"])))
        return 0
    if cmd == "add" and len(args) in (3, 4):
        cmd_add(*args)
        return 0
    if cmd == "move-app" and len(args) == 4:
        print("\n".join(move_app(*args)))
        return 0
    if cmd == "choose" and len(args) in (1, 2):
        repo, cfg = load_repo(), load_local()
        name = args[0] if args[0] in repo.profiles else PROFILE_RENAMES.get(args[0], args[0])
        _known("machine", name, repo.profiles)
        if len(args) == 2:
            _known("dotfile set", args[1], ["none", *repo.dotsets])
            cfg["dotset"] = args[1]
        cfg["profile"] = name
        save_local(cfg)
        print(choice_line(effective(repo)))
        return 0
    if cmd == "choose-apps" and len(args) == 1:
        repo, cfg = load_repo(), load_local()
        _known("app set", args[0], repo.apps)
        try:
            old = suggested_dotset(repo, effective(repo, persist=False)["apps"])
        except ConfigError:
            old = None   # no machine chosen yet
        cfg["apps"] = args[0]
        if cfg["dotset"] in (None, old):   # a dotfile set picked by hand stays
            cfg["dotset"] = suggested_dotset(repo, args[0])
        save_local(cfg)
        print(f"apps: {args[0]}")
        return 0
    if cmd == "choose-desktops" and args:
        repo, cfg = load_repo(), load_local()
        for d in args:
            _known("desktop", d, repo.desktops)
        cfg["desktops"] = with_niri(args)
        save_local(cfg)
        print(f"desktop: {' + '.join(cfg['desktops'])}")
        return 0
    if cmd == "report-name" and len(args) == 1:
        cfg = load_local()
        if args[0]:
            cfg["report"]["name"] = args[0]
        else:
            cfg["report"].pop("name", None)
        save_local(cfg)
        print(f"reports: {args[0] or 'anonymous'}")
        return 0
    if cmd == "choices" and args in (["machines"], ["apps"], ["desktops"]):
        repo, cfg = load_repo(), load_local()
        host = host_profile(repo, os.environ.get("HOSTNAME") or socket.gethostname())
        try:
            now = effective(repo, persist=False)
        except ConfigError:   # unknown host, nothing chosen yet
            now = cfg
        items, current = {"machines": (repo.profiles, [now["profile"]]), "apps": (repo.apps, [now["apps"]]),
                          "desktops": (repo.desktops, now["desktops"] or ["niri"])}[args[0]]
        for name in sorted(items, key=lambda n: (n != "niri", n)):
            print(f"{name}\t{items[name].get('description', '')}\t{'*' if name in current else ''}\t"
                  f"{'host' if args[0] == 'machines' and name == host else ''}")
        return 0
    if cmd == "first-run" and args in ([], ["start"], ["done"]):
        cfg = load_local()
        if args:
            cfg["first_run"] = datetime.date.today() if args == ["done"] else "in-progress"
            save_local(cfg)
        # Stamped one-time actions = set up before first_run existed.
        old = any(isinstance(v, datetime.date) for v in cfg["once"].values())
        print("in-progress" if cfg["first_run"] == "in-progress" else
              "done" if cfg["first_run"] or old else "pending")
        return 0
    if cmd == "report-url" and len(args) <= 1:
        # ADDRESS, "new" (random private ntfy.sh topic), "off" or "default" (system.toml topic).
        repo, cfg = load_repo(), load_local()
        if args:
            arg = args[0].strip()
            if arg == "default":
                cfg["report"].pop("url", None)
            elif arg == "off":
                cfg["report"]["url"] = ""
            elif arg == "new":
                cfg["report"]["url"] = f"https://ntfy.sh/sysup-{secrets.token_hex(12)}"
            elif re.fullmatch(r"https?://[^\s/]+/[^\s]+", arg):
                cfg["report"]["url"] = arg
            else:
                print(f"==> ERROR: not a report address: {arg} (https://HOST/TOPIC, new, off or default)", file=sys.stderr)
                return 2
            save_local(cfg)
        print(report_url(repo, cfg))
        return 0
    if cmd == "status" and args in ([], ["--no-once"]):
        repo = load_repo()
        print("\n".join(status_lines(repo, effective(repo), not args)))
        return 0
    if cmd == "report-rows" and not args:
        repo = load_repo()
        cfg = effective(repo)
        text = about(repo, cfg)
        print("\n".join([f"L\t{i}\t\t{t}" for i, t in text.items()] +
                        [f"O\t{i}\t{once_state(cfg, i)}\t{text[i]}" for i, _ in once_tasks(repo, cfg)]))
        return 0
    if cmd == "actions" and args:
        print("\n".join(actions_table(args)))
        return 0
    if cmd == "setup":
        repo = load_repo()
        print("\n".join(setup_rows(repo, effective(repo), args)))
        return 0
    if cmd == "account" and len(args) <= 1:
        cfg = load_local()
        if args:
            if not _ACCOUNT.fullmatch(args[0]):
                raise ConfigError(f"not a GitHub account name: '{args[0]}'")
            cfg["github"] = args[0]
            save_local(cfg)
        print(github_account(cfg))
        return 0
    if cmd == "repos" and not args:
        # Resolved config: the listed repos depend on this PC's app set.
        repo = load_repo()
        cfg = effective(repo, persist=False)
        acct = github_account(cfg)
        try:
            listing = gh_repos(acct) if acct else ConfigError("no account: gh not logged in, set one in Profile")
        except ConfigError as e:
            listing = e
        print("\n".join(repo_rows(repo, cfg, listing)))
        return 0
    if cmd == "select-repos":
        i = args.index("--seen") if "--seen" in args else None
        select_repos(load_repo(), args[:i], None if i is None else args[i + 1:])
        return 0
    if cmd in ("once-done", "once-skip") and args:
        ids = _once_ids(args)
        if cmd == "once-skip" and len(ids) != len(args):
            raise ConfigError(f"not a one-time action: {' '.join(set(args) - set(ids))}")
        if ids:
            cfg = load_local()
            for i in ids:
                cfg["once"][i] = "skip" if cmd == "once-skip" else datetime.date.today()
            save_local(cfg)
        return 0
    print(__doc__.split("Commands:")[1].rstrip(), file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except ConfigError as e:
        print(f"==> ERROR: {e}", file=sys.stderr)
        sys.exit(2)
