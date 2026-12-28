#!/usr/bin/env python3
"""Shortens what pacman, paru and makepkg print on the terminal; the log, written before this, keeps every line.

sysup pipes its output through here and marks the parts to shorten with an escape terminals ignore
(ESC ] 7777 ; MODE BEL). Outside them every byte passes unchanged.
  tx     a pacman or paru run: only noise that is known is dropped, any other line stays
  count  a table of sysup: only its heading
  off    back to unchanged
"""
import collections
import os
import re
import select
import signal
import sys
import time

MARK = re.compile(rb"\x1b\]7777;(\w+)\x07")
ANSI = re.compile(rb"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[[0-9;?]*[A-Za-z]|\x1b[()][A-Z0-9]|\x1b[78]")
MOVE = re.compile(rb"(?:\x1b\[[0-9]*[EF])+")   # pacman's jumps between parallel download rows
BAR = re.compile(r"\[[-#oCc .]*\]\s+(\d+)%$")
TABLE = re.compile(r"(Package|Repo|Aur|Pkgbuilds) \(\d+\)\s")
STEP = re.compile(r"\(\s*(\d+)/(\d+)\) (upgrading|installing|reinstalling|downgrading|removing) ")
NOISE = re.compile(r"""
    checking\ dependencies | resolving\ dependencies | looking\ for\ conflicting | loading\ packages\.
  | fetching\ devel\ info | removing\ \S+\.\.\.$ | :: | \(\s*\d+/\d+\)\s | PKGBUILDs\ up\ to\ date
  | ==>\ Cleaning\ up\.\.\. | there\ is\ nothing\ to\ do$
  | Total\ (Installed|Removed)\ Size | Net\ Upgrade\ Size | \d+\ (aur|devel)/\S+\s
  | \S+-(any|x86_64\S*)$ | \S+\ downloading\.\.\.$
  | warning:\ \S+\ is\ up\ to\ date\ --\ (reinstalling|skipping)
""", re.X)
LOUD = re.compile(r"(error|warning):|==> (ERROR|WARNING):")
TAIL = 20   # last lines of a failed build


class Compact:
    def __init__(self, out, width=lambda: 100, clock=time.monotonic, color=True):
        self.out, self.width, self.clock = out, width, clock
        self.green, self.nc = (b"\x1b[1;32m", b"\x1b[0m") if color else (b"", b"")
        self.mode, self.buf, self.status, self.drawn, self.typed = "off", b"", "", "", False
        self.open = b""      # sysup's own row still open when a part starts ("==> Upgrading..."): it stays if nothing else shows
        self.ended = False   # that row was ended here, so the newline sysup ends it with is one too many
        self.reset()

    def reset(self):
        self.phase = ""          # sync, hooks or nothing
        self.headed = False      # count: its heading is out
        self.table = None        # rows of the table being read
        self.heading = b""
        self.build = ""          # package being built
        self.began = {}
        self.built = False       # the next transaction installs what was just built
        self.show_tx, self.steps, self.total = False, 0, 0
        self.tail = collections.deque(maxlen=TAIL)

    # ── output ──
    def clear(self):
        if self.drawn:
            self.out(b"\r\x1b[K" + self.open)
            self.drawn = ""

    def end_open(self):
        self.clear()
        if self.open:
            self.out(b"\n")
            self.open, self.ended = b"", True

    def line(self, raw):
        self.end_open()
        self.out(raw + b"\n")

    def done(self, text):
        self.line(self.green + b"==>" + self.nc + b" " + text.encode())

    def tick(self):
        """The one live row: what runs now, so a long build doesn't look stuck."""
        text = self.status
        if self.build:
            text = f"Building {self.build}... {span(self.clock() - self.began[self.build])}"
        if self.mode == "tx" and text and text != self.drawn and not self.typed:
            self.out(b"\r\x1b[K    " + text[:max(self.width() - 5, 10)].encode())
            self.drawn = text

    # ── input ──
    def feed(self, data):
        self.buf += data
        while True:
            m = MARK.search(self.buf)
            data, rest = (self.buf[:m.start()], self.buf[m.end():]) if m else (self.buf, b"")
            self.text(data, bool(m))
            if not m:
                return
            self.close()
            self.mode, self.buf = m[1].decode(), rest

    def text(self, data, last):
        if self.mode == "off":
            # A marker cut in two by the read waits for its other half.
            cut = data.rfind(b"\x1b]") if not last else -1
            if cut >= 0 and b"\x1b]7777;".startswith(data[cut:cut + 7]) and len(data) - cut < 20 and b"\x07" not in data[cut:]:
                data, self.buf = data[:cut], data[cut:]
            else:
                esc = not last and data.endswith(b"\x1b")
                data, self.buf = (data[:-1], b"\x1b") if esc else (data, b"")
            if data and self.ended:
                self.ended = False
                data = re.sub(rb"^\r?\n", b"", data)
            if data:
                self.out(data)
                self.open = (self.open + data).rpartition(b"\n")[2].rpartition(b"\r")[2]
            return
        data = data.replace(b"\x1b[?25l", b"")   # hiding the cursor: the row that shows it again may be dropped
        if self.typed:   # a question is on screen: its answer passes until the row ends
            row, nl, data = data.partition(b"\n")
            self.out(row + nl)
            self.typed = not nl
        rows = MOVE.sub(b"\n", re.sub(rb"\r+\n", b"\n", data)).split(b"\n")
        self.buf = rows.pop()
        for row in rows:
            self.row(row)
        if b"\r" in self.buf.rstrip(b"\r"):   # a bar redrawn in place: only its last state counts
            self.progress(plain(self.buf))
            self.buf = self.buf[self.buf.rstrip(b"\r").rfind(b"\r") + 1:]

    def idle(self):
        """Nothing came for a moment: a row still open is a question (a password), unless it is a bar."""
        text = plain(self.buf)
        if self.mode != "off" and not self.typed and text and not BAR.search(text) \
                and (not self.build and self.phase != "sync" or re.search(r"[?:\])>]$", text)) and not text.endswith("%"):
            self.end_open()
            self.out(self.buf)
            self.buf, self.typed = b"", True
        self.tick()

    def close(self):
        """End of a marked part."""
        if self.mode == "off":
            self.out(self.buf)
        elif plain(self.buf):
            self.row(self.buf)
        if self.mode == "tx":
            self.end_table()
            self.end_tx()
            if self.build:
                self.failed()
        self.clear()
        self.buf, self.status, self.typed = b"", "", False
        self.reset()

    # ── rows ──
    def progress(self, text):
        m = BAR.search(text)
        if not m:
            return
        step = STEP.match(text)
        if step:
            self.steps, self.total = int(step[1]), int(step[2])
            self.status = f"{step[3].capitalize()} packages... {self.steps}/{self.total}"
        elif text.startswith("Total ("):
            self.status = f"Downloading packages... {m[1]}%"

    def row(self, raw):
        text = plain(raw)
        if self.mode == "count":
            if text and not self.headed:
                self.headed = True
                self.line(re.sub(rb":((?:\x1b\[[0-9;]*m)*)$", rb"\1", raw))
            return
        self.tx(raw.rstrip(b"\r").rpartition(b"\r")[2], text)
        self.tick()

    def tx(self, raw, text):
        if self.table is not None:
            if text:
                self.table.append((raw, text))
                return
            if not self.table:
                return       # pacman leaves a blank row under the heading
            self.end_table()
        if not text:
            return
        m = re.match(r"==> Making package: (\S+) ", text)
        if m:
            self.end_tx()
            self.phase, self.build, self.built = "", m[1], False
            self.began.setdefault(self.build, self.clock())
            self.tail.clear()
            return
        if self.build:
            self.building(raw, text)
            return
        if BAR.search(text):
            self.progress(text)
            return
        if TABLE.match(text):
            self.heading, self.table, self.phase = raw, [], ""
            return
        if text.startswith(":: "):
            self.colons(text)
            return
        if self.phase == "sync" and re.fullmatch(r"\S+( is up to date| downloading\.\.\.)?", text):
            return
        if self.phase == "hooks" and not LOUD.match(text) and re.match(r"(==>|->|Waiting for) ", text):
            return
        if text.startswith("Total Download Size") and self.show_tx:
            self.line(b"    " + text.encode())
            return
        if NOISE.match(text) and not re.match(r":: .*\?$", text):
            return
        self.line(raw)

    def colons(self, text):
        text = text.replace("Synchronising", "Synchronizing")   # British English
        self.phase = "sync" if "Synchronizing" in text else "hooks" if "transaction hooks" in text else ""
        if "post-transaction" in text:
            self.end_tx()
        self.status = {
            "Synchronizing": "Reading the package lists...", "Retrieving": "Downloading packages...",
            "Running": "Running package hooks...", "Looking": "Looking for AUR upgrades...",
            "Downloading": "Downloading PKGBUILDs...",
        }.get(text.split()[1].rstrip("."), "Working...")

    def end_table(self):
        if self.table is None:
            return
        rows, self.table = self.table, None
        name = plain(self.heading)
        # Removals are named by sysup's own result row; a package just built has its row already.
        pacman = name.startswith("Package")
        self.show_tx = pacman and "New Version" in name and not self.built
        if self.show_tx or not pacman:
            self.line(self.heading)
            for raw, _ in rows:
                self.line(raw)

    def end_tx(self):
        if self.show_tx and self.steps:
            self.done(f"Installing packages: {self.steps} of {self.total} done")
        self.show_tx, self.steps, self.total = False, 0, 0

    def building(self, raw, text):
        if text.startswith("==> Finished making: "):
            took = span(self.clock() - self.began.pop(self.build))
            self.done(f"Building {self.build}: done ({took})")
            self.build, self.built, self.status = "", True, "Installing it..."
        elif text.startswith("==> ERROR:") or text.startswith("error: "):
            self.failed()
            self.line(raw)
        elif text.startswith("==> WARNING:") and "$srcdir/" not in text:
            self.line(raw)
        else:
            self.tail.append(raw)

    def failed(self):
        self.done(f"Building {self.build}: stopped, its last lines:")
        for raw in self.tail:
            self.line(b"    " + ANSI.sub(b"", raw).rpartition(b"\r")[2])
        self.tail.clear()
        self.began.pop(self.build, None)
        self.build = self.status = ""


def plain(raw):
    text = ANSI.sub(b"", raw).rstrip(b"\r").rpartition(b"\r")[2]
    return text.decode(errors="replace").strip()


def span(seconds):
    s = int(seconds)
    return f"{s // 60} min {s % 60} s" if s >= 60 else f"{s} s"


def width():
    try:
        return os.get_terminal_size(1).columns
    except OSError:
        return 100


def write(data):
    # `script` keeps the terminal raw while paru runs: there a bare \n goes down without going back to the left.
    data = re.sub(rb"(?<!\r)\n", b"\r\n", data)
    while data:
        data = data[os.write(1, data):]


def main():
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # Ctrl-C is for the command; this ends with its input
    c = Compact(write, width, color=not os.environ.get("NO_COLOR"))
    while True:
        # Unmarked output never waits; in a marked part the live row counts the seconds.
        if not select.select([0], [], [], None if c.mode == "off" else 0.5)[0]:
            c.idle()
            continue
        data = os.read(0, 65536)
        if not data:
            break
        c.feed(data)
    c.close()


if __name__ == "__main__":
    sys.exit(main())
