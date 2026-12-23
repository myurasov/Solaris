"""Offline tests for shared/tools/kaggle_resume.py (stdlib unittest; no network, no Kaggle call).

    python3 -m unittest plugins/kaggle/tests/test_kaggle_resume.py

Most tests call the tool in this process, on a folder named with --root and with a clock the test sets
(main(argv, now=...)). The run records and the status JSON are plain JSON files written by hand, by their schemas,
as another tool or a worker writes them. A few tests run the tool as a command: for its project folder, for a
closed pipe and to see that the summary writes nothing.
"""

import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaggle_standin import PACK_MANIFEST, SLUG, TOOLS, Project, load  # noqa: E402

TOOL = TOOLS / "kaggle_resume.py"
M = load(TOOL, "kaggle_resume_under_test")
# kaggle_runs.py, for the tests that let it write a record
RUNS = load(TOOLS / "kaggle_runs.py", "kaggle_runs_beside_resume")
# the clock of the tests: noon in UTC, so that a few hours either way stay in one day
T0 = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
HEADINGS = ("DECIDE", "BLOCKED", "WORKING", "NEW", "PINNED")
NO_CHECKPOINT = ('No checkpoint yet: open work and pending decisions only. Save one with "checkpoint" once your '
                 "notes are current.")
NOTHING = "Nothing changed and nothing is open."
GAME = {"id": "P241", "name": "Game test", "state": "running",
        "next": {"what": "win rate over 200 real games", "by": "2026-12-21", "depends": "the build of v8"},
        "last": {"at": "2026-12-18", "result": "+0.012 vs the base, 40 games"}}
WIDE = {"name": "Wider net", "state": "blocked", "waits_on": "the GPU that eval-v6 holds (worker-1)",
        "next": {"what": "holdout score of the wide net", "by": "2026-12-22T18:30:00Z"}}
OLD = {"id": "P199", "name": "Old baseline", "state": "done", "last": {"at": "2026-12-10", "result": "0.800"}}
NEXT_GAME = "Next answer: P241 Game test: win rate over 200 real games, due Dec 21; depends on: the build of v8"
WELL = {"test": "pass", "launch": "allowed"}
# what kaggle_runs.py writes into a field that nothing set, written out here: a fingerprint passes it over
UNSET = {**dict.fromkeys(("what", "line", "owner", "where", "input", "run", "model", "effort", "phase", "waits_on",
                          "result", "evidence", "next"), ""),
         **dict.fromkeys(("ready_at", "started_at", "first_result_at", "first_measured_at", "ended_at", "deadline",
                          "ran", "test", "launch")),
         "needs": "none", "measured": False, "once": False}


def at(minutes=0.0):
    return T0 + timedelta(minutes=minutes)


def z(minutes=0.0):
    return at(minutes).strftime("%Y-%m-%dT%H:%M:%SZ")


def cells(s):
    """The display cells of a line, counted here and not by the tool: a wide character takes two, a combining one
    none."""
    return sum(2 if unicodedata.east_asian_width(c) in "WF"
               else 0 if unicodedata.category(c) in ("Mn", "Me", "Cf") else 1 for c in s)


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


def record_print(path):
    """A record's fingerprint, worked out here: the sha256 of its JSON (sorted keys) without updated_at and
    seen_at, and without a field that is as kaggle_runs.py writes it where nothing was set."""
    doc = json.loads(Path(path).read_text())
    return sha(json.dumps({k: v for k, v in doc.items() if k not in ("updated_at", "seen_at")
                           and not (k in UNSET and v == UNSET[k] and type(v) is type(UNSET[k]))}, sort_keys=True))


def lines_print(*lines):
    """The fingerprint of the research lines of one key: the sha256 of their JSON (sorted keys), in order."""
    return sha(json.dumps(list(lines), sort_keys=True))


@contextlib.contextmanager
def working_in(folder):
    """The working directory for a while."""
    was = os.getcwd()
    os.chdir(folder)
    try:
        yield
    finally:
        os.chdir(was)


def parts(lines):
    """A summary by its parts: {"head": [the lines above the first heading], "DECIDE": [its items without their
    indent], ..., "tail": [the lines under the items]}. A part that is not printed has no key."""
    out, name = {"head": []}, "head"
    for line in lines:
        if line in HEADINGS:
            name = line
            out[name] = []
        elif line.startswith("  "):
            out[name].append(line[2:])
        else:
            out.setdefault("head" if name == "head" else "tail", []).append(line)
    return out


class Resume(unittest.TestCase):
    """A project folder of its own with an ai-pack, the tool called in this process. The owner's zone is UTC."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.pack = self.root / "aipack"
        self.pack.mkdir()
        (self.pack / "manifest.json").write_text(PACK_MANIFEST)
        self.defaults(**{"owner.timezone": "UTC"})
        self.store = self.root / "__data" / "kaggle" / SLUG
        self.folder = self.store / "runs"
        self.file = self.store / "resume.json"
        self.status = self.root / "reports" / "status.json"

    def defaults(self, **settings):
        (self.pack / "defaults.json").write_text(json.dumps(settings))

    def private(self, **settings):
        (self.pack / ".memory").mkdir(exist_ok=True)
        (self.pack / ".memory" / "config.json").write_text(json.dumps(settings))

    def put(self, rid, **fields):
        """A record as a plain JSON file, as kaggle_runs.py writes it."""
        self.folder.mkdir(parents=True, exist_ok=True)
        doc = {"id": rid, "what": "A run.", "owner": "worker-1", "state": "ready", "ready_at": z(-60),
               "updated_at": z(-30), **fields}
        (self.folder / f"{rid}.json").write_text(json.dumps(doc))

    def ended(self, rid, minutes, state="done", **fields):
        """A record that ended `minutes` from the tests' clock."""
        self.put(rid, **{"state": state, "ran": state == "done", "ended_at": z(minutes), "updated_at": z(minutes),
                         **fields})

    def lines(self, *lines):
        """The status JSON with these research lines."""
        self.status.parent.mkdir(exist_ok=True)
        self.status.write_text(json.dumps({"competition": SLUG, "research": {"lines": lines}}))

    def go(self, *args, minutes=0.0):
        """(exit code, stdout, stderr) of one call, `minutes` after the tests' clock."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = M.main([SLUG, "--root", str(self.root), *args], now=at(minutes))
            except SystemExit as e:  # argparse's own exit
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def ok(self, *args, minutes=0.0):
        """What a call that is done prints."""
        code, out, err = self.go(*args, minutes=minutes)
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(out.endswith("\n"))
        return out

    def show(self, *args, minutes=0.0):
        """The lines of the summary."""
        return self.ok(*args, minutes=minutes)[:-1].split("\n")

    def refused(self, *args, code=2, minutes=0.0):
        """The one line on stderr of a call that is refused; it prints nothing."""
        got, out, err = self.go(*args, minutes=minutes)
        self.assertEqual((got, out), (code, ""), err)
        self.assertTrue(err.startswith("kaggle_resume: ") and err.count("\n") == 1 and "Traceback" not in err, err)
        return err

    def doc(self):
        return json.loads(self.file.read_text())

    def tree(self):
        """Every file and folder under the root, with its size, its time and its content."""
        out = {}
        for p in sorted(self.root.rglob("*")):
            st = p.lstat()
            out[str(p.relative_to(self.root))] = ("link" if p.is_symlink() else "folder" if p.is_dir() else
                                                  (st.st_size, st.st_mtime_ns, sha(p.read_bytes())))
        return out


class ShowTests(Resume):
    def test_nothing_recorded_and_no_checkpoint(self):
        # the slug's folder is there, and empty: a project with no run yet
        self.store.mkdir(parents=True)
        before = self.tree()
        self.assertEqual(self.show(), [NO_CHECKPOINT, "0 items, page 1 of 1.", "Nothing is open."])
        self.assertEqual(self.show("show"), self.show())
        # no file and no folder is made
        self.assertEqual(self.tree(), before)

    def test_a_slug_with_no_folder_is_said(self):
        # as a mistyped slug has none: that is not a project with nothing open
        before = self.tree()
        with working_in(self.root):
            got = self.show()
            self.assertEqual(self.show("show"), got)
        self.assertEqual(got, [NO_CHECKPOINT, "0 items, page 1 of 1.",
                               f'No records for "{SLUG}" under __data/kaggle: check the slug.'])
        # no file and no folder is made
        self.assertEqual(self.tree(), before)
        self.assertFalse((self.root / "__data").exists())

    def test_a_slug_with_no_folder_names_the_slugs_found_there(self):
        for name in ("other-b", "other-a"):
            (self.store.parent / name / "runs").mkdir(parents=True)
        # a file and a hidden folder are no slug folder
        (self.store.parent / "notes.txt").write_text("x")
        (self.store.parent / ".cache").mkdir()
        said = f'No records for "{SLUG}" under __data/kaggle: check the slug.'
        with working_in(self.root):
            self.assertEqual(self.show(), [NO_CHECKPOINT, "0 items, page 1 of 1.",
                                           f"{said} Found there: other-a, other-b."])
            # five names at most, then how many more
            for i in range(5):
                (self.store.parent / f"s{i}").mkdir()
            self.assertEqual(self.show()[2], f"{said} Found there: other-a, other-b, s0, s1, s2 and 2 more.")
            # the slug's own folder, also an empty one, is a project with nothing open
            self.store.mkdir()
            self.assertEqual(self.show(), [NO_CHECKPOINT, "0 items, page 1 of 1.", "Nothing is open."])

    def test_a_slug_with_no_folder_is_said_below_the_lines_of_the_status_json(self):
        # a research line is the project's, whatever the slug: the mistyped slug is still said
        self.lines(WIDE)
        with working_in(self.root):
            got = self.show()
        self.assertEqual(got[1], "1 item, page 1 of 1.")
        self.assertIn("BLOCKED", got)
        self.assertEqual(got[-1], f'No records for "{SLUG}" under __data/kaggle: check the slug.')

    def test_the_summary_writes_nothing(self):
        self.put("r1", state="running", started_at=z(-30))
        self.ended("e1", -40, "failed", needs="master", result="out of memory")
        (self.folder / "broken.json").write_text("{not json")
        self.lines(GAME, WIDE)
        before = self.tree()
        for args in ((), ("show",), ("--pins",), ("--lines", "5"), ("show", "--page", "1")):
            self.assertEqual(self.show(*args)[0], NO_CHECKPOINT)
        # no lock and no checkpoint beside the records
        self.assertEqual(self.tree(), before)
        self.assertEqual([p.name for p in self.store.iterdir()], ["runs"])
        # and with a checkpoint and a pin: the files stay as they are, to their times
        (self.root / "eval.json").write_text("0.81")
        self.ended("e2", -50, evidence="eval.json", **WELL)
        self.ok("pin", "e2")
        self.ok("checkpoint", minutes=-20)
        self.put("r2", state="waiting", waits_on="a GPU")
        before = self.tree()
        for args in ((), ("--pins",), ("--lines", "5", "--page", "1")):
            self.assertTrue(self.show(*args)[0].startswith("Since the checkpoint of 11:40 am (20 min ago): "))
        self.assertEqual(self.tree(), before)

    def test_after_a_checkpoint_nothing_changed(self):
        self.ended("e1", -300, result="0.81 on the holdout", **WELL)
        # a failed run that waits for the master, and was acked: handled, and no news
        self.ended("e2", -200, "failed", test="none", launch="n/a", result="out of memory", needs="master",
                   seen_at=z(-200))
        self.lines(GAME, OLD)
        self.assertEqual(self.ok("checkpoint", minutes=-60), "Checkpoint saved 11:00 am: 2 runs, 2 research lines\n")
        want = ["Since the checkpoint of 11:00 am (60 min ago): 0 items, page 1 of 1.", NEXT_GAME, NOTHING]
        self.assertEqual(self.show(), want)
        # an ack alone stamps seen_at and updated_at: no change
        rec = json.loads((self.folder / "e1.json").read_text())
        (self.folder / "e1.json").write_text(json.dumps({**rec, "seen_at": z(-10), "updated_at": z(-10)}))
        self.assertEqual(self.show(), want)
        # the status JSON written again with the same lines: no change
        self.lines(GAME, OLD)
        self.assertEqual(self.show(), want)
        # any other field is one
        (self.folder / "e1.json").write_text(json.dumps({**rec, "result": "0.82 on the holdout"}))
        self.assertEqual(parts(self.show())["NEW"],
                         ["e1 done, ran yes, test pass, launch allowed: 0.82 on the holdout"])
        # a new checkpoint takes it in; the age counts on
        self.ok("checkpoint")
        self.assertEqual(self.show(minutes=180), ["Since the checkpoint of 12:00 pm (3.0 h ago): 0 items, page 1 of 1.",
                                                  NEXT_GAME, NOTHING])
        self.assertEqual(self.show(minutes=24 * 60)[0],
                         "Since the checkpoint of Dec 19 12:00 pm (24.0 h ago): 0 items, page 1 of 1.")

    def test_an_ack_by_kaggle_runs_is_no_change(self):
        # records a script wrote, or an older version of kaggle_runs.py: they lack fields, and the first write of
        # that tool, an ack too, fills them in
        self.ended("old", -90, "failed", result="out of memory")
        (self.root / "eval.json").write_text("0.81")
        self.ended("m1", -80, result="0.81 on the holdout", measured=True, evidence="eval.json", **WELL)
        self.ok("pin", "m1", minutes=-70)
        self.ok("checkpoint", minutes=-60)
        before = json.loads((self.folder / "old.json").read_text())

        def runs(*args):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(RUNS.main([SLUG, "--root", str(self.root), *args], now=at(-10)), 0)
            return out.getvalue()

        self.assertEqual(runs("ack", "old", "m1"), "seen: old, m1\n")
        after = json.loads((self.folder / "old.json").read_text())
        self.assertGreater(len(after), len(before))
        self.assertEqual({k: after[k] for k in before if k != "updated_at"},
                         {k: before[k] for k in before if k != "updated_at"})
        want = ["Since the checkpoint of 11:00 am (60 min ago): 0 items, page 1 of 1. 1 of 1 pinned result holds.",
                NOTHING]
        self.assertEqual(self.show(), want)
        # a field that is set is a change, of the record and under its pin
        runs("set", "old", "next=halve the batch")
        runs("set", "m1", "result=0.80 on the holdout")
        self.assertEqual(parts(self.show()), {
            "head": ["Since the checkpoint of 11:00 am (60 min ago): 3 items, page 1 of 1. 0 of 1 pinned result "
                     "holds."],
            "DECIDE": ["pin m1 no longer holds (its record changed): check it again before you rely on it",
                       "old failed, ran no: out of memory"],
            "NEW": ["m1 done, ran yes, test pass, launch allowed: 0.80 on the holdout"]})

    def test_the_parts_since_a_checkpoint(self):
        self.ended("old-done", -300, result="0.800 on the holdout", **WELL)
        self.put("gone", state="running", started_at=z(-200))
        self.put("will-end", state="running", started_at=z(-180))
        self.lines(GAME, {**WIDE, "state": "running"}, "Ensemble", OLD)
        self.assertEqual(self.ok("checkpoint", minutes=-120), "Checkpoint saved 10:00 am: 3 runs, 4 research lines\n")
        # what came after it
        self.ended("will-end", -60, started_at=z(-180), result="0.812 on the holdout", **WELL)
        self.ended("f-fail", -50, "failed", test="none", launch="n/a", result="out of memory")
        self.ended("t-fail", -40, test="fail", launch="held", result="0.795 on the holdout: no gain", once=True)
        self.ended("l-held", -30, test="pass", launch="held", result="0.801, inside the noise")
        self.ended("needs-m", -20, result="0.83 on the holdout", needs="master", next="enter it", **WELL)
        self.ended("x-cancel", -10, "cancelled", ran=None, result="cancelled: v8 replaces it")
        self.put("w-wait", state="waiting", waits_on="the GPU that eval-v6 holds (worker-1)", deadline="2026-12-20")
        self.put("r-run", state="running", phase="testing", what="Train v8", owner="worker-2", started_at=z(-30),
                 deadline="2026-12-19T18:00:00Z")
        self.put("r-long", state="running", what="Train v9", started_at=z(-90))
        self.put("r-ready", state="ready")
        self.put("late", state="running", started_at=z(-100), deadline="2026-12-19T11:00:00Z")
        (self.folder / "gone.json").unlink()
        (self.folder / "broken.json").write_text("{not json")
        self.lines({**GAME, "next": {**GAME["next"], "by": "2026-12-22"}}, WIDE, OLD,
                   {"name": "Fresh", "state": "waiting"})
        self.assertEqual(self.show(), [
            "Since the checkpoint of 10:00 am (2.0 h ago): 17 items, page 1 of 1.",
            "Next answer: Wider net: holdout score of the wide net, due Dec 22 6:30 pm",
            "DECIDE",
            "  gone was in the checkpoint and has no record now",
            "  broken.json is not JSON: fix or remove the file",
            "  needs-m done and waits for a decision of the master: enter it",
            "  f-fail failed, ran no, test none, launch n/a: out of memory",
            "  l-held done, ran yes, test pass, launch held: 0.801, inside the noise",
            "  t-fail done, ran yes, test fail, launch held: 0.795 on the holdout: no gain; it used up what it ran on",
            "  late running past its deadline 11:00 am: A run.",
            "BLOCKED",
            "  w-wait waits on the GPU that eval-v6 holds (worker-1), due Dec 20",
            "  line Wider net is blocked: the GPU that eval-v6 holds (worker-1)",
            "WORKING",
            "  r-long running since 10:30 am: Train v9 (worker-1)",
            "  r-run running, phase testing since 11:30 am, due 6:00 pm: Train v8 (worker-2)",
            "  r-ready ready since 11:00 am: A run. (worker-1)",
            "NEW",
            "  will-end done, ran yes, test pass, launch allowed: 0.812 on the holdout",
            "  x-cancel cancelled: v8 replaces it",
            "  line Fresh waiting",
            "  line P241 Game test running, next by Dec 22: win rate over 200 real games",
            "  line Ensemble is no longer listed"])

    def test_a_record_and_a_line_stand_in_the_first_part_they_fit(self):
        self.lines({**WIDE, "state": "running"})
        self.ok("checkpoint", minutes=-60)
        # failed, a problem that is new, and it needs the master: one item
        self.ended("both", -30, "failed", test="none", launch="n/a", result="out of memory", needs="master",
                   next="halve the batch", once=True)
        # waiting and past its deadline: under DECIDE, not under BLOCKED
        self.put("stuck", state="waiting", waits_on="a GPU", deadline="2026-12-18", what="Score v7")
        # a line that changed and is blocked: under BLOCKED, not under NEW
        self.lines(WIDE)
        lines = self.show()
        self.assertEqual(parts(lines), {
            "head": ["Since the checkpoint of 11:00 am (60 min ago): 3 items, page 1 of 1.",
                     "Next answer: Wider net: holdout score of the wide net, due Dec 22 6:30 pm"],
            "DECIDE": ["both failed and waits for a decision of the master: halve the batch",
                       "stuck waiting past its deadline Dec 18: Score v7"],
            "BLOCKED": ["line Wider net is blocked: the GPU that eval-v6 holds (worker-1)"]})
        self.assertEqual([sum(1 for x in lines if x.startswith(f"  {rid} ")) for rid in ("both", "stuck")], [1, 1])
        # once the decision is acked the failed run is still news of this checkpoint, as the problem it is
        rec = json.loads((self.folder / "both.json").read_text())
        (self.folder / "both.json").write_text(json.dumps({**rec, "seen_at": z(-5), "updated_at": z(-5)}))
        self.assertEqual(parts(self.show())["DECIDE"][0],
                         "both failed, ran no, test none, launch n/a: out of memory; it used up what it ran on")

    def test_without_a_checkpoint_the_open_work_and_the_pending_decisions(self):
        self.ended("e-well", -60, result="0.81", **WELL)
        self.ended("e-fail", -50, "failed", test="none", launch="n/a", result="out of memory")
        self.ended("d-master", -40, result="0.83 on the holdout", needs="master", **WELL)
        self.ended("d-owner", -30, "failed", result="the split leaks", needs="owner", next="drop the split")
        self.ended("d-acked", -20, result="0.84", needs="master", seen_at=z(-20), **WELL)
        self.ended("d-cancel", -10, "cancelled", needs="master", result="cancelled: v8 replaces it")
        self.put("o-run", state="running", started_at=z(-45))
        self.put("o-wait", state="waiting", waits_on="")
        self.put("o-ready", state="ready", owner="")
        (self.folder / "list.json").write_text("[1]")
        self.lines(GAME, {"name": "No word", "state": "blocked"},
                   {"name": "Next only", "state": "Blocked", "next": {"what": "a score"}})
        self.assertEqual(parts(self.show()), {
            "head": [NO_CHECKPOINT, "8 items, page 1 of 1.", NEXT_GAME],
            # the next step, else the result
            "DECIDE": ["list.json is not a JSON object: fix or remove the file",
                       "d-master done and waits for a decision of the master: 0.83 on the holdout",
                       "d-owner failed and waits for a decision of the owner: drop the split"],
            "BLOCKED": ["o-wait waits on (not said)",
                        "line Next only is blocked: a score",
                        "line No word is blocked: see the status JSON"],
            "WORKING": ["o-run running since 11:15 am: A run. (worker-1)",
                        "o-ready ready since 11:00 am: A run. (?)"]})

    def test_the_order_inside_a_part(self):
        self.ok("checkpoint", minutes=-600)
        for rid, started in (("b-run", -30), ("a-run", -30), ("c-run", -300), ("d-run", None)):
            self.put(rid, state="running", started_at=started and z(started), updated_at=started and z(started))
        for rid in ("z-ready", "a-ready", "m-ready"):
            self.put(rid, state="ready")
        for rid in ("n2", "n10", "n1"):
            self.ended(rid, -5, **WELL)
        got = parts(self.show())
        # the longest first, then by ID; one that says no time last
        self.assertEqual([x.split()[0] for x in got["WORKING"]],
                         ["c-run", "a-run", "b-run", "d-run", "a-ready", "m-ready", "z-ready"])
        self.assertEqual(got["WORKING"][3], "d-run running: A run. (worker-1)")
        self.assertEqual([x.split()[0] for x in got["NEW"]], ["n1", "n10", "n2"])
        self.assertEqual(got["NEW"][0], "n1 done, ran yes, test pass, launch allowed: no result recorded")

    def test_the_next_answer_is_the_dashboards_line(self):
        self.put("r1", state="ready")
        # no line says when: no such line
        self.lines({"name": "No date", "state": "running", "next": {"what": "something"}})
        self.assertEqual(self.show()[:3], [NO_CHECKPOINT, "1 item, page 1 of 1.", "WORKING"])
        late = {"name": "Late", "state": "running", "next": {"what": "a score", "by": "2026-12-18"}}
        self.lines(GAME, late)
        self.assertEqual(self.show()[2], "Next answer: Late: a score, was due Dec 18 (LATE)")
        # one that was met is none
        self.lines({**late, "last": {"at": "2026-12-18", "result": "0.81"}})
        self.assertEqual(self.show()[2], "WORKING")

    def test_a_status_json_that_is_broken_is_said_and_no_line_is_compared(self):
        self.lines(GAME, OLD)
        self.put("r1", state="ready")
        self.ok("checkpoint", minutes=-60)
        kept = self.doc()["lines"]
        self.status.write_text("{not json")
        got = parts(self.show())
        self.assertEqual(got["DECIDE"], ["reports/status.json is not JSON: the research lines are not compared"])
        self.assertNotIn("NEW", got)
        # a checkpoint keeps the lines it had
        self.assertEqual(self.ok("checkpoint"), "Checkpoint saved 12:00 pm: 1 run, 2 research lines; "
                         "reports/status.json is not JSON: the research lines of the old checkpoint are kept\n")
        self.assertEqual(self.doc()["lines"], kept)
        self.lines(GAME, OLD)
        self.assertEqual(self.show()[3:], ["  r1 ready since 11:00 am: A run. (worker-1)"])
        # no status JSON is no line: those of the checkpoint are gone
        self.status.unlink()
        self.assertEqual(parts(self.show())["NEW"], ["line P199 is no longer listed", "line P241 is no longer listed"])

    def test_a_runs_folder_that_cannot_be_read_is_exit_3(self):
        self.store.mkdir(parents=True)
        self.folder.write_text("a file where the folder should be")
        for args in ((), ("checkpoint",), ("pin", "r1")):
            self.assertIn("cannot read the run records in ", self.refused(*args, code=3))
        self.assertFalse(self.file.exists())

    def test_bad_usage_is_exit_2(self):
        self.put("r1", state="ready")
        for args in (["--lines", "4"], ["--lines", "x"], ["--page", "x"], ["nope"], ["--root", "/no/such"], ["pin"],
                     ["unpin"], ["pin", "Bad_ID"], ["unpin", "r1", "Bad_ID"], ["--page", "2", "checkpoint"],
                     ["--pins", "unpin", "r1"], ["checkpoint", "--page", "2"], ["--lines", "9", "pin", "r1"]):
            with self.subTest(args=args):
                code, out, err = self.go(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err)
        self.assertIn("not a run ID", self.refused("pin", "Bad_ID"))
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            M.main(["bad/slug", "--root", str(self.root)])
        self.assertEqual((stop.exception.code, out.getvalue()), (2, ""))
        self.assertIn("not a competition slug", err.getvalue())
        self.assertEqual([p.name for p in self.store.iterdir()], ["runs"])


class CheckpointTests(Resume):
    def test_the_file(self):
        self.ended("e1", -60, result="0.81", **WELL)
        self.put("r1", state="running")
        (self.folder / "broken.json").write_text("{not json")
        twin = {"name": "Twin", "state": "running"}
        self.lines(GAME, WIDE, "Ensemble", twin, {**twin, "state": "waiting"}, {"state": "running"}, {"id": 7})
        # fields that hold what kaggle_runs.py writes where nothing was set, and one that says something
        self.put("full", state="running", line="", needs="none", measured=False, once=False, deadline=None, ran=None,
                 test=None, seen_at=None)
        self.put("no", state="running", ran=False, measured=0, line=" ")
        self.assertEqual(self.ok("checkpoint"), "Checkpoint saved 12:00 pm: 4 runs, 5 research lines\n")
        bare = {"what": "A run.", "owner": "worker-1", "state": "running", "ready_at": z(-60)}
        self.assertEqual(self.doc(), {
            "version": 1, "at": "2026-12-19T12:00:00Z",
            # a file that is no record is not in the baseline
            "runs": {**{rid: record_print(self.folder / f"{rid}.json") for rid in ("e1", "r1")},
                     # a field that is unset is as good as none; updated_at and seen_at are never in it
                     "full": sha(json.dumps({"id": "full", **bare}, sort_keys=True)),
                     "no": sha(json.dumps({"id": "no", **bare, "ran": False, "measured": 0, "line": " "},
                                          sort_keys=True))},
            # a line's key is its id, else its name; lines of one key are one entry; one with neither is left out
            "lines": {"7": lines_print({"id": 7}), "Ensemble": lines_print({"name": "Ensemble"}),
                      "P241": lines_print(GAME), "Twin": lines_print(twin, {**twin, "state": "waiting"}),
                      "Wider net": lines_print(WIDE)},
            "pins": {}})
        self.assertTrue(self.file.read_text().endswith("}\n"))
        # written whole under the lock of its folder; no temp file stays
        self.assertEqual(sorted(p.name for p in self.store.iterdir()), [".lock", "resume.json", "runs"])
        # a second one replaces it
        self.put("r2", state="ready")
        self.assertEqual(self.ok("checkpoint", minutes=5), "Checkpoint saved 12:05 pm: 5 runs, 5 research lines\n")
        self.assertEqual((self.doc()["at"], sorted(self.doc()["runs"])),
                         ("2026-12-19T12:05:00Z", ["e1", "full", "no", "r1", "r2"]))

    def test_with_nothing_recorded_it_is_an_empty_baseline(self):
        self.assertEqual(self.ok("checkpoint"), "Checkpoint saved 12:00 pm: 0 runs, 0 research lines\n")
        self.assertEqual(self.doc(), {"version": 1, "at": "2026-12-19T12:00:00Z", "runs": {}, "lines": {}, "pins": {}})
        self.assertEqual(self.show(minutes=1),
                         ["Since the checkpoint of 12:00 pm (1 min ago): 0 items, page 1 of 1.", NOTHING])

    def test_no_record_where_the_checkpoint_has_some_is_refused(self):
        self.ended("e1", -60, **WELL)
        self.ended("e2", -50, **WELL)
        self.ok("checkpoint", minutes=-30)
        raw = self.file.read_bytes()
        shutil.rmtree(self.folder)
        err = self.refused("checkpoint", code=3)
        self.assertIn("no run record in ", err)
        self.assertIn(", and the checkpoint has 2: is this the right machine and folder? Remove ", err)
        self.assertTrue(err.endswith("resume.json to start anew\n"))
        # the old file stays, byte for byte; also over a folder that holds only a file that is no record
        self.assertEqual(self.file.read_bytes(), raw)
        self.folder.mkdir()
        (self.folder / "broken.json").write_text("{not json")
        self.refused("checkpoint", code=3)
        self.assertEqual(self.file.read_bytes(), raw)
        # the summary tells what is missing
        self.assertEqual(parts(self.show())["DECIDE"], ["e1 was in the checkpoint and has no record now",
                                                        "e2 was in the checkpoint and has no record now",
                                                        "broken.json is not JSON: fix or remove the file"])
        # one record is enough
        self.ended("e3", -5, **WELL)
        self.assertEqual(self.ok("checkpoint"), "Checkpoint saved 12:00 pm: 1 run, 0 research lines\n")

    def test_a_file_that_is_no_checkpoint_stops_every_command(self):
        (self.root / "eval.json").write_text("0.81")
        self.ended("e1", -60, evidence="eval.json", **WELL)
        good = {"version": 1, "at": None, "runs": {}, "lines": {}, "pins": {}}
        pin = {"at": z(), "record": "x", "answers": "", "result": "", "files": {}}
        self.store.mkdir(parents=True, exist_ok=True)
        for raw in (b"{not json", b"", b"\xff\xfe", b"[]", b'"text"', json.dumps({**good, "version": 2}).encode(),
                    json.dumps({**good, "version": True}).encode(), json.dumps({**good, "version": "1"}).encode(),
                    json.dumps({k: v for k, v in good.items() if k != "at"}).encode(),
                    json.dumps({k: v for k, v in good.items() if k != "pins"}).encode(),
                    json.dumps({**good, "at": 5}).encode(), json.dumps({**good, "at": "yesterday"}).encode(),
                    json.dumps({**good, "runs": []}).encode(), json.dumps({**good, "runs": {"e1": 1}}).encode(),
                    json.dumps({**good, "lines": "none"}).encode(), json.dumps({**good, "pins": ["e1"]}).encode(),
                    json.dumps({**good, "pins": {"e1": "x"}}).encode(),
                    json.dumps({**good, "pins": {"e1": {**pin, "record": None}}}).encode(),
                    json.dumps({**good, "pins": {"e1": {**pin, "files": ["eval.json"]}}}).encode(),
                    json.dumps({**good, "pins": {"e1": {**pin, "roots": ["__out"]}}}).encode(),
                    json.dumps({**good, "pins": {"e1": {**pin, "roots": {"__out": 1}}}}).encode(),
                    json.dumps({**good, "pins": {"e1": {**pin, "roots": None}}}).encode()):
            self.file.write_bytes(raw)
            before = self.tree()
            for args in ((), ("--pins",), ("checkpoint",), ("pin", "e1"), ("unpin", "e1")):
                with self.subTest(raw=raw, args=args):
                    err = self.refused(*args, code=3)
                    self.assertIn("resume.json is no checkpoint of this tool", err)
                    # the file stays, and nothing is made beside it
                    self.assertEqual(self.tree(), before)
        # the shape itself is taken, a pin with or without its roots
        for pins in ({}, {"e1": pin}, {"e1": {**pin, "roots": {}}}, {"e1": {**pin, "roots": {"__out": "/elsewhere"}}}):
            self.file.write_text(json.dumps({**good, "pins": pins}))
            self.assertEqual(self.show()[0], NO_CHECKPOINT)


class PinTests(Resume):
    def result(self):
        """A run that ended well, its evidence file and a folder of two more files."""
        games = self.root / "runs" / "v7" / "games"
        (games / "sub").mkdir(parents=True)
        (games.parent / "eval.json").write_text('{"score": 0.812}')
        (games / "a.json").write_text("a")
        (games / "sub" / "b.json").write_text("b")
        self.ended("train-v7", -60, result="0.812 on the holdout, base 0.800", evidence="runs/v7/eval.json", **WELL)
        return games

    def test_pin_the_evidence_and_a_folder(self):
        games = self.result()
        self.assertEqual(self.ok("pin", "train-v7", str(games)),
                         "Pinned train-v7: its record and 3 files (ran yes, test pass, launch allowed)\n")
        # with no checkpoint yet: a file with the pin alone
        self.assertEqual(self.doc(), {"version": 1, "at": None, "runs": {}, "lines": {}, "pins": {"train-v7": {
            "at": "2026-12-19T12:00:00Z", "record": record_print(self.folder / "train-v7.json"),
            "answers": "ran yes, test pass, launch allowed", "result": "0.812 on the holdout, base 0.800",
            "files": {"runs/v7/eval.json": sha('{"score": 0.812}'), "runs/v7/games/a.json": sha("a"),
                      "runs/v7/games/sub/b.json": sha("b")}}}})
        # no linked root is declared: the pin names none
        self.assertNotIn("roots", self.doc()["pins"]["train-v7"])
        # the head counts it, and it is still no checkpoint
        self.assertEqual(self.show(), [NO_CHECKPOINT, "0 items, page 1 of 1. 1 of 1 pinned result holds.",
                                       "Nothing is open."])
        self.assertEqual(self.show("--pins", minutes=30), [
            NO_CHECKPOINT, "1 item, page 1 of 1. 1 of 1 pinned result holds.", "PINNED",
            "  train-v7 holds since 12:00 pm (3 files): ran yes, test pass, launch allowed: 0.812 on the holdout, "
            "base 0.800"])

    def test_a_pin_that_no_longer_holds(self):
        games = self.result()
        self.ok("pin", "train-v7", str(games))
        record = self.folder / "train-v7.json"
        raw = record.read_text()

        def decide():
            lines = self.show("--pins")
            return lines[1], parts(lines).get("DECIDE"), parts(lines).get("PINNED")

        def stale(reason):
            # a part with no item has no heading: no PINNED
            return ("1 item, page 1 of 1. 0 of 1 pinned result holds.",
                    [f"pin train-v7 no longer holds ({reason}): check it again before you rely on it"], None)

        held = decide()
        self.assertEqual(held, ("1 item, page 1 of 1. 1 of 1 pinned result holds.", None, [
            "train-v7 holds since 12:00 pm (3 files): ran yes, test pass, launch allowed: 0.812 on the holdout, base "
            "0.800"]))
        # a pinned file changed, and is as it was again
        (games.parent / "eval.json").write_text('{"score": 0.999}')
        self.assertEqual(decide(), stale("runs/v7/eval.json changed"))
        (games.parent / "eval.json").write_text('{"score": 0.812}')
        self.assertEqual(decide(), held)
        # a pinned file is gone, or is no regular file any more
        (games / "a.json").unlink()
        self.assertEqual(decide(), stale("runs/v7/games/a.json is gone"))
        (games / "a.json").symlink_to(games / "sub" / "b.json")
        self.assertEqual(decide(), stale("runs/v7/games/a.json changed"))
        (games / "a.json").unlink()
        (games / "a.json").write_text("a")
        self.assertEqual(decide(), held)
        # a file more in the folder is no change: the pin names its files
        (games / "c.json").write_text("c")
        self.assertEqual(decide(), held)
        # a file that cannot be read cannot be compared; one over the size limit changed, and is not read
        if hasattr(os, "geteuid") and os.geteuid():  # root reads any file
            os.chmod(games / "a.json", 0)
            self.assertEqual(decide(), stale("runs/v7/games/a.json cannot be read"))
            os.chmod(games / "a.json", 0o644)
        with mock.patch.object(M, "FILE_MAX", 3), mock.patch.object(M, "digest", side_effect=AssertionError):
            self.assertEqual(decide(), stale("runs/v7/eval.json changed"))
        self.assertEqual(decide(), held)
        # an ack alone changes no record; any other field does
        rec = json.loads(raw)
        record.write_text(json.dumps({**rec, "seen_at": z(5), "updated_at": z(5)}))
        self.assertEqual(decide(), held)
        record.write_text(json.dumps({**rec, "result": "0.700 on the holdout"}))
        self.assertEqual(decide(), stale("its record changed"))
        record.unlink()
        self.assertEqual(decide(), stale("its record is gone"))
        # the record's change comes first
        record.write_text(json.dumps({**rec, "result": "0.700 on the holdout"}))
        (games.parent / "eval.json").unlink()
        self.assertEqual(decide(), stale("its record changed"))
        # a new pin replaces the old one: its files are the evidence that is there and the paths named
        self.assertEqual(self.ok("pin", "train-v7", str(games / "a.json"), minutes=10),
                         "Pinned train-v7: its record and 1 file (ran yes, test pass, launch allowed)\n")
        pin = self.doc()["pins"]["train-v7"]
        self.assertEqual((pin["at"], pin["result"], list(pin["files"])),
                         ("2026-12-19T12:10:00Z", "0.700 on the holdout", ["runs/v7/games/a.json"]))
        self.assertEqual(self.show("--pins", minutes=10)[1], "1 item, page 1 of 1. 1 of 1 pinned result holds.")

    def test_a_checkpoint_keeps_the_pins_that_hold_and_drops_the_others(self):
        games = self.result()
        (self.root / "runs" / "v6.json").write_text("0.79")
        self.ended("eval-v6", -90, "failed", test="none", launch="n/a", evidence=str(self.root / "runs" / "v6.json"))
        self.ended("eval-v5", -95, evidence="runs/v6.json", **WELL)
        self.ok("checkpoint", minutes=-80)
        self.ok("pin", "train-v7", str(games), minutes=-50)
        # the evidence by an absolute path inside the root
        self.assertEqual(self.ok("pin", "eval-v6", minutes=-50),
                         "Pinned eval-v6: its record and 1 file (ran no, test none, launch n/a)\n")
        self.ok("pin", "eval-v5", minutes=-50)
        self.assertEqual(list(self.doc()["pins"]["eval-v6"]["files"]), ["runs/v6.json"])
        self.assertEqual(self.show()[0], "Since the checkpoint of 10:40 am (80 min ago): 0 items, page 1 of 1. "
                                         "3 of 3 pinned results hold.")
        (self.root / "runs" / "v6.json").write_text("0.78")
        self.assertEqual(self.show(), [
            "Since the checkpoint of 10:40 am (80 min ago): 2 items, page 1 of 1. 1 of 3 pinned results hold.",
            "DECIDE",
            "  pin eval-v5 no longer holds (runs/v6.json changed): check it again before you rely on it",
            "  pin eval-v6 no longer holds (runs/v6.json changed): check it again before you rely on it"])
        self.assertEqual(self.ok("checkpoint"),
                         "Checkpoint saved 12:00 pm: 3 runs, 0 research lines; 1 pinned result kept; dropped 2 that "
                         "no longer hold (eval-v5: runs/v6.json changed; eval-v6: runs/v6.json changed)\n")
        self.assertEqual(list(self.doc()["pins"]), ["train-v7"])
        self.assertEqual(self.show(), ["Since the checkpoint of 12:00 pm (0 min ago): 0 items, page 1 of 1. "
                                       "1 of 1 pinned result holds.", NOTHING])
        # one dropped
        self.ok("pin", "eval-v6")
        (self.root / "runs" / "v6.json").unlink()
        self.assertEqual(self.ok("checkpoint"),
                         "Checkpoint saved 12:00 pm: 3 runs, 0 research lines; 1 pinned result kept; dropped 1 that "
                         "no longer holds (eval-v6: runs/v6.json is gone)\n")
        # unpin: one line, exit 0 either way
        self.assertEqual(self.ok("unpin", "train-v7"), "Unpinned train-v7\n")
        self.assertEqual(self.ok("unpin", "train-v7"), "train-v7 was not pinned\n")
        self.assertEqual(self.doc()["pins"], {})
        self.ok("pin", "train-v7")
        self.assertEqual(self.ok("unpin", "eval-v6", "train-v7", "eval-v5"),
                         "Unpinned train-v7; eval-v6, eval-v5 were not pinned\n")
        # the checkpoint stays as it was
        self.assertEqual((self.doc()["at"], len(self.doc()["runs"])), ("2026-12-19T12:00:00Z", 3))

    def test_unpin_with_no_file_writes_nothing(self):
        self.put("r1", state="ready")
        before = self.tree()
        self.assertEqual(self.ok("unpin", "r1"), "r1 was not pinned\n")
        self.assertEqual(self.tree(), before)

    def test_the_evidence_counts_only_as_a_file_inside_the_root(self):
        outside = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        (outside / "eval.json").write_text("0.81")
        (self.root / "runs").mkdir()
        (self.root / "real.json").write_text("0.81")
        (self.root / "link.json").symlink_to(self.root / "real.json")
        for i, evidence in enumerate(("", "see the log of worker-2", "runs", "missing.json", "link.json",
                                      str(outside / "eval.json"), "../" + outside.name + "/eval.json")):
            with self.subTest(evidence=evidence):
                self.ended(f"e{i}", -60, evidence=evidence, **WELL)
                self.assertIn("a result with no file to pin cannot be reused: name its evidence",
                              self.refused("pin", f"e{i}"))
                # a path named with it is what is pinned
                self.assertEqual(self.ok("pin", f"e{i}", str(self.root / "real.json")),
                                 f"Pinned e{i}: its record and 1 file (ran yes, test pass, launch allowed)\n")
        # a record with no answer: the pin says none
        self.put("bare", state="done", evidence="real.json")
        self.assertEqual(self.ok("pin", "bare"), "Pinned bare: its record and 1 file\n")
        self.assertEqual(parts(self.show("--pins"))["PINNED"][0], "bare holds since 12:00 pm (1 file)")

    def test_what_is_refused_writes_nothing(self):
        games = self.result()
        self.ok("checkpoint", minutes=-30)
        outside = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, outside, ignore_errors=True)
        (outside / "eval.json").write_text("0.81")
        (self.root / "link.json").symlink_to(games / "a.json")
        (self.root / "way").symlink_to(outside)
        many = self.root / "many"
        many.mkdir()
        for i in range(201):
            (many / f"f{i:03d}.txt").write_text(str(i))
        self.put("open-run", state="running", evidence="runs/v7/eval.json")
        self.ended("stopped", -5, "cancelled", evidence="runs/v7/eval.json")
        self.ended("no-file", -5, **WELL)
        (self.folder / "broken.json").write_text("{not json")
        before = self.tree()
        for args, said in (
                (("open-run",), "open-run is running: only a run that is done or failed has a result to pin"),
                (("stopped",), "stopped is cancelled: only a run that is done or failed"),
                (("nope",), "no run record nope in "),
                (("broken",), "broken.json is not JSON: fix or remove the file"),
                (("no-file",), "a result with no file to pin cannot be reused: name its evidence"),
                (("train-v7", str(outside / "eval.json")), "eval.json is outside the project root"),
                (("train-v7", str(self.root / "way" / "eval.json")), "eval.json is outside the project root"),
                (("train-v7", str(self.root / "link.json")), "link.json is a symlink"),
                (("train-v7", str(self.root / "missing.json")), "missing.json is not there"),
                (("train-v7", str(games), str(many)), "many has more than 200 files: name the files")):
            with self.subTest(args=args):
                self.assertIn(said, self.refused("pin", *args))
                self.assertEqual(self.tree(), before)
        # a file over the size limit, and one that changes while it is read
        with mock.patch.object(M, "FILE_MAX", 10):
            self.assertIn("runs/v7/eval.json is over 0 MB: pin its manifest or its hash file instead",
                          self.refused("pin", "train-v7"))
        self.assertEqual(self.tree(), before)
        digest = M.digest

        def grows(path):
            value = digest(path)
            with open(path, "a") as f:
                f.write("more")
            return value

        with mock.patch.object(M, "digest", grows):
            self.assertIn("runs/v7/eval.json changed while it was read", self.refused("pin", "train-v7"))
        self.assertEqual({k: v for k, v in self.tree().items() if not k.endswith("eval.json")},
                         {k: v for k, v in before.items() if not k.endswith("eval.json")})
        self.assertEqual(self.doc()["pins"], {})
        # a file that cannot be read is the tool's failure, exit 3, and nothing is written either
        if hasattr(os, "geteuid") and os.geteuid():  # root reads any file
            before = self.tree()
            os.chmod(games / "a.json", 0)
            self.assertIn("cannot read ", self.refused("pin", "train-v7", str(games), code=3))
            os.chmod(games / "a.json", 0o644)
            self.assertEqual(self.tree(), before)
        # 200 files in a folder are taken, and a link inside a folder is no file of it
        (many / "f200.txt").unlink()
        (many / "link.txt").symlink_to(games / "a.json")
        self.assertEqual(self.ok("pin", "no-file", str(many)),
                         "Pinned no-file: its record and 200 files (ran yes, test pass, launch allowed)\n")
        self.assertNotIn("many/link.txt", self.doc()["pins"]["no-file"]["files"])


class LinkedRootTests(Resume):
    """A project whose top-level __out is a link to a folder on another drive, as its pack may declare."""

    def setUp(self):
        super().setUp()
        self.drive = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.drive, ignore_errors=True)
        self.out = self.drive / "out"
        (self.out / "x").mkdir(parents=True)
        (self.out / "x" / "result.json").write_text('{"score": 0.812}')
        (self.out / "x" / "stdout").write_text("done")
        (self.root / "__out").symlink_to(self.out)
        self.link = self.root / "__out"
        self.files = {"__out/x/result.json": sha('{"score": 0.812}'), "__out/x/stdout": sha("done")}
        self.roots = {"__out": str(self.out)}
        self.ended("train-v7", -60, result="0.812 on the holdout", **WELL)

    def declare(self, *names):
        (self.pack / "housekeeping.json").write_text(json.dumps({"keep": ["reports"], "linked_roots": list(names)}))

    def pin(self, rid="train-v7"):
        return self.doc()["pins"][rid]

    def outside(self, text, pack=None):
        """The refusal of a path that has no place in the project."""
        return (f"kaggle_resume: {text} is outside the project root {self.root} and its declared linked roots "
                f'("linked_roots" in {pack or self.pack}/housekeeping.json)\n')

    def stale(self, reason, rid="train-v7"):
        return [NO_CHECKPOINT, "1 item, page 1 of 1. 0 of 1 pinned result holds.", "DECIDE",
                f"  pin {rid} no longer holds ({reason}): check it again before you rely on it"]

    def test_a_declared_linked_root_is_inside_the_project(self):
        # a name that is declared and is no link, as __data is here, counts for nothing
        self.assertFalse((self.root / "__data").is_symlink())
        self.declare("__data", "__out")
        said = "Pinned train-v7: its record and {} (ran yes, test pass, launch allowed)\n"
        # a relative PATH, from inside the project
        with working_in(self.root):
            self.assertEqual(self.ok("pin", "train-v7", "__out/x"), said.format("2 files"))
        self.assertEqual(self.pin(), {
            "at": "2026-12-19T12:00:00Z", "record": record_print(self.folder / "train-v7.json"),
            "answers": "ran yes, test pass, launch allowed", "result": "0.812 on the holdout", "files": self.files,
            # the link it went through, and where that pointed
            "roots": self.roots})
        # the same file by its path on the other side has the same name
        self.assertEqual(self.ok("pin", "train-v7", str(self.out / "x" / "stdout")), said.format("1 file"))
        self.assertEqual((self.pin()["files"], self.pin()["roots"]), ({"__out/x/stdout": sha("done")}, self.roots))
        # the linked root itself is its folder, however it is named
        (self.out / "top.txt").write_text("top")
        for text in ("__out", "./__out/", str(self.link), str(self.out)):
            with self.subTest(text=text), working_in(self.root):
                self.ok("unpin", "train-v7")
                self.assertEqual(self.ok("pin", "train-v7", text), said.format("3 files"))
                self.assertEqual((self.pin()["files"], self.pin()["roots"]),
                                 ({**self.files, "__out/top.txt": sha("top")}, self.roots))
        # the summary counts it as holding, lists it, and writes nothing
        before = self.tree()
        self.assertEqual(self.show("--pins"), [
            NO_CHECKPOINT, "1 item, page 1 of 1. 1 of 1 pinned result holds.", "PINNED",
            "  train-v7 holds since 12:00 pm (3 files): ran yes, test pass, launch allowed: 0.812 on the holdout"])
        self.assertEqual(self.tree(), before)
        # with a file under the root too: the roots are the links it went through, and a pin with none has no key
        (self.root / "eval.json").write_text("0.81")
        self.ok("pin", "train-v7", str(self.root / "eval.json"), str(self.link / "x"))
        self.assertEqual((self.pin()["files"], self.pin()["roots"]),
                         ({"eval.json": sha("0.81"), **self.files}, self.roots))
        self.assertEqual(list(self.pin()["files"]), sorted(self.pin()["files"]))
        self.assertEqual(self.show()[1], "0 items, page 1 of 1. 1 of 1 pinned result holds.")
        self.ok("pin", "train-v7", str(self.root / "eval.json"))
        self.assertNotIn("roots", self.pin())

    def test_of_two_linked_roots_the_inner_one_names_the_file(self):
        (self.root / "__jobs").symlink_to(self.out / "x")
        self.declare("__out", "__jobs")
        self.ok("pin", "train-v7", str(self.out / "x" / "stdout"), str(self.out))
        self.assertEqual((self.pin()["files"], self.pin()["roots"]), (
            {"__jobs/result.json": sha('{"score": 0.812}'), "__jobs/stdout": sha("done")},
            {"__jobs": str(self.out / "x")}))
        self.assertEqual(self.show()[1], "0 items, page 1 of 1. 1 of 1 pinned result holds.")

    def test_a_link_that_is_not_declared_is_outside(self):
        (self.root / "real").mkdir()
        (self.root / "file-link").symlink_to(self.out / "x" / "stdout")
        (self.root / "dangling").symlink_to(self.drive / "nowhere")
        self.ended("with-evidence", -50, evidence="__out/x/result.json", **WELL)
        # no file, a file that is not JSON, other shapes, and names that are no linked root
        for raw in (None, "{not json", "", json.dumps(["__out"]), json.dumps({"linked_roots": "__out"}),
                    json.dumps({"linked_roots": {"__out": True}}), json.dumps({"linked_roots": None}),
                    json.dumps({"roots": ["__out"]}),
                    json.dumps({"linked_roots": [["__out"], 7, None, "", ".", "..", "__out/x", "./__out", "__out/",
                                                 "nope", "real", "file-link", "dangling"]})):
            with self.subTest(raw=raw):
                if raw is None:
                    (self.pack / "housekeeping.json").unlink(missing_ok=True)
                else:
                    (self.pack / "housekeeping.json").write_text(raw)
                before = self.tree()
                for text in (str(self.link / "x"), str(self.link / "x" / "stdout"), str(self.out / "x")):
                    self.assertEqual(self.refused("pin", "train-v7", text), self.outside(text))
                with working_in(self.root):
                    self.assertEqual(self.refused("pin", "train-v7", "__out/x"), self.outside("__out/x", "aipack"))
                # the link itself is a symlink like any other
                self.assertIn("__out is a symlink: name the file itself",
                              self.refused("pin", "train-v7", str(self.link)))
                # and evidence under it does not count, without a word
                self.assertIn("a result with no file to pin cannot be reused: name its evidence",
                              self.refused("pin", "with-evidence"))
                self.assertEqual(self.tree(), before)
        self.assertFalse(self.file.exists())
        # a project with no pack: the text names the file plainly
        shutil.rmtree(self.pack)
        self.assertEqual(self.refused("pin", "train-v7", str(self.out / "x")),
                         self.outside(str(self.out / "x"), "<pack>"))

    def test_a_link_to_the_root_or_above_it_is_no_linked_root(self):
        # the other drive stands beside the project here: both are reached through a link to the folder above
        self.assertEqual(self.drive.parent, self.root.parent)
        (self.root / "up").symlink_to(self.root.parent)
        (self.root / "top").symlink_to("/")
        (self.root / "self").symlink_to(self.root)
        self.declare("up", "top", "self")
        before = self.tree()
        for text in (str(self.root / "up" / self.drive.name / "out" / "x" / "stdout"),
                     str(self.root / "top") + str(self.out / "x" / "stdout"), str(self.out / "x" / "stdout")):
            with self.subTest(text=text):
                self.assertEqual(self.refused("pin", "train-v7", text), self.outside(text))
        for name in ("up", "top", "self"):
            self.assertIn(f"{name} is a symlink: name the file itself",
                          self.refused("pin", "train-v7", str(self.root / name)))
        self.assertEqual(self.tree(), before)
        # a file under the root that is reached through such a link has its place under the root, as it had
        (self.root / "eval.json").write_text("0.81")
        self.ok("pin", "train-v7", str(self.root / "up" / self.root.name / "eval.json"))
        self.assertEqual(self.pin()["files"], {"eval.json": sha("0.81")})
        self.assertNotIn("roots", self.pin())

    def test_a_link_inside_a_linked_root_does_not_lead_out_of_it(self):
        self.declare("__out")
        away = self.drive / "away"
        away.mkdir()
        (away / "file").write_text("away")
        (self.out / "esc").symlink_to(away)
        (self.out / "x" / "esc").symlink_to(away)
        (self.out / "x" / "link.txt").symlink_to(away / "file")
        before = self.tree()
        for text in (str(self.link / "esc" / "file"), str(self.link / "x" / "esc" / "file"), str(away / "file")):
            self.assertEqual(self.refused("pin", "train-v7", text), self.outside(text))
        for text in (str(self.link / "esc"), str(self.link / "x" / "esc"), str(self.link / "x" / "link.txt")):
            self.assertIn(" is a symlink: name the file itself", self.refused("pin", "train-v7", text))
        self.assertEqual(self.tree(), before)
        # a folder that holds such links is pinned without them
        for text in (str(self.link), str(self.link / "x")):
            self.assertEqual(self.ok("pin", "train-v7", text),
                             "Pinned train-v7: its record and 2 files (ran yes, test pass, launch allowed)\n")
            self.assertEqual(self.pin()["files"], self.files)

    def test_evidence_under_a_linked_root_is_pinned(self):
        self.declare("__out")
        for evidence in ("__out/x/result.json", str(self.link / "x" / "result.json"),
                         str(self.out / "x" / "result.json")):
            with self.subTest(evidence=evidence):
                self.ended("train-v7", -60, evidence=evidence, **WELL)
                self.ok("unpin", "train-v7")
                self.assertEqual(self.ok("pin", "train-v7"),
                                 "Pinned train-v7: its record and 1 file (ran yes, test pass, launch allowed)\n")
                self.assertEqual((self.pin()["files"], self.pin()["roots"]),
                                 ({"__out/x/result.json": sha('{"score": 0.812}')}, self.roots))
        self.assertEqual(self.show()[1], "0 items, page 1 of 1. 1 of 1 pinned result holds.")
        # evidence that is a link itself, the linked root itself, or beside it on the other drive: it does not count
        (self.out / "x" / "link.json").symlink_to(self.out / "x" / "result.json")
        (self.drive / "beside.json").write_text("0.81")
        for evidence in ("__out/x/link.json", "__out", "__out/x", str(self.drive / "beside.json")):
            with self.subTest(evidence=evidence):
                self.ended("no-file", -60, evidence=evidence, **WELL)
                self.assertIn("a result with no file to pin cannot be reused: name its evidence",
                              self.refused("pin", "no-file"))

    def test_a_linked_root_that_points_elsewhere_makes_the_pin_stale(self):
        self.declare("__out")
        self.ok("pin", "train-v7", str(self.link / "x"))
        held = [NO_CHECKPOINT, "0 items, page 1 of 1. 1 of 1 pinned result holds.", "Nothing is open."]
        gone = self.stale("__out points elsewhere now")
        self.assertEqual(self.show(), held)
        # the same files, byte for byte, in another folder
        shutil.copytree(self.out, self.drive / "copy")
        self.link.unlink()
        self.link.symlink_to(self.drive / "copy")
        self.assertEqual(self.show(), gone)
        self.link.unlink()
        self.link.symlink_to(self.out)
        self.assertEqual(self.show(), held)
        # no longer declared, in whatever way
        for raw in (json.dumps({"linked_roots": []}), json.dumps({"linked_roots": ["__data"]}), "{not json", None):
            with self.subTest(raw=raw):
                if raw is None:
                    (self.pack / "housekeeping.json").unlink()
                else:
                    (self.pack / "housekeeping.json").write_text(raw)
                self.assertEqual(self.show(), gone)
        self.declare("__out")
        self.assertEqual(self.show(), held)
        # the link gone, and a folder of that name with the same files in its place
        self.link.unlink()
        self.assertEqual(self.show(), gone)
        shutil.copytree(self.out, self.link)
        self.assertEqual(self.show(), gone)
        shutil.rmtree(self.link)
        self.link.symlink_to(self.out)
        self.assertEqual(self.show(), held)
        # a checkpoint keeps the pin while it holds, with its roots, then drops it and names the reason
        self.assertEqual(self.ok("checkpoint"),
                         "Checkpoint saved 12:00 pm: 1 run, 0 research lines; 1 pinned result kept\n")
        self.assertEqual(self.pin()["roots"], self.roots)
        self.declare()
        self.assertEqual(self.ok("checkpoint"), "Checkpoint saved 12:00 pm: 1 run, 0 research lines; dropped 1 that "
                                                "no longer holds (train-v7: __out points elsewhere now)\n")
        self.assertEqual(self.doc()["pins"], {})

    def test_a_folder_swapped_for_a_link_makes_the_pin_stale(self):
        self.declare("__out")
        inner = self.root / "reports" / "x"
        inner.mkdir(parents=True)
        (inner / "eval.json").write_text("0.81")
        self.ended("eval-v6", -50, **WELL)
        self.ok("pin", "train-v7", str(self.link / "x"))
        self.ok("pin", "eval-v6", str(inner))
        held = [NO_CHECKPOINT, "0 items, page 1 of 1. 2 of 2 pinned results hold.", "Nothing is open."]
        self.assertEqual(self.show(), held)
        # a folder on the way is now a link to a copy, byte for byte: under the linked root, and under the root
        for folder in (self.out / "x", inner):
            shutil.copytree(folder, folder.parent / "copy")
            shutil.rmtree(folder)
            folder.symlink_to(folder.parent / "copy")
        self.assertEqual(self.show(), [
            NO_CHECKPOINT, "2 items, page 1 of 1. 0 of 2 pinned results hold.", "DECIDE",
            "  pin eval-v6 no longer holds (reports/x/eval.json is not where it was pinned): check it again before "
            "you rely on it",
            "  pin train-v7 no longer holds (__out/x/result.json is not where it was pinned): check it again before "
            "you rely on it"])
        self.assertEqual(self.ok("checkpoint"),
                         "Checkpoint saved 12:00 pm: 2 runs, 0 research lines; dropped 2 that no longer hold (eval-v6: "
                         "reports/x/eval.json is not where it was pinned; train-v7: __out/x/result.json is not where "
                         "it was pinned)\n")
        # a folder that is real again holds what was pinned
        for folder in (self.out / "x", inner):
            folder.unlink()
            (folder.parent / "copy").rename(folder)
        self.ok("pin", "train-v7", str(self.link / "x"))
        self.ok("pin", "eval-v6", str(inner))
        want = "Since the checkpoint of 12:00 pm (0 min ago): 0 items, page 1 of 1. 2 of 2 pinned results hold."
        self.assertEqual(self.show()[0], want)
        # the reasons there were stay as they were: a file that is a link itself changed, one that is not there is gone
        (self.out / "x" / "stdout").unlink()
        self.assertEqual(parts(self.show())["DECIDE"], ["pin train-v7 no longer holds (__out/x/stdout is gone): check "
                                                        "it again before you rely on it"])
        (self.out / "x" / "stdout").symlink_to(self.out / "x" / "result.json")
        self.assertEqual(parts(self.show())["DECIDE"], ["pin train-v7 no longer holds (__out/x/stdout changed): check "
                                                        "it again before you rely on it"])
        (self.out / "x" / "stdout").unlink()
        (self.out / "x" / "stdout").write_text("other")
        self.assertEqual(parts(self.show())["DECIDE"], ["pin train-v7 no longer holds (__out/x/stdout changed): check "
                                                        "it again before you rely on it"])
        (self.out / "x" / "stdout").write_text("done")
        self.assertEqual(self.show()[0], want)


class PagingTests(Resume):
    def test_45_items_are_three_pages(self):
        for i in range(45):
            self.put(f"r{i:02d}", state="ready")
        first = self.show()
        self.assertEqual(first[:3], [NO_CHECKPOINT, "45 items, page 1 of 3.", "WORKING"])
        self.assertEqual(first[3:], [f"  r{i:02d} ready since 11:00 am: A run. (worker-1)" for i in range(20)]
                         + ["More: --page 2"])
        second = self.show("--page", "2")
        self.assertEqual((second[1:3], second[3][:5], second[-2][:5], second[-1]),
                         (["45 items, page 2 of 3.", "WORKING"], "  r20", "  r39", "More: --page 3"))
        last = self.show("show", "--page", "3")
        self.assertEqual((last[1:3], [x[:5] for x in last[3:]]),
                         (["45 items, page 3 of 3.", "WORKING"], [f"  r{i}" for i in range(40, 45)]))
        # --lines; 5 is the least
        small = self.show("--lines", "5", "--page", "9")
        self.assertEqual((small[1], len(small)), ("45 items, page 9 of 9.", 8))
        self.assertEqual(self.show("--lines", "45")[-1][:5], "  r44")
        self.assertEqual(self.show("--page", "2", "--lines", "44")[2:], ["WORKING", first[3].replace("r00", "r44")])
        # a page that does not exist
        for args in (("--page", "4"), ("--page", "0"), ("--page", "-1"), ("--lines", "45", "--page", "2")):
            pages = 1 if "--lines" in args else 3
            self.assertEqual(self.refused(*args), f"kaggle_resume: page must be 1 to {pages}\n")

    def test_a_heading_stands_only_over_the_items_of_its_page(self):
        self.ok("checkpoint", minutes=-60)
        for i in range(3):
            self.ended(f"f{i}", -10, "failed", result="it broke")
            self.put(f"w{i}", state="waiting", waits_on="a GPU")
            self.put(f"r{i}", state="ready")
            self.ended(f"n{i}", -10, **WELL)
        got = [parts(self.show("--lines", "5", "--page", str(page))) for page in (1, 2, 3)]
        self.assertEqual([[k for k in p if k in HEADINGS] for p in got],
                         [["DECIDE", "BLOCKED"], ["BLOCKED", "WORKING", "NEW"], ["NEW"]])
        self.assertEqual([p.get("tail") for p in got], [["More: --page 2"], ["More: --page 3"], None])
        self.assertEqual(sum(len(v) for p in got for k, v in p.items() if k in HEADINGS), 12)
        self.assertTrue(got[0]["head"][0].endswith(": 12 items, page 1 of 3."))

    def test_no_line_is_over_180_cells(self):
        wide = "模型在保留集上的得分 " * 40
        long = "a sentence that goes on and on " * 20
        self.ok("checkpoint", minutes=-60)
        (self.root / "eval.json").write_text("0.81")
        self.ended("pinned", -5, result=wide, evidence="eval.json", **WELL)
        self.ok("pin", "pinned")
        self.ended("p-stale", -5, result=long, evidence="eval.json", **WELL)
        self.ok("pin", "p-stale", str(self.root / "aipack" / "manifest.json"))
        self.ended("p-stale", -4, result=wide, evidence="eval.json", **WELL)
        for text in (wide, long):
            n = "w" if text is wide else "l"
            self.ended(f"{n}-need", -5, needs="owner", next=text, **WELL)
            self.ended(f"{n}-fail", -5, "failed", result=text, once=True)
            self.ended(f"{n}-new", -5, result=text, **WELL)
            self.ended(f"{n}-stop", -5, "cancelled", result=f"cancelled: {text}")
            self.put(f"{n}-late", state="running", what=text, deadline="2026-12-18")
            self.put(f"{n}-wait", state="waiting", waits_on=text, deadline="2026-12-20T18:00:00Z")
            self.put(f"{n}-run", state="running", what=text, phase=text[:40], started_at=z(-9), owner="worker-7")
            self.put(f"{n}-ready", state="ready", what=text, owner=text)
        (self.folder / ("x" * 150 + ".json")).write_text("{not json")
        self.lines({"name": "Wide " + wide, "state": "blocked", "waits_on": wide},
                   {"id": "L1", "name": long, "state": "running", "next": {"what": long, "by": "2026-12-20"}})
        lines = self.show("--pins", "--lines", "100")
        self.assertEqual(lines[0], "Since the checkpoint of 11:00 am (60 min ago): 23 items, page 1 of 1. "
                                   "1 of 2 pinned results hold.")
        self.assertLessEqual(max(map(cells, lines)), 180)
        # every item with a long text is cut, and uses its line; the file's name is cut as kaggle_runs.py cuts it
        cut = [x for x in lines if "..." in x and "....json" not in x]
        self.assertEqual(len(cut), 22, lines)
        self.assertGreaterEqual(min(map(cells, cut)), 177)
        self.assertIn("  " + "x" * 77 + "....json is not JSON: fix or remove the file", lines)
        # the ends that say something stay whole
        got = parts(lines)
        self.assertTrue(lines[1].startswith("Next answer: L1 a sentence ") and lines[1].endswith("..."))
        self.assertTrue(all(x.endswith("...; it used up what it ran on") for x in got["DECIDE"] if "-fail " in x))
        self.assertEqual(sum(1 for x in got["BLOCKED"] if x.endswith("..., due Dec 20 6:00 pm")), 2)
        self.assertEqual(sum(1 for x in got["WORKING"] if x.endswith("... (worker-7)")), 2)
        self.assertTrue(got["PINNED"][0].startswith("pinned holds since 12:00 pm (1 file): ran yes, test pass, "
                                                    "launch allowed: 模型"))
        # a pin keeps 160 characters of its result
        self.assertEqual(len(self.doc()["pins"]["pinned"]["result"]), 160)


class ZoneTests(Resume):
    def test_times_are_in_the_owners_zone(self):
        self.put("r1", state="running", started_at=z(-30), deadline="2026-12-19T18:00:00Z")
        self.lines({"name": "Soon", "state": "running", "next": {"what": "a score", "by": "2026-12-20T02:30:00Z"}})
        (self.root / "eval.json").write_text("0.81")
        self.ended("e1", -90, evidence="eval.json", **WELL)
        for zone, private, saved, head, due, since, held in (
                ("Asia/Tokyo", None, "8:00 pm", "8:00 pm", "Dec 20 11:30 am", "8:30 pm, due Dec 20 3:00 am", "7:30 pm"),
                ("Asia/Tokyo", "America/Los_Angeles", "3:00 am", "3:00 am", "6:30 pm", "3:30 am, due 10:00 am",
                 "2:30 am"),
                ("UTC", None, "11:00 am", "11:00 am", "Dec 20 2:30 am", "11:30 am, due 6:00 pm", "10:30 am")):
            with self.subTest(zone=zone, private=private):
                self.defaults(**{"owner.timezone": zone})
                self.private(**({"owner.timezone": private} if private else {}))
                self.ok("pin", "e1", minutes=-90)
                self.assertEqual(self.ok("checkpoint", minutes=-60),
                                 f"Checkpoint saved {saved}: 2 runs, 1 research line; 1 pinned result kept\n")
                self.assertEqual(self.show("--pins"), [
                    f"Since the checkpoint of {head} (60 min ago): 2 items, page 1 of 1. 1 of 1 pinned result holds.",
                    f"Next answer: Soon: a score, due {due}",
                    "WORKING",
                    f"  r1 running since {since}: A run. (worker-1)",
                    "PINNED",
                    f"  e1 holds since {held} (1 file): ran yes, test pass, launch allowed"])
                # the file keeps UTC
                self.assertEqual((self.doc()["at"], self.doc()["pins"]["e1"]["at"]),
                                 ("2026-12-19T11:00:00Z", "2026-12-19T10:30:00Z"))


def real(minutes=0.0):
    """A time by the real clock, for the tests that run the tool as a command."""
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


class CommandTests(Project):
    """The tool as a command, from a copied install in a project."""

    def setUp(self):
        super().setUp()
        # without the test's own switch: the tool itself keeps Python from writing its cache
        self.env.pop("PYTHONDONTWRITEBYTECODE")
        (self.root / "aipack" / "defaults.json").write_text(json.dumps({"owner.timezone": "UTC"}))
        (self.root / "reports").mkdir()
        (self.root / "reports" / "status.json").write_text(json.dumps({"research": {"lines": [GAME, WIDE, OLD]}}))
        (self.root / "out").mkdir()
        (self.root / "out" / "eval.json").write_text("0.81")
        self.store("runs").mkdir(parents=True)
        for rid, fields in (("r1", {"state": "running", "started_at": real(-9)}), ("r2", {"state": "ready"}),
                            ("r3", {"state": "failed", "needs": "master", "ended_at": real(-5)}),
                            ("r4", {"state": "done", "result": "0.81", "ended_at": real(-9)})):
            self.put(rid, **fields)

    def put(self, rid, **fields):
        self.store("runs", f"{rid}.json").write_text(json.dumps(
            {"id": rid, "what": "A run.", "owner": "w", "ready_at": real(-20), "updated_at": real(-5), **fields}))

    def run_tool(self, *args, cwd=None, tool=None):
        p = subprocess.run([sys.executable, str(tool or self.tools / "kaggle_resume.py"), *args],
                           cwd=cwd or self.root, capture_output=True, text=True, env=self.env, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def files(self):
        """Every file and folder under the test's folder, with its size, its time and its content."""
        out = {}
        for p in sorted(self.tmp.rglob("*")):
            st = p.lstat()
            out[str(p.relative_to(self.tmp))] = "folder" if not p.is_file() else \
                (st.st_size, st.st_mtime_ns, sha(p.read_bytes()))
        return out

    def test_it_finds_its_project_and_the_summary_writes_nothing(self):
        before = self.files()
        code, out, err = self.run_tool(SLUG)
        self.assertEqual((code, err), (0, ""))
        got = parts(out.splitlines())
        self.assertEqual(got["head"][:2], [NO_CHECKPOINT, "4 items, page 1 of 1."])
        self.assertEqual([x.split()[0] for x in got["DECIDE"] + got["WORKING"]], ["r3", "r1", "r2"])
        self.assertEqual(got["BLOCKED"], ["line Wider net is blocked: the GPU that eval-v6 holds (worker-1)"])
        # from a folder inside the project, and from anywhere with --root, before or after the command
        (self.root / "src" / "deep").mkdir(parents=True)
        before[str(Path("proj") / "src")] = before[str(Path("proj") / "src" / "deep")] = "folder"
        self.assertEqual(self.run_tool(SLUG, "--pins", cwd=self.root / "src" / "deep"), (0, out, ""))
        self.assertEqual(self.run_tool(SLUG, "--root", str(self.root), cwd=self.tmp, tool=TOOL), (0, out, ""))
        self.assertEqual(self.run_tool(SLUG, "show", "--root", str(self.root), cwd=self.tmp, tool=TOOL), (0, out, ""))
        # no cache of the tool beside it, no lock, no checkpoint, no call of the gateway
        self.assertEqual(self.files(), before)
        self.assertFalse([k for k in before if "__pycache__" in k or k.endswith(".lock")])
        self.assertEqual(self.calls(), [])
        # the plugin's own copy outside a project or task: exit 2
        code, out, err = self.run_tool(SLUG, cwd=self.tmp, tool=TOOL)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "kaggle_resume: no project or task folder here: run it from one, or pass --root\n")

    def test_the_commands_that_write_from_inside_the_project(self):
        code, out, err = self.run_tool(SLUG, "checkpoint")
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^Checkpoint saved \d+:\d\d [ap]m: 4 runs, 3 research lines\n$")
        # a relative PATH is taken from the working directory; r4 has none of the three answers
        self.assertEqual(self.run_tool(SLUG, "pin", "r4", "out/eval.json"),
                         (0, "Pinned r4: its record and 1 file\n", ""))
        (self.root / "out" / "more").mkdir()
        (self.root / "out" / "more" / "b.json").write_text("b")
        self.assertEqual(self.run_tool(SLUG, "pin", "r4", "eval.json", "more", cwd=self.root / "out"),
                         (0, "Pinned r4: its record and 2 files\n", ""))
        doc = json.loads(self.store("resume.json").read_text())
        self.assertEqual(doc["pins"]["r4"]["files"], {"out/eval.json": sha("0.81"), "out/more/b.json": sha("b")})
        code, out, err = self.run_tool(SLUG, "--pins")
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out.splitlines()[0], r"^Since the checkpoint of \d+:\d\d [ap]m \(0 min ago\): 5 items, page 1 "
                                              r"of 1\. 1 of 1 pinned result holds\.$")
        self.assertEqual(self.run_tool(SLUG, "unpin", "r4", "r1"), (0, "Unpinned r4; r1 was not pinned\n", ""))
        # a refusal is one line and exit 2; a file that is no checkpoint exit 3
        self.assertEqual(self.run_tool(SLUG, "pin", "r1", "out/eval.json"),
                         (2, "", "kaggle_resume: r1 is running: only a run that is done or failed has a result to "
                                 "pin\n"))
        self.store("resume.json").write_text("[]")
        code, out, err = self.run_tool(SLUG)
        self.assertEqual((code, out, err.count("\n")), (3, "", 1))
        self.assertIn("resume.json is no checkpoint of this tool", err)

    def test_a_linked_root_from_inside_the_project(self):
        out = self.tmp / "drive" / "out"
        (out / "x").mkdir(parents=True)
        (out / "x" / "stdout").write_text("done")
        (self.root / "__out").symlink_to(out)
        # not declared: one line, exit 2, and nothing is written
        before = self.files()
        self.assertEqual(self.run_tool(SLUG, "pin", "r4", "__out/x"), (
            2, "", f"kaggle_resume: __out/x is outside the project root {self.root} and its declared linked roots "
                   '("linked_roots" in aipack/housekeeping.json)\n'))
        self.assertEqual(self.files(), before)
        (self.root / "aipack" / "housekeeping.json").write_text(json.dumps({"linked_roots": ["__data", "__out"]}))
        self.assertEqual(self.run_tool(SLUG, "pin", "r4", "__out/x"), (0, "Pinned r4: its record and 1 file\n", ""))
        want = {"files": {"__out/x/stdout": sha("done")}, "roots": {"__out": str(out)}}
        pin = json.loads(self.store("resume.json").read_text())["pins"]["r4"]
        self.assertEqual({k: pin[k] for k in want}, want)
        # from the folder itself, where the working directory is on the other side of the link
        self.assertEqual(self.run_tool(SLUG, "unpin", "r4"), (0, "Unpinned r4\n", ""))
        self.assertEqual(self.run_tool(SLUG, "pin", "r4", "stdout", cwd=self.root / "__out" / "x"),
                         (0, "Pinned r4: its record and 1 file\n", ""))
        pin = json.loads(self.store("resume.json").read_text())["pins"]["r4"]
        self.assertEqual({k: pin[k] for k in want}, want)
        code, shown, err = self.run_tool(SLUG, "--pins")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(shown.splitlines()[1], "5 items, page 1 of 1. 1 of 1 pinned result holds.")
        self.assertRegex(shown.splitlines()[-1], r"^  r4 holds since \d+:\d\d [ap]m \(1 file\): 0\.81$")

    @unittest.skipUnless(shutil.which("sh") and shutil.which("head"), "needs sh and head")
    def test_a_closed_pipe_is_no_error(self):
        # more than a pipe holds: the tool still writes when head has its line and goes
        for i in range(600):
            self.put(f"p{i:03d}", state="ready", what="A sentence that is long enough to fill a line. " * 4)
        tool = self.tools / "kaggle_resume.py"
        p = subprocess.run(["sh", "-c", f'("{sys.executable}" "{tool}" {SLUG} --lines 1000; echo "exit $?" >&2) '
                            "| head -1"], cwd=self.root, capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual((p.returncode, p.stdout, p.stderr), (0, NO_CHECKPOINT + "\n", "exit 0\n"))
        # and the whole of it is over that size
        code, out, err = self.run_tool(SLUG, "--lines", "1000")
        self.assertEqual((code, err), (0, ""))
        self.assertGreater(len(out), 2 ** 16)

    def test_without_the_tools_beside_it_is_exit_3(self):
        (self.tools / "kaggle_dash.py").unlink()
        code, out, err = self.run_tool(SLUG)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("kaggle_resume: cannot load kaggle_runs.py and kaggle_dash.py beside this tool", err)
        self.assertEqual(err.count("\n"), 1)


if __name__ == "__main__":
    unittest.main()
