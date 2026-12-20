# rev. 6

"""kaggle_status: the single status page of a Kaggle competition project.

The one page the owner reads (it replaces the live plan and the phase progress reports): the current state (first the
research lines with their last and next results, what runs where and the next entry; then the headline, the outlook,
the work tracks, the research and the best-score lineage), the leaderboard progress of the team and the top
teams, the plan and timeline, the spending, the resources with what they are used for and the machines' health, the
open questions and the suggestions. The master edits reports/status.json by hand; this tool adds
the live figures, raises the JSON's rev, writes the HTML and renders the PDF.

    python3 <plugin-dir>/tools/kaggle_status.py                 raise the rev, write the HTML, render the PDF
    python3 <plugin-dir>/tools/kaggle_status.py --keep-rev      the hourly rebuild: fresh live figures, same rev
    python3 <plugin-dir>/tools/kaggle_status.py --no-render     the same, HTML only
    python3 <plugin-dir>/tools/kaggle_status.py --offline       no Kaggle calls: the saved board snapshots only
    python3 <plugin-dir>/tools/kaggle_status.py --out FILE      a preview: HTML only, offline, the project untouched

Run it from the project root (or pass --root), unsandboxed: it reads the Kaggle API through the gateway and renders
with Chrome (about 10 s). It writes <root>/reports/html/status.html and, when the reporting plugin is attached
(<pack>/plugins/reporting/assets/render.sh), renders <root>/reports/status.pdf: a living document, so each build
stops at the render and its layout check. The check can fail from live data alone, as a table grows by a row. When
it finds a half-empty page (a block that did not fit moved to the next page), the build tries up to five automatic
fits, one at a time: shorter charts; then a shorter schedule in two steps (the Earlier Plan Items table keeps its
newest 8, then 4, rows and folds the older ones into one "Before <day>" row, and the Coming Schedule shows the next 6,
then 4, events); then a shorter Best-Score Lineage in two steps (the newest 7, then 5, steps). Each fit is rendered
beside the page (reports/status-short.pdf) on top of the fits already kept, and kept only when it leaves fewer
half-empty pages; a fit that cannot help (its blocks come after the block that moved, or it changes nothing) is not
rendered. The output names each fit tried, what it trimmed and whether it was kept; after a fit that was not kept
it repeats the kept page's check as "the page as kept: layout check: ...", so the last layout check in the output is
always that of the page that stays. The trims show on the page too (the folded row, the "newest N of M steps" note,
"Coming Schedule (the next N of M events)"), and the status JSON is never changed. So the page that stays is the
layout with the fewest half-empty pages of those rendered (of two with as many, the one trimmed less), and its PDF
is always written. When that page still does not pass the check, the output ends with one line, "layout warning
(the PDF is written, this is not a failed build): ...": how many half-empty pages are left, of how many layouts
tried, and for each the block that moved off it and the blocks that page holds, so the writer knows what to
shorten; runts the check found are counted in it with their pages. A layout warning is not a failed build: the
check itself is never relaxed, and the exit code stays 0 for a page that rendered. Naming the block
reads the PDF's text with poppler's pdftotext, which the layout check needs too. The page carries private operations
data (machines, spend): the project keeps it out of git with reports/status*.pdf and reports/html/status*.html in
.gitignore, which also cover the fit a killed build can leave (the next build removes it); it reaches the owner
through file sync.

Found or passed as flags:
  root        --root, else the nearest folder up from the working directory (never the home folder or one above it)
              with exactly one child folder <pack> holding an ai-pack manifest.json (<pack> is the project's ai-pack
              folder: default aipack/, ai/ in older projects, any name; two such folders are an error), else the
              project of a copied overlay (<project>/<pack>/plugins/kaggle/tools/)
  status      --status, else <root>/reports/status.json
  slug        --slug, else the JSON's "competition", else the only competition with saved leaderboard snapshots
              (kaggle_lb.py's store: <root>/__data/kaggle/<slug>/leaderboard/, or $KAGGLE_LB_DIR/<slug>/)
  team        --team, else the JSON's "team": the team name on the board (without it the team's place is n/a)
  timezone    --tz, else the JSON's "timezone", else $TZ, else this machine's zone; every time shown is in it
  gateway     --gateway, else the kaggle.py beside this file; kaggle_share.py is taken from beside the gateway
  render env  the JSON's "render_env", relative to the root: a shell file sourced before render.sh (one that puts
              node and Chrome on PATH, say)
  schedule    the JSON's "schedule", plus its "clock" (relative to the root): a Python file whose top-level DAILY and
              DATED list literals are read with ast, never run; every schedule time is in the timezone above
  hosts       <pack>/.memory/hosts.json (the resource-sharing inventory, a list or one under "hosts": name and gpus
              are read)
  lease ends  <pack>/.memory/lease-ends.json: {"read": "<ISO UTC>", "ends": {"<host>": "<ISO UTC>"}}
  host health <pack>/.memory/host-health.json (resource-sharing's hosthealth.py): {"checked": "<ISO>", "hosts":
              {"<host>": {"health": "ok|warn|bad", "gpus": 8, "gpus_visible": 8, "busy": 0.97, "xid_new": 0,
              "temp_max_c": 71, "notes": ["..."], "checked": "<ISO>"}}}; a machine another project shares with this
              one (resource-sharing's seen list <pack>/.memory/resource-sharing-seen.json) is read from that
              project's file, found by the seen list's "folder" under the Solaris tree; without any such file the
              page shows no machine health
  plan days   "kaggle.status_plan_days" in <pack>/.memory/config.json, else <pack>/defaults.json (default 3): plan
              items from the start of the day that many days back are listed in full, older closed ones counted
  page hours  "kaggle.status_min_hours" in <pack>/.memory/config.json, else <pack>/defaults.json (default 6): the
              least hours between two builds of the page, which kaggle_hourly.py's hour-close keeps to. This tool
              only names it on the page ("rebuilt at an hour-close, at most every 6 hours"; 0: "rebuilt at every
              hour-close"); a value that is no number, or one below 0, is said and 6 is shown
  costs       <pack>/.memory/spend.jsonl, one JSON line per cost other than the AI agent's own spend:
              {"day": "YYYY-MM-DD", "category": "cloud GPU", "usd": 1.5, "what": "<what it paid for>"}
  AI agent    the spend of this session's autocode agent, the master, from `autocode me --json` (its
              agent.cost: today_usd and total_usd, the job runs' share of each in runs_today_usd and
              runs_total_usd, autocode's own daily cap daily_usd and what is left of it, left_usd). Autocode gives
              today's spend (its server's day) and the total only, so the agent has a row in the totals with n/a
              for the last 7 days, and the chart draws the cost ledger alone. Outside an autocode session (no
              AUTOCODE_SESSION in the environment), when the command does not run or gives no report, for a
              session that is not registered and for a job's run (not the master), the figure shows n/a with the
              reason. KAGGLE_HOURLY_AUTOCODE names another command to run in place of `autocode` (the tests; a
              .py file runs under this Python): the variable kaggle_hourly.py reads, so one setting covers a pass
              and the page it rebuilds. The command's output is never printed
  AI budget   "ai.daily_budget_usd" in <pack>/.memory/config.json, else <pack>/defaults.json: the pack's daily
              limit for the master's autocode spend, named beside the spend when set
  ideas       the newest entries of <pack>/.memory/improvements.md: the bold title of each top-level "- **...**"
  runs        the run records <root>/__data/kaggle/<slug>/runs/<id>.json (kaggle_runs.py's store, one JSON object
              per run of a job, a worker or a script; this tool only reads them): those whose "state" is ready,
              running or waiting are the rows of What Runs Where, with their "what", "line", "owner", "where",
              "deadline", "waits_on" and "next" (with "needs" when it is master or owner). Since is "started_at"
              for a running one, "ready_at" for a ready one, "updated_at" for a waiting one. A file that is no JSON
              object, or whose name is no run ID, is passed over

Live data is read at build time and shown as n/a when a source fails: the newest full leaderboard snapshot (first a
fresh read through kaggle_lb.py when the newest saved one is over 30 minutes old), the team's submissions
(`competitions submissions <slug> --format json --page-size 100`: the newest 100, since the CLI's default of 20 loses
the best one once the team has made more; a description "<id>: <what>" names the submission) and the
account's GPU week and sessions (`kaggle_share.py status --json`). A board snapshot that kaggle_lb.py marked
unreliable (its pages repeated teams, so its ranks cannot be trusted), or an older one that holds duplicate rows, is
never drawn: the page shows the newest full snapshot that is reliable, and an unreliable newest read is read again
at the next build. --offline and a preview (--out) skip all three
Kaggle reads and draw from the saved snapshots: they never call the gateway (which can create or rebuild the
project's Kaggle venv). An offline build still shows the submissions and the GPU week when the hourly pass read
them a short while ago: kaggle_hourly.py keeps each finished pass's reads in its receipt,
<root>/__data/kaggle/<slug>/hourly/<YYYYMMDDTHH>Z.json, as "raw": {"at": "<ISO time>", "submissions": <the
document of the gateway's --sdk submissions read>, "account": <what kaggle_share.py status passes on of the --sdk
account read: {"fetched_at", "quota", "calls", "errors"}>}; a read the pass did not make, or that failed, is left
out. The newest receipt that has a "raw" is taken when its "at" is under two hours old; its documents go through the
code that parses the live reads, and each part of the page drawn from them (the day's slots, the latest and the best
submission, the GPU week) names the read's time. What that receipt does not carry stays n/a: the sessions in use
always, the submissions or the GPU week when that read is missing.

Status JSON. Every field is optional. Text fields may carry <b>, <i> or <code>; any other markup in them, names
and live data are escaped.
  {
    "rev": 1,                                  raised by every build unless --keep-rev or --out
    "title": "<Competition>",                  the H1, plain text (default: the project name)
    "subtitle": "Project Status",              under the title, before the rev
    "intro": "...",                            the paragraph under the title (a generic one by default)
    "competition": "<slug>", "team": "<team name>", "timezone": "<IANA zone>", "tz_label": "PT",
    "render_env": "<file>", "clock": "<file>", see above
    "daily_slots": 5, "reset_utc": "00:00",    the day's submission limit and its reset time in UTC
    "start": "YYYY-MM-DD",                     the project's first day, for the spend totals (default: the first
                                               saved board or cost)
    "phase": "Phase 2: <goal>",                the text before the first colon is the headline's value
    "summary": "...",                          the state in a few plain sentences, under the headline table
    "notes": ["...", ...],
    "owner_actions": ["...", ...],             what the owner must do (none: nothing)
    "outlook": {"at": "<ISO>", "lines": [{"when": "in 3 days", "score": "0.45-0.47", "rank": "#40-80",
                "basis": "..."}]},             the expected best score and rank; when: "in N days" (dated from
                                               "at"), a day, "final" or any text
    "lineage": [{"entry": "236", "score": "0.451", "gain": "+0.007", "origin": "own|public", "what": "..."}],
                                               the new bests, oldest first; a missing gain is the step from the
                                               entry before; the gains are summed for own work and public material
    "tracks": [{"name": "...", "state": "running|paused|done|dropped", "last_gain": "YYYY-MM-DD", "note": "..."}],
                                               one line per work track (last_gain null: none yet)
    "research": {"deadline": "YYYY-MM-DD", "target": {"score": "0.445", "what": "gold on the public board"},
                 "error": "the largest measured error the current best cannot fix, with its number",
                 "challenger": {"name": "...", "differs": "what is materially different from the current best",
                                "state": "running|blocked|stopped|none", "started": "YYYY-MM-DD",
                                "milestone": "the next result that can be checked", "milestone_by": "YYYY-MM-DD",
                                "latest_start": "YYYY-MM-DD", "evidence": "<a file or folder its work writes>",
                                "blocker": "...", "remedy": "...", "remedy_by": "YYYY-MM-DD"},
                 "decided": {"at": "YYYY-MM-DD", "what": "the last result that changed a decision",
                             "evidence": "<path>"},
                 "freeze": {"at": "YYYY-MM-DD", "why": "...", "owner": "the owner's words with their date"},
                 "lines": [{"name": "short name", "state": "running|blocked|waiting|done|dropped",
                            "who": "job or agent", "where": "machine", "waits_on": "", "started": "YYYY-MM-DD",
                            "next": {"what": "the next real measurement", "by": "YYYY-MM-DD"},
                            "last": {"at": "YYYY-MM-DD", "what": "what was measured",
                                     "result": "+0.012 vs the base, 40 games", "evidence": "<path>"}}]},
                                               the research that can close the gap to the goal, kept by the master and
                                               checked by kaggle_hourly.py (its checks `research` and `lines`).
                                               "lines" lists every research line that runs or waits, the challenger
                                               among them: with it the page opens Current State with a Research
                                               table, a row per line: its state, its last result with the date
                                               ("none yet" without one, with the day it started), its next result
                                               with the date it is due ("not set" for a line that is not done or
                                               dropped), who works on it and where, and what it waits on (a blocked
                                               or waiting line that names nothing reads "not said"); a result is a
                                               real measurement, a number on real data or a real scorer. The table of
                                               the rest of the block stands under it, in the same Research block;
                                               without "lines" it stands after the work tracks. It has a row for each
                                               of these the block has: the target with the gap to it ("needs +X", from
                                               the newest lineage score), the largest error, the challenger (its
                                               state, its name and what differs; a blocked one also its blocker and
                                               remedy), its milestone and date, the age of its evidence, the last
                                               decision and the freeze. Every date is a day or an ISO time. The
                                               evidence is a path
                                               from the project root to a file or folder inside the project (a link
                                               such as __out is followed): its time is the file's modification time,
                                               a folder's the newest among its direct entries, and a time in the
                                               future counts as now; a path with nothing there reads "not found".
                                               Each of target, challenger, decided and freeze is an object (a plain
                                               text is taken as its what, state, what and why); no block, no table.
                                               A line is an object (a plain text is its name), and so are its next
                                               and last (a plain text is the next's what and the last's result)
    "next_entry": {"what": "the blend of A and B", "when": "YYYY-MM-DD HH:MM", "expected": "0.452 to 0.455"},
                                               the next submission: one line "Next entry" under the top tables (a
                                               plain text is its what); when: a day or a time, else any text
    "plan": [{"when": "YYYY-MM-DD HH:MM", "what": "...", "status": "done"}],   when: a day or a time, else any
                                               text; an item older than the plan days (see above) is counted per
                                               day, then per week, instead of listed, when its status starts with a
                                               closed word (done, finished, complete(d), closed, dropped,
                                               cancel(l)ed, skipped, superseded, replaced, retired, abandoned,
                                               merged, rejected, no-go, n/a) and names no later step (next,
                                               pending, to do, queued, waiting, awaiting); any other status, an
                                               empty one included, stays listed; the JSON keeps them all
    "schedule": {"daily": [["HH:MM", "<tag>"], ...], "dated": [["YYYY-MM-DD HH:MM", "<tag>"], ...]},
    "labels": {"<tag>": "<label>"},            schedule labels (default: the tag, dashes as spaces)
    "daily_budget_usd": 60,                    the whole day's spend budget, drawn on the spending chart
    "resources": [{"name": "...", "kind": "machine", "what": "...", "from": "...", "until": "...",
                   "cost": "$2.10 an hour", "status": "...", "uses": [{"when": "Oct 3", "what": "..."}]}],
                                               a host from hosts.json or lease-ends.json joins its row by name
    "questions": ["...", {"text": "...", "since": "...", "note": "..."}],
    "suggestions": [{"kind": "framework|procedure|resources", "text": "..."}],
    "top_teams": 8                             teams drawn beside ours, the best on the newest board
  }

A minimal example:
  {"competition": "my-competition", "team": "My Team", "timezone": "America/Los_Angeles",
   "phase": "Phase 1: a first honest baseline",
   "plan": [{"when": "2026-10-06 09:00", "what": "Submit the baseline", "status": "pending"}]}

Exit codes: 0 built (and rendered when the plugin is attached; a layout warning is still 0), 1 the render failed,
2 bad usage or a status JSON that does not build (nothing written then). Stdlib only.
"""
import argparse
import ast
import glob
import gzip
import html
import json
import math
import os
import re
import subprocess
import sys
from datetime import date, datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
E = html.escape
NA = '<span class="pending">n/a</span>'
TZ = timezone.utc  # set in main()
NAME = "status"
# the shorter-chart try renders beside the page: the page's .gitignore patterns (reports/status*.pdf,
# reports/html/status*.html) cover its files too, and a build first removes any a killed build left
SHORT = NAME + "-short"
# a saved board newer than this is not read again; at most this many boards are drawn, spread over the history
FRESH_MINUTES = 30
MAX_BOARDS = 200
# teams drawn beside ours, days of spending bars, improvement titles listed
TOP_TEAMS = 8
SPEND_DAYS = 14
IDEAS = 5
# plan items with such a status are drawn as done on the timeline
DONE_RE = re.compile(r"\s*(done|complete|finished|cancel|dropped|skipped|superseded|retired)", re.I)
# an older plan item is counted, not listed, only when its status starts with a closed word and names no later step;
# any other status, an empty one included, keeps it listed
CLOSED_RE = re.compile(r"\s*(done|finished|complete|completed|closed|dropped|cancell?ed|cancel|skipped|superseded|"
                       r"replaced|retired|abandoned|merged|rejected|no.?go|n/a)(?![\w/-])", re.I)
LATER_RE = re.compile(r"\b(next|pending|to.?do|queued|waiting|awaiting)\b", re.I)
# days of plan items listed in full, unless the pack's setting says otherwise
PLAN_DAYS, PLAN_DAYS_KEY = 3, "kaggle.status_plan_days"
# the least hours between two builds of the page (kaggle_hourly.py's hour-close keeps to it): named on the page
MIN_HOURS, MIN_HOURS_KEY = 6, "kaggle.status_min_hours"
# best-score steps listed (the totals count them all); host health files, this project's and a sharing project's
LINEAGE_ROWS = 10
HEALTH, SEEN = "host-health.json", "resource-sharing-seen.json"
# a machine's health reading older than this shows its age (hosthealth.py's stale_h)
HEALTH_OLD_HOURS = 3
ORIGINS = {"own": "Own work", "public": "Public material"}
# color-blind-safe series colors (the Okabe-Ito palette); team lines skip its orange, too close to the gold line
COLORS = ("#0072b2", "#e69f00", "#009e73", "#d55e00", "#56b4e9", "#cc79a7", "#7f7f7f", "#8c6d31")
TEAM_COLORS = ("#0072b2", "#009e73", "#d55e00", "#56b4e9", "#cc79a7", "#7f7f7f", "#8c6d31", "#2b8c8c")
MEDALS = (("gold", "#c9a227"), ("silver", "#8c959d"), ("bronze", "#b0703c"))
GRID, AXIS = "#e4e3df", "#555555"
# chart heights in a 760-wide viewBox: the normal layout, and the shorter one tried when a chart that did not fit
# left a half-empty page
HEIGHTS = {"score": (236, 176), "rank": (132, 100), "spend": (168, 124)}
# submissions read: the CLI's default page is the newest 20, which loses the best one after that many
SUBMISSIONS_PAGE = 100
# this session's autocode agent is read with `autocode me --json`; AUTOCODE_ENV names another command to run in its
# place (the tests; a .py file runs under this Python): the variable kaggle_hourly.py reads, so one setting covers a
# pass and the page it rebuilds. A job's run registers with a description that starts with RUN_PREFIX
AUTOCODE_ENV, AUTOCODE_SECONDS, RUN_PREFIX = "KAGGLE_HOURLY_AUTOCODE", 20, "run of job "
# the pack's daily limit for the master's autocode spend (the key kaggle_hourly.py checks it against)
AI_KEY = "ai.daily_budget_usd"
# an offline build takes the Kaggle reads the newest hourly receipt carries when they are under this many hours old;
# a receipt is <root>/__data/kaggle/<slug>/hourly/<YYYYMMDDTHH>Z.json, and only the newest few can be that young
RECEIPT_HOURS, RECEIPTS_READ = 2, 4
RECEIPT_RE = re.compile(r"\d{8}T\d{2}Z\.json")
# events listed under Coming Schedule
EVENTS = 8
# a run record is <root>/__data/kaggle/<slug>/runs/<id>.json (kaggle_runs.py's store); the open ones are listed under
# What Runs Where in this order of their states, at most RUN_ROWS of them
RUN_RE = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\.json")
RUN_OPEN = ("running", "waiting", "ready")
RUN_ROWS = 15
# a research line in one of these states waits: its row says on what
LINE_WAITS, LINE_CLOSED = ("blocked", "waiting"), ("done", "dropped")
# the page's blocks in document order: (key, what the output calls it, the block's first line as pdftotext prints it).
# The page after a half-empty one opens with the block that moved; a chart is known by its caption. With research
# lines in the status JSON the Research block opens the page, before What Runs Where: no fit shortens a block that
# stands before either place
BLOCKS = (
    ("runs", "the What Runs Where table", r"What Runs Where"),
    ("entry", "the Next entry line", r"Next entry: .*"),
    ("headline", "the headline table", r"Metric\s+Value\s+Note"),
    ("outlook", "the Outlook table", r"Outlook( as of .*)?"),
    ("tracks", "the Work Tracks table", r"Work Tracks"),
    ("research", "the Research table", r"Research"),
    ("lineage", "the Best-Score Lineage table", r"Best-Score Lineage"),
    ("board", "the Leaderboard Progress heading", r"\d+\.\s+Leaderboard Progress"),
    ("score", "the score chart", r"Figure \d+\. Public score of our team\b.*"),
    ("rank", "the rank chart", r"Figure \d+\. Our place over time\b.*"),
    ("plan", "the Plan and Timeline heading", r"\d+\.\s+Plan and Timeline"),
    ("timeline", "the timeline chart", r"Figure \d+\. The next seven days\b.*"),
    ("items", "the plan table", r"#\s+When \(.*?\)\s+What\s+Status"),
    ("rollup", "the Earlier Plan Items table", r"Earlier Plan Items"),
    ("events", "the Coming Schedule table", r"Coming Schedule( \(.*\))?"),
    ("spending", "the Spending heading", r"\d+\.\s+Spending"),
    ("totals", "the spend totals table", r"Category\s+Today\s+Last 7 days\b.*"),
    ("spend", "the spending chart", r"Figure \d+\. Spend per day\b.*"),
    ("costs", "the Largest Costs table", r"Largest Costs in the Last 7 Days"),
    ("resources", "the Resources heading", r"\d+\.\s+Resources"),
    ("machines", "the resources table", r"Name\s+Kind\s+What it is\b.*"),
    ("health", "the Machine Health table", r"Machine Health"),
    ("questions", "the Open Questions heading", r"\d+\.\s+Open Questions"),
    ("suggestions", "the Suggestions heading", r"\d+\.\s+Suggestions"),
    ("ideas", "the newest improvement entries", r"Newest Entries in .*"),
)
# the automatic fits tried in this order after a render that left half-empty pages: (what the output calls it, the
# blocks it shortens, whether the block that moved may be one of them (a chart shrinks; a table that moved does not
# fit better with fewer rows), the settings it adds to those of the fits kept before it). "compact" draws the charts
# at their shorter heights; "rollup", "events" and "lineage" are row limits of the Earlier Plan Items, Coming
# Schedule and Best-Score Lineage tables
FITS = (
    ("shorter charts", ("score", "rank", "spend"), True, {"compact": True}),
    ("a shorter schedule", ("rollup", "events"), False, {"rollup": 8, "events": 6}),
    ("a shorter schedule", ("rollup", "events"), False, {"rollup": 4, "events": 4}),
    ("a shorter lineage", ("lineage",), False, {"lineage": 7}),
    ("a shorter lineage", ("lineage",), False, {"lineage": 5}),
)

# used only when the reporting plugin is not attached
FALLBACK_CSS = """
.viz-root { --ink-1: #222; --ink-2: #555; --ink-muted: #888; --ink-heading: #111; --fs-sub: 0.9em; --accent: #6a1b9a; }
body { font: 10pt/1.4 system-ui, sans-serif; color: #222; margin: 2em auto; max-width: 64em; }
table { border-collapse: collapse; width: 100%; margin: 0.4em 0 0.8em 0; }
th, td { border-bottom: 1px solid #ddd; padding: 2pt 4pt; text-align: center; vertical-align: top; }
th.lft, td.lft { text-align: left; }
.h1-subtitle { font-size: 0.6em; font-weight: normal; }
figure { margin: 1em 0; }
figcaption { font-size: 0.85em; color: #888; font-style: italic; text-align: center; }
.diagram-key { display: flex; flex-wrap: wrap; gap: 10pt; font-size: 0.85em; color: #555; }
.diagram-key span { display: inline-flex; align-items: center; gap: 4pt; }
.sw { width: 7pt; height: 7pt; display: inline-block; }
"""
STYLE = """
.updated { color: var(--ink-1); font-size: var(--fs-sub); margin: -4pt 0 4pt 0; }
.pending { color: var(--ink-muted); }
.note { color: var(--ink-2); font-size: var(--fs-sub); }
section li { margin: 0.2em 0; }
section ul, section ol { margin: 0.4em 0 0.6em 1.6em; padding: 0; }
section h3 { font-size: 8.5pt; font-weight: 600; color: var(--ink-heading); margin: 8pt 0 2pt 0; break-after: avoid; }
table.compact th, table.compact td { padding: 1.6pt 4pt; }
.nw { white-space: nowrap; }
svg .me { stroke: var(--accent); }
svg text.me { fill: var(--accent); stroke: none; font-weight: 600; }
svg .now { stroke: var(--accent); }
.diagram-key .ln { display: inline-block; width: 13pt; height: 0; border-top: 1.4pt solid; }
.diagram-key .ln.dash { border-top-style: dashed; }
.diagram-key .ln.me { border-top: 2.4pt solid var(--accent); }
"""


class PackError(Exception):
    """A folder with more than one ai-pack."""


def home_or_above(d):
    # the home folder, a folder above it, or /: the walk up never reads these (on macOS ~/Desktop can raise
    # privacy prompts, and an automounted /home is slow)
    if os.path.dirname(d) == d:
        return True
    home = os.path.expanduser("~")
    homes = (os.path.abspath(home), os.path.realpath(home)) if os.path.isabs(home) else ()
    return any(h == d or h.startswith(d + os.sep) for h in homes)


def find_root(start=None):
    """The project root around start (a folder with an ai-pack, see pack_of), else a copied overlay's project."""
    d = os.path.abspath(start or os.getcwd())
    while not home_or_above(d):
        if pack_of(d):
            return d
        d = os.path.dirname(d)
    # a copied overlay sits at <project>/<pack>/plugins/kaggle/tools/; a project root at home or above is never listed
    plugins = os.path.dirname(os.path.dirname(HERE))
    pack = os.path.dirname(plugins)
    if (os.path.basename(plugins) == "plugins" and not home_or_above(os.path.dirname(pack)) and is_pack(pack)
            and pack_of(os.path.dirname(pack)) == os.path.basename(pack)):
        return os.path.dirname(pack)
    return None


def is_pack(d):
    # an ai-pack manifest carries framework_version and a project object; a plugin's has neither
    try:
        with open(os.path.join(d, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return False
    return isinstance(m, dict) and "framework_version" in m and isinstance(m.get("project"), dict)


def pack_of(root):
    """The name of root's ai-pack folder: its one direct child folder holding an ai-pack manifest.json, else None."""
    try:
        packs = sorted(n for n in os.listdir(root) if not n.startswith(".") and is_pack(os.path.join(root, n)))
    except OSError:
        return None
    if len(packs) > 1:
        raise PackError(f"{root}: more than one ai-pack ({', '.join(packs)})")
    return packs[0] if packs else None


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def project_name(root, pack):
    try:
        return json.loads(read_text(os.path.join(root, pack, "manifest.json")))["project"]["name"]
    except Exception:
        return os.path.basename(root)


def local_zone():
    tz = (os.environ.get("TZ") or "").lstrip(":")
    if tz:
        return tz
    path = os.path.realpath("/etc/localtime")
    return path.split("/zoneinfo/", 1)[1] if "/zoneinfo/" in path else "UTC"


# text and time

def rich(v):
    """JSON text for the page: escaped, but for the <b>, <i> and <code> tags it may carry."""
    return re.sub(r"&lt;(/?)(b|i|code)&gt;", r"<\1\2>", E("" if v is None else str(v)))


def fmt(dt, f="%b %-d %-I:%M %p"):
    return dt.astimezone(TZ).strftime(f)


def iso(text):
    # no offset means UTC, as Kaggle and the plugin's tools write times
    t = datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def score(r):
    return num(r.get("score"))


def usd(v):
    return f"${v:,.0f}" if abs(v) >= 100 or v == int(v) else f"${v:,.2f}"


def places(*texts):
    # as many decimals as the board shows
    return max((len(str(t).split(".")[1]) for t in texts if "." in str(t)), default=3)


def sh(cmd, cwd, timeout=180):
    try:
        return subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout, cwd=cwd,
                              env=dict(os.environ, KAGGLE_SHARE_QUIET="1")).stdout
    except Exception:
        return ""


def warn(msg):
    print(f"kaggle_status: {msg}", file=sys.stderr)


def safe(what, fn, *args, default=None):
    """fn(*args), or default when it fails: a failed source shows n/a, never stops the build."""
    try:
        return fn(*args)
    except Exception as e:
        warn(f"{what}: n/a ({type(e).__name__}: {e})")
        return default


# the leaderboard: kaggle_lb.py's saved snapshots

def lb_dir(root, slug):
    base = os.environ.get("KAGGLE_LB_DIR")
    if base:
        return os.path.join(os.path.expanduser(base), slug)
    return os.path.join(root, "__data", "kaggle", slug, "leaderboard")


def find_slug(root):
    """The only competition with saved leaderboard snapshots, else None."""
    base = os.environ.get("KAGGLE_LB_DIR")
    base = os.path.expanduser(base) if base else os.path.join(root, "__data", "kaggle")
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return None
    found = [s for s in names if glob.glob(os.path.join(lb_dir(root, s), "*.json.gz"))]
    return found[0] if len(found) == 1 else None


def medal_places(n):
    """Last gold, silver and bronze places for n teams (Kaggle's progression table)."""
    if n < 100:
        return max(1, n // 10), max(1, n // 5), max(1, n * 2 // 5)
    if n < 250:
        return 10, n // 5, n * 2 // 5
    if n < 1000:
        return 10 + n // 500, 50, 100
    return 10 + n // 500, n // 20, n // 10


def medal_rules(n):
    """How the gold, and the silver and bronze, lines are set for n teams."""
    if n < 100:
        return "gold = top 10%", "top 20% and 40%"
    if n < 250:
        return "gold = top 10", "top 20% and 40%"
    if n < 1000:
        return "gold = top 10 plus one per 500 teams", "top 50 and 100"
    return "gold = top 10 plus one per 500 teams", "top 5% and 10%"


def higher_is_better(rows):
    # a board sorted best first tells the metric's direction
    vals = [v for v in (score(r) for r in rows) if v is not None]
    return not (len(vals) > 1 and vals[0] < vals[-1])


def board_names(d):
    """The saved full, reliable snapshots by file name, oldest first: a name starts with the UTC time of its read,
    and a partial or unreliable read says so in its name."""
    return sorted(f for f in os.listdir(d) if f.endswith(".json.gz") and "partial" not in f
                  and "unreliable" not in f)


def newest_saved(root, slug):
    """When the newest full, reliable snapshot was saved, by its file name (the UTC time of the read), else None."""
    try:
        names = board_names(lb_dir(root, slug))
        return datetime.strptime(names[-1][:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) if names else None
    except (OSError, ValueError):
        return None


def refresh_board(root, slug, gateway, now):
    """A fresh board snapshot through kaggle_lb.py when the newest saved one is older than FRESH_MINUTES; an error
    text when that read failed, else None."""
    last = newest_saved(root, slug)
    if last and (now - last).total_seconds() < FRESH_MINUTES * 60:
        return None
    try:
        r = subprocess.run([sys.executable, os.path.join(HERE, "kaggle_lb.py"), "snapshot", slug, "--gateway", gateway],
                           cwd=root, capture_output=True, encoding="utf-8", errors="replace", timeout=900,
                           env=dict(os.environ, KAGGLE_SHARE_QUIET="1"))
    except Exception as e:
        return f"the fresh board read failed: {e}"
    if r.returncode != 0:
        return "the fresh board read failed: " + " ".join((r.stderr or r.stdout).split())[-200:]
    return None


def read_board(d, name):
    """One saved snapshot as a board {"t", "rows" in rank order, "n"}; None for one that cannot be read, is empty,
    partial or unreliable: marked so by kaggle_lb.py, or, saved before that flag, holding duplicate rows (its pages
    repeated teams, so its ranks cannot be trusted)."""
    try:
        with gzip.open(os.path.join(d, name), "rt", encoding="utf-8") as f:
            snap = json.load(f)
        rows = [r for r in snap["rows"] if isinstance(r, dict)]
        for i, r in enumerate(rows):
            r.setdefault("rank", None)
            r["rank"] = r["rank"] or i + 1
        rows.sort(key=lambda r: r["rank"])
        t = iso(snap["fetched_at"])
    except Exception:
        return None
    if not rows or snap.get("partial") or snap.get("unreliable") or snap.get("duplicates"):
        return None
    return {"t": t, "rows": rows, "n": len(rows)}


def load_boards(root, slug, cap=MAX_BOARDS):
    """The saved full, reliable boards, oldest first: [{"t", "rows" in rank order, "n", "saved"}], at most cap of
    them spread evenly over the history (the newest reliable one always); "saved" counts all of them. [] without
    any."""
    if not slug:
        return []
    d = lb_dir(root, slug)
    try:
        names = board_names(d)
    except OSError:
        return []
    saved = len(names)
    # the newest board drawn is the newest that reads as a board: an unreliable one saved before the name said so,
    # an empty or a broken one at the end is passed by, not lost in the spread below
    read = {}
    while names:
        read[names[-1]] = read_board(d, names[-1])
        if read[names[-1]]:
            break
        names.pop()
    if len(names) > cap:
        names = [names[round(i * (len(names) - 1) / (cap - 1))] for i in range(cap)]
    boards = []
    for name in names:
        b = read[name] if name in read else read_board(d, name)
        if b:
            boards.append(dict(b, saved=saved))
    return sorted(boards, key=lambda b: b["t"])


def team_id(boards, team):
    """Our team's id on the newest board that lists the team name, else None (a renamed team keeps its id)."""
    for b in reversed(boards if team else []):
        for r in b["rows"]:
            if r.get("team_name") == team:
                return r.get("team_id")
    return None


def finder(boards, team):
    tid = team_id(boards, team)
    if tid is not None:
        return lambda rows: next((r for r in rows if r.get("team_id") == tid), None)
    return lambda rows: next((r for r in rows if team and r.get("team_name") == team), None)


def board_now(boards, team):
    """The newest board for the headline: size, time, our row and a day before, the #1, the medal lines; None
    without boards."""
    if not boards:
        return None
    ours = finder(boards, team)
    last = boards[-1]
    rows, n = last["rows"], last["n"]

    def at(place):
        return rows[min(place, n) - 1]

    before = next((b for b in reversed(boards) if b["t"] <= last["t"] - timedelta(hours=24)), None)
    return dict(n=n, when=last["t"], me=ours(rows), was=ours(before["rows"]) if before else None,
                was_when=before["t"] if before else None, top=rows[0], lines=[(p, at(p).get("score"))
                                                                             for p in medal_places(n)],
                rules=medal_rules(n), high=higher_is_better(rows), count=len(boards), saved=last["saved"])


def progress(boards, team, top):
    """The leaderboard over time: the top teams of the newest board (ours left out) and, per board, its time, size,
    medal places and scores, our rank and score, and the top teams' scores."""
    ours = finder(boards, team)
    me_now = ours(boards[-1]["rows"])
    leaders = [r for r in boards[-1]["rows"] if r is not me_now][:top]
    ids = [r.get("team_id") for r in leaders]
    series = []
    for b in boards:
        rows, n = b["rows"], b["n"]
        by_id = {r.get("team_id"): r for r in rows}
        me = ours(rows)
        series.append({"t": b["t"], "n": n,
                       "medals": [(p, score(rows[min(p, n) - 1])) for p in medal_places(n)],
                       "me": (me["rank"], score(me), str(me.get("score"))) if me else None,
                       "top": [score(by_id[i]) if i in by_id else None for i in ids]})
    return {"leaders": leaders, "series": series, "high": higher_is_better(boards[-1]["rows"]),
            "me": me_now}


# the Kaggle reads, through the gateway

def submissions(gateway, root, slug):
    """The team's newest SUBMISSIONS_PAGE submissions, newest first; None when the Kaggle API does not answer."""
    if not slug:
        return None
    raw = sh([sys.executable, gateway, "competitions", "submissions", slug, "--format", "json", "--page-size",
              str(SUBMISSIONS_PAGE)], root)
    try:
        rows = json.loads(raw[raw.find("["):raw.rfind("]") + 1])
    except Exception:
        # CLI 2.2.4 prints this instead of an empty JSON list
        return [] if "No submissions found" in raw else None
    return sub_rows(rows)


def sub_rows(rows):
    """Submission rows as the page reads them, newest first: the rows of `competitions submissions --format json`,
    or those of the gateway's --sdk submissions document, which carry the same keys."""
    out = []
    for r in rows if isinstance(rows, list) else []:
        try:
            t = datetime.fromisoformat(str(r["date"])[:19]).replace(tzinfo=timezone.utc)
        except Exception:
            continue
        desc = (r.get("description") or "").strip()
        sid, sep, what = desc.partition(":")
        if not sep or len(sid.strip()) > 12:
            sid, what = "", desc
        out.append(dict(t=t, id=sid.strip(), what=what.strip() or desc, score=str(r.get("publicScore") or ""),
                        status=str(r.get("status", "")).split(".")[-1]))
    return sorted(out, key=lambda x: x["t"], reverse=True)


def gpu_week(share, gateway, root):
    """The account's GPU week and session use from kaggle_share.py, read through gateway; None when it fails."""
    raw = sh([sys.executable, share, "status", "--json", "--gateway", gateway], root)
    try:
        v = json.loads(raw[raw.find("{"):raw.rfind("}") + 1])
    except Exception:
        return None
    return gpu_view(v)


def gpu_view(v):
    """The GPU week and session use in a kaggle_share.py status view, or the GPU week in what an hourly receipt
    keeps of the --sdk account read: its quota is the same object, its hours left are the quota's "remaining", and
    it carries no session counts."""
    g = (v.get("quota") or {}).get("gpu") or {}
    left = num(v.get("gpu_hours_left"))
    return dict(used=num(g.get("used")), total=num(g.get("total")),
                left=num(g.get("remaining")) if left is None else left, refresh=g.get("refresh"),
                in_use=v.get("in_use") or {}, cap=v.get("cap") or {})


def receipt_reads(root, slug, now):
    """The Kaggle reads the newest hourly receipt carries, for an offline build: {"at": the reads' time, "subs": the
    submissions or None, "gpu": the GPU week or None}; None without a receipt that has them under RECEIPT_HOURS old.
    kaggle_hourly.py keeps a finished pass's reads in its receipt's "raw": {"at", "submissions": the --sdk
    submissions document, "account": the quota of the --sdk account read, as kaggle_share.py status passes it on},
    each only when the pass read it. Both go through the code that parses the live reads (sub_rows, gpu_view)."""
    d = os.path.join(root, "__data", "kaggle", slug, "hourly")
    try:
        names = sorted((f for f in os.listdir(d) if RECEIPT_RE.fullmatch(f)), reverse=True)
    except OSError:
        return None
    for name in names[:RECEIPTS_READ]:
        try:
            raw = json.loads(read_text(os.path.join(d, name)))["raw"]
            at = iso(raw["at"])
        except Exception:
            continue  # a pass that still runs, a receipt from before the field, or a file that is no receipt
        if not timedelta(minutes=-5) <= now - at < timedelta(hours=RECEIPT_HOURS):
            return None
        doc, account = raw.get("submissions"), raw.get("account")
        rows = doc.get("submissions") if isinstance(doc, dict) else doc
        gpu = gpu_view(account) if isinstance(account, dict) else None
        # a quota without the week's figures is no read of it
        if gpu and (gpu["used"] is None or gpu["total"] is None):
            gpu = None
        return {"at": at, "subs": sub_rows(rows) if isinstance(rows, list) else None, "gpu": gpu}
    return None


def agent_spend(root):
    """(the spend of this session's autocode agent, None), else (None, why not): {"id", "today", "total",
    "runs_today", "runs_total" (the job runs' share of each), "cap" (autocode's daily cap, None when it is off),
    "left"} in US dollars, from `autocode me --json` (the command on PATH, or the one AUTOCODE_ENV names). No
    figure outside an autocode session, when the command does not run or gives no report, for a session that is
    not registered, and for a job's run, which is not the master. The command's output is never printed: only its
    exit code."""
    if not os.environ.get("AUTOCODE_SESSION"):
        return None, "not an autocode session: no AUTOCODE_SESSION in the environment"
    cmd = os.environ.get(AUTOCODE_ENV) or "autocode"
    argv = ([sys.executable, cmd] if cmd.endswith(".py") else [cmd]) + ["me", "--json"]
    try:
        r = subprocess.run(argv, cwd=root, capture_output=True, encoding="utf-8", errors="replace",
                           timeout=AUTOCODE_SECONDS)
    except subprocess.TimeoutExpired:
        return None, f"`autocode me --json` did not answer in {AUTOCODE_SECONDS} s"
    except OSError as e:
        return None, f"the autocode command did not run ({e.strerror or type(e).__name__})"
    try:
        doc = json.loads(r.stdout[r.stdout.find("{"):r.stdout.rfind("}") + 1]) if r.returncode == 0 else None
    except ValueError:
        doc = None
    if not isinstance(doc, dict):
        return None, f"`autocode me --json` gave no report (exit {r.returncode})"
    agent = doc.get("agent")
    if not doc.get("registered") or not isinstance(agent, dict):
        return None, "this session is not registered as an autocode agent"
    if str(agent.get("description") or "").startswith(RUN_PREFIX):
        return None, "this session is an autocode job run, not the master"
    cost = agent.get("cost") if isinstance(agent.get("cost"), dict) else doc.get("cost")
    cost = cost if isinstance(cost, dict) else {}

    def dollars(k):
        # a number of dollars; autocode writes "off" for a cap that is not set
        v = cost.get(k)
        v = None if isinstance(v, bool) else num(v)
        return v if v is not None and v >= 0 else None

    if dollars("today_usd") is None:
        return None, "`autocode me --json` named no spend for today"
    return {"id": " ".join(str(agent.get("id") or "").split()), "today": dollars("today_usd"),
            "total": dollars("total_usd"), "runs_today": dollars("runs_today_usd"),
            "runs_total": dollars("runs_total_usd"), "cap": dollars("daily_usd") or None,
            "left": dollars("left_usd")}, None


# local sources

def load_schedule(st, clock):
    daily, dated = [], []
    if clock:
        tree = ast.parse(read_text(clock))
        val = {t.targets[0].id: ast.literal_eval(t.value) for t in tree.body if isinstance(t, ast.Assign)
               and isinstance(t.targets[0], ast.Name) and t.targets[0].id in ("DAILY", "DATED")}
        daily, dated = list(val.get("DAILY", [])), list(val.get("DATED", []))
    sch = st.get("schedule") or {}
    return daily + list(sch.get("daily", [])), dated + list(sch.get("dated", []))


def upcoming(daily, dated, now, n=EVENTS):
    ev = []
    for dd in range(3):
        d = (now + timedelta(days=dd)).astimezone(TZ).date()
        # a clock row may carry more fields (a command, say): only the first two are read
        for hm, tag, *_ in daily:
            h, m = map(int, hm.split(":"))
            ev.append((datetime(d.year, d.month, d.day, h, m, tzinfo=TZ), tag))
    for s, tag, *_ in dated:
        ev.append((datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=TZ), tag))
    return [e for e in sorted(ev, key=lambda e: e[0]) if e[0] > now][:n]


def read_ledger(path):
    """([(day, category, usd, what)], lines that could not be read) of the cost ledger; (None, 0) without one."""
    try:
        lines = read_text(path).splitlines()
    except OSError:
        return None, 0
    out, bad = [], 0
    for line in lines:
        if not line.strip():
            continue
        try:
            d = json.loads(line)
            day = date.fromisoformat(str(d["day"])[:10])
            cost = num(d["usd"])
            if cost is None:
                raise ValueError("no amount")
        except Exception:
            bad += 1
            continue
        out.append((day, " ".join(str(d.get("category") or "other").split()) or "other", cost,
                    " ".join(str(d.get("what") or "").split())))
    return out, bad


def read_hosts(path):
    """The host list's entries with a name, else None. The list may stand alone or sit under "hosts", as
    hostclaims.py reads it."""
    try:
        hosts = json.loads(read_text(path))
    except Exception:
        return None
    if isinstance(hosts, dict):
        hosts = hosts.get("hosts")
    return [h for h in hosts if isinstance(h, dict) and h.get("name")] if isinstance(hosts, list) else None


def read_leases(path):
    """({host: lease end}, when they were read); ({}, None) without the file."""
    try:
        lc = json.loads(read_text(path))
        ends = lc.get("ends") or {}
    except Exception:
        return {}, None
    out = {}
    for k, v in ends.items() if isinstance(ends, dict) else ():
        try:
            out[str(k)] = iso(v)
        except (TypeError, ValueError):
            pass
    try:
        read = iso(lc["read"])
    except Exception:
        read = None
    return out, read


def read_ideas(path, n=IDEAS):
    """The bold titles of the newest top-level "- **...**" entries of improvements.md, newest first; None when the
    file cannot be read."""
    try:
        text = read_text(path)
    except (OSError, UnicodeDecodeError):
        return None
    titles, block, fence = [], None, False

    def close():
        m = re.match(r"- \*\*(.+?)\*\*", " ".join(block or []), re.S)
        if m:
            titles.append(" ".join(m.group(1).split()))

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
        if fence or line.lstrip().startswith("```"):
            continue
        if line.startswith((" ", "\t")) and line.strip() and block is not None:
            block.append(line.strip())
            continue
        close()
        block = [line] if line.startswith("- ") else None
    close()
    return titles[-n:][::-1]


def pack_setting(root, pack, key):
    """A pack setting: <pack>/.memory/config.json wins over <pack>/defaults.json; None where neither sets it."""
    for f in (os.path.join(root, pack, ".memory", "config.json"), os.path.join(root, pack, "defaults.json")):
        try:
            cfg = json.loads(read_text(f))
        except (OSError, ValueError):
            continue
        if isinstance(cfg, dict) and key in cfg:
            return cfg[key]
    return None


def ai_budget(root, pack):
    """The pack's daily limit for the master's autocode spend (AI_KEY), a positive number of dollars; None when it
    is not set or is no such number."""
    v = pack_setting(root, pack, AI_KEY) if pack else None
    if v is None:
        return None
    limit = None if isinstance(v, bool) else num(v)
    if limit is None or limit <= 0:
        warn(f'"{AI_KEY}" must be a positive number of US dollars: not shown')
        return None
    return limit


def plan_days(root, pack):
    """The days of plan items listed in full: the pack's "kaggle.status_plan_days", else PLAN_DAYS."""
    v = pack_setting(root, pack, PLAN_DAYS_KEY) if pack else None
    if v is None:
        return PLAN_DAYS
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        warn(f'"{PLAN_DAYS_KEY}" must be a whole number of days, 0 or more: {PLAN_DAYS} used')
        return PLAN_DAYS
    return v


def min_hours(root, pack):
    """The least hours between two builds of the page: the pack's "kaggle.status_min_hours", else MIN_HOURS."""
    v = pack_setting(root, pack, MIN_HOURS_KEY) if pack else None
    if v is None:
        return MIN_HOURS
    hours = num(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    if hours is None or hours < 0:
        warn(f'"{MIN_HOURS_KEY}" must be a number of hours, 0 or more: {MIN_HOURS} used')
        return MIN_HOURS
    return hours


def cadence(hours):
    """How often the page is rebuilt, as the page says it: at an hour-close, at most every that many hours."""
    if not hours:
        return "rebuilt at every hour-close"
    return f"rebuilt at an hour-close, at most every {hours:g} hour{'s' if hours != 1 else ''}"


def read_health(path):
    """({host: record} of a host health file, each record with its own "checked" time or else the file's, None);
    (None, None) without the file; (None, why) for one that cannot be read."""
    if not os.path.exists(path):
        return None, None
    try:
        doc = json.loads(read_text(path))
        hosts = doc["hosts"]
        if not isinstance(hosts, dict):
            raise ValueError("no hosts object")
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
    return {str(k): dict(v, checked=v.get("checked") or doc.get("checked")) for k, v in hosts.items()
            if isinstance(v, dict)}, None


def tree_root(root):
    """The Solaris tree holding the project, the folder above its "projects" folder (resource-sharing's seen list
    names a sharing project by its folder under it); None outside one."""
    d = os.path.abspath(root)
    while not home_or_above(d):
        parent = os.path.dirname(d)
        if os.path.basename(parent) == "projects":
            return os.path.dirname(parent)
        d = parent
    return None


def newer(a, b):
    """Whether host health record a was checked after b (a record without a readable time is never newer)."""
    try:
        ta = iso(a["checked"])
    except Exception:
        return False
    try:
        return ta > iso(b["checked"])
    except Exception:
        return True


def fleet(root, mem):
    """The machines' health: {"rows": [[name, owner or None, record or None]], "bad": [health files that cannot be
    read]} from this project's host health file and, for each machine another project shares with this one (the
    seen list), from that project's file; the newer record wins for a machine in both. None when no file exists."""
    own, why = read_health(os.path.join(mem, HEALTH))
    found = own is not None or why is not None
    bad = [os.path.relpath(os.path.join(mem, HEALTH), root)] if why else []
    rows = {name: [None, rec] for name, rec in (own or {}).items()}
    try:
        seen = json.loads(read_text(os.path.join(mem, SEEN)))["hosts"]
    except Exception:
        seen = {}
    sroot, files = tree_root(root), {}
    for key, s in sorted(seen.items()) if isinstance(seen, dict) else ():
        if not isinstance(s, dict):
            continue
        name, owner, rec = str(s.get("name") or key), str(s.get("owner") or s.get("project") or "") or None, None
        folder = str(s.get("folder") or "")
        proj = os.path.normpath(os.path.join(sroot, folder)) if sroot and folder else ""
        if proj and proj.startswith(sroot + os.sep):
            if proj not in files:
                try:
                    pack = pack_of(proj)
                except PackError:
                    pack = None
                path = os.path.join(proj, pack, ".memory", HEALTH) if pack else ""
                files[proj] = read_health(path) if path else (None, None)
                if files[proj][1]:
                    bad.append(os.path.relpath(path, sroot))
            hosts, why = files[proj]
            found = found or hosts is not None or why is not None
            # the seen list keys a machine <owner>/<the owner's name for it>; its "name" may be this project's
            rec = (hosts or {}).get(str(key).split("/", 1)[1] if "/" in str(key) else name)
        if name in rows:
            rows[name][0] = owner
            if rec and (not rows[name][1] or newer(rec, rows[name][1])):
                rows[name][1] = rec
        else:
            rows[name] = [owner, rec]
    return {"rows": [[n, *v] for n, v in rows.items()], "bad": bad} if found else None


# charts: static inline SVG in a 760-wide viewBox

def nice_ticks(lo, hi, most=7):
    """At most `most` round ticks covering lo..hi, the tightest such, and the decimals they need."""
    if hi - lo < 1e-12:
        pad = abs(lo) * 0.05 or 0.5
        lo, hi = lo - pad, hi + pad
    mag = 10 ** math.floor(math.log10((hi - lo) / (most - 1)))
    for m in (1, 2, 2.5, 5, 10, 20, 25, 50):
        step = m * mag
        a, b = math.floor(lo / step + 1e-9) * step, math.ceil(hi / step - 1e-9) * step
        if round((b - a) / step) <= most - 1:
            break
    ticks = [a + i * step for i in range(round((b - a) / step) + 1)]
    return ticks, max(0, -math.floor(math.log10(step) + 1e-9) + (1 if m in (2.5, 25) else 0))


def time_ticks(t0, t1, most=8):
    """(time, label) ticks between t0 and t1: midnights over a span of days, else hours (a midnight shows its day)."""
    span = (t1 - t0).total_seconds() / 3600
    out = []
    if span > 36:
        step = next((d for d in (1, 2, 3, 7, 14, 28) if span / 24 / d <= most), 56)
        d = t0.astimezone(TZ).date()
        while True:
            t = datetime.combine(d, dtime(), tzinfo=TZ)
            if t > t1:
                return out
            if t >= t0:
                out.append((t, t.strftime("%b %-d")))
            d += timedelta(days=step)
    step = next((h for h in (1, 2, 3, 6, 12) if span / h <= most), 24)
    t = t0.astimezone(TZ).replace(minute=0, second=0, microsecond=0)
    while t <= t1:
        if t >= t0 and t.hour % step == 0:
            out.append((t, t.strftime("%b %-d") if t.hour == 0 else t.strftime("%-I %p")))
        t += timedelta(hours=1)
    return out


def path_d(pts):
    """An SVG path through the points, broken where a point is None."""
    d, pen = [], False
    for p in pts:
        if p is None:
            pen = False
            continue
        d.append(f"{'L' if pen else 'M'}{p[0]:.1f},{p[1]:.1f}")
        pen = True
    return "".join(d)


def right_labels(x, labels, lo, hi, gap=10.0):
    """Labels [(y, text, fill, class)] at the right edge, moved apart by gap and kept within lo..hi."""
    labels = sorted(labels, key=lambda lab: lab[0])
    ys = []
    for y, *_ in labels:
        ys.append(max(y, ys[-1] + gap) if ys else max(y, lo))
    for i in range(len(ys) - 1, -1, -1):
        ys[i] = min(ys[i], hi if i == len(ys) - 1 else ys[i + 1] - gap)
    return [text(x, y, s, fill=fill, cls=cls) for y, (_, s, fill, cls) in zip(ys, labels)]


def svg_open(w, h, label):
    return (f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="{E(label)}" '
            f'xmlns="http://www.w3.org/2000/svg">')


def text(x, y, s, anchor="start", size=9, fill=AXIS, cls=""):
    c = f' class="{cls}"' if cls else f' fill="{fill}"'
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}"{c}>{s}</text>'


def hline(x0, x1, y, color=GRID, width=0.8, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return f'<line x1="{x0:.1f}" x2="{x1:.1f}" y1="{y:.1f}" y2="{y:.1f}" stroke="{color}" stroke-width="{width}"{d}/>'


def vline(x, y0, y1, color=GRID, width=0.8, dash="", cls=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    c = f' class="{cls}"' if cls else f' stroke="{color}"'
    return f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{y0:.1f}" y2="{y1:.1f}"{c} stroke-width="{width}"{d}/>'


def score_chart(pg, H=HEIGHTS["score"][0]):
    """Score over time: ours (accent, thick, the latest value labelled), the top teams (thin, muted) and the medal
    lines (dashed)."""
    series, high = pg["series"], pg["high"]
    W, L, R, T, B = 760, 46, 92, 8, 18
    pw, ph = W - L - R, H - T - B
    t0, t1 = series[0]["t"], series[-1]["t"]
    if t1 - t0 < timedelta(hours=1):
        t0, t1 = t0 - timedelta(hours=12), t1 + timedelta(hours=12)

    def X(t):
        return L + pw * (t - t0).total_seconds() / (t1 - t0).total_seconds()

    mine = [s["me"][1] for s in series if s["me"] and s["me"][1] is not None]
    medal = [[s["medals"][k][1] for s in series] for k in range(3)]
    gold = [v for v in medal[0] if v is not None]
    bronze = [v for v in medal[2] if v is not None]
    tops = [v for s in series for v in s["top"] if v is not None]
    # the range spans us, the medal lines and the best teams; older, weaker scores of the top teams are clipped
    if high:
        lo, hi = min(mine + bronze), max(mine + tops + gold)
    else:
        lo, hi = min(mine + tops + gold), max(mine + bronze)
    ticks, dec = nice_ticks(lo, hi)
    y0, y1 = ticks[0], ticks[-1]

    def Y(v):
        return T + ph * (1 - (v - y0) / (y1 - y0))

    out = [svg_open(W, H, "Public score over time"),
           f'<defs><clipPath id="clip-score"><rect x="{L}" y="{T}" width="{pw}" height="{ph}"/></clipPath></defs>']
    for v in ticks:
        out += [hline(L, L + pw, Y(v)), text(L - 5, Y(v) + 3, f"{v:.{dec}f}", "end")]
    for t, lab in time_ticks(t0, t1):
        out += [vline(X(t), T, T + ph, "#f0efeb"), text(X(t), H - 5, lab, "middle")]
    out.append('<g clip-path="url(#clip-score)" fill="none" stroke-linejoin="round" stroke-linecap="round">')
    for i in range(len(pg["leaders"])):
        pts = [(X(s["t"]), Y(s["top"][i])) if s["top"][i] is not None else None for s in series]
        out.append(f'<path d="{path_d(pts)}" stroke="{TEAM_COLORS[i % len(TEAM_COLORS)]}" stroke-width="1" '
                   f'stroke-opacity="0.6"/>')
    for k, (_, color) in enumerate(MEDALS):
        pts = [(X(s["t"]), Y(v)) if v is not None else None for s, v in zip(series, medal[k])]
        out.append(f'<path d="{path_d(pts)}" stroke="{color}" stroke-width="1.3" stroke-dasharray="5 3"/>')
    me = [(X(s["t"]), Y(s["me"][1])) if s["me"] and s["me"][1] is not None else None for s in series]
    out.append(f'<path class="me" d="{path_d(me)}" stroke-width="2.6"/></g>')
    labels = []
    for k, (name, color) in enumerate(MEDALS):
        last = next((v for v in reversed(medal[k]) if v is not None), None)
        if last is not None:
            labels.append((Y(last) + 3, name, color, ""))
    last = next((p for p in reversed(me) if p), None)
    if last:
        rank, _, shown = next(s["me"] for s in reversed(series) if s["me"] and s["me"][1] is not None)
        out.append(f'<circle cx="{last[0]:.1f}" cy="{last[1]:.1f}" r="2.8" class="me" fill="none" stroke-width="2"/>')
        labels.append((last[1] + 3, f"{E(shown)} (#{rank:,})", "", "me"))
    out += right_labels(L + pw + 6, labels, T + 6, T + ph + 3)
    out.append("</svg>")
    return "".join(out)


def rank_chart(pg, H=HEIGHTS["rank"][0]):
    """Our place over time (log scale, first place at the top) against the medal places and the field size."""
    series = pg["series"]
    if not any(s["me"] for s in series):
        return None
    W, L, R, T, B = 760, 46, 92, 8, 18
    pw, ph = W - L - R, H - T - B
    t0, t1 = series[0]["t"], series[-1]["t"]
    if t1 - t0 < timedelta(hours=1):
        t0, t1 = t0 - timedelta(hours=12), t1 + timedelta(hours=12)

    def X(t):
        return L + pw * (t - t0).total_seconds() / (t1 - t0).total_seconds()

    worst = max([s["n"] for s in series] + [s["me"][0] for s in series if s["me"]])
    top = math.log10(max(worst, 10))

    def Y(r):
        return T + ph * math.log10(max(r, 1)) / top

    out = [svg_open(W, H, "Our place over time")]
    for v in (1, 3, 10, 30, 100, 300, 1000, 3000, 10000, 30000, 100000):
        if v <= worst:
            out += [hline(L, L + pw, Y(v)), text(L - 5, Y(v) + 3, f"{v:,}", "end")]
    for t, lab in time_ticks(t0, t1):
        out += [vline(X(t), T, T + ph, "#f0efeb"), text(X(t), H - 5, lab, "middle")]
    out.append('<g fill="none" stroke-linejoin="round">')
    out.append(f'<path d="{path_d([(X(s["t"]), Y(s["n"])) for s in series])}" stroke="#9a9a9a" stroke-width="1" '
               f'stroke-dasharray="1.5 2"/>')
    for k, (_, color) in enumerate(MEDALS):
        out.append(f'<path d="{path_d([(X(s["t"]), Y(s["medals"][k][0])) for s in series])}" stroke="{color}" '
                   f'stroke-width="1.3" stroke-dasharray="5 3"/>')
    me = [(X(s["t"]), Y(s["me"][0])) if s["me"] else None for s in series]
    out.append(f'<path class="me" d="{path_d(me)}" stroke-width="2.6"/></g>')
    last = series[-1]
    labels = [(Y(last["n"]) + 3, f"{last['n']:,} teams", "#777777", "")]
    labels += [(Y(last["medals"][k][0]) + 3, f"{name} {last['medals'][k][0]:,}", color, "")
               for k, (name, color) in enumerate(MEDALS)]
    pos = next((p for p in reversed(me) if p), None)
    if pos:
        rank = next(s["me"][0] for s in reversed(series) if s["me"])
        out.append(f'<circle cx="{pos[0]:.1f}" cy="{pos[1]:.1f}" r="2.8" class="me" fill="none" stroke-width="2"/>')
        labels.append((pos[1] + 3, f"#{rank:,}", "", "me"))
    out += right_labels(L + pw + 6, labels, T + 6, T + ph + 3, gap=9.5)
    out.append("</svg>")
    return "".join(out)


def spend_chart(days, cats, data, budget, H=HEIGHTS["spend"][0]):
    """Daily stacked bars of the cost ledger, one color per category, each bar's total on top; the budget dashed."""
    W, L, R, T, B = 760, 46, 92, 12, 18
    pw, ph = W - L - R, H - T - B
    totals = [sum(data.get(d, {}).values()) for d in days]
    ticks, dec = nice_ticks(0, max(totals + [budget or 0, 1.0]), most=5)
    ymax = ticks[-1]

    def Y(v):
        return T + ph * (1 - v / ymax)

    out = [svg_open(W, H, "Spend per day")]
    for v in ticks:
        out += [hline(L, L + pw, Y(v)), text(L - 5, Y(v) + 3, f"${v:,.{dec}f}", "end")]
    slot = pw / len(days)
    bw = min(slot * 0.62, 40)
    step = 1 if slot >= 34 else 2
    for i, d in enumerate(days):
        x = L + slot * i + (slot - bw) / 2
        y = Y(0)
        for k, c in enumerate(cats):
            v = data.get(d, {}).get(c, 0.0)
            if v > 0:
                h = ph * v / ymax
                out.append(f'<rect x="{x:.1f}" y="{y - h:.1f}" width="{bw:.1f}" height="{h:.1f}" '
                           f'fill="{COLORS[k % len(COLORS)]}"/>')
                y -= h
        if totals[i] > 0:
            out.append(text(x + bw / 2, y - 3, usd(totals[i]), "middle", size=8.5))
        if i % step == 0 or i == len(days) - 1:
            out.append(text(x + bw / 2, H - 5, d.strftime("%b %-d"), "middle"))
    labels = []
    if budget:
        out.append(hline(L, L + pw, Y(budget), "#333333", 1.1, "6 3"))
        labels.append((Y(budget) + 3, f"budget {usd(budget)}", "#333333", ""))
    out += right_labels(L + pw + 6, labels, T + 6, T + ph + 3)
    out.append("</svg>")
    return "".join(out)


def timeline_chart(marks, resets, now, days=7):
    """The next days: plan items by their number (done gray, in progress blue, the rest orange), the Kaggle day
    resets (dashed) and now."""
    W, H, L, R, T = 760, 66, 8, 8, 14
    start = datetime.combine(now.astimezone(TZ).date(), dtime(), tzinfo=TZ)
    end = start + timedelta(days=days)

    def X(t):
        return L + (W - L - R) * (t - start).total_seconds() / (end - start).total_seconds()

    out = [svg_open(W, H, "The next days")]
    for i in range(days + 1):
        t = start + timedelta(days=i)
        out.append(vline(X(t), T - 2, H - 4, "#d9d8d4"))
        if i < days:
            out.append(text((X(t) + X(t + timedelta(days=1))) / 2, 9, t.strftime("%a %b %-d"), "middle"))
    for t in resets:
        if start <= t <= end:
            out.append(vline(X(t), T, H - 4, "#9a9a9a", 0.8, "3 2"))
    out.append(vline(X(now), T - 2, H - 4, width=1.6, cls="now"))
    rows = []
    for n, t, status in marks:
        if not start <= t <= end:
            continue
        x = X(t)
        lane = next((i for i, last in enumerate(rows) if x - last >= 15), len(rows))
        if lane == len(rows):
            rows.append(x)
        rows[lane] = x
        y = H - 12 - 15 * min(lane, 2)
        color = "#9a9a9a" if DONE_RE.match(status) else "#0072b2" if re.match(r"\s*in.progress", status, re.I) \
            else "#e69f00"
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="{color}"/>')
        out.append(text(x, y + 3, str(n), "middle", size=8, fill="#ffffff"))
    out.append("</svg>")
    return "".join(out)


def key(items):
    """A legend under a chart: (swatch kind, color or class, label) with kind "line", "dash", "me" or "box"."""
    out = []
    for kind, color, label in items:
        if kind == "box":
            sw = f'<span class="sw" style="background:{color}"></span>'
        elif kind == "me":
            sw = '<span class="ln me"></span>'
        else:
            sw = f'<span class="ln{" dash" if kind == "dash" else ""}" style="border-top-color:{color}"></span>'
        out.append(f"<span>{sw}{label}</span>")
    return f'<div class="diagram-key">{"".join(out)}</div>'


def short(name, width=24):
    name = " ".join(str(name or "").split())
    return E(name if len(name) <= width else name[:width - 1] + "…")


# the page

def table(head, rows, widths, cls="", lft=(), keep=0):
    """An HTML table. With keep, a split table keeps that many rows on each side of a page break (its first and last
    rows are held together), and a table too short for that does not split."""
    L = ' class="lft"'
    th = "".join(f'<th style="width:{w}%"{L if i in lft else ""}>{h}</th>'
                 for i, (h, w) in enumerate(zip(head, widths)))
    trs = ["<tr>" + "".join(f'<td{L if i in lft else ""}>{c}</td>' for i, c in enumerate(r)) + "</tr>" for r in rows]
    if not keep:
        return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    if len(trs) < 2 * keep:
        cls = " ".join(c for c in cls.split() if c != "split")
        return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>'
    held = '<tbody style="break-inside:avoid">'
    body = held + "".join(trs[:keep]) + "</tbody>" + ("<tbody>" + "".join(trs[keep:-keep]) + "</tbody>"
                                                     if len(trs) > 2 * keep else "") \
        + held + "".join(trs[-keep:]) + "</tbody>"
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead>{body}</table>'


class Figures:
    """Figure numbers in document order."""

    def __init__(self):
        self.n = 0

    def __call__(self, svg, caption, legend=""):
        self.n += 1
        return f"<figure>{svg}{legend}<figcaption>Figure {self.n}. {caption}</figcaption></figure>"


def when_of(v):
    """(time in the page's zone, has a time of day) of a plan item's "when", else (None, False)."""
    s = str(v or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", s):
            return datetime.combine(date.fromisoformat(s), dtime(), tzinfo=TZ), False
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None, False
    return (t.replace(tzinfo=TZ) if t.tzinfo is None else t.astimezone(TZ)), True


def kaggle_day(st, now):
    h, m = map(int, str(st.get("reset_utc", "00:00")).split(":"))
    now_u = now.astimezone(timezone.utc)
    start = now_u.replace(hour=h, minute=m, second=0, microsecond=0)
    return start - timedelta(days=1) if start > now_u else start


def spend_view(st, ctx, today):
    """The spend by day and category: (days drawn, the cost ledger's categories, the ledger as {day: {category:
    usd}}, the totals rows, the ledger's total since a day). The AI agent (ctx["agent"]) has a row of its own:
    autocode gives its spend today and in total only, so it has no last 7 days and no bars."""
    ledger, agent = ctx["ledger"], ctx["agent"]
    data, cats = {}, {}
    for d, cat, v, _ in ledger or []:
        data.setdefault(d, {})[cat] = data.get(d, {}).get(cat, 0.0) + v
        cats[cat] = cats.get(cat, 0.0) + v
    order = sorted(cats, key=lambda c: -cats[c])
    start = ctx["start"]
    # the bars start at the first day with a cost, at most SPEND_DAYS back
    first = max(min([d for d, v in data.items() if any(v.values())] or [today]), start,
                today - timedelta(days=SPEND_DAYS - 1))
    first = min(first, today)
    days = [first + timedelta(days=i) for i in range((today - first).days + 1)]

    def total(c, lo):
        return sum(v.get(c, 0.0) for d, v in data.items() if lo <= d <= today)

    def every(lo):
        return sum(total(c, lo) for c in order)

    week = today - timedelta(days=6)
    if agent:
        whole = agent["total"]
        rows = [[f"AI agent {short(agent['id'], 40)} (autocode)" if agent["id"] else "AI agent (autocode)",
                 usd(agent["today"]), NA, f"{usd(whole)} in total" if whole is not None else NA]]
    else:
        rows = [["AI agent (autocode)", NA, NA, NA]]
    rows += [[E(c), usd(total(c, today)), usd(total(c, week)), usd(total(c, start))] for c in order]
    if agent:
        # the agent's week is not known, and its total is not counted from the page's start day
        rows.append(["<b>Total</b>", usd(every(today) + agent["today"]), NA,
                     f"{usd(every(start) + whole)} with the agent's total" if whole is not None else NA])
    else:
        rows.append(["<b>Total</b>", usd(every(today)), usd(every(week)), usd(every(start))])
    return days, order, data, rows, every


def headline(st, now, ctx):
    b, subs, gq, tzl = ctx["board"], ctx["subs"], ctx["gpu"], ctx["tzl"]
    offline = '<span class="pending">n/a (offline build)</span>' if ctx["offline"] else NA

    def as_of(at):
        # for a part an offline build drew from the hourly receipt: the time of that read
        return f"as of the hourly pass's read, {fmt(at)} {tzl}" if at else ""

    subs_at, gpu_at = as_of(ctx.get("subs_at")), as_of(ctx.get("gpu_at"))
    phase = str(st.get("phase") or "")
    head, sep, rest = phase.partition(":")
    phase_val, phase_note = (head.strip(), rest.strip()) if sep and len(head) <= 24 else ("", phase)
    rows = [["Phase", rich(phase_val), rich(phase_note[:1].upper() + phase_note[1:])]]

    me = b and b["me"]
    if me:
        move = ""
        if b["was"]:
            d = b["was"]["rank"] - me["rank"]
            move = (f"; {'up' if d > 0 else 'down'} {abs(d):,} place{'s' if abs(d) != 1 else ''} since "
                    f"{fmt(b['was_when'])}" if d else f"; same place as at {fmt(b['was_when'])}")
        rows.append(["Public place", f"{me['rank']:,} of {b['n']:,}",
                     f"Board snapshot {fmt(b['when'])} {tzl}{move}"])
    else:
        why = "the team is not on the newest board" if b else "no saved board snapshot"
        rows.append(["Public place", NA, f"{why.capitalize()}" + ("" if ctx["team"] else
                                                                  " (set the JSON's \"team\")")])
    scored = [s for s in subs or [] if num(s["score"]) is not None]
    best = (min if b and not b["high"] else max)(scored, key=lambda s: num(s["score"]), default=None)
    top_note = f"#1 on the board: {E(str(b['top'].get('score')))} ({short(b['top'].get('team_name'), 40)})" if b else NA
    rows.append(["Best public score", E(str(me["score"])) if me else NA,
                 (f"Best submission {E(best['id'] or best['what'][:24])}{f' ({subs_at})' if subs_at else ''}; "
                  if best else "") + top_note])
    if b:
        (g, gs), (s, ss), (br, bs) = b["lines"]
        zone = ""
        if me:
            mv = score(me)
            names = ("gold", "silver", "bronze")
            got = next((k for k, p in enumerate((g, s, br)) if me["rank"] <= p), None)
            target = (got - 1) if got else 2 if got is None else None
            if got == 0:
                zone = "; we hold a gold place"
            elif target is not None and mv is not None and num(b["lines"][target][1]) is not None:
                line = b["lines"][target][1]
                gap = abs(num(line) - mv)
                zone = (f"; we hold a {names[got]} place, " if got else "; ") + \
                    f"{gap:.{places(line, me['score'])}f} short of {names[target]}"
        rows.append(["Medal lines", f"{E(str(gs))} / {E(str(ss))} / {E(str(bs))}",
                     f"Gold, silver and bronze at places {g:,}, {s:,} and {br:,} ({b['rules'][0]}; silver and "
                     f"bronze {b['rules'][1]}){zone}"])
    else:
        rows.append(["Medal lines", NA, NA])

    kday = kaggle_day(st, now)
    today = [x for x in subs or [] if x["t"] >= kday]
    pending = [x["id"] or x["what"][:24] for x in subs or [] if x["status"] in ("PENDING", "RUNNING")]
    rows.append(["Kaggle day slots", f"{len(today)} of {rich(st.get('daily_slots', 5))} used"
                 if subs is not None else offline,
                 f"Current Kaggle day: {fmt(kday)} to {fmt(kday + timedelta(days=1))} {tzl}"
                 + (f"; scoring now: {', '.join(map(E, pending))}" if pending else "")
                 + (f"; {subs_at}" if subs_at else "")])
    if subs:
        latest = "; ".join(f"{E(x['id'] or x['what'][:24])} {E(x['score']) or E(x['status'].lower())} "
                           f"({fmt(x['t'])})" for x in subs[:3])
        newest = subs[0]
        rows.append(["Latest submissions", E(newest["score"]) or E(newest["status"].lower()),
                     latest + (f"; {subs_at}" if subs_at else "")])
    else:
        rows.append(["Latest submissions", "none yet" if subs is not None else offline,
                     subs_at[:1].upper() + subs_at[1:] if subs is not None else "The Kaggle API was not read"
                     if ctx["offline"] else "The Kaggle API did not answer"])
    quota = gq and gq["used"] is not None and gq["total"] is not None
    sess = gq and gq["cap"] and E(f"; sessions in use: GPU {gq['in_use'].get('gpu', 0)}/{gq['cap'].get('gpu', '?')}, "
                                  f"CPU {gq['in_use'].get('cpu', 0)}/{gq['cap'].get('cpu', '?')}")
    refresh = ""
    if quota and gq["refresh"]:
        try:
            refresh = f", resets {fmt(iso(gq['refresh']), '%a %b %-d %-I:%M %p')}"
        except ValueError:
            pass
    # the receipt's account read carries no session counts
    sess = sess or ("; sessions in use: n/a" if gpu_at else "")
    rows.append(["Kaggle GPU week", f"{gq['used']:.1f} of {gq['total']:.0f} h" if quota else
                 (offline if gq is None else NA),
                 (f"{gq['left']:.1f} h left{refresh}{sess}" + (f"; {gpu_at}" if gpu_at else ""))
                 if quota and gq["left"] is not None else
                 (gpu_at[:1].upper() + gpu_at[1:] + sess) if quota and gpu_at else
                 "The Kaggle API was not read" if ctx["offline"] else ""])

    sp = ctx["spend"]
    if sp:
        every, agent, budget = sp["every"], ctx["agent"], num(st.get("daily_budget_usd"))
        d0, week = ctx["today"], ctx["today"] - timedelta(days=6)
        if agent:
            runs = f", {usd(agent['runs_today'])} of that its job runs" if agent["runs_today"] else ""
            notes = [f"AI agent {usd(agent['today'])} of it (autocode{runs})",
                     f"cost ledger {usd(every(week))} in the last 7 days"]
        else:
            notes = [f"{usd(every(week))} in the last 7 days", f"AI agent spend n/a ({E(ctx['agent_why'])})"]
        if budget:
            notes.append(f"budget {usd(budget)} a day")
        if ctx.get("ai_budget"):
            notes.append(f"AI budget {usd(ctx['ai_budget'])} a day")
        if agent and agent["cap"]:
            notes.append(f"autocode's cap {usd(agent['cap'])} a day"
                         + (f", {usd(agent['left'])} left" if agent["left"] is not None else ""))
        rows.append(["Spend today", usd(every(d0) + (agent["today"] if agent else 0.0)), "; ".join(notes)])
    else:
        rows.append(["Spend today", NA, NA])
    todo = [rich(x) for x in st.get("owner_actions") or []]
    rows.append(["For the owner", f"{len(todo)} to do" if todo else "Nothing",
                 "; ".join(f"{i}. {x}" for i, x in enumerate(todo, 1)) if todo else "Nothing waits on the owner"])
    out = [table(["Metric", "Value", "Note"], rows, [17, 15, 68], "headline", lft=(0, 2))]
    if st.get("summary"):
        out.append(f"<p>{rich(st['summary'])}</p>")
    notes = [rich(x) for x in st.get("notes") or []]
    if notes:
        out.append("<ul>" + "".join(f"<li>{x}</li>" for x in notes) + "</ul>")
    return "".join(out)


def aged(t, now, after=24):
    """" (N h old)" or " (N days old)" for a time over `after` hours ago, else ""."""
    h = (now - t).total_seconds() / 3600
    if h < after:
        return ""
    return f" ({h:.0f} h old)" if h < 48 else f" ({h / 24:.0f} days old)"


def outlook_part(st, now, ctx):
    """The expected best score and rank, a line per time, as of the outlook's "at"; "" without lines."""
    ol = st.get("outlook") or {}
    lines = ol.get("lines") or []
    if not lines:
        return ""
    try:
        at = iso(ol["at"])
    except Exception:
        at = None
    rows = []
    for x in lines:
        x = x if isinstance(x, dict) else {"basis": x}
        s = " ".join(str(x.get("when") or "").split())
        t, has_time = when_of(s)
        m = re.fullmatch(r"in (\d+) days?", s, re.I)
        if s.lower() == "final":
            when = "Final"
        elif t:
            when = fmt(t, "%a %b %-d %-I:%M %p") if has_time else t.strftime("%a %b %-d")
        else:
            when = rich(s[:1].upper() + s[1:])
            if m and at:
                when += f" ({fmt(at + timedelta(days=int(m.group(1))), '%a %b %-d')})"
        rows.append([f'<span class="nw">{when}</span>', rich(x.get("score")), rich(x.get("rank")),
                     rich(x.get("basis"))])
    head = f"Outlook as of {fmt(at)} {ctx['tzl']}{aged(at, now)}" if at else "Outlook"
    return f"<h3>{head}</h3>" + table(["When", "Score", "Rank", "Basis"], rows, [22, 13, 12, 53], "split compact",
                                      lft=(3,))


def tracks_part(st, now):
    """One row per work track: its state, its last gain and how long ago, a note; "" without tracks."""
    today, rows = now.astimezone(TZ).date(), []
    for x in st.get("tracks") or []:
        x = x if isinstance(x, dict) else {"name": x}
        g = x.get("last_gain")
        t, _ = when_of(g)
        if t:
            n = (today - t.date()).days
            ago = " (today)" if n == 0 else f" ({n} day{'s' if n != 1 else ''} ago)" if n > 0 else ""
            last = f'<span class="nw">{t:%a %b %-d}{ago}</span>'
        else:
            last = rich(g) if g not in (None, "") else "none yet"
        rows.append([f"<b>{rich(x.get('name'))}</b>", rich(x.get("state")), last, rich(x.get("note"))])
    if not rows:
        return ""
    return "<h3>Work Tracks</h3>" + table(["Track", "State", "Last gain", "Note"], rows, [20, 11, 21, 48],
                                          "split compact", lft=(0, 3))


def filled(v):
    """Whether a value of the status JSON says something: not null, not blank."""
    return v is not None and str(v).strip() != ""


def day_text(v, today):
    """A day or a time of the status JSON with how far it is from today, as "Tue Dec 16 (in 2 days)", in the page's
    zone; any other text as it is."""
    t, _ = when_of(v)
    if not t:
        return rich(v)
    n = (t.date() - today).days
    days = f"{abs(n)} day{'s' if abs(n) != 1 else ''}"
    far = "today" if n == 0 else f"in {days}" if n > 0 else f"{days} ago"
    return f'<span class="nw">{t:%a %b %-d} ({far})</span>'


def evidence_time(root, path):
    """(The time of a challenger's evidence, None), or (None, why it has none: "not found", "not in the project").
    The path runs from the project root and stays inside the project (a link such as __out is followed). A file's
    time is its modification time; a folder's is the newest among its direct entries, its own when it holds none."""
    base = os.path.normpath(root)
    full = os.path.normpath(os.path.join(base, str(path).strip()))
    if full != base and not full.startswith(os.path.join(base, "")):
        return None, "not in the project"
    try:
        if os.path.isdir(full):
            times = []
            with os.scandir(full) as entries:
                for e in entries:
                    try:
                        times.append(e.stat().st_mtime)
                    except OSError:
                        pass  # a link to nothing
            t = max(times) if times else os.stat(full).st_mtime
        else:
            t = os.stat(full).st_mtime
    except OSError:
        return None, "not found"
    return datetime.fromtimestamp(t, timezone.utc), None


def research_part(st, now, ctx):
    """The Research block after the work tracks: the table of research_table under its heading; "" without the
    block, and when the block lists research lines: the page then opens with one Research block (lines_part), which
    holds this table too."""
    if research_lines(st):
        return ""
    rows = research_table(st, now, ctx)
    return "<h3>Research</h3>" + rows if rows else ""


def research_table(st, now, ctx):
    """The research that can close the gap to the goal, a row for each thing the status JSON's "research" has: the
    target and the gap to it, the largest error, the challenger, its milestone, the age of its evidence, the last
    decision and the freeze; "" without the block."""
    rs = st.get("research")
    if not isinstance(rs, dict):
        return ""
    today = now.astimezone(TZ).date()

    def part(k, text):
        # an object, or a plain text taken as its main field; {} when nothing in it says anything
        v = rs.get(k)
        v = v if isinstance(v, dict) else {text: v}
        return v if any(filled(x) for x in v.values()) else {}

    target, ch = part("target", "what"), part("challenger", "state")
    decided, freeze = part("decided", "what"), part("freeze", "why")
    rows = []
    if target:
        notes = [rich(target["what"])] if filled(target.get("what")) else []
        chain = st.get("lineage") or []
        newest = chain[-1] if chain and isinstance(chain[-1], dict) else {}
        goal, best = num(target.get("score")), num(newest.get("score"))
        if goal is not None and best is not None:
            # the board's direction says when the target is reached; without a board only an equal score does
            high = (ctx.get("board") or {}).get("high")
            entry = f" (entry {rich(newest.get('entry'))})" if filled(newest.get("entry")) else ""
            done = best == goal or (high is not None and (best > goal) == high)
            p = places(target.get("score"), newest.get("score"))
            notes.append(f"the newest best is {rich(newest.get('score'))}{entry}: "
                         + ("the target is reached" if done else f"needs {goal - best:+.{p}f}"))
        rows.append(["Target", rich(target.get("score")), "; ".join(notes)])
    if filled(rs.get("error")):
        rows.append(["Largest error", "", rich(rs["error"])])
    if ch:
        state = " ".join(str(ch.get("state") or "").split())
        notes = [": ".join(x for x in (f"<b>{rich(ch['name'])}</b>" if filled(ch.get("name")) else "",
                                       rich(ch["differs"]) if filled(ch.get("differs")) else "") if x)]
        if state.lower() == "blocked":
            if filled(ch.get("blocker")):
                notes.append(f"blocked by: {rich(ch['blocker'])}")
            if filled(ch.get("remedy")) or filled(ch.get("remedy_by")):
                notes.append("remedy" + (f": {rich(ch['remedy'])}" if filled(ch.get("remedy")) else "")
                             + (f" by {day_text(ch['remedy_by'], today)}" if filled(ch.get("remedy_by")) else ""))
        rows.append(["Challenger", rich(state) or NA, "; ".join(x for x in notes if x)])
        if filled(ch.get("milestone")) or filled(ch.get("milestone_by")):
            rows.append(["Milestone", day_text(ch["milestone_by"], today) if filled(ch.get("milestone_by")) else
                         "no date", rich(ch.get("milestone"))])
        if filled(ch.get("evidence")):
            t, why = evidence_time(ctx["root"], ch["evidence"]) if ctx.get("root") else (None, "not found")
            # a time in the future counts as now
            t = min(t, now) if t else None
            h = (now - t).total_seconds() / 3600 if t else 0
            age = why if not t else f"{h * 60:.0f} min old" if h < 1 else f"{h:.0f} h old" if h < 48 else \
                f"{h / 24:.0f} days old"
            rows.append(["Evidence", age, f"<code>{E(str(ch['evidence']).strip())}</code>"
                         + (f", last written {fmt(t)}" if t else "")])
    if decided:
        rows.append(["Last decision", day_text(decided["at"], today) if filled(decided.get("at")) else "no date",
                     rich(decided.get("what"))])
    if freeze:
        owner = f"the owner: {rich(freeze['owner'])}" if filled(freeze.get("owner")) else ""
        rows.append(["Frozen since", day_text(freeze["at"], today) if filled(freeze.get("at")) else "no date",
                     "; ".join(x for x in (rich(freeze.get("why")), owner) if x)])
    if not rows:
        return ""
    return table(["Item", "Value", "Note"], rows, [15, 23, 62], "split compact", lft=(0, 2))


def research_lines(st):
    """The research lines of the status JSON's "research" as objects (a plain text is a line's name); [] without
    one that says something."""
    rs = st.get("research")
    lines = rs.get("lines") if isinstance(rs, dict) else None
    lines = [x if isinstance(x, dict) else {"name": x} for x in lines or []]
    # a part of a line that is an object says something when one of its own fields does
    return [x for x in lines if any(any(filled(y) for y in v.values()) if isinstance(v, dict) else filled(v)
                                    for v in x.values())]


def lines_part(st, now, ctx):
    """The Research block that opens the page: a row per research line with its state, its last result and the
    next one with their dates, who works on it and where, and what it waits on; under it the table of the rest of
    the block (research_table); "" without lines."""
    lines = research_lines(st)
    if not lines:
        return ""
    today = now.astimezone(TZ).date()

    def part(x, k, text):
        # an object, or a plain text taken as its main field; {} when nothing in it says anything
        v = x.get(k)
        v = v if isinstance(v, dict) else {text: v}
        return v if any(filled(y) for y in v.values()) else {}

    def dated(at, what):
        # the date first: "Fri Dec 18 (1 day ago): +0.012 vs the base"
        return ": ".join(y for y in (day_text(at, today) if filled(at) else "no date", what) if y)

    rows = []
    for x in lines:
        state = " ".join(str(x.get("state") or "").split())
        last, nxt = part(x, "last", "result"), part(x, "next", "what")
        if last:
            what = rich(last["what"]) if filled(last.get("what")) else ""
            done = dated(last.get("at"), f"{rich(last['result'])} ({what})" if filled(last.get("result")) and what
                         else rich(last["result"]) if filled(last.get("result")) else what)
        else:
            done = "none yet" + (f", started {day_text(x['started'], today)}" if filled(x.get("started")) else "")
        if nxt:
            due = dated(nxt.get("by"), rich(nxt["what"]) if filled(nxt.get("what")) else "")
        else:
            # a line that goes on says what it measures next
            due = "" if state.lower() in LINE_CLOSED else '<span class="pending">not set</span>'
        waits = rich(x["waits_on"]) if filled(x.get("waits_on")) else \
            '<span class="pending">not said</span>' if state.lower() in LINE_WAITS else ""
        rows.append([f"<b>{rich(x.get('name'))}</b>", rich(state) or NA, done, due,
                     " on ".join(rich(x[k]) for k in ("who", "where") if filled(x.get(k))), waits])
    return ("<h3>Research</h3>"
            + table(["Line", "State", "Last result", "Next result", "Who and where", "Waits on"], rows,
                    [14, 9, 27, 24, 12, 14], "split compact", lft=(0, 2, 3, 5))
            + research_table(st, now, ctx))


def read_runs(root, slug):
    """The open run records of a competition, as kaggle_runs.py keeps them (<root>/__data/kaggle/<slug>/runs/
    <id>.json, one JSON object per run of a job, a worker or a script): those whose state is ready, running or
    waiting, each with its file's stem as "id" and its state in lower case. A file that cannot be read, is no JSON
    object or is named as no run ID is passed over; [] without the folder."""
    d = os.path.join(root, "__data", "kaggle", slug, "runs")
    try:
        names = sorted(f for f in os.listdir(d) if RUN_RE.fullmatch(f))
    except OSError:
        return []
    runs = []
    for name in names:
        try:
            doc = json.loads(read_text(os.path.join(d, name)))
        except (OSError, ValueError):
            continue  # a record half written, or a file that is no record
        state = doc.get("state") if isinstance(doc, dict) else None
        state = state.strip().lower() if isinstance(state, str) else ""
        if state in RUN_OPEN:
            runs.append(dict(doc, id=name[:-len(".json")], state=state))
    return runs


def run_time(v):
    """(time in the page's zone, has a time of day) of a run record's time: a day, or an ISO time (UTC when it has
    no offset, as the plugin's tools write times); (None, False) for anything else."""
    s = str(v or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", s):
            return datetime.combine(date.fromisoformat(s), dtime(), tzinfo=TZ), False
        return iso(s).astimezone(TZ), True
    except ValueError:
        return None, False


def runs_part(ctx, now):
    """What runs where: a row per open run record (ctx["runs"], see read_runs): the running ones, then the waiting,
    then the ready, the longest in its state first; at most RUN_ROWS rows, then how many more; "" without one. Since
    is the start of a running one, the time a ready one became ready and the last change of a waiting one."""
    runs = ctx.get("runs") or []
    if not runs:
        return ""
    today = now.astimezone(TZ).date()

    def plain(v):
        return E(" ".join(str(v).split())) if filled(v) else ""

    def shown(v):
        # a day as the page shows its days, a time with its hour, any other text as it is
        t, has_time = run_time(v)
        return plain(v) if not t else f'<span class="nw">{fmt(t)}</span>' if has_time else day_text(str(v), today)

    def since(x):
        return x.get({"running": "started_at", "ready": "ready_at"}.get(x["state"], "updated_at"))

    def order(x):
        t, _ = run_time(since(x))
        return RUN_OPEN.index(x["state"]), t is None, t or now, x["id"]

    runs = sorted(runs, key=order)
    rows = []
    for x in runs[:RUN_ROWS]:
        if x["state"] == "waiting":
            last = f"waits on: {plain(x.get('waits_on'))}" if filled(x.get("waits_on")) else \
                'waits on: <span class="pending">not said</span>'
        elif filled(x.get("next")):
            needs = str(x.get("needs") or "").strip().lower()
            last = f"next: {plain(x['next'])}" + (f" (needs the {needs})" if needs in ("master", "owner") else "")
        else:
            last = ""
        rows.append([": ".join(y for y in (f"<b>{E(x['id'])}</b>", plain(x.get("what"))) if y), plain(x.get("line")),
                     plain(x.get("owner")), plain(x.get("where")), x["state"], shown(since(x)),
                     shown(x.get("deadline")), last])
    out = ["<h3>What Runs Where</h3>",
           table(["Run", "Line", "Who", "Where", "State", "Since", "Due", "Waits on or next"], rows,
                 [27, 10, 10, 8, 7, 11, 12, 15], "split compact", lft=(0, 1, 7))]
    rest = [x["state"] for x in runs[RUN_ROWS:]]
    if rest:
        counts = ", ".join(f"{rest.count(k)} {k}" for k in RUN_OPEN if k in rest)
        out.append(f'<p class="note">and {len(rest)} more ({counts})</p>')
    return "".join(out)


def entry_part(st, now, ctx):
    """One line for the next submission, from the status JSON's "next_entry": what it is, when, and what is
    expected of it; "" without it."""
    v = st.get("next_entry")
    v = v if isinstance(v, dict) else {"what": v}
    t, has_time = when_of(v.get("when"))
    when = "" if not filled(v.get("when")) else rich(v["when"]) if not t else \
        f'<span class="nw">{fmt(t, "%a %b %-d %-I:%M %p")} {ctx["tzl"]}</span>' if has_time else \
        day_text(v["when"], now.astimezone(TZ).date())
    parts = [rich(v["what"]) if filled(v.get("what")) else "", when,
             f"expected {rich(v['expected'])}" if filled(v.get("expected")) else ""]
    if not any(parts):
        return ""
    return f"<p><b>Next entry:</b> {'; '.join(x for x in parts if x)}</p>"


def signed(v):
    """A gain such as "+0.007" or "−0.002" as a number, else None."""
    return num(str(v).replace("+", "").replace("−", "-")) if v not in (None, "") else None


def lineage_part(st, most=LINEAGE_ROWS):
    """The chain of new bests, the newest `most` of it (LINEAGE_ROWS; fewer in a fit), and the gains summed for own
    work and public material over all of it; "" without one."""
    chain = [x if isinstance(x, dict) else {"what": x} for x in st.get("lineage") or []]
    if not chain:
        return ""
    p = places(*(x.get(k) for x in chain for k in ("score", "gain") if x.get(k) not in (None, "")))
    rows, sums, prev = [], {}, None
    for x in chain:
        s, g, shown = num(x.get("score")), signed(x.get("gain")), rich(x.get("gain"))
        # a step without its gain: the rise over the entry before
        if g is None and s is not None and prev is not None and x.get("gain") in (None, ""):
            g = s - prev
            shown = f"{g:+.{p}f}"
        prev = s if s is not None else prev
        origin = " ".join(str(x.get("origin") or "").split()).lower()
        if g is not None:
            k = origin if origin in ORIGINS else "other"
            n, v = sums.get(k, (0, 0.0))
            sums[k] = (n + 1, v + g)
        rows.append([rich(x.get("entry")), rich(x.get("score")), shown, ORIGINS.get(origin) or rich(x.get("origin")),
                     rich(x.get("what"))])
    out = ["<h3>Best-Score Lineage</h3>"]
    if sums:
        first = chain[0]
        base = f" since entry {rich(first.get('entry'))} ({rich(first.get('score'))})" if first.get("gain") in (
            None, "") and first.get("entry") not in (None, "") and first.get("score") not in (None, "") else ""
        parts = []
        for k, label in (("own", "own work"), ("public", "public material"), ("other", "unmarked")):
            n, v = sums.get(k, (0, 0.0))
            if n:
                parts.append(f"{label} {v:+.{p}f} in {n} step{'s' if n != 1 else ''}")
            elif k != "other":
                parts.append(f"{label} none")
        out.append(f"<p><b>Gains{base}:</b> {'; '.join(parts)}.</p>")
    if len(rows) > most:
        out.append(f'<p class="note">The newest {most} of {len(rows)} steps; the gains above count them '
                   f'all.</p>')
    out.append(table(["Entry", "Score", "Gain", "Source", "What"], rows[-most:], [9, 10, 10, 15, 56],
                     "split compact", lft=(4,)))
    return "".join(out)


def board_section(ctx, fig):
    pg, b = ctx["progress"], ctx["board"]
    if not pg:
        return f"<p>{NA}: no saved full leaderboard snapshot" + (f" for {E(ctx['slug'])}" if ctx["slug"] else
                                                                   " (no competition slug)") + ".</p>"
    parts = []
    short_charts = ctx.get("compact", False)
    chart = safe("the score chart", score_chart, pg, HEIGHTS["score"][short_charts])
    drawn = any(s["me"] for s in pg["series"])
    if chart:
        items = [("me", "", f"Our team ({short(ctx['team'], 30)})" if ctx["team"] else "Our team")] if drawn else []
        items += [("line", TEAM_COLORS[i % len(TEAM_COLORS)], f"#{r['rank']} {short(r.get('team_name'), 20)}")
                  for i, r in enumerate(pg["leaders"])]
        items += [("dash", c, f"{n} line") for n, c in MEDALS]
        span = f"{fmt(pg['series'][0]['t'], '%b %-d')} to {fmt(pg['series'][-1]['t'], '%b %-d')}"
        boards = f"{b['count']} of {b['saved']}" if b["saved"] > b["count"] else str(b["count"])
        parts.append(fig(chart, f"Public score of our team and the top {len(pg['leaders'])} teams, with the medal "
                                f"lines, from {boards} saved boards, {span}; "
                                f"{'higher' if pg['high'] else 'lower'} is better.", key(items)))
    else:
        parts.append(f"<p>Score chart: {NA}</p>")
    if drawn:
        chart = safe("the rank chart", rank_chart, pg, HEIGHTS["rank"][short_charts])
        parts.append(fig(chart, "Our place over time on a log scale, first place at the top, against the medal "
                                "places and the number of teams (dotted).") if chart else f"<p>Rank chart: {NA}</p>")
    else:
        parts.append(f"<p>Our place over time: {NA} (the team is not on the saved boards"
                     + ("" if ctx["team"] else "; set the JSON's \"team\"") + ").</p>")
    return "".join(parts)


def untagged(v):
    """A status as plain text: its <b>, <i> or <code> tags left out."""
    return re.sub(r"<[^>]*>", "", str(v or ""))


def closed(status):
    """Whether a plan item's status closes it: it starts with a closed word (CLOSED_RE) and names no later step."""
    s = untagged(status)
    return bool(CLOSED_RE.match(s)) and not LATER_RE.search(s)


def plan_rollup(older, cut, most=None):
    """Rows (day or week, closed items) of the closed plan items before cut, newest first: one per day for the week
    before cut, then one per week from Monday to Sunday. With most (a fit), at most that many rows: the newest
    most - 1, then one "Before <day>" row counting every older item."""
    by_day = cut.date() - timedelta(days=7)
    groups = {}
    for t, _, _, _ in older:
        d = t.date()
        mon = d - timedelta(days=d.weekday())
        span = (d, d) if d >= by_day else (mon, min(mon + timedelta(days=6), by_day - timedelta(days=1)))
        groups[span] = groups.get(span, 0) + 1
    spans = sorted(groups.items(), reverse=True)
    fold = spans[most - 1:] if most and most > 1 and len(spans) > most else []
    rows = [[f'<span class="nw">{a:%a %b %-d}{"" if a == b else f" to {b:%a %b %-d}"}</span>', str(n)]
            for (a, b), n in spans[:len(spans) - len(fold)]]
    if fold:
        rows.append([f'<span class="nw">Before {spans[most - 2][0][0]:%a %b %-d}</span>', str(sum(n for _, n in fold))])
    return rows


def plan_section(st, now, ctx, fig):
    items = []
    for i, x in enumerate(st.get("plan") or []):
        x = x if isinstance(x, dict) else {"what": x}
        t, has_time = when_of(x.get("when"))
        items.append((t, has_time, i, x))
    items.sort(key=lambda it: (it[0] is None, it[0] or now, it[2]))
    # the last days in full, from the start of the day that many days back; of the older items only the closed ones
    # are counted instead
    cut = datetime.combine(now.astimezone(TZ).date() - timedelta(days=ctx.get("plan_days", PLAN_DAYS)), dtime(),
                           tzinfo=TZ)
    keep = [it[0] is None or it[0] >= cut or not closed(it[3].get("status")) for it in items]
    shown = [it for it, k in zip(items, keep) if k]
    older = [it for it, k in zip(items, keep) if not k]
    parts = []
    tzl = ctx["tzl"]
    # a fit's row limits, and where it notes what it trimmed (see FITS)
    fit, trims = ctx.get("fit") or {}, ctx.get("trims", {})
    if shown:
        marks = [(n, t + (timedelta(hours=12) if not has_time else timedelta()), str(x.get("status") or ""))
                 for n, (t, has_time, _, x) in enumerate(shown, 1) if t]
        first = kaggle_day(st, now)
        resets = [first + timedelta(days=i) for i in range(9)]
        chart = safe("the timeline", timeline_chart, marks, resets, now) if marks else None
        if chart:
            parts.append(fig(chart, "The next seven days: plan items by their number in the table (gray done, blue "
                                    "in progress, orange to do), Kaggle day resets (dashed) and now (solid)."))
        rows = []
        for n, (t, has_time, _, x) in enumerate(shown, 1):
            when = rich(x.get("when")) if not t else fmt(t, "%a %b %-d %-I:%M %p") if has_time else \
                t.strftime("%a %b %-d")
            rows.append([str(n), f'<span class="nw">{when}</span>', rich(x.get("what")), rich(x.get("status"))])
        parts.append(table(["#", f"When ({tzl})", "What", "Status"], rows, [5, 19, 60, 16], "split compact",
                           lft=(2, 3)))
    elif older:
        parts.append(f"<p>No plan items since {cut:%a %b %-d}.</p>")
    else:
        parts.append("<p>No plan items yet.</p>")
    if older:
        every, rolled = plan_rollup(older, cut), plan_rollup(older, cut, fit.get("rollup"))
        if len(rolled) < len(every):
            trims["rollup"] = (f"Earlier Plan Items: {len(rolled)} rows, the oldest {len(every) - len(rolled) + 1} "
                               "folded into one")
        parts.append(f'<h3>Earlier Plan Items</h3><p class="note">The closed items before {cut:%a %b %-d}, counted '
                     f'by day and then by week; the status JSON keeps them in full.</p>'
                     + table(["Day or week", "Closed items"], rolled, [60, 40], "split compact", lft=(0,)))
    if ctx["events"]:
        labels = st.get("labels") or {}
        events = ctx["events"][:fit["events"]] if fit.get("events") else ctx["events"]
        cut = f" (the next {len(events)} of {len(ctx['events'])} events)" if len(events) < len(ctx["events"]) else ""
        if cut:
            trims["events"] = f"Coming Schedule: the next {len(events)} of {len(ctx['events'])} events"
        parts.append(f"<h3>Coming Schedule{cut}</h3>" + table([f"When ({tzl})", "Event"], [
            [fmt(t, "%a %b %-d %-I:%M %p"), E(labels.get(g) or str(g).replace("-", " ").capitalize())]
            for t, g in events], [30, 70], "split compact", lft=(1,)))
    elif ctx["events"] is None:
        parts.append(f"<h3>Coming Schedule</h3><p>{NA} (the schedule or its clock file could not be read)</p>")
    return "".join(parts)


def spend_section(st, ctx, fig):
    sp = ctx["spend"]
    if not sp:
        return f"<p>{NA}</p>"
    days, cats, data, rows = sp["days"], sp["cats"], sp["data"], sp["rows"]
    budget, agent = num(st.get("daily_budget_usd")), ctx["agent"]
    start = ctx["start"]
    # the totals first: they read first, and a short table ahead of the chart leaves less of a gap when the chart
    # moves to the next page
    parts = [table(["Category", "Today", "Last 7 days", f"Since {start:%b %-d}"], rows, [40, 20, 20, 20],
                   "split compact", lft=(0,))]
    notes = []
    if agent:
        runs = [f"{usd(v)} of {what}" for v, what in ((agent["runs_today"], "today's spend"),
                                                      (agent["runs_total"], "the total")) if v is not None]
        cap = (f"autocode's daily cap is {usd(agent['cap'])}"
               + (f", {usd(agent['left'])} left" if agent["left"] is not None else "")
               if agent["cap"] else "autocode sets no daily cap")
        notes.append("AI agent: the spend of this session's autocode agent"
                     + (f"; its job runs are {' and '.join(runs)}" if runs else "") + f"; {cap}. Autocode gives "
                     "today's spend and the total only, so the last 7 days are n/a and the chart shows the cost "
                     "ledger alone.")
    else:
        notes.append(f"AI agent spend: n/a ({E(ctx['agent_why'])}).")
    if ctx.get("ai_budget"):
        notes.append(f"The pack's daily AI budget is {usd(ctx['ai_budget'])}.")
    if ctx["ledger"] is None:
        notes.append(f"The cost ledger ({E(ctx['ledger_rel'])}) does not exist yet: other costs show none.")
    if ctx["ledger_bad"]:
        notes.append(f"{ctx['ledger_bad']} line{'s' if ctx['ledger_bad'] != 1 else ''} of the cost ledger could not "
                     f"be read.")
    if notes:
        parts.append(f'<p class="note">{" ".join(notes)}</p>')
    if cats:
        chart = safe("the spending chart", spend_chart, days, cats, data, budget,
                     HEIGHTS["spend"][ctx.get("compact", False)])
        if chart:
            items = [("box", COLORS[k % len(COLORS)], E(c)) for k, c in enumerate(cats)]
            items += [("dash", "#333333", f"daily budget {usd(budget)}")] if budget else []
            parts.append(fig(chart, f"Spend per day by category from the cost ledger, {days[0]:%b %-d} to "
                                    f"{days[-1]:%b %-d}; the AI agent's spend is not drawn.", key(items)))
    else:
        parts.append("<p>No costs in the cost ledger yet.</p>")
    week = ctx["today"] - timedelta(days=6)
    big = sorted((x for x in ctx["ledger"] or [] if week <= x[0] <= ctx["today"]), key=lambda x: -x[2])[:5]
    if big:
        parts.append("<h3>Largest Costs in the Last 7 Days</h3>" + table(
            ["Day", "Category", "What", "Cost"],
            [[f'<span class="nw">{d:%a %b %-d}</span>', E(c), E(w), usd(v)] for d, c, v, w in big],
            [14, 18, 56, 12], "split compact", lft=(1, 2), keep=2))
    return "".join(parts)


def lease_text(end, now):
    # one unbroken piece: a wrapped "(52 h left)" would be a runt
    left = (end - now).total_seconds() / 3600
    return f'<span class="nw">{fmt(end)} ' + (f"({left:.0f} h left)" if left > 0 else "(ended)") + "</span>"


def resource_section(st, now, ctx):
    hosts, ends, tzl = ctx["hosts"] or [], ctx["ends"], ctx["tzl"]
    by_host = {str(h["name"]): h for h in hosts}
    rows, seen = [], set()

    def cost(v):
        return usd(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else rich(v)

    def uses(v):
        if isinstance(v, list):
            return "; ".join((f"{rich(u.get('when'))}: {rich(u.get('what'))}" if u.get("when") else rich(u.get("what")))
                             if isinstance(u, dict) else rich(u) for u in v)
        return rich(v)

    for r in st.get("resources") or []:
        r = r if isinstance(r, dict) else {"name": r}
        name = str(r.get("name") or "")
        seen.add(name)
        h, end = by_host.get(name), ends.get(name)
        until = lease_text(end, now) if end else rich(r.get("until"))
        period = " to ".join(x for x in (rich(r.get("from")), until) if x)
        status = rich(r.get("status")) or ("lease ended" if end and end < now else "leased" if end else "")
        rows.append([f'<b class="nw">{rich(name)}</b>' if h or end else f"<b>{rich(name)}</b>",
                     rich(r.get("kind")) or ("machine" if h or end else ""),
                     rich(r.get("what")) or (E(str(h.get("gpus") or "")) if h else ""), period, cost(r.get("cost")),
                     status, uses(r.get("uses"))])
    extra = [n for n in by_host if n not in seen] + sorted(n for n in ends if n not in seen and n not in by_host)
    for name in extra:
        h, end = by_host.get(name), ends.get(name)
        rows.append([f'<b class="nw">{E(name)}</b>', "machine", E(str(h.get("gpus") or "")) if h else "",
                     lease_text(end, now) if end else NA, "",
                     "lease ended" if end and end < now else "leased" if end else "in the host list", ""])
    health = fleet_part(ctx, now)
    if not rows:
        return "<p>No resources listed yet.</p>" + ("" if ctx["hosts"] is not None else
                                                   f'<p class="note">Host list ({E(ctx["hosts_rel"])}): {NA}.</p>') \
            + health
    out = [table(["Name", "Kind", "What it is", f"From and until ({tzl})", "Cost", "Status", "Used for"], rows,
                 [12, 7, 24, 17, 9, 10, 21], "split compact", lft=(0, 2, 3, 6))]
    notes = []
    if ctx["hosts"] is None:
        notes.append(f"Host list ({E(ctx['hosts_rel'])}): {NA}.")
    if ends:
        notes.append(f"Lease ends read {fmt(ctx['lease_read']) if ctx['lease_read'] else 'at an unknown time'}.")
    if notes:
        out.append(f'<p class="note">{" ".join(notes)}</p>')
    return "".join(out) + health


def fleet_part(ctx, now):
    """Each machine's health, busy share, GPUs seen of its total, check time and a short note; "" without a host
    health file."""
    fl = ctx.get("fleet")
    if not fl:
        return ""
    rows = []
    for name, owner, h in fl["rows"]:
        who = E(owner) if owner else "this project"
        if not h:
            rows.append([f'<b class="nw">{E(name)}</b>', who, NA, "", "", "", "not in its health file"])
            continue
        health = " ".join(str(h.get("health") or "").split())
        busy, gpus, seen = num(h.get("busy")), num(h.get("gpus")), num(h.get("gpus_visible"))
        gpu = f"{seen:g} of {gpus:g}" if seen is not None and gpus is not None else f"{gpus:g}" if gpus else ""
        try:
            t = iso(h["checked"])
            checked = f'<span class="nw">{fmt(t)}{aged(t, now, HEALTH_OLD_HOURS)}</span>'
        except Exception:
            checked = NA
        # the thresholds crossed, as the check words them; without any, the readings behind them
        notes = h.get("notes")
        notes = [str(x) for x in (notes if isinstance(notes, list) else [notes]) if x not in (None, "")]
        xid, temp = num(h.get("xid_new")), num(h.get("temp_max_c"))
        notes = notes or ([f"{xid:g} new Xid error{'s' if xid != 1 else ''}"] if xid else []) + \
            ([f"hottest GPU {temp:g} °C"] if temp is not None else [])
        rows.append([f'<b class="nw">{E(name)}</b>', who,
                     (E(health) if health == "ok" else f"<b>{E(health)}</b>") if health else NA,
                     f"{(busy * 100 if busy <= 1 else busy):.0f}%" if busy is not None else "",
                     f"<b>{gpu}</b>" if seen is not None and gpus is not None and seen < gpus else gpu, checked,
                     "; ".join(rich(x) for x in notes)])
    out = ["<h3>Machine Health</h3>" + table(["Machine", "Owner", "Health", "Busy", "GPUs seen",
                                              f"Checked ({ctx['tzl']})", "Note"], rows,
                                             [14, 13, 8, 7, 9, 18, 31], "split compact", lft=(0, 6))]
    if not rows:
        out = [f"<h3>Machine Health</h3><p>{NA}: no machine in the host health files.</p>"]
    for path in fl["bad"]:
        out.append(f'<p class="note">Host health ({E(path)}): {NA} (the file cannot be read).</p>')
    return "".join(out)


def questions_section(st):
    qs = []
    for q in st.get("questions") or []:
        if isinstance(q, dict):
            extra = [x for x in (f"open since {rich(q['since'])}" if q.get("since") else "", rich(q.get("note")))
                     if x]
            qs.append(rich(q.get("text") or q.get("question")) + (f" ({'; '.join(extra)})" if extra else ""))
        else:
            qs.append(rich(q))
    return "<ol>" + "".join(f"<li>{q}</li>" for q in qs) + "</ol>" if qs else "<p>No open questions.</p>"


def suggestion_section(st, ctx):
    kinds = {"framework": "Framework", "procedure": "Procedure", "resources": "Resources needed",
             "resource": "Resources needed"}
    rows = []
    for s in st.get("suggestions") or []:
        s = s if isinstance(s, dict) else {"text": s}
        kind = str(s.get("kind") or "").strip()
        rows.append([kinds.get(kind.lower(), rich(kind.capitalize()) or "Other"), rich(s.get("text"))])
    out = [table(["Kind", "Suggestion"], rows, [18, 82], "split compact", lft=(0, 1)) if rows else
           "<p>No suggestions in the status JSON.</p>"]
    ideas = ctx["ideas"]
    if ideas:
        # a title's `code` spans show as code
        items = (re.sub(r"`([^`]+)`", r"<code>\1</code>", E(t)) for t in ideas)
        out.append(f"<h3>Newest Entries in {E(ctx['ideas_rel'])}</h3><ul>"
                   + "".join(f"<li>{t}</li>" for t in items) + "</ul>")
    elif ideas is None:
        out.append(f'<p class="note">Improvement suggestions ({E(ctx["ideas_rel"])}): {NA}.</p>')
    return "".join(out)


def build(st, now, ctx):
    """The status page as one HTML document."""
    fig = Figures()
    tzl = ctx["tzl"]
    steps, most = len(st.get("lineage") or []), (ctx.get("fit") or {}).get("lineage") or LINEAGE_ROWS
    if most < min(steps, LINEAGE_ROWS):
        ctx.get("trims", {})["lineage"] = f"Best-Score Lineage: the newest {most} of {steps} steps"
    # first what the owner asks first: the research lines, what runs where, the next entry
    top = lines_part(st, now, ctx) + runs_part(ctx, now) + entry_part(st, now, ctx)
    sections = [
        ("state", "Current State", top + headline(st, now, ctx) + outlook_part(st, now, ctx) + tracks_part(st, now)
         + research_part(st, now, ctx) + lineage_part(st, most)),
        ("board", "Leaderboard Progress", board_section(ctx, fig)),
        ("plan", "Plan and Timeline", plan_section(st, now, ctx, fig)),
        ("spending", "Spending", spend_section(st, ctx, fig)),
        ("resources", "Resources", resource_section(st, now, ctx)),
        ("questions", "Open Questions", questions_section(st)),
        ("suggestions", "Suggestions", suggestion_section(st, ctx)),
    ]
    rev, project = E(str(st.get("rev") or 0)), ctx["project"]
    title = str(st.get("title") or project)
    subtitle = str(st.get("subtitle") or "Project Status")
    built = cadence(ctx.get("min_hours", MIN_HOURS))
    intro = rich(st["intro"]) if st.get("intro") else (
        f"The single status page of {E(project)}: its state, board, plan, spending and resources in one place. It is "
        f"{built}; the revision number rises with each change of the "
        f"status JSON. All times are {tzl} ({E(ctx['tzname'])}).")
    b = ctx["board"]
    taken = [what for what, at in (("the submissions", ctx.get("subs_at")), ("the GPU week", ctx.get("gpu_at"))) if at]
    sources = [f"{E(ctx['status_rel'])} (kept by the master)",
               f"{b['saved']} saved board snapshots, the newest {fmt(b['when'])}" if b else "no saved board snapshot",
               f"no Kaggle API reads in this build: {' and '.join(taken)} as the hourly pass read them at "
               f"{fmt(ctx.get('subs_at') or ctx.get('gpu_at'))}" if ctx["offline"] and taken else
               "no Kaggle API reads (offline build)" if ctx["offline"] else
               f"the submissions and the GPU week read at {fmt(now)}",
               "the cost ledger and autocode's spend report" if ctx.get("agent") else
               "the cost ledger (no autocode spend report)",
               "the host list, lease ends and host health" if ctx.get("fleet") else "the host list and lease ends",
               "the improvement suggestions", *(["the run records"] if ctx.get("runs") else [])]
    head = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="report-date" content="{now.astimezone(TZ):%Y-%m-%d}">
<title>{E(title)} — {E(subtitle)} — Rev. {rev}</title>
{ctx["css"]}<style>{STYLE}</style>
</head>
<body class="viz-root">
<main{' data-layout="compact"' if ctx.get("compact") else ""}>

<h1>{E(title)}<br><span class="h1-subtitle">{E(subtitle)} — Rev. {rev}</span></h1>

<p class="updated">Updated {fmt(now, "%Y-%m-%d %-I:%M %p %Z")} — {built}</p>

<p class="sub">{intro}</p>

<div class="toc" style="--toc-rows: {-(-len(sections) // 3)};">
<ol class="toc-list">
''' + "".join(f'<li><a href="#{a}">{t}</a></li>\n' for a, t, _ in sections) + "</ol>\n</div>\n"
    body = "".join(f'\n<section>\n<h2 id="{a}">{t}</h2>\n{s}\n</section>\n' for a, t, s in sections)
    foot = (f'\n<p class="foot">Sources: {"; ".join(sources)}. Built by kaggle_status.py (the kaggle plugin).</p>\n'
            "\n</main>\n</body>\n</html>\n")
    return head + body + foot


# files and the render

def render(root, pack, env_file, tzname, name=NAME):
    """Render reports/<name>.pdf through the reporting plugin: (ok, message with the layout check, half-empty
    pages it found)."""
    script = os.path.join(root, pack, "plugins", "reporting", "assets", "render.sh")
    cmd = ["bash", "-c", ('. "$1" && ' if env_file else "") + 'exec sh "$2" "$3"', "render", env_file or "", script,
           name]
    started = datetime.now().timestamp()
    try:
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=300, env=dict(os.environ, TZ=tzname))
    except Exception as e:
        return False, f"RENDER FAILED: {e}", 0
    pdf = os.path.join(root, "reports", name + ".pdf")
    if r.returncode == 0 and os.path.exists(pdf) and os.path.getmtime(pdf) >= started - 5:
        check = [x for x in r.stdout.splitlines() if x.startswith(("layout check", "  page ", "  runt"))]
        gaps = re.search(r"layout check: (\d+) half-empty", r.stdout)
        return True, "\n".join(["rendered " + pdf, *check]), int(gaps.group(1)) if gaps else 0
    # the cause can sit above a long Node stack trace
    return False, "RENDER FAILED: " + (r.stderr or r.stdout)[-1500:], 0


def render_fit(root, pack, env_file, tzname, page, gaps, what="shorter charts", before="the first layout"):
    """After a render that left half-empty pages: render a fit of the page (what: its name in the output) beside it
    and keep that one when it leaves fewer; (kept, message, half-empty pages it left)."""
    html_alt = os.path.join(root, "reports", "html", SHORT + ".html")
    pdf_alt = os.path.join(root, "reports", SHORT + ".pdf")
    try:
        write_atomic(html_alt, page)
        ok, msg, left = render(root, pack, env_file, tzname, SHORT)
        if not ok:
            return False, f"{what}: " + msg, gaps
        check = msg.splitlines()[1:2] or ["no layout check"]
        if left >= gaps:
            return False, f"{what}: {check[0]}; kept {before}", gaps
        os.replace(pdf_alt, os.path.join(root, "reports", NAME + ".pdf"))
        os.replace(html_alt, os.path.join(root, "reports", "html", NAME + ".html"))
        return True, f"kept {what}: " + "\n".join(msg.splitlines()[1:]), left
    finally:
        for f in (html_alt, pdf_alt):
            if os.path.exists(f):
                os.remove(f)


def gap_pages(msg):
    """The half-empty pages a render's layout check names, in page order."""
    return sorted({int(n) for n in re.findall(r"^  page (\d+): \d+% empty", msg, re.M)})


def runt_pages(msg):
    """The page of each runt a render's layout check names, in page order (a page once per runt on it)."""
    return sorted(int(n) for n in re.findall(r"^  runt, page (\d+):", msg, re.M))


def pdf_pages(pdf):
    """The text of each page of a PDF, through poppler's pdftotext (the layout check needs poppler too); raises
    when it cannot be read."""
    r = subprocess.run(["pdftotext", "-layout", pdf, "-"], capture_output=True, encoding="utf-8", errors="replace",
                       timeout=120)
    if r.returncode != 0:
        raise RuntimeError("pdftotext: " + (" ".join((r.stderr or "").split())[:120] or f"exit {r.returncode}"))
    return r.stdout.split("\f")


def blocks_on(text):
    """The page's blocks (key, name) whose first line stands in this page text, in reading order (see BLOCKS)."""
    found = []
    for line in text.splitlines():
        line = line.strip()
        for key, name, pattern in BLOCKS:
            if (key, name) not in found and re.fullmatch(pattern, line):
                found.append((key, name))
    return found


def moved_blocks(pdf, pages):
    """({half-empty page: (the block the next page opens with or None, the blocks the page itself holds)}, why the
    PDF's text could not be read or None)."""
    try:
        texts = pdf_pages(pdf)
    except Exception as e:
        return {}, " ".join(str(e).split())[:160] or type(e).__name__
    out = {}
    for n in pages:
        after = blocks_on(texts[n]) if n < len(texts) else []
        out[n] = (after[0] if after else None, blocks_on(texts[n - 1]) if 0 < n <= len(texts) else [])
    return out, None


def fit_applies(blocks, own, moved):
    """Whether shortening these blocks can pull a block back to a half-empty page: one of them stands before the
    block that moved (or, with own, is that block); always when what moved is not known."""
    order = [key for key, _name, _pattern in BLOCKS]
    for after, _holds in moved.values():
        if after is None:
            return True
        last = order.index(after[0])
        if any(order.index(b) < last or (own and b == after[0]) for b in blocks):
            return True
    return not moved


def and_list(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def moved_lines(pages, moved, why):
    """One output line per half-empty page: the block that moved off it and the blocks it holds."""
    out = []
    for n in pages:
        after, holds = moved.get(n) or (None, [])
        if why or not after:
            out.append(f"  page {n}: what moved to page {n + 1} could not be named ("
                       + (why or f"page {n + 1} opens with no block this tool knows") + ")")
            continue
        names = [name for key, name in holds if key != after[0]]
        out.append(f"  page {n}: {after[1]} did not fit and moved to page {n + 1}. "
                   + (f"Page {n} holds {and_list(names)}: shorten one of them, or the text between them"
                      if len(names) > 1 else f"Page {n} holds {names[0]}: shorten it, or the text after it" if names
                      else f"Shorten what stands before it on page {n}"))
    return out


def layout_warning(pages, moved, why, runts=(), tried=1):
    """The one line a build ends with when the page that stays does not pass the layout check: what is left (the
    half-empty pages, of how many layouts rendered, and the runts), then for each half-empty page the block that
    moved off it and the blocks it holds (moved_lines). The page is written all the same: a warning, not a failure."""
    left = []
    if pages:
        left.append(f"{len(pages)} half-empty page{'s' if len(pages) != 1 else ''} left, "
                    + (f"the fewest of the {tried} layouts tried" if tried > 1 else "no automatic fit tried"))
    if runts:
        on = sorted(set(runts))
        left.append(f"{len(runts)} runt{'s' if len(runts) != 1 else ''} left on page{'s' if len(on) != 1 else ''} "
                    f"{and_list([str(n) for n in on])} (named above; no automatic fit shortens a runt)")
    named = [x.strip() for x in moved_lines(pages, moved, why)]
    return ("layout warning (the PDF is written, this is not a failed build): " + "; ".join(left)
            + (": " + "; ".join(named) if named else ""))


def fit_page(root, pack, env_file, tzname, st, now, ctx, page, msg, gaps):
    """After a render whose layout check found something. For half-empty pages: try the automatic fits (FITS) one at
    a time, each on top of those kept, and keep one only when it leaves fewer such pages, so the page that stays is
    the layout with the fewest of them (of two with as many, the one trimmed less). Returns the output lines: each
    fit rendered, what it trimmed and whether it was kept; after a fit that was not kept, "the page as kept: <its
    layout check>", so the last layout check in the output is the kept page's; and, when the page that stays still
    does not pass the check, one last line (layout_warning) that names what still moved."""
    pdf = os.path.join(root, "reports", NAME + ".pdf")
    out, kept, tried = [], {}, 1
    pages = gap_pages(msg)
    moved, why = moved_blocks(pdf, pages) if gaps else ({}, None)
    # the kept page's layout check with its runts, and whether the last one printed is that of a fit that was not kept
    check, stale = next((x for x in msg.splitlines() if x.startswith("layout check")), None), False
    runts = runt_pages(msg)
    try:
        for what, blocks, own, more in FITS:
            if not gaps:
                break
            if not fit_applies(blocks, own, moved):
                continue
            trial, trims = dict(kept, **more), {}
            html_ = build(st, now, dict(ctx, fit=trial, compact=bool(trial.get("compact")), trims=trims))
            if html_ == page:
                continue  # nothing of it on this page: no table that long, no chart
            did = "; ".join(trims[b] for b in blocks if b in trims)
            done, line, gaps = render_fit(root, pack, env_file, tzname, html_, gaps,
                                          what + (f" ({did})" if did else ""),
                                          "the layout before it" if kept else "the first layout")
            out.append(line)
            tried += 1
            stale = not done
            if done:
                kept, page, pages, runts = trial, html_, gap_pages(line), runt_pages(line)
                moved, why = moved_blocks(pdf, pages) if gaps else ({}, None)
                found = re.search(r"layout check: .*", line.splitlines()[0])
                check = found.group(0) if found else check
    except Exception as e:
        # the page kept so far stays, and the warning below is still its own
        out.append(f"automatic fits: stopped ({type(e).__name__}: {e})")
    if stale and check:
        # whoever quotes the last "layout check" line of this output quotes the kept page's
        out.append(f"the page as kept: {check}")
    if gaps or runts:
        out.append(layout_warning(pages, moved, why, runts, tried))
    return out


def drop_short(root):
    """Remove the shorter-chart try a killed build left behind: its PDF, its HTML and that HTML's temp file."""
    html_dir = os.path.join(root, "reports", "html")
    files = [os.path.join(root, "reports", SHORT + ".pdf"), os.path.join(html_dir, SHORT + ".html")]
    for f in files + glob.glob(os.path.join(glob.escape(html_dir), SHORT + ".*.tmp.html")):
        try:
            if os.path.isfile(f) or os.path.islink(f):
                os.remove(f)
        except OSError as e:
            warn(f"cannot remove the leftover {f}: {e}")


def write_atomic(path, text):
    """Write text through a temp file in the same folder and os.replace: a failed write keeps the old file whole."""
    path = os.path.realpath(path)
    # the extension stays last, so a temp file a killed build leaves matches the same .gitignore patterns
    stem, ext = os.path.splitext(path)
    tmp = f"{stem}.{os.getpid()}.tmp{ext}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def save_rev(path, rev):
    """Set the JSON's top-level "rev", changing only that number when it has one (the master's formatting stays)."""
    text = read_text(path)
    want = json.loads(text)
    want["rev"] = rev
    for m in re.finditer(r'"rev"\s*:\s*(-?\d+|null)', text):
        new = text[:m.start(1)] + str(rev) + text[m.end(1):]
        if json.loads(new) == want:
            break
    else:
        new = json.dumps(want, indent=2, ensure_ascii=False) + "\n"
    write_atomic(path, new)


def check_shape(st):
    """Raise ValueError naming the first field of the wrong type."""
    for k in ("notes", "owner_actions", "plan", "resources", "questions", "suggestions", "lineage", "tracks"):
        if st.get(k) is not None and not isinstance(st[k], list):
            raise ValueError(f'"{k}" must be a list')
    for k in ("schedule", "labels", "outlook", "research"):
        if st.get(k) is not None and not isinstance(st[k], dict):
            raise ValueError(f'"{k}" must be an object')
    for k in ("target", "challenger", "decided", "freeze"):
        if not isinstance((st.get("research") or {}).get(k), (dict, str, type(None))):
            raise ValueError(f'the research\'s "{k}" must be an object or a text')
    rlines = (st.get("research") or {}).get("lines")
    if rlines is not None and not isinstance(rlines, list):
        raise ValueError('the research\'s "lines" must be a list')
    for x in rlines or []:
        if not isinstance(x, (dict, str)):
            raise ValueError('each of the research\'s "lines" must be an object or a text')
        for k in ("next", "last"):
            if isinstance(x, dict) and not isinstance(x.get(k), (dict, str, type(None))):
                raise ValueError(f'a research line\'s "{k}" must be an object or a text')
    if not isinstance(st.get("next_entry"), (dict, str, type(None))):
        raise ValueError('"next_entry" must be an object or a text')
    lines = (st.get("outlook") or {}).get("lines")
    if lines is not None and not isinstance(lines, list):
        raise ValueError('the outlook\'s "lines" must be a list')
    for k in ("plan", "resources", "suggestions", "questions", "lineage", "tracks"):
        for x in st.get(k) or []:
            if not isinstance(x, (dict, str)):
                raise ValueError(f'each item of "{k}" must be an object or a text')
    for x in lines or []:
        if not isinstance(x, (dict, str)):
            raise ValueError('each of the outlook\'s "lines" must be an object or a text')
    if st.get("start") is not None:
        date.fromisoformat(str(st["start"]))
    int(st.get("rev") or 0)


def main(argv=None):
    global TZ
    ap = argparse.ArgumentParser(description="Build a Kaggle project's status page: HTML, then a PDF through the "
                                             "reporting plugin when attached.")
    ap.add_argument("--keep-rev", action="store_true", help="rebuild under the same rev (fresh live figures)")
    ap.add_argument("--no-render", action="store_true", help="write the HTML only")
    ap.add_argument("--offline", action="store_true", help="no Kaggle calls: draw from the saved board snapshots")
    ap.add_argument("--out", help="write a preview HTML here instead: offline (no Kaggle call), no render, the "
                                  "project untouched")
    ap.add_argument("--root", help="project root (default: found around the working directory)")
    ap.add_argument("--status", help="status JSON (default: <root>/reports/status.json)")
    ap.add_argument("--slug", help="competition slug (default: the JSON's, else the only one with saved snapshots)")
    ap.add_argument("--team", help="team name on the leaderboard (default: the JSON's \"team\")")
    ap.add_argument("--tz", help="timezone for every time shown (default: the JSON's, else $TZ or this machine's)")
    ap.add_argument("--gateway", help="Kaggle gateway (default: the kaggle.py beside this file)")
    a = ap.parse_args(argv)

    try:
        root = os.path.abspath(a.root) if a.root else find_root()
        pack = pack_of(root) if root else None
    except PackError as e:
        warn(str(e))
        return 2
    if not root:
        warn("no project here - run from a project root or pass --root")
        return 2
    status_path = os.path.abspath(a.status or os.path.join(root, "reports", "status.json"))
    try:
        st = json.loads(read_text(status_path))
    except (OSError, ValueError) as e:
        warn(f"cannot read the status JSON {status_path}: {e}")
        return 2
    if not isinstance(st, dict):
        warn(f"the status JSON {status_path} is not a JSON object")
        return 2
    # the raised rev is saved only once the page is written
    bump = not a.out and (not a.keep_rev or not st.get("rev"))
    # a preview reads offline too: a gateway call can create or rebuild the project's Kaggle venv
    offline = a.offline or bool(a.out)

    tzname = a.tz or st.get("timezone") or local_zone()
    try:
        TZ = ZoneInfo(tzname)
    except Exception:
        warn(f"unknown timezone {tzname!r}, using UTC")
        tzname, TZ = "UTC", timezone.utc
    now = datetime.now(timezone.utc)
    slug = a.slug or st.get("competition") or find_slug(root)
    team = a.team or st.get("team")
    gateway = os.path.abspath(a.gateway) if a.gateway else os.path.join(HERE, "kaggle.py")
    share = os.path.join(os.path.dirname(gateway), "kaggle_share.py")
    if not os.path.isfile(share):
        share = os.path.join(HERE, "kaggle_share.py")
    mem = os.path.join(root, pack, ".memory") if pack else os.path.join(root, ".memory")

    def rel(p):
        return os.path.relpath(p, root)

    if not slug:
        warn("no competition slug (pass --slug or set the JSON's \"competition\"): the board and submissions show n/a")

    out = os.path.abspath(a.out) if a.out else os.path.join(root, "reports", "html", NAME + ".html")
    out_dir = os.path.dirname(out)
    assets = os.path.join(root, pack, "plugins", "reporting", "assets") if pack else ""
    reporting = bool(assets) and os.path.isfile(os.path.join(assets, "render.sh"))
    if reporting:
        css = f'<link rel="stylesheet" href="{E(os.path.relpath(os.path.join(assets, "style.css"), out_dir))}">\n'
        theme = os.path.join(root, "reports", "theme.css")
        if os.path.isfile(theme):
            css += f'<link rel="stylesheet" href="{E(os.path.relpath(theme, out_dir))}">\n'
    else:
        css = f"<style>{FALLBACK_CSS}</style>\n"

    try:
        check_shape(st)
        if bump:
            st["rev"] = int(st.get("rev") or 0) + 1
        top = max(0, min(int(st.get("top_teams") if st.get("top_teams") is not None else TOP_TEAMS), 12))
        clock = os.path.join(root, st["clock"]) if st.get("clock") else None
        sched = safe("the schedule", load_schedule, st, clock)
        events = safe("the schedule", upcoming, *sched, now) if sched else None
    except Exception as e:
        # a bad hand edit in the status JSON: the last page and the JSON's rev stay as they were
        warn(f"cannot build from {status_path}, nothing written: {type(e).__name__}: {e}")
        return 2
    # the build starts here: clear what a killed one left (a preview touches nothing in the project)
    if not a.out:
        drop_short(root)

    if slug and not offline:
        err = safe("the board", refresh_board, root, slug, gateway, now)
        if err:
            warn(err)
    boards = safe("the board", load_boards, root, slug, default=[])
    online = not offline and slug
    ledger, ledger_bad = safe("the cost ledger", read_ledger, os.path.join(mem, "spend.jsonl"), default=(None, 0))
    today = now.astimezone(TZ).date()
    firsts = [x[0] for x in ledger or []] + ([boards[0]["t"].astimezone(TZ).date()] if boards else [])
    start = date.fromisoformat(str(st["start"])) if st.get("start") else min(
        firsts, default=today - timedelta(days=SPEND_DAYS - 1))
    start = min(start, today)
    agent, agent_why = safe("the AI agent's spend", agent_spend, root, default=(None, "the read failed"))
    ends, lease_read = safe("the lease ends", read_leases, os.path.join(mem, "lease-ends.json"), default=({}, None))
    # an offline build makes no Kaggle call: it takes what the last hourly pass read, when that is young enough
    saved = (safe("the hourly receipt", receipt_reads, root, slug, now) if offline and slug else None) or {}
    ctx = dict(
        board=safe("the board", board_now, boards, team),
        progress=safe("the board", progress, boards, team, top) if boards else None,
        subs=safe("the submissions", submissions, gateway, root, slug) if online else saved.get("subs"),
        gpu=safe("the GPU week", gpu_week, share, gateway, root) if not offline else saved.get("gpu"),
        subs_at=saved["at"] if saved.get("subs") is not None else None,
        gpu_at=saved["at"] if saved.get("gpu") is not None else None,
        offline=offline, slug=slug, team=team, ledger=ledger, ledger_bad=ledger_bad, agent=agent,
        agent_why=agent_why, ai_budget=safe("the AI budget", ai_budget, root, pack), start=start,
        today=today, hosts=safe("the host list", read_hosts, os.path.join(mem, "hosts.json")), ends=ends,
        lease_read=lease_read, ideas=safe("the improvements", read_ideas, os.path.join(mem, "improvements.md")),
        events=events, project=project_name(root, pack) if pack else os.path.basename(root), tzname=tzname,
        tzl=rich(st.get("tz_label") or now.astimezone(TZ).strftime("%Z")), css=css,
        status_rel=rel(status_path), ledger_rel=rel(os.path.join(mem, "spend.jsonl")),
        hosts_rel=rel(os.path.join(mem, "hosts.json")), ideas_rel=rel(os.path.join(mem, "improvements.md")),
        plan_days=plan_days(root, pack), min_hours=min_hours(root, pack),
        fleet=safe("the host health", fleet, root, mem), root=root,
        runs=safe("the run records", read_runs, root, slug, default=[]) if slug else [])
    sp = safe("the spending", spend_view, st, ctx, today)
    ctx["spend"] = dict(zip(("days", "cats", "data", "rows", "every"), sp)) if sp else None
    try:
        page = build(st, now, ctx)
    except Exception as e:
        warn(f"cannot build from {status_path}, nothing written: {type(e).__name__}: {e}")
        return 2
    os.makedirs(out_dir, exist_ok=True)
    write_atomic(out, page)
    if bump:
        try:
            save_rev(status_path, st["rev"])
        except Exception as e:
            warn(f"wrote {out} but could not save rev {st['rev']} in {status_path}: {e}")
            return 2
    print(f"Rev. {st.get('rev') or 0}: {out}")
    if a.out or a.no_render:
        return 0
    if not reporting:
        print("the reporting plugin is not attached: HTML only")
        return 0
    env_file = st.get("render_env")
    # joined to the root: bash's "." looks a bare name up on PATH first
    env_file = os.path.join(root, os.path.expanduser(env_file)) if env_file else None
    ok, msg, gaps = render(root, pack, env_file, tzname)
    print(msg)
    if ok and (gaps or runt_pages(msg)):
        # a block that did not fit left a gap: the same page with shorter charts or tables often fits. The page that
        # stays is written whatever the check still finds: the build ends with one warning line and exits 0
        try:
            print("\n".join(fit_page(root, pack, env_file, tzname, st, now, ctx, page, msg, gaps)))
        except Exception as e:
            print(f"automatic fits: stopped ({type(e).__name__}: {e})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
