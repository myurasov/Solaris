# rev. 2

"""kaggle_runs: one record per run, and the runs that need somebody.

A run is a piece of work that takes a while and that somebody waits for: a training run, a build, a review, a
test, done by a job, a worker or a script. Each run has one record, a small JSON file. Whoever plans or starts
the run makes the record; whoever does the run writes into it how it went. Then nobody asks in a chat what runs
where, and no worker waits for a reply: it saves its result in its record and goes on with the next approved
step. `check` names only the records that need somebody (the exceptions below), so it is fit to be the check of
an autocode wake: no exception, no turn.

    python3 <plugin-dir>/tools/kaggle_runs.py <slug> COMMAND ... [--root DIR]

The records are <root>/__data/kaggle/<slug>/runs/<id>.json. <root> is the project root or task folder around the
working directory, found as the other tools find it; --root DIR names it instead, before or after the command.
An ID is the file's name without .json: a lowercase letter or digit, then up to 63 of lowercase letters, digits,
. _ and - (train-v7-seed2, review.0412). Each write is whole (a temp file beside the record, then a rename) and
one writer works at a time (a lock file in the folder), so a reader never sees half a record and two writers
lose nothing.

A record's fields

  id               the file's name without .json
  what             one sentence: what this run does
  line             the research line or work track it serves (optional)
  owner            who works on it: a job's name, a worker, "dispatcher", "master"
  where            the machine (optional)
  input            the version of what it runs on: a build name and hash, a checkpoint (optional)
  run              the autocode run that does it: the agent ID of the job's run; empty when the work is not a
                   job's run
  model, effort    the model and the effort the run works on (optional)
  state            ready (it may start and nobody started it), running, waiting (on what waits_on names), done
                   (the command ran to its end), failed (it did not), cancelled. The first three are open
  phase            what an open run is doing now, in one word: building, running, testing, review, fixing and
                   fixed are the known ones, and any other text on one line is kept (optional). done and cancel
                   empty it
  waits_on         what it waits on and who owns that; required while waiting
  ready_at, started_at, first_result_at, first_measured_at, ended_at, updated_at
                   stamped by the tool: when the run was recorded, first started, gave its first result, gave
                   its first result with --measured (the first real measurement), ended, and when the record
                   last changed
  deadline         when its result is due: a time, or a date (through that day, UTC) (optional)
  ran              true, false or null: did the command run to its end
  test             pass, fail, none or null: did its own check pass (none: it has no check)
  launch           allowed, held, n/a or null: may the step that depends on it start
  result           one or two sentences, with the number
  evidence         a path
  next             the next approved step
  needs            none, master or owner: who must decide before next
  measured         true when result is a real measurement of its research line: a number on real data or a real
                   scorer; not a build, a smoke test or a check on made-up data
  once             true when the run uses up something that cannot be used again: a sealed data split, fresh
                   starts, a submission slot. Default false
  seen_at          when an exception of this record was handled (ack)

"Did it run", "did its check pass" and "may the next step start" are three fields on purpose: a command that
ended well with a check that said no is ran true, test fail, launch held. Times are UTC, written as
2026-12-19T18:30:00Z. Text is kept on one line. A field this tool does not know stays in the file as it is.

Commands (each prints one line; every write stamps updated_at)

  new ID --what TEXT --owner TEXT [--line TEXT] [--where TEXT] [--input TEXT] [--deadline TIME]
         [--state ready|running] [--phase TEXT] [--once]
      A new record: ready, or running with --state running. Stamps ready_at, and started_at when running. An ID
      that is taken is refused: a new run gets a new ID. TIME is an ISO time (2026-12-20T18:00:00Z; no zone
      means UTC), an ISO date (2026-12-20: through that day, UTC) or a span from now (45m, 6h, 2d). --once
      marks a run that uses up what it runs on.
          kaggle_runs.py <slug> new train-v7 --what "Train v7 on the full set" --owner worker-2 \\
              --line "wider net" --where gpu-box --input "build v7 3f9c2a1" --deadline 6h
  start ID [--where TEXT] [--run TEXT] [--model TEXT] [--effort TEXT] [--phase TEXT]
      running; stamps started_at the first time, and sets what is given. A waiting run goes on, and its
      waits_on is emptied. Called by a job's run of autocode, it also records who runs it: when --run is not
      given and the record has no run yet, run, model and effort are filled from `autocode me --json` (the
      agent's id, model and effort; a job's run is an agent whose description starts with "run of job"), and
      what is given wins over that. This is best effort: outside an autocode session (no AUTOCODE_SESSION in
      the environment), in a session that is no job's run, or when the command fails or does not answer in 5
      seconds, nothing is said and the fields stay as they are. KAGGLE_RUNS_AUTOCODE names another command to
      run in place of `autocode` (the tests; a .py file runs under this Python); the value off skips the call.
          kaggle_runs.py <slug> start train-v7 --where gpu-box --phase building
  wait ID --on TEXT
      waiting, with what it waits on and who owns that.
          kaggle_runs.py <slug> wait train-v7 --on "the GPU that eval-v6 holds (worker-1)"
  result ID TEXT [--evidence PATH] [--measured]
      A result while the run goes on; stamps first_result_at the first time, and first_measured_at the first
      time it comes with --measured. The state stays.
          kaggle_runs.py <slug> result train-v7 "epoch 3: 0.812 on the holdout, base 0.800" --measured
  done ID --ran yes|no --test pass|fail|none --launch allowed|held|n/a [--result TEXT] [--evidence PATH]
          [--next TEXT] [--needs none|master|owner] [--measured]
      The end: done when it ran, else failed; stamps ended_at, first_result_at when this result is the first,
      and first_measured_at when --measured comes for the first time; the phase is emptied. A worker's brief
      ends with this command. It is taken in any state, so a result is never lost; on a record that is done or
      failed it corrects the three answers and keeps ended_at.
          kaggle_runs.py <slug> done train-v7 --ran yes --test fail --launch held \\
              --result "0.795 on the holdout, base 0.800: no gain" --evidence runs/v7/eval.json \\
              --next "drop the wider net" --needs master --measured
  cancel ID --why TEXT
      cancelled; stamps ended_at, and the phase is emptied. The reason goes into result as "cancelled: TEXT",
      after a result that is there.
          kaggle_runs.py <slug> cancel train-v7 --why "v8 replaces it"
  set ID KEY=VALUE ...
      Change fields: what, line, owner, where, input, run, model, effort, phase, waits_on, result, evidence,
      next (text; KEY= empties it), deadline (a TIME as for new; deadline= removes it), test, launch, needs
      (their values), measured, once (yes or no). The state, ran and the times are not set here: the commands
      above stamp them. All the pairs are checked before anything is written.
          kaggle_runs.py <slug> set train-v7 deadline=2d next="train v8" needs=none phase=testing
  show ID [--json]
      The record as a short receipt, for a reader who decides on it. The first line is the record's path from
      the project root. Then one line, "name: value", for each of these that has a value: what, line, owner,
      where, input, ran by (the run, "model M", "effort E"), state (with "phase P" and "waits on W"), the times
      by their names (recorded, started, first result, first real measurement, ended), answers ("ran yes, test
      fail, launch held"), result, evidence, next, needs (master or owner), once ("yes: it uses up what it runs
      on"). Nothing is cut and nothing is written. --json prints the record as the file has it, with its id
      and its state as the tool reads it; a field the file does not have is not added.
          kaggle_runs.py <slug> show train-v7
  list [--all] [--json]
      The open records as a table: id, line, owner, where, state, since (how long it has been in its state:
      ready from ready_at, running from started_at, waiting from its last change, an ended one from ended_at),
      due (the deadline, UTC, with "passed" on an open record), and what it waits on or, when it does not wait,
      its next step. Running first, then waiting, then ready, the longest first. --all adds the newest 50 that
      ended. A file that is no record is named under the table. The last line is the three clocks, as medians
      over the runs of the last 7 days: "ready to start: median 4 min (12 runs); start to first result: median
      38 min (9 runs); start to first real measurement: median 52 min (3 runs)", or "no clocks yet". Ready to
      start counts the runs that started in those days after a time as ready (a run recorded as running from
      its first second had no wait to count); start to first result counts those whose first result came in
      those days, and start to first real measurement those whose first_measured_at did: a first technical
      check and a first real measurement are two clocks. --json prints one document: {"at", "runs": [the
      records shown], "bad": [{"id", "why"}], "clocks": {"ready_to_start": {"median_minutes", "runs"} or null,
      "start_to_first_result": the same, "start_to_first_measurement": the same}}.
  check [--ready-minutes N]
      Prints the exceptions, one line each, and exits 0. With none it prints one line that says so and exits 1.
      As a wake's check: exit 0 starts a turn with those lines, exit 1 starts none.
  ack ID ... [--ready-minutes N], or ack --all
      The exception was handled: stamps seen_at (and updated_at, the same instant) on each record named, or
      with --all on every record that has an exception now. An ack silences what was true when it was given:
      the record gives none of those exceptions until it changes again, and any later write makes updated_at
      newer than seen_at. What comes with time after the ack is still told, though nobody changed the record: a
      deadline that passes after it, and the ready limit reached after it. An ack given after that moment
      silences these too. A record with no exception now is not stamped. A file that is no record cannot be
      acked: fix or remove it.

Exceptions: what `check` prints and the hourly pass flags. An ack silences what was true when it was given: a
record whose seen_at is at or after its updated_at gives no exception of the kinds 1, 2, 3 and 6, and one of the
kinds 4 and 5 only when its moment came after seen_at (4: the deadline passed after it; 5: ready_at plus the
limit was reached after it). The texts name limits and dates, never ages, so they stay the same while the
records do.

  1  failed, or done with test fail or launch held:
       "ID failed: RESULT; next: NEXT", "ID ran and its check said no: RESULT; next: NEXT", "ID is done and its
       next step is held: RESULT; next: NEXT". A record with once true that failed, or is done with test fail,
       ends the text with "; it used up what it ran on: reconcile before any second try"
  2  done or failed with needs master or owner:
       "ID is done and waits for a decision of the master: NEXT" (or "ID failed and waits ...")
  3  done with measured true: "ID brought a result: RESULT" (a verified result reaches the master)
  4  a deadline that passed while the record is ready, running or waiting:
       "ID is running past its deadline 2026-12-20T18:00:00Z"
  5  ready for longer than N minutes, counted from ready_at (a record with no ready_at: from its last change,
     and an ack then keeps it quiet):
       "ID has been ready for over 30 minutes and nobody started it"
     N is --ready-minutes, else the pack's "kaggle.run_ready_minutes" (<pack>/.memory/config.json, else
     <pack>/defaults.json), else 30
  6  waiting with an empty waits_on: "ID is waiting and does not say on what"
  7  a file of the folder that is no record: not JSON, no JSON object, no valid state, or a name that is no ID
     (a copy that a file sync left, say): "NAME.json is not JSON: fix or remove the file"

A record can give more than one line (a failed check that also needs a decision). Hidden files and files that
do not end in .json are not looked at.

For other tools (load this file by its path):

  load(folder)                            the records of a runs folder, a list of dicts, each with its id; files
                                          that are no record are left out
  exceptions(folder, now, ready_minutes)  the exceptions, a list of (id, text), by id
  runs_line(folder, now, ready_minutes)   (line, flag) for the hourly pass: line "N open: R running, W waiting,
                                          K ready; D done today" (the UTC day; state done), flag the exceptions
                                          joined with "; " (the first 6, then how many more) or None. With no
                                          folder or no file in it: ("no run records", None)

now is a datetime (no zone means UTC), seconds since 1970 or an ISO time; None is the clock.

Exit codes: 0 done (`check`: there is an exception); 1 only from `check`: no exception; 2 bad usage: an ID the
pattern refuses, an unknown or a taken ID, a value or a change that is refused, a record file that is not a JSON
object, no project or task folder; 3 the tool failed: the folder or a record could not be read or written. A
wake's check that exits 2 or 3 is shown as failed, never as "nothing to tell". Stdlib only.
"""

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    import fcntl
except ImportError:  # no flock on this platform: writes go unlocked
    fcntl = None

NAME = "kaggle_runs"
ISO = "%Y-%m-%dT%H:%M:%SZ"
SLUG_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
ID_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# --deadline as a time has its hour and minute: other text that happens to parse is not taken for one
TIME_RE = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}")
SPAN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([mhd])")
SPAN_SECONDS = {"m": 60, "h": 3600, "d": 86400}
# 1 is `check` alone: no exception; an error of the tool is never 1, or a wake would take it for "nothing to tell"
EXIT_QUIET, EXIT_USAGE, EXIT_FAILED = 1, 2, 3
OPEN = ("ready", "running", "waiting")
# the order of `list`: what runs, what waits, what nobody started
LISTED = ("running", "waiting", "ready")
ENDED = ("done", "failed", "cancelled")
STATES = OPEN + ENDED
TESTS = ("pass", "fail", "none")
LAUNCHES = ("allowed", "held", "n/a")
NEEDS = ("none", "master", "owner")
TEXT_FIELDS = ("what", "line", "owner", "where", "input", "run", "model", "effort", "phase", "waits_on", "result",
               "evidence", "next")
# a record's fields, in the order they are written
FIELDS = ("id", "what", "line", "owner", "where", "input", "run", "model", "effort", "state", "phase", "waits_on",
          "ready_at", "started_at", "first_result_at", "first_measured_at", "ended_at", "updated_at", "deadline",
          "ran", "test", "launch", "result", "evidence", "next", "needs", "measured", "once", "seen_at")
# what a field holds until something sets it; the fields not named here hold null
DEFAULTS = {**{k: "" for k in TEXT_FIELDS}, "needs": "none", "measured": False, "once": False}
# what `set` takes besides the text fields, and what it leaves to the commands
SET_FIELDS = TEXT_FIELDS + ("deadline", "test", "launch", "needs", "measured", "once")
STAMPED = ("id", "state", "ran", "ready_at", "started_at", "first_result_at", "first_measured_at", "ended_at",
           "updated_at", "seen_at")
# the times of a record as `show` names them
TIMES = (("recorded", "ready_at"), ("started", "started_at"), ("first result", "first_result_at"),
         ("first real measurement", "first_measured_at"), ("ended", "ended_at"))
# the three clocks of `list`: its name on the line, its key in --json
CLOCKS = (("ready to start", "ready_to_start"), ("start to first result", "start_to_first_result"),
          ("start to first real measurement", "start_to_first_measurement"))
# what a record with once true says after a run that failed or whose check said no
USED_UP = "; it used up what it ran on: reconcile before any second try"
# `start` in a job's run asks autocode who runs it: `autocode me --json`, with this time limit. AUTOCODE_ENV names
# another command to run in its place ("off": none); a job's run is an agent described as "run of job <job>"
AUTOCODE_ENV, AUTOCODE_SECONDS, RUN_PREFIX = "KAGGLE_RUNS_AUTOCODE", 5, "run of job "
# a record ready for longer than this many minutes is an exception, unless the pack or --ready-minutes says other
READY_MINUTES = 30
READY_KEY = "kaggle.run_ready_minutes"
# the clocks of `list` are medians over the runs of this many days; --all adds this many ended records
CLOCK_DAYS = 7
NEWEST = 50
# the hourly flag names this many exceptions, then counts the rest
FLAG_MAX = 6
LOCK = ".lock"


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


# ---- time and text

def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(t):
    return t.astimezone(timezone.utc).strftime(ISO)


def to_time(v):
    """A time in UTC: a datetime (no zone means UTC), seconds since 1970, or ISO text; None for anything else."""
    if isinstance(v, datetime):
        t = v
    elif v is None or isinstance(v, bool):
        return None
    elif isinstance(v, (int, float)):
        try:
            t = datetime.fromtimestamp(v, timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    else:
        s = re.sub(r"[Zz]$", "+00:00", str(v).strip()).replace(" ", "T", 1)
        try:
            t = datetime.fromisoformat(s)
        except ValueError:
            return None
    try:
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    except (OverflowError, ValueError):
        return None


def deadline_end(v):
    """When a deadline has passed: an ISO time itself, the end of an ISO date's day in UTC; None for other text."""
    s = str(v or "").strip()
    t = to_time(s)
    if t is None or not DATE_RE.fullmatch(s):
        return t
    try:
        return t + timedelta(days=1)
    except OverflowError:  # the calendar's last day
        return t


def deadline_value(text, now):
    """What --deadline stores: an ISO time as it is in UTC, an ISO date as it is, a span as the time that far from
    now."""
    s = str(text).strip()
    span = SPAN_RE.fullmatch(s.lower())
    try:
        if DATE_RE.fullmatch(s) and to_time(s):
            return s
        if TIME_RE.match(s) and to_time(s):
            return iso(to_time(s))
        if span and float(span[1]) > 0:
            return iso(now + timedelta(seconds=float(span[1]) * SPAN_SECONDS[span[2]]))
    except (OverflowError, ValueError):  # a span or a year past the calendar's end
        pass
    raise Stop(EXIT_USAGE, f"not a deadline: {s!r} (an ISO time like 2026-12-20T18:00:00Z, an ISO date like "
               "2026-12-20, or a span from now like 45m, 6h, 2d)")


def is_minutes(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and 0 < v < float("inf")


def minutes_of(v):
    """A limit in minutes: a number above 0, else the default."""
    return v if is_minutes(v) else READY_MINUTES


def age(seconds):
    """A span for people: minutes up to two hours, hours up to two days, then days."""
    m = max(0.0, seconds) / 60
    if m < 120:
        return f"{m:.0f} min"
    return f"{m / 60:.1f} h" if m < 2880 else f"{m / 1440:.1f} d"


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def text_of(v):
    """Text on one line: no control characters, single spaces."""
    return " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", "" if v is None else str(v)).split())


def one_line(v, width=240):
    s = text_of(v)
    return s if len(s) <= width else s[:width - 3] + "..."


# ---- the project and its files

def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def is_pack(d):
    # an ai-pack manifest carries framework_version and a project object; a plugin's has neither
    m = read_json(Path(d) / "manifest.json")
    return isinstance(m, dict) and "framework_version" in m and isinstance(m.get("project"), dict)


def pack_of(d):
    """The ai-pack folder of d: its one direct child folder holding an ai-pack manifest.json, else None."""
    try:
        packs = sorted(c for c in Path(d).iterdir() if not c.name.startswith(".") and is_pack(c))
    except OSError:
        return None
    if len(packs) > 1:
        raise Stop(EXIT_USAGE, f"{d}: more than one ai-pack ({', '.join(p.name for p in packs)})")
    return packs[0] if packs else None


def walk_up(d):
    """d and the folders above it, stopping before the home folder, any folder above it, or /."""
    home = Path(os.path.expanduser("~"))
    homes = (home, home.resolve()) if home.is_absolute() else ()
    chain = []
    for f in (d, *d.parents):
        if f.parent == f or any(f == h or f in h.parents for h in homes):
            break
        chain.append(f)
    return chain


def find_root(start=None):
    """The project root (a folder with an ai-pack) or ad-hoc task folder around start, else None."""
    chain = walk_up(Path(start or os.getcwd()).resolve())
    for d in chain:
        if pack_of(d):
            return d
    for d in chain:
        notes = d / "notes.md"
        if notes.is_file() and "ad-hoc-task" in notes.read_text(errors="replace")[:4096]:
            return d
    # a copied overlay sits at <project>/<pack>/plugins/kaggle/tools/kaggle_runs.py
    up = Path(__file__).resolve().parents
    if len(up) > 4 and up[2].name == "plugins" and walk_up(up[4]) and is_pack(up[3]) and pack_of(up[4]) == up[3]:
        return up[4]
    return None


def runs_dir(root, slug):
    return Path(root) / "__data" / "kaggle" / slug / "runs"


def ready_limit(root, given=None):
    """The minutes a record may stay ready: --ready-minutes, else the pack's setting (<pack>/.memory/config.json
    wins over <pack>/defaults.json), else the default. A setting of a wrong type is said and not used."""
    if given is not None:
        return given
    pack = pack_of(root)
    for f in ((pack / ".memory" / "config.json", pack / "defaults.json") if pack else ()):
        cfg = read_json(f)
        if isinstance(cfg, dict) and READY_KEY in cfg:
            if is_minutes(cfg[READY_KEY]):
                return cfg[READY_KEY]
            print(f"{NAME}: {READY_KEY} in {rel(f)} must be a number above 0: fix it ({READY_MINUTES} used)",
                  file=sys.stderr)
            break
    return READY_MINUTES


def rel(p):
    # relative to the working folder when inside it, else absolute
    try:
        r = os.path.relpath(p)
    except ValueError:
        return str(p)
    return str(Path(p).resolve()) if r.startswith("..") else r


def write_atomic(path, text):
    """Write a file whole: a temp file beside it, then a rename. A reader sees the old file or the new one."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


@contextmanager
def locked(folder):
    # one writer at a time: a worker's `done` and the dispatcher's `ack` can come in the same second
    Path(folder).mkdir(parents=True, exist_ok=True)
    with open(Path(folder) / LOCK, "a") as f:
        if fcntl:
            try:
                fcntl.flock(f, fcntl.LOCK_EX)
            except OSError:
                pass  # no flock on this filesystem (NFS, say): go unlocked
        yield


# ---- records

def run_id(text):
    if not ID_RE.fullmatch(text or ""):
        raise Stop(EXIT_USAGE, f"not a run ID: {text!r} (a lowercase letter or digit, then lowercase letters, "
                   "digits, . _ -; 64 characters at most)")
    return text


def record_path(folder, rid):
    return Path(folder) / f"{rid}.json"


def state_of(rec):
    """A record's state as the tool reads it: spaces and upper case aside, as the status page reads it too."""
    state = rec.get("state")
    return state.strip().lower() if isinstance(state, str) else None


def scan(folder):
    """(records, bad) of a runs folder: the records as dicts with their id, by id, and (file name without .json,
    why) for each .json file that is no record. No folder: ([], [])."""
    folder = Path(folder)
    try:
        names = sorted(p.name for p in folder.iterdir() if p.name.endswith(".json") and not p.name.startswith("."))
    except FileNotFoundError:
        return [], []
    records, bad = [], []
    for name in names:
        stem = name[:-len(".json")]
        try:
            rec = json.loads((folder / name).read_text(encoding="utf-8"))
        except FileNotFoundError:  # removed since the folder was listed
            continue
        except OSError as e:
            bad.append((stem, f"cannot be read ({e.strerror or type(e).__name__})"))
            continue
        except ValueError:  # bad JSON, or bytes that are no UTF-8
            bad.append((stem, "is not JSON"))
            continue
        if not isinstance(rec, dict):
            bad.append((stem, "is not a JSON object"))
        elif not ID_RE.fullmatch(stem):
            bad.append((stem, "has a name that is no run ID"))
        elif state_of(rec) not in STATES:
            bad.append((stem, "has no valid state"))
        else:
            rec["id"], rec["state"] = stem, state_of(rec)
            records.append(rec)
    return records, bad


def load(folder):
    """The records of a runs folder: a list of dicts, each with its id, by id. Files that are no record are left
    out; no folder gives an empty list."""
    return scan(folder)[0]


def read_record(folder, rid):
    """One record for a command to change: a dict, whatever its state says."""
    path = record_path(folder, rid)
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise Stop(EXIT_USAGE, f"no run record {rid} ({rel(path)}): `new` makes one") from None
    except OSError as e:
        raise Stop(EXIT_FAILED, f"cannot read {rel(path)}: {e.strerror or type(e).__name__}") from None
    except ValueError:
        rec = None
    if not isinstance(rec, dict):
        raise Stop(EXIT_USAGE, f"{rel(path)} is not a JSON object: fix or remove the file")
    rec["id"] = rid
    if state_of(rec) in STATES:
        rec["state"] = state_of(rec)
    return rec


def write_record(folder, rec, now, seen=False):
    """Write a record whole, with updated_at. seen: an ack, which stamps seen_at with the same instant; any other
    write makes updated_at newer than seen_at, also within the second of the ack."""
    t = now
    if seen:
        # never before the last change, whatever this machine's clock says
        t = max(t, to_time(rec.get("updated_at")) or t)
        rec["seen_at"] = iso(t)
    else:
        last = to_time(rec.get("seen_at"))
        if last is not None and t <= last:
            t = last + timedelta(seconds=1)
    rec["updated_at"] = iso(t)
    out = {k: rec.get(k, DEFAULTS.get(k)) for k in FIELDS}
    out.update((k, v) for k, v in rec.items() if k not in out)
    write_atomic(record_path(folder, rec["id"]), json.dumps(out, indent=1, ensure_ascii=False) + "\n")


def change(folder, rid, now, edit):
    """Read a record, let edit change it, and write it when it changed: (record, changed). One writer at a time."""
    if not Path(folder).is_dir():
        read_record(folder, rid)  # no record: said without making the folder
    with locked(folder):
        rec = read_record(folder, rid)
        before = json.dumps(rec, sort_keys=True)
        edit(rec)
        changed = json.dumps(rec, sort_keys=True) != before
        if changed:
            write_record(folder, rec, now)
    return rec, changed


def ended(rec, hint):
    if rec.get("state") in ENDED:
        raise Stop(EXIT_USAGE, f"{rec['id']} is {rec['state']}: {hint}")


def job_agent(root):
    """Who runs this session when it is an autocode job's run: {"run", "model", "effort"} as `autocode me --json`
    names the agent (its id, model and effort; those it names), else {}. Best effort, and silent: {} outside an
    autocode session, for a session that is no job's run, without the command, when it fails or takes too long."""
    cmd = os.environ.get(AUTOCODE_ENV) or "autocode"
    if cmd == "off" or not os.environ.get("AUTOCODE_SESSION"):
        return {}
    argv = ([sys.executable, cmd] if cmd.endswith(".py") else [cmd]) + ["me", "--json"]
    try:
        p = subprocess.run(argv, cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace", timeout=AUTOCODE_SECONDS)
        # the report is one JSON object, after any notice
        doc = json.loads(p.stdout[p.stdout.find("{"):p.stdout.rfind("}") + 1]) if p.returncode == 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}
    agent = doc.get("agent") if isinstance(doc, dict) and doc.get("registered") else None
    if not isinstance(agent, dict) or not str(agent.get("description") or "").startswith(RUN_PREFIX):
        return {}
    who = {key: text_of(agent.get(name)) for key, name in (("run", "id"), ("model", "model"), ("effort", "effort"))}
    return {k: v for k, v in who.items() if v} if who["run"] else {}


# ---- exceptions

def acked_at(rec):
    """When the record's exceptions were handled, if it has not changed since; else None."""
    seen = to_time(rec.get("seen_at"))
    if seen is None:
        return None
    updated = to_time(rec.get("updated_at"))
    return seen if updated is None or seen >= updated else None


def record_exceptions(rec, now, limit):
    """The exception texts of one record. An ack since its last change silences what was true when it was given:
    the two that come with time, a deadline and the ready limit, are told when their moment came after it."""
    seen = acked_at(rec)
    rid, state = rec["id"], rec["state"]
    result = one_line(rec.get("result")) or "no result recorded"
    step = one_line(rec.get("next"), 160) or "none recorded"
    used = USED_UP if rec.get("once") is True else ""
    out = []
    if seen is None:
        if state == "failed":
            out.append(f"{rid} failed: {result}; next: {step}{used}")
        elif state == "done" and rec.get("test") == "fail":
            out.append(f"{rid} ran and its check said no: {result}; next: {step}{used}")
        elif state == "done" and rec.get("launch") == "held":
            out.append(f"{rid} is done and its next step is held: {result}; next: {step}")
        if state in ("done", "failed") and rec.get("needs") in ("master", "owner"):
            out.append(f"{rid} {'is done' if state == 'done' else 'failed'} and waits for a decision of the "
                       f"{rec['needs']}: {step}")
        if state == "done" and rec.get("measured") is True:
            out.append(f"{rid} brought a result: {result}")
    if state in OPEN:
        end = deadline_end(rec.get("deadline"))
        # an ack given once the deadline had passed covers it; one given before did not see it
        if end is not None and now >= end and (seen is None or seen < end):
            out.append(f"{rid} is {state} past its deadline {one_line(rec.get('deadline'), 40)}")
    if state == "ready":
        ready = to_time(rec.get("ready_at"))
        since = ready or to_time(rec.get("updated_at"))
        if since is not None and (now - since).total_seconds() > limit * 60:
            # an ack given once the limit was passed covers it. With no ready_at the limit counts from the last
            # change, which an ack is: that record stays quiet
            if seen is None or (ready is not None and (seen - ready).total_seconds() <= limit * 60):
                # the limit, not the measured age: the text stays the same from one check to the next
                out.append(f"{rid} has been ready for over {limit:g} minutes and nobody started it")
    if seen is None and state == "waiting" and not text_of(rec.get("waits_on")):
        out.append(f"{rid} is waiting and does not say on what")
    return out


def found(records, bad, now, limit):
    out = [(r["id"], text) for r in records for text in record_exceptions(r, now, limit)]
    out += [(stem, f"{one_line(stem, 80)}.json {why}: fix or remove the file") for stem, why in bad]
    return sorted(out, key=lambda x: x[0])


def exceptions(folder, now=None, ready_minutes=READY_MINUTES):
    """The records that need somebody: a list of (id, text), by id. See the module's text for the seven kinds."""
    records, bad = scan(folder)
    return found(records, bad, to_time(now) or utc_now(), minutes_of(ready_minutes))


def runs_line(folder, now=None, ready_minutes=READY_MINUTES):
    """(line, flag) for the hourly pass: "N open: R running, W waiting, K ready; D done today" and the exceptions
    joined, or None. No folder or no file in it: ("no run records", None)."""
    now = to_time(now) or utc_now()
    try:
        records, bad = scan(folder)
    except OSError as e:
        return f"the run records cannot be read ({e.strerror or type(e).__name__})", None
    if not records and not bad:
        return "no run records", None
    n = {s: sum(1 for r in records if r["state"] == s) for s in OPEN}
    done = sum(1 for r in records if r["state"] == "done"
               and (to_time(r.get("ended_at")) or datetime.min.replace(tzinfo=timezone.utc)).date() == now.date())
    line = (f"{sum(n.values())} open: {n['running']} running, {n['waiting']} waiting, {n['ready']} ready; "
            f"{done} done today")
    texts = [text for _rid, text in found(records, bad, now, minutes_of(ready_minutes))]
    if len(texts) > FLAG_MAX:
        texts = texts[:FLAG_MAX] + [f"and {len(texts) - FLAG_MAX} more: kaggle_runs.py <slug> check lists them"]
    return line, "; ".join(texts) or None


# ---- the commands

def cmd_new(a, folder, now, _root):
    rid = run_id(a.id)
    rec = {**dict.fromkeys(FIELDS), **DEFAULTS, "id": rid, "state": a.state, "ready_at": iso(now)}
    for key in ("what", "owner"):
        rec[key] = text_of(getattr(a, key))
        if not rec[key]:
            raise Stop(EXIT_USAGE, f"--{key} is empty")
    for key in ("line", "where", "input", "phase"):
        rec[key] = text_of(getattr(a, key))
    rec["once"] = a.once
    if a.deadline is not None:
        rec["deadline"] = deadline_value(a.deadline, now)
    if a.state == "running":
        rec["started_at"] = iso(now)
    with locked(folder):
        path = record_path(folder, rid)
        if os.path.lexists(path):
            raise Stop(EXIT_USAGE, f"{rid} is there already ({rel(path)}): a new run gets a new ID")
        write_record(folder, rec, now)
    print(f"{rid}: {a.state}" + (f", due {rec['deadline']}" if rec["deadline"] else ""))
    return 0


def cmd_start(a, folder, now, root):
    rid = run_id(a.id)
    given = {k: text_of(getattr(a, k)) for k in ("where", "run", "model", "effort", "phase")
             if getattr(a, k) is not None}
    # autocode is asked before the lock is taken: its answer can take seconds
    before = read_record(folder, rid)
    asks = "run" not in given and before.get("state") not in ENDED and not text_of(before.get("run"))
    who = job_agent(root) if asks else {}

    def edit(rec):
        ended(rec, "a run that ended stays ended; a new run gets a new record")
        rec["state"], rec["waits_on"] = "running", ""
        rec["started_at"] = rec.get("started_at") or iso(now)
        if not text_of(rec.get("run")):
            rec.update(who)
        rec.update(given)

    rec, changed = change(folder, rid, now, edit)
    print(f"{rec['id']}: running since {rec['started_at']}" + ("" if changed else " (as it was)"))
    return 0


def cmd_wait(a, folder, now, _root):
    on = text_of(a.on)
    if not on:
        raise Stop(EXIT_USAGE, "--on is empty: say what it waits on and who owns that")

    def edit(rec):
        ended(rec, "a run that ended stays ended; a new run gets a new record")
        rec["state"], rec["waits_on"] = "waiting", on

    rec, _changed = change(folder, run_id(a.id), now, edit)
    print(f"{rec['id']}: waiting on {one_line(on, 160)}")
    return 0


def take_result(rec, a, now, text):
    """The result options that `result` and `done` share."""
    if text:
        rec["result"] = text
    if a.evidence is not None:
        rec["evidence"] = text_of(a.evidence)
    if a.measured:
        rec["measured"] = True
        rec["first_measured_at"] = rec.get("first_measured_at") or iso(now)
    if text and not rec.get("first_result_at"):
        rec["first_result_at"] = iso(now)


def cmd_result(a, folder, now, _root):
    text = text_of(a.text)
    if not text:
        raise Stop(EXIT_USAGE, "the result is empty")

    def edit(rec):
        ended(rec, "`done` records the final result and `set` corrects it")
        take_result(rec, a, now, text)

    rec, _changed = change(folder, run_id(a.id), now, edit)
    print(f"{rec['id']}: result recorded" + (", a real measurement" if rec.get("measured") is True else "")
          + f" (first result {rec['first_result_at']})")
    return 0


def cmd_done(a, folder, now, _root):
    def edit(rec):
        if rec.get("state") not in ("done", "failed") or not rec.get("ended_at"):
            rec["ended_at"] = iso(now)
        rec["state"], rec["ran"] = ("done", True) if a.ran == "yes" else ("failed", False)
        rec["test"], rec["launch"], rec["waits_on"] = a.test, a.launch, ""
        if rec.get("phase"):
            rec["phase"] = ""
        take_result(rec, a, now, text_of(a.result))
        if a.next is not None:
            rec["next"] = text_of(a.next)
        if a.needs is not None:
            rec["needs"] = a.needs

    rec, _changed = change(folder, run_id(a.id), now, edit)
    needs = rec.get("needs")
    print(f"{rec['id']}: {rec['state']} (ran {a.ran}, test {a.test}, launch {a.launch}"
          + (f", needs the {needs}" if needs in ("master", "owner") else "")
          + (", a real measurement" if rec.get("measured") is True else "") + ")")
    return 0


def cmd_cancel(a, folder, now, _root):
    why = text_of(a.why)
    if not why:
        raise Stop(EXIT_USAGE, "--why is empty")

    def edit(rec):
        ended(rec, "it ended already")
        rec["state"], rec["waits_on"], rec["ended_at"] = "cancelled", "", iso(now)
        if rec.get("phase"):
            rec["phase"] = ""
        rec["result"] = "; ".join(x for x in (text_of(rec.get("result")), f"cancelled: {why}") if x)

    rec, _changed = change(folder, run_id(a.id), now, edit)
    print(f"{rec['id']}: cancelled")
    return 0


def set_value(key, value, now):
    """What `set KEY=VALUE` stores, checked."""
    if key in STAMPED:
        raise Stop(EXIT_USAGE, f"{key} is not set by hand: the commands stamp it (start, wait, done, cancel, ack)")
    if key not in SET_FIELDS:
        raise Stop(EXIT_USAGE, f"no field {key!r} to set (there are: {', '.join(SET_FIELDS)})")
    v = text_of(value)
    if key == "deadline":
        return deadline_value(v, now) if v else None
    if key in ("measured", "once"):
        if v.lower() not in ("yes", "no", "true", "false"):
            raise Stop(EXIT_USAGE, f"{key} is yes or no, not {v!r}")
        return v.lower() in ("yes", "true")
    choices = {"test": TESTS, "launch": LAUNCHES, "needs": NEEDS}.get(key)
    if choices and v not in choices:
        raise Stop(EXIT_USAGE, f"{key} is one of {', '.join(choices)}, not {v!r}")
    if key in ("what", "owner") and not v:
        raise Stop(EXIT_USAGE, f"{key} cannot be empty")
    return v


def cmd_set(a, folder, now, _root):
    values = {}
    for pair in a.pairs:
        key, eq, value = pair.partition("=")
        if not eq:
            raise Stop(EXIT_USAGE, f"set takes KEY=VALUE, not {pair!r}")
        values[key.strip()] = set_value(key.strip(), value, now)

    def edit(rec):
        if rec.get("state") == "waiting" and "waits_on" in values and not values["waits_on"]:
            raise Stop(EXIT_USAGE, f"{rec['id']} is waiting: it says on what (`start` when it waits no more)")
        rec.update(values)

    rec, changed = change(folder, run_id(a.id), now, edit)
    print(f"{rec['id']}: {', '.join(values)} set" if changed else f"{rec['id']}: nothing to change")
    return 0


def cmd_show(a, folder, _now, root):
    rid = run_id(a.id)
    rec = read_record(folder, rid)
    if a.json:
        print(json.dumps(rec, indent=1, ensure_ascii=False))
        return 0

    def text(key, name=""):
        # a field on one line, after its name when it is given one; a field with no value gives nothing
        v = text_of(rec.get(key))
        return f"{name} {v}" if name and v else v

    def joined(*parts):
        return ", ".join(p for p in parts if p)

    ran = "ran yes" if rec.get("ran") is True else "ran no" if rec.get("ran") is False else ""
    lines = [(k, text(k)) for k in ("what", "line", "owner", "where", "input")]
    lines.append(("ran by", joined(text("run"), text("model", "model"), text("effort", "effort"))))
    lines.append(("state", joined(text("state"), text("phase", "phase"), text("waits_on", "waits on"))))
    lines += [(name, text(key)) for name, key in TIMES]
    lines.append(("answers", joined(ran, text("test", "test"), text("launch", "launch"))))
    lines += [(k, text(k)) for k in ("result", "evidence", "next")]
    lines.append(("needs", text("needs") if rec.get("needs") in ("master", "owner") else ""))
    lines.append(("once", "yes: it uses up what it runs on" if rec.get("once") is True else ""))
    print(record_path(folder, rid).relative_to(root).as_posix())
    for name, value in lines:
        if value:
            print(f"{name}: {value}")
    return 0


def since_time(rec):
    """Since when a record is in its state, as near as its stamps say."""
    key = {"ready": "ready_at", "running": "started_at", "waiting": "updated_at"}.get(rec["state"], "ended_at")
    return to_time(rec.get(key)) or to_time(rec.get("updated_at"))


def clocks(records, now):
    """The three clocks over the last days, each a list of seconds: from ready to the start, from the start to the
    first result, from the start to the first real measurement."""
    first = now - timedelta(days=CLOCK_DAYS)

    def spans(begin, end, least):
        out = []
        for r in records:
            a, b = to_time(r.get(begin)), to_time(r.get(end))
            if a and b and first <= b <= now and (b - a).total_seconds() >= least:
                out.append((b - a).total_seconds())
        return out

    # a run recorded as running from its first second had no wait as ready to count
    return (spans("ready_at", "started_at", 1), spans("started_at", "first_result_at", 0),
            spans("started_at", "first_measured_at", 0))


def clocks_line(records, now):
    each = clocks(records, now)
    if not any(each):
        return "no clocks yet"
    return "; ".join(f"{name}: median {age(statistics.median(v))} ({plural(len(v), 'run')})" if v else
                     f"{name}: no run yet" for (name, _key), v in zip(CLOCKS, each))


def due_cell(rec, now):
    d = str(rec.get("deadline") or "").strip()
    end = deadline_end(d)
    if end is None:
        return "-"
    short = d[5:] if DATE_RE.fullmatch(d) else to_time(d).strftime("%m-%d %H:%M")
    return short + (" passed" if rec["state"] in OPEN and now >= end else "")


def cmd_list(a, folder, now, _root):
    records, bad = scan(folder)
    far = datetime.max.replace(tzinfo=timezone.utc)
    shown = sorted((r for r in records if r["state"] in OPEN),
                   key=lambda r: (LISTED.index(r["state"]), since_time(r) or far, r["id"]))
    if a.all:
        closed = sorted((r for r in records if r["state"] in ENDED), key=lambda r: r["id"])
        closed.sort(key=lambda r: since_time(r) or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        shown += closed[:NEWEST]
    if a.json:
        doc = {"at": iso(now), "runs": shown, "bad": [{"id": s, "why": w} for s, w in bad],
               "clocks": {k: {"median_minutes": round(statistics.median(v) / 60, 1), "runs": len(v)} if v else None
                          for (_name, k), v in zip(CLOCKS, clocks(records, now))}}
        print(json.dumps(doc, indent=1, ensure_ascii=False))
        return 0
    rows = [("id", "line", "owner", "where", "state", "since", "due (UTC)", "waits on or next")]
    for r in shown:
        since = since_time(r)
        rows.append((r["id"], one_line(r.get("line"), 28) or "-", one_line(r.get("owner"), 24) or "-",
                     one_line(r.get("where"), 20) or "-", r["state"],
                     age((now - since).total_seconds()) if since else "-", due_cell(r, now),
                     one_line(r.get("waits_on") if r["state"] == "waiting" else r.get("next"), 70) or "-"))
    if shown:
        widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
        for row in rows:
            print("  ".join(cell.ljust(w) for cell, w in zip(row, widths)).rstrip())
    else:
        rest = sum(1 for r in records if r["state"] in ENDED)
        print("no run record" if a.all or not rest else
              f"no open run record ({plural(rest, 'record')} of runs that ended: --all)")
    for stem, why in bad:
        print(f"no record: {one_line(stem, 80)}.json {why}: fix or remove the file")
    print(clocks_line(records, now))
    return 0


def cmd_check(a, folder, now, root):
    limit = minutes_of(ready_limit(root, a.ready_minutes))
    records, bad = scan(folder)
    lines = [text for _rid, text in found(records, bad, now, limit)]
    if not lines:
        print(f"nothing to tell ({runs_line(folder, now, limit)[0]})")
        return EXIT_QUIET
    print("\n".join(lines))
    return 0


def cmd_ack(a, folder, now, root):
    if bool(a.ids) == a.all:
        raise Stop(EXIT_USAGE, "ack takes the IDs of the records, or --all")
    ids = [run_id(x) for x in a.ids]
    limit = minutes_of(ready_limit(root, a.ready_minutes))
    stamped, quiet, refused = [], [], []
    if not Path(folder).is_dir():
        if ids:
            raise Stop(EXIT_USAGE, f"no run record {ids[0]}: there is no record in {rel(folder)}")
        print("nothing to ack: no run records")
        return 0
    with locked(folder):
        records, bad = scan(folder)
        by_id, broken = {r["id"]: r for r in records}, dict(bad)
        for rid in ids or sorted(by_id):
            if rid in broken:
                refused.append(f"{rid}.json {broken[rid]} and cannot be acked: fix or remove the file")
            elif rid not in by_id:
                refused.append(f"no run record {rid}")
            elif record_exceptions(by_id[rid], now, limit):
                write_record(folder, by_id[rid], now, seen=True)
                stamped.append(rid)
            else:
                quiet.append(rid)
    if stamped:
        print(f"seen: {', '.join(stamped)}")
    if quiet and ids:
        print(f"no exception now, not stamped: {', '.join(quiet)}")
    if not stamped and not ids:
        print("nothing to ack: no record has an exception")
    if a.all and bad:
        print(f"{NAME}: {plural(len(bad), 'file')} that cannot be acked: " + ", ".join(f"{s}.json" for s, _w in bad)
              + ": fix or remove", file=sys.stderr)
    if refused:
        raise Stop(EXIT_USAGE, "; ".join(refused))
    return 0


COMMANDS = {"new": cmd_new, "start": cmd_start, "wait": cmd_wait, "result": cmd_result, "done": cmd_done,
            "cancel": cmd_cancel, "set": cmd_set, "show": cmd_show, "list": cmd_list, "check": cmd_check,
            "ack": cmd_ack}


def minutes_arg(text):
    try:
        v = float(text)
    except ValueError:
        v = 0
    if not is_minutes(v):
        raise argparse.ArgumentTypeError(f"not a number of minutes above 0: {text!r}")
    return v


def parse(argv):
    p = argparse.ArgumentParser(prog="kaggle_runs.py", description="One record per run of a job, a worker or a "
                                "script (<root>/__data/kaggle/<slug>/runs/<id>.json), and the runs that need "
                                "somebody: `check` prints them and exits 0, or exits 1 when there is none.")
    p.add_argument("slug", help="competition slug")
    p.add_argument("--root", metavar="DIR", help="the project root (default: found from the working directory)")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", metavar="DIR", default=argparse.SUPPRESS,
                        help="the project root (default: found from the working directory)")
    ready = argparse.ArgumentParser(add_help=False)
    ready.add_argument("--ready-minutes", type=minutes_arg, metavar="N", help="a record ready for longer than N "
                       f"minutes is an exception (default: the pack's {READY_KEY}, else {READY_MINUTES})")
    sub = p.add_subparsers(dest="cmd", required=True, metavar="COMMAND")

    def command(name, text, *more):
        s = sub.add_parser(name, parents=[common, *more], help=text, description=text[0].upper() + text[1:] + ".")
        if name not in ("list", "check", "ack"):
            s.add_argument("id", metavar="ID", help="the run's ID (the record is runs/ID.json)")
        return s

    def result_options(s):
        s.add_argument("--evidence", metavar="PATH", help="where the evidence is")
        s.add_argument("--measured", action="store_true", help="the result is a real measurement of its research "
                       "line (a number on real data or a real scorer)")

    s = command("new", "a new record, ready or running")
    s.add_argument("--what", required=True, metavar="TEXT", help="one sentence: what this run does")
    s.add_argument("--owner", required=True, metavar="TEXT", help="who works on it: a job, a worker, dispatcher, "
                   "master")
    s.add_argument("--line", metavar="TEXT", help="the research line or work track it serves")
    s.add_argument("--where", metavar="TEXT", help="the machine")
    s.add_argument("--input", metavar="TEXT", help="the version of what it runs on (a build and hash, a checkpoint)")
    s.add_argument("--deadline", metavar="TIME", help="when its result is due: an ISO time, an ISO date (through "
                   "that day, UTC) or a span from now (45m, 6h, 2d)")
    s.add_argument("--state", choices=("ready", "running"), default="ready", help="default: ready")
    s.add_argument("--phase", metavar="TEXT", help="what it is doing now, in one word (building, testing, review)")
    s.add_argument("--once", action="store_true", help="it uses up something that cannot be used again (a sealed "
                   "data split, fresh starts, a submission slot)")
    s = command("start", "the run is running")
    s.add_argument("--where", metavar="TEXT", help="the machine it runs on")
    s.add_argument("--run", metavar="TEXT", help="the autocode run that does it (default in a job's run: asked "
                   "from autocode, with its model and effort)")
    s.add_argument("--model", metavar="TEXT", help="the model the run works on")
    s.add_argument("--effort", metavar="TEXT", help="the effort the run works on")
    s.add_argument("--phase", metavar="TEXT", help="what it is doing now, in one word (building, running, testing)")
    s = command("wait", "the run waits on something")
    s.add_argument("--on", required=True, metavar="TEXT", help="what it waits on and who owns that")
    s = command("result", "a result while the run goes on")
    s.add_argument("text", metavar="TEXT", help="one or two sentences, with the number")
    result_options(s)
    s = command("done", "the run ended: done when it ran, else failed")
    s.add_argument("--ran", required=True, choices=("yes", "no"), help="did the command run to its end")
    s.add_argument("--test", required=True, choices=TESTS, help="did its own check pass (none: it has no check)")
    s.add_argument("--launch", required=True, choices=LAUNCHES, help="may the step that depends on it start")
    s.add_argument("--result", metavar="TEXT", help="one or two sentences, with the number")
    result_options(s)
    s.add_argument("--next", metavar="TEXT", help="the next approved step")
    s.add_argument("--needs", choices=NEEDS, help="who must decide before the next step")
    s = command("cancel", "the run is cancelled")
    s.add_argument("--why", required=True, metavar="TEXT", help="the reason")
    s = command("set", "change fields of a record")
    s.add_argument("pairs", nargs="+", metavar="KEY=VALUE", help=f"a field and its new value: {', '.join(SET_FIELDS)}")
    s = command("show", "one record as a short receipt")
    s.add_argument("--json", action="store_true", help="print the record as the file has it")
    s = command("list", "the open records as a table, and the three clocks")
    s.add_argument("--all", action="store_true", help=f"the newest {NEWEST} records of runs that ended too")
    s.add_argument("--json", action="store_true", help="print one JSON document")
    command("check", "print the exceptions and exit 0, or exit 1 when there is none", ready)
    s = command("ack", "an exception was handled: the record is quiet until it changes", ready)
    s.add_argument("ids", nargs="*", metavar="ID", help="the records whose exception was handled")
    s.add_argument("--all", action="store_true", help="every record that has an exception now")
    a = p.parse_args(argv)
    if not SLUG_RE.fullmatch(a.slug):
        p.error(f"not a competition slug: {a.slug!r}")
    return a


def main(argv=None, now=None):
    a = parse(argv)
    try:
        if a.root:
            root = Path(a.root).expanduser().resolve()
            if not root.is_dir():
                raise Stop(EXIT_USAGE, f"--root is not a folder: {a.root}")
        else:
            root = find_root()
            if root is None:
                raise Stop(EXIT_USAGE, "no project or task folder here: run it from one, or pass --root")
        return COMMANDS[a.cmd](a, runs_dir(root, a.slug), to_time(now) or utc_now(), root)
    except Stop as e:
        print(f"{NAME}: {e}", file=sys.stderr)
        return e.code
    except Exception as e:  # never exit 1 by accident: for `check` that means "nothing to tell"
        why = e.strerror if isinstance(e, OSError) and e.strerror else one_line(e)
        print(f"{NAME}: failed ({type(e).__name__}: {why})", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
