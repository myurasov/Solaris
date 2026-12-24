# kaggle - Changelog <!-- omit in toc -->

What each version of the plugin changed, newest first. The steps a project takes for a version are in
[`migrations/`](migrations/).

- 0.23.1: `kaggle_jobs.py show NAME --tool` names the variant, the OpenCode agent, `keep_session` and `max_runs`
  every time (`default`, `default`, false and 1 where the job's file names none). An agent's `job_set` on a job
  that exists changes only the settings it is given from autocode 1.6.7 on, so a file that dropped an effort,
  turned `keep_session` off or went back to one run at a time no longer changed the server's job. `apply` is
  unchanged: the owner's command line replaces the whole job. The dispatcher skill says that the owner's edit
  of a job stands: the owner's values go into the job's file, and a `job_set` refused with `job_changed` is not
  sent again as it was. An agent sets a job from its file with autocode 1.6.7 or later. No step for a project
  beyond the update.
- 0.23.0: a round of smaller changes. The tie-break (the rule's OD52): when unsure, the option that moves the
  project toward its goal faster, where it said "the public board"; the goal is the owner's answer when the
  project was made, by default a place that holds on the private board. The card's seed and the Strategy Review
  follow. The playbook: Validation opens with the proof that a local test can decide (the unchanged base, a
  known gain, shuffled inputs, the board's order, the smallest difference it resolves, a blind part split off
  before any generated data); a short test is read at the scorer's full length; the baseline, the own model and
  the blend are compared apart at the scorer's runtime; the final picks are proposed as a pair; an own line
  that trails the best public base is tested small before it grows; a phase's closing conclusion answers as if
  the competition ended today, and a post-mortem closes the competition. The ranking kind skill: cached
  out-of-fold candidates, coverage and ordering worked on apart. The dispatcher skill says what a wake check's
  exit means. Tools: the hourly check no longer fails on an `"owner.timezone"` that is no zone name (this
  machine's zone is used); `kaggle_resume.py` says `No records for "<slug>" under __data/kaggle: check the
  slug.` where a mistyped slug got "Nothing is open.". The acceptance runbook checks a job made from a standard
  template, and the templates in a pack's copy. Steps for a project: `migrations/0.23.0.md`.
- 0.22.1: the placeholder for the competition's slug in the eight job templates is `{{COMPETITION}}` (`--set
  COMPETITION=<slug>`), no longer `{{SLUG}}`. A copy of the plugin into a project's pack fills `{{SLUG}}` with
  the project's own name, so a job made from a copied template named the wrong competition in its `start` and
  `done` calls. A test now refuses any shared file that uses a placeholder such a copy fills. No step for a
  project beyond the update: no job file made from the 0.22.0 templates is known.
- 0.22.0: agents as files (the rule's OD65). Each of the three main agents has its brief in the pack
  (`master.agent.md`, `planner.agent.md`, `dispatcher.agent.md`; the planner's and the dispatcher's in
  reasonable detail, their skills the general brief), and each kind of job has a compact job agent,
  `<pack>/jobs/<name>.agent.md`: build, runner, research, review, reports, dashboard. Every job's prompt starts
  with "Act as `<pack>/jobs/<agent>.agent.md`". The project type seeds the eight briefs (its roles are now
  `planner` and `dispatcher`; the `worker` and `reviewer` briefs are gone), asks whether to start the planner
  (default yes), and asks for outside reviewers only as an addition (default no). New job templates for the
  standard set (`build-large`, `build-small`, `runner`, `research`, `review`, `experiment-pdf`, `plan-pdf`,
  `dashboard`), with no model and no cap named: `kaggle_jobs.py new` takes the model from
  `"kaggle.job_models"` or `--set MODEL=`, the cap from `--set RUN_USD=`; `kaggle_jobs.py list` names a job
  that starts from no agent file or from a missing one. The planner reviews the master's frozen plan each
  morning (the `kaggle-planner` skill's new section The Morning Plan Review; the rule's OD61 and OD64);
  reviewers from other vendors run on the plan only where the owner asks for them. Steps for a project:
  `migrations/0.22.0.md`.
- 0.21.0: a planner that steers, on the owner's word for a project (`"kaggle.planner_steers"`; the rule's OD64,
  the `kaggle-planner` skill's new section Steering). It asks the master once an hour for its progress, holds
  the work against the owner's aims (the day's entries used, ideas verified fast, every opportunity by
  priority with small combinable gains kept, no idle machine, hopeless experiments stopped early), tells the
  master directly what to change, and decides which experiment is stopped, kept, limited or put first; the
  owner hears of each correction afterwards. Money, limits, rules, models, anything public and teams stay the
  owner's, and the science inside an experiment, the entries and the picks the master's. Without the setting
  the planner advises as before. Text only, no tool changed. Steps for a project: `migrations/0.21.0.md`.
- 0.20.0: ways of testing and of running research, in the playbook and in the kind skill for agent competitions;
  no tool changed. Validation: a candidate is decided on runs that did not select it, and a new best is measured
  again before it becomes the bar; what makes a measurement void is fixed before its score is read and applied in
  code; a decision takes every valid run of a candidate; changes that each fell just short may be tested
  together. Research: a losing streak on a line (`"kaggle.stall_after"` candidates in a row not kept, 10 by
  default) calls for a written review and a new direction, never for a stop by count. Agent competitions: a wide
  local task set with a closed part, changes read by kind of task, a table of failure kinds, and reply time as a
  line of work of its own that an unattended job can search. The planner may send the master one suggestion at a
  review for a line that has stalled (the rule's OD64). Steps for a project: `migrations/0.20.0.md`.
- 0.19.0: a planner (the rule's OD64), an optional third agent of a project that plans and advises and decides
  nothing. Once a day it reviews how the competition goes, from the project's records, and puts at most three
  suggestions to the owner for approval; an approved one goes to the master with the owner's answer, and the
  master decides how and when it is carried out. It is the owner's point of contact for the direction of the
  project, starts no exchange with the master, and writes to the dispatcher only when the owner asks. Its brief
  is the new `kaggle-planner` skill, and its agent ID is the pack's `"kaggle.planner"`. A project gets a planner
  only on the owner's word. Steps for a project: `migrations/0.19.0.md`.
- 0.18.1: `kaggle_resume.py pin` takes evidence under a top-level link the pack declares (`"linked_roots"` in
  `<pack>/housekeeping.json`: a `__data` or `__out` kept on another drive), which it refused as outside the
  project. A pin remembers where such a link pointed, and no longer holds when the link points elsewhere or a
  folder on the way to a pinned file was swapped for a link.
- 0.18.0: a small start after a compaction (the rule's OD63). The notes, `context.md`, hold the current state in
  about 50 lines, with older detail in an archive, and the hourly check `pack` flags them over 60 lines (it was
  200). The first turn after a compaction reads the card, the notes, the messages that wait and one resume
  summary: the new `kaggle_resume.py` says in about twenty lines what changed in the run records and the
  research lines since the checkpoint the master saved with its notes: what needs a decision, what is blocked,
  what runs and what ended. A result the master verified itself can be pinned with its evidence files, and the
  summary says whether each pin still holds; a pin never stands for a check that is required each time. A tool
  is asked for what the step needs, about 1,000 tokens a call. A new competition's default goal is a gold place
  that holds on the private board. The dispatcher reads each job's runs at a time and how many run now in its
  own job list (autocode 1.6.2). Steps for a project: `migrations/0.18.0.md`.
- 0.17.0: a live dashboard, `kaggle_dash.py`: one screen of text drawn from the research lines and the run
  records with no model call, redrawn when a file changes, each track with its ID and the time its next real
  answer is due. Run records say who ran them (`run`, `model`, `effort`, filled in when a job's run calls
  `start`), what an open run is doing (`phase`), whether it uses up what it runs on (`once`) and when the first
  real measurement came; `show` prints one as a receipt. With `kaggle.job_models` the hourly pass checks the
  model of today's job runs (`jobs`). The dispatcher takes the owner's orders inside its part and logs his
  words; fewer things count as urgent (never a start, an unchanged status or a time that holds); a message's
  item carries the path of the run's record; a `once` run is never started again by itself; a run's brief is a
  file with a fixed list. The playbook gains three points: build only what the task needs (YAGNI, switched on
  for a Kaggle project), machines and devices chosen at launch, a new method started from a published setup
  that is proven. Steps for a project: `migrations/0.17.0.md`.
- 0.16.0: in a project with a dispatcher the autocode jobs and most wakes are the dispatcher's. It sets every
  job, starts every run and gets every result; the master sets no job and starts no run, says in plain words what
  to run, and gets the result in the dispatcher's next message. A job keeps the model and the cap of the master's
  plan, and a new kind of job is the master's word. The dispatcher also sets, changes and cancels the wakes; the
  master keeps its idle guard, its `stamp` and its own turns by the calendar, and asks in plain words for anything
  else that is timed. With autocode 1.6.0 a busy job gets more runs at a time (`max_runs`) instead of a second
  job under another name, and `kaggle_jobs.py` knows the field (job files, `show --tool`, `apply`, `backup`,
  `list`). The `kaggle-dispatcher` skill has the sections The Jobs and The Wakes and hands both over in Setting
  It Up; OD60 and OD62 say so; the `kaggle-reviews` skill and the playbook say who sets and starts a review job.
  The README and its pictures show the dispatcher's part as it is now; the pictures are shown at 65% of the
  page's width, and their smallest text is a quarter larger. A project with a dispatcher moves its jobs and
  wakes once: `migrations/0.16.0.md`.
- 0.15.0: the dispatcher bundles what it sends to the master: at most one message every
  `kaggle.dispatcher_bundle_minutes` minutes (default 5), with what is not urgent held in its notes and sent at a
  one-time `bundle` wake; a safety or budget issue, a lease, a lock or a running job about to be lost, and what
  the master or the owner waits for go at once. Its messages are compact and in the master's terms: a plain name,
  the decision or the result with its number, what waits on it and the suggested next step, with run IDs, job
  names, hosts and commands left in the run records. The dispatcher also speaks for the project to the fleet or
  host manager (machines, leases, claims, locks, a request to yield). OD60 says both. The README shows its
  pictures at half the page's width. A project's dispatcher reads its skill again; no other steps.
- 0.14.2: the dispatcher's compaction follows autocode's own settings (`agent.compact_at`, the owner's). The
  `kaggle-dispatcher` skill no longer names a size at which the dispatcher compacts itself. No project steps.
- 0.14.1: the README is rewritten for a first reader: what the plugin is, how the team works, a day in a
  competition, research and run records, the phases, then the tools, the skills and the settings as short
  tables, what stays with the owner, and how to install it. Its five pictures are PNG files drawn by
  `docs/make_diagrams.py`. The changelog moved out of the README into this file. No tool, rule or skill
  changed, and a project has no steps.
- 0.14.0: a dispatcher beside the master, and research that keeps moving. The rule gains OD60: a
  project runs a second autocode agent, the dispatcher, with a short history. It takes the `hourly` wake with its
  check and the hour-close, the results of routine jobs and other agents' messages, settles the routine, builds
  the status page, and wakes the master only for an exception: a safety or budget issue, a decision that blocks
  the next experiment, a verified result, or what it cannot settle. The new `kaggle-dispatcher.skill.md` is its
  brief and the master's how-to; `kaggle.dispatcher` names the agent, and a pack without that key works as
  before. The master keeps a `stamp` wake, `kaggle_hourly.py <slug> --stamp`, which writes its model, effort and
  spend to `hourly/master.json` for the dispatcher's pass and never wakes it. Run records: the new
  `tools/kaggle_runs.py` keeps one JSON file per run of a job, a worker or a script under
  `__data/kaggle/<slug>/runs/` (`new`, `start`, `wait`, `result`, `done`, `cancel`, `set`, `list`, `check`,
  `ack`), with three fields kept apart: did it run (`ran`), did its own check pass (`test`), may the next step
  launch (`launch`). Its `check` prints the exceptions and is fit to be a wake's check; a worker saves its result
  in its record and never waits for a reply. Research lines: the status JSON's `research` block gains `lines`,
  each line with its last real measurement and its next one with a date. The hourly pass gains three lines:
  `lines` (a line with no real measurement for `kaggle.research_measure_days` days, a next measurement that is
  overdue, a line that waits and does not say on what, a challenger blocked in most passes of the last two days),
  `runs` (the open run records and their exceptions, with `kaggle.run_ready_minutes`) and `pack` (the card,
  `context.md` and `instructions.md` against `kaggle.card_max_bytes`, `kaggle.context_max_lines` and
  `kaggle.instructions_max_kb`). The status page is built at most every `kaggle.status_min_hours` hours (default
  6): the `status` check and `--close` hold a rebuild until then, and `--close --rebuild` forces one. The page
  opens with a Research table, a "What runs where" table from the open run records and a "Next entry" line (the
  JSON's `next_entry`), and a layout check that no variant passes is a warning with the PDF written, not a failed
  build. The `spend` line adds the spend by what started the turn and, with `ai.provider_budgets_usd`, each
  provider against its limit; with a dispatcher the `agents` and `spend` lines show both agents, and
  `kaggle.dispatcher_effort` checks the dispatcher's effort. Smaller: a peer that is closed or parked (silent for
  over 24 hours, or past its deadline) is said, not flagged; a model ID written with a dot matches the allowed
  list's dash; the gap line shows the best single step, not a sum. The rule gains OD58 (every granted machine
  carries useful work), OD59 (a blocker holds only the work that depends on it), OD61 (bounded reviews) and OD62
  (a second job of the same kind on the agent's own initiative), and amends OD01, OD06, OD11, OD41, OD54, OD55 (a
  verified research result is the third thing told to the owner; `kaggle.inbox_research` turns it off) and OD57
  (at least one challenger, and several research lines where hardware and budget allow). Steps:
  `migrations/0.14.0.md`.
- 0.13.1: the research check counts a remedy date as moved only with no new evidence since the pass that first
  saw the earlier date, as it does for a milestone. In 0.13.0 two passes that each found a blocked challenger
  counted a later date as pushed, though another challenger had run and blocked between them: a false stall on
  one project's first day. A count kept by 0.13.0 is dropped at the next pass. No project steps.
- 0.13.0: no circling (the rule's OD57). One project kept its daily schedule and still went in circles: its stall
  flag was told over 20 times and closed each time by a planning note, and 54 of its last 100 entries were unchanged
  resends. The hourly check `research` reads a `research` block in the status JSON (the target, the largest
  error the current best cannot fix, one independent challenger, the last decision, a freeze) in place of the
  `own-line` flag, and a stall has four answers: a different experiment with new evidence, a healthy longer run,
  a named blocker with its remedy, a recorded freeze. The gated submit wants each record's `kind`, `question`
  and `decides`, and stops an experiment after two inconclusive entries of its `mechanism`. The daily allowance
  is a ceiling, and after a compaction the master reads only the card and `context.md` (the reload took about
  40% of one master's working room). Steps: `migrations/0.13.0.md`.
- 0.12.1: a new master's suggested agent ID carries the Solaris agent-ID prefix: `<prefix>:kaggle:<short
  name>:master`, where `<prefix>` is what `solaris.tools.config get autocode.id_prefix` prints (none: `kaggle:<short
  name>:master`, as before), in the project type's master section and start prompt and in the overlay's Autocode
  section. A test of the hourly pass's stall flag no longer fails late in the evening. No project steps.
- 0.12.0: no proxy models. The rule gains OD56: a task for another model is an autocode job or subagent set
  directly on that model, so that autocode counts and caps its cost. The template `jobs/plan-review.json` is
  now a job on the reviewer's own model, `fire-only`, started by the master with the package folder as the
  run's text; it writes `review-<name>.md` into the package. `kaggle_jobs.py new` fills the model and variant
  from `"kaggle.review.pool"`. `kaggle_review.py`, the sandboxed runner, is retired to a stub; its sandbox goes
  with it: the job's prompt, `run_usd`, `timeout` and a `git status` check guard a review. The package has no
  `READY`, and the runner's other `kaggle.review.*` settings are no longer read. Steps: `migrations/0.12.0.md`.
- 0.11.4: fewer woken hours. With hosts named in `presubmit/config.json`, the hourly check holds a new forum
  topic as it holds new comments: a named host's topic still wakes through the review line's flag, the others
  are printed at the next wake. `"topics"` joins the `kaggle.wake_on` kinds for a pack that wants every new
  topic to wake; without hosts named a new topic wakes as before and says why. The check also holds the two
  status flags that the hour-close's rebuild cures (the status JSON changed after the last build; the page was
  built before the newest score landed), as it held the page that is only old: `"status"` in `kaggle.wake_on`
  wakes for all three, and a flag joined with the git hint still wakes. The competition overlay's `.gitignore`
  names `__data` and `__out` as plain names too, since a folder pattern does not match a link (Setup Step 2
  says how to check it). No project steps.
- 0.11.3: what three days of two running masters showed. The rule gains OD55: a master writes to the owner only
  for what it cannot decide itself and for a new best public score; everything routine stays in the project's
  records. With it, the hourly pass's STATUS block is "for the hour's log" (it was "to paste into the status
  message", which masters sent to the owner each woken hour), the strategy review records its result, calls the
  owner has not reserved are logged, not announced, and the heads-up before a write to Kaggle goes into the log.
  `kaggle_hourly.py` holds a medal line's move when our team stands above that line before and after it (the
  news ends `; below our #<rank>`); `"lines"` joins the `kaggle.wake_on` kinds for a pack that wants every move
  to wake. A fresh board snapshot that cannot be read counts as unreliable, where the pass would have stopped
  with an error. The rule's model line (OD07) says that the owner may name another model for a session or a job
  (it goes into `kaggle.allowed_models`) and that a model is launched by its full ID through the endpoint the
  owner chose. The competition project type asks for a data root on another drive (`data-root`): `__data` and
  `__out` become links, listed under `linked_roots`. No project steps: a master whose wake texts or
  instructions still send the owner routine messages changes them under OD55.
- 0.11.2: three small changes. `kaggle_forum.py check` reads a pending topic through the gateway again only when
  it has no usable saved copy or its saved copy holds another comment count than the listing shows; before, every
  topic that was not yet shown and committed was read again at each hourly pass. One line counts the topics left
  alone (`N pending topics not read again: ...`), and `fetch <slug>` still reads them all. `kaggle_presubmit.py`
  reads a board on which no team has a score yet as empty (`BOARD: empty: no team has a score yet; no ranks`), as
  the hourly pass does: it was `BOARD: not read (... the read was unreliable)` with the `read failed` trigger, so
  the check asked for a review every time; a read without a row after a board with teams is passed by with a note
  that gives that reason. The rule's model line (OD07) no longer carries "Never Fable 5 or 5.1 unless the owner
  asks": the models it names by job are unchanged. No project steps.
- 0.11.1: `kaggle_review.py` takes a package folder or a file under a `__data` or `__out` that the project keeps
  on another drive and links into its root, when `<pack>/housekeeping.json` lists the name under `linked_roots`
  (the housekeeping tool's rule); a link that is not listed is refused as before, and the refusal says what to
  list. No project steps beyond listing the links.
- 0.11.0: a Kaggle project's master runs only as an autocode agent, and the plugin now requires the `autocode`
  plugin (`dependencies.required`; the `kaggle:competition` type attaches kaggle, autocode and reporting). The
  hourly pass is the check of the master's `hourly` wake, given to the wake as the guard `sh
  <pack>/plugins/kaggle/tools/kaggle_hourly_check.sh <slug>`: it runs `kaggle_hourly.py <slug> --check`, which
  makes one pass per UTC hour with a receipt (`hourly/<YYYYMMDDTHH>Z.json`), and lets exit 1 through only for a
  verified quiet pass, so that hour takes no turn and a tool that cannot start never reads as a quiet hour; a wake
  prints the reasons, the receipt's path and the next step, and whatever fails wakes too. A wake that is not
  closed wakes again every hour until it is. News that can wait (our rank inside its medal zone, the top teams
  changing places, with hosts named in `presubmit/config.json` the comments that are not a named host's, public
  notebooks below our best, a page that is only old) is held for the next wake and the hour-close; until the pack
  names its hosts, every new comment in a known topic wakes. `kaggle.wake_on`, `kaggle.wake_line_move` (default:
  any move; a board over 1,000 teams needs a value) and `kaggle.board_jump` tune it. A submissions list that comes
  back empty after a pass that listed some is a failed read, and a flag is compared without its dollar amounts.
  `--close` is the hour-close of the woken turn: the status page rebuilt offline under
  `hourly/status-render.lock` (the build's output in `hourly/status-build.log`), every receipt since the last
  close marked handled, their reasons and all held news printed in full, then the STATUS block. The plain pass
  takes the check's lock. The `agents` and `spend` lines read `autocode me --json` (the master's model, effort
  and spend today) and `peers` each peer's guard check, interaction log and hourly receipts; the `alerts` line,
  the hook runs, `clock.json` and `solaris.tools.ai_spend` are gone from the pass, `ai_spend` from the status
  page too, and the workers' models are no longer read. New tools: `kaggle_watch.py` waits for one
  submission's score as a watched job of the autocode guard (exit 0 scored, 3 errored, 4 still pending at the
  limit, 5 not listed); `kaggle_review.py` runs one outside reviewer
  through OpenCode 2, sandboxed and read-only on copies outside every repository, with an OpenCode home of its
  own for the run that is removed afterwards, on the session's own provider key (never printed or written by the
  runner; a key gate before a model's first call), with a time limit and a step limit (`kaggle.review.max_steps`)
  and one cost-ledger line per run; `kaggle_jobs.py` keeps autocode job definitions as `<pack>/jobs/<name>.json`
  (`list`, `backup`, `apply`, `show --tool`, `new --template`), with the template `jobs/plan-review.json` (one
  `review-<name>` job per reviewer, its own session on a cheap `JOB_MODEL`); `kaggle_scout.py` lists the open
  competitions and gives a first look at one. New skills: `kaggle-reviews` (the daily plan review, the reviewer
  pool, review jobs, the strategy review) and `kaggle-scout`. Fixes to the existing tools: the leaderboard walk
  stops at a page that brings no new team and at a cap (`--max-pages N` on `kaggle_lb.py snapshot` and `show` and
  on `kaggle_presubmit.py`; else the pages the most teams of any saved snapshot fill, plus 5); a snapshot in
  which a whole page repeated, 3 or more rows came twice or far too many pages were read is saved as
  `unreliable` and passed by every reader, the pre-submit check, the hourly pass and the status page, while
  fewer rows that came twice are the board moving and are saved as `moved`; `kaggle.py --sdk kernel
  <owner/slug>` prints a kernel's current version and the md5
  of its source, to pin a fork to the version that was vetted; `kaggle_submit.py --landed <ref>` records an
  unclear attempt that the submissions list shows, and a failed or empty submissions read decides nothing; the
  forum's `show` and the pre-submit check say `host mark: unknown` where no post carries an author type, which is
  not "no host posted"; the status page reads the newest 100 submissions, never draws an unreliable board,
  shows the AI spend of the autocode agent (`autocode me --json`), in an offline build takes the day's slots,
  the latest and the best submission and the GPU week from the newest hourly receipt under two hours old, and
  for a half-empty page tries shorter charts, then a shorter schedule, then a shorter lineage, naming what still
  moved; `kaggle_watch.py --message` takes the newest submission with the description; the gateway installs a
  pinned `six==1.17.0` beside the pinned CLI (each `.venv-kaggle` is rebuilt once) and finds uv in
  `~/.local/bin` or `~/.cargo/bin` when PATH lacks it. The rule retires OD03 (a master turn at least every 55
  minutes for a warm prompt cache: measured, the cache lived 5 minutes, and a wake check that skips quiet hours
  saves more), says workers run at the master's effort and never above it, and reserves `ODnn` numbers for the
  plugin: a project numbers its own directions `L01`, `L02`, .... The playbook core waits for scores with a
  watched job, runs outside reviews through the plugin's runner on the session's own key, and treats workers as
  background subagents; the agent and LLM kind skill adds that a per-task time limit may not stop a blocking tool
  call. The `kaggle:competition` type writes a schedule the master's wakes are set from (checked with the
  autocode plugin's `wakes.py`) and hands the owner the prompt that starts the master in OpenCode 2. Project
  steps, carried out by the project's own master session: `migrations/0.11.0.md`.
- 0.10.0: the hourly pass and the status page answer the owner's usual questions, and a flag that has not changed no
  longer repeats every hour. The STATUS block gains `outlook` (the nearest expected best score and rank still ahead
  and the final one, each a range with its basis), `progress` (the newest best; how many of the last 10 new bests were
  own work or public material, with their summed gains; the newest own gain and its age) and `tracks` (each running
  work track with its last gain), and `compute` gives each machine's health and GPU busy share, bad and warn first.
  New flags: `alerts` (this project's session alerts: a turn that ended with no wake-up armed, a safety-classifier
  stop), `peers` (the master of a project this one shares machines with looks stopped: told to the owner, never to
  that master), `plugins` (an attached plugin older than the checkout's), `own-line` (no own-work gain for
  `kaggle.own_stall_days` days, default 3) and `settings` (a setting that is not a number). A flag whose text has not
  changed prints in full at most every `kaggle.flag_repeat_hours` hours (default 6) and reads `(unchanged)` in
  between; exit 10 now means a flag printed in full, and a pass with only held flags prints `FLAGS: none new` and
  exits 0. The `subs` flag carries Kaggle's error text for each errored submission, read through the gateway's new
  `--sdk submissions <slug>`; `--sdk dataset <owner/slug>` lists a dataset's version numbers, which the CLI does not
  show. A submit Kaggle refuses with HTTP 400, 401, 403, 404 or 429 (one pending entry, say) is named by the gateway
  from the response body and recorded by `kaggle_submit.py` as `refused`, exit 5 (`REFUSED BY KAGGLE: <reason>`); the
  next `--go` needs no `--checked`. The discussions watch's `show` says when its listing is over 10 minutes old, not
  yet diffed or missing; the topic read carries a `host` flag (`[host]` in `show`; badged hosts count in the
  pre-submit check, with a WARNING for one `hosts` lacks), empty until the pinned SDK carries the author type. The
  status page shows the status JSON's optional `outlook`, `lineage` (each new best marked `own` or `public`, with an
  optional `date`) and `tracks` under Current State and a Machine Health table under Resources from resource-sharing's
  health file (its 0.4.0, `hosthealth.py --write`), and lists in full only the plan items of the last
  `kaggle.status_plan_days` days (default 3), undated ones and every older item not closed, the rest counted per day,
  then per week. The rule adds OD52 (when unsure, the option that moves the public board faster), OD54 (answer the
  owner first, in about 100 words) and keeps model text (agent prompts, model outputs, trajectories, long third-party
  text) out of the main session, where it can bring a safety-classifier stop only the owner clears. The playbook core
  adds OD46 (never lose a day's slot to a pending entry: retry a refusal at every check until the reset), the status
  fields to keep current, worker briefs that pass the model and keep each wait to about 270 seconds a call, "doing X
  at T unless you object", a recheck after a stretch on a fallback model, an own line kept moving, host health by
  file, and re-creatable data pruned without asking (logged; raw traces and submissions kept). The agent and LLM kind
  skill adds zero-weight adapter controls, planning under a one-pending-entry limit, and model text kept in workers
  and counting scripts. The `kaggle:competition` type writes the hard-rules card `<pack>/card.md`, has the master run
  its clock with `--cap 55` in a Claude Code interactive session, and seeds the three status fields empty. The clock
  heartbeat, the session alerts, `--cap 55` and the card's reload come with Solaris 0.45.0; on an older checkout
  `alerts` prints nothing and `peers` flags nothing. Project steps: `migrations/0.10.0.md`.
- 0.9.1: a second pass over the playbook core makes it shorter without dropping a rule (50 KB, from 58.6;
  77 KB before 0.8.0): six sections rewritten tighter, repeats of the always-on rule replaced by pointers, the
  two facts-sheet lists merged, and two lessons moved where they apply (GPU numerics to the agent and LLM kind
  skill; checking a repair with real GPU work to the resource-sharing plugin, with the rule kept in the core);
  Pitfalls entries and repeated lines that Validation or Daily Submission Discipline already carry became pointers,
  and the Quick Start notes that the `kaggle:competition` project type runs much of the first hour.
- 0.9.0: the `kaggle:competition` project type (`competition.project.md` and its overlay
  `project-types/competition/`): `create-project` asks nine questions and runs thirteen Setup Steps that leave a
  new competition project ready to compete. The manifest declares its optional dependencies (reporting,
  resource-sharing, nvidia-brev, browserctl), which `install-plugin` now offers. The playbook's general
  agent-team practices moved into the pack templates (Solaris 0.44.0); the playbook core is 58 KB (77 KB before
  0.8.0) and points to them.
- 0.8.1: the STATUS block's compute field also counts the machines other projects share with this one
  (resource-sharing's seen list, as of the last `shared --ack`) with their nearest planned end, so a project that only
  borrows machines no longer shows "0 machines".
- 0.8.0: the playbook splits into a core read every session (77 KB down to 64 KB), four kind skills
  (`kaggle-kind-simulation`, `-tabular`, `-llm-agents`, `-ranking`) read once the facts sheet records the contest's
  kind, and `kaggle-kernels` read before building a submission; lease upkeep moves to the booking plugin, cloud
  instances to the cloud-GPU plugin, shared-host practice to `resource-sharing`; every tagged rule keeps its line. The
  rule says what to read when, and that workers inherit the master's effort, the owner's choice per session (no file
  fixes a level). The hourly pass ends with a STATUS block to paste into the status message (pick: today's slots of
  the status JSON's `daily_slots`, the pending submissions and its optional `pick` text; score and the medal lines;
  rank; compute: `hosts.json`, the nearest booking end, the Kaggle GPU week; stopped kernel runs; spend; for you: open
  questions, owner actions and the FLAG count; `--json` prints the pass as one object). New flags: a top team's jump
  on the board (`--jump`, default 2%, or an entry into the top 10 from below place 50), a status page built before the
  newest score, commits unpushed for over an hour in the project's root or `source/` repo, a worker or the master on a
  model outside the allowed list (`kaggle.allowed_models` overrides it), failed hook runs and, only where the pack
  sets `kaggle.master_effort`, the master at another effort (the mix is always shown), all from
  `solaris.tools.ai_spend --detail`, and a daily spend limit reached (Claude against `ai.daily_budget_usd`, each
  cost-ledger category, Brev from `brev-costs.md` with its running and stopped instances against
  `brev.daily_limit_usd`; no total). An HTTP 429, in explicit words, stops the pass's Kaggle reads with one
  `rate-limited` line instead of a flag per read. The pre-submit check reuses a young hourly board snapshot and
  notebook list (`--fresh`, default 20 minutes) and stops at a 429 too. The checks skill says no read names which
  kernel version a run or submission used, and how to check by hand. Project steps: `migrations/0.8.0.md`.
- 0.7.0: one status page per project replaces every live PDF (the live plan and the phase progress
  reports). `tools/kaggle_status.py` builds `reports/status.pdf` (HTML at `reports/html/status.html`,
  rendered through the reporting plugin with its layout check) from the hand-edited
  `reports/status.json` plus live figures: Current State, Leaderboard Progress (our score and the top
  teams' over time from the saved snapshots, with the medal lines and our rank), Plan and Timeline,
  Spending (Claude Code per day from `solaris.tools.ai_spend` when a Solaris checkout is above, plus
  the cost ledger `<pack>/.memory/spend.jsonl`, against an optional daily budget), Resources (each
  machine, service or account with its cost, status and use, merged with `hosts.json` and
  `lease-ends.json`), Open Questions and Suggestions. The PDF holds private operations data and stays
  out of git. `kaggle_live_plan.py` is retired (a stub that points to the status page and exits 2);
  the hourly pass checks the status page instead (`--status FILE` replaces `--plan FILE`). The rule
  gains the owner directives for Kaggle work: decide and report; a master turn at least every 55
  minutes; no probing of hidden scorers or test data; no 1-p score hiding; a light control machine;
  models by job (Opus 5.5 for the master and every judgment job, Sonnet 5.5 for technical-only
  jobs, Haiku for read-only sweeps), replacing the frontier tier for every worker; workers at the
  master's max effort; headless browsers; tracked spend; the status page. The playbook gains a
  Settled Decisions list, the owner's newer directions for every Kaggle project, four corrections
  from a review of past winners' writeups, and a pointer to `solaris.tools.housekeeping` for disk
  hygiene. The checks skill sets the pre-submit review baseline at adoption, keeps Kaggle reads away
  from the pre-submit check (HTTP 429) and git-ignores the submit lock files (`*.json.lock`); the CLI
  skill pages `kernels list` for name checks and keeps `docker_image` pinned. Hourly reads run inside
  the session only: the leaderboard and discussions skills drop the host scheduler. Updating a copy
  from 0.6.x moves the project to the status page: `migrations/0.7.0.md`.
- 0.6.0: the hourly pass gains a `browsers` line (one `ps` read: this project's browserctl browsers
  and their age, orphaned report-render Chromes, and a count of the other browsers, never flagged),
  and the rule asks agents to close every browser they start and to check again before a pause or
  handover. The playbook sends a project's suggestions for the framework or a plugin to its private
  `<pack>/.memory/improvements.md` instead of editing those files, keeps the owner-directions log
  private in `<pack>/.memory/directions.md` (long-standing directions folded into
  `instructions.md`), and gains lessons on ranking agent families, queue depth, capped clocks,
  notebook forks, tracing uploaded notebook copies and retrained-checkpoint swaps. A plain copy
  update; state from 0.5.0 carries over.
- 0.5.0: practices two autonomous competition projects built for themselves, made generic. A pre-submit check,
  `tools/kaggle_presubmit.py <slug>`: it runs the forum check, the competition pages, the public notebooks and a board
  snapshot, read-only, and prints what is new since the last review (host posts first and in full, hosts named in
  `presubmit/config.json`; new topics and comments; page changes with both texts saved to diff; new or re-scored
  notebooks, `--vs` marking those at or better than a score; a new #1 and top-20 moves) with a TRIGGERS block, exiting
  10 when something needs review and 0 when nothing does; `--ack` records exactly what the check showed, so nothing
  that landed after it counts as read. A gated submit, `tools/kaggle_submit.py <record.json>`, a Kaggle write run only
  with the owner's approval or standing grant: it refuses (exit 3) unless the submission record is complete, no
  earlier attempt landed or may have landed, the pre-submit check is at most 30 minutes old with its findings acked,
  the kernel run is COMPLETE and a one-line review is given; it prints the exact command, and with `--go` submits once
  and records `submitted` or `unclear` (exit 4), never retrying: after an unclear result, read `competitions
  submissions` and `submission-limits` first; one run at a time per record (a lock beside it). An hourly pass,
  `tools/kaggle_hourly.py <slug>`: every read-only check in one call (the pre-submit reads and triggers, board,
  notebooks, unread topics, submissions, kernels, GPU week, live plan age, browsers left running), one line each, FLAG
  where a decision is needed, exit 10 on a flag; it wakes and schedules nothing. A fetch of named files from a kernel
  output of thousands of files, where `kernels output` answers 429: `tools/kaggle_output.py <owner>/<kernel> <file>...
  -p <folder>` points the page token of `kernels files` just before each name. The gateway now refuses `kernels push`
  (and `kernels update`) with exit 3, before any Kaggle call, when no open account-sharing lease covers the pushed
  kernel (`kaggle_share.py` gains `push_lease`); `KAGGLE_SHARE_QUIET` does not bypass the gate and
  `KAGGLE_PUSH_WITHOUT_LEASE=1` is the owner's override. It refuses a bare `competitions submit` the same way: only
  `kaggle_submit.py`'s own call gets through, or `KAGGLE_SUBMIT_WITHOUT_GATE=1`, the owner's override. The rule runs
  Kaggle workers on the frontier tier. A new skill, `kaggle-checks.skill.md`, and offline tests for each tool. A plain
  copy update; state from 0.4.0 carries over, pushes now need the lease the rule already asked for (`kaggle_share.py
  acquire --path <kernel dir>`), and submits go through `kaggle_submit.py`.
- 0.4.0: three read-only SDK reads behind the gateway: `kaggle.py --sdk <read>` runs the new
  `tools/kaggle_sdk.py` in the same pinned environment, for `topic <id>` (one topic in full: the
  opening post as HTML with its links, and the nested reply tree), `notebooks <slug>` (the public
  notebooks with their best public scores, null when unknown) and `account` (the account's own
  quota, kernels and run states). The activity stamp records these calls (`sdk topic` and so on);
  the leaderboard tee does not apply. The rule now reads: the CLI for commands and every write, the
  gateway's `--sdk` reads as the only SDK use, read-only. The discussions watch reads each topic
  once through `--sdk topic`, with no second CLI view to stitch (a topic an earlier version saved is
  kept until a fetch reads it again, as `check` does while it is pending). The leaderboard history's
  `notebooks <slug>` saves the public notebooks' scores under `__data/kaggle/<slug>/notebooks/` and
  marks new notebooks and score changes, and account sharing scans the account in one
  `--sdk account` read (about 5 s, instead of one CLI process per call). A live plan tool,
  `tools/kaggle_live_plan.py`, builds the owner's plan page (HTML, then a PDF through the reporting
  plugin when attached) from a hand-edited plan JSON plus live reads, with plan text escaped, atomic
  writes and `--keep-rev` for the hourly rebuild. The playbook gains past winners' writeups, a
  kernel replay recipe, pulling one notebook version, a score ladder with each score marked measured
  or claimed, a pre-push metadata check, no blind resubmit, dataset upload gotchas
  (`datasets metadata --update` makes a dataset public unless the file says private) and a merged
  team's one daily limit, plus lessons on the live plan, medal lines and ties, slot order, a daily
  ladder built before the reset, a forum check right before each submission, two predictions per
  candidate, stacking on the strongest base and extending host leases well before they end. The
  skills run the hourly checks at the agent's hourly pass, and a host scheduler (cron, launchd) only
  when the owner approved one. New offline tests for the SDK reads and the live plan, and
  `tests/acceptance.md`, a live, read-only runbook a fresh agent follows before each release. A
  plain copy update; state from 0.3.0 carries over.
- 0.3.0: a discussions watch, `tools/kaggle_forum.py` with the `kaggle-discussions` skill and a rule
  line: it lists a competition's forum through the CLI's `competitions topics list` (or pages a
  browser saved, with the extractor `tools/kaggle_forum_list.js`), diffs against what was read,
  fetches new and changed topics through the gateway and prints them with new comments marked, and
  records as read only what it printed, so a check between reading and committing loses nothing; state
  in `__data/kaggle/<slug>/forum/`, reading an earlier `{comments, last_seen, title}` state file as it
  is. The playbook gains the hourly forum check, watching public notebooks for jumps, taking a fork's
  image from a version that ran, answer classes as retrieval gaps, public single-channel probes as
  board anchors, and visible-test rates that do not transfer. Account sharing records a failed or old
  account read at `acquire`, so no run from before such a lease closes it. A plain copy update; state
  from 0.2.x carries over.
- 0.2.1: account sharing keeps leases per project folder (two projects of one folder name no longer
  share a count), finds embedded grouped projects, uses `scan_hours` from `sharing.json`, closes a
  lease on its kernel's new run despite clock differences, accepts kernel ids containing "insert",
  and its routine releases the lease after a failed or declined push; the gateway also saves
  leaderboard downloads, reads of the CLI's default competition, and framework-root reads when
  `KAGGLE_LB_DIR` is set. A plain copy update; state from 0.2.0 carries over.
