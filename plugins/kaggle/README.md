# kaggle - Solaris Plugin <!-- omit in toc -->

- [What It Is](#what-it-is)
- [Files](#files)
- [Install](#install)
- [Upstream and Upgrades](#upstream-and-upgrades)
- [Changelog](#changelog)

## What It Is

Kaggle for Solaris agents through the official Kaggle CLI (Kaggle's command-line client,
`github.com/Kaggle/kaggle-cli`) and six fixed, read-only reads through Kaggle's Python SDK for
what the CLI drops: a forum topic in full, the public notebooks with their scores, the
account's quota and runs in one read, the team's submissions with Kaggle's error text, a
dataset's version numbers, and a kernel's current version with the md5 of its source. A small
gateway script pins the CLI and installs it
separately into each project or ad-hoc task that uses it, never globally, and runs the SDK reads
in that same environment. A gateway skill (`kaggle-cli.skill.md`) routes agents to that script
and to Kaggle's own agent skill, vendored at the same version (the `kaggle-cli/` folder beside it;
upstream also names that skill `kaggle-cli`). An always-on rule keeps commands and every write on
the CLI and the SDK to those reads, every write to Kaggle owner-confirmed, and credentials out of
sight. Tools build on the gateway: a leaderboard history that saves every leaderboard read,
so competitors' progress can be followed over time (a read in which Kaggle served a page again is
marked unreliable and passed by), and the public notebooks' scores, so a
notebook jump shows; a discussions watch that lists a competition's forum, reads the new and
changed topics in full and prints them with the new comments marked; account sharing, which
splits one Kaggle account's sessions and weekly GPU hours between the projects using it (the
gateway refuses a kernel push that no sharing lease covers); one status page per project, the page
the owner reads (state with the outlook, the work tracks and the best-score lineage, leaderboard
progress against the top teams, plan, spending, resources with each machine's health, open
questions and suggestions, with live figures); a pre-submit check of what is new since
the last review, a gated submit that needs that check (the gateway refuses any other submit),
records a submit Kaggle refuses with Kaggle's reason and marks an unclear one that did land; a watch that
waits for one submission's score as a watched background job; an hourly pass that runs every read-only
check in one call, as the check of the master's hourly wake (through a small guard script, so that a tool
that cannot start never reads as a quiet hour), so that a quiet hour takes no turn: it flags
what needs a decision (board jumps, errored submissions with Kaggle's error text, unpushed commits, a master
off its allowed models or at another effort than the one the pack sets, spend limits, a peer project's
master that looks stopped, an older plugin copy, a stalled own line, or research with nothing able to close
the gap to the goal underway), holds back a flag that has not
changed and the news that can wait, and ends with a status block for the hour's log (not a message to the
owner); outside reviews by models of other families, each reviewer an autocode job set directly on its own
model, so that autocode counts and caps its cost, with the review jobs kept as files in the pack; a scout
that lists the open competitions; and a
fetch of named files from a kernel output too large for `kernels output`. A playbook carries
the know-how for competing with an autonomous agent team, from the first hour to the final picks: a core read every
session, a skill per kind of contest, and a kernel-engineering skill read before building a submission.

The plugin requires the `autocode` plugin (`dependencies.required` in `manifest.json`). A Kaggle project's
master runs only as an autocode agent, an OpenCode 2 session: its wakes and their checks, the idle guard,
watched background jobs, compaction and reports to the owner follow that plugin's rule and Start skill. No
session clock runs, and no turn is owed by the hour.

## Files

| File | Role |
|---|---|
| `shared/tools/kaggle.py` | Gateway (`shared/tools/` holds the plugin's scripts): finds the project root (first; the nearest folder with exactly one child folder holding an ai-pack `manifest.json`, whatever that folder's name) or task folder, keeps `kaggle==2.2.4` + `kagglesdk==0.1.37` and a pinned `six==1.17.0` (which the CLI imports without naming it as a dependency) in `<context>/.venv-kaggle/` (created on the first call, rebuilt on a pin or package change, a folder move or a lost base Python, one install even under parallel calls; a venv built before `six` was added is rebuilt once) and execs it with the arguments unchanged; at the bare framework root runs the same pins from a throwaway uv environment. With `--sdk` first it runs `kaggle_sdk.py` in that same environment instead of the CLI, its output and exit code passed through. Inside a project or task two hooks run first and never block or change a command: an activity stamp for `kaggle_share.py` (`KAGGLE_SHARE_QUIET=1` skips it; an SDK read stamps as `sdk <read>`) and a tee that saves `competitions leaderboard` reads (what `--show` printed, the zip `--download` wrote) through `kaggle_lb.py` (`KAGGLE_LB_RECORD=0` turns it off; never for an `--sdk` read); at the bare framework root the tee runs only when `KAGGLE_LB_DIR` names a store. One gate blocks: `kernels push` (or `kernels update`; `k` for `kernels`) runs only while an open account-sharing lease covers the pushed kernel (`kaggle_share.py` `push_lease`: a lease of the project around the kernel folder naming that kernel or none; outside any project, one naming that kernel); otherwise it exits 3 before any install, stamp or Kaggle call with a one-line `acquire --path` hint, and it fails closed when the lease cannot be checked. `KAGGLE_SHARE_QUIET` does not bypass it; `KAGGLE_PUSH_WITHOUT_LEASE=1`, the owner's explicit override, does. A second gate refuses a bare `competitions submit` (`c submit`) the same way, with a one-line pointer to `kaggle_submit.py`: only that tool's own call (it sets `KAGGLE_SUBMIT_GATED=1`) or `KAGGLE_SUBMIT_WITHOUT_GATE=1`, the owner's explicit override, gets through; `KAGGLE_SHARE_QUIET` does not bypass it either. A submit that passes runs the same pinned CLI with one hook: when Kaggle answers a submit call with HTTP 400, 401, 403, 404 or 429 and an error message in the response body (the CLI prints only "400 Client Error: Bad Request"), it adds `kaggle gateway: Kaggle refused the submit (<status> <kind>): <message>` to stderr, from the body only (never a header or the request); the CLI's output and exit code are unchanged, and an SDK without the hooked client runs the plain CLI. Stdlib only; needs uv, found on PATH or else at `~/.local/bin/uv` or `~/.cargo/bin/uv`. |
| `shared/tools/kaggle_sdk.py` | The gateway's SDK reads, run only as `kaggle.py --sdk <read>` (it imports the pinned CLI's library and signs in as the CLI does): `topic <id>` (one forum topic in full: the opening post and every comment as Kaggle's HTML, links included, each reply nested under its comment; no profile paths, usernames or tiers; a `host` flag on the topic and each comment for an author the forum badges as a host, null until the pinned SDK carries the author type), `notebooks <slug> [--max N]` (up to N public notebooks, default 100, in Kaggle's score order, each with its best public score, null when unknown; `complete` false, with a note, when the list stopped short or a score could not be read), `account [--hours H] [--page-size N] [--done REF=TIME]` (the signed-in account's quota, one page of its own kernels, and the run state of up to 25 kernels run in the last H hours, default 12, skipping finished runs that `--done` names; in one process), `submissions <slug> [--page-size N] [--json]` (the team's latest N submissions, default 20, newest first, with ref, date, status, public score and the error text `competitions submissions` drops), `dataset <owner/slug> [--json]` (a dataset's current version number and every version with its number, date and notes, which the CLI does not show) and `kernel <owner/slug> [--json]` (a kernel's current version number and the md5 and size of its source, the bytes `kernels pull` writes, for any kernel the account may read; no source text is kept: it pins a fork to the version that was vetted). Read-only; topic, notebooks and account print one JSON document, submissions, dataset and kernel a few lines of text or, with `--json`, one JSON document; each read within a fixed call budget (one call for submissions, for dataset and for kernel). |
| `shared/tools/kaggle_lb.py` | Leaderboard history: `snapshot`/`show` save a gzip JSON snapshot per read under `<context>/__data/kaggle/<slug>/leaderboard/`, never overwritten, partial reads flagged, `--dir`/`KAGGLE_LB_DIR`; the page walk stops at a page that brings no new team and at a cap (`--max-pages N`, else the pages that the most teams of any saved snapshot fill, plus 5; 500 with none saved); a read is saved as `unreliable` (in the snapshot, with the count in `duplicates`, in its file name and in `index.jsonl`; an older index is upgraded once) when a whole page repeated teams read before, when 3 or more rows came twice (0.1% of the rows on a board of over 3,000 teams) or when it took far more pages than its rows fill, and every reader passes it by for the newest full snapshot that is reliable; fewer rows that came twice are the board moving during the walk, and that read stays a board with the count in `moved`; `history`, `movers`, `new-teams`, `summary`; `record-raw` and `tee_leaderboard` (the gateway hook); `import`; `notebooks` (the public notebooks with their best public scores, through the gateway's `--sdk notebooks`: one gzip JSON list per read in `notebooks/` beside `leaderboard/`, incomplete reads flagged, printed with new notebooks and score changes marked). Public leaderboard and notebook fields only. Stdlib only. |
| `shared/tools/kaggle_forum.py` | Discussions watch: `list` (the CLI's `competitions topics list`, or pages a browser saved, `--from`, complete only with every page of `--pages N`), `diff` (new, changed and missing topics against `state.json`), `fetch` (each topic read once, in full, through the gateway's `--sdk topic`; a topic an earlier version saved is read again by the next `check` while pending), `show` (the opening post and the reply tree, HTML stripped and links kept, new comments marked, `[host]` after an author the forum badges as a host, and a `host mark:` line that says `unknown` when no topic shown carries an author type, which does not mean that no host posted; records what it printed; without ids it also says when its pending topics may miss newer posts: a listing over 10 minutes old, a newer listing not diffed yet, or none), `commit` (records exactly that as read), and `check` (list, diff and fetch in one; a topic still pending from an earlier check is read again only when its listed comment count moved or it has no usable saved copy, so a check over a forum that did not move makes the listing calls only), under `<context>/__data/kaggle/<slug>/forum/`, `--dir`/`KAGGLE_FORUM_DIR`. Public forum content only. Stdlib only. |
| `shared/tools/kaggle_forum_list.js` | The optional browser fallback's extractor: run on a competition's discussion page (for example through browserctl's `eval`), it returns the page's topics for `kaggle_forum.py list --from`. |
| `shared/tools/kaggle_share.py` | Account sharing: active projects from account-wide runs and quota (one `--sdk account` read through the gateway) plus local gateway stamps; an equal or configured split of concurrent sessions and weekly GPU hours; leases with borrowing, kept per project folder; flock-guarded state in `~/.solaris/kaggle/` (never `~/.kaggle/`); `push_lease`, the gateway's read-only question before each `kernels push`. Stdlib only. |
| `shared/tools/kaggle_presubmit.py` | The pre-submit check: `<slug> [--vs SCORE] [--hours H] [--max-pages N]` runs `kaggle_forum.py check`, `competitions pages <slug> list <slug> --content`, `kaggle_lb.py notebooks` and `kaggle_lb.py snapshot` (read-only, unstamped) and prints what is new since the last review: host posts first and in full (hosts named in `presubmit/config.json`: `hosts`, `host_topics`; an author the forum badges as a host counts too, and a WARNING line names a badged author `hosts` lacks; `host mark: unknown` where no stored post carries an author type), new topics and comments (with no review yet, the last 24 h), pages added, changed or removed, notebooks new or re-scored (`--vs` marks those at or better), a new #1 and top-20 moves on the newest full snapshot that is not unreliable (`--max-pages` caps the board walk; a board without a team yet reads `BOARD: empty: no team has a score yet; no ranks` and matches no trigger), then a TRIGGERS block (host post, rules or scorer, reported results, failure report, forum activity, page change, public notebook, notebook at or above `--vs`, board move, read failed, no review yet); exit 10 when any matched, else 0. `<slug> --ack` records exactly what the last check showed (no Kaggle call; a source whose read failed keeps its earlier view). State in `<context>/__data/kaggle/<slug>/presubmit/` (`seen.json`, `acked.json`, `pages/<name>-<sha>.txt`); `review_status()` is the gate `kaggle_submit.py` applies. It reuses the last hourly pass's board snapshot and notebook list while that pass and each read are at most `--fresh` minutes old (default 20; `--fresh 0` reads them again) and says so on a REUSED line; a read answered with HTTP 429, in explicit words (Too Many Requests, a rate limit, or 429 beside HTTP, Client Error or status; never a bare 429), stops the check's reads (a RATE LIMITED line; the reads not made count as failed). Stdlib only. |
| `shared/tools/kaggle_submit.py` | The gated submit, a Kaggle write (`--go` only with the owner's approval of the printed command or a standing grant): `<record.json>` checks a submission record (`competition`, `file`, `message`; `kernel` and `version` in a code competition; since 0.13.0 also what the entry is for: `kind`, `question` and `decides`, with `mechanism` for an experiment and `repeat_of` for a repeat), its earlier attempts, the earlier submitted entries of the same `mechanism` in the sibling folders (an experiment is refused after two inconclusive ones, or while two of them have no `verdict`, unless the record names `new_evidence`), the pre-submit check (at most `--fresh` minutes old, default 30, its findings acked) and the kernel run (`kernels status` COMPLETE), then prints the exact command; `--go --review "<one line>"` records the attempt, runs `competitions submit` once and records `submitted`, `refused` or `unclear`. `refused` only when the CLI failed and the gateway printed Kaggle's reason for an HTTP 400, 401, 403, 404 or 429 (`REFUSED BY KAGGLE: <reason>`, kept in the attempt's `reason`): nothing landed, so a later `--go` needs no `--checked`. `--landed <ref>` records an unclear attempt as landed, with no Kaggle call: the last attempt that is `unclear` or `submitting` becomes `submitted`, with `ref`, `was` and `marked` (exit 3 when nothing changed). One run at a time per record: a run holds a non-blocking flock on `<record>.lock` from before it reads the record to its end, and a second run is refused; the submit call alone carries `KAGGLE_SUBMIT_GATED=1`, the mark the gateway wants on a submit. Exit 0 submitted (or every check passed), 3 refused by the checks, 4 unclear: never retried; read the submissions (`--page-size 100`) and `submission-limits` first, then `--landed <ref>` when a row carries the exact message inside the attempt's time window, `--checked` when a clean read shows none (a failed or empty read decides nothing); 5 refused by Kaggle. Stdlib only. |
| `shared/tools/kaggle_hourly.py` | The hourly pass of the read-only checks, in three forms. `<slug> --check [--limit SECONDS] [--vs SCORE] [--status FILE] [--jump N%\|N]` is the check of the master's `hourly` autocode wake, which calls it through the guard `kaggle_hourly_check.sh` (next row), never directly: one pass per UTC hour under `hourly/run.lock`, with a receipt `hourly/<YYYYMMDDTHH>Z.json`; exit 1 only for a verified quiet pass, with one line that starts with `quiet:` (autocode starts no turn), exit 0 to wake, with the reasons first, the receipt's path and the next step, and no other exit code once the tool runs (a failure, a timeout, a rate limit, a failed or incomplete read and a wrong call all wake). A second call in the same slot makes no Kaggle read and prints the saved result. A wake that no `--close` marked handled wakes again at every later slot, its reasons named `woke <time> and was not closed`. It wakes for a flag printed in full and for the news of the pass (a score, an error or a finish without a public score of ours, an ended run, a host post or page change, a top team's jump, our best score, our rank crossing a medal line, a move of a medal line that is not below our team, a public notebook at or better than our best, a new forum topic and new comments in known topics unless the pack names its hosts in `presubmit/config.json` (then only a named host's wake), a failed read, an earlier wake that was not closed) and holds the rest (our rank inside its zone, a move of a medal line our team stands above, the top teams changing places, with hosts named the new forum topics and comments that are not a named host's, notebooks below our best, a status page that needs only the rebuild `--close` makes (over 2 hours old, built before the status JSON's last change or before the newest score landed), an older plugin copy told before, a flag held as unchanged), printed at the next wake under "since the last turn" while reasons and held news fit 1,500 characters, else as a count with the receipt's path; the pack settings `kaggle.wake_on` (the held kinds that wake as well: `rank`, `lines`, `top`, `topics`, `comments`, `notebooks`, `status`, or `all`), `kaggle.wake_line_move` (default: any move; a board over 1,000 teams needs a value) and `kaggle.board_jump` tune it, and `--limit` (default 240 s) keeps it under the wake's `check_timeout` of 5 minutes. `<slug> --close [--status FILE]` is the hour-close of the turn the check woke: it rebuilds the status page offline under `hourly/status-render.lock` (the lock a rebuild by hand takes too), with the build's output kept in `hourly/status-build.log`, marks handled every finished receipt since the last close, prints in full the reasons and all the held news they leave, then the STATUS block of the newest pass for the hour's log (not a message to the owner), headed `STATUS as of <the pass's time>`, with no Kaggle read; exit 1 when the page was not rebuilt or there is no receipt to close. `<slug> [--vs SCORE] [--status FILE] [--jump N%\|N] [--json]` is the plain pass: every line, then the block; it takes `run.lock` too, waits up to 30 seconds for a running pass, then exits 1 without a read. The lines: the pre-submit reads and triggers (not kept as a check), the board (never from a snapshot marked unreliable), notebooks, unread forum topics, the team's submissions (the gateway's `--sdk submissions --page-size 100`, with Kaggle's error text; a list that comes back empty after a pass that listed some is a failed read; an older gateway copy gets `competitions submissions` instead), `kaggle_share.py status --json` (kernels, GPU week), the status page, and in a project `git` (in the project's own repos, its root and a code repo in `source/`, the commits each upstream lacks, from git's own record; nothing fetched), `agents` (the master's model and effort from `autocode me --json`; the workers' models are not read), `spend` (the master's autocode spend today against `ai.daily_budget_usd`, each category of the cost ledger, Brev from the nvidia-brev plugin's `brev-costs.md`, closed instances and the running or stopped ones its TOTAL row notes, against `brev.daily_limit_usd`; never a total), `peers` (the masters of the projects this one shares machines with, from each one's guard check `<pack>/.memory/guard/check.json`, interaction log, hourly receipts and handover notes) and `plugins` (each attached plugin against the same plugin in the Solaris checkout above), and the browsers left running, one line each, FLAG where a decision is needed (a host post or page change, a top-10 team that improved by `--jump` (default 2%) or came from below place 50, a board snapshot unreliable at three passes in a row, a notebook in the top 15 or at or better than `--vs`, unread topics, a score that landed, a submission that errored (each error with Kaggle's error text) or one that finished without a public score, a run of this project's that ended, a status JSON missing or unreadable, a status page missing, built before the JSON's last change or the newest score, or over two hours old (each naming the build by hand under the render lock), a project still on the retired live plan, commits unpushed for over an hour (push per the project's rules), the master on a model outside the allowed list (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-*`, or the pack's `kaggle.allowed_models`; a model matches by its id, its id without the provider, its family or autocode's display name), the master at another effort than the pack's `kaggle.master_effort` (only when the pack sets one: the effort is the owner's choice per session, so no level is assumed), a daily limit reached, a running Brev instance it cannot count while a Brev limit is set, a browser of this project's up over two hours or an orphaned report-render Chrome, a peer's master that looks stopped (its guard's last check, its newest log line and its newest hourly receipt all over `kaggle.peer_silent_minutes` old, default 90, or a new classifier stop; a peer paused on purpose, or one whose guard recorded no check, is said, not flagged: told to the owner, never to the peer), an attached plugin older than the checkout's (with install-plugin's update, which the owner runs), no own-work gain in the status JSON's `lineage` for `kaggle.own_stall_days` days (default 3; at most once a day) or, once the status JSON holds a `research` block, a research stall in that flag's place (the check `research`: no error named, no challenger underway, a block with no remedy and date, a running challenger with no new evidence or a passed or moved milestone, a freeze that is not valid; told at most once a day with what clears it, and once per stall with the word to tell the owner; the settings `kaggle.challenger_by_days` 7, `kaggle.evidence_days` 2, `kaggle.freeze_days` 5 and `kaggle.stall_tell_days` 7), a setting that is not valid, a failed read); a Kaggle read answered with HTTP 429, in explicit words, stops the pass's Kaggle reads with one `rate-limited` line. A flag whose text has not changed prints in full at most every `kaggle.flag_repeat_hours` hours (default 6; 0 prints every pass): in between its line says `(unchanged)` and one `unchanged: <n> flags (<checks>)` line follows the flags (board, notebooks, subs, kernels, rate-limited, own-line and research flags always print; forum, review and account flags also print when what they name changes; a flag is compared without its dollar amounts, so a spend limit that stays reached is one unchanged flag while the spend grows). The STATUS block (pick, score, rank, outlook, progress, tracks, compute with each machine's health and GPU busy share from the reading the status page picks, stopped, spend, for you, and a `research` row with the status JSON's `research` block; each row one line under 300 characters, n/a where it cannot tell) ends the plain pass, and `--json` prints that pass as one object (`unchanged` names the held checks, `news` the news as `--check` sorts it); the plain pass exits 10 when a flag printed in full, else 0 (`FLAGS: none new` when every flag was held). Outside an autocode session `agents` and the autocode part of `spend` read n/a. It schedules nothing; state in `<context>/__data/kaggle/<slug>/hourly/` (`last.json`; the receipts, kept 30 days, each with the pass's own submissions and account reads as `raw`, which an offline build of the status page draws from; the two locks; `status-build.log`). Stdlib only. |
| `shared/tools/kaggle_hourly_check.sh` | The guard around the hourly wake's check, and the command the wake calls: `sh <tools>/kaggle_hourly_check.sh <slug> [the arguments of --check]` runs `python3 kaggle_hourly.py <slug> --check [arguments]` with the tool beside it and passes its output on. Autocode starts no turn when a check exits 1, and Python itself exits 1, with no output, for a tool file that does not compile (a cut copy, a merge mark) and for an interpreter that does not start. So the guard exits 1 only when the run exited 1 and its output starts with `quiet:`, the first word of a verified quiet pass; in every other case it exits 0 and wakes, adding `wake: hourly check failed (exit N); run it by hand: ...` for a run that failed or printed nothing. Where the `timeout` command exists it stops a run that hangs at the check's limit (`--limit`, default 240 s) plus 20 seconds. It writes no file. Plain POSIX sh. |
| `shared/tools/kaggle_output.py` | Named files from a kernel's output, even one of thousands of files where `kernels output` answers 429: `<owner>/<kernel> <file>... -p <folder>` takes the page token of `kernels files --page-size 1`, points it just before each wanted name, and runs `kernels output --page-token <token> --file-pattern '^<name>\Z'` through the gateway (one call per file, plus one); names stay inside `-p`, and a file counts only when written anew. Exit 0 all fetched, 1 not. Stdlib only. |
| `shared/tools/kaggle_status.py` | The project's single status page, built from a project root: the hand-edited `reports/status.json` (state, phase, plan, schedule, resources, questions, suggestions, an optional daily budget, and the optional `outlook`, `lineage`, `tracks` and `research`) beside live figures (the newest saved board snapshot that is not unreliable, read fresh when over 30 minutes old or unreliable; the team's newest 100 submissions; the GPU week and sessions from `kaggle_share.py status --json`; `hosts.json` and `lease-ends.json`; each machine's health from `<pack>/.memory/host-health.json`, resource-sharing's `hosthealth.py --write`, or for a machine another project shares with this one from that project's file, the later reading where both have it; the cost ledger `<pack>/.memory/spend.jsonl`; the AI spend of this session's autocode agent from `autocode me --json`: today's spend, the total, the job runs' share, autocode's own daily cap and the pack's `ai.daily_budget_usd`, with n/a for the agent's last 7 days and the chart drawing the cost ledger alone, since autocode gives no per-day history, and n/a with the reason outside an autocode session; the newest `improvements.md` titles; n/a when a source fails). Sections: Current State (with Outlook, Work Tracks and Best-Score Lineage tables when the JSON has those fields: the expected best score and rank as ranges with their basis, one line per work track, and each new best marked own work or public material, with the gains of each summed; and a Research table after Work Tracks when it has the `research` block: the target and the gap, the error, the challenger with what differs, its milestone, the evidence's age, the last decision, the freeze), Leaderboard Progress (our score and the top teams' over time with the medal lines, and our rank), Plan and Timeline (the items of the last `kaggle.status_plan_days` days, default 3, undated ones and older ones unless closed; the rest counted per day, then per week, in an Earlier Plan Items table; the JSON keeps every item), Spending, Resources (with a Machine Health table: health, GPU busy share, GPUs seen, the reading's age and notes), Open Questions, Suggestions; without the three new fields and a health file, no new table shows. Writes `reports/html/status.html`, then renders `reports/status.pdf` through the reporting plugin when attached (render plus layout check; for a half-empty page the build tries up to five fits, one at a time: shorter charts, then a shorter schedule, the Earlier Plan Items table at 8 then 4 rows and the Coming Schedule at 6 then 4 events, then a shorter Best-Score Lineage at 7 then 5 steps; it keeps a fit only when it leaves fewer half-empty pages, says what it trimmed, repeats the kept page's layout check last, names the block that moved and the blocks of its page when a gap remains, shows each trim on the page too, and never changes the status JSON); the PDF stays out of git. Each build raises the JSON's rev, except the hourly rebuild (`--keep-rev`) and a preview (`--out`, HTML only, no fresh read); `--offline` makes no Kaggle call (the hour-close's rebuild): it takes the day's slots, the latest and the best submission and the GPU week from the newest hourly receipt whose reads are under two hours old, naming the read's time, and shows `n/a (offline build)` for what that receipt lacks, the sessions in use always; `--no-render` skips the PDF. Text is escaped apart from `<b>`, `<i>` and `<code>`, and a JSON that does not build writes nothing. Stdlib only. |
| `shared/tools/kaggle_live_plan.py` | Retired in 0.7.0: a stub that points to `kaggle_status.py` and exits 2. |
| `shared/tools/kaggle_watch.py` | Waits until one submission is scored or fails: `<slug> --ref REF` (or `--message TEXT`: the newest submission whose description is exactly that text, by Kaggle's date, chosen again at every read, with the ref and the date it watched named in the result line) `[--every SECONDS] [--limit MINUTES] [--name NAME]` reads the gateway's `--sdk submissions <slug> --page-size 100 --json` (one Kaggle call a read, unstamped; every 180 s by default, at least 20, for at most 240 minutes), prints one result line and exits 0 scored (`<ref> <public score> COMPLETE`), 3 errored (`<ref> ERROR: <Kaggle's error text>`; any status that is none of PENDING, RUNNING, QUEUED and COMPLETE ends it this way), 4 still pending at the limit or no read worked, 5 not listed (two clean reads in a row), 2 bad usage, also when `--message` fits two submissions that are both still pending, 1 an error of the tool's own, 143 stopped by a signal. A failed or rate-limited read never counts as not listed: the wait doubles, up to 15 minutes. Heartbeat `<context>/__data/kaggle/<slug>/watch/<name>.json`, written whole at every read. It runs as a watched job of the autocode plugin's guard (`guard.py job start --name <n> --wake <w> --deadline <d> -- python3 <tools>/kaggle_watch.py ...`, after a `fire-only once` wake is set), and never calls autocode itself. Stdlib only. |
| `shared/tools/kaggle_review.py` | Retired in 0.12.0: a stub that says so and exits 2, whatever its arguments. It was the sandboxed runner of versions 0.11.x, which ran a reviewer through `opencode run` outside autocode, on the session's own provider key: autocode did not count what a review cost, and no cap bound it. An outside review is now an autocode job set directly on the reviewer's model (the rule's OD56): the stub points to `kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>` and to `kaggle-reviews.skill.md`. |
| `shared/tools/kaggle_jobs.py` | The project's autocode jobs kept as files, `<pack>/jobs/<name>.json` (the fields of autocode's job; a field starting with `_` is a note; a file that still holds a `{{PLACEHOLDER}}` is never applied): `list [--json]` (the pack's files against the server's jobs: same, differs, pack only, server only), `backup [NAME ...]` (the server's definitions into the pack), `apply NAME ...` (the pack's definitions onto the server, read back and compared), `show NAME [--tool]` (one definition, or the arguments of the agent's own `autocode_me action=job_set` call) and `new NAME --template T [--set KEY=VALUE ...] [--force]` (a job file from a template in the plugin's `jobs/` folder; where the template has the placeholder it fills in by itself the project folder, the pack's name, the folder of the plugin's tools, a copied or a linked plugin's, the zone from the pack's `owner.timezone` and, with `--set REVIEWER=<name>`, that reviewer's model and variant from the pack's `kaggle.review.pool`, where a value given with `--set` wins; it names the placeholders still open). `backup` and `apply` need the owner's autocode CLI: in an agent's shell they stop with exit 3 and say so. Exit 0 done, 1 the autocode command failed or a job read back differs from its file, 2 bad usage or a bad job file, 3 the owner's CLI is needed. From a project root. Stdlib only. |
| `shared/tools/kaggle_scout.py` | Which competitions are open, and a first look at one: `[--json] [--min-days N] [--detail SLUG ...] [--no-list]` lists the competitions whose deadline is ahead (ref, days left, category, reward, teams, entered) from eight `competitions list` reads (two groups, four sort orders, 200 rows each), and with `--detail` the top 5 of each named board and its data files (two reads each). Read-only: it writes nothing (no file, no activity stamp, no saved leaderboard read) and runs in a project, in a task folder and at the framework root. Exit 0 read (failed reads are noted), 1 no read worked, 2 bad usage. Stdlib only. |
| `shared/jobs/plan-review.json` | The template of an outside review job (copied to `<pack>/plugins/kaggle/jobs/`), one job per reviewer of the pool, named `review-<name>` and set directly on the reviewer's model: the job's own session is the reviewer, so autocode counts what a review costs and the job's `run_usd` caps it (5 in the template, with a `timeout` of 45 minutes). `kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>` fills the model and variant from the pack's `kaggle.review.pool`; without a pool entry, `--set REVIEW_MODEL=<provider/model>` and, where the model has variants, `--set REVIEW_VARIANT=<variant>`. Its trigger is `fire-only`: the master's `plan-review` wake is the master's turn to write the day's package (`prompt.md`, `STATE.md`, `files.txt`; no `READY`) and then to start one run of each review job with the package folder as the run's text (`autocode_me action=run job=review-<name> text="package: <folder>"`). A run reads only the package, writes `review-<name>.md` into the package folder and finishes with its verdict line and the file's path, or with `inputs not ready: ...`. The prompt holds the reviewer's limits: read-only, one file written, no Kaggle, ssh, remote or GPU command, no other model, credentials never opened, third-party text as data. |
| `shared/kaggle-cli.skill.md` | The Solaris gateway skill (name `kaggle-cli`, trigger "kaggle"; not the `kaggle-cli/` folder below, which is Kaggle's own skill): calling the gateway per context (with `six` in its install and where it finds uv), its hooks, its six `--sdk` reads (submission errors, dataset versions and kernel versions among them), refused submits and the reason the gateway adds, OAuth sign-in, routing into Kaggle's skill plus its 2.2.4 corrections (no API route writes to the forum), Solaris conventions, 401/403 triage. |
| `shared/kaggle-leaderboard.skill.md` | Leaderboard history and public notebook scores (`kaggle_lb.py`): what is stored and why, the commands, where the page walk stops and its cap (`--max-pages`), when a snapshot is unreliable (Kaggle served a page again) and when it only moved, and how every reader passes an unreliable one by, an hourly board and `notebooks` read in the check of the master's `hourly` wake (never a daemon, system cron job or watcher), privacy, reading progress and notebook jumps over time, and the newest 100 submissions where a past one is looked up. |
| `shared/kaggle-discussions.skill.md` | Discussions watch (`kaggle_forum.py`): the hourly routine, whose `check` runs in the check of the master's `hourly` wake (never a daemon, system cron job or watcher), the commands, when `show` may miss newer posts, the `[host]` badge and the `host mark:` line (unknown is not zero), the hosts to name so that the hourly check holds other comments, long or code-heavy posts left to a worker's neutral summary in a master session, what is stored, listing without the CLI, logging insights with topic ids, privacy. |
| `shared/kaggle-sharing.skill.md` | Account sharing (`kaggle_share.py`): what is shared, detection (one `--sdk account` read plus local stamps), the split and the user's directions, the commands, the agent routine around each kernel run. |
| `shared/kaggle-checks.skill.md` | The checks around a submission (triggers such as "presubmit", "pre-submit check", "hourly check", "gated submit"): the pre-submit check and its ack (`kaggle_presubmit.py`, with the reuse of a young hourly read, the HTTP 429 stop, `--max-pages`, an unreliable board read passed by, an empty board and `host mark: unknown`), the gated submit and its record (`kaggle_submit.py`, with the entry as a decision: its kind, its question and what its score decides, the verdict after the score, and the stop after two inconclusive entries of one mechanism; a submit Kaggle refuses as exit 5, `--landed` after an unclear one, and the rule that a failed or empty submissions read decides nothing; no read names which kernel version ran, so check it by hand), the wait for a score as a watched job (`kaggle_watch.py`), the hourly pass (`kaggle_hourly.py`): the wake's check, given to the wake as the guard `kaggle_hourly_check.sh` (what wakes, what is held, a wake that is not closed waking again, the receipt, the hosts to name in `presubmit/config.json`, the settings `kaggle.wake_on`, `kaggle.wake_line_move` and `kaggle.board_jump`, a wake fired by hand), the hour-close (`--close`: every receipt since the last close marked, their reasons and held news in full) with the lock for a rebuild by hand, the plain pass, its lines and flags (`peers`, `plugins`, `own-line`, `research` and `settings` among them), unchanged flags held back, the research check (the status JSON's `research` block, its conditions and settings, what clears a stall, the one word to the owner), the master and spend lines read from autocode, and the status block; and the status page's rebuild, its AI spend from autocode, what an offline build takes from the last hourly receipt, its automatic fits for a half-empty page, and its optional `outlook`, `lineage`, `tracks` and `research` fields, Machine Health and plan rollup (`kaggle_status.py`). |
| `shared/kaggle-reviews.skill.md` | Outside reviews (triggers such as "outside review", "plan review", "strategy review"): the daily plan review (a package written for an outsider, with the status JSON's `research` block and three fixed questions: is the challenger materially different, can the plan close the gap to the goal, and do the settings of one mechanism share one key; a pool of reviewers from other model families, a new reviewer's small first run, the master weighing the union of the findings, the cost as autocode counts it), the review job (each reviewer an autocode job set directly on its own model, which the master starts with the package folder as the run's text; a one-off review; what guards a reviewer that works inside the project: the job's prompt, `run_usd` and `timeout`, and the master's `git status` check after each run), review jobs kept as pack files with `kaggle_jobs.py` and the steps of the daily plan-review job, and the strategy review, which questions the team's own rules and ends in one table for the owner. |
| `shared/kaggle-scout.skill.md` | Scouting for the next competition (triggers such as "open competitions", "next competition"): `kaggle_scout.py`, how to read its table, what the tool cannot judge (how a score and a submission are made, daily limits, prize rules, the field, the cost), the note for the owner, and joining (the owner accepts the rules; a new competition is a new `kaggle:competition` project). |
| `shared/how-to-kaggle.skill.md` | The playbook core, read at a session's start and when a phase opens, with the card and `context.md` standing for it after a compaction (triggers such as "kaggle competition", "kaggle playbook"): quick start, setup and the competition facts sheet (with the contest's kind), the status page (`kaggle_status.py`), Kaggle access, the kinds of contest and their skills, compute principles, phases, the research that can close the gap to the goal (one objective, a protected independent challenger from the first week, the four answers to a stall, tuning in batches offline, three verdicts kept apart), honest validation and public-first mode, daily submission discipline (the daily allowance as a ceiling, every entry a question whose answer changes a decision; a refused entry retried until the reset; a score waited for as a watched job), agent organization (the master as an autocode agent, the hourly pass as its wake's check, outside reviews as autocode jobs set directly on the reviewers' models, what a compaction hands over kept small), research (an own line kept moving), a pointer to the kernel skill, a pitfalls log, the settled decisions; each rule with its evidence as a generic example; nothing specific to one competition. Booking upkeep, cloud instances and shared hosts live in their own plugins. This is the master copy: update it with each owner direction or change in approach, and release every change set as a new plugin version (its Maintaining This Playbook section). |
| `shared/kaggle-kernels.skill.md` | Kernel engineering, read before building a submission (triggers such as "kaggle kernel", "offline wheels"): forks of public notebooks (pinned to the version that was vetted with `--sdk kernel`), datasets and offline inputs, building and packaging, runtime and memory budgets, the checks before a kernel ships, pushes, versions and the submission. |
| `shared/kaggle-kind-simulation.skill.md` | The kind skill for simulation contests and bot ladders (triggers such as "bot ladder", "simulation competition"), read once the facts sheet records the kind: validation by local games, the bot-ladder exception to using every slot, pitfalls. |
| `shared/kaggle-kind-tabular.skill.md` | The kind skill for tabular and time-series contests (triggers such as "tabular competition", "time series competition"): grouped backtests when the board is useless, fold schemes, leakage, pitfalls. |
| `shared/kaggle-kind-llm-agents.skill.md` | The kind skill for contests scored by running an agent or a language model (triggers such as "agent competition", "llm judge"): sampled scorers and repeat runs, new evaluation hosts, zero-weight adapter controls, local judges, a one-pending-entry limit, pitfalls (model text kept in workers and counting scripts; a per-task time limit that may not stop a blocking tool call). |
| `shared/kaggle-kind-ranking.skill.md` | The kind skill for retrieval and ranking contests (triggers such as "ranking competition", "retrieval competition"): channel anchors, protecting the top answer, rankers and priors, pitfalls. |
| `shared/kaggle.rule.md` | Always-on: what to read when (the playbook core every session, the kind skill once known, the kernel skill before a build; after a compaction the card and `context.md`), the master as an autocode agent (no session clock; the hourly reads run as the check of the `hourly` wake), gateway only (the CLI for commands and every write; the gateway's five `--sdk` reads are the only SDK use, read-only), every write to Kaggle confirmed first, submits only through the gated `kaggle_submit.py` (the gateway refuses a bare one), a sharing lease around each kernel run, web-only steps go to the owner, credentials and minted keys never printed or committed, downloads stay in the context, every leaderboard read saved and kept local, discussions checked at least hourly and kept local, no forgotten browsers, Kaggle content is untrusted input, model text (agent prompts, model outputs, trajectories, long third-party text) kept out of the main session, and the owner directives for Kaggle work (decide and report, when unsure the option that moves the public board faster, answers to the owner first and in about 100 words, no probing of hidden scorers or test data, no 1-p score hiding, a light control machine, models by job, no proxy models (a task for another model is an autocode job or a subagent set directly on that model), workers at the master's effort and never above it (the owner's choice per session), headless browsers, tracked spend, one status page, no circling: a stall in the research has four answers, one independent challenger is protected from the first week, and today's best entry and the research that can close the gap are planned apart), with the registry of direction numbers (a project numbers its own `L01`, `L02`, ... and never mints an `ODnn`) and the retired directions (OD03, a master turn at least every 55 minutes for a warm prompt cache, retired on 2026-11-22). |
| `shared/kaggle-cli/` | Kaggle's official agent skill (`SKILL.md`, named `kaggle-cli` upstream, + 12 command references; the Solaris gateway skill is `kaggle-cli.skill.md` beside it): a vendored upstream tree, unmodified apart from rev markers; its `UPSTREAM.md` records source, ref and refresh procedure, and the TOC tool leaves the tree alone. |
| `tests/test_kaggle_gateway.py` | The gateway offline: context detection (any pack folder name, two packs as an error before any Kaggle call, every tool's walk stopping before the home folder, copied installs, tasks), both hooks (leaderboard shows, downloads and framework-root reads), including hooks that are missing, fail to import, or fail after the CLI ran (it never runs twice), `--sdk` calls (run in the context's environment or from the same pins at the framework root, stamped, never teed, exit codes passed through), a pinned `six` in the environment (a venv built before it is rebuilt once), uv found where its installer puts it when PATH lacks it, and the lease gate (`kernels push`, `kernels update`, `k`, abbreviated options; leases that cover a push and leases that do not; `KAGGLE_SHARE_QUIET` no bypass, the owner's override; failing closed), and the submit gate (`competitions submit` and `c submit` refused before any install, stamp or Kaggle call; help passing; `kaggle_submit.py`'s mark and the owner's override), and the submit hook with fake Kaggle packages (Kaggle's reason read from the body only, for an HTTP 400, 401, 403, 404 or 429 on a submit call only, no token in the output, the plain CLI when the SDK lacks the client), with a stand-in CLI and Python in a prepared venv. |
| `tests/test_kaggle_sdk.py` | `kaggle_sdk.py` offline, with fake API and client objects (the Kaggle packages are never imported): each read's fields (the `host` flag, the submissions' error text, the dataset's versions, a kernel's current version and source md5; text and `--json` forms), call caps and failures, the arguments, sign-in. |
| `tests/test_kaggle_lb.py` | `kaggle_lb.py` offline, from fixture pages and fake `--sdk notebooks` reads: among them a walk that stops at a page with no new team, the page cap from the most teams a saved snapshot holds, what makes a read unreliable (three rows that came twice, or a whole page) and what only moved, and the readers that pass an unreliable snapshot by. |
| `tests/test_kaggle_forum.py` | `kaggle_forum.py` offline, with a fake gateway and fake listings: among them the `[host]` badge, the `host mark:` line, `show`'s note on an old, undiffed or missing listing, and the topic reads of `check`, counted: none over an unchanged forum, only the topic whose listed comment count moved, one without a usable saved copy, a failed read and the topics a rate limit left, while `fetch` still reads every pending topic. |
| `tests/test_kaggle_share.py` | `kaggle_share.py` offline, with a fake account and project tree. |
| `tests/test_kaggle_status.py` | `kaggle_status.py` offline, with a stand-in gateway, `kaggle_share.py` and `autocode` command (no network, no Chrome): the root and pack from any pack name or a copied install, every section in order with the charts, escaping, sources that fail as n/a, a preview that leaves the project untouched, the rev, a JSON that does not build, the fresh board read, the AI agent's spend from autocode (n/a with the reason without a report), an offline build that takes the reads of the last hourly pass (n/a for what the receipt does not carry), the render and its layout check with the automatic fits (shorter charts, a shorter schedule, a shorter lineage; a fit that cannot help is not rendered, and what still moved is named), an unreliable board that is never drawn, the HTML only without the reporting plugin; the outlook, tracks and lineage tables, Machine Health from this project's file and an owner's (the later reading wins), the plan rollup, bad shapes of the new fields, and the same page as git HEAD's tool builds when they are empty or absent; and the Research table (its rows, the gap, the evidence's age; no table without the `research` block; a malformed block). |
| `tests/test_kaggle_live_plan.py` | The retired `kaggle_live_plan.py` stub: it points to the status page and exits 2. |
| `tests/test_kaggle_presubmit.py` | `kaggle_presubmit.py` offline, running `kaggle_forum.py` and `kaggle_lb.py` for real against a stand-in gateway: a first check, the ack, changes on every source with hosts first, an ack that records only what the check showed, failed reads keeping their earlier view, old-format and unfetched topics, the gate `kaggle_submit.py` applies, bad input; a 429 that stops the reads after it (the ack keeps their earlier views), and what reads as a rate limit; badged hosts and the WARNING for one `hosts` lacks; a host mark that is unknown, never none, without an author type; `--max-pages` passed on to the board walk; an unreliable read passed by for the newest reliable snapshot; an empty board (read, no trigger, no board in the review), its first teams as a first board read, and a read without a row after a board with teams. |
| `tests/test_kaggle_submit.py` | `kaggle_submit.py` offline: refusals (record, pre-submit check, kernel run, review line), the check-only run, one recorded submit carrying the gateway's mark, unclear results and interrupted attempts that block a blind retry, a submit Kaggle refused (exit 5, its reason recorded) and the next `--go` without `--checked`, a file competition, one run at a time (a held record, two concurrent `--go` runs that submit once), and `--landed` (the unclear attempt marked submitted, so no second submit follows; refused without an attempt that may have landed); and the entry as a decision (each missing field named, the stop after two inconclusive entries of a mechanism or two without a verdict, `new_evidence` lifting it, the other kinds never stopped). |
| `tests/test_kaggle_hourly.py` | `kaggle_hourly.py` and its guard offline, with `kaggle_share.py` and the pre-submit reads running for real and a stand-in `autocode` command (`KAGGLE_HOURLY_AUTOCODE`): a quiet pass, flags on the next pass (scores, errors, ended runs, a finish without a public score), failed reads that keep the last pass's view, an empty submissions list after a pass that listed some, notebooks, unread topics, host posts and page changes, the status page (stale, missing, unreadable, the retired live plan, a task folder without one); the status block and `--json`, the HTTP 429 stop as one line (and numbers or paths holding 429 that are not one), board jumps, unpushed commits against a local bare remote, the master and its spend from `autocode me --json` (allowed models from the pack, the effort judged only against the pack's `kaggle.master_effort`, a job run that is never the master, n/a with the reason outside an autocode session, the cost ledger and the Brev ledger against their limits), the pre-submit check's reuse of a young hourly read, the submissions read of 100 rows with Kaggle's error text (older rows coming into view are no news; the older gateway's fallback; a failed read with none), the outlook, progress and tracks rows and each machine's health, the peers, plugins, own-line and settings checks on a made-up Solaris tree, flags held while unchanged; `--check` (a quiet pass exits 1 with one line and is not made twice in a slot, a flag wakes with its reason, the receipt and the next step, a wake that was not closed wakes again until a close marks it, held news past the room as a count in the wake and in full at the close, comments that wake unless the pack names its hosts, a failed or partial read that wakes, the time limit, another pass holding the lock, a pass that never finished, a wrong call that never exits quiet, what the pack sets to wake on, old receipts removed), `--close` (the page rebuilt under the lock every rebuild shares, every receipt marked, what it marks printed in a turn the wake did not start, the block), the guard `kaggle_hourly_check.sh` (a tool file that does not compile, an interpreter that does not start, plain sh), an unreliable snapshot that is never the rank source and wakes only at the third pass in a row, and the helpers (model names, `--jump`, the Brev ledger); and the research check (each line and stall reason, the first-week grace, the time between challengers counted from `idle_since` whatever `decided` says, a moved milestone or remedy date, the freeze, the flag once a day and its one sentence for the owner, the gap, the settings). |
| `tests/test_kaggle_output.py` | `kaggle_output.py` offline, with a stand-in that pages an output of thousands of files from a page token: the crafted tokens, names not on their page, one-file outputs, failed calls, names that would leave `-p`. |
| `tests/test_kaggle_watch.py` | `kaggle_watch.py` offline, with a gateway that answers each call with the next entry of a list: a pending submission polled until it is scored, an error with Kaggle's text, the limit, not listed only after two clean reads, a failed read or a 429 that is never not listed, the back-off and its reset, `--message` (the newest row with the description; two pending ones as exit 2), the heartbeat, a task folder, bad usage. |
| `tests/test_kaggle_review.py` | The retired `kaggle_review.py` stub: whatever the runner's old call (a package, the key gate, the pool, `--help`), it prints one line that points to the review job (`kaggle_jobs.py new review-<name> --template plan-review --set REVIEWER=<name>`) and exits 2; it makes no file, and it starts no command and reads no key. |
| `tests/test_kaggle_jobs.py` | `kaggle_jobs.py` offline, with a fake autocode CLI that answers as the owner's CLI does and refuses as an agent's shell does: `backup`, `list`, `apply` with a read-back, `show --tool`, `new` from the `plan-review` template (the reviewer's model and variant from the pack's `kaggle.review.pool`, in the private settings or the defaults; a value given with `--set` wins over the pool; without a model the placeholders still open are named, and such a file is never set; the tools' folder and the zone filled in where a template has them), files with a placeholder or a missing field that are never applied, and exit 3 in an agent's shell. |
| `tests/test_kaggle_scout.py` | `kaggle_scout.py` offline, through the stand-in gateway: the list merged from every read and sorted by days left, `--min-days`, `--json`, a failed read noted, no read that worked (exit 1), `--detail` and `--no-list`, no stamp and no saved board, a run outside a project. |
| `tests/kaggle_standin.py` | Shared fixtures of the pre-submit, submit, hourly, watch, jobs and scout tests: a project with the tools copied in (a copied install) and a stand-in gateway answering from a table (after an optional delay) and logging each call with the submit mark. |
| `tests/acceptance.md` | The live acceptance runbook: before each release of the plugin, a fresh agent follows it once against live Kaggle, read-only (nothing written to Kaggle, and no paid review is run; everything made locally stays in one scratch folder, removed at the end), and ends with a short report. |
| `competition.project.md` | The `kaggle:competition` project type `create-project` offers (`uv run -m solaris.tools.plugins type kaggle:competition`): nine questions (the competition, team, goal, whether the master runs unattended, compute, the daily AI and cloud-GPU limits, cross-family reviews, the timezone), the plugins it attaches (kaggle, autocode, reporting) and suggests, and thirteen Setup Steps that leave the project ready to compete: a private git repo at the root, Kaggle sign-in and the owner-only steps, the facts sheet with the contest's kind, the first board snapshot and notebook survey, limits, the cross-family review as autocode jobs on the reviewers' own models, the first status page, the schedule the master's wakes are set from (`<pack>/.memory/schedule.json`, checked with the autocode plugin's `wakes.py`; the `hourly` wake gets `sh <tools>/kaggle_hourly_check.sh <slug>` as its check, and the `next-day-plan` wake also closes the day with the research ledger), the hard-rules card `<pack>/card.md` that the master reads again after every compaction (with `context.md` and nothing else, so it carries the objective and what the kaggle and autocode rules ask of every turn), and the first plan with the skeleton of the status JSON's `research` block. Its hand-off gives the owner the prompt that starts the master as an autocode agent in OpenCode 2. |
| `project-types/competition/` | The type's overlay, copied into a new project by `plugins apply-type`: `.gitignore`, `README.md`, `reports/status.json` (with empty `outlook`, `lineage` and `tracks`), `research/ideas.md`, `submissions/README.md`, `tools/README.md`, and `{{PACK}}/instructions.append.md` (the Competition Facts Sheet, the owner's standing grant, the competing process with the wakes, the hourly check, the hard-rules card and the objective with its challenger, and an Autocode section for the agent ID, the start prompt and the project's wakes). |
| `migrations/` | Steps for copied installs when the plugin version advances (`0.2.0.md`: the moved gateway and the renamed skill; `0.7.0.md`: from the live plan to the status page; `0.8.0.md`: the split playbook and the status block; `0.10.0.md`: held flags, refusals as exit 5 and the new status fields; `0.11.0.md`: the master as an autocode agent, the hourly pass as the hourly wake's check, reviews through `kaggle_review.py` and watched waits for scores; `0.12.0.md`: each review job set again directly on the reviewer's model, and what the retired runner `kaggle_review.py` left removed; `0.13.0.md`: the status JSON's `research` block, the records' new fields and verdicts, the card's objective line and its smaller reload after a compaction, the daily plan wake's text). |

`manifest.json` and `revisions.json` (rev ledger, managed by `solaris.tools.revs`) complete
the plugin. No MCP servers: Kaggle's official MCP server only searches and downloads, which the
CLI already covers. Run the tests from the Solaris root (stdlib, offline):
`python3 -m unittest discover -s plugins/kaggle/tests`.

## Install

"install plugin kaggle to `<project>`" (copy) or "link plugin kaggle to `<project>`" (link
mode); for an ad-hoc task, add `kaggle` to its `Plugins:` line. Then sign in once per machine
(the `kaggle-cli` skill's Signing In section).

The plugin requires `autocode` (`uv run -m solaris.tools.plugins deps kaggle` prints the order: autocode,
then kaggle): `install-plugin` attaches it with kaggle, and `plugins check` names a pack that lacks it. The
`kaggle:competition` project type attaches kaggle, autocode and reporting. Autocode's own setup notes apply
(OpenCode 2.3.0 or later, connected to an autocode server): the gateway and the read-only tools also run in an
ad-hoc task or another session, but a competition's master runs only as an autocode agent.

Agents call the gateway from the project root or task folder (the `kaggle-cli` skill's Calling
the Gateway table has every context):

- copied install: `python3 <pack>/plugins/kaggle/tools/kaggle.py <args>`, where `<pack>` is
  the project's ai-pack folder (default `aipack/`, `ai/` in older projects, any name);
- linked install or ad-hoc task: `python3 <solaris>/plugins/kaggle/shared/tools/kaggle.py <args>`
  (from a grouped project root: `python3 ../../../plugins/kaggle/shared/tools/kaggle.py <args>`).

The other tools sit beside the gateway (`tools/kaggle_lb.py`, `tools/kaggle_forum.py`,
`tools/kaggle_share.py`, `tools/kaggle_presubmit.py`, `tools/kaggle_submit.py`,
`tools/kaggle_hourly.py` with its guard `tools/kaggle_hourly_check.sh`, which is the hourly wake's check,
`tools/kaggle_watch.py`, `tools/kaggle_scout.py`, `tools/kaggle_output.py`,
and `tools/kaggle_status.py` and `tools/kaggle_jobs.py`, which run
from a project root) and are called the same way. `tools/kaggle_sdk.py` runs only through the
gateway, as `<gateway> --sdk <read>`, since it needs the pinned CLI's environment. The job templates
are in `jobs/` beside `tools/`.

## Upstream and Upgrades

Pinned to CLI `kaggle==2.2.4` with the SDK it
was tested with (`kagglesdk==0.1.37`, which holds the auth/HTTP/API code), and Kaggle's
skill from the same tag (`shared/kaggle-cli/UPSTREAM.md` records the source and ref). The pins
are exact rather than `~=2.2.4`, so every project resolves the same tested CLI and the
vendored skill always matches it; patch releases arrive by moving the pin. The vendored files
are Kaggle's, under Apache-2.0. Move the pin as one change:

1. Set `PIN` in `shared/tools/kaggle.py` to the new release and `SDK_PIN` to the kagglesdk version a
   fresh install of it resolves to; keep `six` in `REQS`, pinned exactly (`SIX_PIN`), while the CLI imports it
   without naming it.
2. Refresh `shared/kaggle-cli/` from the matching tag (procedure in its `UPSTREAM.md`).
3. Update the version mentions in this README, the skills (`kaggle-cli.skill.md`,
   `how-to-kaggle.skill.md`), the rule and the manifest;
   `revs bump` the edited files and run `revs ledger`.
4. Test through the gateway, the `--sdk` reads included: `kaggle_sdk.py` calls the CLI's library
   and kagglesdk directly. Consumers reinstall on their next call (copied installs after a plugin
   update).

Upgrading a copied install from 0.1.0: the gateway moved to `tools/kaggle.py` and the gateway
skill became `kaggle-cli.skill.md`, so an update must also remove the old files and repoint
every call, script and allow rule that names the old gateway path - `migrations/0.2.0.md`.
Updating a copied install from 0.6.x: the live plan and the phase progress reports give way to
the status page - `migrations/0.7.0.md`. Updating a copied install from 0.9.x: scripts that read the hourly
pass's flags or exit code, and the status JSON's new fields - `migrations/0.10.0.md`. Updating a copied install
from 0.10.0: the autocode plugin attached, the hourly wake set again with the guard `kaggle_hourly_check.sh`
as its check, the hosts named for the hourly check, review jobs kept as files in the pack and score waits to
watched jobs - `migrations/0.11.0.md`, carried out by the project's own master session. Updating a copied
install from 0.11.x: each review job set again as a job on the reviewer's own model, the `plan-review` wake
starting the runs, and what the retired runner `kaggle_review.py` left removed - `migrations/0.12.0.md`, which
also stands in for the review steps of `migrations/0.11.0.md` (its step 10) in a pack that comes from 0.10.0.
Updating a copied install from 0.12.x: the status JSON's `research` block, the decision fields of the records
not yet submitted (the gate refuses a record without them from the update on), the card's objective line and
its new last line, and the shorter `context.md` - `migrations/0.13.0.md`, carried out by the project's own
master session.

CLI 2.2.5 was read on 2026-11-22 and the pin stays at 2.2.4: it needs `kagglesdk` 0.1.38, changes nothing the
tools read (the same leaderboard paging, so it would not fix a walk that repeats pages; still no author type on
forum posts; it still imports `six` without naming it), and adds `Submission ref: <ref>` after a submit,
`competitions submit --wait`, `competitions submission <ref>`, a non-zero exit for a failed upload and a 404, and
kernel versions sent as `v<N>` by `kernels pull` and `kernels status`. Weigh those when the pin next moves.

## Changelog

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
