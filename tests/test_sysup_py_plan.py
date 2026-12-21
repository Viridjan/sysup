"""sysup.py: plan producers for etc/mask/disable/groups/pacnew/flatpak overrides, config fixes, secrets."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_sysup_py import ROOT, S, Tmp  # noqa: E402


class PlanProducerTests(Tmp):
    def plan(self, **local):
        out = self.root / "plan"
        S.write_plan(self.repo, S.load_local(self.cfg_path) | {"profile": "desktop", "apps": "full"} | local, out)
        return out

    def setUp(self):
        super().setUp()
        self.repo = S.load_repo(self.dots)

    def test_ini_empty_fields_are_dashes_and_values_stringified(self):
        self.repo.apps["full"]["ini"] = [{"file": "f", "key": "k", "value": True}, {"file": "f", "key": "n", "value": 3}]
        self.assertEqual((self.plan() / "ini.list").read_text().splitlines(), ["f\t-\tk\ttrue\t-", "f\t-\tn\t3\t-"])

    def test_simple_lists(self):
        self.repo.packages["systemd"].update(mask=["a.service"], disable=["b.service"])
        self.repo.apps["full"]["audit"] = {"ignore_units": ["u.service"]}
        self.repo.profiles["desktop"]["groups"] = {"add": ["docker"]}
        self.repo.apps["full"]["launcher"] = {"hide_in_niri": ["org.kde.discover"]}
        self.repo.packages["pacnew"] = {"keep": ["/etc/x"], "discard": ["/etc/y"]}
        self.repo.apps["full"]["flatpak_override"] = [{"app": "a.b", "args": ["--nofilesystem=home", "--env=X=1"]}]
        out = self.plan()
        rd = lambda f: (out / f).read_text().splitlines()
        self.assertEqual(rd("systemd-mask.list"), ["a.service"])
        self.assertEqual(rd("systemd-disable.list"), ["b.service"])
        self.assertEqual(rd("audit-ignore-units.list"), ["u.service"])
        self.assertEqual(rd("groups.list"), ["docker"])
        self.assertEqual(rd("launcher-hide.list"), ["org.kde.discover"])
        self.assertEqual(rd("pacnew.list"), ["keep\t/etc/x", "discard\t/etc/y"])
        self.assertEqual(rd("flatpak-override.list"), ["a.b\t--nofilesystem=home\t--env=X=1"])

    def test_missing_tables_write_empty_files(self):
        out = self.plan()
        for f in ("etc.list", "systemd-mask.list", "systemd-disable.list", "audit-ignore-units.list",
                  "flatpak-override.list", "groups.list", "pacnew.list", "launcher-hide.list"):
            self.assertEqual((out / f).read_text(), "", f)

    def test_flatpak_override_feature_and_later_layer(self):
        self.repo.packages["flatpak_override"] = [{"app": "a", "args": ["--x"]}, {"app": "b", "args": ["--y"], "feature": "nope"}]
        self.repo.profiles["desktop"]["flatpak_override"] = [{"app": "a", "args": ["--z"]}]
        self.assertEqual((self.plan() / "flatpak-override.list").read_text().splitlines(), ["a\t--z"])
        self.repo.profiles["desktop"]["flatpak_override"] = [{"args": []}]
        with self.assertRaises(S.ConfigError):
            self.plan()

    def test_etc_content_files_feature_filter_and_later_wins(self):
        self.repo.packages["etc"] = [
            {"path": "/etc/a.conf", "content": "one\n"},
            {"path": "/etc/b.conf", "content": "gated\n", "feature": "no-such"},
            {"path": "/etc/c.conf", "content": "gpu\n", "feature": "amd-gpu-tuning", "mode": "0600",
             "after": "systemctl daemon-reload"}]
        self.repo.profiles["desktop"]["etc"] = [{"path": "/etc/a.conf", "content": "two\n"}]
        out = self.plan()
        rows = [r.split("\t") for r in (out / "etc.list").read_text().splitlines()]
        self.assertEqual([r[0] for r in rows], ["/etc/a.conf", "/etc/c.conf"])
        self.assertEqual([r[1] for r in rows], ["0644", "0600"])
        self.assertEqual([r[3] for r in rows], ["-", "systemctl daemon-reload"])
        self.assertEqual([Path(r[2]).read_text() for r in rows], ["two\n", "gpu\n"])
        self.assertTrue(rows[0][2].startswith(str(out / "etc")))

    def test_etc_validation_names_the_layer_file(self):
        for bad in ({"path": "/usr/x", "content": ""}, {"path": "etc/x", "content": ""},
                    {"path": "/etc/../usr/x", "content": ""}, {"path": "/etc/x", "content": "", "mode": "9999"},
                    {"path": "/etc/x", "content": "", "mode": "rw"}, {"path": "/etc/x"},
                    {"path": "/etc/x", "content": "", "after": "a\nb"}):
            self.repo.profiles["desktop"]["etc"] = [bad]
            with self.assertRaises(S.ConfigError, msg=bad) as cm:
                self.plan()
            self.assertIn("profiles/desktop.toml", str(cm.exception))


class ConfigFixTests(Tmp):
    def test_local_after_remove_undoes_it(self):
        S.save_local(S.load_local(self.cfg_path) | {"paru": {"add": [], "remove": ["x"]}, "declined": {"paru": ["x"], "flatpak": []}}, self.cfg_path)
        self.assertEqual(self.cli("add", "local", "paru", "x").returncode, 0)
        cfg = S.load_local(self.cfg_path)
        self.assertEqual((cfg["paru"]["add"], cfg["paru"]["remove"], cfg["declined"]["paru"]), (["x"], [], []))
        self.cli("add", "remove", "paru", "x")
        cfg = S.load_local(self.cfg_path)
        self.assertEqual((cfg["paru"]["add"], cfg["paru"]["remove"]), ([], ["x"]))

    def test_nested_tables_round_trip(self):
        cfg = S.load_local(self.cfg_path)
        cfg["select"] = {"a": {"b": ["c"], "d": 1}}
        S.save_local(cfg, self.cfg_path)
        self.assertEqual(S.load_local(self.cfg_path)["select"], {"a": {"b": ["c"], "d": 1}})

    def test_add_to_list_single_line_and_missing_key(self):
        f = self.root / "l.toml"
        f.write_text('[paru]\ninstall = ["a"]\n[systemd]\nenable = ["z"]\n')
        S.add_to_list(f, "paru", "b")
        self.assertEqual(S.tomllib.loads(f.read_text())["paru"]["install"], ["b", "a"])
        S.add_to_list(f, "systemd", "n")   # no install key: multi-line array
        self.assertIn('install = [\n    "n",\n]', f.read_text())
        self.assertEqual(S.tomllib.loads(f.read_text())["systemd"]["install"], ["n"])

    def test_usage_types_single_line_arrays(self):
        f = self.root / "u.toml"
        f.write_text('[paru]\ninstall = ["a", "b"]\n[x]\nother = ["no"]\n[flatpak]\ninstall = [\n    # Games\n    "g",\n]\n')
        self.assertEqual(S.usage_types(f), {"a": "Other", "b": "Other", "g": "Games"})


class SecretsTests(unittest.TestCase):
    def redact(self, text):
        lib = ROOT / "scripts/.local/lib/sysup/secrets.sh"
        r = subprocess.run(["bash", "-c", f'. "{lib}"; sed -E "s#${{SECRET_RE}}#[redacted]#g"'],
                           input=text, capture_output=True, text=True)
        return r.stdout.rstrip("\n")

    def test_plain_words_survive_and_tokens_go(self):
        word = "disk-image-builder-integration-test-suite-for-arch"
        self.assertEqual(self.redact(word), word)
        for tok in ("npm_" + "a" * 36, "glpat-" + "a" * 20, "sk_live_" + "a" * 24, "sk_test_" + "A" * 24,
                    "GOCSPX-" + "a" * 24):
            self.assertEqual(self.redact(f"key {tok} end"), "key [redacted] end", tok)
        for tok in ("sk-" + "a" * 40, "sk-ant-" + "a" * 40):   # the boundary character is consumed too
            self.assertEqual(self.redact(f"key {tok} end"), "key[redacted] end", tok)


if __name__ == "__main__":
    unittest.main()
