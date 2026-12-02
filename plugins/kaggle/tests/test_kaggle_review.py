"""Offline tests for shared/tools/kaggle_review.py, the retired stub (stdlib unittest).

    python3 -m unittest discover -s plugins/kaggle/tests -p 'test_kaggle_review.py'

An outside review is an autocode job on the reviewer's model now (kaggle_jobs.py, the plan-review template), so
the runner only says so. No model, no OpenCode and no autocode command is called.
"""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "shared" / "tools" / "kaggle_review.py"
# no arguments, the runner's old calls (a package review, the key gate, one review of files), and a call for help
CALLS = ([],
         ["--package", "x", "--day", "today", "--model", "a/b", "--tag", "t"],
         ["--gate", "--model", "a/b"],
         ["an-id", "prompt.md", "notes.md", "--reviewer", "x", "--force"],
         ["--pool", "--package", "x"],
         ["--help"])


class StubTests(unittest.TestCase):
    def setUp(self):
        self.cwd = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.cwd, ignore_errors=True)

    def run_stub(self, *args):
        return subprocess.run([sys.executable, "-B", str(TOOL), *args], cwd=self.cwd, capture_output=True, text=True,
                              timeout=60)

    def test_the_retired_runner_points_to_the_review_job_and_exits_2(self):
        for args in CALLS:
            with self.subTest(args=args):
                p = self.run_stub(*args)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, "")
                self.assertTrue(p.stderr.startswith("kaggle_review: retired in kaggle plugin 0.12.0"), p.stderr)
                for text in ("retired", "kaggle_jobs.py", "kaggle-reviews.skill.md", "the reviewer's model", "OD56",
                             "kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>",
                             "the package folder as its text"):
                    self.assertIn(text, p.stderr)
                # one message, and no trace of a run
                self.assertEqual(len(p.stderr.splitlines()), 1)
                self.assertNotIn("Traceback", p.stderr)

    def test_it_makes_no_file_whatever_it_is_given(self):
        # as in a project: the old runner made __data/kaggle/review, __out/review and a ledger line there
        (self.cwd / "aipack").mkdir()
        (self.cwd / "aipack" / "manifest.json").write_text('{"framework_version": "0.39.0", "project": {}}')
        before = sorted(str(p.relative_to(self.cwd)) for p in self.cwd.rglob("*"))
        for args in CALLS:
            self.assertEqual(self.run_stub(*args).returncode, 2, args)
        self.assertEqual(sorted(str(p.relative_to(self.cwd)) for p in self.cwd.rglob("*")), before)
        self.assertEqual(before, ["aipack", "aipack/manifest.json"])

    def test_the_stub_keeps_its_rev_marker_and_calls_nothing(self):
        text = TOOL.read_text(encoding="utf-8")
        lines = text.splitlines()
        # the rev marker stays the first line, the docstring says the same
        self.assertRegex(lines[0], r"^# rev\. \d+$")
        self.assertIn("retired in kaggle plugin 0.12.0", lines[2])
        self.assertEqual(lines[-1], "    sys.exit(main())")
        # stdlib only, and nothing that starts a command, reads a key or parses arguments
        self.assertEqual([x for x in lines if x.startswith(("import ", "from "))], ["import sys"])
        for word in ("subprocess", "argparse", "os.environ", "open(", "spend.jsonl"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
