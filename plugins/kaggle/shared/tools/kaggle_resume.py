# rev. 3

"""kaggle_resume: where the work stands after a compaction, in about twenty short lines.

A master rewrites its notes before a compaction and saves a checkpoint. After the compaction it reads the notes and
runs this tool once. The tool says what changed in the run records and the research lines since the checkpoint,
what is at work and what is blocked. So the master reads no record, no log and no status JSON to find out where it
stands. The tool calls no model, no network and no other process.

    python3 <plugin-dir>/tools/kaggle_resume.py <slug> [show] [--page N] [--lines N] [--pins] [--root DIR]
    python3 <plugin-dir>/tools/kaggle_resume.py <slug> checkpoint [--root DIR]
    python3 <plugin-dir>/tools/kaggle_resume.py <slug> pin ID [PATH ...] [--root DIR]
    python3 <plugin-dir>/tools/kaggle_resume.py <slug> unpin ID ... [--root DIR]

What it reads

  <root>/__data/kaggle/<slug>/runs/*.json   the run records, through kaggle_runs.py beside this tool: see that tool
                                            for a record's fields
  <root>/reports/status.json                its block "research", list "lines": the research lines, read as
                                            kaggle_dash.py beside this tool reads them
  <root>/__data/kaggle/<slug>/resume.json   the checkpoint file, which this tool alone writes
  <pack>/.memory/config.json, else <pack>/defaults.json
                                            "owner.timezone"
  <pack>/housekeeping.json                  "linked_roots": the top-level entries of the root that are links to
                                            folders elsewhere, on another drive, say

<root> is the project root or task folder around the working directory, found as kaggle_runs.py finds it; --root
DIR names it instead, before or after the command. Times are shown in the owner's zone as the dashboard shows them
("9:55 pm" today, "Dec 21 9:55 pm" another day, a date without a time "Dec 21") and stored in UTC.

Commands (checkpoint, pin and unpin print one line)

  show [--page N] [--lines N] [--pins]
      The summary, and the default: the slug alone gives it. It writes nothing at all: no file, no lock, no
      folder. --lines N puts N items on a page (default 20, 5 at least), --page N shows that page, --pins adds
      the part PINNED.
          kaggle_resume.py <slug>
  checkpoint
      Saves the state of now as the new baseline: the fingerprint of each run record and of each research line.
      For when the master has read what the summary says and brought its notes up to date. Each pin that still
      holds is kept; each that does not is dropped and named. It is refused, and the old file stays, when the
      old checkpoint has runs and no record is found now: that is the wrong machine or folder.
          kaggle_resume.py <slug> checkpoint
      prints "Checkpoint saved 4:02 am: 323 runs, 11 research lines; 3 pinned results kept; dropped 1 that no
      longer holds (train-v7: its record changed)". The parts on pins only when there are any.
  pin ID [PATH ...]
      The master checked this run's result itself, by a fresh check, and wants to rely on that after a compaction
      for as long as nothing under it changes. The tool checks nothing about the result: it records what the
      master checked and notices later whether that is unchanged. The record must be done or failed. The files
      pinned are the record's evidence, when that text names a regular file inside the project (a path from the
      root, or an absolute path), and each PATH: a regular file, or a folder, which stands for every regular
      file under it. A relative PATH is taken from the working directory. A file is inside the project when its
      real path is under the root, or under a linked root that the pack declares: a name in "linked_roots" of
      <pack>/housekeeping.json that is one top-level entry of the root, a symlink to a folder that is not the
      root or a folder above it. Such a file is named from the link (__out/jobs/x/stdout), also when PATH names
      it where the link points, and the pin remembers where each link it went through pointed. Refused, with
      nothing written: a path outside the root and its declared linked roots, a symlink (a declared linked root
      itself is taken as its folder), a file that is not there, a folder with more than 200 files (name the
      files), a file over 100 MB (pin its manifest or its hash file instead), a file that changes while it is
      read (its size and its time are compared before and after), and a pin with no file at all. A pin replaces
      an older pin of that ID. With no checkpoint file yet it writes one that holds pins only.
          kaggle_resume.py <slug> pin train-v7 runs/v7/games
      prints "Pinned train-v7: its record and 3 files (ran yes, test pass, launch allowed)".
  unpin ID ...
      Removes those pins.
          kaggle_resume.py <slug> unpin train-v7
      prints "Unpinned train-v7", or "train-v7 was not pinned".

A pin holds while its record is there with the same fingerprint, each linked root it went through is declared and
points where it pointed, and every pinned file is where it was pinned, a regular file with the same sha256. Else
it is stale, with the first reason found: "its record is gone", "its record changed", "NAME points elsewhere now"
(a linked root that is no longer declared, or has another target), "PATH is not where it was pinned" (a folder
on the way to it was swapped for a link), "PATH is gone", "PATH changed", "PATH cannot be read".

The summary

A head, then the items in parts. A part has a one-word heading in capitals, printed only when the part has an item
on this page. An item is one line, indented two spaces; no line has more than 180 display cells, and a longer one
is cut with "...". A record or a research line is one item and stands in the first part it fits, in the order
below. Inside a part the items stand in that order, then by ID.

The head

  Since the checkpoint of TIME (AGE ago): N items, page P of Q. K of M pinned results hold.
      With a checkpoint. The last sentence only when there are pins.
  No checkpoint yet: open work and pending decisions only. Save one with "checkpoint" once your notes are current.
  N items, page P of Q. K of M pinned results hold.
      Without one: no file, or a file that holds pins only.
  Next answer: TRACK: WHAT, due TIME; depends on: TEXT
      The dashboard's line, when a research line says when its next result is due and that is not yet met.

DECIDE: what needs the master before anything else

  pin ID no longer holds (REASON): check it again before you rely on it
  ID was in the checkpoint and has no record now
  NAME.json is not JSON: fix or remove the file
      A file of the runs folder that is no record, as kaggle_runs.py names it.
  reports/status.json is not JSON: the research lines are not compared
      A status JSON that is not JSON or cannot be read: no line is then told as blocked, new, changed or gone.
  ID done and waits for a decision of the master: NEXT
      A record that is done or failed, needs the master or the owner and is not acked, whether or not it changed
      since the checkpoint. NEXT is its next step, else its result.
  ID failed, ran no, test none, launch n/a: RESULT
      A record that ended, is new or changed since the checkpoint and is a problem: it failed, its test is fail
      or its launch is held. With once true the line ends with "; it used up what it ran on".
  ID running past its deadline DEADLINE: WHAT
      An open record whose deadline has passed.

BLOCKED

  ID waits on TEXT, due DEADLINE
      A waiting record; "(not said)" for an empty waits_on, the due part only with a deadline.
  line TITLE is blocked: TEXT
      A research line whose state is blocked: its waits_on, else its next.what, else "see the status JSON".

WORKING

  ID running, phase P since TIME, due DEADLINE: WHAT (OWNER)
      The running records, the longest first. The phase and the due part only when the record has them.
  ID ready since TIME: WHAT (OWNER)

NEW: only with a checkpoint: what ended or moved since, and is no problem

  ID done, ran yes, test pass, launch allowed: RESULT
      A record that ended and is new or changed since the checkpoint; "no result recorded" without a result.
  ID cancelled: RESULT
      A cancelled one: its result without the "cancelled: " that kaggle_runs.py's cancel puts before the reason.
  line TITLE STATE, next by TIME: WHAT
      A research line that is new or changed since the checkpoint and is not blocked. A part that is empty is
      left out.
  line KEY is no longer listed

PINNED: only with --pins

  ID holds since TIME (3 files): ran yes, test pass, launch allowed: RESULT

When there is a later page the last line is "More: --page N". With no item at all the head is followed by one
line: "Nothing changed and nothing is open." with a checkpoint, "Nothing is open." without. Where the slug has no
folder under <root>/__data/kaggle, as a mistyped slug has none, that line is 'No records for "SLUG" under
__data/kaggle: check the slug.' instead, then "Found there: A, B." for the slug folders that are there: 5 names at
most, then "and N more". It is also said below items, which then come from the status JSON alone.

The checkpoint file, <root>/__data/kaggle/<slug>/resume.json. It is written whole (a temp file beside it, then a
rename), one writer at a time (a lock file in that folder):

  {"version": 1,
   "at": "2026-12-20T12:00:00Z" or null,    when `checkpoint` last ran; null: pins only, no checkpoint yet
   "runs": {"<id>": "<fingerprint>"},
   "lines": {"<key>": "<fingerprint>"},
   "pins": {"<id>": {"at": "2026-12-20T12:00:00Z", "record": "<fingerprint>",
                     "answers": "ran yes, test pass, launch allowed",
                     "result": "<the record's result on one line, 160 characters at most>",
                     "files": {"<path from the root, with />": "<sha256>"},
                     "roots": {"<linked root>": "<where it pointed>"}}}}

A pin has "roots" only when a file of it is under a linked root: those it went through, each with its target at
the time of the pin.

A record's fingerprint is the sha256 of its JSON (sorted keys) without updated_at and seen_at, and without a field
that holds what kaggle_runs.py writes where nothing was set (an empty text, null, needs none, measured or once
false). So an ack alone is no change: also the first one of a record from a script or an older version, which
fills in the fields the file lacks. A research line's key is its id, else its name; a line with neither has no key
and is left out. Its fingerprint is the sha256 of the JSON (sorted keys) of every line with that key, in order.
The answers leave out the one a record lacks.

Edges

  a file that is there and is no such document   every command stops with exit 3 and names the file: nothing is
                                                 guessed, nothing is overwritten
  a status JSON that is not JSON, or cannot be   `show` says so under DECIDE; `checkpoint` keeps the lines of the
  read                                           old checkpoint and says so
  no status JSON, or no research lines in it     there are no lines: those of the checkpoint are no longer listed
  no <pack>/housekeeping.json, one that is not   there is no linked root: only what is under the root is inside
  JSON, or a "linked_roots" that is no list      the project
  a page that does not exist                     exit 2: "page must be 1 to Q"

Exit codes: 0 done; 2 bad usage: no project or task folder, a page that does not exist, an ID that is no run ID, a
pin that is refused; 3 the tool failed: a folder or a file cannot be read, the checkpoint file is no checkpoint,
`checkpoint` found no record where the old checkpoint has some. An error is one line on stderr. A closed pipe
(| head) is no error. Stdlib only.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

NAME = "kaggle_resume"
TOOLS = Path(__file__).resolve().parent
RUNS_TOOL, DASH_TOOL = "kaggle_runs", "kaggle_dash"
# kaggle_runs.py and kaggle_dash.py, loaded by main: the records and the project's folders, the research lines
# and the times as the dashboard shows them
R = D = None
FILE = "resume.json"
VERSION = 1
# the pack's file that declares the linked roots, and its key: top-level entries of the root that are links to
# folders elsewhere
HOUSEKEEPING, LINKED_KEY = "housekeeping.json", "linked_roots"
EXIT_USAGE, EXIT_FAILED = 2, 3
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# no printed line has more display cells than this; a page has this many items, and the least --lines takes
WIDTH = 180
LINES, LINES_MIN = 20, 5
# a folder named to `pin` stands for this many files at most; a pinned file is no larger than this
FOLDER_MAX = 200
FILE_MAX = 100 * 2 ** 20
# a pin keeps this much of its record's result
RESULT_MAX = 160
# an item's end that is kept whole, a deadline or an owner, has this many cells at most
END_MAX = 40
# a slug with no folder is told this many of the slug folders that are there
NAMED_MAX = 5
# what a fingerprint leaves out: an ack alone is no change
UNPRINTED = ("updated_at", "seen_at")
# the states of a run that ended with its answers: one of these can wait for a decision, and can be pinned
ANSWERED = ("done", "failed")
USED_UP = "; it used up what it ran on"
NO_CHECKPOINT = ('No checkpoint yet: open work and pending decisions only. Save one with "checkpoint" once your '
                 "notes are current.")
NOTHING, NOTHING_OPEN = "Nothing changed and nothing is open.", "Nothing is open."
FAR = datetime.max.replace(tzinfo=timezone.utc)


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


def load_tool(name):
    """A tool module from this folder, loaded by path."""
    spec = importlib.util.spec_from_file_location(f"{NAME}_{name}", TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    # keep __pycache__ out of the plugin folder: `show` writes nothing
    sys.dont_write_bytecode = True
    spec.loader.exec_module(mod)
    return mod


# ---- text and time

def cut(s, width):
    """A text in `width` display cells at most: one that is longer ends with "..."."""
    return s if D.cells(s) <= width else D.take(s, width - 3).rstrip() + "..."


def item(text, tail=""):
    """One item's line: indented two spaces, WIDTH cells at most. The tail is kept whole: the text gives way."""
    return "  " + cut(D.text(text), WIDTH - 2 - D.cells(tail)) + tail


def told(head, rest):
    return f"{head}: {rest}" if rest else head


def stamp(t, now, tz):
    """A time of a record for a line, in the owner's zone."""
    return D.stamp(t, now, tz).replace(D.GLUE, " ")


def shown(v, now, tz):
    """A date or time as a file has it for a line, in the owner's zone; other text as it is."""
    return D.shown(v, now, tz).replace(D.GLUE, " ")


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest(path):
    """The sha256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest()


# ---- records, lines and fingerprints

def scan(folder):
    """(records by ID, files that are no record) of a runs folder, as kaggle_runs.py's scan gives them."""
    try:
        records, bad = R.scan(folder)
    except OSError as e:
        raise Stop(EXIT_FAILED, f"cannot read the run records in {R.rel(folder)}: "
                   f"{e.strerror or type(e).__name__}") from None
    return sorted(records, key=lambda r: r["id"]), bad


def fingerprint(rec):
    """A record's fingerprint: the sha256 of its JSON (sorted keys) without updated_at and seen_at, and without a
    field that holds what kaggle_runs.py writes where nothing was set. So an ack alone is no change: also the
    first one of a record from a script or an older version, which fills in the fields the file lacks."""
    def unset(key, value):
        empty = R.DEFAULTS.get(key)
        return key in R.FIELDS and type(value) is type(empty) and value == empty

    return sha(json.dumps({k: v for k, v in rec.items() if k not in UNPRINTED and not unset(k, v)}, sort_keys=True))


def line_key(x):
    """A research line's key: its id, else its name, as the dashboard reads them; "" for a line with neither."""
    return D.text(x.get("id")) or D.text(x.get("name"))


def line_prints(lines):
    """{key: fingerprint} of the research lines; a line with no key is left out."""
    by_key = {}
    for x in lines:
        if line_key(x):
            by_key.setdefault(line_key(x), []).append(x)
    return {key: sha(json.dumps(group, sort_keys=True)) for key, group in by_key.items()}


def lines_of(root):
    """(the research lines, a note when the status JSON is there and gives none because it is broken, else
    None)."""
    lines, note, _changed = D.read_lines(root)
    return lines, None if note in (None, D.NO_LINES) else note


def answers(rec):
    """A record's three answers as text: "ran yes, test pass, launch allowed"; one it lacks is left out."""
    ran = "ran yes" if rec.get("ran") is True else "ran no" if rec.get("ran") is False else ""
    return ", ".join(x for x in (ran, *(f"{k} {D.text(rec.get(k))}" if D.text(rec.get(k)) else ""
                                        for k in ("test", "launch"))) if x)


# ---- the checkpoint file

def checkpoint_path(root, slug):
    return R.runs_dir(root, slug).parent / FILE


def is_checkpoint(doc):
    """Whether a document has the shape of the checkpoint file."""
    def texts(d):
        return isinstance(d, dict) and all(isinstance(v, str) for v in d.values())

    if not isinstance(doc, dict) or type(doc.get("version")) is not int or doc["version"] != VERSION:
        return False
    if "at" not in doc or not (doc["at"] is None or (isinstance(doc["at"], str) and R.to_time(doc["at"]))):
        return False
    if not texts(doc.get("runs")) or not texts(doc.get("lines")) or not isinstance(doc.get("pins"), dict):
        return False
    return all(isinstance(p, dict) and isinstance(p.get("record"), str) and texts(p.get("files"))
               and ("roots" not in p or texts(p["roots"])) for p in doc["pins"].values())


def read_checkpoint(path):
    """The checkpoint file as a dict, or None when there is none. A file that is no checkpoint stops the command:
    nothing is guessed, nothing is overwritten."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except OSError as e:
        raise Stop(EXIT_FAILED, f"cannot read {R.rel(path)}: {e.strerror or type(e).__name__}") from None
    except ValueError:  # bad JSON, or bytes that are no UTF-8
        doc = None
    if not is_checkpoint(doc):
        raise Stop(EXIT_FAILED, f"{R.rel(path)} is no checkpoint of this tool: fix it, or remove it to start anew")
    return doc


def write_checkpoint(path, doc):
    out = {"version": VERSION, "at": doc["at"], **{k: dict(sorted(doc[k].items())) for k in ("runs", "lines", "pins")}}
    R.write_atomic(path, json.dumps(out, indent=1, ensure_ascii=False) + "\n")


def stale(root, links, rid, pin, prints):
    """Why a pin no longer holds, the first reason found; None while it holds. links: the linked roots of now;
    prints: {id: fingerprint} of the records of now."""
    if rid not in prints:
        return "its record is gone"
    if prints[rid] != pin["record"]:
        return "its record changed"
    roots = pin.get("roots") or {}
    for name, target in sorted(roots.items()):
        # no longer declared, or no longer the link it was: one reason for both
        if links.get(name) != target:
            return f"{D.text(name)} points elsewhere now"
    for name, value in sorted(pin["files"].items()):
        first, _slash, rest = name.partition("/")
        # where it was pinned: under the root, or under the target its linked root had
        was = os.path.join(roots[first], rest) if first in roots else os.path.join(root, name)
        try:
            # the real path of its folder: a folder on the way that was swapped for a link leads elsewhere. A file
            # that is a link itself is no regular file, and reads as changed below
            if os.path.join(os.path.realpath(Path(root, name).parent), Path(name).name) != was:
                return f"{D.text(name)} is not where it was pinned"
            st = os.lstat(Path(root, name))
            # a file over the limit was not pinned as it is now: it is not read
            if not stat.S_ISREG(st.st_mode) or st.st_size > FILE_MAX or digest(Path(root, name)) != value:
                return f"{D.text(name)} changed"
        except (FileNotFoundError, NotADirectoryError):
            return f"{D.text(name)} is gone"
        except (OSError, ValueError):
            return f"{D.text(name)} cannot be read"
    return None


# ---- the files of a pin

def linked_roots(root):
    """{name: target} of the linked roots the pack declares: the names in "linked_roots" of its housekeeping.json
    that are one top-level entry of the root, a symlink to a folder that is not the root or a folder above it (a
    link to / or to a parent would put everything inside). The target is the link's real path. No pack, no file,
    bad JSON or another shape: none, with no word."""
    pack = R.pack_of(root)
    doc = R.read_json(pack / HOUSEKEEPING) if pack else None
    names = doc.get(LINKED_KEY) if isinstance(doc, dict) else None
    out = {}
    for name in names if isinstance(names, list) else ():
        if not isinstance(name, str) or not name or "/" in name or os.sep in name or name in (".", ".."):
            continue
        try:
            target = Path(os.path.realpath(Path(root, name)))
            if os.path.islink(Path(root, name)) and target.is_dir() and target != root and target not in root.parents:
                out[name] = str(target)
        except (OSError, ValueError):
            continue
    return out


def place(root, links, path):
    """(a file's place in the project, with /, the linked root it is under or None), by its real path: its path
    from the root, else the linked root's name and its path from that link's target. (None, None) for a path
    outside the root and the linked roots: also one that leaves a linked root through a link inside it."""
    real = Path(os.path.realpath(path))
    try:
        return real.relative_to(root).as_posix(), None
    except ValueError:
        pass
    # of two linked roots, one inside the other, the inner one names the file
    for name, target in sorted(links.items(), key=lambda x: (-len(Path(x[1]).parts), x[0])):
        try:
            return (Path(name) / real.relative_to(target)).as_posix(), name
        except ValueError:
            continue
    return None, None


def outside(root, text):
    """The refusal of a path that has no place in the project."""
    pack = R.pack_of(root)
    return Stop(EXIT_USAGE, f"{text} is outside the project root {root} and its declared linked roots "
                f'("{LINKED_KEY}" in {R.rel(pack) if pack else "<pack>"}/{HOUSEKEEPING})')


def evidence_file(root, links, rec):
    """A record's evidence as a file to pin: its real path when the text names a regular file inside the project,
    from the root or by an absolute path; else None."""
    text = D.text(rec.get("evidence"))
    try:
        path = Path(root, text)
        if not text or os.path.islink(path) or place(root, links, path)[0] is None:
            return None
        real = Path(os.path.realpath(path))
        return real if stat.S_ISREG(os.lstat(real).st_mode) else None
    except (OSError, ValueError):
        return None


def named(root, links, text):
    """The files a PATH of `pin` stands for, as real paths: a regular file itself, a folder every regular file
    under it. A relative path is taken from the working directory."""
    path = os.path.abspath(text)
    if not os.path.lexists(path):
        raise Stop(EXIT_USAGE, f"{text} is not there")
    # a link is refused, but a declared linked root itself: that is its folder
    if os.path.islink(path) and not (os.path.basename(path) in links
                                     and os.path.realpath(os.path.dirname(path)) == str(root)):
        raise Stop(EXIT_USAGE, f"{text} is a symlink: name the file itself")
    if place(root, links, path)[0] is None:
        raise outside(root, text)
    real = Path(os.path.realpath(path))
    mode = os.lstat(real).st_mode
    if stat.S_ISREG(mode):
        return [real]
    if not stat.S_ISDIR(mode):
        raise Stop(EXIT_USAGE, f"{text} is no file and no folder")
    found = []

    def fail(e):
        raise e

    for top, folders, names in os.walk(real, onerror=fail):
        folders.sort()
        for name in sorted(names):
            if stat.S_ISREG(os.lstat(Path(top, name)).st_mode):
                found.append(Path(top, name))
                if len(found) > FOLDER_MAX:
                    raise Stop(EXIT_USAGE, f"{text} has more than {FOLDER_MAX} files: name the files")
    return found


def hashed(root, links, paths):
    """({a file's place: sha256} of the files of a pin, the linked roots they are under). A file with no place in
    the project, one too large and one that changes while it is read are refused: its size and its time are
    compared before and after."""
    out, used = {}, set()
    for path in sorted(set(paths)):
        name, link = place(root, links, path)
        if name is None:
            raise outside(root, path)
        used.update([link] if link else [])
        before = os.lstat(path)
        if before.st_size > FILE_MAX:
            raise Stop(EXIT_USAGE, f"{name} is over {FILE_MAX // 2 ** 20} MB: pin its manifest or its hash file "
                       "instead")
        out[name] = digest(path)
        after = os.lstat(path)
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise Stop(EXIT_USAGE, f"{name} changed while it was read: pin it once it is whole")
    return dict(sorted(out.items())), used


# ---- the summary

def parts_of(records, bad, lines, note, cp, prints, why, now, tz, with_pins):
    """The parts of the summary: [(heading, the lines of its items)]. prints: {id: fingerprint} of the records;
    why: {a pin's ID: why it is stale, or None}."""
    based = bool(cp and cp["at"])
    was_runs, was_lines = (cp["runs"], cp["lines"]) if based else ({}, {})
    now_lines = line_prints(lines)
    # new or changed since the checkpoint
    moved = {rid for rid, value in prints.items() if based and was_runs.get(rid) != value}
    tracks = sorted(((line_key(x), D.track_of(x)) for x in lines if line_key(x)), key=lambda x: x[0])
    placed = set()

    def of(test):
        """The records that pass the test and stand in no part yet, by ID: they stand in this one."""
        found = [r for r in records if r["id"] not in placed and test(r)]
        placed.update(r["id"] for r in found)
        return found

    def text(r, key):
        return D.text(r.get(key))

    def due(r):
        return cut(shown(r.get("deadline"), now, tz), END_MAX)

    def since(r):
        t = R.since_time(r)
        return f" since {stamp(t, now, tz)}" if t else ""

    def who(r):
        return f" ({cut(text(r, 'owner'), END_MAX) or '?'})"

    decide = [item(f"pin {rid} no longer holds ({reason}): check it again before you rely on it")
              for rid, reason in sorted(why.items()) if reason]
    decide += [item(f"{rid} was in the checkpoint and has no record now")
               for rid in sorted(set(was_runs) - set(prints))]
    decide += [item(f"{R.one_line(stem, 80)}.json {wrong}: fix or remove the file") for stem, wrong in bad]
    if note:
        decide.append(item(f"{note}: the research lines are not compared"))
    for r in of(lambda r: r["state"] in ANSWERED and r.get("needs") in ("master", "owner") and R.acked_at(r) is None):
        decide.append(item(f"{r['id']} {r['state']} and waits for a decision of the {r['needs']}: "
                           f"{text(r, 'next') or text(r, 'result') or 'no next step recorded'}"))
    for r in of(lambda r: r["id"] in moved and r["state"] in R.ENDED
                and (r["state"] == "failed" or r.get("test") == "fail" or r.get("launch") == "held")):
        decide.append(item(told(", ".join(x for x in (f"{r['id']} {r['state']}", answers(r)) if x),
                                text(r, "result") or "no result recorded"), USED_UP if r.get("once") is True else ""))
    for r in of(lambda r: r["state"] in R.OPEN and (R.deadline_end(r.get("deadline")) or FAR) <= now):
        decide.append(item(told(f"{r['id']} {r['state']} past its deadline {due(r)}", text(r, "what"))))

    blocked = [item(f"{r['id']} waits on {text(r, 'waits_on') or '(not said)'}", f", due {due(r)}" if due(r) else "")
               for r in of(lambda r: r["state"] == "waiting")]
    blocked += [item(f"line {t['title']} is blocked: "
                     f"{t['waits_on'] or t['next']['what'] or 'see the status JSON'}")
                for _key, t in tracks if t["state"] == "blocked"]

    working = []
    for r in sorted(of(lambda r: r["state"] == "running"), key=lambda r: R.since_time(r) or FAR):
        phase = f", phase {text(r, 'phase')}" if text(r, "phase") else ""
        working.append(item(told(f"{r['id']} running{phase}{since(r)}" + (f", due {due(r)}" if due(r) else ""),
                                 text(r, "what")), who(r)))
    working += [item(told(f"{r['id']} ready{since(r)}", text(r, "what")), who(r))
                for r in of(lambda r: r["state"] == "ready")]

    new = []
    # every open record stands in a part by now: these ended
    for r in of(lambda r: r["id"] in moved):
        result = text(r, "result")
        if r["state"] == "cancelled":
            # `cancel` writes its reason into the result as "cancelled: TEXT"
            new.append(item(told(f"{r['id']} cancelled", result.removeprefix("cancelled: ") or "no result recorded")))
        else:
            new.append(item(told(", ".join(x for x in (f"{r['id']} {r['state']}", answers(r)) if x),
                                 result or "no result recorded")))
    if based and not note:
        for key, t in tracks:
            if t["state"] != "blocked" and was_lines.get(key) != now_lines[key]:
                by = shown(t["next"]["by"], now, tz)
                new.append(item(told(" ".join(x for x in (f"line {t['title']}", t["state"]) if x)
                                     + (f", next by {by}" if by else ""), t["next"]["what"])))
        new += [item(f"line {key} is no longer listed") for key in sorted(set(was_lines) - set(now_lines))]

    parts = [("DECIDE", decide), ("BLOCKED", blocked), ("WORKING", working), ("NEW", new)]
    if with_pins:
        pinned = []
        for rid, reason in sorted(why.items()):
            if reason is None:
                pin = cp["pins"][rid]
                head = (f"{rid} holds since {stamp(R.to_time(pin.get('at')), now, tz)} "
                        f"({R.plural(len(pin['files']), 'file')})")
                pinned.append(item(told(told(head, D.text(pin.get("answers"))), D.text(pin.get("result")))))
        parts.append(("PINNED", pinned))
    return parts


def no_records(store):
    """The line for a slug whose folder is not there, in place of "Nothing is open.": a mistyped slug has none, and
    a new project with no run yet may have none. It names the slug folders that are there, NAMED_MAX at most."""
    try:
        found = sorted(p.name for p in store.parent.iterdir() if SLUG_RE.fullmatch(p.name) and p.is_dir())
    except OSError:
        found = []
    more = f" and {len(found) - NAMED_MAX} more" if len(found) > NAMED_MAX else ""
    return cut(D.text(f'No records for "{store.name}" under {R.rel(store.parent)}: check the slug.'
                      + (f" Found there: {', '.join(found[:NAMED_MAX])}{more}." if found else "")), WIDTH)


def cmd_show(a, root, now, tz):
    cp = read_checkpoint(checkpoint_path(root, a.slug))
    records, bad = scan(R.runs_dir(root, a.slug))
    lines, note = lines_of(root)
    pins = cp["pins"] if cp else {}
    prints = {r["id"]: fingerprint(r) for r in records}
    links = linked_roots(root) if pins else {}
    why = {rid: stale(root, links, rid, pin, prints) for rid, pin in pins.items()}
    parts = parts_of(records, bad, lines, note, cp, prints, why, now, tz, a.pins)
    items = [(heading, line) for heading, part in parts for line in part]
    pages = max(1, -(-len(items) // a.lines))
    if not 1 <= a.page <= pages:
        raise Stop(EXIT_USAGE, f"page must be 1 to {pages}")
    count = f"{R.plural(len(items), 'item')}, page {a.page} of {pages}."
    if pins:
        count += (f" {sum(1 for reason in why.values() if reason is None)} of "
                  f"{R.plural(len(pins), 'pinned result')} hold{'s' if len(pins) == 1 else ''}.")
    if cp and cp["at"]:
        at = R.to_time(cp["at"])
        out = [f"Since the checkpoint of {stamp(at, now, tz)} ({R.age((now - at).total_seconds())} ago): {count}"]
    else:
        out = [NO_CHECKPOINT, count]
    view = D.look(root, a.slug, now, tz, False)
    if view["next"]:
        out.append(cut(D.next_answer(view).replace(D.GLUE, " "), WIDTH))
    heading = None
    for name, line in items[(a.page - 1) * a.lines:a.page * a.lines]:
        if name != heading:
            heading = name
            out.append(name)
        out.append(line)
    store = checkpoint_path(root, a.slug).parent
    if not store.is_dir():
        # also below items: a line of the status JSON is the project's, whatever the slug
        out.append(no_records(store))
    elif not items:
        out.append(NOTHING if cp and cp["at"] else NOTHING_OPEN)
    if a.page < pages:
        out.append(f"More: --page {a.page + 1}")
    print("\n".join(out))
    return 0


# ---- the commands that write

def cmd_checkpoint(a, root, now, tz):
    path = checkpoint_path(root, a.slug)
    folder = R.runs_dir(root, a.slug)
    read_checkpoint(path)  # a file that is no checkpoint stops it before the lock makes a folder
    with R.locked(path.parent):
        old = read_checkpoint(path)
        records, _bad = scan(folder)
        lines, note = lines_of(root)
        if old and old["runs"] and not records:
            raise Stop(EXIT_FAILED, f"no run record in {R.rel(folder)}, and the checkpoint has {len(old['runs'])}: "
                       f"is this the right machine and folder? Remove {R.rel(path)} to start anew")
        prints = {r["id"]: fingerprint(r) for r in records}
        links = linked_roots(root)
        kept, dropped = {}, []
        for rid, pin in sorted(old["pins"].items() if old else ()):
            reason = stale(root, links, rid, pin, prints)
            if reason:
                dropped.append(f"{rid}: {reason}")
            else:
                kept[rid] = pin
        # a status JSON that is broken says nothing about the lines: those of the old checkpoint stay
        doc = {"at": R.iso(now), "runs": prints, "pins": kept,
               "lines": (old["lines"] if old else {}) if note else line_prints(lines)}
        write_checkpoint(path, doc)
    text = (f"Checkpoint saved {stamp(now, now, tz)}: {R.plural(len(prints), 'run')}, "
            f"{R.plural(len(doc['lines']), 'research line')}")
    if kept:
        text += f"; {R.plural(len(kept), 'pinned result')} kept"
    if dropped:
        text += (f"; dropped {len(dropped)} that no longer hold{'s' if len(dropped) == 1 else ''} "
                 f"({'; '.join(dropped)})")
    if note:
        text += f"; {note}: the research lines of the old checkpoint are kept"
    print(D.text(text))
    return 0


def cmd_pin(a, root, now, _tz):
    rid = R.run_id(a.id)
    path = checkpoint_path(root, a.slug)
    folder = R.runs_dir(root, a.slug)
    read_checkpoint(path)  # a file that is no checkpoint stops it before a file is read
    records, bad = scan(folder)
    rec = next((r for r in records if r["id"] == rid), None)
    if rec is None:
        wrong = dict(bad).get(rid)
        raise Stop(EXIT_USAGE, f"{rid}.json {wrong}: fix or remove the file" if wrong else
                   f"no run record {rid} in {R.rel(folder)}")
    if rec["state"] not in ANSWERED:
        raise Stop(EXIT_USAGE, f"{rid} is {rec['state']}: only a run that is done or failed has a result to pin")
    # every refusal comes before the lock: a pin that is refused writes nothing
    links = linked_roots(root)
    try:
        evidence = evidence_file(root, links, rec)
        paths = ([evidence] if evidence else []) + [f for text in a.paths for f in named(root, links, text)]
        if not paths:
            raise Stop(EXIT_USAGE, "a result with no file to pin cannot be reused: name its evidence")
        files, used = hashed(root, links, paths)
    except OSError as e:
        raise Stop(EXIT_FAILED, f"cannot read {R.rel(e.filename) if e.filename else 'a file to pin'}: "
                   f"{e.strerror or type(e).__name__}") from None
    pin = {"at": R.iso(now), "record": fingerprint(rec), "answers": answers(rec),
           "result": R.one_line(D.text(rec.get("result")), RESULT_MAX), "files": files}
    if used:
        # where each link it went through points now: a pin does not hold once one points elsewhere
        pin["roots"] = {name: links[name] for name in sorted(used)}
    with R.locked(path.parent):
        cp = read_checkpoint(path) or {"at": None, "runs": {}, "lines": {}, "pins": {}}
        cp["pins"][rid] = pin
        write_checkpoint(path, cp)
    print(f"Pinned {rid}: its record and {R.plural(len(files), 'file')}"
          + (f" ({pin['answers']})" if pin["answers"] else ""))
    return 0


def cmd_unpin(a, root, _now, _tz):
    ids = list(dict.fromkeys(R.run_id(x) for x in a.ids))
    path = checkpoint_path(root, a.slug)
    gone = []
    if read_checkpoint(path):
        with R.locked(path.parent):
            cp = read_checkpoint(path)
            gone = [rid for rid in ids if cp and cp["pins"].pop(rid, None) is not None]
            if gone:
                write_checkpoint(path, cp)
    rest = [rid for rid in ids if rid not in gone]
    said = [f"Unpinned {', '.join(gone)}"] if gone else []
    if rest:
        said.append(f"{', '.join(rest)} {'was' if len(rest) == 1 else 'were'} not pinned")
    print("; ".join(said))
    return 0


COMMANDS = {"show": cmd_show, "checkpoint": cmd_checkpoint, "pin": cmd_pin, "unpin": cmd_unpin}


# ---- the command

def parse(argv):
    def lines(s):
        try:
            v = int(s)
        except ValueError:
            v = 0
        if v < LINES_MIN:
            raise argparse.ArgumentTypeError(f"not a number of items, {LINES_MIN} or more: {s!r}")
        return v

    def paged(s, default):
        s.add_argument("--page", type=int, metavar="N", default=default, help="the page to show (default 1)")
        s.add_argument("--lines", type=lines, metavar="N", default=default,
                       help=f"the items on a page (default {LINES}, {LINES_MIN} at least)")
        s.add_argument("--pins", action="store_true", default=default or False,
                       help="add the part PINNED: the pinned results that hold")

    p = argparse.ArgumentParser(prog="kaggle_resume.py", description="Where the work stands after a compaction: "
                                "what changed in the run records and the research lines since the checkpoint, what "
                                "is at work and what is blocked. The slug alone gives the summary, which writes "
                                "nothing.")
    p.add_argument("slug", help="competition slug")
    p.add_argument("--root", metavar="DIR", help="the project root (default: found from the working directory)")
    paged(p, None)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", metavar="DIR", default=argparse.SUPPRESS,
                        help="the project root (default: found from the working directory)")
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")

    def command(name, text):
        return sub.add_parser(name, parents=[common], help=text, description=text[0].upper() + text[1:] + ".")

    paged(command("show", "the summary (the default)"), argparse.SUPPRESS)
    command("checkpoint", "save the state of now as the new baseline")
    s = command("pin", "rely on a result you checked for as long as its record and its files stay as they are")
    s.add_argument("id", metavar="ID", help="the run's ID")
    s.add_argument("paths", nargs="*", metavar="PATH", help="a file, or a folder for every file under it, to pin "
                   "besides the record's evidence")
    s = command("unpin", "remove pins")
    s.add_argument("ids", nargs="+", metavar="ID", help="the runs whose pins go")
    a = p.parse_args(argv)
    if not SLUG_RE.fullmatch(a.slug):
        p.error(f"not a competition slug: {a.slug!r}")
    a.cmd = a.cmd or "show"
    if a.cmd != "show" and (a.page is not None or a.lines is not None or a.pins):
        p.error("--page, --lines and --pins go with show")
    a.page, a.lines = 1 if a.page is None else a.page, a.lines or LINES
    return a


def main(argv=None, now=None):
    """now: the clock of a test: a time, or a function that gives one."""
    global R, D
    a = parse(argv)
    try:
        R = R or load_tool(RUNS_TOOL)
        D = D or load_tool(DASH_TOOL)
        D.R = R
    except Exception as e:  # noqa: BLE001 - without the two tools beside it there is nothing to say
        print(f"{NAME}: cannot load {RUNS_TOOL}.py and {DASH_TOOL}.py beside this tool ({type(e).__name__}: {e})",
              file=sys.stderr)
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
        tz = D.zone_of(R.pack_of(root))
        code = COMMANDS[a.cmd](a, root, R.to_time(now() if callable(now) else now) or R.utc_now(), tz)
        sys.stdout.flush()
        return code
    except (Stop, R.Stop, D.Stop) as e:
        print(f"{NAME}: {e}", file=sys.stderr)
        return e.code
    except BrokenPipeError:  # the reader closed the pipe (| head): what it wanted is said
        try:
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except (OSError, ValueError):
            pass
        return 0
    except Exception as e:  # noqa: BLE001 - one line and exit 3, never a traceback
        wrong = e.strerror if isinstance(e, OSError) and e.strerror else R.one_line(e)
        print(f"{NAME}: failed ({type(e).__name__}: {wrong})", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
