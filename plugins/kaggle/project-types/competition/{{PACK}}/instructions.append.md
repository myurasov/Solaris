## Competition Facts Sheet

The competition's rules and facts, read through the Kaggle gateway on day 0 (the pages, the data files, the
submission limits, the hosts' posts in the forum) and read again whenever the hosts post an update. Every cutoff
and plan derives from this sheet. Times are UTC with the owner's time beside them; raw copies of the pages are in
`__data/kaggle/{{ANSWER_COMPETITION}}/pages/`.

| Item | Value |
|---|---|
| Competition | `{{ANSWER_COMPETITION}}`, https://www.kaggle.com/competitions/{{ANSWER_COMPETITION}} (day 0: its name, host and start) |
| Team | {{ANSWER_TEAM}} (the name on the leaderboard) |
| Kind | (day 0: simulation and bot ladders, tabular and time series, agent and LLM scorers, retrieval and ranking, or none of these; then read its kind skill, `{{PACK}}/plugins/kaggle/kaggle-kind-*.skill.md`) |
| Task | (day 0: what is predicted or built, and from what) |
| Metric | (day 0: its definition, and whether higher or lower is better) |
| Format | (day 0: CSV or code competition; what a submission is: a file, a notebook's output, a package) |
| Runtime and hardware | (day 0: the notebook time limit, CPU or GPU, memory) |
| Internet | (day 0: on or off in the scoring run) |
| External data and models | (day 0: what is allowed and under which licences; the hosts' rulings quoted exactly, with their topic ids) |
| Slots | (day 0: submissions per day, the reset time, the number of final picks) |
| Teams | (day 0: the size limit and the merge deadline; after a merge, every member's submissions count against one daily limit) |
| Public and private split | (day 0: the public board's share of the test, and which board decides) |
| Data | (day 0: files and sizes, the train and test makeup, whether a visible test is a copy of training rows) |
| Deadlines | (day 0: entry, team merger, final submission) |
| Board at day 0 | (day 0: teams, the top score, the medal lines with the teams at or above each, the host baseline) |
| Scorer version | (when the hosts publish a new scorer: whether it counts as live before they confirm it is the owner's call) |
| Prizes and winners' duties | (day 0: the licence, code and write-up requirements) |

## Owner's Standing Grant

The owner's answer at creation ({{DATE}}) to running unattended: **{{ANSWER_UNATTENDED}}**.

- On yes, the master runs the competition unattended: it decides on its best judgement and records its decisions,
  writes a one-line heads-up into the log before each outward action, and never depends on the owner's help or
  logins. It writes to the owner only for a decision that is the owner's, a new best public score and a verified
  result of a research line (the kaggle rule's OD55). Covered: submissions within the day's limit through the
  gated submit; private Kaggle notebooks and private datasets a submission needs; jobs on this project's own
  hosts; paid compute within the daily limits in `{{PACK}}/.memory/config.json`; commits, version bumps and
  pushes to this project's own private remote.
- Reserved for the owner in any case: credentials, the submission limits, budgets, anything public (forum posts,
  public notebooks or datasets, write-ups), rules acceptance, phone verification, teams and merges, the final picks,
  framework or plugin edits, and the guest rules on shared hosts.

## Competing Process

How this project competes from day to day; the playbook core (`{{PACK}}/plugins/kaggle/how-to-kaggle.skill.md`) holds
the rules and their evidence. Kaggle commands run from the project root; `<tools>` below is
`{{PACK}}/plugins/kaggle/tools` (for a linked plugin, the Solaris checkout's `plugins/kaggle/shared/tools`).

- **Kaggle:** every command through the gateway, `python3 <tools>/kaggle.py <args>`, naming the competition,
  `{{ANSWER_COMPETITION}}`, on each.
- **Wakes:** the master's clock is its autocode wakes ([Autocode](#autocode)), set at its first start from
  `{{PACK}}/.memory/schedule.json`, which then stays a frozen record (`autocode_wake action=list` is the truth):
  `hourly` with its check, `kaggle-reset` and `next-day-plan` in UTC on the Kaggle reset, `plan-review` in the
  owner's zone where the plan has a reviewer, one-off wakes for the deadlines, and `guard`, the idle guard.
  The `plan-review` wake is the master's turn to write the day's review package and then to send the planner
  its path; where outside reviewers are set up, one run of each `review-<name>` job is started on it as well.
  The `next-day-plan` wake writes
  tomorrow's plan and closes the day with the research ledger: what decision changed, what was stopped, what
  started instead. A new event is a new wake. No session clock runs, and no turn is owed by the hour. Once the
  dispatcher runs ([Autocode](#autocode)), the `hourly` wake is the dispatcher's, and the master keeps a `stamp`
  wake that never starts a turn.
- **Hard-rules card:** `{{PACK}}/card.md` (at most about 5 KB; the hourly check `pack` flags it over its limit)
  holds the rules that must hold on every turn, the objective among them. After a compaction the master reads
  the card and `{{PACK}}/.memory/context.md` (the current state in about 50 lines, older detail in
  `{{PACK}}/.memory/archive/`), takes the messages that wait and runs `<tools>/kaggle_resume.py
  {{ANSWER_COMPETITION}}` once (the kaggle rule's OD63), and opens a rule, the playbook, a skill, a record or
  this file only when the next decision needs it. Each time the notes are rewritten, the master saves
  `<tools>/kaggle_resume.py {{ANSWER_COMPETITION}} checkpoint`. The dispatcher reads the card too. A new owner
  direction of that weight joins the card in the same turn.
- **Hourly pass:** the check of the `hourly` wake is `sh <tools>/kaggle_hourly_check.sh {{ANSWER_COMPETITION}}`,
  with a check time limit of 5 minutes. It runs the pass (`kaggle_hourly.py {{ANSWER_COMPETITION}} --check`) and
  lets only a verified quiet pass skip the turn: a quiet hour ends there and costs no turn. When it wakes its
  holder (the dispatcher; the master while the project has none): act on each reason from the receipt it names
  and make no second pass, run this project's own host and job checks beside it, then close the hour with
  `python3 <tools>/kaggle_hourly.py {{ANSWER_COMPETITION}} --close`. The close prints what the check found and
  held, with the STATUS block for the hour's log (not a message to the owner), builds the status page when it
  is due and marks the hour handled. A wake that is not closed wakes again the next hour. Then the master
  rewrites the snapshot in `{{PACK}}/.memory/context.md`, and a dispatcher its notes file. A wake fired by hand
  skips its check: run the check command once.
- **Status page:** the master edits `reports/status.json` in the same turn as each change (the plan, a
  submission, score, verdict or launch, a research line's measurement) and builds no page for it. The hour-close
  builds `reports/status.pdf` with `python3 <tools>/kaggle_status.py` and raises the rev, at most every
  `kaggle.status_min_hours` hours (default 6). The page opens with a Research table (the JSON's
  `research.lines`), a What Runs Where table (the open run records) and a Next entry line (the JSON's optional
  `next_entry`). A last line `layout warning` of a build is no failed build. The JSON, the PDF and its HTML stay
  out of git: they carry machines and spend.
- **Agents as files:** the three main agents have their briefs in the pack (`{{PACK}}/master.agent.md`,
  `{{PACK}}/planner.agent.md`, `{{PACK}}/dispatcher.agent.md`), and each kind of job has a compact job agent in
  `{{PACK}}/jobs/<name>.agent.md` (build, runner, research, review, reports, dashboard). Every job's prompt
  starts with "Act as `{{PACK}}/jobs/<agent>.agent.md`"; a new kind of job gets its agent file first (the
  kaggle rule's OD65). The job definitions are the files `{{PACK}}/jobs/<name>.json`, made from the plugin's
  templates with `python3 <tools>/kaggle_jobs.py new`. The briefs are this project's own: change them as the
  project learns, and keep the job agents compact.
- **Run records:** every run of a job or a script has one, kept with `python3 <tools>/kaggle_runs.py
  {{ANSWER_COMPETITION}}`. A run's brief and a job's prompt end with its `done` call, and a run never
  waits for a reply: it goes on with the next approved step (the plugin's `kaggle-dispatcher` skill, Run
  Records).
- **Slots:** `submissions/PLAN.md` holds the day's plan before its first submission and tomorrow's before the reset,
  every slot with a purpose, a prediction with an interval and the rule its score triggers. The daily allowance
  is a ceiling: every entry answers a question whose answer changes a decision, and a slot with none stays open.
  Each candidate gets a folder in `submissions/` (its README there), and its record names the entry's `kind`, its
  `question`, what its score `decides` and, for an experiment, its `mechanism`; the `verdict` and `verdict_note`
  join it once it has scored (the plugin's `kaggle-checks` skill, Gated Submit). Each submit runs the pre-submit check
  (`python3 <tools>/kaggle_presubmit.py {{ANSWER_COMPETITION}}`, then `--ack`) and the gated submit
  (`python3 <tools>/kaggle_submit.py <record.json>`); each kernel push takes a sharing lease first.
- **Research:** `research/ideas.md` is the ranked backlog and `research/discussions.md` the forum log (topic ids and
  actions); the top-teams research track is always running or queued.
- **Objective:** {{ANSWER_GOAL}}. Today's best entry and the research that can close the gap to that goal are
  planned apart. From the first week at least one independent challenger, aimed at the largest measured error
  the current best cannot fix, runs beside the day's entries, and several research lines at once where hardware
  and budget allow. The master keeps them in the `research` block of `reports/status.json` (the target, the
  error, the challenger with its milestone and evidence, each line with its last and its next real measurement,
  the last decision, a freeze), which the hourly checks `research` and `lines` read. A stall has four answers: a
  materially different experiment underway with new evidence, a healthy longer run, a named blocker with its
  remedy and date, or a recorded freeze; never another setting, threshold, fork, note or renamed task (the
  kaggle rule's OD57, the playbook's Research That Can Close the Gap).
- **Spend:** autocode counts the session's own AI spend, its subagents and jobs included; each cost it does not
  count is one line in `{{PACK}}/.memory/spend.jsonl`
  (`{"day": "YYYY-MM-DD", "category": "cloud GPU", "usd": 1.5, "what": "<what it paid for>"}`); the daily limits,
  when the owner set them, are `ai.daily_budget_usd`, `ai.provider_budgets_usd` (a limit per provider) and
  `brev.daily_limit_usd` in `{{PACK}}/.memory/config.json`, each checked on its own at the hourly pass.
- **Compute** (the owner's answer at creation): {{ANSWER_COMPUTE}}.
- **The plan's review:** the planner reviews the master's frozen plan each morning (the plugin's
  `kaggle-planner` skill, The Morning Plan Review); the master weighs its findings and decides.
- **Cross-family review** (the owner's answer at creation: {{ANSWER_CROSS_REVIEW}}): once set up, models from other
  vendors review the daily plan as well, and a pick before it is sent only when the owner asks for that (the
  kaggle rule's OD61), read-only by their job's prompt. Each reviewer is an autocode job (`review-<name>`) set
  directly on the reviewer's model, never on a cheaper model that starts it, so that autocode counts and caps
  what a review costs (the kaggle rule's OD56). The jobs are kept as files in `{{PACK}}/jobs/` with `python3
  <tools>/kaggle_jobs.py`, and their runs are started on the day's review package once it is written (the
  plugin's `kaggle-reviews` skill). An outside reviewer is the one job that starts from no agent file.
- **Direction IDs:** this project numbers its own directions `L01`, `L02`, ... (the directions log, the card, this
  file). The `ODnn` numbers belong to the kaggle plugin's registry: cite them, never mint one.
- **Git:** one repo at the project root, on `main`. Commit each related group of changes; once the owner has approved
  the private remote, push each group with the README's Status and Recent Changes refreshed and the version raised
  (`.version`: MINOR for a milestone or a new capability, PATCH for fixes, records and docs; the group's last commit
  plus an annotated tag `vX.Y.Z`). Check the author, committer and tagger identity before every commit, tag and push.

## Autocode

The master runs only as an autocode agent, an OpenCode 2 session. The reference is the autocode plugin's rule,
`{{PACK}}/plugins/autocode/autocode.rule.md`, and a new session starts with its Start skill,
`{{PACK}}/plugins/autocode/autocode-start.skill.md` (for a linked plugin, both are in the Solaris checkout's
`plugins/autocode/shared`). Only what is specific to this project is kept here.

- **Agent ID:** (set at the first start; the suggested form is `<prefix>:kaggle:<short name>:master`, with the
  agent-ID prefix of `solaris.tools.config get autocode.id_prefix`, or `kaggle:<short name>:master` with none).
- **Start prompt:** (recorded at the first start).
- **Wakes and checks of this project:** (the wakes set at the first start, each with its trigger and its check).
- **Dispatcher:** (set up at the master's first session by the kaggle plugin's `kaggle-dispatcher` skill,
  Setting It Up: its agent ID, the same as `kaggle.dispatcher` in `{{PACK}}/.memory/config.json`, and the wakes
  handed to it; none while its test has not passed).
- **Planner** (the owner's answer at creation: {{ANSWER_PLANNER}}): (on yes, set up at the master's first
  session by the kaggle plugin's `kaggle-planner` skill, Setting It Up: its agent ID, the same as
  `kaggle.planner` in `{{PACK}}/.memory/config.json`; on no, none until the owner asks for one, and the brief
  `{{PACK}}/planner.agent.md` waits unused).
