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
        with patch.dict(self.index, indexed_docs=Mock(return_value={})):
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
