import runpy
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

INDEX = Path(__file__).resolve().parents[1] / "scripts/.local/bin/lightrag-index"


class IndexTests(unittest.TestCase):
    def setUp(self):
        self.index = runpy.run_path(str(INDEX))["main"].__globals__

    def test_collision_precedes_remote_access(self):
        with patch.dict(self.index, indexed_docs=Mock(return_value={}),
                        call=Mock(return_value={"supported_extensions": [".md"]})), \
                patch("builtins.open"):
            with self.assertRaises(SystemExit):
                self.index["sync"]("server", ".", ["a/b.md", "a_b.md"], True)
            self.index["indexed_docs"].assert_not_called()

    def test_unknown_flag_never_starts_sync(self):
        with patch.object(sys, "argv", ["index", "--dryrun"]), patch.dict(self.index, project_config=Mock()):
            with self.assertRaises(SystemExit):
                self.index["main"]()

    def test_pending_without_all_is_not_done(self):
        api = Mock(side_effect=[{"status_counts": {"pending": 1}}, {}, {"status_counts": {"processed": 1}}])
        with patch.dict(self.index, call=api, busy=lambda _: False), \
                patch("time.sleep"):
            self.assertEqual(self.index["wait_indexed"]("server", 0), 0)
            self.assertEqual(api.call_count, 3)

    def test_unsupported_suffix_gets_a_parsable_one(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            for name, body in (("tool", "#!/usr/bin/env bash\n"), ("x.py", ""), ("lib", "#!/usr/bin/env python3\n"),
                               ("p.toml", "[a]\n")):
                Path(d, name).write_text(body)
            got = [self.index["upload_name"](d, n, {".py", ".sh", ".md"}) for n in ("tool", "x.py", "lib", "p.toml")]
        self.assertEqual(got, ["tool.sh", "x.py", "lib.py", "p.toml.txt"])

    def test_upload_waits_until_the_old_copy_is_deleted(self):
        # 2026-12-18: an edited README was re-uploaded before LightRAG's background delete finished -> HTTP 409.
        old = {"README.md": {"id": "d1", "status": "processed", "created_at": "2000-01-01T00:00:00"}}
        listings = iter([old, old, old, {}])
        events = []
        with patch.dict(self.index, indexed_docs=Mock(side_effect=lambda _: next(listings)),
                        call=Mock(return_value={"supported_extensions": [".md"]}), wait_idle=Mock(),
                        upload=Mock(side_effect=lambda *a: events.append("upload"))), \
                patch("time.sleep", side_effect=lambda _: events.append("sleep")), \
                patch("os.path.getmtime", return_value=2e9):
            self.index["sync"]("server", ".", ["README.md"], False)
        self.assertEqual(events, ["sleep", "sleep", "upload"])
