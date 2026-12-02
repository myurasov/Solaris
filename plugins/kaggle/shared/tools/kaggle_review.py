# rev. 3

"""kaggle_review: retired in kaggle plugin 0.12.0. An outside review is now an autocode job on the reviewer's model.

This tool ran a reviewer through `opencode run`, outside autocode, on the session's own provider key: autocode did
not see what a review cost, and no cap bound it. Now the job's own session is the reviewer, set directly on the
reviewer's model, so autocode counts each review and the job's run_usd caps it (the rule's OD56). Make the job
file with kaggle_jobs.py, beside this file:

    python3 <plugin-dir>/tools/kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>

then set the job and start a run with the package folder as its text: kaggle-reviews.skill.md has the steps. There
is no sandbox and no key gate any more: what guards a review is the job's prompt, its run_usd and timeout, and the
master's check after each run that the review changed nothing else.

This stub only says so and exits 2, whatever its arguments.
"""
import sys


def main(argv=None):
    print("kaggle_review: retired in kaggle plugin 0.12.0 - an outside review is now an autocode job set directly on "
          "the reviewer's model, so that autocode counts its cost (the rule's OD56). Make the job file with "
          "`kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>` (beside this file), set "
          "the job, and start a run with the package folder as its text. There is no sandbox any more: the job's "
          "prompt, its run_usd and timeout, and the master's check after each run guard a review. See "
          "kaggle-reviews.skill.md.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
