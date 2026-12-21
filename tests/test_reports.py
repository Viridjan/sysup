import os
from pathlib import Path
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/.local/bin/sysup-reports"


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)

    def save(self, setup=""):
        body = SCRIPT.read_text().split("\nwhile :; do")[0]
        body += """
notify-send() { printf '%s\\n' "$@" > "$dir/args"; }
""" + setup + """
save <<'EOF'
{"id":"abc","time":1,"event":"message","title":"<x>&","message":"-n"}
EOF
wait
"""
        subprocess.run(["bash", "-c", body], check=True, capture_output=True, timeout=5,
                       env=dict(os.environ, SYSUP_REPORT_URL="mock", SYSUP_REPORTS_DIR=str(self.directory)))

    def test_literal_message_and_escaped_notification(self):
        self.save()
        self.assertEqual((self.directory / "args").read_text().splitlines()[-3:], ["--", "&lt;x&gt;&amp;", "-n"])
        self.assertEqual(next(self.directory.glob("*.txt")).read_text(), "<x>&\n-n\n\n")
        self.assertEqual((self.directory / ".last").read_text(), "abc\n")

    def test_failed_write_preserves_cursor(self):
        self.save('mkdir "$dir/$(date -d @1 +%F-%H%M%S)-abc.txt"')
        self.assertFalse((self.directory / ".last").exists())
