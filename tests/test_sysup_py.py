"""sysup.py: config, resolution, run plan, unused report, flag commands."""
import copy
import datetime
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts/.local/lib/sysup/sysup.py"
_spec = importlib.util.spec_from_file_location("sysup_helper", HELPER)
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)


def fixture_repo(root: Path) -> Path:
    """Minimal repo: two machines, two app sets, two desktops, one dotset."""
    d = root / "dots"
    (d / "profiles").mkdir(parents=True)
    (d / "packages.toml").write_text(
        '[paru]\ninstall = ["fish", "git", "steam"]\nremove = ["wine"]\nhold = ["vectorcraft"]\npin = ["extra/go"]\nskip = ["git"]\n'
        '[flatpak]\ninstall = ["com.spotify.Client"]\nremove = ["org.old.App"]\n'
        '[systemd]\nenable = ["cups", "bluetooth"]\nuser = ["mpd"]\n[npm]\ninstall = ["@x/dsh"]\n[uv]\ninstall = ["graphifyy"]\n[codium]\ninstall = ["James-Yu.latex-workshop"]\n[ufw]\nallow = ["2234/tcp"]\n')
    (d / "profiles/desktop.toml").write_text(
        'description = "Tower"\nhostname = "desktop"\napps = "full"\nfeatures = ["amd-gpu-tuning", "all-repos"]\n'
        '[paru]\ninstall = ["vulkan-radeon", "fish"]\n[systemd]\nenable = ["ollama", "cups"]\n[ufw]\nallow = ["from 192.168.1.0/24 to any port 22", "2234/tcp"]\n')
    (d / "profiles/surface.toml").write_text(
        'description = "Tablet"\nhostname = "surface"\napps = "light"\nfeatures = ["linux-surface"]\n')
    (d / "apps").mkdir()
    (d / "apps/full.toml").write_text('description = "All"\ndotset = "mine"\n')
    (d / "apps/light.toml").write_text('description = "Some"\ndotset = "mine"\n[paru]\ninstall = ["vlc"]\n[evaluator]\nkeep = ["vlc"]\n')
    (d / "desktops").mkdir()
    (d / "desktops/niri.toml").write_text('description = "Tiling"\n[paru]\ninstall = []\n')
    (d / "desktops/kde.toml").write_text('description = "Plasma"\nfeatures = ["kde"]\n[paru]\ninstall = ["plasma-meta"]\n')
    (d / "projects.toml").write_text('[[repo]]\nname = "sysup"\nurl = "git@x:dots.git"\n'
                                     '[[repo]]\nname = "app"\nurl = "git@x:app.git"\nbuild = "make install"\n')
    for p in ("alacritty", "fish", "desktop", "surface"):
        (d / "dotsets/mine" / p).mkdir(parents=True)
    return d

class Tmp(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix="sysup-test-")
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        self.dots = fixture_repo(self.root)
        self.cfg_path = self.root / "cfg/config.toml"
        self.enterContext(patch.dict(os.environ, {"XDG_STATE_HOME": str(self.root / "state")}))

    def cli(self, *args, cfg=True, **env):
        e = {**os.environ, "SYSUP_DOTS": str(self.dots), "HOSTNAME": "desktop",
             "XDG_CONFIG_HOME": str(self.root / "xdg"), **env}
        if cfg:
            e["SYSUP_CONFIG"] = str(self.cfg_path)
        return subprocess.run([sys.executable, "-B", str(HELPER), *args], env=e, capture_output=True, text=True)


class ConfigTests(Tmp):
    def test_missing_file_gives_full_defaults(self):
        cfg = S.load_local(self.cfg_path)
        self.assertIsNone(cfg["profile"])
        self.assertEqual(cfg["paru"], {"add": [], "remove": []})
        self.assertEqual(cfg["declined"], {"paru": [], "flatpak": []})
        self.assertEqual(cfg["once"], {})
        self.assertEqual(cfg["select"], {})

    def test_partial_file_keeps_defaults_for_missing_keys(self):
        self.cfg_path.parent.mkdir()
        self.cfg_path.write_text('profile = "desktop"\n[paru]\nadd = ["obs"]\n')
        cfg = S.load_local(self.cfg_path)
        self.assertEqual(cfg["profile"], "desktop")
        self.assertEqual(cfg["paru"], {"add": ["obs"], "remove": []})
        self.assertEqual(cfg["flatpak"], {"add": [], "remove": []})

    def test_old_repo_name_in_the_local_selection_is_renamed(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "config.toml"
            f.write_text('[select]\nrepos = ["dots", "Me/new"]\nrepos_seen = ["dots", "app"]\n')
            sel = S.load_local(f)["select"]
        self.assertEqual((sel["repos"], sel["repos_seen"]), (["sysup", "Me/new"], ["sysup", "app"]))

    def test_round_trip(self):
        cfg = S.load_local(self.cfg_path)
        cfg.update(profile="desktop", dotset="none")
        cfg["paru"]["add"] = ["obs-studio", 'we"ird']
        cfg["declined"]["flatpak"] = ["com.x.Y"]
        cfg["once"] = {"fish": datetime.date(2026, 10, 21), "keyring-pam": "skip"}
        cfg["select"] = {"repos": ["sysup"]}
        S.save_local(cfg, self.cfg_path)
        self.assertEqual(S.load_local(self.cfg_path), cfg)

    def test_broken_toml_gives_clear_error_not_traceback(self):
        self.cfg_path.parent.mkdir()
        self.cfg_path.write_text('profile = "desktop\n')  # unterminated string
        with self.assertRaises(S.ConfigError) as ctx:
            S.load_local(self.cfg_path)
        self.assertIn(str(self.cfg_path), str(ctx.exception))
        self.assertIn("fix or delete", str(ctx.exception))

    def test_save_is_atomic_no_leftovers(self):
        S.save_local(S.load_local(self.cfg_path), self.cfg_path)
        self.assertEqual([p.name for p in self.cfg_path.parent.iterdir()], ["config.toml"])

    def test_config_path_honours_env(self):
        old = os.environ.get("SYSUP_CONFIG")
        os.environ["SYSUP_CONFIG"] = str(self.cfg_path)
        self.addCleanup(lambda: os.environ.pop("SYSUP_CONFIG") if old is None else os.environ.update(SYSUP_CONFIG=old))
        self.assertEqual(S.config_path(), self.cfg_path)

    def test_load_repo(self):
        repo = S.load_repo(self.dots)
        self.assertEqual(sorted(repo.profiles), ["desktop", "surface"])
        self.assertEqual(repo.dotsets, ["mine"])
        self.assertEqual(repo.stow_pkgs("mine"), ["alacritty", "fish"])
        self.assertEqual(repo.stow_pkgs("none"), [])
        self.assertEqual(repo.projects[0]["name"], "sysup")
        self.assertEqual(repo.packages["paru"]["hold"], ["vectorcraft"])



class ResolveTests(Tmp):
    def setUp(self):
        super().setUp()
        self.repo = S.load_repo(self.dots)
        self.cfg = S.load_local(self.cfg_path)
        self.cfg.update(profile="desktop", dotset="mine")

    def test_repo_plus_profile_minus_skip_deduped(self):
        r = S.resolve(self.repo, self.cfg)
        self.assertEqual(r["paru_install"], ["fish", "steam", "vulkan-radeon"])
        self.assertEqual(r["paru_hold"], ["vectorcraft"])
        self.assertEqual(r["paru_skip"], ["git"])
        self.assertEqual(r["flatpak_install"], ["com.spotify.Client"])

    def test_local_add_remove_and_declined(self):
        self.cfg["paru"] = {"add": ["obs"], "remove": ["steam"]}
        self.cfg["declined"]["paru"] = ["fish"]
        self.cfg["declined"]["flatpak"] = ["com.spotify.Client"]
        r = S.resolve(self.repo, self.cfg)
        self.assertEqual(r["paru_install"], ["vulkan-radeon", "obs"])
        self.assertEqual(r["flatpak_install"], [])

    def test_autostart_shared_profile_local(self):
        self.repo.packages["autostart"] = {"apps": ["udiskie", "steam"]}
        self.repo.profiles["desktop"]["autostart"] = {"apps": ["brave-origin", "udiskie"]}
        self.cfg["autostart"] = {"add": ['say "hi" \\ bye'], "remove": ["steam"]}
        self.assertEqual(S.resolve(self.repo, self.cfg)["autostart"],
                         ["udiskie", "brave-origin", 'say "hi" \\ bye'])
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual((out / "autostart.kdl").read_text().splitlines()[1:],
                         ['spawn-sh-at-startup "udiskie"', 'spawn-sh-at-startup "brave-origin"',
                          'spawn-sh-at-startup "say \\"hi\\" \\\\ bye"'])

    def test_lists_add_up_from_machine_app_set_and_desktops(self):
        self.cfg["apps"], self.cfg["features"] = "light", ["mine"]
        for desktops, want in ((["niri"], False), (["niri", "kde"], True), (["kde"], True)):
            self.cfg["desktops"] = desktops
            r = S.resolve(self.repo, self.cfg)
            self.assertLessEqual({"fish", "vulkan-radeon", "vlc"}, set(r["paru_install"]))
            self.assertEqual(("plasma-meta" in r["paru_install"], "kde" in S.features(self.repo, self.cfg)), (want, want))
        self.assertEqual(S.features(self.repo, self.cfg), ["amd-gpu-tuning", "all-repos", "kde", "mine"])
        self.assertEqual(S.layered(self.repo, self.cfg, "evaluator", "keep"), ["vlc"])

    def test_kde_alone_leaves_out_what_runs_on_niri(self):
        (self.dots / "dotsets/mine/niri").mkdir()
        for desktops, want in ((["niri"], True), (["niri", "kde"], True), (["kde"], False)):
            cfg = {**copy.deepcopy(self.cfg), "dotset": "mine", "desktops": desktops}
            S.write_plan(self.repo, cfg, self.root / "plan")
            self.assertEqual("niri" in (self.root / "plan/stow.list").read_text().split(), want)
            ids = [i for i, _ in S.once_tasks(self.repo, cfg)]
            for i in ("greeter", "keyring-pam", "dms-plugins"):
                self.assertEqual(i in ids, want, i)
        # DMS records no use there: every app would look unused.
        seen = ({}, "2020-01-01")
        self.assertEqual(S.report(self.root / "plan", 60, installed={"gimp": ["gimp"]}, seen=seen, explicit=[], tracked=False), [])
        self.assertIn("gimp", S.report(self.root / "plan", 60, installed={"gimp": ["gimp"]}, seen=seen, explicit=[])[0])

    def test_report_url_repo_default_local_override(self):
        out = self.root / "plan"
        env = lambda: subprocess.run(["bash", "-c", f'source "{out}/env"; echo "[$SYSUP_REPORT_URL]"'],
                                     capture_output=True, text=True, check=True).stdout.strip()
        self.repo.packages["report"] = {"ntfy": "https://ntfy.sh/t"}
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual(env(), "[https://ntfy.sh/t]")
        self.cfg["report"] = {"url": ""}                          # local opt-out
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual(env(), "[]")

    def test_machine_rows_mark_the_saved_one_and_the_hostname_match(self):
        rows = lambda: self.cli("choices", "machines").stdout.splitlines()
        self.assertEqual(rows(), ["desktop\tTower\t*\thost", "surface\tTablet\t\t"])   # HOSTNAME=desktop
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('profile = "surface"\n')
        self.assertEqual(rows(), ["desktop\tTower\t\thost", "surface\tTablet\t*\t"])

    def test_first_run_state(self):
        self.assertEqual(self.cli("first-run").stdout.strip(), "pending")
        self.assertEqual(self.cli("first-run", "done").stdout.strip(), "done")
        self.assertEqual(self.cli("first-run").stdout.strip(), "done")

    def test_first_run_resumes_even_when_some_one_time_actions_finished(self):
        self.assertEqual(self.cli("first-run", "start").stdout.strip(), "in-progress")
        self.assertEqual(self.cli("once-done", "fish").returncode, 0)
        self.assertEqual(self.cli("first-run").stdout.strip(), "in-progress")

    def test_preview_reads_the_effective_plan_without_creating_config(self):
        r = self.cli("preview")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("System services enabled", r.stdout)
        self.assertIn("git@x:app.git", r.stdout)
        self.assertFalse(self.cfg_path.exists())

    def test_usage_types_follow_heading_comments_not_item_notes(self):
        f = self.dots / "u.toml"
        f.write_text('[paru]\ninstall = [\n    # Gaming\n    "steam",\n    # gperf: makedepend for x\n'
                     '    "gperf",\n    # VR: Pico streaming\n    "alvr-bin",  # note\n]\n')
        self.assertEqual(S.usage_types(f), {"steam": "Gaming", "gperf": "Gaming", "alvr-bin": "VR"})
        plan = self.dots / "plan"; plan.mkdir()
        (plan / "paru-install.list").write_text("steam\nalvr-bin\nlocalpkg\n")
        text = S.preview_text(plan, "machine: p", [], 80, S.usage_types(f))
        self.assertLess(text.index("── Gaming (1)"), text.index("── VR (1)"))
        self.assertIn("── Added on this machine (1)", text)

    def test_first_run_done_when_once_actions_stamped(self):
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('[once]\nfish = 2026-11-01\n')
        self.assertEqual(self.cli("first-run").stdout.strip(), "done")
        self.cfg_path.write_text('[once]\nfish = "skip"\n')
        self.assertEqual(self.cli("first-run").stdout.strip(), "pending")

    def test_kde_feature_of_an_older_config_becomes_a_desktop(self):
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('profile = "desktop"\nfeatures = ["kde", "x"]\n')
        cfg = S.load_local(self.cfg_path)
        self.assertEqual((cfg["desktops"], cfg["features"]), (["niri", "kde"], ["x"]))
        self.assertEqual(self.cli("plan", str(self.root / "p")).returncode, 0)
        self.assertIn("plasma-meta", (self.root / "p/paru-install.list").read_text())
        self.assertIn("SYSUP_DESKTOPS='niri kde'", (self.root / "p/env").read_text())

    def test_app_review_saves_marks_and_changes_the_install_list(self):
        explicit = {"steam": "paru", "fish": "paru", "org.x.App": "flatpak"}
        with patch.dict(os.environ, {"SYSUP_CONFIG": str(self.cfg_path)}):
            cfg = S.load_local(); cfg["paru"]["remove"] = ["gone"]; S.save_local(cfg)
            S.review_save([["steam", "remove"], ["fish", "keep"], ["org.x.App", "remove"]], explicit)
            cfg = S.load_local()
            # "gone" was uninstalled after an earlier review: its mark must survive, or it is reinstalled.
            self.assertEqual((cfg["paru"]["remove"], cfg["flatpak"]["remove"], cfg["evaluator"]["ignore"]),
                             (["gone", "steam"], ["org.x.App"], ["fish"]))
            self.cfg["paru"]["remove"] = cfg["paru"]["remove"]
            self.assertNotIn("steam", S.resolve(self.repo, self.cfg)["paru_install"])
            self.assertEqual(self.cli("review-list").stdout, "to remove: gone steam org.x.App\nto keep: fish\n")
            # "gone" is no longer installed: nothing left to uninstall for it.
            with patch.object(S, "detect_explicit", lambda: explicit), patch("builtins.print") as out:
                S.main(["review-pending"])
            out.assert_called_once_with("steam org.x.App")
            S.review_save([["steam", "keep"], ["fish", ""], ["org.x.App", ""]], explicit)
            cfg = S.load_local()
            self.assertEqual((cfg["paru"]["remove"], cfg["flatpak"]["remove"], cfg["evaluator"]["ignore"]),
                             (["gone"], [], ["steam"]))
            # A shared "keep" is not copied into the local config; marking it to remove still works here.
            S.review_save([["steam", "keep"], ["fish", "remove"]], explicit, ["steam", "fish"])
            cfg = S.load_local()
            self.assertEqual((cfg["paru"]["remove"], cfg["evaluator"]["ignore"]), (["gone", "fish"], []))
            with self.assertRaises(S.ConfigError):
                S.review_save([["ghost", "remove"]], explicit)

    def test_features(self):
        self.assertEqual(S.features(self.repo, self.cfg), ["amd-gpu-tuning", "all-repos"])



    def test_write_plan_files_and_env(self):
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        read = lambda n: (out / n).read_text().split()
        self.assertEqual(read("paru-install.list"), ["fish", "steam", "vulkan-radeon"])
        self.assertEqual(read("paru-pin.list"), ["extra/go"])
        self.assertEqual(read("projects.list"), ["sysup", "git@x:dots.git", "app", "git@x:app.git"])
        self.assertEqual((out / "project-builds.list").read_text(), "app\tmake install\n")
        self.assertEqual(read("stow.list"), ["alacritty", "fish"])
        self.assertEqual(read("systemd-enable.list"), ["cups", "bluetooth", "ollama"])
        self.assertEqual(read("systemd-user.list"), ["mpd"])
        self.assertEqual(read("npm-install.list"), ["@x/dsh"])
        self.assertEqual(read("uv-install.list"), ["graphifyy"])
        self.assertEqual(read("codium-install.list"), ["James-Yu.latex-workshop"])
        self.assertEqual((out / "ufw-allow.list").read_text(),
                         "2234/tcp\nfrom 192.168.1.0/24 to any port 22\n")
        env = subprocess.run(["bash", "-c", f'source "{out}/env"; echo "$SYSUP_PROFILE|$SYSUP_DOTSET|$SYSUP_DOTSET_DIR|$SYSUP_FEATURES"'],
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(env, f"desktop|mine|{self.dots}/dotsets/mine|amd-gpu-tuning all-repos")

    def test_keep_is_known_not_installed(self):
        self.repo.packages.setdefault("paru", {})["keep"] = ["base"]
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertIn("base", (out / "known-packages.list").read_text().split())
        self.assertNotIn("base", (out / "paru-install.list").read_text().split())
        self.assertEqual(S.unlisted_rows(out, explicit={"base": "paru"}), [])

    def test_renamed_profile_is_moved_in_local_config(self):
        (self.dots / "profiles/desktop.toml").rename(self.dots / "profiles/vj_desktop.toml")
        repo = S.load_repo(self.dots)
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('profile = "desktop"\ndotset = "mine"\n')
        with patch.dict(os.environ, {"SYSUP_CONFIG": str(self.cfg_path)}):
            self.assertEqual(S.effective(repo)["profile"], "vj_desktop")
        self.assertEqual(S.load_local(self.cfg_path)["profile"], "vj_desktop")

    def test_the_real_lists_fit_together(self):
        repo = S.load_repo(Path(__file__).resolve().parents[1])
        self.assertLessEqual({"niri", "kde"}, set(repo.desktops))
        for name, machine in repo.profiles.items():
            self.assertIn(machine["apps"], repo.apps, name)
        for name, apps in repo.apps.items():
            self.assertIn(apps["dotset"], repo.dotsets, name)
        base = set(repo.packages["paru"]["install"])
        for kind in (repo.profiles, repo.apps, repo.desktops):   # an app every PC gets needs no second entry
            for name, layer in kind.items():
                self.assertEqual(base & set(layer.get("paru", {}).get("install", [])), set(), name)

    def test_symlinked_old_profile_dir_is_not_a_package(self):
        (self.dots / "dotsets/mine/old").symlink_to("desktop")
        self.assertNotIn("old", self.repo.stow_pkgs("mine", "desktop"))

    def test_report_name_command(self):
        self.assertEqual(self.cli("report-name", "Vj").returncode, 0)
        self.assertEqual(S.load_local(self.cfg_path)["report"]["name"], "Vj")
        self.assertEqual(self.cli("report-name", "").returncode, 0)
        self.assertNotIn("name", S.load_local(self.cfg_path)["report"])

    def test_local_remove_leaves_a_package_out_and_unlisted(self):
        # Nothing uninstalls them: not known, so an installed one is offered by prune-unlisted.
        self.cfg["paru"]["remove"] = ["fish", "steam"]
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertNotIn("steam", (out / "paru-install.list").read_text().split())
        self.assertEqual(S.unlisted_rows(out, explicit={"steam": "paru", "fish": "paru", "vulkan-radeon": "paru"}),
                         ["paru\tfish", "paru\tsteam"])

    def test_unlisted_rows(self):
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        rows = S.unlisted_rows(out, explicit={"fish": "paru", "gimp": "paru", "org.x.App": "flatpak"})
        self.assertEqual(rows, ["paru\tgimp", "flatpak\torg.x.App"])

    def test_without_all_repos_only_sysup_is_cloned(self):
        self.repo.profiles["desktop"]["features"] = ["amd-gpu-tuning"]
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual((out / "projects.list").read_text().split(), ["sysup", "git@x:dots.git"])
        self.assertEqual((out / "project-builds.list").read_text(), "")
        S.write_plan(self.repo, self.cfg, out, repos_selected=["sysup"], repos_seen=["sysup"])
        self.assertEqual((out / "projects.list").read_text().split(), ["sysup", "git@x:dots.git"])  # new app not auto-picked
        S.write_plan(self.repo, self.cfg, out, repos_selected=["app"])
        self.assertEqual((out / "projects.list").read_text().split(), ["app", "git@x:app.git"])  # menu choice wins

    def test_write_plan_selections(self):
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out, stow_selected=["fish"], repos_selected=[])
        self.assertEqual((out / "stow.list").read_text().split(), ["fish"])
        self.assertEqual((out / "projects.list").read_text().split(), [])
        self.assertEqual((out / "project-builds.list").read_text(), "")

    def test_write_plan_adds_account_repos_by_owner_name(self):
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out, repos_selected=["app", "Someone/tool"])
        self.assertEqual((out / "projects.list").read_text().split(),
                         ["app", "git@x:app.git", "tool", "git@github.com:Someone/tool.git"])

    def test_local_ai_configs_only_deploy_with_the_ollama_feature(self):
        for pkg in ("ollama", "cave"):
            (self.repo.root / "dotsets/mine" / pkg).mkdir()
        for feats, want in (([], False), (["ollama-model"], True)):
            cfg = {**copy.deepcopy(self.cfg), "dotset": "mine", "features": feats}
            with tempfile.TemporaryDirectory() as out:
                S.write_plan(self.repo, cfg, Path(out))
                stow = (Path(out) / "stow.list").read_text().split()
            self.assertEqual(("ollama" in stow, "cave" in stow), (want, want))
            self.assertIn("alacritty", stow)

    def test_profile_variant_replaces_package(self):
        mine = self.dots / "dotsets/mine"
        for d in ("alacritty@surface", "fish@desktop", "mpd@surface"):
            (mine / d).mkdir()
        self.assertEqual(self.repo.stow_pkgs("mine", "surface"), ["alacritty@surface", "fish", "mpd@surface"])
        self.assertEqual(self.repo.stow_pkgs("mine", "desktop"), ["alacritty", "fish@desktop"])
        out = self.root / "plan"
        S.write_plan(self.repo, {**self.cfg, "profile": "surface"}, out, stow_selected=["alacritty"])
        self.assertEqual((out / "stow.list").read_text(), "alacritty@surface\n")

    def test_write_plan_dotset_none(self):
        self.cfg["dotset"] = "none"
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual((out / "stow.list").read_text(), "")
        env = subprocess.run(["bash", "-c", f'source "{out}/env"; echo "[$SYSUP_DOTSET_DIR]"'],
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(env, "[]")




class PlanCommandTests(Tmp):
    def run_plan(self, host, cfg_text=None):
        if cfg_text is not None:
            self.cfg_path.parent.mkdir(exist_ok=True)
            self.cfg_path.write_text(cfg_text)
        env = {**os.environ, "SYSUP_CONFIG": str(self.cfg_path), "SYSUP_DOTS": str(self.dots),
               "HOSTNAME": host, }
        out = self.root / "plan"
        r = subprocess.run([sys.executable, "-B", str(HELPER), "plan", str(out)],
                           env=env, capture_output=True, text=True)
        return r, out

    def profile_of(self, out):
        return subprocess.run(["bash", "-c", f'source "{out}/env"; echo "$SYSUP_PROFILE $SYSUP_DOTSET"'],
                              capture_output=True, text=True).stdout.strip()

    def test_hostname_match_without_config(self):
        r, out = self.run_plan("my-surface-pro")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.profile_of(out), "surface mine")

    def test_config_wins_over_hostname(self):
        r, out = self.run_plan("my-surface-pro", 'profile = "desktop"\ndotset = "none"\n')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.profile_of(out), "desktop none")

    def test_invalid_config_falls_back_to_hostname(self):
        r, out = self.run_plan("desktop", 'profile = "deleted"\ndotset = "mine"\n')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.profile_of(out), "desktop mine")

    def test_broken_config_fails_clearly(self):
        r, _ = self.run_plan("desktop", 'profile = [\n')
        self.assertEqual(r.returncode, 2)
        self.assertIn("fix or delete", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_unknown_host_without_config_fails_clearly(self):
        r, out = self.run_plan("friends-laptop")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no profile for host 'friends-laptop'", r.stderr)
        self.assertIn("sysup --profile", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


HAS_TEXTUAL = importlib.util.find_spec("textual") is not None


class LastCheckTests(Tmp):
    def test_summary_from_last_check_file(self):
        f = self.root / "last-check.tsv"
        self.assertEqual(S.last_check(f), "")
        f.write_text("pacman-db\tok\n@warnings\t0\n")
        self.assertIn("check today: ok", S.last_check(f))
        f.write_text("pacman-db\tfail\nfirmware\tok\n@warnings\t2\n")
        self.assertIn("1 failed (pacman-db)", S.last_check(f))
        f.write_text("x\tok\n@warnings\t2\n")
        self.assertIn("2 warnings", S.last_check(f, now=f.stat().st_mtime + 3 * 86400))
        self.assertIn("3d ago", S.last_check(f, now=f.stat().st_mtime + 3 * 86400))


    def test_add_to_list_keeps_comments_and_shapes(self):
        f = self.root / "x.toml"
        f.write_text('# top\n[paru]\ninstall = [\n    "a",  # why a\n    # group\n]\nremove = ["r"]\n'
                     '[flatpak]\ninstall = ["f"]\n[npm]\nx = 1\n')
        for sec in ("paru", "flatpak", "npm", "uv"):
            S.add_to_list(f, sec, "new")
        text = f.read_text()
        self.assertIn("# why a", text)
        self.assertIn("# group", text)
        d = __import__("tomllib").loads(text)
        self.assertEqual(d["paru"], {"install": ["a", "new"], "remove": ["r"]})
        self.assertEqual(d["flatpak"]["install"], ["new", "f"])
        self.assertEqual(d["npm"], {"install": ["new"], "x": 1})
        self.assertEqual(d["uv"]["install"], ["new"])

    def test_add_to_list_refuses_to_write_broken_toml(self):
        f = self.root / "x.toml"
        f.write_text('[paru]\ninstall = [\n    "a",\n')  # unterminated
        with self.assertRaises(S.ConfigError):
            S.add_to_list(f, "paru", "new")
        self.assertEqual(f.read_text(), '[paru]\ninstall = [\n    "a",\n')




class UnusedTests(unittest.TestCase):
    def test_report_unlisted_idle_and_tracking_gate(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "paru-install.list").write_text("steam\ngimp\n")
            db = t / "wellbeing"
            db.mkdir()
            # BoltDB stores records as plain JSON between binary pages.
            (db / "db").write_bytes(b"\x00\x01" + b'{"date":"2026-01-01","active":5,"apps":{"Steam":60}}'
                                    + b"\xff" + b'{"date":"2026-03-01","active":5,"apps":{"steam":60}}')
            (t / "appusage.json").write_text('{"appUsageRanking":{"org.gimp.GIMP":{"lastUsed":1000}}}')
            seen = S.last_seen(t)
            installed = {"steam": {"steam"}, "gimp": {"org.gimp.gimp", "gimp"},
                         "stray": {"stray"}, "vim": set()}
            now = time.mktime(time.strptime("2026-03-10", "%Y-%m-%d"))
            (t / "ignore.list").write_text("base\nold\n")
            explicit = {"steam", "gimp", "stray", "vim", "base", "old", "com.x.Y"}
            lines = S.report(t, 30, now, installed, seen, explicit)
            self.assertEqual(lines[0], "3 installed but in no package list: "
                                       "com.x.Y stray vim")
            self.assertIn("gimp (1970-01-01)", lines[1])
            self.assertIn("stray (never)", lines[1])
            self.assertNotIn("steam", lines[1])
            self.assertNotIn("vim", lines[1])  # terminal app: not trackable
            self.assertNotIn("stray", S.report(t, 30, now, installed, seen, explicit, keep=["stray"])[1])
            self.assertIn("2 installed but in no package list: com.x.Y vim",
                          S.report(t, 30, now, installed, seen, explicit, marked=["stray"])[0])
            # Tracking younger than the window → no idle verdicts yet.
            lines = S.report(t, 100, now, installed, seen, explicit)
            self.assertTrue(lines[1].startswith("Unused-app check starts 2026-04-11"))

    def test_broken_wellbeing_record_is_skipped(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "wellbeing").mkdir()
            (t / "wellbeing/db").write_bytes(b'{"date":"2026-01-01","active":5,"apps":{"Steam":}}'
                                             + b'{"date":"2026-13-45","active":5,"apps":{"x":1}}'
                                             + b'{"date":"2026-02-01","active":5,"apps":{"gimp":9}}')
            seen, first = S.last_seen(t)
            self.assertEqual(first, "2026-02-01")
            self.assertIn("gimp", seen)

    def test_app_evaluator_scores(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "wellbeing").mkdir()
            # The same day twice (stale page, smaller total): only the larger one counts.
            (t / "wellbeing/db").write_bytes(b'{"date":"2026-03-01","active":5,"apps":{"Steam":3600}}'
                                             b'\xff{"date":"2026-03-01","active":5,"apps":{"Steam":7200}}'
                                             b'{"date":"2026-03-08","active":5,"apps":{"steam":3600}}')
            (t / "appusage.json").write_text('{"appUsageRanking":{"steam":{"lastUsed":1000,"usageCount":4}}}')
            (t / "log").write_text("[2026-01-01T10:00:00+0100] [ALPM] installed old (1-1)\n"
                                   "[2026-03-09T10:00:00+0100] [ALPM] installed new (1-1)\n"
                                   "[2026-03-10T10:00:00+0100] [ALPM] upgraded old (1-1 -> 2-1)\n")
            installed = {"old": {"old"}, "new": {"new"}, "steam": {"steam"}, "vim": set()}
            used = S.usage(t)
            scored = S.score_rows(used, installed, S.install_days(t / "log"), S.datetime.date(2026, 3, 11))
            lines = S.evaluate(scored, [], used["first"])
            rows = [l.split() for l in lines[3:6]]
            self.assertEqual(rows[0], ["steam", "3.0", "4", "3", "4"])
            self.assertEqual(rows[1], ["new", "0.0", "0", "2", "-2", "never", "opened"])
            self.assertEqual(rows[2], ["old", "0.0", "0", "10", "-10", "never", "opened"])  # from the first tracked day
            self.assertNotIn("vim", "\n".join(lines))
            self.assertIn("No usage data", S.evaluate([], [], S.usage(t / "none")["first"])[0])

    def test_app_evaluator_shows_best_and_worst_without_ignored_or_repeats(self):
        rows = [(50 - i, f"app{i:02}", 0.0, 0, 0, "") for i in range(25)]
        text = "\n".join(S.evaluate(rows, ["app00", "app24"], "2026-01-01"))
        shown = S.re.findall(r"app\d\d", text)
        self.assertEqual(shown, [f"app{i:02}" for i in [*range(1, 11), *range(14, 24)]])
        self.assertIn("23 apps scored, 2 marked to keep", text)
        shown = S.re.findall(r"app\d\d", "\n".join(S.evaluate(rows[:13], [], "2026-01-01")))
        self.assertEqual(shown, [f"app{i:02}" for i in range(13)])   # few apps: none listed twice

    def test_launcher_scan_skipped_before_tracking_window(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            with patch.object(S, "apps", side_effect=AssertionError("apps() called")):
                lines = S.report(t, 60, time.time(), None, ({}, None), {"x"})
            self.assertTrue(any(l.startswith("Unused-app check starts") for l in lines))

    def test_desktop_keys(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "com.spotify.Client.desktop")
            f.write_text("[Desktop Entry]\nExec=/usr/bin/flatpak run x\nStartupWMClass=spotify\n")
            self.assertEqual(S.desktop_keys(f), {"com.spotify.client", "client", "spotify"})
            f.write_text("[Desktop Entry]\nTerminal=true\n")
            self.assertEqual(S.desktop_keys(f), set())
            f.write_text("[Desktop Entry]\nNoDisplay=true\n")
            self.assertIsNone(S.desktop_keys(f))

    def test_desktop_keys_dangling_link_skipped(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "x.desktop")
            f.symlink_to(Path(t, "missing"))
            self.assertIsNone(S.desktop_keys(f))

    def test_dumps_roundtrip_escapes(self):
        d = {"a": "x\x7fy\"\\\n", "we ird.k": 1, "t": {"k.1": "v", "ok_-": ["a\x7f"]}, "t t": {"z": True}}
        self.assertEqual(tomllib.loads(S.dumps(d)), d)

    def test_dumps_deep_nesting_raises(self):
        with self.assertRaises(ValueError):
            S.dumps({"t": {"u": {"v": 1}}})



class CommandTests(Tmp):
    def local(self):
        return tomllib.loads(self.cfg_path.read_text())

    def test_add_targets(self):
        for where, src in (("local", "paru"), ("remove", "paru"), ("ignore", "flatpak")):
            r = self.cli("add", where, src, "x")
            self.assertEqual(r.returncode, 0, r.stderr)
        d = self.local()
        self.assertEqual(d["paru"]["add"], ["x"])
        self.assertEqual(d["paru"]["remove"], ["x"])
        self.assertEqual(d["ignored"]["flatpak"], ["x"])

    def test_add_edits_the_chosen_repo_files(self):
        self.assertEqual(self.cli("add", "shared", "paru", "newpkg").returncode, 0)
        self.assertIn("newpkg", tomllib.loads((self.dots / "packages.toml").read_text())["paru"]["install"])
        read = lambda f: tomllib.loads((self.dots / f).read_text()).get("flatpak", {}).get("install")
        self.assertEqual(self.cli("add", "machine", "flatpak", "com.x.Y", "surface").returncode, 0)
        self.assertEqual(read("profiles/surface.toml"), ["com.x.Y"])
        self.assertEqual(self.cli("add", "apps", "flatpak", "com.x.One", "light").returncode, 0)
        self.assertEqual((read("apps/light.toml"), read("apps/full.toml")), (["com.x.One"], None))
        self.assertEqual(self.cli("add", "all-apps", "flatpak", "com.x.All").returncode, 0)
        self.assertEqual((read("apps/light.toml"), read("apps/full.toml")), (["com.x.One", "com.x.All"], ["com.x.All"]))

    def test_add_errors_write_nothing(self):
        r = self.cli("add", "machine", "paru", "x", "")
        self.assertEqual(r.returncode, 2)
        self.assertIn("sysup --profile", r.stderr)
        self.assertFalse(self.cfg_path.exists())

    def test_choose_validates_and_saves(self):
        r = self.cli("choose", "bogus")
        self.assertEqual(r.returncode, 2)
        self.assertIn("desktop, surface", r.stderr)
        r = self.cli("choose", "surface")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("apps: light   desktop: niri   dotfiles: mine", r.stdout)   # the machine's suggestions
        self.assertEqual(self.cli("choose", "surface", "nope").returncode, 2)
        self.assertEqual(self.local()["profile"], "surface")

    def test_app_set_and_desktops_are_chosen_apart_from_the_machine(self):
        self.assertEqual(self.cli("choose-apps", "bogus").returncode, 2)
        self.assertEqual(self.cli("choose-desktops", "niri", "gnome").returncode, 2)
        self.assertFalse(self.cfg_path.exists())
        self.assertEqual(self.cli("choose-apps", "light").returncode, 0)
        self.assertEqual(self.cli("choose-desktops", "kde", "niri").returncode, 0)
        self.assertEqual((self.local()["apps"], self.local()["desktops"]), ("light", ["niri", "kde"]))
        self.assertEqual(self.cli("choose", "desktop").returncode, 0)          # keeps both choices
        self.assertEqual(self.local()["apps"], "light")
        rows = lambda k: self.cli("choices", k).stdout.splitlines()
        self.assertEqual(rows("apps"), ["full\tAll\t\t", "light\tSome\t*\t"])
        self.assertEqual(rows("desktops"), ["niri\tTiling\t*\t", "kde\tPlasma\t*\t"])

    def test_app_set_brings_its_dotfiles_unless_another_set_was_picked(self):
        (self.dots / "dotsets/other").mkdir()
        (self.dots / "apps/friend.toml").write_text('dotset = "other"\n')
        self.cli("choose-apps", "friend")
        self.assertEqual(self.local()["dotset"], "other")
        self.cli("choose", "desktop", "none")                                   # by hand
        self.cli("choose-apps", "full")
        self.assertEqual(self.local()["dotset"], "none")

    def test_once_done_skip_and_status(self):
        self.cli("choose", "desktop")
        self.assertEqual(self.cli("once-done", "services", "stow-symlinks").returncode, 0)
        self.assertEqual(self.cli("once-skip", "fish").returncode, 0)
        self.assertEqual(self.cli("once-skip", "stow-symlinks").returncode, 2)
        once = self.local()["once"]
        self.assertEqual(once, {"services": datetime.date.today(), "fish": "skip"})
        out = self.cli("status").stdout
        self.assertIn(f"services", out)
        self.assertIn(f"done {datetime.date.today()}", out)
        self.assertIn("skipped", out)
        self.assertNotIn("surface-secureboot", out)  # needs linux-surface feature

    def test_actions_table_groups_ids_with_labels(self):
        out = S.actions_table(["fish", "sources", "install", "mystery"])
        self.assertEqual(out[:3], ["  packages:", "    sources  Refresh package sources",
                                   "    install  Upgrade and install packages"])
        self.assertIn("  apps:", out)
        self.assertEqual(out[-1], "    mystery")

    def test_menu_rows_carry_label_state_and_hide_gated(self):
        self.cli("choose", "desktop")
        self.cli("once-done", "services")
        r = self.cli("menu", "sources", "services", "fish", "surface-secureboot", "ollama")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [line.split("\t") for line in r.stdout.splitlines()]
        self.assertEqual([row[0] for row in rows], ["fish", "services"])  # gated ones hidden, sources = main menu
        self.assertTrue(all(len(row) == 5 for row in rows))
        self.assertEqual(rows[0][1:4], ["not done yet", "Configure fish and tide", "never run"])
        self.assertEqual((rows[1][1], rows[1][3]), ("done or skipped", f"done {datetime.date.today()}"))
        self.assertEqual(self.cli("menu", "kernels").stdout.split("\t")[1:4], ["any time", "Manage kernels", ""])
        r = self.cli("menu", "sources", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("nope", r.stderr)

    def test_every_menu_order_id_has_a_menu_entry(self):
        script = (ROOT / "scripts/.local/bin/sysup").read_text()
        ids = next(l for l in script.splitlines() if l.startswith("MENU_ORDER=("))[12:-1].split()
        self.assertEqual(sorted(ids), sorted(S.ACTIONS))
        self.assertTrue(set(S.ONCE) <= set(ids))
        self.assertTrue({g for g, _, _ in S.ACTIONS.values()} <= set(S.GROUPS))
        # Every step is in PC setup or part of a row of the main menu.
        main_menu = {"sources", "install", "audit", "orphan-removal", "prune-unlisted", "pacnew-merge", "rebuild",  # check, update
                     "lostfiles", "lynis", "launchers", "stow-settings", "export", "stow-symlinks", "dms-import", "repos"}
        self.assertEqual(set(ids) - set(S.ONCE) - set(S.SETUP_ANY), main_menu)

    def test_migrates_old_config_once(self):
        xdg = self.root / "xdg"
        (xdg / "vjupdate").mkdir(parents=True)
        (xdg / "vjupdate/config.toml").write_text(
            'profile = "surface"\ndotset = "mine"\n[last]\nmaint = ["audit"]\ndotfiles = ["fish"]\n')
        r = self.cli("plan", str(self.root / "plan"), cfg=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("moved", r.stderr)
        new = tomllib.loads((xdg / "sysup/config.toml").read_text())
        self.assertEqual(new["profile"], "surface")
        self.assertEqual(new["select"], {"dotfiles": ["fish"]})
        self.assertNotIn("last", new)
        self.assertFalse((xdg / "vjupdate/config.toml").exists())
        self.assertEqual((self.root / "plan/stow.list").read_text(), "fish\n")

    def test_writing_command_migrates_old_config_first(self):
        """A writing command used to create the new file first, stranding the old one for good."""
        xdg = self.root / "xdg"
        (xdg / "vjupdate").mkdir(parents=True)
        (xdg / "vjupdate/config.toml").write_text('profile = "surface"\ndotset = "mine"\n[once]\nservices = "2026-01-01"\n')
        r = self.cli("choose-desktops", "kde", cfg=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        new = tomllib.loads((xdg / "sysup/config.toml").read_text())
        self.assertEqual((new["profile"], new["once"]["services"], new["desktops"]), ("surface", "2026-01-01", ["kde"]))
        self.assertFalse((xdg / "vjupdate/config.toml").exists())

    def test_stale_dotset_keeps_chosen_profile(self):
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('profile = "surface"\ndotset = "renamed-away"\n')
        r = self.cli("plan", str(self.root / "plan"), HOSTNAME="no-match-host")
        self.assertEqual(r.returncode, 0, r.stderr)
        env = (self.root / "plan/env").read_text()
        self.assertIn("SYSUP_PROFILE=surface", env)

    def test_migration_never_overwrites_new_config(self):
        xdg = self.root / "xdg"
        for d, prof in (("vjupdate", "surface"), ("sysup", "desktop")):
            (xdg / d).mkdir(parents=True)
            (xdg / d / "config.toml").write_text(f'profile = "{prof}"\ndotset = "mine"\n')
        self.cli("plan", str(self.root / "plan"), cfg=False)
        self.assertIn("desktop", (xdg / "sysup/config.toml").read_text())
        self.assertTrue((xdg / "vjupdate/config.toml").exists())


class WifiKeyfileTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def keyfile(self, name, body):
        (self.d / name).write_text(body)

    def test_read_skips_eap_wep_hotspot_and_agent_secrets(self):
        self.keyfile("home.nmconnection", "[connection]\nid=home\ntype=wifi\n[wifi]\nmode=infrastructure\nssid=Home Net.x\nhidden=true\n"
                     "[wifi-security]\nkey-mgmt=wpa-psk\npsk=a:b=c\\\\d\n")
        self.keyfile("open.nmconnection", "[connection]\ntype=wifi\n[wifi]\nssid=118;106;\n")
        self.keyfile("work.nmconnection", "[connection]\ntype=wifi\n[wifi]\nssid=work\n[wifi-security]\nkey-mgmt=wpa-eap\n")
        self.keyfile("wep.nmconnection", "[connection]\ntype=wifi\n[wifi]\nssid=old\n[wifi-security]\nkey-mgmt=none\nwep-key0=x\n")
        self.keyfile("ap.nmconnection", "[connection]\ntype=wifi\n[wifi]\nmode=ap\nssid=hotspot\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=12345678\n")
        self.keyfile("agent.nmconnection", "[connection]\ntype=wifi\n[wifi]\nssid=agent\n[wifi-security]\nkey-mgmt=sae\npsk-flags=1\n")
        self.keyfile("eth.nmconnection", "[connection]\ntype=ethernet\n")
        got = S.wifi_read(self.d)
        self.assertEqual(got, [{"ssid": "Home Net.x", "key_mgmt": "wpa-psk", "psk": "a:b=c\\d", "hidden": True},
                               {"ssid": "vj", "key_mgmt": "", "psk": "", "hidden": False}])

    def test_write_adds_then_round_trips_unchanged(self):
        nets = [{"ssid": "Home Net", "key_mgmt": "wpa-psk", "psk": " sp:a=ce\\", "hidden": True},
                {"ssid": "cafe", "key_mgmt": "", "psk": "", "hidden": False}]
        self.assertEqual(S.wifi_write(self.d, nets), ["added Home Net", "added cafe"])
        for f in self.d.glob("*.nmconnection"):
            self.assertEqual(f.stat().st_mode & 0o777, 0o600)
        self.assertEqual(S.wifi_read(self.d), nets)
        self.assertEqual(S.wifi_write(self.d, nets), ["unchanged Home Net", "unchanged cafe"])
        self.assertEqual(sorted(f.name for f in self.d.iterdir()), ["Home Net.nmconnection", "cafe.nmconnection"])

    def test_write_updates_only_the_password(self):
        self.keyfile("x.nmconnection", "[connection]\nid=mine\nuuid=u-1\ntype=wifi\nautoconnect-priority=5\n"
                     "[wifi]\nssid=home\ncloned-mac-address=stable\n[wifi-security]\nkey-mgmt=wpa-psk\npsk=old-pass\n")
        out = S.wifi_write(self.d, [{"ssid": "home", "key_mgmt": "sae", "psk": "new-pass"}])
        self.assertEqual(out, ["updated home"])
        text = (self.d / "x.nmconnection").read_text()
        for line in ("id=mine", "uuid=u-1", "autoconnect-priority=5", "cloned-mac-address=stable",
                     "key-mgmt=sae", "psk=new-pass"):
            self.assertIn(line + "\n", text)
        self.assertNotIn("old-pass", text)

    def test_write_skips_invalid_entries(self):
        bad = [{"ssid": "", "key_mgmt": "", "psk": ""}, {"ssid": "w", "key_mgmt": "wpa-eap", "psk": "x"},
               {"ssid": "n", "key_mgmt": "wpa-psk", "psk": ""}, "junk", {"ssid": "../etc", "key_mgmt": "", "psk": ""}]
        self.assertEqual(S.wifi_write(self.d, bad), ["added ../etc"])
        self.assertEqual([f.name for f in self.d.iterdir()], ["_etc.nmconnection"])
        with self.assertRaises(S.ConfigError):
            S.wifi_write(self.d, {"ssid": "x"})

    def test_import_preserves_enterprise_profile(self):
        path = self.d / "work.nmconnection"
        body = "[connection]\ntype=wifi\n[wifi]\nssid=work\n[wifi-security]\nkey-mgmt=wpa-eap\n"
        path.write_text(body)
        S.wifi_write(self.d, [{"ssid": "work"}])
        self.assertEqual(path.read_text(), body)
        self.assertEqual(list(self.d.iterdir()), [path])


class RepoMenuTests(Tmp):
    def setUp(self):
        super().setUp()
        (self.dots / "projects.toml").write_text(
            '[[repo]]\nname = "sysup"\nurl = "git@github.com:Me/dots.git"\n'
            '[[repo]]\nname = "app"\nurl = "https://github.com/Other/app.git"\nbuild = "make"\n')
        self.repo = S.load_repo(self.dots)
        self.home = self.root / "Projects"
        (self.home / "old").mkdir(parents=True)
        self.listing = [("Me/dots", ""), ("Me/new", "fresh"), ("Me/old", "")]
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('features = ["all-repos"]\n')  # desktop/surface: every projects.toml repo

    def rows(self, sel=None, listing=None):
        cfg = S.load_local(self.cfg_path)
        cfg["github"] = "Me"
        if sel is not None:
            cfg["select"]["repos"] = sel
        out = S.repo_rows(self.repo, cfg, self.listing if listing is None else listing, home=self.home)
        return [r.split("\t") for r in out]

    def test_default_marks_projects_toml_and_cloned_account_repos(self):
        rows = self.rows()
        self.assertEqual([(r[0], r[2]) for r in rows],
                         [("sysup", "x"), ("app", "x"), ("Me/new", " "), ("Me/old", "x")])  # Me/dots deduped
        self.assertEqual(rows[2][1], "github: Me")
        self.assertEqual(rows[2][3], "new  — fresh")
        self.assertEqual(rows[3][3], "old  (cloned)")

    def test_saved_selection_drives_marks(self):
        self.assertEqual([r[2] for r in self.rows(sel=["app", "Me/new"])], [" ", "x", "x", " "])

    def test_repos_added_after_save_start_ticked(self):
        cfg = S.load_local(self.cfg_path)
        cfg["github"] = "Me"
        cfg["select"].update(repos=["sysup"], repos_seen=["sysup", "Me/old"])  # app + Me/new are new
        rows = S.repo_rows(self.repo, cfg, self.listing, home=self.home)
        self.assertEqual([(r.split("\t")[0], r.split("\t")[2]) for r in rows],
                         [("sysup", "x"), ("app", "x"), ("Me/new", "x"), ("Me/old", " ")])
        out = self.root / "plan"
        S.write_plan(self.repo, cfg, out, repos_selected=["sysup"], repos_seen=["sysup", "Me/old"])
        self.assertEqual((out / "projects.list").read_text().split(),
                         ["sysup", "git@github.com:Me/dots.git", "app", "https://github.com/Other/app.git"])

    def test_select_repos_rejects_duplicate_clone_directories(self):
        before = self.cfg_path.read_bytes()
        r = self.cli("select-repos", "Me/tool", "Someone/tool")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("share a clone directory: tool", r.stderr)
        self.assertEqual(self.cfg_path.read_bytes(), before)

    def test_select_repos_records_seen(self):
        r = self.cli("select-repos", "sysup", "--seen", "sysup", "app", "Me/new")
        self.assertEqual(r.returncode, 0, r.stderr)
        sel = tomllib.loads(self.cfg_path.read_text())["select"]
        self.assertEqual((sel["repos"], sel["repos_seen"]), (["sysup"], ["sysup", "app", "Me/new"]))
        self.assertEqual(self.cli("select-repos", "--seen", "bad name").returncode, 2)

    def test_listing_error_is_one_unselectable_row(self):
        rows = self.rows(listing=S.ConfigError("gh down"))
        self.assertEqual(rows[-1][:2], ["", "github: Me"])
        self.assertIn("gh down", rows[-1][3])

    def test_select_repos_validates_and_saves(self):
        r = self.cli("select-repos", "sysup", "Me/new", "Me/new")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(tomllib.loads(self.cfg_path.read_text())["select"]["repos"], ["sysup", "Me/new"])
        for bad in ("nope", "-x", "a/b c", "../etc"):
            self.assertEqual(self.cli("select-repos", bad).returncode, 2, bad)
        self.assertEqual(self.cli("select-repos").returncode, 0)  # nothing marked = clone nothing
        self.assertEqual(tomllib.loads(self.cfg_path.read_text())["select"]["repos"], [])

    def test_account_set_and_validated(self):
        r = self.cli("account", "Friend-1")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, "Friend-1"))
        self.assertEqual(tomllib.loads(self.cfg_path.read_text())["github"], "Friend-1")
        self.assertEqual(self.cli("account", "bad name").returncode, 2)
        self.assertEqual(self.cli("account", "-x").returncode, 2)


if __name__ == '__main__':
    unittest.main()
