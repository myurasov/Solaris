"""Offline tests for shared/tools/kaggle_dash.py (stdlib unittest; no network, no Kaggle call).

    python3 -m unittest plugins/kaggle/tests/test_kaggle_dash.py

Most tests call the tool in this process, on a folder named with --root and with a clock the test sets
(main(argv, now=...)). The run records and the status JSON are plain JSON files written by hand, by their schemas,
as another tool or a worker writes them. A few tests run the tool as a command: for its project folder, for Ctrl-C
and to see that it writes nothing.
"""

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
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

TOOL = TOOLS / "kaggle_dash.py"
M = load(TOOL, "kaggle_dash_under_test")
# the clock of the tests: noon in UTC, so that a few hours either way stay in one day
T0 = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc)
HEAD = f"{SLUG.upper()} PROGRESS  |  "
MARKS = "🔵🟣🟠🟡⚪🟢🔴⛔"
BORDERS = "│┌┬┐├┼┤└┴┘"


def at(minutes=0.0):
    return T0 + timedelta(minutes=minutes)


def z(minutes=0.0):
    return at(minutes).strftime("%Y-%m-%dT%H:%M:%SZ")


def cells(s):
    """The display cells of a line, counted here and not by the tool: a mark and a wide character take two, a
    combining one none."""
    return sum(2 if c in MARKS or unicodedata.east_asian_width(c) in "WF"
               else 0 if unicodedata.category(c) in ("Mn", "Me", "Cf") else 1 for c in s)


def tables(lines):
    """The tables of a screen: [(the line above the table, its rows)], the head first. A row is its cells' texts, a
    cell's lines joined by a space. In a table without rules between its rows each line is a row."""
    out = []
    for i, line in enumerate(lines):
        if not line.startswith("┌"):
            continue
        groups = [[]]
        for x in lines[i + 1:]:
            if x.startswith("└"):
                break
            if x.startswith("├"):
                groups.append([])
            else:
                groups[-1].append([c.strip() for c in x.split("│")[1:-1]])
        joined = [[" ".join(c for c in col if c) for col in zip(*g)] for g in groups]
        out.append((lines[i - 1], joined if len(groups) != 2 else [joined[0], *groups[1]]))
    return out


def table(lines, title):
    """The rows under the head of the first table that stands under `title`; [] without one."""
    return next((rows[1:] for name, rows in tables(lines) if name == title), [])


def block(lines, title):
    """A track's block: (its heading, its about lines, the rows of its table), or None."""
    for i, line in enumerate(lines):
        if line.startswith(f"{title}  |  "):
            j = next(k for k in range(i, len(lines)) if lines[k].startswith("┌"))
            return line, lines[i + 1:j], tables(lines[j - 1:])[0][1][1:]
    return None


def plural(n):
    return f"{n} more row" + ("" if n == 1 else "s")


class Dash(unittest.TestCase):
    """A project folder of its own with an ai-pack, the tool called in this process. The owner's zone is UTC."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.pack = self.root / "aipack"
        self.pack.mkdir()
        (self.pack / "manifest.json").write_text(PACK_MANIFEST)
        self.defaults(**{"owner.timezone": "UTC"})
        self.folder = self.root / "__data" / "kaggle" / SLUG / "runs"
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
        self.put(rid, state=state, ran=state == "done", ended_at=z(minutes), updated_at=z(minutes), **fields)

    def lines(self, *lines, mtime=None):
        """The status JSON with these research lines; its modification time, `mtime` minutes from the clock."""
        self.status.parent.mkdir(exist_ok=True)
        self.status.write_text(json.dumps({"competition": SLUG,
                                           "research": {"deadline": "2027-01-15", "lines": lines}}))
        when = at(-600 if mtime is None else mtime).timestamp()
        os.utime(self.status, (when, when))

    def go(self, *args, minutes=0.0, now=None, out=None):
        """(exit code, stdout, stderr) of one call, `minutes` after the tests' clock."""
        out, err = out or io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = M.main([SLUG, "--root", str(self.root), *args], now=now or at(minutes))
            except SystemExit as e:  # argparse's own exit
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def screen(self, *args, width=200, height=200, minutes=0.0):
        """The lines of the screen."""
        code, out, err = self.go("--width", str(width), "--height", str(height), *args, minutes=minutes)
        self.assertEqual((code, err), (0, ""), out)
        self.assertTrue(out.endswith("\n"))
        return out[:-1].split("\n")

    def doc(self, *args, minutes=0.0):
        code, out, err = self.go("--json", *args, minutes=minutes)
        self.assertEqual((code, err), (0, ""), out)
        return json.loads(out)

    def glance(self, *args, **kw):
        """The rows of the glance table, by the track's name."""
        return {row[0]: row[1:] for row in table(self.screen(*args, **kw), "TRACKS AT A GLANCE")}


GAME = {"id": "P241", "name": "Game test", "state": "running", "who": "worker-2", "where": "gpu-box",
        "about": "Plays the new policy against the base on real games.", "started": "2026-12-16",
        "next": {"what": "win rate over 200 real games", "by": "2026-12-21", "depends": "the build of v8"},
        "last": {"at": "2026-12-18", "what": "40 games", "result": "+0.012 vs the base, 40 games",
                 "evidence": "runs/v7/games.json"}}
WIDE = {"name": "Wider net", "state": "blocked", "waits_on": "the GPU that eval-v6 holds (worker-1)",
        "next": {"what": "holdout score of the wide net", "by": "2026-12-22T18:30:00Z"}}
OLD = {"id": "P199", "name": "Old baseline", "state": "done", "last": {"at": "2026-12-10", "result": "0.800"}}
TREE = {"name": "Tree model", "state": "dropped"}


class ScreenTests(Dash):
    def demo(self):
        self.lines(GAME, WIDE, "Ensemble", OLD, TREE)
        # a record names its track by the line's id or by its name, whatever the case and the spaces around
        self.put("build-v8", what="Build v8", line="P241", owner="worker-2", state="running", updated_at=z(-10))
        self.put("games-200", what="Play 200 games", line=" game TEST ", owner="worker-3", state="waiting",
                 waits_on="build-v8 (worker-2)", updated_at=z(-5))
        self.put("ens-blend", what="Blend three models", line="ENSEMBLE", owner="worker-4", state="running",
                 phase="testing", result="weights found on fold 1", next="score the blend", updated_at=z(-20))

    def test_the_glance_table_from_lines_and_records(self):
        self.demo()
        lines = self.screen()
        self.assertEqual(tables(lines)[0], ("TRACKS AT A GLANCE", [
            ["Track", "Active run / who", "Status", "Verified so far", "Blocker or next step", "Target"],
            ["P241 Game test", "build-v8 (worker-2) games-200 (worker-3)", "🔵 Running",
             "Dec 18: +0.012 vs the base, 40 games", "win rate over 200 real games", "Dec 21"],
            ["Wider net", "-", "🔴 Blocked", "none yet", "Waiting on: the GPU that eval-v6 holds (worker-1)",
             "Dec 22 6:30 pm"],
            ["Ensemble", "ens-blend (worker-4)", "🟣 Testing", "none yet", "-", "-"]]))
        # a line done or dropped is left out
        self.assertNotIn("Old baseline", "\n".join(lines))
        self.assertNotIn("Tree model", "\n".join(lines))

    def test_the_header_and_the_next_answer(self):
        self.demo()
        lines = self.screen()
        # Changed: the newest change of a record, here five minutes ago
        self.assertEqual(lines[0], HEAD + "Checked 12:00 pm  |  Changed 11:55 am")
        self.assertEqual(lines[1], "Next answer: P241 Game test: win rate over 200 real games, due Dec 21; depends on: "
                                   "the build of v8")
        # no measured record: the newest result is the newest `last` of a line
        self.assertEqual(lines[2], "Newest result: Dec 18 P241 Game test: +0.012 vs the base, 40 games")
        self.assertEqual(lines[3:5], ["", "TRACKS AT A GLANCE"])
        # or the status JSON's own time, when that is later; a time of another day has its day
        self.lines(GAME, mtime=-2)
        self.assertEqual(self.screen()[0], HEAD + "Checked 12:00 pm  |  Changed 11:58 am")
        self.assertEqual(self.screen(minutes=24 * 60)[0], HEAD + "Checked 12:00 pm  |  Changed Dec 19 11:58 am")

    def test_the_next_answer_is_the_earliest_and_the_newest_result_a_records(self):
        first = {"name": "Soon", "state": "running", "next": {"what": "a score", "by": "2026-12-19T15:00:00Z"}}
        self.lines(GAME, first, {"name": "No date", "state": "running", "next": {"what": "something"}})
        self.ended("m-old", -300, line="P241", result="0.790 on the holdout", measured=True)
        self.put("m-new", line="Soon", state="running", result="epoch 3: 0.812", measured=True,
                 first_measured_at=z(-45), first_result_at=z(-200))
        self.put("not-measured", line="Soon", state="running", result="the build passed", first_result_at=z(-1))
        lines = self.screen()
        self.assertEqual(lines[1:3], ["Next answer: Soon: a score, due 3:00 pm",
                                      "Newest result: 11:15 am m-new: epoch 3: 0.812"])
        # no track with a date: said in the line's place
        self.lines({"name": "No date", "state": "running"})
        self.assertEqual(self.screen()[1], "Next answer: no track says when its next result is due")

    def test_a_late_target(self):
        late = {"name": "Late", "state": "running", "next": {"what": "a score", "by": "2026-12-18"}}
        today = {"name": "Today", "state": "running", "next": {"what": "a score", "by": "2026-12-19"}}
        timed = {"name": "Timed", "state": "running", "next": {"what": "a score", "by": "2026-12-19T11:00:00Z"}}
        self.lines(late, today, timed, GAME)
        rows = self.glance()
        # a date holds through its day; a time is late from that minute on
        self.assertEqual([rows[k][-1] for k in ("Late", "Today", "Timed", "P241 Game test")],
                         ["Dec 18 LATE", "Dec 19", "11:00 am LATE", "Dec 21"])
        self.assertEqual(self.screen()[1], "Next answer: Late: a score, was due Dec 18 (LATE)")
        self.assertEqual(self.glance(minutes=-61)["Timed"][-1], "11:00 am")
        self.assertEqual(self.glance(minutes=12 * 60 - 1)["Today"][-1], "Dec 19")
        self.assertEqual(self.glance(minutes=12 * 60)["Today"][-1], "Dec 19 LATE")
        doc = self.doc()
        self.assertEqual([(t["name"], t["late"]) for t in doc["tracks"]],
                         [("Late", True), ("Today", False), ("Timed", True), ("Game test", False)])
        self.assertEqual(doc["next_answer"], {"track": "Late", "what": "a score", "by": "2026-12-18",
                                              "due": "2026-12-19T00:00:00Z", "late": True, "depends": ""})

    def test_a_target_that_was_met_is_not_late(self):
        # the rule of the hourly pass: a measurement at or after the day it was due
        met = {"name": "Met", "state": "running", "next": {"what": "a score", "by": "2026-12-17"},
               "last": {"at": "2026-12-17", "result": "0.81"}}
        missed = {"name": "Missed", "state": "running", "next": {"what": "a score", "by": "2026-12-18"},
                  "last": {"at": "2026-12-17", "result": "0.80"}}
        self.lines(met, missed)
        rows = self.glance()
        self.assertEqual((rows["Met"][-1], rows["Missed"][-1]), ("Dec 17", "Dec 18 LATE"))
        # and the next answer is the earliest that is still open
        self.assertEqual(self.screen()[1], "Next answer: Missed: a score, was due Dec 18 (LATE)")

    def test_a_tracks_block(self):
        self.demo()
        lines = self.screen()
        self.assertEqual(block(lines, "P241 Game test"), (
            "P241 Game test  |  🔵 Running", ["Plays the new policy against the base on real games."],
            [["build-v8 (worker-2)", "🔵 Running", "Build v8 (11:50 am)", "-"],
             ["games-200 (worker-3)", "⚪ Waiting", "Play 200 games (11:55 am)", "Waiting on: build-v8 (worker-2)"]]))
        # the result in place of the `what` once there is one, and the next step
        self.assertEqual(block(lines, "Ensemble"), (
            "Ensemble  |  🟣 Testing", [],
            [["ens-blend (worker-4)", "🟣 Testing", "weights found on fold 1 (11:40 am)", "score the blend"]]))
        # a track with no record to show has no block
        self.assertIsNone(block(lines, "Wider net"))
        self.assertEqual([x for x in lines if "  |  " in x][1:], ["P241 Game test  |  🔵 Running",
                                                                  "Ensemble  |  🟣 Testing"])

    def test_the_rows_of_a_block(self):
        self.lines(GAME)
        for rid, state in (("o-ready", "ready"), ("o-wait", "waiting"), ("o-run", "running")):
            self.put(rid, line="P241", state=state, waits_on="a GPU (worker-9)" if state == "waiting" else "")
        self.put("o-fixed", line="P241", state="running", phase="fixed")
        # ended in the last 12 hours and measured, or still an exception of kaggle_runs.py
        self.ended("e-fail", -60, "failed", line="P241", test="none", launch="n/a", result="out of memory",
                   next="halve the batch")
        self.ended("e-meas", -120, line="P241", test="pass", launch="allowed", result="0.81", measured=True)
        self.ended("e-decide", -180, line="P241", test="pass", launch="allowed", needs="owner", next="enter it")
        self.ended("e-held", -240, line="P241", test="none", launch="held", needs="master")
        # not shown: a pass that needs nobody, an exception that was acked, one over 12 hours old, a cancelled one
        self.ended("e-pass", -60, line="P241", test="pass", launch="allowed")
        self.ended("e-acked", -60, "failed", line="P241", seen_at=z(-50))
        self.ended("e-old", -13 * 60, "failed", line="P241")
        self.ended("e-cancel", -60, "cancelled", line="P241", result="cancelled: v8 replaces it")
        self.ended("e-ancient", -8 * 24 * 60, "failed", line="P241")
        rows = block(self.screen(), "P241 Game test")[2]
        # the open ones, the most active first; then the ended ones, newest first
        self.assertEqual([r[0].split()[0] for r in rows],
                         ["o-run", "o-fixed", "o-wait", "o-ready", "e-fail", "e-meas", "e-decide", "e-held"])
        self.assertEqual(rows[2][3], "Waiting on: a GPU (worker-9)")
        self.assertEqual(rows[4][2:], ["out of memory (11:00 am)", "halve the batch"])
        self.assertEqual(rows[6][3], "enter it; needs: owner")
        self.assertEqual(rows[7][3], "needs: master")
        # --details: every record of the last 7 days; those that ended in one minute stand by their ID
        rows = block(self.screen("--details"), "P241 Game test")[2]
        self.assertEqual([r[0].split()[0] for r in rows],
                         ["o-run", "o-fixed", "o-wait", "o-ready", "e-acked", "e-cancel", "e-fail", "e-pass", "e-meas",
                          "e-decide", "e-held", "e-old"])

    def test_the_about_text_shows_two_lines_at_most(self):
        long = " ".join(f"word{i}" for i in range(60))
        self.lines({**GAME, "about": long}, {"name": "Short", "state": "running", "about": "One sentence."},
                   {"name": "None", "state": "running"})
        for name in ("P241", "short", "none"):
            self.put(f"r-{name.lower()}", line=name, state="running")
        lines = self.screen(width=80)
        about = block(lines, "P241 Game test")[1]
        self.assertEqual(len(about), 2)
        self.assertTrue(about[0].startswith("word0 word1 ") and about[1].endswith("..."), about)
        self.assertEqual(block(lines, "Short")[1], ["One sentence."])
        self.assertEqual(block(lines, "None")[1], [])
        # the two lines are not a part left out for the height: no last line about it
        self.assertFalse(lines[-1].endswith("--details"))

    def test_the_verified_results(self):
        self.lines(GAME)
        for i in range(1, 11):
            self.ended(f"m-{i:02d}", -i * 100, line="P241", result=f"0.8{i:02d} on the holdout", measured=True,
                       first_measured_at=z(-i * 100 - 5))
        # a record from before first_measured_at has the time of its end; one that is not measured is no result
        self.ended("m-early", -150, line="P241", result="0.777 on the holdout", measured=True)
        self.ended("build", -10, line="P241", result="the build passed", test="pass", launch="allowed")
        rows = table(self.screen(), "VERIFIED RESULTS")
        self.assertEqual([r[0] for r in rows], ["10:15 am m-01", "9:30 am m-early", "8:35 am m-02", "6:55 am m-03",
                                                "5:15 am m-04", "3:35 am m-05", "1:55 am m-06", "12:15 am m-07"])
        self.assertEqual(rows[0][1], "0.801 on the holdout")
        self.assertEqual(self.screen()[2], "Newest result: 10:15 am m-01: 0.801 on the holdout")
        rows = table(self.screen("--details"), "VERIFIED RESULTS")
        self.assertEqual(len(rows), 11)
        self.assertEqual(rows[-1][0], "Dec 18 7:15 pm m-10")
        # --details has 30 at most
        for i in range(11, 41):
            self.ended(f"m-{i:02d}", -i * 100, line="P241", result="0.8", measured=True, first_measured_at=z(-i * 100))
        self.assertEqual(len(table(self.screen(), "VERIFIED RESULTS")), 8)
        self.assertEqual(len(table(self.screen("--details"), "VERIFIED RESULTS")), 30)
        # none: said in one line
        shutil.rmtree(self.folder)
        self.assertIn("VERIFIED RESULTS: none yet", self.screen())

    def test_records_of_no_track_are_other_work(self):
        self.lines(GAME, OLD)
        self.put("p1", line="P241", state="running")
        self.ended("x-fail", -20, "failed", line="no such line", result="it broke")
        self.ended("x-done", -30, line="P199", result="0.8", measured=True)
        # shown only while it has an open record
        self.assertEqual(list(self.glance()), ["P241 Game test"])
        self.put("x-open", line="", owner="dispatcher", state="running", what="Read the board")
        rows = self.glance()
        self.assertEqual(list(rows), ["P241 Game test", "Other work"])
        # verified so far, for a track with no line: its newest measured record
        self.assertEqual(rows["Other work"], ["x-open (dispatcher)", "🔵 Running", "11:30 am: 0.8", "-", "-"])
        self.assertEqual([r[0] for r in block(self.screen(), "Other work")[2]],
                         ["x-open (dispatcher)", "x-fail (worker-1)", "x-done (worker-1)"])
        # --details shows it for its records of the last 7 days too
        (self.folder / "x-open.json").unlink()
        self.assertEqual(list(self.glance("--details")), ["P241 Game test", "Other work"])
        self.assertEqual(self.glance("--details")["Other work"][:2], ["-", "🔴 Failed"])


class StatusTests(Dash):
    RECORDS = (("run", {"state": "running"}, "🔵 Running"),
               ("phase-running", {"state": "running", "phase": "running"}, "🔵 Running"),
               ("phase-other", {"state": "running", "phase": "tuning"}, "🔵 Running"),
               ("building", {"state": "running", "phase": "building"}, "🔵 Building"),
               ("testing", {"state": "running", "phase": " Testing "}, "🟣 Testing"),
               ("review", {"state": "running", "phase": "review"}, "🟣 Review"),
               ("fixing", {"state": "running", "phase": "fixing"}, "🟠 Fixing"),
               ("fixed", {"state": "running", "phase": "fixed"}, "🟡 Fixed"),
               ("waiting", {"state": "waiting", "phase": "building", "waits_on": "a GPU"}, "⚪ Waiting"),
               ("ready", {"state": "ready"}, "🟢 Ready"),
               ("pass", {"state": "done", "test": "pass", "launch": "allowed"}, "🟢 Passed"),
               ("no-check", {"state": "done", "test": "none", "launch": "n/a"}, "🟢 Passed"),
               ("bare", {"state": "done"}, "🟢 Passed"),
               ("held", {"state": "done", "test": "pass", "launch": "held"}, "🟣 Decision"),
               ("needs-master", {"state": "done", "test": "pass", "launch": "allowed", "needs": "master"},
                "🟣 Decision"),
               ("needs-owner", {"state": "done", "test": "none", "launch": "n/a", "needs": "owner"}, "🟣 Decision"),
               ("check-failed", {"state": "done", "test": "fail", "launch": "held", "needs": "master"},
                "🔴 Check failed"),
               ("failed", {"state": "failed", "test": "none", "launch": "held", "needs": "owner"}, "🔴 Failed"),
               ("cancelled", {"state": "cancelled"}, "⛔ Stopped"))

    def test_the_status_words_of_a_record(self):
        self.lines(GAME)
        for rid, fields, _status in self.RECORDS:
            self.put(rid, line="P241", ended_at=z(-30) if fields["state"] not in M.OPEN else None, **fields)
        rows = block(self.screen("--details"), "P241 Game test")[2]
        self.assertEqual({r[0].split()[0]: r[1] for r in rows}, {rid: status for rid, _f, status in self.RECORDS})
        records = self.doc("--details")["tracks"][0]["records"]
        self.assertEqual({r["id"]: f"{r['mark']} {r['status']}" for r in records},
                         {rid: status for rid, _f, status in self.RECORDS})
        # one mark, then one word; every mark is one the tool counts as two cells
        for _rid, _fields, status in self.RECORDS:
            self.assertIn(status[0], M.MARKS)
            self.assertEqual(status[1], " ")

    def test_the_status_of_a_track(self):
        def line(name, state="running", **more):
            return {"name": name, "state": state, **more}

        self.lines(line("Blocked", "blocked"), line("Mixed"), line("Phases"), line("Waits"), line("Ready"),
                   line("Idle wait", "waiting", waits_on="the owner's go"), line("Idle wait unsaid", "waiting"),
                   line("Idle run"), "Plain", {"name": "Stateless"}, line("Odd state", "paused"))
        self.put("b1", line="Blocked", state="running")
        for rid, fields in (("m1", {"state": "ready"}), ("m2", {"state": "waiting", "waits_on": "x"}),
                            ("m3", {"state": "running", "phase": "testing"})):
            self.put(rid, line="Mixed", **fields)
        # of the running ones the first in the order of the status words
        self.put("p1", line="Phases", state="running", phase="fixing")
        self.put("p2", line="Phases", state="running", phase="review")
        self.put("w1", line="Waits", state="ready")
        self.put("w2", line="Waits", state="waiting", waits_on="the GPU of m3 (worker-1)")
        self.put("r1", line="Ready", state="ready")
        self.ended("r0", -30, "failed", line="Ready")
        rows = self.glance()
        self.assertEqual({k: v[1] for k, v in rows.items()}, {
            "Blocked": "🔴 Blocked", "Mixed": "🟣 Testing", "Phases": "🟣 Review", "Waits": "⚪ Waiting",
            "Ready": "🟢 Ready", "Idle wait": "⚪ Waiting", "Idle wait unsaid": "⚪ Waiting", "Idle run": "🔵 Running",
            "Plain": "🔵 Running", "Stateless": "🔵 Running", "Odd state": "🔵 Running"})
        # what it waits on: the line's, else that of the record that gives the status
        self.assertEqual([rows[k][3] for k in ("Blocked", "Waits", "Idle wait", "Idle wait unsaid")],
                         ["Waiting on: not said", "Waiting on: the GPU of m3 (worker-1)", "Waiting on: the owner's go",
                          "Waiting on: not said"])
        self.assertEqual(block(self.screen(), "Phases")[0], "Phases  |  🟣 Review")


class SizeTests(Dash):
    def rich(self):
        """Tracks and records with long texts, wide characters and every mark."""
        about = "What the track is and why, in a text that is longer than one line of a narrow screen. " * 3
        self.lines({**GAME, "about": about}, WIDE, {"id": "P262", "name": "Feature store 特徴量ストア", "state": "waiting",
                                                   "waits_on": "the owner's go on the data licence",
                                                   "next": {"what": "first score with the new features",
                                                            "by": "2026-12-18T09:00:00Z"}},
                   "Ensemble", OLD, TREE)
        for rid, fields, _status in StatusTests.RECORDS:
            self.put(rid, line=("P241", "Wider net", "p262", "ensemble", "")[len(rid) % 5],
                     what=f"What {rid} does, said in a sentence that is long enough to wrap in a column",
                     result="0.812 on the holdout, base 0.800 ✅ 検証済み é" if "a" in rid else "",
                     next="the next approved step of this run", owner="a-worker-with-a-long-name",
                     run="demo:master:train:2026-12-19T12:04", model="provider/some-model", effort="high",
                     measured=fields["state"] == "done", ended_at=z(-30) if fields["state"] not in M.OPEN else None,
                     **fields)

    def check(self, lines, width):
        for x in lines:
            self.assertLessEqual(cells(x), width, x)
        # columns stay straight: in a table every line has its borders in the same cells
        marks = 0
        for i, x in enumerate(lines):
            if x.startswith("┌"):
                want = [cells(x[:k]) for k, c in enumerate(x) if c in BORDERS]
                for y in lines[i + 1:]:
                    if y[0] not in BORDERS:  # the last cut, inside a table
                        self.assertEqual(y, lines[-1])
                        break
                    self.assertEqual([cells(y[:k]) for k, c in enumerate(y) if c in BORDERS], want, y)
                    marks += any(c in MARKS for c in y)
                    if y.startswith("└"):
                        break
        return marks

    def test_no_line_is_wider_than_the_width(self):
        self.rich()
        for width in (60, 61, 72, 80, 100, 120, 150, 200):
            for args in ((), ("--details",)):
                with self.subTest(width=width, args=args):
                    lines = self.screen(*args, width=width, height=10 ** 4)
                    # the tables hold the marks, which take two cells each
                    self.assertGreater(self.check(lines, width), 10)
                    self.assertEqual(max(map(cells, lines)), width)
        # the tool counts as this file does: a mark and a wide character two cells, a combining one none
        for s, n in (("🔵 Running", 10), ("⛔", 2), ("検証", 4), ("é", 1), ("│ ─", 3), ("", 0)):
            self.assertEqual((M.cells(s), cells(s)), (n, n), s)

    def test_cells_wrap_on_words_inside_their_column(self):
        self.assertEqual(M.wrap("one two three four", 9), (("one two", "three", "four"), False))
        # a word wider than the column is broken; a line break is kept; a mark counts as two cells
        self.assertEqual(M.wrap("a abcdefghijkl b", 5)[0], ("a", "abcde", "fghij", "kl b"))
        self.assertEqual(M.wrap("id-1 (w)\nid-2 (w)", 20)[0], ("id-1 (w)", "id-2 (w)"))
        self.assertEqual(M.wrap("🔴 Check failed", 9)[0], ("🔴 Check", "failed"))
        self.assertEqual(M.wrap("検証済みの結果", 6)[0], ("検証済", "みの結", "果"))
        # cut to a number of lines: the last one says so
        self.assertEqual(M.wrap("one two three four five", 9, 2), (("one two", "three..."), True))
        self.assertEqual(M.wrap("one two", 9, 2), (("one two",), False))
        # a time stays whole where its column has the room
        self.lines({"name": "T", "state": "running", "next": {"what": "x", "by": "2026-12-21T16:30:00Z"}})
        self.put("r1", line="T", state="running", owner="w", what="A sentence that takes the room " * 4)
        target = [x.split("│")[-2].strip() for x in self.screen(width=60) if x.startswith("│")]
        self.assertEqual([x for x in target if x][:3], ["Target", "Dec 21", "4:30 pm"])

    def test_the_screen_never_has_more_lines_than_the_height(self):
        self.rich()
        full = self.screen("--width", "100", height=10 ** 4)
        for width in (60, 80, 150):
            for height in range(10, 70):
                with self.subTest(width=width, height=height):
                    lines = self.screen(width=width, height=height)
                    self.assertLessEqual(len(lines), height)
                    self.check(lines, width)
        # no blank line fills the height, and with room for all nothing says that something is left out
        self.assertEqual(self.screen(width=100, height=len(full)), full)
        self.assertEqual(self.screen(width=100, height=len(full) + 50), full)
        self.assertNotIn("--details", full[-1])
        self.assertEqual(full[-1][0], "└")
        self.assertNotIn(["", ""], [full[i:i + 2] for i in range(len(full))])

    def order(self):
        """Three tracks: two with open and ended records and an about text, one with no record; nine results."""
        about = "About {} " + "and more of it " * 40
        self.lines({"id": "A1", "name": "Alpha", "state": "running", "about": about.format("Alpha")},
                   {"id": "B1", "name": "Beta", "state": "running", "about": about.format("Beta")},
                   {"id": "C1", "name": "Gamma", "state": "running"})
        self.put("a-run", line="A1", state="running")
        self.put("a-wait", line="A1", state="waiting", waits_on="a GPU")
        self.put("b-run", line="B1", state="running")
        for rid, hours in (("b-e1", 0.5), ("a-e1", 1), ("a-e2", 2), ("a-e3", 3), ("b-e2", 5), ("o-1", 20), ("o-2", 21),
                           ("o-3", 22), ("o-4", 23)):
            self.ended(rid, -hours * 60, line=rid[0] + "1" if rid[0] in "ab" else "A1", test="pass", launch="allowed",
                       result=f"0.8 by {rid}", measured=True, first_measured_at=z(-hours * 60))
        return ["b-e1", "a-e1", "a-e2", "a-e3", "b-e2", "o-1", "o-2", "o-3"], ["b-e1", "a-e1", "a-e2", "a-e3", "b-e2"]

    def test_parts_are_left_out_in_their_order(self):
        results, ended = self.order()
        full = self.screen(width=150, height=10 ** 4)
        self.assertEqual([r[0].split()[-1] for r in table(full, "VERIFIED RESULTS")], results)
        seen = []
        for height in range(len(full), 9, -1):
            lines = self.screen(width=150, height=height)
            self.assertLessEqual(len(lines), height)
            blocks = {k: block(lines, k) for k in ("A1 Alpha", "B1 Beta")}
            rows = [r[0].split()[0] for b in blocks.values() if b for r in b[2]]
            had = {"results": [r[0].split()[-1] for r in table(lines, "VERIFIED RESULTS")],
                   "ended": [r for r in ended if r in rows],
                   "about": [k for k, b in blocks.items() if b and b[1]],
                   "blocks": [k for k, b in blocks.items() if b],
                   "glance": [r[0] for r in table(lines, "TRACKS AT A GLANCE")]}
            n = {k: len(v) for k, v in had.items()}
            with self.subTest(height=height, had=had):
                # of each part the newest, or the first, stay: the oldest results and ended rows go first, the last
                # block's about lines and the last block before the first one's, the row of the track with no open
                # record before the others
                self.assertEqual(had["results"], results[:n["results"]])
                self.assertEqual(had["ended"], ended[:n["ended"]])
                self.assertEqual(had["about"], ["A1 Alpha", "B1 Beta"][:n["about"]])
                self.assertEqual(had["blocks"], ["A1 Alpha", "B1 Beta"][:n["blocks"]])
                self.assertEqual(had["glance"], ["A1 Alpha", "B1 Beta", "C1 Gamma"][:n["glance"]])
                # and a part goes only when the parts before it are gone: 1 the results down to 3, 2 the ended rows,
                # 3 the about lines, 4 the blocks, 5 the last results, 7 and 8 the rows of the glance table
                if n["ended"] < 5:
                    self.assertLessEqual(n["results"], 3)
                if n["about"] < 2:
                    self.assertEqual(n["ended"], 0)
                if n["blocks"] < 2:
                    self.assertEqual(n["about"], 0)
                if n["results"] < 3:
                    self.assertEqual(n["blocks"], 0)
                if n["glance"] < 3:
                    self.assertEqual(n["results"], 0)
                # the last line counts the rows left out: results, rows of the blocks, rows of the glance table
                gone = (8 - n["results"]) + (8 - len(rows)) + (3 - n["glance"])
                if gone:
                    self.assertEqual(lines[-1], f"{plural(gone)}: --details")
                elif n["about"] < 2:
                    self.assertEqual(lines[-1], "more: --details")
                else:
                    self.assertEqual(lines, full)
                self.assertNotIn(["", ""], [lines[i:i + 2] for i in range(len(lines))])
            seen.append(tuple(n.values()))
        # every step was taken on the way down
        for step in ((8, 5, 2, 2, 3), (4, 5, 2, 2, 3), (3, 5, 2, 2, 3), (3, 2, 2, 2, 3), (3, 0, 2, 2, 3),
                     (3, 0, 1, 2, 3), (3, 0, 0, 2, 3), (3, 0, 0, 1, 3), (3, 0, 0, 0, 3), (1, 0, 0, 0, 3),
                     (0, 0, 0, 0, 3), (0, 0, 0, 0, 2), (0, 0, 0, 0, 1)):
            self.assertIn(step, seen)

    def test_the_glance_table_gives_way_last(self):
        # more text in the glance table than a small screen holds: once the blocks are gone its cells lose lines,
        # then the rows of tracks with no open record go, and last the rows of the open work
        long = "a text that takes several lines in a narrow column of the table " * 3
        self.lines(*({"id": f"T{i}", "name": f"Track {i}", "state": "running", "next": {"what": long}}
                     for i in range(1, 7)))
        for i in (1, 2, 3):
            self.put(f"r{i}", line=f"T{i}", state="running", owner="w")
        full = self.screen(width=80, height=10 ** 4)
        seen = set()
        for height in range(len(full), 9, -1):
            lines = self.screen(width=80, height=height)
            self.assertLessEqual(len(lines), height)
            first = "T1 Track 1  |  🔵 Running"
            glance = lines[:lines.index(first) - 1] if first in lines else lines
            names = [m[1] for m in (re.match(r"│ (T\d) ", x) for x in glance) if m]
            blocks = sum(bool(block(lines, f"T{i} Track {i}")) for i in (1, 2, 3))
            ruled = sum(x.startswith("├") for x in glance) > 1
            short = any(x.startswith("│") and "... │" in x for x in glance)
            with self.subTest(height=height, names=names, blocks=blocks):
                self.assertEqual(names, ["T1", "T2", "T3", "T4", "T5", "T6"][:len(names)])
                if short or not ruled:
                    self.assertEqual(blocks, 0)
                # a row goes only once every row is one line
                if len(names) < 6:
                    self.assertFalse(ruled)
                gone = (3 - blocks) + (6 - len(names))
                self.assertEqual(lines[-1], f"{plural(gone)}: --details" if gone else full[-1])
                self.assertFalse(lines[-1].startswith("cut at"))
            seen.add((len(names), blocks, ruled, short))
        self.assertEqual(self.screen(width=80, height=len(full)), full)
        for step in ((6, 3, True, False), (6, 2, True, False), (6, 0, True, False), (6, 0, True, True),
                     (6, 0, False, True), (5, 0, False, True), (3, 0, False, True), (2, 0, False, True)):
            self.assertIn(step, seen)
        # the last cut: a screen that cannot hold what stands over the tables
        self.lines({"name": "T", "state": "running", "next": {"what": long * 4, "by": "2026-12-21", "depends": long}})
        lines = self.screen(width=60, height=10)
        self.assertEqual((len(lines), lines[-1]), (10, "cut at 10 lines: --details"))

    def test_details_takes_no_account_of_the_height(self):
        self.rich()
        lines = self.screen("--details", width=100, height=10)
        self.assertGreater(len(lines), 60)
        self.assertNotIn("--details", lines[-1])

    def test_the_size_comes_from_the_flags_the_pack_or_the_terminal(self):
        self.rich()

        def size(*args):
            """(the width and the height the screen is drawn in, stderr, how the terminal was asked)."""
            with mock.patch.object(M.shutil, "get_terminal_size", return_value=os.terminal_size((90, 21))) as term, \
                    mock.patch.object(M, "draw", wraps=M.draw) as draw:
                code, out, err = self.go(*args)
            self.assertEqual(code, 0, err)
            width, height = draw.call_args.args[1:3]
            lines = out.splitlines()
            self.assertLessEqual(len(lines), height)
            self.assertLessEqual(max(map(cells, lines)), width)
            return (width, height), err, term.call_args

        # the terminal's size, less a line for the prompt; 120x40 where there is no terminal
        self.assertEqual(size(), ((90, 20), "", mock.call((120, 40))))
        # the pack's setting, the private one first; a flag goes before it, each for itself
        self.defaults(**{"owner.timezone": "UTC", "kaggle.dash_size": "70x12"})
        self.assertEqual(size()[:2], ((70, 12), ""))
        self.private(**{"kaggle.dash_size": " 100 X 14 "})
        self.assertEqual(size()[:2], ((100, 14), ""))
        self.assertEqual(size("--width", "64")[:2], ((64, 14), ""))
        self.assertEqual(size("--height", "11")[:2], ((100, 11), ""))
        self.assertEqual(size("--width", "64", "--height", "11")[:2], ((64, 11), ""))
        # a wrong value: one line on stderr with the key and the file, and the terminal's size
        for bad in ("big", "150", "150x", "10x5", "59x40", "60x9", 150, ["150x100"], ""):
            with self.subTest(bad=bad):
                self.private(**{"kaggle.dash_size": bad})
                got, err, _call = size()
                self.assertEqual(got, (90, 20))
                self.assertEqual(err.count("\n"), 1)
                self.assertIn("kaggle_dash: kaggle.dash_size in ", err)
                self.assertIn(str(Path(".memory") / "config.json"), err)
                # with one flag it is still asked for the other; with both it is not read
                self.assertEqual(size("--width", "64")[0], (64, 20))
                self.assertEqual(size("--width", "64", "--height", "11")[:2], ((64, 11), ""))
        # the least a screen is drawn in is 60x10
        self.private(**{"kaggle.dash_size": "60x10"})
        self.assertEqual(size()[:2], ((60, 10), ""))
        for args in (("--width", "59"), ("--height", "9"), ("--width", "wide"), ("--height", "0")):
            code, out, err = self.go(*args)
            self.assertEqual((code, out), (2, ""), args)
        # a terminal smaller than that is taken for that
        with mock.patch.object(M.shutil, "get_terminal_size", return_value=os.terminal_size((40, 5))), \
                mock.patch.object(M, "draw", wraps=M.draw) as draw:
            self.private()
            self.defaults(**{"owner.timezone": "UTC"})
            self.assertEqual(self.go()[0], 0)
        self.assertEqual(draw.call_args.args[1:3], (60, 10))


class DetailsTests(Dash):
    def test_details_shows_who_ran_it_and_the_lines_done_or_dropped(self):
        self.lines(GAME, OLD, TREE)
        self.put("build-v8", line="P241", owner="build", state="running", run="demo:master:build:7",
                 model="provider/model-a", effort="high")
        self.put("plain", line="P241", owner="worker-2", state="running")
        self.ended("old", -3 * 24 * 60, "failed", line="P241")
        lines = self.screen("--details")
        rows = block(lines, "P241 Game test")[2]
        self.assertEqual([r[0] for r in rows], ["build-v8 (build) run demo:master:build:7 provider/model-a high",
                                                "plain (worker-2)", "old (worker-1)"])
        self.assertEqual(tables(lines)[-1], ("LINES DONE OR DROPPED", [
            ["Line", "State", "Last result"], ["P199 Old baseline", "done", "Dec 10: 0.800"],
            ["Tree model", "dropped", "none yet"]]))
        # without it: the run alone, no record that ended over 12 hours ago, no line that is closed
        lines = self.screen()
        self.assertEqual([r[0] for r in block(lines, "P241 Game test")[2]], ["build-v8 (build)", "plain (worker-2)"])
        self.assertNotIn("LINES DONE OR DROPPED", lines)


class JsonTests(Dash):
    def test_json_is_one_document_with_what_the_screen_shows(self):
        self.lines(GAME, WIDE, OLD)
        self.put("build-v8", what="Build v8", line="P241", owner="worker-2", state="running", phase="building",
                 run="demo:master:build:7", custom={"kept": True})
        self.ended("games-40", -90, line="Game test", owner="worker-3", test="pass", launch="allowed",
                   result="+0.012 vs the base", measured=True, first_measured_at=z(-95))
        doc = self.doc()
        self.assertEqual(list(doc), ["at", "slug", "changed", "notes", "next_answer", "newest", "tracks", "results"])
        self.assertEqual((doc["at"], doc["slug"], doc["changed"], doc["notes"]), (z(), SLUG, z(-30), []))
        self.assertEqual(doc["next_answer"], {"track": "P241 Game test", "what": "win rate over 200 real games",
                                              "by": "2026-12-21", "due": "2026-12-22T00:00:00Z", "late": False,
                                              "depends": "the build of v8"})
        self.assertEqual(doc["newest"], {"at": z(-95), "run": "games-40", "result": "+0.012 vs the base"})
        self.assertEqual(doc["results"], [{"at": z(-95), "id": "games-40", "line": "Game test",
                                           "result": "+0.012 vs the base"}])
        game, wide = doc["tracks"]
        self.assertEqual({k: v for k, v in game.items() if k != "records"}, {
            "id": "P241", "name": "Game test", "state": "running", "status": "Building", "mark": "🔵",
            "about": GAME["about"], "waits_on": "",
            "next": {"what": "win rate over 200 real games", "by": "2026-12-21", "depends": "the build of v8"},
            "last": {"at": "2026-12-18", "what": "40 games", "result": "+0.012 vs the base, 40 games"},
            "verified": {"at": "2026-12-18", "result": "+0.012 vs the base, 40 games"},
            "step": "win rate over 200 real games", "late": False})
        # a record as it is in its file, with its status
        self.assertEqual([(r["id"], r["status"], r["mark"]) for r in game["records"]],
                         [("build-v8", "Building", "🔵"), ("games-40", "Passed", "🟢")])
        self.assertEqual((game["records"][0]["custom"], game["records"][0]["run"]),
                         ({"kept": True}, "demo:master:build:7"))
        self.assertEqual((wide["status"], wide["mark"], wide["step"], wide["records"], wide["verified"]),
                         ("Blocked", "🔴", "Waiting on: the GPU that eval-v6 holds (worker-1)", [], None))
        # --details: the closed lines too; the size plays no part
        doc = self.doc("--details", "--width", "60", "--height", "10")
        self.assertEqual(doc["closed"], [{"id": "P199", "name": "Old baseline", "state": "done",
                                          "last": {"at": "2026-12-10", "what": "", "result": "0.800"}}])
        # it prints once: not with --watch
        code, out, err = self.go("--json", "--watch")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("--watch", err)


class ZoneTests(Dash):
    def test_times_are_in_the_owners_zone(self):
        self.lines({**GAME, "next": {"what": "a score", "by": "2026-12-20T02:30:00Z"}}, mtime=-600)
        self.ended("m1", -26 * 60, line="P241", result="0.81", measured=True)
        self.put("r1", line="P241", state="running", updated_at=z(-5))
        # the pack's defaults, then its private settings
        for zone, private, head, due, result in (
                ("Asia/Tokyo", None, "Checked 9:00 pm  |  Changed 8:55 pm", "Dec 20 11:30 am", "Dec 18 7:00 pm m1"),
                ("Asia/Tokyo", "America/Los_Angeles", "Checked 4:00 am  |  Changed 3:55 am", "6:30 pm",
                 "Dec 18 2:00 am m1"),
                ("UTC", None, "Checked 12:00 pm  |  Changed 11:55 am", "Dec 20 2:30 am", "Dec 18 10:00 am m1")):
            with self.subTest(zone=zone, private=private):
                self.defaults(**{"owner.timezone": zone})
                self.private(**({"owner.timezone": private} if private else {}))
                lines = self.screen()
                self.assertEqual(lines[0], HEAD + head)
                self.assertEqual(table(lines, "TRACKS AT A GLANCE")[0][-1], due)
                self.assertEqual(table(lines, "VERIFIED RESULTS")[0][0], result)

    def test_a_date_is_a_day_of_the_owners_zone(self):
        # Dec 19 ends in Tokyo at 15:00 UTC
        self.defaults(**{"owner.timezone": "Asia/Tokyo"})
        self.lines({"name": "T", "state": "running", "next": {"what": "a score", "by": "2026-12-19"},
                    "last": {"at": "2026-12-18", "result": "0.8"}})
        self.assertEqual(self.glance(minutes=179)["T"][2:], ["Dec 18: 0.8", "a score", "Dec 19"])
        self.assertEqual(self.glance(minutes=180)["T"][-1], "Dec 19 LATE")
        self.assertEqual(self.doc(minutes=180)["next_answer"]["due"], "2026-12-19T15:00:00Z")

    def test_without_the_setting_it_is_this_machines_zone(self):
        self.defaults()
        self.put("r1", state="running", updated_at=z(-5))

        def here(t):
            t = t.astimezone()
            return f"{t.hour % 12 or 12}:{t.minute:02d} {'am' if t.hour < 12 else 'pm'}"

        head = HEAD + f"Checked {here(at())}  |  Changed {here(at(-5))}"
        self.assertEqual(self.screen()[0], head)
        # a name that is no zone: said once on stderr with its file, and this machine's zone
        for bad in ("Mars/Olympus", "not a zone", 8):
            self.private(**{"owner.timezone": bad})
            code, out, err = self.go("--width", "200")
            self.assertEqual((code, out.splitlines()[0]), (0, head))
            self.assertEqual(err.count("\n"), 1)
            self.assertIn("kaggle_dash: owner.timezone in ", err)
            self.assertIn("config.json", err)


class EdgeTests(Dash):
    def records(self):
        # one line, spelled in two ways: the track has the name of its first record
        self.ended("w-done", -60, line="Wide net", result="0.81 on the holdout", measured=True)
        self.put("w-open", line=" wide  NET", state="running", owner="worker-2")
        self.ended("old-fail", -3 * 24 * 60, "failed", line="Old line", result="it broke")
        self.put("loose", line="", state="waiting", waits_on="the owner", owner="master")

    def test_no_status_json_the_tracks_come_from_the_records(self):
        self.records()
        lines = self.screen()
        self.assertEqual(lines[:4], [HEAD + "Checked 12:00 pm  |  Changed 11:30 am",
                                     "no research lines in reports/status.json",
                                     "Next answer: no track says when its next result is due",
                                     "Newest result: 11:00 am w-done: 0.81 on the holdout"])
        # a track per `line` value that has a row to show, then the records without one
        self.assertEqual(table(lines, "TRACKS AT A GLANCE"), [
            ["Wide net", "w-open (worker-2)", "🔵 Running", "11:00 am: 0.81 on the holdout", "-", "-"],
            ["Other work", "loose (master)", "⚪ Waiting", "none yet", "Waiting on: the owner", "-"]])
        self.assertEqual([r[0] for r in block(lines, "Wide net")[2]], ["w-open (worker-2)", "w-done (worker-1)"])
        # --details: also the line whose records ended in the last 7 days, with the status of its newest record
        rows = self.glance("--details")
        self.assertEqual(list(rows), ["Old line", "Wide net", "Other work"])
        self.assertEqual(rows["Old line"][:2], ["-", "🔴 Failed"])
        doc = self.doc()
        self.assertEqual(doc["notes"], ["no research lines in reports/status.json"])
        self.assertEqual([(t["name"], t["state"], t["status"]) for t in doc["tracks"]],
                         [("Wide net", "", "Running"), ("Other work", "", "Waiting")])

    def test_a_status_json_without_research_lines(self):
        self.records()
        want = self.screen()[1:]
        for doc in ({}, {"research": {"deadline": "2027-01-15"}}, {"research": {"lines": []}},
                    {"research": {"lines": "none"}}, {"research": {"lines": [None, 7, ""]}}, {"research": "x"}, [1]):
            with self.subTest(doc=doc):
                self.status.parent.mkdir(exist_ok=True)
                self.status.write_text(json.dumps(doc))
                os.utime(self.status, (at(-600).timestamp(),) * 2)
                self.assertEqual(self.screen()[1:], want)

    def test_no_records_and_no_lines(self):
        want = [HEAD + "Checked 12:00 pm  |  Changed -", "nothing is recorded yet"]
        self.assertEqual(self.screen(), want)
        self.assertEqual(self.screen("--details", width=60, height=10), want)
        # an empty folder and a status JSON without lines are the same; the status JSON's time is the change
        self.folder.mkdir(parents=True)
        self.status.parent.mkdir()
        self.status.write_text(json.dumps({"competition": SLUG}))
        os.utime(self.status, (at(-90).timestamp(),) * 2)
        self.assertEqual(self.screen(), [HEAD + "Checked 12:00 pm  |  Changed 10:30 am", "nothing is recorded yet"])
        doc = self.doc()
        self.assertEqual((doc["tracks"], doc["results"], doc["next_answer"], doc["newest"], doc["notes"]),
                         ([], [], None, None, []))
        # lines and no records: the tracks, no results, no block
        self.lines(GAME, OLD)
        lines = self.screen()
        self.assertEqual(list(self.glance()), ["P241 Game test"])
        self.assertIn("VERIFIED RESULTS: none yet", lines)
        self.assertEqual(lines[-1], "VERIFIED RESULTS: none yet")
        # only lines that are done or dropped: no track
        self.lines(OLD, TREE)
        self.assertEqual(self.screen()[1:], ["Next answer: no track says when its next result is due",
                                             "Newest result: Dec 10 P199 Old baseline: 0.800", "",
                                             "TRACKS AT A GLANCE: no track runs, waits or is blocked", "",
                                             "VERIFIED RESULTS: none yet"])

    def test_a_broken_status_json(self):
        self.records()
        self.status.parent.mkdir()
        for raw in (b"{not json", b"", b"\xff\xfe\x00"):
            with self.subTest(raw=raw):
                self.status.write_bytes(raw)
                lines = self.screen()
                self.assertEqual(lines[1], "reports/status.json is not JSON")
                # the records are still shown
                self.assertEqual(list(self.glance()), ["Wide net", "Other work"])
                self.assertEqual(len(table(lines, "VERIFIED RESULTS")), 1)
        # and with no record: the header, that line, and that nothing is recorded
        shutil.rmtree(self.folder)
        self.assertEqual(self.screen()[1:], ["reports/status.json is not JSON", "nothing is recorded yet"])

    def test_a_file_that_is_no_record_is_left_out(self):
        self.records()
        want = self.screen()
        (self.folder / "broken.json").write_text("{not json")
        (self.folder / "list.json").write_text("[1]")
        (self.folder / "no-state.json").write_text(json.dumps({"what": "x", "line": "Wide net"}))
        (self.folder / "notes.txt").write_text("not a record")
        self.assertEqual(self.screen(), want)

    def test_bad_usage_is_exit_2(self):
        self.records()
        for args in (["--width", "10"], ["--watch", "0"], ["--watch", "soon"], ["--nope"], ["--root", "/no/such"]):
            with self.subTest(args=args):
                code, out, err = self.go(*args)
                self.assertEqual((code, out), (2, ""))
                self.assertTrue(err)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as stop:
            M.main(["bad/slug", "--root", str(self.root)])
        self.assertEqual((stop.exception.code, out.getvalue()), (2, ""))
        self.assertIn("not a competition slug", err.getvalue())

    def test_a_records_folder_that_cannot_be_read_is_exit_3(self):
        self.lines(GAME)
        self.folder.parent.mkdir(parents=True)
        self.folder.write_text("a file where the folder should be")
        for args in ((), ("--json",), ("--details",), ("--watch",)):
            code, out, err = self.go(*args)
            self.assertEqual((code, out), (3, ""), args)
            self.assertIn("kaggle_dash: cannot read the run records in ", err)
            self.assertEqual(err.count("\n"), 1)


class Clock:
    """The tool's `time` in a test of --watch: each sleep takes the next step, and after the last one it is Ctrl-C."""

    def __init__(self, *steps):
        self.now, self.steps, self.slept = T0, list(steps), []

    def time(self):
        return self.now.timestamp()

    def sleep(self, seconds):
        self.slept.append(seconds)
        if not self.steps:
            raise KeyboardInterrupt
        self.steps.pop(0)()

    def pass_time(self, seconds):
        self.now += timedelta(seconds=seconds)


class Tty(io.StringIO):
    def isatty(self):
        return True


class WatchTests(Dash):
    def watch(self, *steps, args=("--watch",), out=None):
        clock = Clock(*steps)
        with mock.patch.object(M, "time", clock):
            code, out, err = self.go("--width", "100", "--height", "40", *args, now=lambda: clock.now, out=out)
        self.assertEqual((code, err), (0, ""))
        return out, clock

    def touch(self, path, minutes):
        os.utime(path, (at(minutes).timestamp(),) * 2)

    def test_it_draws_again_only_when_the_screen_changed(self):
        self.lines({**GAME, "next": {"what": "a score", "by": "2026-12-19T12:03:00Z"}})
        self.put("r1", line="P241", state="running", what="Train v7")
        record = self.folder / "r1.json"
        clock = Clock()
        steps = (
            lambda: None,                                                    # nothing changed: no look, no draw
            lambda: self.put("r1", line="P241", state="running", what="Train v7", result="epoch 1: 0.80"),
            lambda: self.touch(record, 5),                                   # a new time on the same text: no draw
            lambda: clock.pass_time(61),                                     # only the Checked time would differ
            lambda: clock.pass_time(120),                                    # the due time passed: LATE
            lambda: self.put("r2", line="P241", state="ready"),              # a new file in the folder
            lambda: self.lines(GAME, mtime=-1),                              # the status JSON
        )
        clock.steps = list(steps)
        with mock.patch.object(M, "time", clock):
            code, out, err = self.go("--width", "100", "--height", "40", "--watch", now=lambda: clock.now)
        self.assertEqual((code, err), (0, ""))
        screens = [HEAD + x for x in out.split(HEAD)[1:]]
        self.assertEqual(len(screens), 5)
        self.assertIn("Train v7 (11:30 am)", screens[0])
        self.assertIn("epoch 1: 0.80 (11:30 am)", screens[1])
        self.assertEqual([("LATE" in x, "r2 (worker-1)" in x, "Dec 21" in x) for x in screens],
                         [(False, False, False), (False, False, False), (True, False, False), (True, True, False),
                          (False, True, True)])
        # Checked is when the screen was drawn
        self.assertEqual([x.split("  |  ")[1] for x in screens], ["Checked 12:00 pm"] * 2 + ["Checked 12:03 pm"] * 3)
        # it looks every 2 seconds; not a terminal: no code to clear the screen, a screen ends with its line feed
        self.assertEqual(clock.slept, [2.0] * 8)
        self.assertNotIn("\x1b", out)
        self.assertTrue(out.endswith("\n"))

    def test_on_a_terminal_it_clears_the_screen(self):
        self.lines(GAME)
        self.put("r1", line="P241", state="running")
        out, clock = self.watch(lambda: self.put("r2", line="P241", state="running"), args=("--watch", "0.5"),
                                out=Tty())
        self.assertEqual(out.count("\x1b[2J\x1b[H"), 2)
        self.assertTrue(out.startswith("\x1b[2J\x1b[H" + HEAD))
        # the last line stays the last line of the terminal
        self.assertFalse(out.endswith("\n"))
        self.assertEqual(clock.slept, [0.5, 0.5])

    def test_it_follows_the_terminals_size(self):
        self.lines(GAME)
        for i in range(6):
            self.put(f"r{i}", line="P241", state="running", what="A sentence that is long enough to fill a line " * 2)
        sizes = [os.terminal_size((120, 41)), os.terminal_size((70, 16))]
        clock = Clock(lambda: sizes.pop(0))
        with mock.patch.object(M, "time", clock), \
                mock.patch.object(M.shutil, "get_terminal_size", side_effect=lambda *_fallback: sizes[0]):
            code, out, err = self.go("--watch", now=lambda: clock.now)
        self.assertEqual((code, err), (0, ""))
        first, second = ((HEAD + x).splitlines() for x in out.split(HEAD)[1:])
        self.assertEqual((max(map(cells, first)), max(map(cells, second))), (120, 70))
        self.assertLessEqual(len(first), 40)
        self.assertLessEqual(len(second), 15)

    def test_details_and_watch_go_together(self):
        self.lines(GAME, OLD)
        self.put("r1", line="P241", state="running")
        out, _clock = self.watch(args=("--watch", "--details"))
        self.assertIn("LINES DONE OR DROPPED", out)


class CommandTests(Project):
    """The tool as a command, from a copied install in a project."""

    def setUp(self):
        super().setUp()
        # without the test's own switch: the tool itself keeps Python from writing its cache
        self.env.pop("PYTHONDONTWRITEBYTECODE")
        (self.root / "aipack" / "defaults.json").write_text(json.dumps({"owner.timezone": "UTC"}))
        (self.root / "reports").mkdir()
        (self.root / "reports" / "status.json").write_text(json.dumps({"research": {"lines": [GAME, WIDE, OLD]}}))
        self.store("runs").mkdir(parents=True)
        for rid, fields in (("r1", {"state": "running", "line": "P241"}), ("r2", {"state": "ready", "line": "x"}),
                            ("r3", {"state": "failed", "line": "P241", "ended_at": real(-5)}),
                            ("r4", {"state": "done", "measured": True, "result": "0.81", "ended_at": real(-9)})):
            self.store("runs", f"{rid}.json").write_text(json.dumps(
                {"id": rid, "what": "A run.", "owner": "w", "updated_at": real(-5), **fields}))
        (self.store("runs") / "broken.json").write_text("{not json")

    def run_tool(self, *args, cwd=None, tool=None):
        p = subprocess.run([sys.executable, str(tool or self.tools / "kaggle_dash.py"), *args], cwd=cwd or self.root,
                           capture_output=True, text=True, env=self.env, timeout=60)
        return p.returncode, p.stdout, p.stderr

    def files(self):
        """Every file and folder under the test's folder, with its size, its time and its content."""
        out = {}
        for p in sorted(self.tmp.rglob("*")):
            st = p.lstat()
            out[str(p.relative_to(self.tmp))] = "folder" if not p.is_file() else \
                (st.st_size, st.st_mtime_ns, hashlib.sha256(p.read_bytes()).hexdigest())
        return out

    def test_it_writes_nothing(self):
        before = self.files()
        for args in ((), ("--details",), ("--json",), ("--width", "60", "--height", "10"), ("--json", "--details")):
            code, out, err = self.run_tool(SLUG, *args)
            self.assertEqual((code, err), (0, ""), args)
            self.assertIn(SLUG, out.lower())
        p = subprocess.Popen([sys.executable, str(self.tools / "kaggle_dash.py"), SLUG, "--watch", "0.05"],
                             cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline().split("  |  ")[0], f"{SLUG.upper()} PROGRESS")
        p.send_signal(signal.SIGINT)
        _out, err = p.communicate(timeout=60)
        # Ctrl-C ends the watch with exit 0
        self.assertEqual((p.returncode, err), (0, ""))
        self.assertEqual(self.files(), before)
        # no cache of the tool beside it, no lock in the records' folder, no call of the gateway
        self.assertFalse([k for k in before if "__pycache__" in k or k.endswith(".lock")])
        self.assertEqual(self.calls(), [])

    def test_it_finds_its_project(self):
        code, out, err = self.run_tool(SLUG)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("P241 Game test", out)
        # from a folder inside the project, and from anywhere with --root
        (self.root / "src" / "deep").mkdir(parents=True)
        self.assertEqual(self.run_tool(SLUG, cwd=self.root / "src" / "deep")[1].splitlines()[1:], out.splitlines()[1:])
        code, there, err = self.run_tool(SLUG, "--root", str(self.root), cwd=self.tmp, tool=TOOL)
        self.assertEqual((code, err, there.splitlines()[1:]), (0, "", out.splitlines()[1:]))
        # the plugin's own copy outside a project or task: exit 2
        code, out, err = self.run_tool(SLUG, cwd=self.tmp, tool=TOOL)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("no project or task folder here", err)
        # a task folder is one
        task = self.tmp / "task"
        task.mkdir()
        (task / "notes.md").write_text("# Notes\n\nStarted with the ad-hoc-task skill.\n")
        code, out, err = self.run_tool(SLUG, cwd=task, tool=TOOL)
        self.assertEqual((code, err, out.splitlines()[1:]), (0, "", ["nothing is recorded yet"]))

    def test_without_the_records_tool_beside_it_is_exit_3(self):
        (self.tools / "kaggle_runs.py").unlink()
        code, out, err = self.run_tool(SLUG)
        self.assertEqual((code, out), (3, ""))
        self.assertIn("kaggle_dash: cannot load kaggle_runs.py beside this tool", err)
        self.assertEqual(err.count("\n"), 1)

    def test_the_other_tools_pass_over_the_new_keys_of_a_line(self):
        # id, about and next.depends are this tool's: the status page and the hourly pass read a line as before
        plain = {k: v for k, v in GAME.items() if k not in ("id", "about")}
        plain["next"] = {k: v for k, v in GAME["next"].items() if k != "depends"}
        hourly, status = self.module("kaggle_hourly"), self.module("kaggle_status")
        presubmit = self.module("kaggle_presubmit")
        with_keys, without = ({"research": {"lines": [line, WIDE, "Ensemble"]}} for line in (GAME, plain))
        self.assertEqual(hourly.lines_check(presubmit, with_keys, T0), hourly.lines_check(presubmit, without, T0))
        self.assertIn("newest result: Game test 2026-12-18", hourly.lines_check(presubmit, with_keys, T0)[0])
        status.check_shape(with_keys)
        self.assertEqual(status.research_lines(with_keys)[0], GAME)
        status.TZ = timezone.utc
        self.assertEqual(status.lines_part(with_keys, T0, {}), status.lines_part(without, T0, {}))
        self.assertIn("Game test", status.lines_part(with_keys, T0, {}))


def real(minutes=0.0):
    """A time by the real clock, for the tests that run the tool as a command."""
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


if __name__ == "__main__":
    unittest.main()
