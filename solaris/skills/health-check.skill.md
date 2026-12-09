---
name: health-check
triggers: ["health-check", "health", "status", "doctor", "what's the state", "health-check --deep"]
summary: Command-center overview (default) + deeper health checks (--deep). Read-only; suggests fixes.
---

# health-check <!-- omit in toc -->

- [Default (Status Overview)](#default-status-overview)
- [--deep (Health Checks)](#--deep-health-checks)

Read-only. The default run is the **status summary**; `--deep` adds full health checks. Never applies a fix
itself - it prints the exact command to run. The orchestrator runs the overview to orient **before working
on a project** (the first `develop-project` of a session, per `AGENTS.md`); it is also available any time on
demand.

## Default (Status Overview)

1. **Projects** - enumerate with the two-depth scan (`projects/*/` and `projects/*/*/` - projects are
   grouped, e.g. `projects/nv/<slug>/`; a project folder is one holding `<pack>/manifest.json`, or
   `<repo>/<pack>/manifest.json` in embedded mode, where `<pack>/` is the project's ai-pack folder (default
   `aipack/`, `ai/` in projects made before 0.39.0, any name): the child folder whose `manifest.json` is an
   ai-pack manifest; a malformed manifest hides its pack, so the project drops out of the scan and its
   tools report "no ai-pack" - flag a known project that goes missing). For each: read
   `<pack>/manifest.json` and show `name`, `type`, `mode`, `framework_version`, attached plugins,
   workspaces (`project.workspaces` when present), and the personas
   (the primary, `agents.primary` or `engineer`, plus any other `<pack>/<role>.agent.md` role briefs beside it). (An **embedded**-mode project keeps its ai-pack one level deeper, inside the repo - use the repo
   root `projects/<slug>/<repo>/` (the directory holding `<pack>/`) as `--dir` in the checks below; the
   tools resolve `<pack>/manifest.json` and `.version` relative to it.)
2. **Revisions** - `uv run -m solaris.tools.revs status` (framework files changed without a rev bump); per
   project, `uv run -m solaris.tools.revs classify --dir projects/<slug>` flags files needing sync/merge
   (fix: `update-project <slug>`).
3. **Versions** - `uv run -m solaris.tools.version check --dir projects/<slug>` flags any pending
   minor/major migration.
4. **Tasks** - the most recent `tasks/<YYYY>/<MM>/<date>-<slug>/` folders, with the first line of each
   `notes.md`.
5. **MCP** - `uv run -m solaris.tools.mcp_sync --check` at the root (fix: `mcp_sync --sync`).
6. **Framework** - `uv run -m solaris.tools.version current`; and `uv run -m solaris.tools.config get
   autocode.id_prefix`: exit 3 means the one-time setup was never done (ask the owner for the agent-ID prefix -
   `solaris/solaris.agent.md`, One-time setup).
7. **Interaction log** - spot-check `uv run -m solaris.tools.interactions show --last 20` (every machine's file,
   merged): recent meaningful turns should carry agent-authored `{ts, project, prompt, request, outcome}`
   entries, not just the hook's `{ts, cwd, ide, prompt}` backstop lines. If full entries are missing for
   substantive turns, flag it and log them with `interactions add` (never run `log_interaction` as a CLI).
   `interactions who` shows which machines logged lately. Likewise nudge if `.memory/instructions.md` looks
   stale given recent lessons.

Print a compact table; end with any recommended actions.

## --deep (Health Checks)

Everything above, plus:

- **venv** - `.venv/` exists (else `uv sync`).
- **Docs** - `uv run -m solaris.tools.toc --check --all` (every Markdown file has a current TOC).
- **Per project** - `revs classify --dir projects/<slug>` (sync/merge drift); `mcp_sync --check --dir
  projects/<slug>`; `version check-plugins --dir projects/<slug>` (recorded vs source plugin semver);
  `uv run -m solaris.tools.plugins check --dir projects/<slug>` (every attached plugin's required dependencies
  attached; optional ones listed as suggestions);
  `version project --dir projects/<slug>` (root `.version` present + valid semver; missing = a pre-0.29
  pack - flag it, the 0.29.0 migration seeds it);
  `uv run -m solaris.tools.agents --check --dir projects/<slug>` (the primary persona file exists; every
  other `<pack>/*.agent.md` brief is valid; the shared `<pack>/instructions.md` is present and non-empty; no
  pre-0.37 leftovers such as `<pack>/agents/` or `<pack>/<name>.instructions.md`);
  confirm `AGENTS.md` exists and, for each attached plugin, `<pack>/plugins/<plugin>/` is present (legacy
  pre-0.28 packs: `<pack>/<plugin>/` until migrated) - or, for a
  **linked** plugin (`"mode": "link"`), `<pack>/plugins/<name>.link.md` exists and its path resolves to
  `plugins/<name>/`. (A project root carries only `AGENTS.md`, `.version`, and the runtime `.mcp.json`/`.cursor/mcp.json`.)
- **Plugins** - each attached plugin has a source under `plugins/<name>/` (else it cannot be updated;
  for a linked plugin a missing source is a hard break - it has no materialized copy to fall back on).
- **gitignore sanity** - `.mcp.json`, `.cursor/mcp.json`, `projects/`, `tasks/`, `.memory/*`,
  `plugins/*` (the last two except `.empty`) are ignored; confirm no `credentials.md` is tracked.
- **Syncthing** - if `.stfolder` exists: `.stglobalignore` is present (tracked and synced; fix: pull
  / restore from git); `.stignore` (gitignored) has `#include .stglobalignore` as its last rule, with
  any device-only rules above it (Syncthing applies the first matching rule, so a rule below the
  include loses to the shared list and a `!` exception there never takes effect). Fix: if `.stignore`
  is missing, write `// Device-only rules for this machine go above the include.` and then
  `#include .stglobalignore`; otherwise put the include (adding it if absent) on the last line,
  keeping every existing line above it. List conflict copies anywhere in the tree:
  `find . \( -name .git -o -name .venv -o -name node_modules -o -name __data -o -name __out -o -name .stversions \) -prune -o -name '*.sync-conflict-*' -print`.
  In the memory folders (`.memory/`, each project's `<pack>/.memory/`, embedded packs included, and their
  `interactions/` folders) the sweep merges every `.jsonl` copy at each session start and prompt, and
  keeps one it cannot merge safely for the next try; every other copy needs a review (diff it against its
  file, merge what is missing, then delete it). `.git` on this machine is expected only if this is the
  machine that holds the repo's clone (git runs only there; see the safety rule). `.memory/` must not
  appear in `.stglobalignore`. Folder settings: watcher delay (`fsWatcherDelayS`) 2, full rescan
  (`rescanIntervalS`) 600, `maxConflicts` -1, versioning on (solaris.agent.md, Boundaries); read them from
  Syncthing's `config.xml` (macOS `~/Library/Application Support/Syncthing/`, Linux
  `~/.local/state/syncthing/` or `~/.config/syncthing/`) by extracting those fields only - the file holds the
  API key, so never print it whole.

Report findings grouped as OK / warnings / suggested fixes. Apply nothing without the user asking.
