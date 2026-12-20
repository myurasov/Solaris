# rev. 1

"""kaggle_dash: the live dashboard of a competition's work, drawn from files alone.

The owner asks what runs, what is verified and when the next answer comes. This tool puts that on one screen, from
the run records and the research lines of the status JSON. It calls no model, no network and no other process,
and it writes nothing: it can stand open in a terminal all day and costs nothing.

    python3 <plugin-dir>/tools/kaggle_dash.py <slug> [--root DIR] [--details] [--width N] [--height N]
        [--watch [SECONDS]] [--json]

  --root DIR         the project root (default: found from the working directory, as kaggle_runs.py finds it)
  --details          everything: every record of the last 7 days, who ran it, the lines done or dropped; no height
  --width N          the screen's width in cells, 60 at least
  --height N         the screen's height in lines, 10 at least
  --watch [SECONDS]  stay, look every SECONDS (default 2) and draw again when the screen changed; the slug first
  --json             one JSON document with what the screen shows; not with --watch

What it reads

  <root>/__data/kaggle/<slug>/runs/*.json   the run records, through kaggle_runs.py beside this tool (its load and
                                            exceptions): see that tool for a record's fields. The newer fields
                                            run, model, effort, phase and first_measured_at are read where a
                                            record has them
  <root>/reports/status.json                its block "research", list "lines": the research lines
  <pack>/.memory/config.json, else <pack>/defaults.json
                                            "owner.timezone" and "kaggle.dash_size"

A research line is {"name", "state": running | blocked | waiting | done | dropped, "waits_on", "next": {"what",
"by"}, "last": {"at", "what", "result"}}, or a plain text, which is a line's name. This tool reads three more
keys, all optional; the other tools pass them over:

  id            a short experiment ID, shown first in the track's name: "P241 Game test"
  about         what the track is and why; two lines of it are shown
  next.depends  what the next real measurement depends on

Tracks. A track is a research line that is not done or dropped. A run record belongs to the track whose id or
name is the record's `line`, compared without case and surrounding spaces. Records of no track go under a last
track "Other work", which is shown only while it has an open record (--details: also for its records of the last
7 days). With no research lines the tracks are the records' `line` values that have a row to show, each named
as its first record, by ID, spells it.

The screen, top to bottom

  1  The header: "<SLUG> PROGRESS  |  Checked <time>  |  Changed <time>". Changed is the newest updated_at of a
     record or the status JSON's modification time, whichever is later; "-" with neither.
  2  The next answer: of the tracks whose `next.by` is not yet met, the earliest: "Next answer: <track>:
     <next.what>, due <time>; depends on: <next.depends>". A `next.by` that has passed reads "was due <time>
     (LATE)". It is met, and never late, when the line's `last.at` is at or after it: the rule of the hourly
     pass. With none: "Next answer: no track says when its next result is due". Then "Newest result: <time>
     <run>: <result>", from the newest record with measured true, else from the line with the newest `last.at`.
  3  TRACKS AT A GLANCE, a row per track: Track (id and name) | Active run / who (the open records as "id
     (owner)", "-" with none) | Status | Verified so far (the line's `last.result` with its day; a line without
     one: its newest measured record; else "none yet") | Blocker or next step ("Waiting on: <waits_on>" for a
     waiting or blocked line, and for a track whose most active record waits; else `next.what`) | Target
     (`next.by`, with LATE when it is late).
  4  VERIFIED RESULTS: the newest records with measured true, newest first: When / run | Result. 8 at most
     (--details: 30); with none, "VERIFIED RESULTS: none yet". A record's time here is its first_measured_at,
     else ended_at, first_result_at, updated_at.
  5  A block per track that has records to show: the heading "<ID NAME>  |  <status>", the `about` lines, then a
     table: Run / who (id, owner; --details also the run's ID, model and effort) | Status | What happened (the
     result, or `what` while there is none, with the time of the last change) | What it means / next ("Waiting
     on: ..." for a waiting record; else `next`, with "needs: master" or "needs: owner"). Its rows are the open
     records, the most active first, then the ended ones of the last 12 hours that were measured or still give
     an exception in kaggle_runs.py (an ack silences it there and here), newest first. --details: every record
     that ended in the last 7 days.
  6  With --details, LINES DONE OR DROPPED: Line | State | Last result.

Status words: one mark, then one word.

  a record   running: 🔵 Running, or by its phase: building 🔵 Building, testing 🟣 Testing, review 🟣 Review,
             fixing 🟠 Fixing, fixed 🟡 Fixed (another phase: 🔵 Running); waiting ⚪ Waiting; ready 🟢 Ready;
             done with test fail 🔴 Check failed; else done with launch held or needs master or owner 🟣
             Decision; else done 🟢 Passed; failed 🔴 Failed; cancelled ⛔ Stopped
  a track    🔴 Blocked when its line is blocked; else the status of its most active open record, in the order
             above: the running ones, then waiting, then ready; else ⚪ Waiting for a waiting line and 🔵
             Running for any other line. A track that has no line and no open record has the status of its
             newest record

Times are shown in the owner's zone: the pack's "owner.timezone" (an IANA name), else this machine's zone. Today
reads "9:55 pm", another day "Dec 21 9:55 pm", a date without a time "Dec 21". A date of the status JSON is a
day of that zone and holds through it.

Size. The width and the height are --width and --height, else the pack's "kaggle.dash_size" (a text like
"150x100"), else the terminal's size (120x40 where there is no terminal) less one line for the prompt. A setting
that is no such text, or is under 60x10, is said in one line on stderr with its file, and the terminal's size is
used. No line is wider than the width, counted in display cells: a mark and a wide character take two, a box
character one. Cells wrap on words inside their column, the widest columns give way first, the Status column last,
and a word wider than its column is broken. A table has a rule between its rows when a cell of it has more than
one line.

The screen never has more lines than the height. Parts are left out in this order until it fits:

  1  the oldest rows of VERIFIED RESULTS, down to 3
  2  the ended rows of the track blocks, the oldest first
  3  the `about` lines, from the last block
  4  whole track blocks, from the last
  5  the last rows of VERIFIED RESULTS
  6  lines of the glance table's cells: the tallest row loses a line at a time, of rows as tall the last one,
     down to one line a row; a cell that lost lines ends with "..."
  7  the glance rows of tracks with no open record, from the last
  8  the other glance rows, from the last: only a screen too small for the open work loses a row of it
  9  the lines past the height: the last line then reads "cut at N lines: --details"

After 1 to 8 the last line says "N more rows: --details", or "more: --details" when only text was left out. No
blank line fills the height. --details and --json take no account of the height.

--watch draws, then looks every SECONDS at the modification times and sizes of the runs folder, of its files and
of the status JSON, at the terminal's size, and at the clock once a minute. It draws again only when the screen's text,
the Checked time aside, differs: Checked is when the screen was last drawn. On a terminal it clears the screen
first. Ctrl-C ends it with exit 0.

--json prints {"at", "slug", "changed", "notes": [the lines under the header], "next_answer": {"track", "what",
"by", "due", "late", "depends"} or null, "newest": {"at", "run" or "track", "result"} or null, "tracks": [{"id",
"name", "state", "status", "mark", "about", "waits_on", "next", "last", "verified", "step", "late", "records":
[each record as it is, with "status" and "mark"]}], "results": [{"at", "id", "line", "result"}], and with
--details "closed": [the lines done or dropped]}. Times are UTC, as in the records; "by" and "last.at" are the
status JSON's own text.

Edges

  no status JSON, or no research lines in it   the tracks come from the records; one line under the header: "no
                                               research lines in reports/status.json"
  no records and no lines                      the header and "nothing is recorded yet"
  a status JSON that is not JSON               one line "reports/status.json is not JSON"; the records are shown
  a line with no state or an unknown one       a track, shown as running
  only lines that are done or dropped          "TRACKS AT A GLANCE: no track runs, waits or is blocked"
  a `next.by` that is no ISO date or time      shown as it is; never late, never the next answer
  a file of the runs folder that is no record  left out, as kaggle_runs.py's load leaves it out

Exit codes: 0 drawn; 2 bad usage, no project or task folder; 3 the records' folder cannot be read, or the tool
failed. Stdlib only.
"""

import argparse
import functools
import importlib.util
import json
import os
import re
import shutil
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NAME = "kaggle_dash"
TOOLS = Path(__file__).resolve().parent
RUNS_TOOL = "kaggle_runs"
# kaggle_runs.py, loaded by main: its load and exceptions, and its helpers for the project's folders, times and text
R = None
STATUS = "reports/status.json"
ZONE_KEY, SIZE_KEY = "owner.timezone", "kaggle.dash_size"
EXIT_USAGE, EXIT_FAILED = 2, 3
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
SIZE_RE = re.compile(r"\s*(\d+)\s*[xX]\s*(\d+)\s*")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# the size where no flag, setting or terminal gives one, and the least a screen is drawn in
FALLBACK = (120, 40)
MIN_WIDTH, MIN_HEIGHT = 60, 10
WATCH_SECONDS = 2.0
# a status: one mark, then one word
RUNNING, WAITING, READY, BLOCKED = "🔵 Running", "⚪ Waiting", "🟢 Ready", "🔴 Blocked"
PHASES = {"building": "🔵 Building", "testing": "🟣 Testing", "review": "🟣 Review", "fixing": "🟠 Fixing",
          "fixed": "🟡 Fixed"}
PASSED, DECISION, CHECK_FAILED, FAILED, STOPPED = "🟢 Passed", "🟣 Decision", "🔴 Check failed", "🔴 Failed", "⛔ Stopped"
# the statuses of an open record, the most active first: a track shows the first that one of its records has
ACTIVE = (RUNNING, *PHASES.values(), WAITING, READY)
# the marks take two cells in a terminal, whatever this Python's Unicode tables say
MARKS = "🔵🟣🟠🟡⚪🟢🔴⛔"
OPEN = ("ready", "running", "waiting")
CLOSED = ("done", "dropped")
OTHER = "Other work"
NO_LINES = f"no research lines in {STATUS}"
NOTHING = "nothing is recorded yet"
# VERIFIED RESULTS has this many rows at most, and keeps this many while a track block is still shown
RESULTS, RESULTS_DETAILS, RESULTS_KEPT = 8, 30, 3
# a track's block shows the ended records of this long; --details those of this long
ENDED_SPAN, DETAILS_SPAN = timedelta(hours=12), timedelta(days=7)
ABOUT_LINES = 2
# stands for the space inside a time ("9:55 pm", "Dec 21") until wrap has broken the lines: no line breaks there.
# A private-use character: no text of a file means anything by it
GLUE = "\ue000"
# a table too wide keeps its column of status words whole until the others are this narrow
NARROW = 8
GLANCE = ("Track", "Active run / who", "Status", "Verified so far", "Blocker or next step", "Target")
BLOCK = ("Run / who", "Status", "What happened", "What it means / next")
LONG_AGO = datetime.min.replace(tzinfo=timezone.utc)


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def load_tool(name):
    """A tool module from this folder, loaded by path."""
    path = TOOLS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{NAME}_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    # keep __pycache__ out of the plugin folder: this tool writes nothing
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


# ---- text and time

def text(v):
    """Text of a file for the screen: on one line, no control characters."""
    return re.sub(r"[\x80-\x9f]", "", R.text_of(v))


def clock(t):
    return f"{t.hour % 12 or 12}:{t.minute:02d}{GLUE}{'am' if t.hour < 12 else 'pm'}"


def day(d):
    return f"{MONTHS[d.month - 1]}{GLUE}{d.day}"


def stamp(t, now, tz):
    """A time in the owner's zone (tz; None is this machine's): "9:55 pm" today, "Dec 21 9:55 pm" another day."""
    if t is None:
        return "-"
    t = t.astimezone(tz)
    return clock(t) if t.date() == now.astimezone(tz).date() else f"{day(t)} {clock(t)}"


def when(v, tz):
    """A date or time of the status JSON: (its start, its end, the date or None). An ISO date is a day of the
    owner's zone, from its first second to the next day's; an ISO time is itself; None for other text."""
    s = text(v)
    if DATE_RE.fullmatch(s):
        try:
            d = date.fromisoformat(s)
            start, end = (datetime.combine(x, datetime.min.time(), tz) if tz
                          else datetime.combine(x, datetime.min.time()).astimezone()
                          for x in (d, d + timedelta(days=1)))
        except (ValueError, OverflowError):
            return None
        return start, end, d
    t = R.to_time(s) if s else None
    return (t, t, None) if t else None


def shown(v, now, tz):
    """A date or time of the status JSON for the screen: a date as "Dec 21", a time as stamp gives it, other text
    as it is."""
    w = when(v, tz)
    if w is None:
        return text(v)
    return day(w[2]) if w[2] else stamp(w[0], now, tz)


def iso(t):
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


# ---- cells, lines and tables. A screen is composed again for each part left out, mostly of the same texts: cells
# and wrap remember their answers

@functools.lru_cache(maxsize=8192)
def cells(s):
    """The display cells of a text: a mark and a wide character take two, a combining or zero-width one none."""
    n = 0
    for c in s:
        if c in MARKS or unicodedata.east_asian_width(c) in "WF":
            n += 2
        elif unicodedata.category(c) not in ("Mn", "Me", "Cf"):
            n += 1
    return n


def take(s, width):
    """The longest start of a text that fits in `width` cells, one character at least."""
    n = 0
    for i, c in enumerate(s):
        n += cells(c)
        if n > width and i:
            return s[:i]
    return s


@functools.lru_cache(maxsize=4096)
def wrap(s, width, most=None):
    """(the lines of a text in a column `width` cells wide, whether it was cut). A line breaks on words, a word
    wider than the column inside it, and "\\n" starts a new line; a time stays whole (GLUE). With `most`, the lines
    after that many are left out and the last one kept ends with "..."."""
    out = []
    for para in str(s).split("\n"):
        if cells(para) <= width:
            out.append(para)
            continue
        line = ""
        for word in para.split():
            while cells(word) > width:
                if line:
                    out.append(line)
                    line = ""
                out.append(take(word, width))
                word = word[len(out[-1]):]
            if line and cells(line) + 1 + cells(word) > width:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}" if line else word
        if line:
            out.append(line)
    out = [x.replace(GLUE, " ") for x in out]
    if most is None or len(out) <= most:
        return tuple(out), False
    last = out[most - 1]
    while last and cells(last) + 3 > width:
        last = last[:-1]
    return (*out[:most - 1], last.rstrip() + "..."), True


def table(head, rows, width, most=None, firm=None):
    """(the lines of a table at most `width` cells wide, whether a cell was cut, the lines each row has). A column
    is as wide as its widest cell; in a table too wide the widest columns give way first, and their cells wrap. The
    rows have a rule between them when a cell has more than one line. most: for each row the lines its cells may
    have, or None for all it needs. firm: the column that gives way last, the one of the status words."""
    n = len(head)
    room = width - 3 * n - 1
    widths = [min(room, max(cells(p) for row in (head, *rows) for p in str(row[i]).split("\n"))) for i in range(n)]
    while sum(widths) > room:
        soft = [i for i in range(n) if i != firm and widths[i] > NARROW] or range(n)
        widths[max(soft, key=lambda i: widths[i])] -= 1
    cut, body = False, []
    for row, limit in zip((head, *rows), (None, *(most or [None] * len(rows)))):
        cols = [wrap(cell, w, limit) for cell, w in zip(row, widths)]
        cut = cut or any(c for _lines, c in cols)
        body.append([lines for lines, _c in cols])

    def rule(left, mid, right):
        return left + mid.join("─" * (w + 2) for w in widths) + right

    def draw(cols):
        out = []
        for i in range(max(map(len, cols))):
            row = [col[i] if i < len(col) else "" for col in cols]
            out.append("│" + "│".join(f" {c}{' ' * (w - cells(c))} " for c, w in zip(row, widths)) + "│")
        return out

    ruled = any(len(col) > 1 for cols in body[1:] for col in cols)
    out = [rule("┌", "┬", "┐"), *draw(body[0]), rule("├", "┼", "┤")]
    for k, cols in enumerate(body[1:]):
        if k and ruled:
            out.append(rule("├", "┼", "┤"))
        out += draw(cols)
    return out + [rule("└", "┴", "┘")], cut, [max(map(len, cols)) for cols in body[1:]]


# ---- the pack's settings

def setting(pack, key):
    """(a pack setting, the file that sets it): <pack>/.memory/config.json wins over <pack>/defaults.json; (None,
    None) where neither sets it."""
    for f in ((pack / ".memory" / "config.json", pack / "defaults.json") if pack else ()):
        cfg = R.read_json(f)
        if isinstance(cfg, dict) and key in cfg:
            return cfg[key], f
    return None, None


def zone_of(pack):
    """The owner's zone: the pack's "owner.timezone", else None, which is this machine's zone. A name that is no
    zone is said and not used."""
    name, f = setting(pack, ZONE_KEY)
    if name is None or name == "":
        return None
    try:
        return ZoneInfo(name)
    except (KeyError, ValueError, OSError, TypeError):
        print(f"{NAME}: {ZONE_KEY} in {R.rel(f)} is no IANA zone name: fix it (this machine's zone is used)",
              file=sys.stderr)
        return None


def size_of(a, pack):
    """A function that gives (width, height): --width and --height, else the pack's "kaggle.dash_size", else the
    terminal's size as it is at that moment, less a line for the prompt. A wrong setting is said and not used."""
    width, height = a.width, a.height
    if width is None or height is None:
        value, f = setting(pack, SIZE_KEY)
        m = SIZE_RE.fullmatch(value) if isinstance(value, str) else None
        if m and int(m[1]) >= MIN_WIDTH and int(m[2]) >= MIN_HEIGHT:
            width, height = width or int(m[1]), height or int(m[2])
        elif value is not None:
            print(f"{NAME}: {SIZE_KEY} in {R.rel(f)} must be a text like 150x100, {MIN_WIDTH}x{MIN_HEIGHT} at "
                  "least: fix it (the terminal's size is used)", file=sys.stderr)

    def size():
        if width and height:
            return width, height
        t = shutil.get_terminal_size(FALLBACK)
        return width or max(t.columns, MIN_WIDTH), height or max(t.lines - 1, MIN_HEIGHT)

    return size


# ---- what the files say

def read_lines(root):
    """(the research lines of the status JSON as objects, a note for the screen or None, the file's modification
    time or None). A plain text is a line's name."""
    path = Path(root) / STATUS
    try:
        changed = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)
        raw = path.read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return [], NO_LINES, None
    except OSError as e:
        return [], f"{STATUS} cannot be read ({e.strerror or type(e).__name__})", None
    except ValueError:  # bytes that are no UTF-8
        return [], f"{STATUS} is not JSON", changed
    try:
        st = json.loads(raw)
    except ValueError:
        return [], f"{STATUS} is not JSON", changed
    research = st.get("research") if isinstance(st, dict) else None
    listed = research.get("lines") if isinstance(research, dict) else None
    lines = [x if isinstance(x, dict) else {"name": x} for x in (listed if isinstance(listed, list) else [])
             if isinstance(x, (dict, str)) and x]
    return lines, None if lines else NO_LINES, changed


def part(x, key, main, fields):
    """A part of a research line as texts: an object, or a plain text taken as its main field."""
    v = x.get(key)
    v = v if isinstance(v, dict) else {main: v}
    return {k: text(v.get(k)) for k in fields}


def track_of(x):
    """A track from a research line."""
    tid, name = text(x.get("id")), text(x.get("name"))
    return {"id": tid, "name": name, "title": " ".join(y for y in (tid, name) if y) or "?", "listed": True,
            "state": text(x.get("state")).lower(), "about": text(x.get("about")), "waits_on": text(x.get("waits_on")),
            "next": part(x, "next", "what", ("what", "by", "depends")),
            "last": part(x, "last", "result", ("at", "what", "result")), "records": []}


def record_track(name):
    """A track that no research line names: the records of one `line` value, or "Other work"."""
    return {**track_of({"name": name}), "listed": False}


def status_of(rec):
    """A record's status: one mark, then one word."""
    state = rec["state"]
    if state == "running":
        return PHASES.get(text(rec.get("phase")).lower(), RUNNING)
    if state == "done":
        if rec.get("test") == "fail":
            return CHECK_FAILED
        return DECISION if rec.get("launch") == "held" or rec.get("needs") in ("master", "owner") else PASSED
    return {"waiting": WAITING, "ready": READY, "failed": FAILED}.get(state, STOPPED)


def ended_at(rec):
    return R.to_time(rec.get("ended_at")) or R.to_time(rec.get("updated_at")) or LONG_AGO


def measured_at(rec):
    """When a measured record's result is from: its first real measurement; a record from before that stamp: its
    end, its first result, its last change."""
    for key in ("first_measured_at", "ended_at", "first_result_at", "updated_at"):
        t = R.to_time(rec.get(key))
        if t:
            return t
    return LONG_AGO


def due_of(t, now, tz):
    """When a track's next real measurement is due, or None: {"at": from when it is late, "late", "met"}. It is
    met, and never late, when the line's last measurement is at or after it: the rule of the hourly pass."""
    by, last = when(t["next"]["by"], tz), when(t["last"]["at"], tz)
    if by is None:
        return None
    met = bool(last and last[0] >= by[0])
    return {"at": by[1], "late": now >= by[1] and not met, "met": met}


def look(root, slug, now, tz, details):
    """What the screen shows, from the run records and the status JSON: a dict that draw and document read."""
    folder = R.runs_dir(root, slug)
    try:
        records = R.load(folder)
        flagged = {rid for rid, _text in R.exceptions(folder, now)}
    except OSError as e:
        raise Stop(EXIT_FAILED, f"cannot read the run records in {R.rel(folder)}: "
                   f"{e.strerror or type(e).__name__}") from None
    lines, note, changed = read_lines(root)
    times = [t for t in (changed, *(R.to_time(r.get("updated_at")) for r in records)) if t]
    every = [track_of(x) for x in lines]
    tracks = [t for t in every if t["state"] not in CLOSED]
    closed = [t for t in every if t["state"] in CLOSED]
    by_key, by_line, other = {}, {}, record_track(OTHER)
    for t in tracks:
        for key in (t["id"], t["name"]):
            if key:
                by_key.setdefault(key.casefold(), t)
    for r in records:
        line = text(r.get("line"))
        t = by_key.get(line.casefold())
        if t is None:
            # with no research lines the records' own lines are the tracks
            t = other if lines or not line else by_line.setdefault(line.casefold(), record_track(line))
        t["records"].append(r)
    first = now - (DETAILS_SPAN if details else ENDED_SPAN)
    for t in (*tracks, *by_line.values(), other):
        t["open"] = sorted((r for r in t["records"] if r["state"] in OPEN),
                           key=lambda r: (ACTIVE.index(status_of(r)), r["id"]))
        t["ended"] = sorted((r for r in t["records"] if r["state"] not in OPEN and ended_at(r) >= first
                             and (details or r["id"] in flagged or r.get("measured") is True)),
                            key=ended_at, reverse=True)
    tracks += sorted((t for t in by_line.values() if t["open"] or t["ended"]), key=lambda t: t["title"].casefold())
    if other["open"] or (details and other["ended"]):
        tracks.append(other)
    for t in tracks:
        top = t["open"][0] if t["open"] else None
        if t["state"] == "blocked":
            t["status"] = BLOCKED
        elif top:
            t["status"] = status_of(top)
        elif t["listed"]:
            t["status"] = WAITING if t["state"] == "waiting" else RUNNING
        else:
            t["status"] = status_of(t["ended"][0])
        if t["state"] in ("blocked", "waiting"):
            t["step"] = f"Waiting on: {t['waits_on'] or 'not said'}"
        elif top and top["state"] == "waiting":
            t["step"] = f"Waiting on: {text(top.get('waits_on')) or 'not said'}"
        else:
            t["step"] = t["next"]["what"]
        t["due"] = due_of(t, now, tz)
    for t in (*tracks, *closed):
        # what is verified so far: the line's last result; a line without one: its newest measured record
        measured = sorted((r for r in t["records"] if r.get("measured") is True), key=measured_at)
        if t["last"]["result"] or t["last"]["what"]:
            t["verified"] = {"at": t["last"]["at"], "result": t["last"]["result"] or t["last"]["what"]}
        elif measured:
            t["verified"] = {"at": iso(measured_at(measured[-1])), "result": text(measured[-1].get("result"))}
        else:
            t["verified"] = None
    results = sorted((r for r in records if r.get("measured") is True), key=measured_at, reverse=True)
    newest = None
    if results:
        newest = {"at": iso(measured_at(results[0])), "run": results[0]["id"], "result": text(results[0].get("result"))}
    else:
        dated = [(when(t["last"]["at"], tz), t) for t in every if t["last"]["result"] or t["last"]["what"]]
        dated = sorted(((w[0], t) for w, t in dated if w), key=lambda x: x[0])
        if dated:
            t = dated[-1][1]
            newest = {"at": t["last"]["at"], "track": t["title"], "result": t["last"]["result"] or t["last"]["what"]}
    waited = sorted((t for t in tracks if t["due"] and not t["due"]["met"]), key=lambda t: t["due"]["at"])
    return {"slug": slug, "now": now, "tz": tz, "details": details, "changed": max(times) if times else None,
            "notes": [note] if note and (records or note != NO_LINES) else [], "empty": not records and not lines,
            "tracks": tracks, "next": waited[0] if waited else None, "newest": newest,
            "results": results[:RESULTS_DETAILS if details else RESULTS],
            "closed": closed if details else []}


# ---- the screen

def verified(t, now, tz):
    v = t["verified"]
    if not v:
        return "none yet"
    return ": ".join(x for x in (shown(v["at"], now, tz), v["result"] or "no result recorded") if x)


def target(t, now, tz):
    by = shown(t["next"]["by"], now, tz)
    return (by + (" LATE" if t["due"] and t["due"]["late"] else "")) or "-"


def glance_row(t, now, tz):
    """A track's row in the glance table."""
    return [t["title"], "\n".join(f"{r['id']} ({text(r.get('owner')) or '?'})" for r in t["open"]) or "-",
            t["status"], verified(t, now, tz), t["step"] or "-", target(t, now, tz)]


def next_answer(view):
    t, now, tz = view["next"], view["now"], view["tz"]
    if t is None:
        return "Next answer: no track says when its next result is due"
    by = shown(t["next"]["by"], now, tz)
    return ("Next answer: " + ": ".join(x for x in (t["title"], t["next"]["what"]) if x)
            + (f", was due {by} (LATE)" if t["due"]["late"] else f", due {by}")
            + (f"; depends on: {t['next']['depends']}" if t["next"]["depends"] else ""))


def record_row(r, view):
    """A record's row in its track's block."""
    who = [f"{r['id']} ({text(r.get('owner')) or '?'})"]
    if view["details"]:
        who += [f"run {text(r.get('run'))}" if text(r.get("run")) else "",
                " ".join(x for x in (text(r.get("model")), text(r.get("effort"))) if x)]
    happened = text(r.get("result")) or text(r.get("what")) or "-"
    changed = R.to_time(r.get("updated_at"))
    if r["state"] == "waiting":
        step = f"Waiting on: {text(r.get('waits_on')) or 'not said'}"
    else:
        step = "; ".join(x for x in (text(r.get("next")), f"needs: {r.get('needs')}"
                                     if r.get("needs") in ("master", "owner") else "") if x)
    return ["\n".join(x for x in who if x), status_of(r),
            happened + (f" ({stamp(changed, view['now'], view['tz'])})" if changed else ""), step or "-"]


def plan_of(view):
    """What a screen holds before anything is left out for the height."""
    return {"results": list(view["results"]), "glance": list(view["tracks"]), "most": [None] * len(view["tracks"]),
            "heights": [], "more": 0, "cut": False,
            "blocks": [{"track": t, "about": t["about"], "open": list(t["open"]), "ended": list(t["ended"])}
                       for t in view["tracks"] if t["open"] or t["ended"]]}


def leave_out(plan):
    """Leave out one part more of a screen at each step, in the order the manual gives; it ends when the lines
    past the height are all that is left to cut."""
    def rows(n=1):
        plan["more"] += n
        return True

    while len(plan["results"]) > RESULTS_KEPT:
        plan["results"].pop()
        yield rows()
    for _at, b, r in sorted(((ended_at(r), b, r) for b in plan["blocks"] for r in b["ended"]), key=lambda x: x[0]):
        b["ended"].remove(r)
        yield rows()
    plan["blocks"] = [b for b in plan["blocks"] if b["open"]]
    for b in reversed(plan["blocks"]):
        if b["about"]:
            b["about"], plan["cut"] = "", True
            yield True
    while plan["blocks"]:
        yield rows(len(plan["blocks"].pop()["open"]))
    while plan["results"]:
        plan["results"].pop()
        yield rows()
    # the glance table: its tallest row loses a line at a time; compose says how many lines each row has now
    while max(plan["heights"], default=1) > 1:
        # of the tallest rows the last one: the tracks listed first keep their lines longest
        i = len(plan["heights"]) - 1 - plan["heights"][::-1].index(max(plan["heights"]))
        plan["most"][i] = plan["heights"][i] - 1
        yield True
    # its rows, from the last: first those of tracks with no open record
    for kept in (True, False):
        for i in [i for i in reversed(range(len(plan["glance"]))) if not (kept and plan["glance"][i]["open"])]:
            del plan["glance"][i], plan["most"][i]
            yield rows()


def compose(view, plan, width, checked=True):
    """The lines of a screen `width` cells wide that shows what the plan holds."""
    now, tz = view["now"], view["tz"]

    def lines(s, most=None):
        return wrap(s, width, most)[0]

    out = [*lines(f"{view['slug'].upper()} PROGRESS  |  Checked {stamp(now, now, tz) if checked else ''}  |  "
                  f"Changed {stamp(view['changed'], now, tz)}")]
    for note in view["notes"]:
        out += lines(note)
    if view["empty"]:
        return out + [NOTHING]
    out += lines(next_answer(view))
    v = view["newest"]
    if v:
        out += lines(f"Newest result: {shown(v['at'], now, tz)} {v.get('run') or v.get('track')}: "
                     f"{v['result'] or 'no result recorded'}")
    cut = plan["cut"]
    if plan["glance"]:
        rows, clipped, plan["heights"] = table(GLANCE, [glance_row(t, now, tz) for t in plan["glance"]], width,
                                               plan["most"], firm=GLANCE.index("Status"))
        out += ["", "TRACKS AT A GLANCE", *rows]
        cut = cut or clipped
    elif not view["tracks"]:
        out += ["", "TRACKS AT A GLANCE: no track runs, waits or is blocked"]
    if plan["results"]:
        rows = [[f"{stamp(measured_at(r), now, tz)} {r['id']}", text(r.get("result")) or "no result recorded"]
                for r in plan["results"]]
        out += ["", "VERIFIED RESULTS", *table(("When / run", "Result"), rows, width)[0]]
    elif not view["results"]:
        out += ["", "VERIFIED RESULTS: none yet"]
    for b in plan["blocks"]:
        rows = [record_row(r, view) for r in (*b["open"], *b["ended"])]
        if rows:
            out += ["", *lines(f"{b['track']['title']}  |  {b['track']['status']}"),
                    *(lines(b["about"], ABOUT_LINES) if b["about"] else ()),
                    *table(BLOCK, rows, width, firm=BLOCK.index("Status"))[0]]
    if view["closed"]:
        rows = [[t["title"], t["state"], verified(t, now, tz)] for t in view["closed"]]
        out += ["", "LINES DONE OR DROPPED", *table(("Line", "State", "Last result"), rows, width)[0]]
    if plan["more"]:
        out.append(f"{plural(plan['more'], 'more row')}: --details")
    elif cut:
        out.append("more: --details")
    return out


def draw(view, width, height=None, checked=True):
    """The screen's lines: none wider than `width` cells and, with a height, no more of them than that."""
    plan = plan_of(view)
    steps = leave_out(plan)
    while True:
        lines = compose(view, plan, width, checked)
        if height is None or len(lines) <= height:
            return lines
        if not next(steps, False):
            return lines[:height - 1] + [f"cut at {height} lines: --details"]


def document(view):
    """What the screen shows as one JSON document, for another tool."""
    def status(s):
        mark, word = s.split(" ", 1)
        return {"status": word, "mark": mark}

    t = view["next"]
    return {"at": iso(view["now"]), "slug": view["slug"], "changed": iso(view["changed"]), "notes": view["notes"],
            "next_answer": {"track": t["title"], "what": t["next"]["what"], "by": t["next"]["by"],
                            "due": iso(t["due"]["at"]), "late": t["due"]["late"],
                            "depends": t["next"]["depends"]} if t else None,
            "newest": view["newest"],
            "tracks": [{"id": t["id"], "name": t["name"], "state": t["state"], **status(t["status"]),
                        "about": t["about"], "waits_on": t["waits_on"], "next": t["next"], "last": t["last"],
                        "verified": t["verified"], "step": t["step"], "late": bool(t["due"] and t["due"]["late"]),
                        "records": [{**r, **status(status_of(r))} for r in (*t["open"], *t["ended"])]}
                       for t in view["tracks"]],
            "results": [{"at": iso(measured_at(r)), "id": r["id"], "line": text(r.get("line")),
                         "result": text(r.get("result"))} for r in view["results"]],
            **({"closed": [{"id": t["id"], "name": t["name"], "state": t["state"], "last": t["last"]}
                           for t in view["closed"]]} if view["details"] else {})}


def stamps(root, slug):
    """What tells that a file changed: the modification times, and the sizes, of the runs folder, of its files and
    of the status JSON."""
    folder = R.runs_dir(root, slug)
    out = []
    try:
        paths = [folder, Path(root) / STATUS, *sorted(folder.iterdir())]
    except OSError:
        paths = [folder, Path(root) / STATUS]
    for p in paths:
        try:
            st = p.stat()
            out.append((p.name, st.st_mtime_ns, st.st_size))
        except OSError:
            out.append((p.name, None, None))
    return out


def watch(seconds, see, size, root, slug):
    """Draw, then look every `seconds` and draw again when the screen's text, the Checked time aside, differs."""
    seen = drawn = None
    try:
        while True:
            # the files, the terminal's size, and the clock once a minute: a due time passes, a day ends
            state = (stamps(root, slug), size(), int(time.time() // 60))
            if state != seen:
                seen = state
                view, (width, height) = see(), size()
                height = None if view["details"] else height
                key = draw(view, width, height, checked=False)
                if key != drawn:
                    drawn = key
                    tty = sys.stdout.isatty()
                    # on a terminal the last line stays the last: a line feed after it would push the header out
                    sys.stdout.write(("\x1b[2J\x1b[H" if tty else "") + "\n".join(draw(view, width, height))
                                     + ("" if tty else "\n"))
                    sys.stdout.flush()
            time.sleep(seconds)
    except KeyboardInterrupt:
        return 0


# ---- the command

def parse(argv):
    def number(least, what):
        def check(s):
            try:
                v = float(s) if least is None else int(s)
            except ValueError:
                v = -1
            if not (0 < v < float("inf")) or (least is not None and v < least):
                raise argparse.ArgumentTypeError(f"not {what}: {s!r}")
            return v
        return check

    p = argparse.ArgumentParser(prog="kaggle_dash.py", description="The live dashboard of a competition's work, "
                                "drawn from the run records and the research lines of reports/status.json. It "
                                "calls nothing and writes nothing.")
    p.add_argument("slug", help="competition slug")
    p.add_argument("--root", metavar="DIR", help="the project root (default: found from the working directory)")
    p.add_argument("--details", action="store_true", help="every record of the last 7 days, who ran it, the lines "
                   "done or dropped; no height")
    p.add_argument("--width", type=number(MIN_WIDTH, f"a width of {MIN_WIDTH} cells or more"), metavar="N",
                   help=f"the screen's width in cells (default: the pack's {SIZE_KEY}, else the terminal's)")
    p.add_argument("--height", type=number(MIN_HEIGHT, f"a height of {MIN_HEIGHT} lines or more"), metavar="N",
                   help=f"the screen's height in lines (default: the pack's {SIZE_KEY}, else the terminal's)")
    p.add_argument("--watch", nargs="?", type=number(None, "a number of seconds above 0"), const=WATCH_SECONDS,
                   metavar="SECONDS", help="stay, look every SECONDS (default 2) and draw again when the screen "
                   "changed; Ctrl-C ends it")
    p.add_argument("--json", action="store_true", help="print one JSON document with what the screen shows")
    a = p.parse_args(argv)
    if not SLUG_RE.fullmatch(a.slug):
        p.error(f"not a competition slug: {a.slug!r}")
    if a.json and a.watch is not None:
        p.error("--json prints once: it does not go with --watch")
    return a


def main(argv=None, now=None):
    """now: the clock of a test: a time, or a function that gives one at each look."""
    global R
    a = parse(argv)
    try:
        R = R or load_tool(RUNS_TOOL)
    except Exception as e:  # noqa: BLE001 - without the records' tool there is nothing to draw
        print(f"{NAME}: cannot load {RUNS_TOOL}.py beside this tool ({type(e).__name__}: {e})", file=sys.stderr)
        return EXIT_FAILED
    try:
        if a.root:
            root = Path(a.root).expanduser().resolve()
            if not root.is_dir():
                raise Stop(EXIT_USAGE, f"--root is not a folder: {a.root}")
        else:
            root = R.find_root()
            if root is None:
                raise Stop(EXIT_USAGE, "no project or task folder here: run it from one, or pass --root")
        pack = R.pack_of(root)
        tz = zone_of(pack)

        def see():
            return look(root, a.slug, R.to_time(now() if callable(now) else now) or R.utc_now(), tz, a.details)

        if a.json:
            print(json.dumps(document(see()), indent=1, ensure_ascii=False))
            return 0
        size = size_of(a, pack)
        if a.watch is not None:
            return watch(a.watch, see, size, root, a.slug)
        width, height = size()
        print("\n".join(draw(see(), width, None if a.details else height)))
        return 0
    except (Stop, R.Stop) as e:
        print(f"{NAME}: {e}", file=sys.stderr)
        return e.code
    except BrokenPipeError:  # the reader closed the pipe (| head): what it wanted is drawn
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0
    except Exception as e:  # noqa: BLE001 - one line and exit 3, never a traceback on the dashboard
        why = e.strerror if isinstance(e, OSError) and e.strerror else text(e)
        print(f"{NAME}: failed ({type(e).__name__}: {why})", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
