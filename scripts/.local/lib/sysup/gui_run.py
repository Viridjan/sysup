"""Runs sysup in a pseudo-terminal for the window (sysup-gui) and turns its output into events. No GTK in here."""
import codecs
import fcntl
import os
import pty
import re
import secrets
import signal
import struct
import subprocess
import tempfile
import termios
import time
from pathlib import Path

_ESCAPES = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[78=>]")

_ROW_MOVE = re.compile(r"\x1b\[\d*[EF]")          # pacman's parallel downloads: another row, without a line break
_BAR = re.compile(r"\] +\d{1,2}%$")              # a download bar that is not full yet


def parse_question(text: str) -> tuple:
    """A sysup question -> (sentence, [(answer, button label)], answer when the dialog is closed)."""
    if m := re.search(r"\s*\[y/n\]\s*$", text, re.I):
        return text[:m.start()], [("n", "No"), ("y", "Yes")], "n"
    if m := re.search(r"\[\w\]", text):
        options = []
        for part in text[m.start():].split(" / "):
            if key := re.search(r"\[(\w)\]", part):
                label = part.replace(key[0], key[1], 1).strip()
                options.append((key[1].lower(), label[:1].upper() + label[1:]))
        return text[:m.start()].strip(), options, ""
    return text, [("", "OK")], ""


def menu_rows(text: str) -> list:
    """`sysup --menu-rows` -> [(ID, label, description, is an option, ticked at the start)]."""
    rows = []
    for line in text.splitlines():
        key, label, about, ticked = (line.split("\t") + ["", "", ""])[:4]
        name = re.sub(r"^\s*\[ \] | >$|^▶ ", "", label)
        rows.append((key, name, about.replace(" | ", "\n"), label.startswith(" "), ticked == "x"))
    return rows


def pick_rows(path) -> tuple:
    """The file of a "pick" event -> (button label, [(group, ID, label, starts marked)])."""
    button, group, rows = "OK", "", []
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        key, label, _, mark = (_ESCAPES.sub("", line).split("\t") + ["", "", ""])[:4]
        label = " ".join(label.split())
        if key == "RUN":
            button = label.removeprefix("▶ ")
        elif not key:
            group = label.strip("─ ")
        else:
            rows.append((group, key, label, mark == "x"))
    return button, rows


def read_results(path) -> tuple:
    """SYSUP_GUI_RESULT -> (failed steps, warnings), or None when the run ended before its report."""
    failed, warnings = [], []
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    if not lines:
        return None
    for line in lines:
        kind, _, rest = line.partition("\t")
        if kind == "R":
            name, state, note = (rest.split("\t") + ["", ""])[:3]
            if state == "fail":
                name = name.rpartition(":")[2]
                failed.append(f"{name}: {note}" if note else name)
        elif kind == "W":
            title, *items = rest.strip("\x1f").split("\x1f")
            warnings.append(title + (": " + ", ".join(items) if items else ""))
    return failed, warnings


class Run:
    """One sysup run. read() returns events: ("line", text), ("status", text), ("ask", text),
    ("text", "prompt<TAB>default"), ("pick", file with the rows), ("password", retry),
    ("withdraw", None) when a password prompt is no longer waiting."""

    def __init__(self, argv):
        self._script = os.fsencode(argv[0])
        token = secrets.token_hex(8)   # programs sysup runs cannot fake a question by printing one
        self._mark = re.compile(rf"@@{token} (ask|password|text|pick) ?(.*?)@@\r?\n?")
        self._decode = codecs.getincrementaldecoder("utf-8")("replace").decode
        self._buf, self.error = "", ""
        self.context = []            # output since the last heading: what a question is about
        self._password_at = None     # a password prompt waits since then
        self._retry = False
        fd, self.result_path = tempfile.mkstemp(prefix="sysup-gui-")
        os.close(fd)
        self.fd, slave = pty.openpty()
        attrs = termios.tcgetattr(slave)
        attrs[3] &= ~termios.ECHO    # answers never show up in the output
        termios.tcsetattr(slave, termios.TCSANOW, attrs)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 100, 0, 0))
        env = {**os.environ, "TERM": "xterm-256color", "NO_COLOR": "1", "SYSUP_GUI": token,
               "SYSUP_GUI_RESULT": self.result_path, "SUDO_PROMPT": f"@@{token} password@@"}
        # env: a launcher can start the window with SIGINT ignored, and then Stop would do nothing.
        try:
            self.proc = subprocess.Popen(
                ["setsid", "--ctty", "--wait", "env", "--default-signal=INT", *argv], stdin=slave, stdout=slave, stderr=slave, env=env, close_fds=True)
        finally:
            os.close(slave)
        os.set_blocking(self.fd, False)

    def read(self) -> list:
        events = []
        try:
            data = os.read(self.fd, 65536)
        except OSError:              # nothing there now, or the terminal is closed
            return events
        self._buf += self._decode(data)
        while m := self._mark.search(self._buf):
            before, self._buf = self._buf[:m.start()], self._buf[m.end():]
            self._lines(before + ("\n" if before and not before.endswith("\n") else ""), events)
            if m[1] != "password":
                events.append((m[1], m[2]))
            else:
                self._password_at = time.monotonic()
                events.append(("password", self._retry))
        head, nl, tail = self._buf.rpartition("\n")
        self._buf = tail.rpartition("\r")[2] if len(tail) > 65536 else tail
        self._lines(head + nl, events)
        return events

    def _lines(self, text, events):
        for line in _ROW_MOVE.sub("\n", text).split("\n")[:-1]:
            line = _ESCAPES.sub("", line.rstrip("\r").rpartition("\r")[2]).rstrip()
            if not line or _BAR.search(line):
                continue
            self._retry = False
            # sudo gave up waiting: a password typed now would go to whatever reads next. Lines just after the
            # prompt are older output that arrives late.
            if self._password_at and time.monotonic() - self._password_at > 2:
                self._password_at = None
                events.append(("withdraw", None))
            events.append(("line", line))
            if line.startswith("==> ERROR:"):
                self.error = line[10:].strip()
            heading = line.startswith("▶") or (line.startswith("==> ") and not line.startswith(("==> WARNING", "==> ERROR")))
            if heading:
                self.context.clear()
                if line.startswith("==> "):
                    events.append(("status", line[4:]))
            else:
                self.context.append(line)
                del self.context[:-60]
                if re.search("finger|enroll", line, re.I):   # sudo with a fingerprint reader, or saving a fingerprint
                    events.append(("status", line))

    def answer(self, text: str):
        self.context.clear()
        self._send(text.replace("\n", " ") + "\n")

    def password(self, text: str) -> bool:
        """Hands the password to sudo's waiting prompt; False (nothing sent) when none waits any more."""
        if not self._password_at:
            return False
        self._password_at, self._retry = None, True
        self._send(text + "\n")
        return True

    def stop(self):
        self._password_at = None
        self._send("\x03")           # Ctrl-C for the command that runs now
        for pid in self._sysups():   # and for sysup, which exits after it and cleans up
            try:
                os.kill(pid, signal.SIGINT)
            except ProcessLookupError:
                pass

    def _sysups(self) -> list:
        """The run, and the sysup it started itself (--menu-run). Not their subshells, which have the same command line:
        one that dies would leave paru running alone."""
        def words(pid):
            return Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        pids = [self.proc.pid]
        try:
            own = words(self.proc.pid)
            for pid in Path(f"/proc/{self.proc.pid}/task/{self.proc.pid}/children").read_text().split():
                if words(pid) != own and self._script in words(pid):
                    pids.append(int(pid))
        except OSError:              # it ended meanwhile
            pass
        return pids

    def _send(self, text):
        try:
            os.write(self.fd, text.encode())
        except OSError:
            pass                     # the run just ended

    def close(self) -> tuple:
        """After the process ended: (exit code, read_results())."""
        results = read_results(self.result_path)
        os.unlink(self.result_path)
        os.close(self.fd)
        return self.proc.returncode, results
