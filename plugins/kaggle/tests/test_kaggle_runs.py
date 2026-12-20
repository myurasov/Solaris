"""Offline tests for shared/tools/kaggle_runs.py (stdlib unittest; no network, no Kaggle call).

    python3 -m unittest discover -s plugins/kaggle/tests -p 'test_kaggle_runs.py'

Most tests call the tool in this process, on a folder named with --root and with a clock the test sets
(main(argv, now=...)). Records are also written by hand, by their schema, as a worker or another tool may write
them. A few tests run the tool as a command: for its exit codes, for its project folder and for writers at once.
No test asks this machine's autocode who runs it: `start` is given a stand-in for the command, or none
(KAGGLE_RUNS_AUTOCODE).
"""

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaggle_standin import SLUG, TOOLS, Project, load  # noqa: E402

TOOL = TOOLS / "kaggle_runs.py"
M = load(TOOL, "kaggle_runs_under_test")
# the clock of the tests: noon, so that a few hours either way stay in one UTC day
T0 = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
# the `autocode` command as the tests stand it in: logs its arguments, then answers `me --json` from me.json beside
# it (its text and exit code, after the seconds it names)
FAKE_AUTOCODE = """\
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
with open(os.path.join(here, "me.json")) as f:
    reply = json.load(f)
time.sleep(reply.get("sleep", 0))
sys.stdout.write(reply.get("out", ""))
sys.stderr.write(reply.get("err", ""))
sys.exit(reply.get("code", 0))
"""
# a job's run as autocode names it
JOB_RUN = {"id": "demo:master:train:2026-12-19T12:04", "description": "run of job demo:master:train",
           "model": "anthropic/claude-opus-5-5", "model_name": "Opus 5.5", "effort": "high"}
USED_UP = "; it used up what it ran on: reconcile before any second try"


def at(minutes=0.0):
    return T0 + timedelta(minutes=minutes)


def z(minutes=0.0):
    return at(minutes).strftime("%Y-%m-%dT%H:%M:%SZ")


class Runs(unittest.TestCase):
    """A project folder of its own, the tool called in this process."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.folder = self.root / "__data" / "kaggle" / SLUG / "runs"
        self.environ(**{M.AUTOCODE_ENV: "off"})

    def environ(self, **values):
        """Set environment variables for the rest of the test; None takes one away."""
        patcher = mock.patch.dict(os.environ, {k: v for k, v in values.items() if v is not None})
        patcher.start()
        self.addCleanup(patcher.stop)
        for k, v in values.items():
            if v is None:
                os.environ.pop(k, None)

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
        code, out, err = self.go(*args, minutes=minutes)
        self.assertEqual(code, 0, err or out)
        return out

    def new(self, rid="t1", *more, minutes=0.0):
        return self.ok("new", rid, "--what", "Train v7 on the full set", "--owner", "worker-2", *more,
                       minutes=minutes)

    def rec(self, rid="t1"):
        return json.loads((self.folder / f"{rid}.json").read_text())

    def put(self, rid, **fields):
        """A record written by hand, as a worker's own script may write it."""
        self.folder.mkdir(parents=True, exist_ok=True)
        doc = {"id": rid, "what": "A run.", "owner": "worker-1", "state": "ready", "ready_at": z(),
               "updated_at": z(), **fields}
        (self.folder / f"{rid}.json").write_text(json.dumps(doc))

    def texts(self, minutes=0.0, limit=30):
        return [text for _rid, text in M.exceptions(self.folder, at(minutes), limit)]

    def files(self):
        return sorted(p.name for p in self.folder.iterdir()) if self.folder.is_dir() else []


class CommandTests(Runs):
    def test_new_writes_a_ready_record_with_every_field(self):
        out = self.ok("new", "train-v7", "--what", " Train v7\n on the full set ", "--owner", "worker-2", "--line",
                      "wider net", "--where", "gpu-box", "--input", "build v7 3f9c2a1")
        self.assertEqual(out, "train-v7: ready\n")
        rec = self.rec("train-v7")
        # the fields of the schema, in its order; text on one line; the times stamped by the tool
        self.assertEqual(list(rec), list(M.FIELDS))
        self.assertEqual(rec, {
            "id": "train-v7", "what": "Train v7 on the full set", "line": "wider net", "owner": "worker-2",
            "where": "gpu-box", "input": "build v7 3f9c2a1", "run": "", "model": "", "effort": "", "state": "ready",
            "phase": "", "waits_on": "", "ready_at": z(), "started_at": None, "first_result_at": None,
            "first_measured_at": None, "ended_at": None, "updated_at": z(), "deadline": None, "ran": None,
            "test": None, "launch": None, "result": "", "evidence": "", "next": "", "needs": "none",
            "measured": False, "once": False, "seen_at": None})
        self.assertEqual(self.files(), [".lock", "train-v7.json"])

    def test_new_as_running_stamps_started_at(self):
        self.assertEqual(self.new("t1", "--state", "running", "--deadline", "6h"), f"t1: running, due {z(360)}\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["ready_at"], rec["started_at"]), ("running", z(), z()))
        # any other state is not for `new`
        self.assertEqual(self.go("new", "t2", "--what", "x", "--owner", "o", "--state", "done")[0], 2)

    def test_new_refuses_an_existing_id(self):
        self.new()
        before = (self.folder / "t1.json").read_text()
        code, out, err = self.go("new", "t1", "--what", "Another run", "--owner", "worker-9", minutes=5)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("t1 is there already", err)
        self.assertEqual((self.folder / "t1.json").read_text(), before)

    def test_new_needs_what_and_owner(self):
        for args in (["--owner", "o"], ["--what", "x"], ["--what", " ", "--owner", "o"],
                     ["--what", "x", "--owner", "\t"]):
            with self.subTest(args):
                self.assertEqual(self.go("new", "t1", *args)[0], 2)
        self.assertEqual([n for n in self.files() if n.endswith(".json")], [])

    def test_an_id_the_pattern_refuses(self):
        for bad in ("Train", ".x", "_x", "a/b", "a b", "ü", "x" * 65, ""):
            for args in (["new", bad, "--what", "x", "--owner", "o"], ["start", bad], ["wait", bad, "--on", "x"],
                         ["result", bad, "0.8"], ["cancel", bad, "--why", "x"], ["set", bad, "next=x"],
                         ["done", bad, "--ran", "yes", "--test", "pass", "--launch", "allowed"], ["ack", bad],
                         ["show", bad]):
                with self.subTest(bad=bad, command=args[0]):
                    code, out, err = self.go(*args)
                    self.assertEqual((code, out), (2, ""))
                    self.assertIn("not a run ID", err)
        # an ID that starts with a dash is refused already as an option
        self.assertEqual(self.go("start", "-x")[0], 2)
        self.assertIsNone(M.ID_RE.fullmatch("-x"))
        self.assertEqual(self.files(), [])
        # what the pattern takes: a lowercase letter or digit, then up to 63 of a-z 0-9 . _ -
        for good in ("a", "0", "train-v7_b.2", "x" * 64):
            with self.subTest(good=good):
                self.new(good)
                self.assertEqual(self.rec(good)["id"], good)

    def test_start_runs_it_and_stamps_the_first_start(self):
        self.new()
        self.assertEqual(self.ok("start", "t1", "--where", "gpu-2", minutes=4), f"t1: running since {z(4)}\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["ready_at"], rec["started_at"], rec["where"], rec["updated_at"]),
                         ("running", z(), z(4), "gpu-2", z(4)))
        # said again, nothing changes and nothing is written
        before = (self.folder / "t1.json").read_text()
        self.assertEqual(self.ok("start", "t1", minutes=9), f"t1: running since {z(4)} (as it was)\n")
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        # an unknown record, and one that ended
        code, _out, err = self.go("start", "nope")
        self.assertEqual(code, 2)
        self.assertIn("no run record nope", err)
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", minutes=20)
        code, _out, err = self.go("start", "t1", minutes=30)
        self.assertEqual(code, 2)
        self.assertIn("t1 is done", err)
        self.assertEqual(self.rec()["state"], "done")

    def test_a_command_on_an_unknown_record_makes_no_folder(self):
        self.assertEqual(self.go("start", "nope")[0], 2)
        self.assertFalse(self.folder.exists())

    def test_wait_names_what_it_waits_on_and_start_goes_on(self):
        self.new("t1", "--state", "running")
        out = self.ok("wait", "t1", "--on", "the GPU that eval-v6 holds (worker-1)", minutes=10)
        self.assertEqual(out, "t1: waiting on the GPU that eval-v6 holds (worker-1)\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["waits_on"], rec["updated_at"]),
                         ("waiting", "the GPU that eval-v6 holds (worker-1)", z(10)))
        # it says on what: no --on, or an empty one, is refused
        self.assertEqual(self.go("wait", "t1")[0], 2)
        self.assertEqual(self.go("wait", "t1", "--on", "  ")[0], 2)
        # going on empties waits_on and keeps the first start
        self.ok("start", "t1", minutes=20)
        rec = self.rec()
        self.assertEqual((rec["state"], rec["waits_on"], rec["started_at"]), ("running", "", z()))
        self.ok("cancel", "t1", "--why", "not needed", minutes=21)
        self.assertEqual(self.go("wait", "t1", "--on", "x", minutes=22)[0], 2)

    def test_result_stamps_the_first_result_once(self):
        self.new("t1", "--state", "running")
        out = self.ok("result", "t1", "epoch 3: 0.812 on the holdout, base 0.800", "--evidence", "runs/v7/e3.json",
                      minutes=38)
        self.assertEqual(out, f"t1: result recorded (first result {z(38)})\n")
        rec = self.rec()
        self.assertEqual((rec["result"], rec["evidence"], rec["first_result_at"], rec["measured"], rec["state"]),
                         ("epoch 3: 0.812 on the holdout, base 0.800", "runs/v7/e3.json", z(38), False, "running"))
        out = self.ok("result", "t1", "epoch 6: 0.815", "--measured", minutes=70)
        self.assertEqual(out, f"t1: result recorded, a real measurement (first result {z(38)})\n")
        rec = self.rec()
        self.assertEqual((rec["result"], rec["evidence"], rec["first_result_at"], rec["measured"], rec["updated_at"]),
                         ("epoch 6: 0.815", "runs/v7/e3.json", z(38), True, z(70)))
        # a result that begins with a minus sign is still the result
        self.ok("result", "t1", "-0.012 against the base", minutes=71)
        self.assertEqual(self.rec()["result"], "-0.012 against the base")
        # no text, and a run that ended
        self.assertEqual(self.go("result", "t1", " ")[0], 2)
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", minutes=80)
        code, _out, err = self.go("result", "t1", "late", minutes=90)
        self.assertEqual(code, 2)
        self.assertIn("t1 is done", err)

    def test_done_keeps_the_three_answers_apart(self):
        self.new("t1", "--state", "running")
        out = self.ok("done", "t1", "--ran", "yes", "--test", "fail", "--launch", "held", "--result",
                      "0.795 on the holdout, base 0.800: no gain", "--evidence", "runs/v7/eval.json", "--next",
                      "drop the wider net", "--needs", "master", "--measured", minutes=60)
        self.assertEqual(out, "t1: done (ran yes, test fail, launch held, needs the master, a real measurement)\n")
        rec = self.rec()
        # a command that ended well with a check that said no
        self.assertEqual((rec["state"], rec["ran"], rec["test"], rec["launch"]), ("done", True, "fail", "held"))
        self.assertEqual((rec["result"], rec["evidence"], rec["next"], rec["needs"], rec["measured"]),
                         ("0.795 on the holdout, base 0.800: no gain", "runs/v7/eval.json", "drop the wider net",
                          "master", True))
        # the end is stamped, and the first result when the final one is the first
        self.assertEqual((rec["ended_at"], rec["first_result_at"], rec["updated_at"]), (z(60), z(60), z(60)))

    def test_done_is_failed_when_it_did_not_run(self):
        self.new()
        self.assertEqual(self.ok("done", "t1", "--ran", "no", "--test", "none", "--launch", "n/a", minutes=5),
                         "t1: failed (ran no, test none, launch n/a)\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["ran"], rec["test"], rec["launch"], rec["ended_at"]),
                         ("failed", False, "none", "n/a", z(5)))
        self.assertEqual((rec["first_result_at"], rec["needs"]), (None, "none"))
        # said again it corrects the answers and keeps the end
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", minutes=50)
        rec = self.rec()
        self.assertEqual((rec["state"], rec["ran"], rec["ended_at"], rec["updated_at"]), ("done", True, z(5), z(50)))

    def test_done_wants_all_three_answers(self):
        self.new()
        answers = {"--ran": "yes", "--test": "pass", "--launch": "allowed"}
        for missing in answers:
            args = [x for k, v in answers.items() if k != missing for x in (k, v)]
            with self.subTest(missing=missing):
                self.assertEqual(self.go("done", "t1", *args)[0], 2)
        for bad in (["--ran", "maybe"], ["--test", "ok"], ["--launch", "yes"], ["--needs", "nobody"]):
            with self.subTest(bad=bad):
                self.assertEqual(self.go("done", "t1", *[x for kv in {**answers, bad[0]: bad[1]}.items()
                                                         for x in kv])[0], 2)
        self.assertEqual(self.rec()["state"], "ready")

    def test_done_is_taken_after_a_cancel_so_that_no_result_is_lost(self):
        self.new("t1", "--state", "running")
        self.ok("cancel", "t1", "--why", "v8 replaces it", minutes=10)
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", "--result", "0.81",
                minutes=15)
        rec = self.rec()
        self.assertEqual((rec["state"], rec["result"], rec["ended_at"]), ("done", "0.81", z(15)))

    def test_cancel_ends_it_with_the_reason(self):
        self.new("t1", "--state", "running")
        self.ok("wait", "t1", "--on", "a GPU", minutes=5)
        self.assertEqual(self.ok("cancel", "t1", "--why", "v8 replaces it", minutes=10), "t1: cancelled\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["ended_at"], rec["result"], rec["waits_on"]),
                         ("cancelled", z(10), "cancelled: v8 replaces it", ""))
        # a result that is there is kept before the reason
        self.new("t2", "--state", "running")
        self.ok("result", "t2", "epoch 1: 0.70", minutes=3)
        self.ok("cancel", "t2", "--why", "too slow", minutes=4)
        self.assertEqual(self.rec("t2")["result"], "epoch 1: 0.70; cancelled: too slow")
        # no reason, and a run that ended
        self.assertEqual(self.go("cancel", "t2")[0], 2)
        code, _out, err = self.go("cancel", "t1", "--why", "again", minutes=20)
        self.assertEqual(code, 2)
        self.assertIn("t1 is cancelled", err)
        # a cancelled run is no exception
        self.assertEqual(self.texts(minutes=5000), [])

    def test_set_changes_fields_and_checks_them_all_first(self):
        self.new()
        out = self.ok("set", "t1", "next=train  v8", "where=gpu-3", "deadline=2d", "needs=owner", "launch=held",
                      "test=none", "measured=yes", "result=a = b", minutes=7)
        self.assertEqual(out, "t1: next, where, deadline, needs, launch, test, measured, result set\n")
        rec = self.rec()
        self.assertEqual((rec["next"], rec["where"], rec["deadline"], rec["needs"], rec["launch"], rec["test"],
                          rec["measured"], rec["result"], rec["updated_at"]),
                         ("train v8", "gpu-3", z(7 + 2880), "owner", "held", "none", True, "a = b", z(7)))
        # KEY= empties a text field and removes the deadline
        self.ok("set", "t1", "where=", "deadline=", "measured=no", minutes=8)
        rec = self.rec()
        self.assertEqual((rec["where"], rec["deadline"], rec["measured"]), ("", None, False))
        # the same values again: nothing is written
        before = (self.folder / "t1.json").read_text()
        self.assertEqual(self.ok("set", "t1", "next=train v8", minutes=30), "t1: nothing to change\n")
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        # what is refused, and nothing of a refused call is written
        refused = {"state=done": "not set by hand", "ran=yes": "not set by hand", "updated_at=x": "not set by hand",
                   "seen_at=x": "not set by hand", "id=t9": "not set by hand", "colour=red": "no field 'colour'",
                   "next": "KEY=VALUE", "needs=nobody": "needs is one of", "launch=yes": "launch is one of",
                   "test=ok": "test is one of", "measured=maybe": "measured is yes or no", "what=": "cannot be empty",
                   "owner= ": "cannot be empty", "deadline=soon": "not a deadline"}
        for pair, why in refused.items():
            with self.subTest(pair=pair):
                code, out, err = self.go("set", "t1", "line=changed", pair, minutes=40)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(why, err)
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        self.assertEqual(self.go("set", "t1")[0], 2)

    def test_set_keeps_what_a_waiting_run_waits_on(self):
        self.new()
        self.ok("wait", "t1", "--on", "a GPU")
        code, _out, err = self.go("set", "t1", "waits_on=")
        self.assertEqual(code, 2)
        self.assertIn("t1 is waiting", err)
        self.ok("set", "t1", "waits_on=the GPU of eval-v6 (worker-1)")
        self.assertEqual(self.rec()["waits_on"], "the GPU of eval-v6 (worker-1)")

    def test_a_field_the_tool_does_not_know_stays(self):
        self.put("t1", note="kept", pid=4242)
        self.ok("start", "t1", minutes=1)
        rec = self.rec()
        self.assertEqual((rec["note"], rec["pid"], rec["state"]), ("kept", 4242, "running"))
        self.assertEqual(list(rec)[:len(M.FIELDS)], list(M.FIELDS))

    def test_root_is_taken_before_or_after_the_command(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = M.main([SLUG, "new", "t1", "--what", "x", "--owner", "o", "--root", str(self.root)], now=T0)
        self.assertEqual((code, self.files()), (0, [".lock", "t1.json"]), err.getvalue())
        self.assertEqual(self.ok("list").splitlines()[1].split()[0], "t1")
        # a root that is no folder is bad usage
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            code = M.main([SLUG, "--root", str(self.root / "none"), "list"], now=T0)
        self.assertEqual(code, 2)
        self.assertIn("--root is not a folder", err.getvalue())

    def test_the_manual_names_every_command_and_field(self):
        # the docstring is what other agents read
        for word in (*M.COMMANDS, *M.FIELDS, *M.STATES, "--root", "--ready-minutes", "Exit codes", "runs_line",
                     "exceptions(folder, now, ready_minutes)", "load(folder)", M.READY_KEY, M.AUTOCODE_ENV, "--once",
                     "--phase", "--run", "--model", "--effort", *(key for _name, key in M.CLOCKS), M.USED_UP):
            with self.subTest(word=word):
                self.assertIn(word, M.__doc__)


class FieldTests(Runs):
    """The fields of 0.17.0: phase, once, first_measured_at, and run, model and effort through `set`."""

    def test_new_takes_a_phase_and_once(self):
        self.assertEqual(self.new("t1", "--phase", " Waiting  for\nthe GPU ", "--once"), "t1: ready\n")
        rec = self.rec()
        # any text on one line is kept
        self.assertEqual((rec["phase"], rec["once"]), ("Waiting for the GPU", True))
        self.new("t2", "--state", "running", "--phase", "building")
        rec = self.rec("t2")
        self.assertEqual((rec["phase"], rec["once"], rec["state"]), ("building", False, "running"))

    def test_done_and_cancel_empty_the_phase(self):
        self.new("t1", "--state", "running", "--phase", "testing")
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", minutes=5)
        self.assertEqual((self.rec()["phase"], self.rec()["state"]), ("", "done"))
        self.new("t2", "--phase", "review")
        self.ok("cancel", "t2", "--why", "not needed", minutes=5)
        self.assertEqual((self.rec("t2")["phase"], self.rec("t2")["state"]), ("", "cancelled"))
        # the other commands keep it
        self.new("t3", "--phase", "fixing")
        self.ok("start", "t3", minutes=1)
        self.ok("wait", "t3", "--on", "a GPU", minutes=2)
        self.ok("result", "t3", "0.8", minutes=3)
        self.assertEqual(self.rec("t3")["phase"], "fixing")

    def test_a_done_said_again_on_a_record_of_before_is_not_a_change(self):
        # a record written before these fields were there: the same answers again write nothing
        self.put("t1", state="done", ran=True, test="pass", launch="allowed", ended_at=z(), waits_on="")
        before = (self.folder / "t1.json").read_text()
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", minutes=9)
        self.assertEqual((self.folder / "t1.json").read_text(), before)

    def test_set_takes_who_runs_it_the_phase_and_once(self):
        self.new()
        out = self.ok("set", "t1", "run=demo:master:train:7", "model=anthropic/claude-opus-5-5", "effort= high ",
                      "phase=review", "once=yes", minutes=3)
        self.assertEqual(out, "t1: run, model, effort, phase, once set\n")
        rec = self.rec()
        self.assertEqual((rec["run"], rec["model"], rec["effort"], rec["phase"], rec["once"]),
                         ("demo:master:train:7", "anthropic/claude-opus-5-5", "high", "review", True))
        self.ok("set", "t1", "run=", "phase=", "once=no", minutes=4)
        rec = self.rec()
        self.assertEqual((rec["run"], rec["model"], rec["phase"], rec["once"]),
                         ("", "anthropic/claude-opus-5-5", "", False))
        before = (self.folder / "t1.json").read_text()
        for pair, why in {"once=maybe": "once is yes or no", "first_measured_at=x": "not set by hand"}.items():
            with self.subTest(pair=pair):
                code, out, err = self.go("set", "t1", "phase=fixed", pair, minutes=5)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(why, err)
        self.assertEqual((self.folder / "t1.json").read_text(), before)

    def test_the_first_real_measurement_is_stamped_once(self):
        self.new("t1", "--state", "running")
        # a first result that is a technical check is no measurement
        self.ok("result", "t1", "the build passed its smoke test", minutes=10)
        rec = self.rec()
        self.assertEqual((rec["first_result_at"], rec["first_measured_at"], rec["measured"]), (z(10), None, False))
        self.ok("result", "t1", "epoch 3: 0.812 on the holdout", "--measured", minutes=38)
        self.ok("result", "t1", "epoch 6: 0.815 on the holdout", "--measured", minutes=70)
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", "--result", "0.816",
                "--measured", minutes=90)
        rec = self.rec()
        self.assertEqual((rec["first_result_at"], rec["first_measured_at"], rec["ended_at"], rec["measured"]),
                         (z(10), z(38), z(90), True))

    def test_done_stamps_the_first_real_measurement_when_it_brings_it(self):
        self.new("t1", "--state", "running")
        self.ok("done", "t1", "--ran", "yes", "--test", "pass", "--launch", "allowed", "--result", "0.81",
                "--measured", minutes=60)
        self.assertEqual(self.rec()["first_measured_at"], z(60))
        # without --measured nothing is stamped, and `set` stamps nothing: the commands that bring a result do
        self.new("t2", "--state", "running")
        self.ok("done", "t2", "--ran", "yes", "--test", "pass", "--launch", "allowed", "--result", "built",
                minutes=60)
        self.ok("set", "t2", "measured=yes", minutes=61)
        rec = self.rec("t2")
        self.assertEqual((rec["first_measured_at"], rec["measured"]), (None, True))
        # a record of before these fields gets the stamp with its first measured result
        self.put("t3", state="running", started_at=z())
        self.ok("result", "t3", "0.8", "--measured", minutes=7)
        self.assertEqual(self.rec("t3")["first_measured_at"], z(7))
        self.assertEqual(list(self.rec("t3")), list(M.FIELDS))

    def test_a_once_run_that_failed_says_what_it_used_up(self):
        said = {"state": "failed", "result": "out of memory at step 3", "next": "run it on gpu-2"}
        no = {"state": "done", "ran": True, "test": "fail", "launch": "held", "result": "0.795", "next": "drop it"}
        self.put("a-failed", **said, once=True)
        self.put("b-check", **no, once=True)
        # not for a run that may be done again, a next step that is only held, or a once that is not the JSON true
        self.put("c-failed", **said)
        self.put("d-held", state="done", ran=True, test="pass", launch="held", result="built", next="review it",
                 once=True)
        self.put("e-fine", state="done", ran=True, test="pass", launch="allowed", once=True)
        self.put("f-text", **said, once="yes")
        self.put("g-open", state="running", once=True)
        self.assertEqual(M.exceptions(self.folder, T0, 30), [
            ("a-failed", "a-failed failed: out of memory at step 3; next: run it on gpu-2" + USED_UP),
            ("b-check", "b-check ran and its check said no: 0.795; next: drop it" + USED_UP),
            ("c-failed", "c-failed failed: out of memory at step 3; next: run it on gpu-2"),
            ("d-held", "d-held is done and its next step is held: built; next: review it"),
            ("f-text", "f-text failed: out of memory at step 3; next: run it on gpu-2")])
        self.assertEqual(USED_UP, M.USED_UP)

    def test_the_other_exceptions_of_a_once_run_are_as_before(self):
        self.put("a", state="failed", needs="owner", next="ask for a new split", once=True, measured=True)
        self.put("b", state="done", test="pass", launch="allowed", measured=True, result="0.81", once=True)
        self.assertEqual(self.texts(), [
            "a failed: no result recorded; next: ask for a new split" + USED_UP,
            "a failed and waits for a decision of the owner: ask for a new split",
            "b brought a result: 0.81"])

    def test_once_through_the_commands_reaches_check_and_the_hourly_flag(self):
        self.new("t1", "--once", "--state", "running")
        self.ok("done", "t1", "--ran", "no", "--test", "none", "--launch", "n/a", "--result", "the scorer crashed",
                "--next", "ask for a fresh split", minutes=5)
        told = "t1 failed: the scorer crashed; next: ask for a fresh split" + USED_UP
        self.assertEqual(self.go("check", minutes=6), (0, told + "\n", ""))
        self.assertEqual(M.runs_line(self.folder, at(6), 30)[1], told)
        # an ack silences it as it does the others
        self.ok("ack", "t1", minutes=7)
        self.assertEqual(self.go("check", minutes=8)[0], 1)


class StartTests(Runs):
    """`start` records who runs it: what is given, else what autocode says of a job's run."""

    def autocode(self, agent=JOB_RUN, registered=True, code=0, out=None, sleep=0, session="ses_test"):
        """This session as an autocode session whose `autocode me --json` answers with this agent."""
        d = self.root / "autocode"
        d.mkdir(exist_ok=True)
        (d / "autocode.py").write_text(FAKE_AUTOCODE)
        doc = {"registered": registered, "session": "ses_test", **({"agent": agent} if registered else {})}
        (d / "me.json").write_text(json.dumps({"out": json.dumps(doc, indent=2) if out is None else out,
                                               "code": code, "sleep": sleep, "err": "a notice on stderr\n"}))
        self.environ(**{M.AUTOCODE_ENV: str(d / "autocode.py"), "AUTOCODE_SESSION": session})

    def calls(self):
        log = self.root / "autocode" / "calls.jsonl"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def who(self, rid="t1"):
        rec = self.rec(rid)
        return rec["run"], rec["model"], rec["effort"]

    def test_start_sets_what_is_given(self):
        self.new()
        out = self.ok("start", "t1", "--where", "gpu-2", "--run", " demo:master:train:7 ", "--model",
                      "anthropic/claude-opus-5-5", "--effort", "high", "--phase", "building", minutes=4)
        self.assertEqual(out, f"t1: running since {z(4)}\n")
        rec = self.rec()
        self.assertEqual((rec["state"], rec["where"], rec["phase"], rec["started_at"], *self.who()),
                         ("running", "gpu-2", "building", z(4), "demo:master:train:7", "anthropic/claude-opus-5-5",
                          "high"))
        # said again with another phase: that changes, the rest and the first start stay
        self.assertEqual(self.ok("start", "t1", "--phase", "testing", minutes=30), f"t1: running since {z(4)}\n")
        rec = self.rec()
        self.assertEqual((rec["phase"], rec["where"], rec["updated_at"], *self.who()),
                         ("testing", "gpu-2", z(30), "demo:master:train:7", "anthropic/claude-opus-5-5", "high"))
        # an empty value is given too: it empties the field
        self.ok("start", "t1", "--phase", "", "--model", "", minutes=31)
        self.assertEqual((self.rec()["phase"], self.rec()["model"]), ("", ""))

    def test_a_jobs_run_is_recorded_by_itself(self):
        self.new()
        self.autocode()
        # the line printed is as before: nothing is said of the call
        self.assertEqual(self.go("start", "t1", minutes=4), (0, f"t1: running since {z(4)}\n", ""))
        self.assertEqual(self.who(), ("demo:master:train:2026-12-19T12:04", "anthropic/claude-opus-5-5", "high"))
        self.assertEqual(self.calls(), [["me", "--json"]])
        # the record has its run now: autocode is not asked again, and nothing is written
        before = (self.folder / "t1.json").read_text()
        self.assertEqual(self.ok("start", "t1", minutes=9), f"t1: running since {z(4)} (as it was)\n")
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        self.assertEqual(len(self.calls()), 1)

    def test_a_record_made_as_running_gets_its_run_with_the_runs_own_start(self):
        self.new("t1", "--state", "running")
        self.autocode()
        self.assertEqual(self.ok("start", "t1", minutes=3), f"t1: running since {z()}\n")
        rec = self.rec()
        self.assertEqual((rec["run"], rec["started_at"], rec["updated_at"]),
                         ("demo:master:train:2026-12-19T12:04", z(), z(3)))

    def test_a_run_that_is_given_or_there_is_not_asked_for(self):
        self.autocode()
        self.new("t1")
        self.ok("start", "t1", "--run", "by-hand")
        self.assertEqual(self.who(), ("by-hand", "", ""))
        # an empty --run is given too
        self.new("t2")
        self.ok("start", "t2", "--run", "")
        self.assertEqual(self.who("t2"), ("", "", ""))
        # a run that the record has stays, with its model
        self.new("t3")
        self.ok("set", "t3", "run=demo:master:eval:3", "model=m-planned")
        self.ok("start", "t3", "--effort", "low")
        self.assertEqual(self.who("t3"), ("demo:master:eval:3", "m-planned", "low"))
        self.assertEqual(self.calls(), [])

    def test_what_is_given_wins_over_what_autocode_says(self):
        self.new()
        self.ok("set", "t1", "model=m-planned", "effort=low")
        self.autocode()
        # the run and the effort are the job run's own; the model is the one given
        self.ok("start", "t1", "--model", "m-given", minutes=1)
        self.assertEqual(self.who(), ("demo:master:train:2026-12-19T12:04", "m-given", "high"))
        # what autocode does not name stays as it is
        self.new("t2")
        self.ok("set", "t2", "model=m-planned", "effort=low")
        self.autocode({"id": "demo:master:train:8", "description": "run of job demo:master:train", "model": None})
        self.ok("start", "t2", minutes=1)
        self.assertEqual(self.who("t2"), ("demo:master:train:8", "m-planned", "low"))

    def test_a_notice_before_the_report_is_skipped(self):
        self.new()
        doc = {"registered": True, "agent": JOB_RUN}
        self.autocode(out="autocode: a newer version is there\n" + json.dumps(doc) + "\n")
        self.ok("start", "t1")
        self.assertEqual(self.who()[0], "demo:master:train:2026-12-19T12:04")

    def test_with_no_answer_the_fields_stay_and_nothing_is_said(self):
        not_a_run = {"id": "demo:master", "description": "Works the demo competition.", "model": "m", "effort": "high"}
        cases = {
            "the master's own session": lambda: self.autocode(not_a_run),
            "no description": lambda: self.autocode({"id": "x", "model": "m"}),
            "a run with no ID": lambda: self.autocode({"description": "run of job demo:master:train", "model": "m"}),
            "an agent that is no object": lambda: self.autocode("run of job demo:master:train"),
            "not registered": lambda: self.autocode(registered=False),
            "the command fails": lambda: self.autocode(code=1),
            "no JSON": lambda: self.autocode(out="autocode: no server\n"),
            "half a report": lambda: self.autocode(out='{"registered": true, "agent": {"id": "dem'),
            "a list": lambda: self.autocode(out="[1, 2]"),
            "no such command": lambda: self.environ(**{M.AUTOCODE_ENV: str(self.root / "none" / "autocode"),
                                                       "AUTOCODE_SESSION": "ses_test"}),
        }
        for i, (name, case) in enumerate(cases.items()):
            with self.subTest(name):
                rid = f"t{i}"
                self.new(rid)
                self.ok("set", rid, "model=m-planned")
                case()
                self.assertEqual(self.go("start", rid, minutes=2), (0, f"{rid}: running since {z(2)}\n", ""))
                self.assertEqual(self.who(rid), ("", "m-planned", ""))

    def test_autocode_is_not_called_where_it_is_switched_off_or_no_session_is(self):
        for i, env in enumerate(({M.AUTOCODE_ENV: "off"}, {"AUTOCODE_SESSION": None}, {"AUTOCODE_SESSION": ""})):
            with self.subTest(env=env):
                self.new(f"t{i}")
                self.autocode()
                self.environ(**env)
                self.assertEqual(self.go("start", f"t{i}")[0], 0)
                self.assertEqual(self.who(f"t{i}"), ("", "", ""))
        self.assertEqual(self.calls(), [])

    def test_the_default_command_is_autocode_and_never_run_outside_a_session(self):
        self.new()
        self.environ(**{M.AUTOCODE_ENV: None, "AUTOCODE_SESSION": None})
        with mock.patch.object(M.subprocess, "run", side_effect=AssertionError("called")) as run:
            self.ok("start", "t1")
            self.assertEqual(run.call_count, 0)
        # in a session it is `autocode me --json`, with the time limit
        self.new("t2")
        self.environ(AUTOCODE_SESSION="ses_test")
        with mock.patch.object(M.subprocess, "run", side_effect=FileNotFoundError(2, "No such file")) as run:
            self.assertEqual(self.go("start", "t2"), (0, f"t2: running since {z()}\n", ""))
        self.assertEqual(run.call_args[0][0], ["autocode", "me", "--json"])
        self.assertEqual(run.call_args[1]["timeout"], 5)

    def test_an_answer_that_takes_too_long_is_given_up(self):
        self.new()
        self.autocode(sleep=30)
        began = time.monotonic()
        with mock.patch.object(M, "AUTOCODE_SECONDS", 0.5):
            self.assertEqual(self.go("start", "t1", minutes=2), (0, f"t1: running since {z(2)}\n", ""))
        self.assertLess(time.monotonic() - began, 20)
        self.assertEqual((self.rec()["state"], *self.who()), ("running", "", "", ""))
        self.assertEqual(M.AUTOCODE_SECONDS, 5)

    def test_a_record_that_ended_or_is_not_there_is_refused_without_asking(self):
        self.autocode()
        self.new()
        self.ok("cancel", "t1", "--why", "not needed")
        for rid, why in (("t1", "t1 is cancelled"), ("nope", "no run record nope")):
            with self.subTest(rid):
                code, out, err = self.go("start", rid, minutes=3)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(why, err)
        self.assertEqual((self.calls(), self.who()), ([], ("", "", "")))


class ShowTests(Runs):
    PATH = f"__data/kaggle/{SLUG}/runs/"

    def test_show_is_the_record_as_a_receipt(self):
        self.new("train-v7", "--line", "wider net", "--where", "gpu-box", "--input", "build v7 3f9c2a1", "--once",
                 "--deadline", "6h")
        self.ok("start", "train-v7", "--run", "demo:master:train:7", "--model", "anthropic/claude-opus-5-5",
                "--effort", "high", "--phase", "testing", minutes=4)
        self.ok("result", "train-v7", "the build passed its smoke test", minutes=20)
        self.ok("result", "train-v7", "epoch 3: 0.812 on the holdout", "--measured", minutes=42)
        self.assertEqual(self.ok("show", "train-v7", minutes=50).splitlines(), [
            self.PATH + "train-v7.json",
            "what: Train v7 on the full set",
            "line: wider net",
            "owner: worker-2",
            "where: gpu-box",
            "input: build v7 3f9c2a1",
            "ran by: demo:master:train:7, model anthropic/claude-opus-5-5, effort high",
            "state: running, phase testing",
            f"recorded: {z()}",
            f"started: {z(4)}",
            f"first result: {z(20)}",
            f"first real measurement: {z(42)}",
            "result: epoch 3: 0.812 on the holdout",
            "once: yes: it uses up what it runs on"])
        self.ok("done", "train-v7", "--ran", "yes", "--test", "fail", "--launch", "held", "--result",
                "0.795 on the holdout, base 0.800: no gain", "--evidence", "runs/v7/eval.json", "--next",
                "drop the wider net", "--needs", "master", "--measured", minutes=60)
        self.assertEqual(self.ok("show", "train-v7", minutes=61).splitlines()[7:], [
            "state: done",
            f"recorded: {z()}",
            f"started: {z(4)}",
            f"first result: {z(20)}",
            f"first real measurement: {z(42)}",
            f"ended: {z(60)}",
            "answers: ran yes, test fail, launch held",
            "result: 0.795 on the holdout, base 0.800: no gain",
            "evidence: runs/v7/eval.json",
            "next: drop the wider net",
            "needs: master",
            "once: yes: it uses up what it runs on"])

    def test_show_has_only_the_lines_that_have_a_value(self):
        self.new()
        self.assertEqual(self.ok("show", "t1").splitlines(),
                         [self.PATH + "t1.json", "what: Train v7 on the full set", "owner: worker-2", "state: ready",
                          f"recorded: {z()}"])
        # what a waiting run waits on is on its state's line
        self.ok("wait", "t1", "--on", "the GPU that eval-v6 holds (worker-1)", minutes=3)
        self.assertEqual(self.ok("show", "t1").splitlines()[3],
                         "state: waiting, waits on the GPU that eval-v6 holds (worker-1)")
        # a run that did not run: the answers it has
        self.ok("done", "t1", "--ran", "no", "--test", "none", "--launch", "n/a", minutes=5)
        self.assertEqual(self.ok("show", "t1").splitlines()[3:],
                         ["state: failed", f"recorded: {z()}", f"ended: {z(5)}", "answers: ran no, test none, "
                          "launch n/a"])
        # a model with no run, as a plan may set it
        self.new("t2")
        self.ok("set", "t2", "model=m-planned")
        self.assertEqual(self.ok("show", "t2").splitlines()[3], "ran by: model m-planned")

    def test_show_reads_a_record_written_by_hand_and_cuts_nothing(self):
        long = "0.81 on the holdout. " * 40
        self.put("t1", state="Running ", result=long + "\nSecond line.", note="kept", ran=None, once="yes",
                 needs="none", evidence=["a", "b"])
        self.assertEqual(self.ok("show", "t1").splitlines(),
                         [self.PATH + "t1.json", "what: A run.", "owner: worker-1", "state: running",
                          f"recorded: {z()}", "result: " + long + "Second line.", "evidence: ['a', 'b']"])

    def test_show_json_is_the_record_as_the_file_has_it(self):
        self.put("t1", state="running", started_at=z(), note="kept", pid=4242)
        on_disk = json.loads((self.folder / "t1.json").read_text())
        doc = json.loads(self.ok("show", "t1", "--json"))
        # nothing is added for the fields the file does not have
        self.assertEqual(doc, on_disk)
        self.assertNotIn("phase", doc)
        # the id is the file's name, whatever the file says, and the state is read as the tool reads it
        (self.folder / "t2.json").write_text(json.dumps({"id": "other", "state": " Ready"}))
        self.assertEqual(json.loads(self.ok("show", "t2", "--json")), {"id": "t2", "state": "ready"})
        self.new("t3", "--once")
        self.assertEqual(json.loads(self.ok("show", "t3", "--json")), self.rec("t3"))

    def test_show_writes_nothing(self):
        self.put("t1", state="failed", result="out of memory")
        before = (self.folder / "t1.json").read_bytes()
        self.ok("show", "t1", minutes=5)
        self.ok("show", "t1", "--json", minutes=5)
        self.assertEqual(((self.folder / "t1.json").read_bytes(), self.files()), (before, ["t1.json"]))
        # an exception that was told is told still
        self.assertEqual(len(self.texts(minutes=6)), 1)

    def test_show_of_a_record_that_is_not_there(self):
        code, out, err = self.go("show", "nope")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no run record nope", err)
        self.assertFalse(self.folder.exists())


def cells(out):
    return [re.split(r"\s{2,}", line) for line in out.splitlines()]


class ListTests(Runs):
    def fill(self):
        self.put("ready-c", ready_at=z(-5), deadline="2026-12-21")
        self.put("run-a", state="running", started_at=z(-90), line="wider net", where="gpu-1", deadline=z(-10),
                 next="eval on the holdout")
        self.put("wait-b", state="waiting", waits_on="the GPU of run-a (worker-1)", updated_at=z(-200))
        self.put("done-d", state="done", ended_at=z(-30), next="train v8")
        self.put("gone-e", state="cancelled", ended_at=z(-3000))

    def test_list_is_a_table_of_the_open_records(self):
        self.fill()
        self.assertEqual(cells(self.ok("list")), [
            ["id", "line", "owner", "where", "state", "since", "due (UTC)", "waits on or next"],
            ["run-a", "wider net", "worker-1", "gpu-1", "running", "90 min", "12-19 11:50 passed",
             "eval on the holdout"],
            ["wait-b", "-", "worker-1", "-", "waiting", "3.3 h", "-", "the GPU of run-a (worker-1)"],
            ["ready-c", "-", "worker-1", "-", "ready", "5 min", "12-21", "-"],
            ["no clocks yet"]])

    def test_list_all_adds_the_newest_that_ended_after_the_open_ones(self):
        self.fill()
        rows = cells(self.ok("list", "--all"))
        self.assertEqual([r[0] for r in rows[1:-1]], ["run-a", "wait-b", "ready-c", "done-d", "gone-e"])
        self.assertEqual(rows[4], ["done-d", "-", "worker-1", "-", "done", "30 min", "-", "train v8"])
        self.assertEqual(rows[5][4:6], ["cancelled", "2.1 d"])
        # at most the newest 50 of those that ended
        for i in range(55):
            self.put(f"old-{i:02d}", state="done", ended_at=z(-100 - i))
        rows = cells(self.ok("list", "--all"))
        self.assertEqual(len(rows), 1 + 3 + 50 + 1)
        self.assertEqual((rows[4][0], rows[5][0], rows[-2][0]), ("done-d", "old-00", "old-48"))

    def test_list_with_nothing_open_says_so(self):
        self.assertEqual(self.ok("list"), "no run record\nno clocks yet\n")
        self.assertEqual(self.ok("list", "--all"), "no run record\nno clocks yet\n")
        self.assertFalse(self.folder.exists())
        self.put("done-d", state="done", ended_at=z(-30))
        self.assertEqual(self.ok("list"), "no open run record (1 record of runs that ended: --all)\nno clocks yet\n")

    def test_list_names_a_file_that_is_no_record(self):
        self.fill()
        (self.folder / "broken.json").write_text("{half")
        lines = self.ok("list").splitlines()
        self.assertEqual(len(lines), 6)
        self.assertEqual(lines[-2], "no record: broken.json is not JSON: fix or remove the file")

    def test_list_json_is_one_document(self):
        self.fill()
        (self.folder / "broken.json").write_text("[]")
        doc = json.loads(self.ok("list", "--json"))
        self.assertEqual(sorted(doc), ["at", "bad", "clocks", "runs"])
        self.assertEqual((doc["at"], [r["id"] for r in doc["runs"]]), (z(), ["run-a", "wait-b", "ready-c"]))
        self.assertEqual(doc["bad"], [{"id": "broken", "why": "is not a JSON object"}])
        self.assertEqual(doc["clocks"], {"ready_to_start": None, "start_to_first_result": None,
                                         "start_to_first_measurement": None})
        self.assertEqual(len(json.loads(self.ok("list", "--all", "--json"))["runs"]), 5)

    def test_the_clocks_are_medians_over_the_last_seven_days(self):
        # a first result that is a technical check, and the real measurement after it
        self.put("a", state="done", ready_at=z(-100), started_at=z(-96), first_result_at=z(-58),
                 first_measured_at=z(-40))
        self.put("b", state="running", ready_at=z(-50), started_at=z(-40))
        self.put("c", state="running", ready_at=z(-30), started_at=z(-28), first_result_at=z(-8),
                 first_measured_at=z(-4))
        # recorded as running from its first second: no wait as ready to count
        self.put("d", state="running", ready_at=z(-20), started_at=z(-20), first_result_at=z(-10))
        # older than seven days
        week = 7 * 1440
        self.put("e", state="done", ready_at=z(-week - 500), started_at=z(-week - 100), first_result_at=z(-week - 1),
                 first_measured_at=z(-week - 1))
        # a stamp that is no time counts nowhere
        self.put("f", state="done", ready_at="soon", started_at=z(-5), first_result_at="later",
                 first_measured_at="later")
        self.assertEqual(self.ok("list").splitlines()[-1],
                         "ready to start: median 4 min (3 runs); start to first result: median 20 min (3 runs); "
                         "start to first real measurement: median 40 min (2 runs)")
        self.assertEqual(json.loads(self.ok("list", "--json"))["clocks"],
                         {"ready_to_start": {"median_minutes": 4.0, "runs": 3},
                          "start_to_first_result": {"median_minutes": 20.0, "runs": 3},
                          "start_to_first_measurement": {"median_minutes": 40.0, "runs": 2}})

    def test_one_clock_without_the_other(self):
        self.put("a", state="running", ready_at=z(-100), started_at=z(-96))
        self.assertEqual(self.ok("list").splitlines()[-1],
                         "ready to start: median 4 min (1 run); start to first result: no run yet; start to first "
                         "real measurement: no run yet")
        # the third alone: a real measurement of a run that was recorded as running
        self.put("a", state="running", ready_at=z(-96), started_at=z(-96), first_measured_at=z(-6))
        self.assertEqual(self.ok("list").splitlines()[-1],
                         "ready to start: no run yet; start to first result: no run yet; start to first real "
                         "measurement: median 90 min (1 run)")

    def test_the_clocks_come_from_the_commands_stamps(self):
        self.new("a")
        self.ok("start", "a", minutes=4)
        self.ok("result", "a", "the build passed its smoke test", minutes=42)
        self.assertEqual(self.ok("list", minutes=50).splitlines()[-1],
                         "ready to start: median 4 min (1 run); start to first result: median 38 min (1 run); "
                         "start to first real measurement: no run yet")
        # the first real measurement is a clock of its own
        self.ok("result", "a", "0.81 on the holdout", "--measured", minutes=60)
        self.assertEqual(self.ok("list", minutes=70).splitlines()[-1],
                         "ready to start: median 4 min (1 run); start to first result: median 38 min (1 run); "
                         "start to first real measurement: median 56 min (1 run)")


class ExceptionTests(Runs):
    def test_1_a_failed_run_and_a_check_that_said_no(self):
        self.put("a-failed", state="failed", ran=False, result="out of memory at step 3", next="run it on gpu-2")
        self.put("b-check", state="done", ran=True, test="fail", launch="held",
                 result="0.795 on the holdout, base 0.800", next="drop the wider net")
        self.put("c-held", state="done", ran=True, test="pass", launch="held", result="built", next="review it")
        self.put("d-fine", state="done", ran=True, test="pass", launch="allowed", result="built", next="train")
        self.put("e-bare", state="failed")
        self.assertEqual(M.exceptions(self.folder, T0, 30), [
            ("a-failed", "a-failed failed: out of memory at step 3; next: run it on gpu-2"),
            ("b-check", "b-check ran and its check said no: 0.795 on the holdout, base 0.800; next: drop the "
                        "wider net"),
            ("c-held", "c-held is done and its next step is held: built; next: review it"),
            ("e-bare", "e-bare failed: no result recorded; next: none recorded")])

    def test_2_done_and_waits_for_a_decision(self):
        self.put("a", state="done", test="pass", launch="allowed", needs="master", next="enter v7 or keep v6")
        self.put("b", state="done", test="none", launch="n/a", needs="owner", next="buy a second GPU")
        self.put("c", state="done", test="pass", launch="allowed", needs="none", next="train v8")
        self.put("d", state="running", needs="owner", next="later")
        self.assertEqual(self.texts(), ["a is done and waits for a decision of the master: enter v7 or keep v6",
                                        "b is done and waits for a decision of the owner: buy a second GPU"])
        # a failed run that needs a decision says both
        self.put("e", state="failed", needs="owner", result="no quota", next="ask for quota")
        self.assertEqual(self.texts()[2:], ["e failed: no quota; next: ask for quota",
                                            "e failed and waits for a decision of the owner: ask for quota"])

    def test_3_a_measured_result_reaches_the_master(self):
        self.put("a", state="done", test="pass", launch="allowed", measured=True, result="+0.012 against the base")
        self.put("b", state="done", test="pass", launch="allowed", measured=False, result="built")
        self.put("c", state="running", measured=True, result="epoch 3: 0.81")
        self.put("d", state="done", test="pass", launch="allowed", measured="yes", result="not the JSON true")
        self.assertEqual(M.exceptions(self.folder, T0, 30), [("a", "a brought a result: +0.012 against the base")])

    def test_4_a_deadline_that_passed_while_it_is_open(self):
        self.put("a", state="running", deadline=z(10))
        self.assertEqual(self.texts(minutes=9), [])
        self.assertEqual(self.texts(minutes=10), [f"a is running past its deadline {z(10)}"])
        self.put("b", state="waiting", waits_on="a GPU", deadline=z(10))
        self.put("c", state="ready", ready_at=z(9), deadline=z(10))
        self.put("d", state="done", test="pass", launch="allowed", deadline=z(10))
        self.put("e", state="cancelled", deadline=z(10))
        self.put("f", state="running", deadline="when it is ready")
        self.assertEqual(self.texts(minutes=11), [f"a is running past its deadline {z(10)}",
                                                  f"b is waiting past its deadline {z(10)}",
                                                  f"c is ready past its deadline {z(10)}"])

    def test_4_a_date_holds_through_its_day_in_utc(self):
        self.put("a", state="running", deadline="2026-12-19")
        day_end = datetime(2026, 12, 20, tzinfo=timezone.utc)
        self.assertEqual(M.exceptions(self.folder, day_end - timedelta(seconds=1), 30), [])
        self.assertEqual(M.exceptions(self.folder, day_end, 30), [("a", "a is running past its deadline 2026-12-19")])

    def test_5_ready_for_longer_than_the_limit(self):
        self.put("a", state="ready", ready_at=z())
        self.put("b", state="running", ready_at=z(), started_at=z(1))
        self.assertEqual(self.texts(minutes=30), [])
        self.assertEqual(self.texts(minutes=31), ["a has been ready for over 30 minutes and nobody started it"])
        # the limit is the caller's; a limit that is no number above 0 is the default
        self.assertEqual(self.texts(minutes=6, limit=5), ["a has been ready for over 5 minutes and nobody started it"])
        self.assertEqual(self.texts(minutes=8, limit=7.5),
                         ["a has been ready for over 7.5 minutes and nobody started it"])
        for bad in (None, "5", 0, -1, True):
            with self.subTest(limit=bad):
                self.assertEqual(self.texts(minutes=20, limit=bad), [])
                self.assertEqual(len(self.texts(minutes=31, limit=bad)), 1)

    def test_6_waiting_and_not_saying_on_what(self):
        self.put("a", state="waiting", waits_on="")
        self.put("b", state="waiting")
        self.put("c", state="waiting", waits_on="  ")
        self.put("d", state="waiting", waits_on="the GPU of run-a (worker-1)")
        self.put("e", state="waiting", waits_on=None)
        self.assertEqual(self.texts(), [f"{x} is waiting and does not say on what" for x in "abce"])

    def test_7_a_file_that_is_no_record(self):
        self.folder.mkdir(parents=True)
        for name, text in {"a-half.json": "{half", "b-list.json": "[1, 2]", "c-nostate.json": '{"what": "x"}',
                           "d-state.json": '{"state": "sleeping"}', "e-null.json": '{"state": null}',
                           "f-empty.json": "", "g-bytes.json": None,
                           "t1.sync-conflict-20261219-101010-ABCDEFG.json": '{"state": "running"}',
                           # not looked at: hidden files, and files that do not end in .json
                           ".t1.json.abc123": "{half", ".hidden.json": "{half", "notes.txt": "x", "t1.json.bak": "{"
                           }.items():
            if text is None:
                (self.folder / name).write_bytes(b"\xff\xfe\x00")
            else:
                (self.folder / name).write_text(text)
        self.assertEqual(M.exceptions(self.folder, T0, 30), [
            ("a-half", "a-half.json is not JSON: fix or remove the file"),
            ("b-list", "b-list.json is not a JSON object: fix or remove the file"),
            ("c-nostate", "c-nostate.json has no valid state: fix or remove the file"),
            ("d-state", "d-state.json has no valid state: fix or remove the file"),
            ("e-null", "e-null.json has no valid state: fix or remove the file"),
            ("f-empty", "f-empty.json is not JSON: fix or remove the file"),
            ("g-bytes", "g-bytes.json is not JSON: fix or remove the file"),
            ("t1.sync-conflict-20261219-101010-ABCDEFG", "t1.sync-conflict-20261219-101010-ABCDEFG.json has a name "
             "that is no run ID: fix or remove the file")])
        self.assertEqual(M.load(self.folder), [])

    def test_a_record_can_give_more_than_one(self):
        self.put("a", state="done", test="fail", launch="held", needs="master", measured=True, result="0.79",
                 next="drop it")
        self.put("b", state="ready", ready_at=z(-60), deadline=z(-1))
        self.assertEqual(self.texts(), ["a ran and its check said no: 0.79; next: drop it",
                                        "a is done and waits for a decision of the master: drop it",
                                        "a brought a result: 0.79",
                                        f"b is ready past its deadline {z(-1)}",
                                        "b has been ready for over 30 minutes and nobody started it"])

    def test_long_text_is_cut_in_an_exception(self):
        self.put("a", state="failed", result="r" * 5000, next="n" * 5000)
        text = self.texts()[0]
        self.assertLess(len(text), 450)
        self.assertIn("r" * 100 + "...; next: " + "n" * 100, text.replace("r" * 137, "", 1))


class AckTests(Runs):
    def failed(self, rid="t1"):
        self.new(rid, "--state", "running")
        self.ok("done", rid, "--ran", "no", "--test", "none", "--launch", "n/a", "--result", "out of memory",
                "--next", "run it on gpu-2", minutes=10)

    def test_an_acked_record_is_quiet_until_it_changes(self):
        self.failed()
        self.assertEqual(self.texts(minutes=11), ["t1 failed: out of memory; next: run it on gpu-2"])
        self.assertEqual(self.ok("ack", "t1", minutes=12), "seen: t1\n")
        rec = self.rec()
        # the same instant on both stamps
        self.assertEqual((rec["seen_at"], rec["updated_at"]), (z(12), z(12)))
        for later in (12, 13, 5000):
            self.assertEqual(self.texts(minutes=later), [])
        self.assertEqual(self.go("check", minutes=13)[0], 1)
        # an ack of a quiet record changes nothing
        before = (self.folder / "t1.json").read_text()
        self.assertEqual(self.ok("ack", "t1", minutes=14), "no exception now, not stamped: t1\n")
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        # it changes: the exception is back
        self.ok("set", "t1", "next=retry with half the batch", minutes=20)
        rec = self.rec()
        self.assertEqual((rec["seen_at"], rec["updated_at"]), (z(12), z(20)))
        self.assertEqual(self.texts(minutes=21), ["t1 failed: out of memory; next: retry with half the batch"])

    def test_a_change_in_the_second_of_the_ack_is_still_newer(self):
        self.failed()
        self.ok("ack", "t1", minutes=12)
        self.ok("set", "t1", "next=retry", minutes=12)
        rec = self.rec()
        self.assertEqual(rec["seen_at"], z(12))
        self.assertEqual(M.to_time(rec["updated_at"]) - M.to_time(rec["seen_at"]), timedelta(seconds=1))
        self.assertEqual(len(self.texts(minutes=12)), 1)
        # and with a clock that went back
        self.ok("ack", "t1", minutes=13)
        self.assertEqual(self.texts(minutes=13), [])
        self.ok("set", "t1", "next=retry on gpu-3", minutes=2)
        rec = self.rec()
        self.assertGreater(M.to_time(rec["updated_at"]), M.to_time(rec["seen_at"]))
        self.assertEqual(len(self.texts(minutes=13)), 1)

    def test_an_ack_is_never_before_the_last_change(self):
        # the record was changed by a machine whose clock is ahead
        self.put("t1", state="failed", updated_at=z(30))
        self.ok("ack", "t1", minutes=12)
        rec = self.rec()
        self.assertEqual((rec["seen_at"], rec["updated_at"]), (z(30), z(30)))
        self.assertEqual(self.texts(minutes=12), [])

    def test_ack_all_stamps_only_the_records_with_an_exception(self):
        self.failed("f1")
        self.new("r1", minutes=10)
        self.put("w1", state="waiting", waits_on="")
        before = (self.folder / "r1.json").read_text()
        self.assertEqual(self.ok("ack", "--all", minutes=12), "seen: f1, w1\n")
        self.assertEqual((self.folder / "r1.json").read_text(), before)
        self.assertEqual(self.texts(minutes=13), [])
        # what had not happened yet at the ack is still told
        self.assertEqual(self.texts(minutes=41), ["r1 has been ready for over 30 minutes and nobody started it"])
        self.assertEqual(self.ok("ack", "--all", minutes=42), "seen: r1\n")
        self.assertEqual(self.ok("ack", "--all", minutes=43), "nothing to ack: no record has an exception\n")

    def test_a_deadline_that_passes_after_the_ack_is_told_though_nobody_changed_the_record(self):
        self.new("t1", "--deadline", "2h")
        self.assertEqual(self.texts(minutes=31), ["t1 has been ready for over 30 minutes and nobody started it"])
        self.assertEqual(self.ok("ack", "t1", minutes=35), "seen: t1\n")
        before = (self.folder / "t1.json").read_text()
        for later in (36, 119):
            self.assertEqual(self.texts(minutes=later), [])
        # its moment comes: the deadline alone, not what the ack covered
        late = [f"t1 is ready past its deadline {z(120)}"]
        self.assertEqual(self.texts(minutes=120), late)
        self.assertEqual(self.go("check", minutes=500), (0, late[0] + "\n", ""))
        self.assertEqual(M.runs_line(self.folder, at(500), 30)[1], late[0])
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        # an ack given after the deadline passed silences it
        self.assertEqual(self.ok("ack", "--all", minutes=125), "seen: t1\n")
        for later in (125, 126, 50000):
            self.assertEqual(self.texts(minutes=later), [])
        self.assertEqual(self.go("check", minutes=130)[0], 1)

    def test_the_ready_limit_reached_after_the_ack_is_told_though_nobody_changed_the_record(self):
        self.new("t1", "--deadline", "10m")
        self.assertEqual(self.texts(minutes=10), [f"t1 is ready past its deadline {z(10)}"])
        self.assertEqual(self.ok("ack", "t1", minutes=12), "seen: t1\n")
        before = (self.folder / "t1.json").read_text()
        for later in (13, 30):
            self.assertEqual(self.texts(minutes=later), [])
        # its moment comes: the limit alone, not the deadline the ack covered
        late = ["t1 has been ready for over 30 minutes and nobody started it"]
        self.assertEqual(self.texts(minutes=31), late)
        self.assertEqual(self.go("check", minutes=500), (0, late[0] + "\n", ""))
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        # an ack given after the limit was passed silences it
        self.assertEqual(self.ok("ack", "t1", minutes=33), "seen: t1\n")
        for later in (33, 34, 50000):
            self.assertEqual(self.texts(minutes=later), [])
        self.assertEqual(self.ok("ack", "--all", minutes=35), "nothing to ack: no record has an exception\n")

    def test_an_ack_covers_the_limit_it_was_given_under(self):
        # acked under a limit of 5 minutes: the default limit is reached after that ack
        self.new("t1")
        self.assertEqual(self.ok("ack", "t1", "--ready-minutes", "5", minutes=10), "seen: t1\n")
        self.assertEqual(self.texts(minutes=11, limit=5), [])
        self.assertEqual(self.texts(minutes=30), [])
        self.assertEqual(self.texts(minutes=31), ["t1 has been ready for over 30 minutes and nobody started it"])

    def test_the_other_kinds_stay_quiet_when_a_deadline_passes_after_the_ack(self):
        self.put("w1", state="waiting", waits_on="", deadline=z(60))
        self.put("r1", state="running", deadline=z(60), seen_at=z(5), updated_at=z(5))
        self.put("d1", state="done", test="fail", launch="held", needs="owner", measured=True, deadline=z(60))
        self.assertEqual(self.ok("ack", "--all", minutes=5), "seen: d1, w1\n")
        self.assertEqual(self.texts(minutes=59), [])
        # the open ones are past their deadline; the one that ended has none to pass
        self.assertEqual(self.texts(minutes=60), [f"r1 is running past its deadline {z(60)}",
                                                  f"w1 is waiting past its deadline {z(60)}"])

    def test_the_moment_against_stamps_written_by_hand(self):
        # a deadline at minute 10: an ack before it did not see it; one at or after it did
        for seen, told in ((z(5), 1), (z(9), 1), (z(10), 0), (z(11), 0)):
            with self.subTest(kind="deadline", seen=seen):
                self.put("t1", state="running", deadline=z(10), updated_at=z(5), seen_at=seen)
                self.assertEqual(self.texts(minutes=9), [])
                self.assertEqual(len(self.texts(minutes=60)), told)
        # a date holds through its day: an ack on that day did not see it pass
        for seen, told in (("2026-12-19T23:59:59Z", 1), ("2026-12-20T00:00:00Z", 0)):
            with self.subTest(kind="date", seen=seen):
                self.put("t1", state="waiting", waits_on="a GPU", deadline="2026-12-19", updated_at=z(), seen_at=seen)
                self.assertEqual(len(self.texts(minutes=3000)), told)
        # ready since minute 0, the limit 30: it is over the limit after minute 30, and an ack from then on saw it
        for seen, told in ((z(5), 1), (z(30), 1), (z(31), 0), (z(400), 0)):
            with self.subTest(kind="ready", seen=seen):
                self.put("t1", state="ready", ready_at=z(), updated_at=z(), seen_at=seen)
                self.assertEqual(self.texts(minutes=30), [])
                self.assertEqual(len(self.texts(minutes=401)), told)
        # no ready_at: the limit counts from the last change, and an ack keeps the record quiet
        self.put("t1", state="ready", ready_at=None, updated_at=z(), seen_at=z(5))
        self.assertEqual(self.texts(minutes=5000), [])
        self.put("t1", state="ready", ready_at=None, updated_at=z(), seen_at=None)
        self.assertEqual(len(self.texts(minutes=31)), 1)
        # a change after the ack: everything is told again, as before
        self.put("t1", state="ready", ready_at=z(), deadline=z(10), updated_at=z(50), seen_at=z(40))
        self.assertEqual(len(self.texts(minutes=60)), 2)

    def test_ack_takes_the_limit_of_the_ready_time(self):
        self.new("r1")
        self.assertEqual(self.ok("ack", "r1", minutes=10), "no exception now, not stamped: r1\n")
        self.assertEqual(self.ok("ack", "r1", "--ready-minutes", "5", minutes=10), "seen: r1\n")
        self.assertEqual(self.rec("r1")["seen_at"], z(10))

    def test_ack_refuses_what_it_cannot_stamp(self):
        self.failed("f1")
        (self.folder / "broken.json").write_text("{half")
        code, out, err = self.go("ack", "f1", "nope", "broken", minutes=12)
        self.assertEqual((code, out), (2, "seen: f1\n"))
        self.assertIn("no run record nope", err)
        self.assertIn("broken.json is not JSON and cannot be acked", err)
        # --all leaves the broken file an exception and says so
        self.put("w1", state="waiting")
        code, out, err = self.go("ack", "--all", minutes=13)
        self.assertEqual((code, out), (0, "seen: w1\n"))
        self.assertIn("broken.json", err)
        self.assertEqual(self.texts(minutes=14), ["broken.json is not JSON: fix or remove the file"])
        # IDs or --all, not both and not neither
        self.assertEqual(self.go("ack")[0], 2)
        self.assertEqual(self.go("ack", "f1", "--all")[0], 2)

    def test_ack_with_no_records(self):
        self.assertEqual(self.ok("ack", "--all"), "nothing to ack: no run records\n")
        self.assertEqual(self.go("ack", "t1")[0], 2)
        self.assertFalse(self.folder.exists())

    def test_the_rule_on_stamps_written_by_hand(self):
        # seen at or after the last change: quiet; seen before it: told
        for seen, told in ((z(5), 0), (z(6), 0), (z(4), 1), (None, 1), ("not a time", 1)):
            with self.subTest(seen=seen):
                self.put("t1", state="failed", updated_at=z(5), seen_at=seen)
                self.assertEqual(len(self.texts(minutes=60)), told)


class CheckTests(Runs):
    def test_check_exits_1_with_one_quiet_line_when_there_is_nothing_to_tell(self):
        self.assertEqual(self.go("check"), (1, "nothing to tell (no run records)\n", ""))
        self.assertFalse(self.folder.exists())
        self.new()
        self.new("t2", "--state", "running")
        self.assertEqual(self.go("check", minutes=30),
                         (1, "nothing to tell (2 open: 1 running, 0 waiting, 1 ready; 0 done today)\n", ""))

    def test_check_prints_one_line_for_each_exception_and_exits_0(self):
        self.new()
        self.new("t2", "--state", "running")
        self.ok("done", "t2", "--ran", "no", "--test", "none", "--launch", "n/a", "--result", "out of memory",
                minutes=3)
        self.assertEqual(self.go("check", minutes=31),
                         (0, "t1 has been ready for over 30 minutes and nobody started it\n"
                             "t2 failed: out of memory; next: none recorded\n", ""))
        # the limit can be given
        self.assertEqual(self.go("check", "--ready-minutes", "45", minutes=31),
                         (0, "t2 failed: out of memory; next: none recorded\n", ""))
        self.assertEqual(self.go("check", "--ready-minutes", "2.5", minutes=4)[1].splitlines()[0],
                         "t1 has been ready for over 2.5 minutes and nobody started it")

    def test_wrong_usage_exits_2(self):
        self.new()
        cases = {"no command": [], "an unknown command": ["remove", "t1"], "check with an ID": ["check", "t1"],
                 "no minutes": ["check", "--ready-minutes", "0"], "minutes that are no number":
                 ["check", "--ready-minutes", "soon"], "list with an ID": ["list", "t1"], "start with no ID":
                 ["start"], "an unknown option": ["start", "t1", "--force"], "result with no text": ["result", "t1"],
                 "show with no ID": ["show"], "show with two": ["show", "t1", "t2"]}
        for name, args in cases.items():
            with self.subTest(name):
                code, out, _err = self.go(*args)
                self.assertEqual((code, out), (2, ""))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            M.main(["a/b", "--root", str(self.root), "check"])
        self.assertEqual(stop.exception.code, 2)

    def test_an_error_of_the_tools_own_exits_3_never_1(self):
        # the folder's place is taken by a file
        self.folder.parent.mkdir(parents=True)
        self.folder.write_text("in the way")
        for args in (["check"], ["list"], ["new", "t1", "--what", "x", "--owner", "o"], ["start", "t1"]):
            with self.subTest(args[0]):
                code, out, err = self.go(*args)
                self.assertEqual((code, out), (3, ""))
                self.assertTrue(err.startswith("kaggle_runs: "), err)
                self.assertEqual(len(err.strip().splitlines()), 1)
        # and anything it did not expect
        with mock.patch.object(M, "scan", side_effect=RuntimeError("boom")):
            code, out, err = self.go("check")
        self.assertEqual((code, out, err), (3, "", "kaggle_runs: failed (RuntimeError: boom)\n"))

    def test_the_exit_codes_of_the_command(self):
        def run(*args):
            p = subprocess.run([sys.executable, str(TOOL), SLUG, *args, "--root", str(self.root)],
                               capture_output=True, text=True, timeout=60)
            return p.returncode, p.stdout, p.stderr

        self.assertEqual(run("check"), (1, "nothing to tell (no run records)\n", ""))
        self.assertEqual(run("new", "t1", "--what", "Train v7", "--owner", "worker-2")[0], 0)
        self.assertEqual(run("check")[0], 1)
        self.assertEqual(run("done", "t1", "--ran", "no", "--test", "none", "--launch", "n/a")[0], 0)
        self.assertEqual(run("check"), (0, "t1 failed: no result recorded; next: none recorded\n", ""))
        self.assertEqual(run("ack", "t1")[:2], (0, "seen: t1\n"))
        self.assertEqual(run("check")[0], 1)
        self.assertEqual(run("start", "nope")[0], 2)
        self.assertEqual(run("check", "--ready-minutes")[0], 2)
        p = subprocess.run([sys.executable, str(TOOL), SLUG], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 2)
        p = subprocess.run([sys.executable, str(TOOL), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0)
        self.assertIn("check", p.stdout)


class LineTests(Runs):
    def test_no_folder_or_no_file_is_no_run_records(self):
        self.assertEqual(M.runs_line(self.folder, T0, 30), ("no run records", None))
        self.folder.mkdir(parents=True)
        self.assertEqual(M.runs_line(str(self.folder), T0, 30), ("no run records", None))
        (self.folder / ".lock").write_text("")
        (self.folder / "notes.txt").write_text("x")
        self.assertEqual(M.runs_line(self.folder, T0, 30), ("no run records", None))
        self.assertEqual((M.load(self.folder), M.exceptions(self.folder, T0, 30)), ([], []))

    def test_the_line_counts_what_is_open_and_what_was_done_today(self):
        self.put("r1", state="running", started_at=z(-10))
        self.put("r2", state="running", started_at=z(-20))
        self.put("w1", state="waiting", waits_on="the GPU of r1 (worker-1)")
        self.put("k1", state="ready", ready_at=z(-5))
        fine = {"state": "done", "ran": True, "test": "pass", "launch": "allowed"}
        self.put("d1", **fine, ended_at=z(-60))
        self.put("d2", **fine, ended_at=z(-719))  # 00:01 of the day, UTC
        self.put("d3", **fine, ended_at=z(-721))  # 23:59 of the day before
        self.put("d4", **fine)                    # no end stamped
        self.put("c1", state="cancelled", ended_at=z(-30))
        self.assertEqual(M.runs_line(self.folder, T0, 30),
                         ("4 open: 2 running, 1 waiting, 1 ready; 2 done today", None))
        # a failed run is not done, and it is a flag
        self.put("f1", state="failed", ended_at=z(-30))
        self.assertEqual(M.runs_line(self.folder, T0, 30),
                         ("4 open: 2 running, 1 waiting, 1 ready; 2 done today",
                          "f1 failed: no result recorded; next: none recorded"))

    def test_the_flag_is_the_exceptions_joined(self):
        self.put("f1", state="failed", result="out of memory", next="run it on gpu-2")
        self.put("w1", state="waiting")
        self.assertEqual(M.runs_line(self.folder, T0, 30),
                         ("1 open: 0 running, 1 waiting, 0 ready; 0 done today",
                          "f1 failed: out of memory; next: run it on gpu-2; w1 is waiting and does not say on what"))
        self.ok("ack", "--all")
        self.assertEqual(M.runs_line(self.folder, T0, 30),
                         ("1 open: 0 running, 1 waiting, 0 ready; 0 done today", None))

    def test_the_flag_does_not_change_while_the_records_do_not(self):
        self.put("k1", state="ready", ready_at=z())
        self.put("r1", state="running", started_at=z(), deadline=z(20))
        self.put("f1", state="failed", ended_at=z())
        flags = [M.runs_line(self.folder, at(m), 30)[1] for m in (31, 32, 47, 600, 6000, 600000)]
        self.assertEqual(len(set(flags)), 1)
        self.assertEqual(flags[0], "f1 failed: no result recorded; next: none recorded; k1 has been ready for over "
                         f"30 minutes and nobody started it; r1 is running past its deadline {z(20)}")
        # no measured age in it: the limit, and the deadline as written
        self.assertNotRegex(flags[0].replace(z(20), ""), r"\b(31|32|47|600)\b")
        self.assertEqual([t for _i, t in M.exceptions(self.folder, at(31), 30)],
                         [t for _i, t in M.exceptions(self.folder, at(6000), 30)])

    def test_a_long_flag_names_six_and_counts_the_rest(self):
        for i in range(8):
            self.put(f"f{i}", state="failed")
        line, flag = M.runs_line(self.folder, T0, 30)
        self.assertEqual(line, "0 open: 0 running, 0 waiting, 0 ready; 0 done today")
        self.assertEqual(flag.count(" failed: "), 6)
        self.assertTrue(flag.endswith("; and 2 more: kaggle_runs.py <slug> check lists them"), flag)
        self.assertEqual(len(M.exceptions(self.folder, T0, 30)), 8)

    def test_files_that_are_no_record_are_flagged_though_no_record_is_there(self):
        self.folder.mkdir(parents=True)
        (self.folder / "broken.json").write_text("{half")
        self.assertEqual(M.runs_line(self.folder, T0, 30),
                         ("0 open: 0 running, 0 waiting, 0 ready; 0 done today",
                          "broken.json is not JSON: fix or remove the file"))

    def test_a_folder_that_cannot_be_read_is_said_on_the_line(self):
        self.folder.parent.mkdir(parents=True)
        self.folder.write_text("in the way")
        self.assertEqual(M.runs_line(self.folder, T0, 30), ("the run records cannot be read (Not a directory)", None))

    def test_now_is_a_datetime_seconds_or_iso_text(self):
        self.put("k1", state="ready", ready_at="2020-01-01T00:00:00Z", updated_at="2020-01-01T00:00:00Z")
        want = M.runs_line(self.folder, at(31), 30)
        self.assertIsNotNone(want[1])
        for now in (at(31).replace(tzinfo=None), at(31).timestamp(), z(31), z(31).replace("Z", "+00:00"),
                    at(31).astimezone(timezone(timedelta(hours=-8)))):
            with self.subTest(now=now):
                self.assertEqual(M.runs_line(self.folder, now, 30), want)
                self.assertEqual(len(M.exceptions(self.folder, now, 30)), 1)
        # None is the clock
        self.assertEqual(M.runs_line(self.folder, None, 30), want)
        self.assertEqual(M.runs_line(self.folder), want)

    def test_load_gives_the_records_with_their_ids(self):
        self.put("b", state="running")
        self.put("a", state="done")
        # the ID is the file's name, whatever the file says
        (self.folder / "c.json").write_text(json.dumps({"id": "other", "state": "ready"}))
        (self.folder / "broken.json").write_text("{half")
        (self.folder / "nostate.json").write_text("{}")
        records = M.load(self.folder)
        self.assertEqual([(r["id"], r["state"]) for r in records], [("a", "done"), ("b", "running"), ("c", "ready")])
        self.assertTrue(all(isinstance(r, dict) for r in records))


class DeadlineTests(Runs):
    def test_the_forms_of_a_deadline(self):
        forms = {"2026-12-20T18:00:00Z": "2026-12-20T18:00:00Z",       # an ISO time
                 "2026-12-20T20:00:00+02:00": "2026-12-20T18:00:00Z",  # in another zone: kept in UTC
                 "2026-12-20 18:00": "2026-12-20T18:00:00Z",           # no zone means UTC
                 "2026-12-20": "2026-12-20",                           # an ISO date, kept as the date
                 "45m": z(45), "6h": z(360), "2d": z(2880), "1.5h": z(90), " 6H ": z(360)}  # a span from now
        for i, (given, stored) in enumerate(forms.items()):
            with self.subTest(given=given):
                self.new(f"t{i}", "--deadline", given)
                self.assertEqual(self.rec(f"t{i}")["deadline"], stored)

    def test_what_is_no_deadline(self):
        for i, bad in enumerate(("tomorrow", "45", "0m", "6w", "2026-13-45", "20261220", "2026-12", "6 weeks", "",
                                 "9999999999999d")):
            with self.subTest(bad=bad):
                code, out, err = self.go("new", f"t{i}", "--what", "x", "--owner", "o", "--deadline", bad)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("not a deadline", err)
        self.assertEqual([n for n in self.files() if n.endswith(".json")], [])

    def test_a_span_is_from_the_time_of_the_command(self):
        self.new("t1", "--deadline", "45m", minutes=100)
        self.assertEqual(self.rec()["deadline"], z(145))
        self.assertEqual(self.texts(minutes=144, limit=600), [])
        self.assertEqual(self.texts(minutes=145, limit=600), [f"t1 is ready past its deadline {z(145)}"])
        # moved with set, it is quiet again
        self.ok("set", "t1", "deadline=2026-12-25", minutes=146)
        self.assertEqual((self.rec()["deadline"], self.texts(minutes=147, limit=600)), ("2026-12-25", []))


class BadFileTests(Runs):
    def test_a_bad_json_file_is_an_exception_and_no_record(self):
        self.new("good")
        (self.folder / "broken.json").write_text('{"id": "broken", "state": "runn')
        self.assertEqual([r["id"] for r in M.load(self.folder)], ["good"])
        self.assertEqual(M.exceptions(self.folder, T0, 30),
                         [("broken", "broken.json is not JSON: fix or remove the file")])
        self.assertEqual(self.go("check"), (0, "broken.json is not JSON: fix or remove the file\n", ""))
        self.assertIn("no record: broken.json is not JSON", self.ok("list"))
        # no command works on it, and none writes over it
        before = (self.folder / "broken.json").read_text()
        for args in (["start", "broken"], ["wait", "broken", "--on", "x"], ["result", "broken", "0.8"],
                     ["done", "broken", "--ran", "yes", "--test", "pass", "--launch", "allowed"],
                     ["cancel", "broken", "--why", "x"], ["set", "broken", "next=x"], ["ack", "broken"],
                     ["new", "broken", "--what", "x", "--owner", "o"], ["show", "broken"]):
            with self.subTest(args[0]):
                code, out, _err = self.go(*args)
                self.assertEqual((code, out), (2, ""))
        self.assertEqual((self.folder / "broken.json").read_text(), before)

    def test_a_state_is_read_with_spaces_and_upper_case_aside(self):
        # as the status page reads a record written by hand
        self.put("t1", state=" Running ")
        self.put("t2", state="DONE", test="fail", launch="held")
        self.assertEqual([(r["id"], r["state"]) for r in M.load(self.folder)], [("t1", "running"), ("t2", "done")])
        self.assertEqual(self.texts(), ["t2 ran and its check said no: no result recorded; next: none recorded"])
        code, _out, err = self.go("start", "t2")
        self.assertEqual(code, 2)
        self.assertIn("t2 is done", err)

    def test_a_record_with_no_valid_state_is_set_right_by_a_command(self):
        self.put("t1", state="sleeping")
        self.assertEqual(self.texts(), ["t1.json has no valid state: fix or remove the file"])
        self.ok("start", "t1", minutes=1)
        self.assertEqual((self.rec()["state"], self.texts(minutes=2)), ("running", []))


class AtomicTests(Runs):
    def test_two_quick_writers_never_leave_half_a_file(self):
        self.new()
        path = self.folder / "t1.json"
        stop, reads, torn = threading.Event(), [0], []

        def reader():
            while not stop.is_set():
                try:
                    doc = json.loads(path.read_text())
                    if doc["id"] != "t1" or set(M.FIELDS) - set(doc):
                        torn.append(sorted(doc))
                except (OSError, ValueError, TypeError, KeyError) as e:
                    torn.append(repr(e))
                reads[0] += 1

        def writer(key, n):
            # each write is some 40 KB, far more than one write() call hands over at once
            for i in range(n):
                M.change(self.folder, "t1", at(i), lambda rec: rec.__setitem__(key, f"{key} {i} " + "x" * 40000))

        watching = threading.Thread(target=reader)
        writers = [threading.Thread(target=writer, args=(key, 120)) for key in ("result", "next")]
        watching.start()
        for t in writers:
            t.start()
        for t in writers:
            t.join()
        stop.set()
        watching.join()
        self.assertEqual(torn, [])
        self.assertGreater(reads[0], 0)
        # neither writer lost the other's last write, and no temp file stayed
        rec = self.rec()
        self.assertTrue(rec["result"].startswith("result 119 x"), rec["result"][:20])
        self.assertTrue(rec["next"].startswith("next 119 x"), rec["next"][:20])
        self.assertEqual(self.files(), [".lock", "t1.json"])

    def test_commands_at_once_all_land(self):
        self.new()
        values = {"line": "wider net", "where": "gpu-2", "input": "build v7", "evidence": "runs/v7/eval.json",
                  "next": "train v8", "result": "0.81 on the holdout"}
        procs = [subprocess.Popen([sys.executable, str(TOOL), SLUG, "set", "t1", f"{k}={v}", "--root", str(self.root)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for k, v in values.items()]
        for p in procs:
            _out, err = p.communicate(timeout=60)
            self.assertEqual(p.returncode, 0, err)
        rec = self.rec()
        self.assertEqual({k: rec[k] for k in values}, values)
        self.assertEqual(self.files(), [".lock", "t1.json"])

    def test_a_write_is_a_temp_file_and_then_a_rename(self):
        self.new()
        before = (self.folder / "t1.json").read_text()
        seen = []

        def replace(tmp, path, real=M.os.replace):
            # at the rename the new record is whole in the temp file, and the old one is still in its place
            seen.append((Path(tmp).parent == self.folder, Path(tmp).name.startswith(".t1.json."),
                         json.loads(Path(tmp).read_text())["next"], Path(path).read_text() == before))
            real(tmp, path)

        with mock.patch.object(M.os, "replace", replace):
            self.ok("set", "t1", "next=train v8", minutes=1)
        self.assertEqual(seen, [(True, True, "train v8", True)])
        self.assertEqual(self.rec()["next"], "train v8")

    def test_a_write_that_fails_leaves_the_old_record_whole(self):
        self.new()
        before = (self.folder / "t1.json").read_text()
        with mock.patch.object(M.os, "replace", side_effect=OSError(28, "No space left on device")):
            code, out, err = self.go("set", "t1", "next=train v8", minutes=1)
        self.assertEqual((code, out, err), (3, "", "kaggle_runs: failed (OSError: No space left on device)\n"))
        self.assertEqual((self.folder / "t1.json").read_text(), before)
        self.assertEqual(self.files(), [".lock", "t1.json"])


def real(minutes_ago=0.0):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class ProjectTests(Project):
    """The tool as a command in a project: its folder, and the pack's setting."""

    def setUp(self):
        super().setUp()
        self.env[M.AUTOCODE_ENV] = "off"

    def run_original(self, *args, cwd=None):
        p = subprocess.run([sys.executable, str(TOOL), *args], cwd=cwd or self.root, capture_output=True, text=True,
                           env=self.env, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def put(self, rid, **fields):
        self.store("runs").mkdir(parents=True, exist_ok=True)
        self.store("runs", f"{rid}.json").write_text(json.dumps({"id": rid, "what": "A run.", "owner": "w", **fields}))

    def setting(self, value, name=".memory/config.json"):
        path = self.root / "aipack" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"kaggle.run_ready_minutes": value}))

    def test_the_records_are_in_the_projects_data_folder(self):
        code, out, err = self.tool("kaggle_runs.py", SLUG, "new", "t1", "--what", "Train v7", "--owner", "worker-2")
        self.assertEqual((code, out), (0, "t1: ready\n"), err)
        self.assertTrue(self.store("runs", "t1.json").is_file())
        # from a folder inside the project too, and from anywhere with --root
        (self.root / "src" / "deep").mkdir(parents=True)
        self.assertEqual(self.run_original(SLUG, "start", "t1", cwd=self.root / "src" / "deep")[0], 0)
        self.assertEqual(self.run_original(SLUG, "result", "t1", "0.81", "--root", str(self.root), cwd=self.tmp)[0], 0)
        rec = json.loads(self.store("runs", "t1.json").read_text())
        self.assertEqual((rec["state"], rec["result"]), ("running", "0.81"))
        self.assertEqual(self.calls(), [])
        # the receipt names the record from the project root, wherever it is asked from
        for cwd, more in ((self.root, []), (self.root / "src" / "deep", []), (self.tmp, ["--root", str(self.root)])):
            code, out, err = self.run_original(SLUG, "show", "t1", *more, cwd=cwd)
            self.assertEqual((code, out.splitlines()[0]), (0, f"__data/kaggle/{SLUG}/runs/t1.json"), err)

    def test_a_jobs_run_is_recorded_from_the_command(self):
        d = self.tmp / "autocode"
        d.mkdir()
        (d / "autocode.py").write_text(FAKE_AUTOCODE)
        (d / "me.json").write_text(json.dumps({"out": json.dumps({"registered": True, "agent": JOB_RUN})}))
        self.env.update({M.AUTOCODE_ENV: str(d / "autocode.py"), "AUTOCODE_SESSION": "ses_test"})
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "new", "t1", "--what", "Train v7", "--owner", "train")[0], 0)
        code, out, err = self.tool("kaggle_runs.py", SLUG, "start", "t1")
        self.assertEqual((code, err), (0, ""))
        self.assertRegex(out, r"^t1: running since \S+\n$")
        code, out, _err = self.tool("kaggle_runs.py", SLUG, "show", "t1")
        self.assertEqual((code, out.splitlines()[3]),
                         (0, "ran by: demo:master:train:2026-12-19T12:04, model anthropic/claude-opus-5-5, effort "
                             "high"))

    def test_outside_a_project_or_task_it_stops(self):
        code, out, err = self.run_original(SLUG, "check", cwd=self.tmp)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no project or task folder here", err)
        (self.root / "second").mkdir()
        (self.root / "second" / "manifest.json").write_text((self.root / "aipack" / "manifest.json").read_text())
        code, _out, err = self.run_original(SLUG, "check")
        self.assertEqual(code, 2)
        self.assertIn("more than one ai-pack (aipack, second)", err)

    def test_it_runs_from_a_task_folder(self):
        task = self.tmp / "task"
        task.mkdir()
        (task / "notes.md").write_text("# Notes\n\nStarted with the ad-hoc-task skill.\n")
        self.assertEqual(self.run_original(SLUG, "new", "t1", "--what", "x", "--owner", "o", cwd=task)[0], 0)
        self.assertTrue((task / "__data" / "kaggle" / SLUG / "runs" / "t1.json").is_file())

    def test_the_pack_sets_how_long_a_run_may_stay_ready(self):
        self.put("t1", state="ready", ready_at=real(10), updated_at=real(10))
        told = (0, "t1 has been ready for over 5 minutes and nobody started it\n", "")
        # the default: 30 minutes
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check")[0], 1)
        # the pack's defaults, and its own setting over them
        self.setting(5, "defaults.json")
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check"), told)
        self.setting(20)
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check")[0], 1)
        self.setting(5)
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check"), told)
        # the option over both
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check", "--ready-minutes", "20")[0], 1)
        # ack --all reads the same limit
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "ack", "--all")[:2], (0, "seen: t1\n"))
        self.assertEqual(self.tool("kaggle_runs.py", SLUG, "check")[0], 1)

    def test_a_setting_of_a_wrong_type_is_said_and_the_default_used(self):
        self.put("t1", state="ready", ready_at=real(10), updated_at=real(10))
        for bad in ("5", True, 0, -3, None, [5]):
            with self.subTest(setting=bad):
                self.setting(bad)
                code, out, err = self.tool("kaggle_runs.py", SLUG, "check")
                self.assertEqual(code, 1, out)
                self.assertEqual(err, "kaggle_runs: kaggle.run_ready_minutes in aipack/.memory/config.json must be "
                                 "a number above 0: fix it (30 used)\n")
        self.put("t1", state="ready", ready_at=real(40), updated_at=real(40))
        code, out, err = self.tool("kaggle_runs.py", SLUG, "check")
        self.assertEqual((code, out), (0, "t1 has been ready for over 30 minutes and nobody started it\n"))


if __name__ == "__main__":
    unittest.main()
