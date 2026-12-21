---
name: kaggle-kind-llm-agents
triggers: ["agent competition", "llm competition", "llm-judged competition", "llm judge", "sampled scorer"]
summary: Kind notes for Kaggle competitions whose scorer runs a model or an agent - score bands, agent families, repeats, new evaluation hosts and GPU types, zero-weight adapter controls, local judges, per-run time limits, a one-pending-entry limit, structural fixes, model text kept out of the master. Read once the facts sheet records this kind.
---
_Rev. 5_

# Skill: kaggle-kind-llm-agents - Agent and LLM Scorers <!-- omit in toc -->

- [When This Applies](#when-this-applies)
- [Validation](#validation)
- [Submissions](#submissions)
- [Reply Time](#reply-time)
- [Pitfalls](#pitfalls)

## When This Applies

The scorer runs a model or an agent (agents solving tasks under a harness, or a language model judging or generating
answers), so scores are sampled and depend on the scorer's environment. Read this once the facts sheet records the
kind (a contest can mix kinds: read each that fits), on top of the playbook. *General practice* marks widely known
practice for the kind, without evidence of our own yet.

## Validation

- **When scoring runs a sampled model or agent, identical submissions differ too:** one byte-identical public
  package, resubmitted by several teams, scored anywhere in a band that spanned the board's whole top group (about 5%
  of the public split). Measure that band from identical resubmissions (public copies of one package, found by parent
  and by attached dataset, pulled and diffed byte for byte, give it free), treat gaps inside it as ties, and rank
  candidates by many local runs, not by one board score. Where many teams resubmit one public package, their ranks
  track how many draws each took as much as any difference in quality.
- **Local solve rates can rank whole agent families backwards:** two local sets can agree that one family solves
  clearly more while the board ranks it lower. When families differ in per-task limits (time, turns, tool calls),
  measure how often their local solves end near those limits before trusting the order: hidden tasks that run longer
  get cut off, so a limit that costs nothing locally can cost many tasks on the board. Read the family difference on
  the board with one slot before building further on either family.
- **Pick among many variants with repeats.** The best of several runs of one family on the same tasks sits about one
  standard deviation above that family's mean; require a repeat run and a non-negative holdout read before claiming
  one variant beats another, and compare task by task (identical totals can hide many differing tasks). Judge a
  variant that should send the same requests by its behaviour (the requests and replies), not by solve counts.
- **Trust or dismiss a new evaluation host only after several paired runs** of the same packages on it and on an
  established host: two new hosts trailed by 5-10 of about a hundred items on their first two runs, then matched over
  the next four pairs, with every input (model files, server command line, environment, GPU health) identical. Before
  blaming a host, compare what it does on identical work: the verdicts on the same outputs, the results of the same
  calls.
- **Check a new GPU type's numerics on realistic inputs** before evaluating a model on a type the scorer does not
  use: compare its outputs with a reference GPU's on realistic prompts (the model's chat format with its
  beginning-of-sequence token, typical lengths); it passes when drift stays within the reference's own spread
  (loaded against idle) and greedy replies match. Raw text without that token is no fidelity test (it amplifies
  any change in reduction order: even two GPUs of one type disagree on it). Cold starts (empty inference and
  compile caches) reproduce each other exactly; a warm restart can differ as much as another GPU type. Such drift
  is far below sampling noise at a nonzero temperature: it matters for exact reproduction (start cold, like a fresh
  scoring session), not for comparisons on one host.
- **Read an adapter against a zero-weight adapter on the same serving path,** not against the bare base model:
  serving through an adapter changes speed and memory before any learned weight acts (the adapter path alone cost
  8.8% speed on one GPU type against 3.2% on the scorer's, and a timing gate run on the first type charged that
  gap to every adapter). Time the gap on the scorer's GPU type, and judge the trained adapter only by what it
  adds over the zero-weight one.
- *General practice:* **a handful of public samples of many hidden tasks calls for a wide local set, part of it
  closed.** When the hidden tasks are of other kinds than the public samples, build a local set of many tasks of
  the hidden kind from other sources (licence checked, evaluation only, never shipped), scored by your own
  readers. Trust it once it tracks the board: one agent's local mean against its board score, less the share the
  public samples give. Keep a second part that no search, worker or agent session may run or read: a job outside
  their folders runs it and reports only whether a candidate passed. A search that tunes on the open part alone
  fits it.
- *General practice:* **read a change by kind of task, not only by the mean.** Group the tasks by properties
  measured from the runs, never by a task's name: whether the scene changes with no input, what kind of input the
  task takes, how often an action had a visible effect. Keep one table per candidate and group. A change that
  helps one group and hurts another reads as nothing in the mean, and a gain on one or two tasks is the usual
  look of noise: count how many tasks moved.
- *General practice:* **keep a table of failure kinds, counted from the traces by a script** (an action that had
  no effect and was sent again, a step cut off by a limit, and the like), and let each change name the kind it
  aims at. The table says where the next change belongs; a list of ideas alone does not.
- *General practice:* where a model judges, build a local judge from the hosts' published rubric, prompt and judge
  model, and fit it to public notebooks' board scores. Judges tend to favour longer answers and their own style:
  know whether a gain is quality or bias.

## Submissions

- For agent competitions judged under a per-run time limit, microbenchmarks misjudged the scorer's speed: measure the
  local-to-scorer time factor from real traces under realistic load, time the finalist on a twin of the scoring
  machine, and plan for the worst case (every task at its cap). An overrun can score nothing.
- **A per-task time limit may not stop a blocking tool call:** an asyncio timeout fired only after a synchronous tool
  call on the event loop returned, so one code search on a large repository ran about 55 minutes past a 1- or 2-minute
  limit. Before trusting a limit as a timing bound, check how each tool runs (event loop, thread or process) and
  whether it can be cancelled; time long tool calls at full length; avoid blocking tools when an overrun scores nothing.
- **Under a one-pending-entry limit with long scorer queues, plan the day's entry early:** when scoring takes many
  hours and Kaggle refuses a new entry while one is pending, an entry left for late in the day can find the slot
  blocked until the reset (two of ten slots were lost so). Have the day's entry built and checked a day ahead,
  submit it early in the Kaggle day, and retry each refusal until the reset, at the times the playbook core
  gives (Daily Submission Discipline).

## Reply Time

- *General practice:* **where the scorer gives each decision a fixed time, make reply time a line of work of its
  own,** apart from the score. Record real inputs once, replay them through the decision path on the scorer's GPU
  type, and measure the slow end (the 99th percentile, or the share of replies over a safety line below the
  limit), with the median beside it. A change that leaves the output on every recorded input identical is kept
  when it is faster, with no scored run. A change that alters an output is a change of behaviour and goes through
  the score test.
- *General practice:* **such a measurement takes minutes and has little noise, so it suits an unattended search:**
  one job, one change per run, in fresh sessions that read the line's record and add to it, with a spend cap per
  run (the `kaggle-dispatcher` skill sets a project's jobs). Confirm the final gain on inputs the search never
  replayed, and with real scored runs for timeouts.

## Pitfalls

- Prompt rules against a mid-size model's loops, call budgets or tool-call formatting slips were ignored: fixes that
  worked were structural (fewer or bounded tools, output caps, hard budgets in the harness's own config).
- **Model inputs and outputs stay in workers and counting scripts:** agent prompts, trajectories, smoke-run traces
  and model replies are read by a worker or a script that returns counts, hashes, diff stats and neutral summaries;
  the master reads only those (the kaggle rule). A master that printed part of an agent's system prompt into its own
  context, while looking for a build script, was stopped by the harness's safety classifier for 5 hours, which only
  the owner could clear; its work queues drained meanwhile. Build prompt variants in a worker too.
