"""Offline tests for shared/tools/kaggle_submit.py (stdlib unittest; a stand-in gateway, no network).

    python3 -m unittest discover -s plugins/kaggle/tests

Every submit goes to the stand-in gateway (kaggle_standin), which logs it: nothing reaches Kaggle.
"""

import fcntl
import json
import subprocess
import sys
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaggle_standin import SLUG, Project  # noqa: E402

KERNEL = "alice/demo-kernel"
SUCCESS = "100%|##########| 1.00k/1.00k\n4 submissions remaining today.\nSuccessfully submitted to Demo Competition"
# what the gateway prints when Kaggle refuses a submit: its own line (kaggle.py SUBMIT_HOOK), then the CLI's
REFUSED = ("kaggle gateway: Kaggle refused the submit (400 FAILED_PRECONDITION): Submission not allowed: Your team "
           "already has 1 pending submissions\n")
CLI_400 = ("400 Client Error: Bad Request for url: https://api.kaggle.com/v1/competitions.CompetitionApiService/"
           "CreateCodeSubmission\n")


class Submit(Project):
    def setUp(self):
        super().setUp()
        self.answer(f"kernels status {KERNEL}", f'{KERNEL} has status "KernelWorkerStatus.COMPLETE"\n')
        self.answer(f"competitions submit {SLUG}", SUCCESS)

    def reviewed(self):
        """A recent pre-submit check, read and recorded."""
        self.assertEqual(self.tool("kaggle_presubmit.py", SLUG, "--gateway", str(self.gateway))[0], 10)
        self.assertEqual(self.tool("kaggle_presubmit.py", SLUG, "--ack")[0], 0)

    def record(self, name="s1", **fields):
        rec = {"competition": SLUG, "file": "submission.csv", "message": "S1: the base", "kernel": KERNEL, "version": 3,
               "kind": "reproduction", "question": "Does the base score what its public notebook scored?",
               "decides": "level: build on it; lower: find what differs before anything else",
               "notes": "kept as it is", **fields}
        path = self.root / "submissions" / name / "record.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({k: v for k, v in rec.items() if v is not None}))
        return path

    def submit(self, path, *args):
        return self.tool("kaggle_submit.py", str(path.relative_to(self.root)), "--gateway", str(self.gateway), *args)

    def submits(self):
        return [c for c in self.calls() if c["args"][:2] == ["competitions", "submit"]]


class RefusalTests(Submit):
    def test_an_incomplete_record_is_refused_without_a_kaggle_call(self):
        self.reviewed()
        cases = {"message": dict(message=None), "file": dict(file=" "), "one line": dict(message="a\nb"),
                 "version": dict(version=None), "kernel ref": dict(kernel="no-slash"),
                 "version without kernel": dict(kernel=None, file="missing.csv")}
        for case, fields in cases.items():
            code, out, _ = self.submit(self.record(**fields), "--go", "--review", "keep")
            self.assertEqual(code, 3, case)
            self.assertIn("REFUSED:", out, case)
        self.assertFalse([c for c in self.calls() if c["args"][0] in ("kernels", "competitions")
                          and c["args"][1] in ("status", "submit")])
        path = self.record()
        path.write_text("{not json")
        code, _, err = self.submit(path)
        self.assertEqual(code, 1)
        self.assertIn("cannot read the record", err)

    def test_the_pre_submit_check_must_be_fresh_and_acked(self):
        path = self.record()
        code, out, _ = self.submit(path)
        self.assertEqual(code, 3)
        self.assertIn("no pre-submit check yet: run kaggle_presubmit.py", out)
        self.tool("kaggle_presubmit.py", SLUG, "--gateway", str(self.gateway))
        code, out, _ = self.submit(path)
        self.assertEqual(code, 3)
        self.assertIn("no review recorded yet", out)
        self.tool("kaggle_presubmit.py", SLUG, "--ack")
        # something new after the ack: the next check finds it, and the submit waits for its review
        self.notebooks([("alice/base", 0.80), ("bo/new", 0.9)])
        self.tool("kaggle_presubmit.py", SLUG, "--gateway", str(self.gateway))
        code, out, _ = self.submit(path)
        self.assertEqual(code, 3)
        self.assertIn("found something new that no review recorded", out)
        self.tool("kaggle_presubmit.py", SLUG, "--ack")
        self.assertEqual(self.submit(path)[0], 0)
        # too old a check: a submit right before a fresh one only
        mod = self.module("kaggle_submit")
        seen = json.loads(self.store("presubmit", "seen.json").read_text())
        late = mod.load_tool("kaggle_presubmit").parse_time(seen["at"]) + timedelta(minutes=45)
        self.assertEqual(mod.review_problem(None, False), None)
        code, out = self.in_process(mod, [str(path)], now=late)
        self.assertEqual(code, 3)
        self.assertIn("min old (limit 30)", out)
        self.assertEqual(self.in_process(mod, [str(path), "--fresh", "60"], now=late)[0], 0)
        self.assertEqual(self.submits(), [])

    def in_process(self, mod, argv, now):
        import contextlib
        import io
        import os
        out = io.StringIO()
        old = os.getcwd()
        os.chdir(self.root)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = mod.main([*argv, "--gateway", str(self.gateway)], now=now)
        finally:
            os.chdir(old)
        return code, out.getvalue()

    def test_a_kernel_run_that_is_not_complete_is_refused(self):
        self.reviewed()
        for answer, why in ((f'{KERNEL} has status "KernelWorkerStatus.RUNNING"\n', "the kernel run is RUNNING"),
                            ("404 - Not Found\n", f"kernels status {KERNEL} failed")):
            self.answer(f"kernels status {KERNEL}", answer, code=0 if "RUNNING" in answer else 1)
            code, out, _ = self.submit(self.record(), "--go", "--review", "keep")
            self.assertEqual(code, 3)
            self.assertIn(why, out)
        self.assertEqual(self.submits(), [])

    def test_go_needs_a_one_line_review(self):
        self.reviewed()
        path = self.record()
        for args, why in (([], "--go needs --review"), (["--review", " "], "--review is empty"),
                          (["--review", "a\nb"], "--review must be one line"),
                          (["--review", "x" * 501], "--review is 501 characters")):
            code, out, _ = self.submit(path, "--go", *args)
            self.assertEqual(code, 3, args)
            self.assertIn(why, out)
        self.assertEqual(self.submits(), [])


class SubmitTests(Submit):
    def test_the_check_only_run_prints_the_command_and_sends_nothing(self):
        self.reviewed()
        code, out, err = self.submit(self.record())
        self.assertEqual(code, 0, err)
        self.assertIn("kernel     latest run COMPLETE", out)
        self.assertIn(f"competitions submit {SLUG} -f submission.csv -m 'S1: the base' -k {KERNEL} -v 3\n", out)
        self.assertIn("CHECKS PASSED: nothing submitted", out)
        status = [c for c in self.calls() if c["args"][:2] == ["kernels", "status"]]
        self.assertEqual([c["quiet"] for c in status], ["1"])
        self.assertEqual(self.submits(), [])

    def test_go_submits_once_and_records_the_result(self):
        self.reviewed()
        path = self.record()
        code, out, err = self.submit(path, "--go", "--review", "a host post on the metric, read: keep S1")
        self.assertEqual(code, 0, err)
        self.assertIn("SUBMITTED: recorded in submissions/s1/record.json", out)
        (call,) = self.submits()
        self.assertEqual(call["args"], ["competitions", "submit", SLUG, "-f", "submission.csv", "-m", "S1: the base",
                                        "-k", KERNEL, "-v", "3"])
        # the submit is the project's own activity: no KAGGLE_SHARE_QUIET
        self.assertIsNone(call["quiet"])
        # the gateway's mark is on the submit call only
        self.assertEqual([c["gated"] for c in self.calls() if c["args"][:2] in (["kernels", "status"],
                                                                                ["competitions", "submit"])],
                         [None, "1"])
        rec = json.loads(path.read_text())
        self.assertEqual(rec["notes"], "kept as it is")
        (attempt,) = rec["attempts"]
        self.assertEqual((attempt["result"], attempt["exit"], attempt["review"]),
                         ("submitted", 0, "a host post on the metric, read: keep S1"))
        self.assertIn("Successfully submitted", attempt["output"])
        code, out, _ = self.submit(path, "--go", "--review", "again")
        self.assertEqual(code, 3)
        self.assertIn("already submitted at", out)
        self.assertEqual(len(self.submits()), 1)

    def test_an_unclear_result_is_never_retried_blindly(self):
        self.reviewed()
        path = self.record()
        for answer, code in (({"out": "", "err": "Read timed out\n", "code": 1}, 1),
                             ({"out": "Could not submit to competition\n", "code": 0}, 0)):
            self.answer(f"competitions submit {SLUG}", **answer)
            path = self.record(name=f"s-{code}")
            got, out, _ = self.submit(path, "--go", "--review", "keep")
            self.assertEqual(got, 4, out)
            self.assertIn(f"UNCLEAR (exit {code}): the submission may or may not have landed", out)
            # the read it names lists 100 rows: the default page of 20 loses an older submission
            self.assertIn(f"competitions submissions {SLUG} --page-size 100` and", out)
            self.assertIn(f"competitions submission-limits {SLUG}`", out)
            self.assertEqual(json.loads(path.read_text())["attempts"][0]["result"], "unclear")
        before = len(self.submits())
        code, out, _ = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 3)
        self.assertIn("ended 'unclear', so it may have landed", out)
        self.assertIn(f"read `competitions submissions {SLUG} --page-size 100` and", out)
        self.assertEqual(len(self.submits()), before)
        # after reading the submissions and the limits: --checked lets one more attempt through
        self.answer(f"competitions submit {SLUG}", SUCCESS)
        code, out, _ = self.submit(path, "--go", "--review", "not listed: submit again", "--checked")
        self.assertEqual(code, 0, out)
        attempts = json.loads(path.read_text())["attempts"]
        self.assertEqual([a["result"] for a in attempts], ["unclear", "submitted"])
        self.assertIn("checked", attempts[1])

    def test_a_submit_kaggle_refuses_is_recorded_refused_with_its_reason(self):
        self.reviewed()
        path = self.record()
        reason = "400 FAILED_PRECONDITION: Submission not allowed: Your team already has 1 pending submissions"
        self.answer(f"competitions submit {SLUG}", err=REFUSED + CLI_400, code=1)
        code, out, _ = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 5, out)
        self.assertIn(f"REFUSED BY KAGGLE: {reason}\nNothing landed; recorded in submissions/s1/record.json", out)
        self.assertNotIn("UNCLEAR", out)
        (attempt,) = json.loads(path.read_text())["attempts"]
        self.assertEqual((attempt["result"], attempt["exit"], attempt["reason"]), ("refused", 1, reason))
        # nothing landed: the next --go needs no --checked
        self.answer(f"competitions submit {SLUG}", SUCCESS)
        code, out, _ = self.submit(path, "--go", "--review", "the pending one scored: submit again")
        self.assertEqual(code, 0, out)
        self.assertEqual([a["result"] for a in json.loads(path.read_text())["attempts"]], ["refused", "submitted"])
        self.assertEqual(len(self.submits()), 2)

    def test_only_kaggles_named_refusal_reads_as_refused(self):
        self.reviewed()
        # a 4xx without Kaggle's message, a 5xx, and the gateway's line on a run that did not fail: may have landed
        for n, (err, exit_code) in enumerate(((CLI_400, 1), ("500 Server Error: Internal Server Error for url: x\n", 1),
                                              (REFUSED, 0))):
            self.answer(f"competitions submit {SLUG}", err=err, code=exit_code)
            path = self.record(name=f"u{n}")
            code, out, _ = self.submit(path, "--go", "--review", "keep")
            self.assertEqual(code, 4, out)
            self.assertIn("UNCLEAR", out)
            self.assertEqual(json.loads(path.read_text())["attempts"][0]["result"], "unclear")
        mod = self.module("kaggle_submit")
        self.assertEqual(mod.refusal(1, "x\n" + REFUSED + "kaggle gateway: Kaggle refused the submit (429): slow\n"),
                         "429: slow")
        self.assertIsNone(mod.refusal(1, REFUSED.replace("(400 ", "(500 ")))

    def test_only_statuses_where_nothing_was_created_read_as_refused(self):
        self.reviewed()
        mod = self.module("kaggle_submit")
        for status in (400, 401, 403, 404, 429):
            line = f"kaggle gateway: Kaggle refused the submit ({status} KIND): the reason\n"
            self.assertEqual(mod.refusal(1, line + CLI_400), f"{status} KIND: the reason")
        # a timeout, a submission that exists or was aborted, a cancelled call: it may have landed, so even a line
        # naming one of these (no gateway prints it) reads as unclear, and the next --go needs --checked
        for n, (status, kind) in enumerate(((408, "DEADLINE_EXCEEDED"), (409, "ALREADY_EXISTS"), (409, "ABORTED"),
                                            (499, "CANCELLED"), (422, "UNPROCESSABLE"))):
            err = f"kaggle gateway: Kaggle refused the submit ({status} {kind}): the reason\n{status} Client Error\n"
            self.assertIsNone(mod.refusal(1, err))
            self.answer(f"competitions submit {SLUG}", err=err, code=1)
            path = self.record(name=f"c{n}")
            code, out, _ = self.submit(path, "--go", "--review", "keep")
            self.assertEqual(code, 4, out)
            self.assertNotIn("REFUSED BY KAGGLE", out)
            self.assertEqual(json.loads(path.read_text())["attempts"][0]["result"], "unclear")
        code, out, _ = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 3)
        self.assertIn("ended 'unclear', so it may have landed", out)

    def test_an_interrupted_attempt_counts_as_unclear(self):
        self.reviewed()
        path = self.record(attempts=[{"at": "2026-10-01T10:00:00Z", "result": "submitting"}])
        code, out, _ = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 3)
        self.assertIn("ended 'submitting', so it may have landed", out)
        self.assertEqual(self.submits(), [])

    def test_landed_marks_the_unclear_attempt_as_submitted_so_no_second_submit_follows(self):
        self.reviewed()
        path = self.record()
        self.answer(f"competitions submit {SLUG}", out="", err="Read timed out\n", code=1)
        self.assertEqual(self.submit(path, "--go", "--review", "keep")[0], 4)
        calls = len(self.calls())
        # the submissions read lists it: record its ref
        code, out, err = self.submit(path, "--landed", "57824036")
        self.assertEqual((code, err), (0, ""))
        (attempt,) = json.loads(path.read_text())["attempts"]
        self.assertEqual(out.splitlines(), [
            "record     submissions/s1/record.json",
            f"MARKED LANDED: the attempt at {attempt['at']} (it ended 'unclear') now reads 'submitted', ref 57824036; "
            "recorded in submissions/s1/record.json. A new submission needs its own record"])
        self.assertEqual((attempt["result"], attempt["was"], attempt["ref"], attempt["exit"]),
                         ("submitted", "unclear", 57824036, 1))
        self.assertRegex(attempt["marked"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(json.loads(path.read_text())["notes"], "kept as it is")
        # no Kaggle call, and no leftover temp file beside the record
        self.assertEqual(len(self.calls()), calls)
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), ["record.json", "record.json.lock"])
        # the record now blocks a second submit, even with --checked
        self.answer(f"competitions submit {SLUG}", SUCCESS)
        before = len(self.submits())
        for more in ([], ["--checked"]):
            code, out, _ = self.submit(path, "--go", "--review", "again", *more)
            self.assertEqual(code, 3)
            self.assertIn(f"already submitted at {attempt['at']}", out)
        self.assertEqual(len(self.submits()), before)
        # and a second --landed has nothing to mark
        code, out, _ = self.submit(path, "--landed", "57824099")
        self.assertEqual(code, 3)
        self.assertIn(f"the record already holds a submitted attempt (at {attempt['at']}, ref 57824036): nothing to "
                      "mark", out)
        self.assertEqual(json.loads(path.read_text())["attempts"][0]["ref"], 57824036)

    def test_landed_takes_the_last_attempt_that_may_have_landed(self):
        # an unclear attempt read as not listed, then a refusal: the unclear one is found landed after all
        attempts = [{"at": "2026-10-01T10:00:00Z", "result": "unclear"},
                    {"at": "2026-10-01T11:00:00Z", "result": "refused", "reason": "400: pending"}]
        path = self.record(attempts=attempts)
        self.assertEqual(self.submit(path, "--landed", "7")[0], 0)
        got = json.loads(path.read_text())["attempts"]
        self.assertEqual([(a["result"], a.get("ref"), a.get("was")) for a in got],
                         [("submitted", 7, "unclear"), ("refused", None, None)])
        # a run cut off while submitting may have landed too
        path = self.record(name="s2", attempts=[{"at": "2026-10-01T10:00:00Z", "result": "submitting"}])
        code, out, _ = self.submit(path, "--landed", "8")
        self.assertEqual(code, 0)
        self.assertIn("(it ended 'submitting') now reads 'submitted', ref 8", out)
        # it needs no gateway and no pre-submit check, and makes no call
        self.assertEqual(self.tool("kaggle_submit.py", str(self.record(name="s3", attempts=attempts)), "--landed",
                                   "9", "--gateway", str(self.tmp / "none.py"))[0], 0)
        self.assertEqual(self.calls(), [])

    def test_landed_refuses_a_record_without_an_attempt_that_may_have_landed(self):
        cases = {"no-attempts": None, "refused": [{"at": "2026-10-01T10:00:00Z", "result": "refused"}],
                 "not-a-list": {"at": "x"}}
        for name, attempts in cases.items():
            path = self.record(name=name, attempts=attempts)
            before = path.read_text()
            code, out, _ = self.submit(path, "--landed", "7")
            self.assertEqual(code, 3, name)
            self.assertIn("REFUSED:\n  - ", out)
            self.assertIn('"attempts" is not a list' if name == "not-a-list" else
                          "no attempt in the record may have landed", out)
            self.assertEqual(path.read_text(), before)
        path = self.record(name="usage", attempts=[{"at": "2026-10-01T10:00:00Z", "result": "unclear"}])
        before = path.read_text()
        for bad in (["--landed", "abc"], ["--landed", "0"], ["--landed", "-5"], ["--landed"],
                    ["--landed", "7", "--go"], ["--landed", "7", "--review", "x"], ["--landed", "7", "--checked"],
                    ["--landed", "7", "--fresh", "10"]):
            code, out, err = self.submit(path, *bad)
            self.assertEqual((code, out), (2, ""), bad)
        self.assertIn("--landed only records an attempt as landed", err)
        self.assertEqual(path.read_text(), before)
        self.assertEqual(self.submits(), [])

    def test_a_file_competition_uploads_the_file_beside_the_record(self):
        self.reviewed()
        path = self.record(kernel=None, version=None, file="preds.csv")
        code, out, _ = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 3)
        self.assertIn('"file" preds.csv is not a file with content beside the record', out)
        (path.parent / "preds.csv").write_text("id,y\n1,0\n")
        code, out, err = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 0, err)
        (call,) = self.submits()
        self.assertEqual(call["args"], ["competitions", "submit", SLUG, "-f", "submissions/s1/preds.csv", "-m",
                                        "S1: the base"])
        self.assertFalse([c for c in self.calls() if c["args"][:2] == ["kernels", "status"]])

    def go(self, path):
        cmd = [sys.executable, str(self.tools / "kaggle_submit.py"), str(path.relative_to(self.root)), "--gateway",
               str(self.gateway), "--go", "--review", "keep"]
        return subprocess.Popen(cmd, cwd=self.root, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True)

    def test_two_concurrent_go_runs_submit_once(self):
        self.reviewed()
        path = self.record()
        # a real status read takes seconds: the first run is still checking when the second starts
        self.answer(f"kernels status {KERNEL}", f'{KERNEL} has status "KernelWorkerStatus.COMPLETE"\n', sleep=1)
        runs = [self.go(path), self.go(path)]
        outs = [r.communicate(timeout=120)[0] for r in runs]
        self.assertEqual(sorted(r.returncode for r in runs), [0, 3], outs)
        self.assertEqual(len(self.submits()), 1)
        (attempt,) = json.loads(path.read_text())["attempts"]
        self.assertEqual(attempt["result"], "submitted")

    def test_a_run_is_refused_while_another_holds_the_record(self):
        self.reviewed()
        path = self.record()
        with open(f"{path}.lock", "a") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            for args in ([], ["--go", "--review", "keep"]):
                code, out, _ = self.submit(path, *args)
                self.assertEqual(code, 3, out)
                self.assertEqual(out, "REFUSED:\n  - another kaggle_submit.py run holds submissions/s1/record.json"
                                      ".lock and may be submitting this record now: let it end, then read the record "
                                      "before running again\n")
        self.assertFalse([c for c in self.calls() if c["args"][0] in ("kernels", "competitions")
                          and c["args"][1] in ("status", "submit")])
        self.assertNotIn("attempts", json.loads(path.read_text()))
        # the lock is free once its holder ends
        self.assertEqual(self.submit(path, "--go", "--review", "keep")[0], 0)
        self.assertEqual(len(self.submits()), 1)
        code, _, err = self.submit(path.with_name("missing.json"))
        self.assertEqual(code, 1)
        self.assertIn("cannot read the record", err)
        self.assertFalse(path.with_name("missing.json.lock").exists())
        # a filesystem without locks fails closed
        mod = self.module("kaggle_submit")
        with mock.patch.object(mod.fcntl, "flock", side_effect=OSError("no locks available")):
            with self.assertRaisesRegex(mod.SubmitError, r"cannot lock .*record\.json\.lock \(no locks available\): "
                                        "keep the record on a local disk"):
                mod.hold(path)

    def test_the_docstring_names_the_decision_fields_the_verdicts_and_the_stop(self):
        mod = self.module("kaggle_submit")
        doc = " ".join(mod.__doc__.split())
        for field in ("kind", "question", "decides", "mechanism", "repeat_of", "new_evidence", "verdict",
                      "verdict_note"):
            self.assertIn(f'"{field}"', doc)
        self.assertIn('"kind": experiment, reproduction, repeat or final', doc)
        for verdict in mod.VERDICTS:
            self.assertIn(verdict, doc)
        self.assertIn("falsified (the idea, at the scope tested)", doc)
        self.assertIn("inconclusive (the evaluator: the board or the local test could not tell)", doc)
        self.assertIn("failed (the implementation: it says nothing about the idea)", doc)
        self.assertIn("The stop, for an experiment only", doc)
        self.assertIn("the two newest both have the verdict inconclusive", doc)
        self.assertIn("two or more of them have no verdict, or pending: judge them first", doc)
        self.assertIn("The other kinds are never stopped", doc)

    def test_the_docstring_says_it_is_a_write(self):
        mod = self.module("kaggle_submit")
        self.assertIn("This is a Kaggle write", mod.__doc__)
        self.assertIn("owner's approval", mod.__doc__)
        self.assertIn("standing grant", mod.__doc__)
        doc = " ".join(mod.__doc__.split())
        for code in ("0 submitted", "3 refused by the checks", "4 unclear result", "5 refused by Kaggle"):
            self.assertIn(code, doc)
        # what decides between --landed and --checked after an unclear attempt
        self.assertIn("--landed <ref>", doc)
        self.assertIn('A read that failed (an error, HTTP 429, a timeout) or came back empty is not "not listed"', doc)
        self.assertIn("a clean read shows no row with the exact message in that time window", doc)


class DecisionTests(Submit):
    """An entry is a decision: the record says what it is for, and an experiment whose mechanism circles is
    stopped."""

    EVIDENCE = '; or say in "new_evidence" what changed the prediction since'

    def entry(self, name, hour, verdict=None, **fields):
        """A submitted experiment of the mechanism "depth" (or the one named), sent at that hour of one day."""
        fields = {"kind": "experiment", "mechanism": "depth", "verdict": verdict,
                  "attempts": [{"at": f"2026-10-01T{hour:02d}:00:00Z", "result": "submitted"}], **fields}
        return self.record(name=name, **fields)

    def experiment(self, name="next", **fields):
        return self.record(name=name, **{"kind": "experiment", "mechanism": "depth", **fields})

    def kaggle_calls(self):
        return [c for c in self.calls() if c["args"][0] in ("kernels", "competitions")
                and c["args"][1] in ("status", "submit")]

    def test_a_record_that_does_not_say_what_the_entry_is_for_is_refused(self):
        self.reviewed()
        kinds, verdicts = "experiment, reproduction, repeat, final", "gain, falsified, inconclusive, failed, pending"
        cases = {
            f'"kind" is missing: what this entry is, one of {kinds}': dict(kind=None),
            f"\"kind\" is 'tuning', not one of {kinds}": dict(kind="tuning"),
            '"question" is missing: one line, what this entry tests': dict(question=None),
            '"question" is not one line': dict(question="a\nb"),
            '"decides" is missing: one line, what each outcome changes (the next step if it reads up, and if it does '
            'not)': dict(decides=" "),
            '"decides" is not one line': dict(decides="up: a\ndown: b"),
            '"mechanism" is missing: a short key (letters, digits, - _ .) for what this experiment varies, the same '
            'in every entry that varies it': dict(kind="experiment"),
            '"mechanism" is not a short key (letters, digits, - _ .) for what is varied':
                dict(kind="experiment", mechanism="rerank depth"),
            '"repeat_of" is missing: the entry this one repeats': dict(kind="repeat"),
            f"\"verdict\" is 'good', not one of {verdicts}": dict(verdict="good")}
        for why, fields in cases.items():
            code, out, _ = self.submit(self.record(**fields), "--go", "--review", "keep")
            self.assertEqual(code, 3, why)
            self.assertIn(f"REFUSED:\n  - {why}\n", out)
        # a record of before these fields: each one missing is named
        code, out, _ = self.submit(self.record(kind=None, question=None, decides=None))
        self.assertEqual(code, 3)
        self.assertEqual(out[out.index("REFUSED:"):].splitlines()[1:], [
            f'  - "kind" is missing: what this entry is, one of {kinds}',
            '  - "question" is missing: one line, what this entry tests',
            '  - "decides" is missing: one line, what each outcome changes (the next step if it reads up, and if it '
            'does not)'])
        self.assertIn("kind       (missing)\nquestion   (missing)\ndecides    (missing)\n", out)
        self.assertEqual(self.kaggle_calls(), [])

    def test_a_mechanism_is_for_an_experiment_and_repeat_of_for_a_repeat(self):
        mod = self.module("kaggle_submit")
        base = {"question": "q", "decides": "d"}
        for more in ({"kind": "reproduction"}, {"kind": "final"}, {"kind": "repeat", "repeat_of": "012-0915-base"},
                     {"kind": "repeat", "repeat_of": 12}, {"kind": "experiment", "mechanism": "rerank-depth_v2.1"},
                     {"kind": "final", "mechanism": "blend", "repeat_of": None, "verdict": None},
                     {"kind": "experiment", "mechanism": "m", "verdict": "pending", "verdict_note": "not scored"},
                     *({"kind": "final", "verdict": v} for v in mod.VERDICTS)):
            self.assertEqual(mod.decision_problems({**base, **more}), [], more)
        for more, field in (({"kind": "experiment"}, "mechanism"),
                            ({"kind": "experiment", "mechanism": ""}, "mechanism"),
                            ({"kind": "experiment", "mechanism": 7}, "mechanism"),
                            ({"kind": "final", "mechanism": "two words"}, "mechanism"),
                            ({"kind": "repeat"}, "repeat_of"), ({"kind": "repeat", "repeat_of": " "}, "repeat_of"),
                            ({"kind": "repeat", "repeat_of": True}, "repeat_of"), ({"kind": ["experiment"]}, "kind"),
                            ({"kind": "Experiment", "mechanism": "m"}, "kind"),
                            ({"kind": "final", "verdict": "Gain"}, "verdict"),
                            ({"kind": "final", "verdict": ["gain"]}, "verdict")):
            (problem,) = mod.decision_problems({**base, **more})
            self.assertTrue(problem.startswith(f'"{field}" is '), problem)
        # the check run shows what the entry is for
        self.reviewed()
        code, out, err = self.submit(self.record(kind="repeat", repeat_of="012-0915-base", question="Is  the gain of "
                                                 "012 more than the board's noise?"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("message    S1: the base\nkind       repeat of 012-0915-base\nquestion   Is the gain of 012 "
                      "more than the board's noise?\ndecides    level: build on it; lower: find what differs before "
                      "anything else\n", out)

    def test_two_inconclusive_entries_of_a_mechanism_stop_the_next_experiment(self):
        self.reviewed()
        self.entry("e1", 9, "gain")
        self.entry("e2", 10, "inconclusive", verdict_note="the board moved less than its noise")
        self.entry("e3", 11, "inconclusive")
        stop = ("two inconclusive entries of depth: batch its settings offline, change the mechanism or repair the "
                "test (the two newest: e3 and e2)" + self.EVIDENCE)
        # a blank "new_evidence", or one that is no text, lifts nothing
        for evidence in (None, "  ", True):
            path = self.experiment(new_evidence=evidence)
            code, out, _ = self.submit(path, "--go", "--review", "keep")
            self.assertEqual(code, 3, evidence)
            self.assertIn(f"REFUSED:\n  - {stop}\n", out)
            self.assertIn("kind       experiment of depth: 3 earlier entries, newest first: e3 inconclusive, e2 "
                          "inconclusive, e1 gain\n", out)
            self.assertNotIn("lifted", out)
        self.assertEqual(self.kaggle_calls(), [])
        self.assertNotIn("attempts", json.loads(path.read_text()))
        # what changed the prediction since lifts it
        path = self.experiment(new_evidence="the offline test now tells\ndepth 40 from 80")
        code, out, err = self.submit(path, "--go", "--review", "keep")
        self.assertEqual(code, 0, out + err)
        self.assertIn('stop       lifted by "new_evidence": the offline test now tells depth 40 from 80\n', out)
        self.assertEqual(len(self.submits()), 1)
        self.assertEqual(json.loads(path.read_text())["attempts"][0]["result"], "submitted")

    def test_two_entries_not_judged_stop_the_next_experiment(self):
        self.reviewed()
        self.entry("e1", 9)
        self.entry("e2", 10, "falsified")
        self.entry("e3", 11, "pending")
        stop = ("judge e3 and e1 first (verdict and verdict_note): 2 submitted entries of depth have no verdict or "
                "are pending" + self.EVIDENCE)
        code, out, _ = self.submit(self.experiment(), "--go", "--review", "keep")
        self.assertEqual(code, 3)
        self.assertIn(f"REFUSED:\n  - {stop}\n", out)
        self.assertIn("newest first: e3 pending, e2 falsified, e1 no verdict\n", out)
        self.assertEqual(self.kaggle_calls(), [])
        # a verdict that is none of the five is no verdict; an empty one neither
        self.entry("e3", 11, "failed")
        self.entry("e4", 12, "looks good")
        self.entry("e5", 13, "")
        code, out, _ = self.submit(self.experiment())
        self.assertEqual(code, 3)
        self.assertIn("judge e5, e4 and e1 first (verdict and verdict_note): 3 submitted entries of depth", out)
        # one entry not judged holds nothing, and neither does a failed one
        self.entry("e4", 12, "gain")
        self.entry("e5", 13, "failed")
        code, out, err = self.submit(self.experiment())
        self.assertEqual(code, 0, out + err)
        self.assertIn("newest first: e5 failed, e4 gain, e3 failed, e2 falsified, e1 no verdict\n", out)
        # what changed the prediction since lifts this stop too
        self.entry("e5", 13, "pending")
        self.assertEqual(self.submit(self.experiment())[0], 3)
        code, out, err = self.submit(self.experiment(new_evidence="a local run of e5 reads up by 0.004"))
        self.assertEqual(code, 0, out + err)
        self.assertIn('stop       lifted by "new_evidence": a local run of e5 reads up by 0.004\n', out)
        self.assertEqual(self.submits(), [])

    def test_only_a_submitted_entry_of_the_same_mechanism_and_competition_counts(self):
        self.reviewed()
        self.entry("a1", 9, "inconclusive", mechanism="width")
        self.entry("a2", 10, "inconclusive", competition="another-competition")
        # never submitted: no attempt, one Kaggle refused, one that may have landed
        self.experiment("a3", verdict="inconclusive")
        self.experiment("a4", verdict="inconclusive", attempts=[{"at": "2026-10-01T10:00:00Z", "result": "refused"},
                                                               {"at": "2026-10-01T11:00:00Z", "result": "unclear"}])
        self.experiment("a5", verdict="inconclusive", attempts="submitted")
        # a record that cannot be read, one that is no object, a file of another name, a file where a folder would be
        folder = self.root / "submissions"
        for name, text in (("a6", "{not json"), ("a7", json.dumps([{"mechanism": "depth"}]))):
            (folder / name).mkdir()
            (folder / name / "record.json").write_text(text)
        (folder / "a8").mkdir()
        (folder / "a8" / "other.json").write_text(self.entry("e0", 8, "inconclusive").read_text())
        (folder / "e0" / "record.json").unlink()
        (folder / "a9").write_text("{}")
        self.entry("e1", 11, "inconclusive")
        code, out, err = self.submit(self.experiment())
        self.assertEqual(code, 0, out + err)
        self.assertIn("kind       experiment of depth: 1 earlier entry, newest first: e1 inconclusive\n", out)
        # the first entry of a mechanism
        code, out, err = self.submit(self.experiment("first", mechanism="reader"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("kind       experiment of reader: its first entry\n", out)
        # the one that may have landed, once it is recorded as landed, counts
        self.experiment("a4", verdict="inconclusive", attempts=[{"at": "2026-10-01T10:00:00Z", "result": "refused"},
                                                               {"at": "2026-10-01T12:00:00Z", "result": "submitted",
                                                                "was": "unclear", "ref": 7}])
        code, out, _ = self.submit(self.experiment())
        self.assertEqual(code, 3)
        self.assertIn("two inconclusive entries of depth: batch its settings offline, change the mechanism or repair "
                      "the test (the two newest: a4 and e1)", out)
        self.assertEqual(self.submits(), [])

    def test_a_gain_or_a_falsified_between_two_inconclusive_breaks_the_pair(self):
        self.reviewed()
        for between in ("gain", "falsified"):
            for n, verdict in enumerate(("inconclusive", between, "inconclusive"), 1):
                self.entry(f"{between}-{n}", 8 + n, verdict, mechanism=f"depth-{between}")
            code, out, err = self.submit(self.experiment(f"{between}-next", mechanism=f"depth-{between}"))
            self.assertEqual(code, 0, out + err)
            self.assertIn(f"newest first: {between}-3 inconclusive, {between}-2 {between}, {between}-1 "
                          "inconclusive\n", out)
        # newest first is by the time of the submitted attempt, not by the folder's name
        self.entry("z-oldest", 8, "inconclusive", mechanism="order")
        self.entry("m-newest", 12, "inconclusive", mechanism="order")
        self.entry("a-between", 10, "gain", mechanism="order")
        code, out, err = self.submit(self.experiment("order-next", mechanism="order"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("newest first: m-newest inconclusive, a-between gain, z-oldest inconclusive\n", out)
        self.entry("a-between", 7, "gain", mechanism="order")
        code, out, _ = self.submit(self.experiment("order-next", mechanism="order"))
        self.assertEqual(code, 3)
        self.assertIn("two inconclusive entries of order: batch its settings offline, change the mechanism or repair "
                      "the test (the two newest: m-newest and z-oldest)" + self.EVIDENCE, out)
        self.assertEqual(self.submits(), [])

    def test_only_an_experiment_is_stopped(self):
        self.reviewed()
        for n, verdict in enumerate((None, "pending", "inconclusive", "inconclusive"), 1):
            self.entry(f"e{n}", 8 + n, verdict)
        for kind, more in (("reproduction", {}), ("repeat", {"repeat_of": "e4"}), ("final", {})):
            code, out, err = self.submit(self.record(name=f"k-{kind}", kind=kind, mechanism="depth", **more))
            self.assertEqual(code, 0, out + err)
            self.assertIn("CHECKS PASSED", out)
        # the experiment is held by both forms of the stop, each named
        code, out, _ = self.submit(self.experiment())
        self.assertEqual(code, 3)
        self.assertEqual(out[out.index("REFUSED:"):].splitlines()[1:], [
            "  - two inconclusive entries of depth: batch its settings offline, change the mechanism or repair the "
            "test (the two newest: e4 and e3)" + self.EVIDENCE,
            "  - judge e2 and e1 first (verdict and verdict_note): 2 submitted entries of depth have no verdict or "
            "are pending" + self.EVIDENCE])

    def test_the_stop_reads_the_sibling_folders_of_the_project_only(self):
        mod = self.module("kaggle_submit")
        self.assertEqual(mod.stop_reasons("m", []), [])
        self.assertEqual(mod.stop_reasons("m", [("b", "inconclusive")]), [])
        self.assertEqual(mod.stop_reasons("m", [("c", "pending"), ("b", "inconclusive"), ("a", "inconclusive")]), [])
        self.assertEqual(mod.stop_reasons("m", [("c", "failed"), ("b", "inconclusive"), ("a", "inconclusive")]), [])
        # a long list names its first entries and counts the rest
        (many,) = mod.stop_reasons("m", [(f"e{n}", None) for n in range(9, 0, -1)])
        self.assertEqual(many, "judge e9, e8, e7, e6, e5, e4 and 3 more first (verdict and verdict_note): 9 "
                               "submitted entries of m have no verdict or are pending")
        # the time of the submitted attempt; one that is no time sorts oldest
        at = mod.landed_at({"attempts": [{"at": "2026-10-01T09:00:00Z", "result": "unclear"},
                                         {"at": "2026-10-01T10:00:00Z", "result": "submitted"}, "x"]})
        self.assertEqual(at.isoformat(), "2026-10-01T10:00:00+00:00")
        self.assertEqual(mod.landed_at({"attempts": [{"result": "submitted"}]}), mod.OLDEST)
        self.assertIsNone(mod.landed_at({"attempts": [{"at": "2026-10-01T09:00:00Z", "result": "refused"}]}))
        self.assertIsNone(mod.landed_at({}))
        # a record kept at the project root has no sibling folders in the project: nothing beside the project is read
        self.reviewed()
        beside = self.tmp / "beside"
        beside.mkdir()
        for n in (1, 2):
            (self.tmp / f"other{n}").mkdir()
            (self.tmp / f"other{n}" / "record.json").write_text(self.entry("e1", 9 + n, "inconclusive").read_text())
        (self.root / "submissions" / "e1" / "record.json").unlink()
        path = self.root / "record.json"
        path.write_text(self.experiment().read_text())
        self.assertEqual(mod.earlier_entries(path, str(path), self.root, SLUG, "depth"), (None, None))
        code, out, err = self.submit(path)
        self.assertEqual(code, 0, out + err)
        self.assertIn("kind       experiment of depth: its earlier entries were not read (the record's folder is not "
                      "in a folder of the project)\n", out)
        # the same records in sibling folders of the project stop it
        for n in (1, 2):
            self.entry(f"e{n}", 9 + n, "inconclusive")
        got, why = mod.earlier_entries(self.experiment(), "submissions/next/record.json", self.root, SLUG, "depth")
        self.assertEqual((got, why), ([("e2", "inconclusive"), ("e1", "inconclusive")], None))
        self.assertEqual(self.submit(self.experiment())[0], 3)


if __name__ == "__main__":
    unittest.main()
