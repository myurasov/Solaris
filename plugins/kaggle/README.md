# kaggle - Solaris Plugin <!-- omit in toc -->

- [What It Is](#what-it-is)
- [How the Team Works](#how-the-team-works)
- [Agents as Files](#agents-as-files)
- [A Day in a Competition](#a-day-in-a-competition)
  - [The Hourly Check](#the-hourly-check)
  - [Submitting an Entry](#submitting-an-entry)
  - [The Status Page](#the-status-page)
  - [The Live Dashboard](#the-live-dashboard)
  - [Picking Up After a Compaction](#picking-up-after-a-compaction)
- [Research and Run Records](#research-and-run-records)
- [The Phases of a Competition](#the-phases-of-a-competition)
- [Tools](#tools)
- [Skills](#skills)
- [Settings](#settings)
- [What Stays With the Owner](#what-stays-with-the-owner)
- [Install and Requirements](#install-and-requirements)
- [Files](#files)
- [Changelog](#changelog)

## What It Is

A Solaris plugin that lets a team of AI agents compete on Kaggle for one person, the owner. It brings:

- **A wrapper** runs Kaggle's official command-line client, installed per project at a fixed version, never
  globally.
- **Tools keep watch** on the leaderboard over time, the forum, the account's quota and each submission.
- **Checks come before anything is changed on Kaggle:** a submission or an upload waits for the owner's
  approval.
- **A playbook** covers competing, from the first hour to the final picks.
- **A project type,** `kaggle:competition`, sets up one project per competition.

It is for someone who wants agents to work on a competition around the clock while keeping the important
decisions.

## How the Team Works

<p align="center"><img src="docs/team.png" alt="Who does what: the owner, the planner, the master and the dispatcher, with jobs, scheduled checks, the fleet manager, optional outside reviewers, the status page and Kaggle around them; the planner puts daily suggestions to the owner and sends the master its findings on the day's plan, what the owner approved, and a suggestion when a line of work has stalled; the master tells the dispatcher what to run, and the dispatcher passes on to the master only what needs a decision, in one bundle." width="65%"></p>

The master and the dispatcher are agents of the `autocode` plugin, which starts them on a schedule or when a
message arrives. The master plans, decides and submits. The dispatcher is optional: without one the master does
both parts. With one, the dispatcher handles the routine:

- **It passes on to the master only what needs it:** a safety or budget problem, a decision that holds up the
  next experiment, a confirmed result, or something it cannot handle.
- **It bundles what it passes on:** the master gets at most one message every five minutes, unless the project
  sets another interval. The message is short and in plain terms, and an urgent matter goes at once.
- **It runs the jobs:** it creates the project's autocode jobs, starts their runs and receives their results,
  and the master tells it in plain words what to run. A busy job may have several runs at once.
- **It starts every job from an agent file,** as the next section describes.
- **It keeps most of the wake-ups:** whatever checks on something or times something is the dispatcher's, and
  the master keeps only its own turns by the calendar.
- **It speaks for the project to the fleet manager,** where shared machines have one: it asks for machines,
  and takes and gives back what the project holds.
- **It takes the owner's orders within its part,** such as one about the jobs or the dashboard: it logs the
  owner's words, acts and tells the master.

The master writes to the owner for three things only: a question it may not decide itself, a new best public
score, and a confirmed research result.

The planner is the third main agent. It only advises, and the owner decides whether a project gets one:

- **It reviews the master's plan each morning.** It reads the plan as the master froze it, looks for what is
  wrong, unproven or missing, and sends the master its findings, which the master weighs.
- **It reviews the competition once a day** from the project's records and puts at most three suggestions to the
  owner, each with the reason, the expected effect, the cost and the risk.
- **The owner approves, rejects or discusses each suggestion.** An approved one goes to the master with the
  owner's answer, and the master decides how and when to carry it out.
- **It is where the owner talks about the direction of the project.** The master keeps its own three kinds of
  message to the owner.
- **By default it decides nothing and runs nothing.** Decisions stay with the owner, then with the master.
- **It writes to the master on its own in one case only:** when a line of work has stalled, its daily review
  sends the master one suggestion, which the master weighs.
- **It writes to the dispatcher only when the owner asks.**
- **On the owner's word it also steers.** It then checks the work every hour against the owner's aims, tells
  the master what to change, and decides which experiments are stopped, kept, limited or put first. Money,
  limits, models, anything public and teams stay with the owner, and the entries and final picks with the master.

## Agents as Files

Each agent's role is written down as a file in the project, so that it can be read, compared and changed
like any other file.

- **The three main agents each have a brief:** `master.agent.md`, `planner.agent.md` and `dispatcher.agent.md`.
  A brief says how the role is held in that project, in reasonable detail.
- **Each kind of job has a job agent,** a short brief of about 30 lines that says what the role owns, what it
  works from, what it returns and what it never does.
- **Every job starts from its job agent.** A run reads its role from that file and its task from a written
  brief, and ends by writing its result into a run record.
- **The briefs belong to the project.** A new project gets them ready-made and changes them as it learns.

| Job | Job agent | What it does |
|---|---|---|
| `build-large` | `build` | A large build: integration, fixes, a build that others depend on. |
| `build-small` | `build` | One small build or repair with a small spending cap. |
| `runner` | `runner` | One approved run on a machine: training, data collection, evaluation, timing. |
| `research` | `research` | One written question, answered before money is spent on it. |
| `review` | `review` | An independent technical check of one finished candidate. |
| `experiment-pdf` | `reports` | The owner's report of one experiment. |
| `plan-pdf` | `reports` | The research plan as a PDF. |
| `dashboard` | `dashboard` | A refresh of the project's status screen. |

The plugin names no model and no spending cap for a job: the owner and the master choose them.

## A Day in a Competition

The team runs on a few scheduled wake-ups: one every hour; one after Kaggle's daily reset, when the day's
submissions become available; one before it, to plan the next day; one in the owner's morning, for the review
of the plan; and one for each deadline. The hourly one is the dispatcher's, where there is one; the
others are the master's own turns. In between, jobs run experiments on the machines the project was
given. No machine sits idle without a written reason, and a problem holds up only the work that
depends on it.

### The Hourly Check

Once an hour one script reads everything that may have changed, in a single call and without changing
anything: the leaderboard, the public notebooks, the forum, our submissions, the account, the status page, the
agents' models, the spending against each limit, the research lines and the run records. It marks with `FLAG`
what needs a decision.

<p align="center"><img src="docs/hourly-check.png" alt="The hourly check in five steps: a script checks every hour, a quiet hour starts no agent, and otherwise the dispatcher handles routine items and sends the master only what needs a decision." width="65%"></p>

A flag that has not changed, and news that can wait, are held back. If the check itself cannot run, the agent
is started anyway, so a broken tool never looks like a quiet hour.

### Submitting an Entry

Every entry answers a question whose answer changes a decision: the daily allowance is a limit, not a target.
A submission cannot be taken back, so it goes through a few checks first, and the wrapper refuses a submission
made any other way.

<p align="center"><img src="docs/submit.png" alt="Submitting an entry in seven steps, with who acts at each, and what the submit tool refuses." width="65%"></p>

The submit tool refuses an entry whose record does not say what it is for, a news check that is old or not
confirmed, and a third try of the same idea after two that decided nothing. It never retries by itself.

### The Status Page

One page per project, `reports/status.pdf`, built from `reports/status.json`, which the master keeps up to
date. It opens with the research lines (last result, next result and when) and what is running where. Then
come our progress and the top teams' on the leaderboard, the plan, the spending, the machines and the open
questions. It is rebuilt at most every six hours, unless the project sets another interval.

### The Live Dashboard

`kaggle_dash.py <slug> --watch` shows what is going on as one screen of text in a terminal: each research line
with its ID, the runs at work on it, what is verified so far, what it waits on, and when its next real answer
is due. It is drawn from the status file and the run records alone, with no model call, and it redraws when
one of them changes.

### Picking Up After a Compaction

An agent that runs for days has its history shortened from time to time (a compaction), and must then find
out where the work stands. The plugin keeps that start small:

- **The notes are short:** the master keeps the current state in about 50 lines, and older detail goes to an
  archive.
- **One summary replaces a search:** `kaggle_resume.py <slug>` says in about twenty lines what changed since
  the notes were saved: what needs a decision, what is blocked, what is running and what has finished.
- **A checked result is relied on only while nothing under it has changed:** the master can pin a result it
  verified together with its evidence files, and the summary says whether each pin still holds.
- **Tool output stays small:** an agent asks a tool for what the step needs, and for more when correctness
  requires it.

None of this replaces a required check: an independent review, a permission and the checks before a launch or
a submission are made fresh each time.

## Research and Run Records

Today's best entry and the research that can close the gap to the goal are planned separately. From the first
week at least one **challenger** runs beside the day's entries: a line of work that differs from the current
best in its model, data or method. Where machines and budget allow, several research lines run at once.

The status file lists each line with its last real measurement and its next one, with a date. A real
measurement is a number from real data or the real scorer, not a build or a quick trial, and the hourly check
flags a line that goes too long without one. When research stalls there are four acceptable answers, and
writing a note is not one of them: a different experiment with new evidence, a longer run that is still making
progress, a named obstacle with its fix and date, or a recorded decision to stop.

Every run of a job or a script has a **run record**, a small file kept with `kaggle_runs.py`. A
run never waits for a reply: it writes its result into the record and goes on with the next approved step.
The record also says who ran it, on which model, when it really started, and when its first real measurement
came.

<p align="center"><img src="docs/run-record.png" alt="A run record: the life of a run from ready to done, failed or cancelled, and the three questions a finished record answers." width="65%"></p>

A finished record answers three questions, kept separate on purpose:

| Field | Question | Values |
|---|---|---|
| `ran` | Did the command run to its end? | `true`, `false` |
| `test` | Did its own check pass? | `pass`, `fail`, `none` |
| `launch` | May the step that depends on it start? | `allowed`, `held`, `n/a` |

A command that finished properly but whose check said no is `ran: true`, `test: fail`, `launch: held`. A
record needs attention when it failed, is held, brings a real result, waits for a decision, is past its
deadline or has sat ready too long: the dispatcher acts on it.

## The Phases of a Competition

<p align="center"><img src="docs/phases.png" alt="The six phases of a competition, from the first hour to the final picks, with the owner's steps marked." width="65%"></p>

## Tools

All in `shared/tools/`. None needs an install of its own: the wrapper installs Kaggle's client.

| Tool | What it does |
|---|---|
| `kaggle.py` | The wrapper: runs Kaggle's client at a fixed version in the project's own environment; refuses a direct submission, and a notebook upload whose run was not reserved first. |
| `kaggle_sdk.py` | Six reads the client lacks, such as a whole forum topic and submissions with Kaggle's error text. |
| `kaggle_lb.py` | Leaderboard history: each read is saved, so every team's progress over time can be seen. |
| `kaggle_forum.py` | Forum watch: reads new and changed topics in full and marks the new comments. |
| `kaggle_share.py` | Divides one account's sessions and weekly GPU hours between projects. |
| `kaggle_presubmit.py` | What is new since the last look: posts by the hosts, notebooks, leaderboard moves. |
| `kaggle_submit.py` | Submits an entry: checks its record first, submits once, saves the outcome. |
| `kaggle_watch.py` | Waits for one submission's score, in the background. |
| `kaggle_hourly.py`, `kaggle_hourly_check.sh` | The hourly check and its close, and the small script the hourly wake-up calls. |
| `kaggle_runs.py` | Run records: creates and lists them, and reports the ones that need attention. |
| `kaggle_status.py` | Builds the status page from the status file and live figures. |
| `kaggle_dash.py` | Draws the live dashboard in a terminal from the status file and the run records. |
| `kaggle_resume.py` | Tells an agent where the work stands after a compaction: what changed since its notes were saved, and whether the results it pinned still hold. |
| `kaggle_jobs.py` | Keeps the project's autocode jobs as files, with how many runs of each may work at once, and creates one from a template. |
| `kaggle_scout.py` | Lists the open competitions, with a first look at one. |
| `kaggle_output.py` | Fetches named files from a very large notebook output. |

## Skills

The instruction files the agents read.

| Skill | When it is read |
|---|---|
| [`kaggle.rule.md`](shared/kaggle.rule.md) | Always: the fixed rules and the owner's standing directions. |
| [`how-to-kaggle`](shared/how-to-kaggle.skill.md) | At the start of a session and of a phase: the playbook. |
| `kaggle-kind-*` (simulation, tabular, llm-agents, ranking) | Once the kind of contest is known. |
| [`kaggle-kernels`](shared/kaggle-kernels.skill.md) | Before building a submission. |
| [`kaggle-cli`](shared/kaggle-cli.skill.md) | For any Kaggle command: the wrapper and sign-in. |
| [`kaggle-checks`](shared/kaggle-checks.skill.md) | Around a submission and every hour, for the status page, and after a compaction. |
| [`kaggle-dispatcher`](shared/kaggle-dispatcher.skill.md) | For the dispatcher (its jobs and the agent files they start from, its wake-ups and messages) and the run records. |
| [`kaggle-planner`](shared/kaggle-planner.skill.md) | For the planner: its morning review of the plan, its daily review, its suggestions to the owner, and how it is set up. |
| [`kaggle-leaderboard`](shared/kaggle-leaderboard.skill.md) | To follow the leaderboard and the notebooks' scores. |
| [`kaggle-discussions`](shared/kaggle-discussions.skill.md) | To watch the forum. |
| [`kaggle-sharing`](shared/kaggle-sharing.skill.md) | Before a notebook run: reserving the account's sessions. |
| [`kaggle-reviews`](shared/kaggle-reviews.skill.md) | For the daily review of the plan and the strategy review. |
| [`kaggle-scout`](shared/kaggle-scout.skill.md) | When choosing the next competition. |

## Settings

A project's settings, all optional: `<pack>/.memory/config.json`, with `<pack>/defaults.json` as the fallback.

| Key | Default | Meaning |
|---|---|---|
| `kaggle.dispatcher` | none | The dispatcher's agent ID, such as `team:dispatcher`. |
| `kaggle.dispatcher_bundle_minutes` | 5 | The least minutes between two messages from the dispatcher to the master. |
| `kaggle.planner` | none | The planner's agent ID, such as `team:planner`. |
| `kaggle.planner_steers` | false | Whether the planner also steers: an hourly check, corrections to the master, and its decision on which experiments go on. |
| `kaggle.stall_after` | 10 | The candidates in a row not kept on one line of research after which it gets a written review and a new direction. |
| `kaggle.master_effort`, `kaggle.dispatcher_effort` | none | The effort each agent is expected to run at. |
| `kaggle.allowed_models` | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-*` | The models an agent may run on without a flag. |
| `kaggle.review.pool` | none | Outside reviewers of the daily plan and their models, where the owner wants them beside the planner. |
| `kaggle.job_models` | none | The model each job is expected to run on; a run on another is flagged. |
| `kaggle.dash_size` | the terminal's | The live dashboard's width and height, such as `150x100`. |
| `kaggle.inbox_research` | true | Confirmed research results are sent to the owner. |
| `kaggle.status_min_hours` | 6 | The least hours between two builds of the status page. |
| `kaggle.status_plan_days` | 3 | How many days of plan items the page lists in full. |
| `kaggle.research_measure_days` | 3 | A research line this long without a measurement is flagged. |
| `kaggle.run_ready_minutes` | 30 | A run ready this long and not started needs attention. |
| `kaggle.card_max_bytes`, `kaggle.context_max_lines`, `kaggle.instructions_max_kb` | 6000, 60, 80 | A larger card, `context.md` or `instructions.md` is flagged. |
| `ai.daily_budget_usd`, `ai.provider_budgets_usd` | none | The daily AI limit, in total and per provider. |
| `brev.daily_limit_usd` | none | The daily limit for rented cloud GPUs. |

Ten more keys tune the hourly check, each with a default: when stalled research is flagged
(`kaggle.challenger_by_days`, `kaggle.own_stall_days`, `kaggle.evidence_days`, `kaggle.freeze_days`,
`kaggle.stall_tell_days`) and what starts an agent or is flagged (`kaggle.wake_on`, `kaggle.wake_line_move`,
`kaggle.board_jump`, `kaggle.flag_repeat_hours`, `kaggle.peer_silent_minutes`). The `kaggle-checks` skill
explains them.

## What Stays With the Owner

- **Every change on Kaggle** waits for the owner's approval of the exact command, or runs under an approval
  given in advance: a submission, a notebook upload, a dataset or model version, a delete.
- **Steps that only the website offers** are the owner's: accepting a competition's rules, phone verification,
  teams, the final picks, forum posts and writeups.
- **Credentials** stay private: agents never print, copy or commit the Kaggle login.
- **Limits** are set by the owner: the budgets above. Within them agents act without asking.
- **The goal, the models and effort the agents run on, and plugin updates** are the owner's to decide.

The whole list is in `kaggle.rule.md`.

## Install and Requirements

- **The plugin needs** `python3`, `uv` and the `autocode` plugin (OpenCode 2.3.0 or later, connected to an
  autocode server; several runs of one job at once need autocode 1.6.0 or later, an agent's job list shows
  them from 1.6.2, and an agent sets a job from its file with 1.6.7 or later). Optional plugins are `reporting` (the status page as a PDF), `resource-sharing` (shared
  machines), `nvidia-brev` (cloud GPUs) and `browserctl` (forum pages the client cannot list).
- **For a new competition,** use `create-project` with the type `kaggle:competition`
  ([`competition.project.md`](competition.project.md)).
- **For an existing project,** say "install plugin kaggle to `<project>`" (a copy) or "link plugin kaggle to
  `<project>`". For an ad-hoc task, add `kaggle` to its `Plugins:` line.
- **Sign in once per machine:** run the wrapper with `auth login`.
- **Call the wrapper** from the project root or the task folder: `python3
  <pack>/plugins/kaggle/tools/kaggle.py <args>` in a copied install, `python3
  <solaris>/plugins/kaggle/shared/tools/kaggle.py <args>` in a linked one or a task.

The first Kaggle call installs the client into the project's `.venv-kaggle/`: `kaggle==2.2.4`,
`kagglesdk==0.1.37` and `six==1.17.0`, at exactly these versions, so every project runs the same tested
client. Kaggle's own skill in `shared/kaggle-cli/` (Apache-2.0, unmodified) is from the same release. For a
newer release, change `PIN`, `SDK_PIN` and `SIX_PIN` in `shared/tools/kaggle.py`, follow that folder's
`UPSTREAM.md`, and test through the wrapper.

## Files

```text
plugins/kaggle/
  manifest.json, revisions.json   the plugin's description and file versions
  competition.project.md          the kaggle:competition project type
  project-types/competition/      the files that type copies into a new project
  shared/                         what a project gets: the rule, the skills, and
    tools/  jobs/  kaggle-cli/    the tools, job templates and Kaggle's own skill
  docs/                           the pictures of this page and the script that draws them
  migrations/                     what a project does when the plugin's version changes
```

## Changelog

See [`CHANGELOG.md`](CHANGELOG.md).
