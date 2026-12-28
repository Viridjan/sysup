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
    (d / "system.toml").write_text(
        '[paru]\ninstall = ["fish", "git", "steam"]\nremove = ["wine"]\nhold = ["vectorcraft"]\npin = ["extra/go"]\nskip = ["git"]\n'
        '[flatpak]\ninstall = ["com.spotify.Client"]\nremove = ["org.old.App"]\n'
        '[systemd]\nenable = ["cups", "bluetooth"]\nuser = ["mpd"]\n[npm]\ninstall = ["@x/dsh"]\n[uv]\ninstall = ["graphifyy"]\n[codium]\ninstall = ["James-Yu.latex-workshop"]\n[ufw]\nallow = ["2234/tcp"]\n'
        '[[repo]]\nname = "sysup"\nurl = "git@x:dots.git"\n')
    (d / "profiles/desktop.toml").write_text(
        'description = "Tower"\nhostname = "desktop"\napps = "full"\nfeatures = ["amd-gpu-tuning"]\n'
        '[paru]\ninstall = ["vulkan-radeon", "fish"]\n[systemd]\nenable = ["ollama", "cups"]\n[ufw]\nallow = ["from 192.168.1.0/24 to any port 22", "2234/tcp"]\n')
    (d / "profiles/surface.toml").write_text(
        'description = "Tablet"\nhostname = "surface"\napps = "light"\nfeatures = ["linux-surface"]\n')
    (d / "apps").mkdir()
    (d / "apps/full.toml").write_text('description = "All"\ndotset = "mine"\n'
                                      '[[repo]]\nname = "app"\nurl = "git@x:app.git"\nbuild = "make install"\n')
    (d / "apps/light.toml").write_text('description = "Some"\ndotset = "mine"\n[paru]\ninstall = ["vlc"]\n[evaluator]\nkeep = ["vlc"]\n')
    (d / "desktops").mkdir()
    (d / "desktops/niri.toml").write_text('description = "Tiling"\n[paru]\ninstall = []\n')
    (d / "desktops/kde.toml").write_text('description = "Plasma"\nfeatures = ["kde"]\n[paru]\ninstall = ["plasma-meta"]\n')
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
        self.assertEqual(repo.packages["repo"][0]["name"], "sysup")
        self.assertEqual(repo.packages["paru"]["hold"], ["vectorcraft"])



class ResolveTests(Tmp):
    def setUp(self):
        super().setUp()
        self.repo = S.load_repo(self.dots)
        self.cfg = S.load_local(self.cfg_path)
        self.cfg.update(profile="desktop", apps="full", dotset="mine")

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
        for desktops, want in ((["niri"], False), (["niri", "kde"], True)):
            self.cfg["desktops"] = desktops
            r = S.resolve(self.repo, self.cfg)
            self.assertLessEqual({"fish", "vulkan-radeon", "vlc"}, set(r["paru_install"]))
            self.assertEqual(("plasma-meta" in r["paru_install"], "kde" in S.features(self.repo, self.cfg)), (want, want))
        self.assertEqual(S.features(self.repo, self.cfg), ["kde", "amd-gpu-tuning", "mine"])
        self.assertEqual(S.layered(self.repo, self.cfg, "evaluator", "keep"), ["vlc"])

    def test_lists_add_up_from_the_base_to_the_wishes(self):
        # 2026-12-23, user: the desktop is more basic than the machine and its apps.
        self.cfg["apps"], self.cfg["desktops"] = "light", ["niri", "kde"]
        self.repo.packages["order"] = {"x": ["system"]}
        self.repo.desktops["niri"]["order"] = {"x": ["niri"]}
        self.repo.desktops["kde"]["order"] = {"x": ["kde"]}
        self.repo.profiles["desktop"]["order"] = {"x": ["machine"]}
        self.repo.apps["light"]["order"] = {"x": ["apps"]}
        self.assertEqual(S.layered(self.repo, self.cfg, "order", "x"), ["system", "niri", "kde", "machine", "apps"])
        for name, layer in S._layer_files(self.repo, self.cfg):
            self.assertIn(layer["order"]["x"][0].replace("machine", "profiles"), name)

    def test_niri_is_always_a_desktop(self):
        # 2026-12-17, user: KDE only next to niri; a saved KDE-alone choice gets niri back.
        path = self.root / "kde-alone.toml"
        path.write_text('desktops = ["kde"]\n')
        self.assertEqual(S.load_local(path)["desktops"], ["niri", "kde"])
        self.assertEqual(S.with_niri(["kde", "niri", "kde"]), ["niri", "kde"])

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
        self.assertEqual(S.features(self.repo, self.cfg), ["amd-gpu-tuning"])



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
        self.assertEqual(env, f"desktop|mine|{self.dots}/dotsets/mine|amd-gpu-tuning")

    def test_kde_wallpaper_later_layer_wins(self):
        self.repo.packages["kde"] = {"wallpaper": "base.svg"}
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertIn("SYSUP_KDE_WALLPAPER=base.svg", (out / "env").read_text())

    def test_keep_is_known_not_installed(self):
        self.repo.packages.setdefault("paru", {})["keep"] = ["base"]
        out = self.root / "plan"
        S.write_plan(self.repo, self.cfg, out)
        self.assertIn("base", (out / "known-packages.list").read_text().split())
        self.assertNotIn("base", (out / "paru-install.list").read_text().split())
        self.assertNotIn("base", (out / "listed-packages.list").read_text().split())   # an orphaned keep name is removed
        self.assertEqual(S.unlisted_rows(out, explicit={"base": "paru"}), [])

    def test_renamed_profile_is_moved_in_local_config(self):
        (self.dots / "profiles/desktop.toml").rename(self.dots / "profiles/vj_desktop.toml")
        repo = S.load_repo(self.dots)
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('profile = "desktop"\ndotset = "mine"\n')
        with patch.dict(os.environ, {"SYSUP_CONFIG": str(self.cfg_path)}):
            self.assertEqual(S.effective(repo)["profile"], "vj_desktop")
        self.assertEqual(S.load_local(self.cfg_path)["profile"], "vj_desktop")

    def test_old_widget_panel_starts_nowhere(self):
        repo = S.load_repo(Path(__file__).resolve().parents[1])
        for name in ("vj_desktop", "vj_surface", "plancia"):
            cfg = dict(self.cfg, profile=name, apps=repo.profiles[name]["apps"],
                       desktops=["niri"], dotset="viridjan")
            plan = S.resolve(repo, cfg)
            self.assertFalse([a for a in plan["autostart"] if "widgets.qml" in a], name)
            self.assertNotIn("quickshell", plan["paru_install"])   # the overlays run on dms qs (2026-12-26)
            dms = next(r for r in plan["restart"] if "dms.service" in r)
            self.assertIn("dux-qt-runtime", dms.split("\t")[2].split())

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

    def test_report_url_command(self):
        url = lambda: S.load_local(self.cfg_path)["report"].get("url")
        r = self.cli("report-url", "new")
        self.assertEqual(r.returncode, 0)
        self.assertRegex(url(), r"^https://ntfy\.sh/sysup-[0-9a-f]{24}$")
        self.assertEqual(r.stdout.strip(), url())
        self.assertEqual(self.cli("report-url", "https://ntfy.example/t1").returncode, 0)
        self.assertEqual(url(), "https://ntfy.example/t1")
        self.assertEqual(self.cli("report-url", "nonsense").returncode, 2)
        self.assertEqual(url(), "https://ntfy.example/t1")
        self.cli("report-url", "off")
        self.assertEqual(url(), "")
        self.cli("report-url", "default")
        self.assertIsNone(url())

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

    def test_project_deps_follow_the_clone(self):
        app = self.repo.apps["full"]["repo"][0]
        app["deps"] = ["cmake", "fish", "gone"]
        self.cfg["paru"]["remove"] = ["gone"]  # a build tool wins over the app review's remove
        out = self.root / "plan"
        read = lambda n: (out / n).read_text().split()
        S.write_plan(self.repo, self.cfg, out)
        self.assertEqual(read("paru-install.list"), ["fish", "steam", "vulkan-radeon", "cmake", "gone"])
        self.assertIn("cmake", read("known-packages.list"))
        S.write_plan(self.repo, self.cfg, out, repos_selected=["sysup"])
        self.assertNotIn("cmake", read("paru-install.list"))
        with patch.object(S, "load_repo", return_value=self.repo), \
             patch.object(S, "effective", return_value=self.cfg):
            self.assertEqual(S.project_deps(self.repo), {"cmake", "fish", "gone"})

    def test_each_list_brings_its_repos(self):
        self.cfg["apps"] = "light"   # no [[repo]] there: only system.toml's (2026-12-24, user)
        out = self.root / "plan"
        plan = lambda **kw: S.write_plan(self.repo, self.cfg, out, **kw) or (out / "projects.list").read_text().split()
        self.assertEqual(plan(), ["sysup", "git@x:dots.git"])
        self.assertEqual((out / "project-builds.list").read_text(), "")
        self.assertEqual(plan(repos_selected=["sysup", "app"]), ["sysup", "git@x:dots.git"])  # left the lists: ignored
        self.cfg["apps"] = "full"
        self.assertEqual(plan(repos_selected=["sysup"], repos_seen=["sysup", "app"]), ["sysup", "git@x:dots.git"])
        self.assertEqual(plan(repos_selected=["sysup"], repos_seen=["sysup"])[2:], ["app", "git@x:app.git"])  # new one

    def test_repo_lists_have_no_duplicates_and_no_projects_file(self):
        repo = S.load_repo(ROOT)
        self.assertFalse((ROOT / "projects.toml").exists())
        for apps in repo.apps:
            names = [p["name"] for l in (repo.packages, repo.apps[apps]) for p in l.get("repo", [])]
            self.assertEqual(len(names), len(set(names)), apps)
            self.assertIn("sysup", names)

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
        for pkg in ("cave",):
            (self.repo.root / "dotsets/mine" / pkg).mkdir()
        for feats, want in (([], False), (["ollama-model"], True)):
            cfg = {**copy.deepcopy(self.cfg), "dotset": "mine", "features": feats}
            with tempfile.TemporaryDirectory() as out:
                S.write_plan(self.repo, cfg, Path(out))
                stow = (Path(out) / "stow.list").read_text().split()
            self.assertEqual("cave" in stow, want)
            self.assertIn("alacritty", stow)

    def test_app_settings_only_deploy_where_the_app_is_listed(self):
        (self.repo.root / "dotsets/mine/vesktop").mkdir()
        for add, want in (([], False), (["vesktop-bin"], True)):
            cfg = copy.deepcopy({**self.cfg, "dotset": "mine"})
            cfg["paru"]["add"] = add
            with tempfile.TemporaryDirectory() as out:
                S.write_plan(self.repo, cfg, Path(out))
                stow = (Path(out) / "stow.list").read_text().split()
            self.assertEqual("vesktop" in stow, want)
            self.assertIn("alacritty", stow)

    def test_app_settings_count_every_install_route(self):
        (self.repo.root / "dotsets/mine/caveman").mkdir()
        for plugins, want in (([], False), (["Someone/caveman caveman"], True)):
            self.repo.packages["claude"] = {"plugins": plugins}
            with tempfile.TemporaryDirectory() as out:
                S.write_plan(self.repo, {**self.cfg, "dotset": "mine"}, Path(out))
                self.assertEqual("caveman" in (Path(out) / "stow.list").read_text().split(), want)

    def test_systemd_user_is_stowed_even_when_not_selected(self):
        (self.repo.root / "dotsets/mine/systemd-user").mkdir()
        with tempfile.TemporaryDirectory() as out:
            S.write_plan(self.repo, {**self.cfg, "dotset": "mine"}, Path(out), stow_selected=["fish"])
            self.assertEqual((Path(out) / "stow.list").read_text().split(), ["fish", "systemd-user"])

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

    def test_dumps_deep_nesting_is_an_inline_table(self):
        d = {"t": {"u": {"v": 1, "w": ["a"]}}}
        self.assertEqual(tomllib.loads(S.dumps(d)), d)



class CommandTests(Tmp):
    def local(self):
        return tomllib.loads(self.cfg_path.read_text())

    def test_add_targets(self):
        for where, src, name in (("local", "paru", "x"), ("remove", "paru", "y"), ("ignore", "flatpak", "x")):
            r = self.cli("add", where, src, name)
            self.assertEqual(r.returncode, 0, r.stderr)
        d = self.local()
        self.assertEqual(d["paru"]["add"], ["x"])
        self.assertEqual(d["paru"]["remove"], ["y"])
        self.assertEqual(d["ignored"]["flatpak"], ["x"])

    def test_add_edits_the_chosen_repo_files(self):
        self.assertEqual(self.cli("add", "shared", "paru", "newpkg").returncode, 0)
        self.assertIn("newpkg", tomllib.loads((self.dots / "system.toml").read_text())["paru"]["install"])
        read = lambda f: tomllib.loads((self.dots / f).read_text()).get("flatpak", {}).get("install")
        self.assertEqual(self.cli("add", "machine", "flatpak", "com.x.Y", "surface").returncode, 0)
        self.assertEqual(read("profiles/surface.toml"), ["com.x.Y"])
        self.assertEqual(self.cli("add", "apps", "flatpak", "com.x.One", "light").returncode, 0)
        self.assertEqual((read("apps/light.toml"), read("apps/full.toml")), (["com.x.One"], None))
        self.assertEqual(self.cli("add", "all-apps", "flatpak", "com.x.All").returncode, 0)
        self.assertEqual((read("apps/light.toml"), read("apps/full.toml")), (["com.x.One", "com.x.All"], ["com.x.All"]))

    def test_add_puts_new_names_under_their_own_heading(self):
        f = self.dots / "system.toml"
        f.write_text('[paru]\ninstall = [\n    # Games\n    "g",\n]\n')
        for n in ("one", "two"):
            self.assertEqual(self.cli("add", "shared", "paru", n).returncode, 0)
        self.assertEqual(f.read_text(), f'[paru]\ninstall = [\n    # Games\n    "g",\n    {S.NEW_HEADING}\n    "one",\n    "two",\n]\n')
        self.assertEqual(S.usage_types(f), {"g": "Games", "one": "Newly added", "two": "Newly added"})

    def test_add_warns_when_this_pc_removes_it(self):
        self.cli("choose", "desktop")
        self.cli("add", "remove", "paru", "x")
        r = self.cli("add", "shared", "paru", "x")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("sysup --pkg local x", r.stderr)
        self.assertEqual(self.cli("add", "shared", "paru", "y").stderr, "")

    def test_add_refuses_repo_lists_on_a_pc_that_follows_the_repo(self):
        self.cli("choose", "desktop")
        self.cfg_path.write_text(self.cfg_path.read_text().replace("features = []", 'features = ["follow-repo"]'))
        before = (self.dots / "system.toml").read_text()
        r = self.cli("add", "shared", "paru", "x")
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("follows the repo", r.stderr)
        self.assertEqual((self.dots / "system.toml").read_text(), before)
        self.assertEqual(self.cli("add", "local", "paru", "x").returncode, 0)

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
        # 2026-12-23, user: this PC as a table first, then its backups, then the one-time actions.
        order = [out.index(w) for w in ("this PC:\n  machine   desktop", "  features  extra steps", "dotset backups", "one-time actions")]
        self.assertEqual(order, sorted(order), out)
        rows = self.cli("report-rows").stdout.splitlines()
        self.assertIn("L\tsources\t\trefresh package sources", rows)
        self.assertIn("O\tfish\tskipped\tterminal shell fish, with the tide prompt", rows)
        self.assertNotIn("one-time actions", self.cli("status", "--no-once").stdout)

    def test_action_labels_start_lowercase(self):
        # 2026-12-23, user: no capitals in the actions (names like GitHub keep theirs).
        rows = [l.split("\t") for l in self.cli("report-rows").stdout.splitlines()]
        names = ("CPU", "Claude", "Ollama", "Windows")
        self.assertEqual([r[3] for r in rows if r[0] == "L" and not r[3][0].islower() and not r[3].startswith(names)], [])

    def test_report_rows_say_what_each_step_is_about(self):
        # 2026-12-28, user: firmware, packages and others had no text at all.
        rows = {l.split("\t")[1]: l.split("\t")[3] for l in self.cli("report-rows").stdout.splitlines()}
        for step in ("firmware", "pacman-database", "unowned-files", "full-upgrade", "packages", "cache-cleanup"):
            self.assertTrue(rows.get(step), step)
        self.assertEqual(rows["keyboard"], "layout us intl")
        self.assertIn("~/.claude/settings.json", rows["claude"])
        self.assertRegex(rows["ollama"], r"^Ollama( [\d.]+)?, local AI models: ")

    def test_actions_table_groups_ids_with_labels(self):
        out = S.actions_table(["fish", "sources", "install", "mystery"])
        self.assertEqual(out[:3], ["  packages:", "    sources  refresh package sources",
                                   "    install  upgrade and install packages"])
        self.assertIn("  apps:", out)
        self.assertEqual(out[-1], "    mystery")

    def test_setup_rows_carry_label_state_and_hide_gated(self):
        self.cli("choose", "desktop")
        self.cli("once-done", "services")
        r = self.cli("setup", "sources", "services", "fish", "surface-secureboot", "ollama")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [line.split("\t") for line in r.stdout.splitlines()]
        self.assertTrue(all(len(row) == 5 for row in rows))
        # By category (System before Apps), open ones first inside each.
        self.assertEqual([row[0] for row in rows], ["services", "fish"])
        self.assertEqual(rows[1][1:4], ["Apps", "configure fish and tide", "never run"])
        self.assertEqual((rows[0][1], rows[0][3]), ("System", f"done {datetime.date.today()}"))
        r = self.cli("setup", "sources", "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("nope", r.stderr)

    def test_menu_without_ids_lists_every_setup_step(self):
        self.cli("choose", "desktop")
        rows = lambda: [l.split("\t") for l in self.cli("setup").stdout.splitlines()]
        ids = [r[0] for r in rows()]
        self.assertNotIn("surface-secureboot", ids)                       # not for this PC
        self.assertNotIn("fingerprint", ids)                              # Profile screen
        self.assertNotIn("sources", ids)                                  # main menu
        self.cli("once-done", *ids)
        self.assertEqual([r[0] for r in rows()], ids)                     # done ones can run again
        self.assertNotIn("never run", [r[3] for r in rows()])
        # Every one-time step has a category.
        self.assertEqual({S.ACTIONS[i][0] for i in S.ONCE}, set(S.SETUP_CATEGORIES))

    def test_every_menu_order_id_has_a_menu_entry(self):
        script = (ROOT / "scripts/.local/bin/sysup").read_text()
        ids = next(l for l in script.splitlines() if l.startswith("MENU_ORDER=("))[12:-1].split()
        self.assertEqual(sorted(ids), sorted(S.ACTIONS))
        self.assertTrue(set(S.ONCE) <= set(ids))
        self.assertTrue({g for g, _, _ in S.ACTIONS.values()} <= set(S.GROUPS))
        # Every step is a one-time one (a setup row lists it) or part of a row of the main menu.
        main_menu = {"sources", "install", "audit", "orphan-removal", "prune-unlisted", "pacnew-merge", "rebuild",  # check, update
                     "lostfiles", "lynis", "app-sources", "cleanup", "launchers", "dotfiles-save", "dotfiles-upload", "export", "stow-symlinks", "dms-import", "repos",
                     "fingerprint-delete", "fingerprint-reset"}  # Profile
        self.assertEqual(set(ids) - set(S.ONCE), main_menu)

    def test_move_app_renames_it_in_every_list(self):
        old = S.DOTS
        self.addCleanup(setattr, S, "DOTS", old)
        S.DOTS = self.root / "lists"
        for d in ("apps", "profiles", "desktops"):
            (S.DOTS / d).mkdir(parents=True)
        (S.DOTS / "system.toml").write_text('[paru]\ninstall = ["vim"]\n')
        a = S.DOTS / "apps/a.toml"
        a.write_text('[paru]\ninstall = [\n    "x-bin",  # why\n    "chat",\n]\n\n[flatpak]\ninstall = [\n    "com.b.C",\n]\n\n'
                     '[autostart]\napps = ["chat", "x-bin"]\n\n[evaluator]\nkeep = ["vlc", "x-bin", "chat"]\n')
        local = S.load_local
        self.addCleanup(setattr, S, "load_local", local)
        cfg = S._merge_defaults({"ignored": {"paru": ["chat"]}, "evaluator": {"ignore": ["x-bin"]}, "declined": {"flatpak": ["org.z.Chat"]}})
        saved = []
        self.addCleanup(setattr, S, "save_local", S.save_local)
        S.load_local, S.save_local = lambda: cfg, saved.append
        self.assertEqual(S.move_app("paru", "x-bin", "paru", "x"), ["apps/a.toml"])
        self.assertIn('    "x",  # why\n', a.read_text())
        self.assertEqual(S.move_app("paru", "chat", "flatpak", "org.z.Chat"), ["apps/a.toml"])
        d = S.tomllib.loads(a.read_text())
        self.assertEqual((d["paru"]["install"], d["flatpak"]["install"]), (["x"], ["com.b.C", "org.z.Chat"]))
        self.assertEqual((d["autostart"]["apps"], d["evaluator"]["keep"]), (["flatpak run org.z.Chat", "x-bin"], ["vlc", "x", "org.z.Chat"]))
        # This PC's keep marks follow the app; an older "no" to the new one is dropped (2026-12-24).
        self.assertEqual((cfg["evaluator"]["ignore"], cfg["ignored"], cfg["declined"]["flatpak"], len(saved)),
                         (["x"], {"paru": [], "flatpak": ["org.z.Chat"]}, [], 2))
        self.assertEqual(S.move_app("paru", "x-bin", "paru", "x"), [])   # the lists already say so
        self.assertEqual(len(saved), 2)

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
        self.assertEqual((new["profile"], new["once"]["services"], new["desktops"]), ("surface", "2026-01-01", ["niri", "kde"]))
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


class RepoMenuTests(Tmp):
    def setUp(self):
        super().setUp()
        for f, old, url in (("system.toml", "git@x:dots.git", "git@github.com:Me/dots.git"),
                            ("apps/full.toml", "git@x:app.git", "https://github.com/Other/app.git")):
            (self.dots / f).write_text((self.dots / f).read_text().replace(old, url))
        self.repo = S.load_repo(self.dots)
        self.home = self.root / "Projects"
        (self.home / "old/.git").mkdir(parents=True)
        self.listing = [("Me/dots", "my dots"), ("Me/new", "fresh"), ("Me/old", "")]
        self.cfg_path.parent.mkdir(parents=True, exist_ok=True)
        self.cfg_path.write_text('apps = "full"\n')

    def rows(self, sel=None, listing=None):
        cfg = S.load_local(self.cfg_path)
        cfg["github"] = "Me"
        if sel is not None:
            cfg["select"]["repos"] = sel
        out = S.repo_rows(self.repo, cfg, self.listing if listing is None else listing, home=self.home)
        return [r.split("\t") for r in out]

    def test_only_uncloned_repos_of_the_lists_start_ticked(self):   # 2026-12-24, user
        rows = self.rows()
        self.assertEqual([(r[0], r[2]) for r in rows],
                         [("sysup", "x"), ("app", "x"), ("Me/new", " "), ("Me/old", "k")])  # Me/dots deduped; k: unticked, kept
        self.assertEqual(rows[2][1], "github: Me")
        self.assertEqual(rows[2][3:], ["", "new", "fresh"])   # status, name, description (2026-12-24, user)
        self.assertEqual(rows[3][3:], ["cloned", "old", ""])
        self.assertEqual(rows[0][5], "my dots")   # listed repos too

    def test_restart_tables_become_the_restart_list(self):
        self.repo.packages["restart"] = {"user": {"a.service": ["p1"]}}
        self.repo.apps["full"]["restart"] = {"user": {"a.service": ["p2", "p1"]}, "system": {"b": ["p3"]}}
        out = self.root / "plan"
        S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)
        self.assertEqual((out / "restart.list").read_text().splitlines(), ["user\ta.service\tp1 p2", "system\tb\tp3"])

    def test_tool_tables_become_plan_lists(self):
        self.repo.packages["claude"] = {"plugins": ["- a@b"]}
        self.repo.apps["full"]["claude"] = {"plugins": ["o/r c"]}
        self.repo.apps["full"]["codex"] = {"skills": ["o/r path/x"]}
        self.repo.profiles["desktop"]["ollama"] = {"models": ["m1"]}
        self.repo.profiles["desktop"]["docker"] = {"compose": ["rag"]}
        out = self.root / "plan"
        S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)
        read = lambda f: (out / f).read_text().splitlines()
        self.assertEqual(read("claude-plugins.list"), ["- a@b", "o/r c"])
        self.assertEqual(read("codex-skills.list"), ["o/r path/x"])
        self.assertEqual(read("ollama-models.list"), ["m1"])
        self.assertEqual(read("compose.list"), ["rag"])

    def test_ini_and_mime_entries_become_lists(self):
        self.repo.apps["full"]["ini"] = [{"file": "~/a.conf", "section": "S", "key": "k", "value": "v"}]
        self.repo.apps["full"]["mime"] = {"x.desktop": ["video/*", "a/b"]}
        out = self.root / "plan"
        S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)
        self.assertEqual((out / "ini.list").read_text(), "~/a.conf\tS\tk\tv\t-\n")
        self.assertEqual((out / "mime.list").read_text().splitlines(), ["x.desktop\tvideo/*", "x.desktop\ta/b"])
        self.repo.apps["full"]["ini"] = [{"file": "~/a.conf"}]
        with self.assertRaises(S.ConfigError):
            S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)

    def test_mcp_tables_become_the_mcp_list(self):
        self.repo.apps["full"]["mcp"] = {"one": {"command": "one-mcp", "env": ["K=v"], "codex": True, "codex_timeout_ms": 5}}
        self.repo.profiles["desktop"]["mcp"] = {"two": {"command": "two-mcp"}}
        out = self.root / "plan"
        S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)
        self.assertEqual((out / "mcp.list").read_text().splitlines(), ["two\ttwo-mcp\t0\t-", "one\tone-mcp\t1\t5\tK=v"])
        self.repo.apps["full"]["mcp"] = {"bad": {"env": []}}
        with self.assertRaises(S.ConfigError):
            S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"}, out)

    def test_repos_command_marks_from_the_resolved_layers(self):
        # The app set may come from the machine, not the local file: the menu marked only sysup (2026-12-15).
        (self.dots / "apps/light.toml").write_text((self.dots / "apps/full.toml").read_text())
        self.cfg_path.write_text('profile = "surface"\n')   # app set unset: the machine suggests light
        (self.root / "Projects/sysup/.git").mkdir(parents=True)   # its own HOME: CI has no ~/Projects/sysup (2026-12-26)
        r = self.cli("repos", PATH="", HOME=str(self.root))   # no gh: the account row only says why
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [l.split("\t") for l in r.stdout.splitlines()]
        self.assertEqual([(x[0], x[2]) for x in rows if x[1] == "this PC's lists"], [("sysup", "k"), ("app", "x")])   # sysup is cloned

    def test_a_save_keeps_only_cloned_repos_chosen_before(self):
        (self.home / "app/.git").mkdir(parents=True)
        (self.home / "sysup").mkdir()   # a plain folder is not a clone
        self.assertEqual([r[2] for r in self.rows(sel=["app", "Me/new"])], ["x", "k", " ", " "])
        self.assertEqual([r[2] for r in self.rows(sel=["Me/old"])], ["x", " ", " ", "k"])

    def test_listed_repos_added_after_save_are_cloned(self):
        cfg = S.load_local(self.cfg_path)
        cfg["github"] = "Me"
        cfg["select"].update(repos=["sysup"], repos_seen=["sysup", "Me/old"])  # app + Me/new are new
        rows = S.repo_rows(self.repo, cfg, self.listing, home=self.home)
        self.assertEqual([(r.split("\t")[0], r.split("\t")[2]) for r in rows],
                         [("sysup", "x"), ("app", "x"), ("Me/new", " "), ("Me/old", " ")])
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
        self.assertIn("gh down", rows[-1][4])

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


class LeftoverTests(unittest.TestCase):
    def test_only_removed_and_absent_apps(self):
        with tempfile.TemporaryDirectory() as t:
            home = Path(t)
            for d in (".config/Proton Mail", ".config/fish", ".config/tool", ".config/unknown", ".config/moved",
                      ".thunderbird", ".var/app/org.gone.App", ".var/app/org.here.App", ".local/bin"):
                (home / d).mkdir(parents=True)
            (home / ".local/bin/tool").touch()
            (home / ".cache").mkdir()
            (home / ".cache/thunderbird").symlink_to(home / ".config")
            log = home / "pacman.log"
            log.write_text("".join(f"[2026-12-0{i}T10:00:00+0100] [ALPM] removed {n} (1-1)\n" for i, n in
                                   enumerate(("proton-mail-bin", "fish", "tool", "thunderbird", "moved"), 1)))
            have = {"pacman": ["fish", "moved-git"], "flatpak": ["org.here.App"]}
            with patch.object(S, "_run", lambda *c: have[c[0]]), patch.object(S.shutil, "which", return_value="x"):
                rows = [r.split("\t") for r in S.leftovers(home, log)]
            self.assertEqual([(str(Path(p).relative_to(home)), why) for p, _, why in rows], [
                (".config/Proton Mail", "proton-mail-bin, removed 2026-12-01"),
                (".thunderbird", "thunderbird, removed 2026-12-04"),
                (".var/app/org.gone.App", "Flatpak, not installed")])

    def test_failing_package_list_offers_nothing(self):
        with patch.object(S, "_run", side_effect=subprocess.CalledProcessError(1, "flatpak")):
            with self.assertRaises(subprocess.SubprocessError):
                S.leftovers(Path("/nonexistent"))
