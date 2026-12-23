# kaggle migrations

Plugin-scoped migrations adapt the materialized copy (`projects/<slug>/<pack>/plugins/kaggle/`, where `<pack>` is
the project's ai-pack folder: default `aipack/`, `ai/` in older projects, any name) when this plugin's `version` (in
`../manifest.json`) advances. Same shape as framework migrations: one `<to_version>.md` per target version with
frontmatter; no registry file. Applied via `install-plugin` (migrate), driven by `update-project`.

Migrations: `0.2.0.md` (the gateway moved to `tools/kaggle.py`, the gateway skill renamed `kaggle-cli.skill.md`,
the leaderboard history and account sharing tools added); `0.7.0.md` (from the live plan and the phase progress
reports to the single status page, `reports/status.pdf`); `0.8.0.md` (the playbook split into a core, kind skills and
a kernel skill; the hourly STATUS block and its flags); `0.10.0.md` (held hourly flags, submits refused by Kaggle
as exit 5, the status JSON's outlook, lineage and tracks, the hard-rules card); `0.11.0.md` (the master as an
autocode agent, with the autocode plugin now required; the hourly pass as the hourly wake's check, called through
`kaggle_hourly_check.sh`, and the hour-close; the hosts named for that check; outside reviews through
`kaggle_review.py` and review jobs kept in `<pack>/jobs/`; waits for scores as watched jobs); `0.12.0.md` (no
proxy models: each review job set again directly on the reviewer's model, the `plan-review` wake starting the
runs, and what the retired runner `kaggle_review.py` left removed); `0.13.0.md` (no circling: the status JSON's
`research` block and the hourly check that reads it, the submission record's decision fields and verdicts, the
card's objective line, the daily plan wake's close, and the smaller reload after a compaction); `0.14.0.md` (the
dispatcher, a second autocode agent that takes the master's routine wakes, set up with one test; the master's
`stamp` wake; run records kept with `kaggle_runs.py`; the status JSON's `research.lines`; the status page built
at most every `kaggle.status_min_hours` hours; the card's new lines and its size limit; limits per provider);
`0.16.0.md` (the project's jobs set again under the dispatcher, which starts their runs and gets their results;
the wakes handed to the dispatcher; several runs of one job at a time with `max_runs`); `0.17.0.md` (the live
dashboard `kaggle_dash.py`, run records that say who ran them and when they really started, briefs as files,
YAGNI switched on, models by job); `0.18.0.md` (notes of about 50 lines with an archive, the resume summary
`kaggle_resume.py` with its checkpoint and pins, the card's line on what is read after a compaction); `0.19.0.md`
(the planner, an optional third agent that advises: set up only on the owner's word); `0.20.0.md` (rules of
testing and of research for new experiments, a stalled line's review, the planner's suggestion for a stalled
line); `0.21.0.md` (a planner that steers, only on the owner's word for the project); `0.22.0.md` (agents as files:
the briefs of the main agents and the job agents, jobs that start from them, the planner's morning plan review);
`0.23.0.md` (the tie-break toward the project's goal in the card).
