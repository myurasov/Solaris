# browserctl - Solaris Plugin <!-- omit in toc -->

- [What It Is](#what-it-is)
- [Profile Model](#profile-model)
- [Layout](#layout)
- [Extension Plugins](#extension-plugins)
- [Install](#install)
- [Design Notes](#design-notes)

## What It Is

CLI-based browser automation for AI agents, replacing the Playwright MCP server. Playwright
stays the engine; `shared/browserctl.py` launches the Playwright-managed Chromium directly with
`--remote-debugging-port`, one persistent profile per purpose, each on a stable CDP port. The
CLI wraps the common MCP tools (`tabs`, `navigate`, `snapshot`, `screenshot`, `eval`) as cheap
one-shot commands, and `attach()` exposes the full Playwright Python API against the same live
browser for everything else.

Why CLI over MCP: one-shot commands cost a fraction of the context of MCP tool schemas and
round-trips, multiple agent sessions can drive the same browser concurrently over CDP, and the
browser outlives any single agent turn.

## Profile Model

- **Per-project namespaces.** Every profile belongs to a project id, auto-derived from the
  project's `<pack>/manifest.json` (`<pack>` is the project's ai-pack folder: default `aipack/`,
  `ai/` in older projects, any name), else the git-root/CWD name; `--project` /
  `$BROWSERCTL_PROJECT` override. Projects never share a profile or a port.
- **Made from the base profile** (the owner's rule, 2026-12-23). Each machine may name one base
  profile, where the owner is signed in to Chrome (`browserctl.py base --set
  <project>/<profile>`; `base` shows it). A missing profile, or the empty folder `init` leaves, is
  made on first `launch` as a copy of it (`Local State` and `Default/` without caches and
  history, while it is closed), so the owner's Chrome sign-in comes along. `from-base` does the
  same by hand, and `from-base --replace` renews a profile without the sign-in, keeping the old
  one aside. `launch --clean`, or a machine with no base set, gives an empty profile. Which sites
  an agent may sign in to is listed per project in `<pack>/.memory/logins.md` (see the rule).
- **Ephemeral on demand.** `launch --ephemeral` profiles are deleted on `stop` and swept by
  `prune`; `launch --fresh` spins an ephemeral sibling when the requested profile is busy.
  `persist` marks a profile long-lived.
- **State root:** `~/.solaris/browserctl/` (`$BROWSERCTL_HOME` to override) -
  `profiles/<project>/<name>/`, `state.json` registry (with the machine's base profile), `logs/`,
  `out/<project>/`, `replaced/<project>/`. Machine-local, never in a repo. Private per-framework
  so `app_bundle` pointers from other frameworks cannot hijack launches.

## Layout

| File | Role |
|---|---|
| `shared/browserctl.py` | The tool (PEP 723 inline deps; run via `uv run`). |
| `shared/browserctl.skill.md` | Trigger-invoked procedure + command reference. |
| `shared/browserctl.rule.md` | Always-on conventions (only launch path, base profile, signing in and its limits, hygiene). |
| `tests/test_from_base.py` | Tests of `base`, `from-base` and the copy on `launch` (pytest, no browser): `uv run -m pytest plugins/browserctl/tests -q` from the Solaris root. |
| `manifest.json` | Plugin manifest (`setup` drives install-time steps). |

No `mcps.json` - shipping zero MCP servers is the point.

## Extension Plugins

Site-specific browser knowledge ships in separate plugins as
**browser-control extension skills** - the standard format (owner directive, 2026-08-30):
`shared/browserctl.<site>.skill.md` (one skill or a set per website; frontmatter `name`
matches the file stem), living either in a dedicated `browserctl-<site>` plugin or in a
domain plugin that bundles them with related non-browser skills. Extension skills ship no
tooling - the base browserctl plugin is a prerequisite in the same project; generic
browserctl technique stays here, only site material lives in the extension. Reference
instance: `plugins/apple-asc` (bundles `browserctl.asc.skill.md` with ASC API and
upload skills).

## Install

Under a Solaris checkout: "add plugin browserctl to `<project>`" (copy mode) or "link plugin
browserctl to `<project>`" (development). Setup ensures Playwright's Chromium is installed and
registers the project's `default` profile (its first launch makes it from the base profile).
Standalone ai-packs carry the overlay copy and need only `uv`. On each machine where the owner
is signed in to Chrome in a browserctl profile, name it once: `browserctl.py base --set
<project>/<profile>`.

## Design Notes

Chromium is the only supported engine. Derived from a production agent framework's browser
layer that fully replaced its Playwright MCP with this pattern, adapted for Solaris:
per-project namespaces whose new profiles copy the machine's base profile (the owner's Chrome
sign-in; until 0.3.0 they started clean), a lock for real input and raised windows on a machine's
one shared screen (the rule, The Shared Desktop; 0.3.1), private per-framework state root, branded app bundle
(`icon` command, auto-built on first launch), tab hygiene on launch and stop, and JSON state
(stdlib + playwright + pillow only). Public context: agent tooling is broadly moving browser
automation from MCP servers to CLI + skills for token efficiency (e.g. microsoft/playwright-cli).
