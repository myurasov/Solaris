---
name: browserctl
triggers: ["launch a browser", "open the browser", "browser profile", "new browser profile", "ephemeral browser", "browserctl", "drive the web", "browser automation", "take a page snapshot", "screenshot the page", "bot check", "cloudflare challenge", "verify you are human", "headless is blocked"]
summary: Drive Chromium through the browserctl CLI (this plugin's browserctl.py) - per-project persistent profiles on stable CDP ports, made on first use from the machine's base profile (the owner's Chrome sign-in), ephemeral on demand; replaces the Playwright MCP.
---
_Rev. 16_

# Skill: browserctl - Browser Lifecycle and Driving Pages <!-- omit in toc -->

- [Why This Exists](#why-this-exists)
- [Profiles: Per-Project, From the Base Profile, Ephemeral on Demand](#profiles-per-project-from-the-base-profile-ephemeral-on-demand)
- [Command Reference](#command-reference)
- [Typical Flows](#typical-flows)
- [Scripting Anything Else: attach()](#scripting-anything-else-attach)
- [Bot Checks, Headless Mode and Long Crawls](#bot-checks-headless-mode-and-long-crawls)
- [Hard Rules and Known Constraints](#hard-rules-and-known-constraints)

## Why This Exists

`browserctl.py` (in this plugin's overlay - `<pack>/plugins/browserctl/` in the project, `<pack>`
being the project's ai-pack folder: default `aipack/`, `ai/` in older projects, any name; or the
plugin's `shared/` when linked) **replaces the Playwright MCP** as the project's browser layer. Playwright
remains the engine: browserctl launches the Playwright-managed Chromium directly, one persistent
profile per purpose, each on a stable CDP port. Any client attaches over CDP, so several flows
(and several agent sessions) can hold browsers open concurrently with zero profile-lock
conflicts - and every command is an ordinary CLI call, far cheaper in context than MCP tool
round-trips.

Run it with [uv](https://docs.astral.sh/uv/) (dependencies are inline PEP 723 metadata - no
project dep changes needed). Resolve the script path by install mode - the file lives exactly
where this skill was loaded from:

```bash
# copy install (the usual case) - from the project root:
uv run <pack>/plugins/browserctl/browserctl.py <cmd> ...
# link install (plugin development) - from the Solaris root:
uv run plugins/browserctl/shared/browserctl.py <cmd> ...
```

(It is NOT at `plugins/browserctl/browserctl.py` - the script sits under `shared/`. From any
other cwd, use the absolute path.)

One-time on a machine: `uv run --with playwright playwright install chromium` (browserctl tells
you when it is missing).

## Profiles: Per-Project, From the Base Profile, Ephemeral on Demand

A profile is a named persistent Chromium user-data dir under
`~/.solaris/browserctl/profiles/<project>/<name>/` with a registry entry in
`~/.solaris/browserctl/state.json` (port, color, ephemeral flag, pid when running; also the
machine's base profile). Everything under `~/.solaris/browserctl/` is machine-local and, but for
the base profile, disposable - never inside the repo (repos are often cloud-synced). Override with
`$BROWSERCTL_HOME` to point at a different root (e.g. for sandboxed harnesses or to keep old
profiles from a prior `~/.browserctl/` home); a new root has no base profile set.

- **Every profile belongs to a project.** The project id is auto-derived (the project's
  `<pack>/manifest.json`, found walking up from the CWD or, for a copied script, from where the
  script sits; else the git-root/CWD name) or forced with `--project` / `$BROWSERCTL_PROJECT`.
  Two projects never share a profile or a port.
- **New profiles start from the base profile** (the owner's rule of 2026-12-23; see the rule's
  Profile Discipline). Each machine may name one base profile, where the owner is signed in to
  Chrome: `base --set <project>/<profile>` records it, `base` shows it. A profile that does not
  exist yet (or is the empty folder `init` leaves) is made on `launch` as a copy of it -
  `Local State` and `Default/` without caches and history - so the owner's Chrome sign-in and
  saved logins come along; `--ephemeral` and `--fresh` profiles too. A copy takes as much disk as
  the base's extensions and site data (often hundreds of MB).
  - The base must be closed. When it is open, the newest closed profile of this project with
    the Chrome sign-in is copied instead; when there is none, `launch` refuses (exit 2) and
    says why.
  - `launch --clean` starts an empty profile instead: only for a test that needs an empty
    browser. On a machine with no base set, a new profile starts empty and `launch` says so.
  - The project's standing profile is `default`; register it at project init with `init`
    (idempotent, no launch) or just launch it.
- **A profile that exists is used as it is** while its site session works.
  `from-base --profile P` makes a profile from the base by hand: `--check` says what would
  happen; `--replace` renews a profile without the Chrome sign-in and keeps the old one in
  `~/.solaris/browserctl/replaced/<project>/`. Exit codes: 0 ready, 2 cannot (the reason is
  printed), 3 the profile exists without the Chrome sign-in (use it while its site session
  works, else `--replace`).
- **Ephemeral on demand:** `launch --ephemeral` marks the profile disposable - `stop` deletes it
  immediately, `prune` sweeps any left stopped. `launch --fresh` spins up an ephemeral sibling
  (`<name>-2`, ...) when the requested profile is already busy. `persist` /
  `persist --forget` flips the flag later. The `default` profile is never auto-deleted
  (explicit `remove` only).
- **Site logins persist per profile**; the session survives relaunches. Which sites an agent may
  sign in to, and how (Chrome autofill, forwarded 2FA codes), is in the rule's Signing In. `clone
  --from <src> --to <dst>` slim-copies just the site sessions (cookies and site storage, no Chrome
  sign-in) when a second profile should share them (source must be closed).
- **Each profile gets a distinct theme color** (auto-assigned, or `--color '#RRGGBB'`) so headed
  windows are tellable apart.

## Command Reference

All commands take `--project P` (omitted = auto-derived). Lifecycle:

| Command | Use |
|---|---|
| `init [--profile default]` | Register the project's standing profile (registry + empty dir, no launch; the first `launch` makes it from the base). Run at project init. |
| `launch --profile P [--headless\|--headed] [--minimized] [--url U] [--color C] [--ephemeral] [--fresh] [--clean]` | Start (idempotent - reports if already running). A missing profile is made from the base profile first (exit 2 with the reason when it cannot be); `--clean`: empty instead, only for a test that needs it. Unattended runs: `--headless`; interactive: `--headed --minimized` then `show` on demand. |
| `base [--set PROJECT/PROFILE\|--unset]` | This machine's base profile, where the owner is signed in to Chrome: show it (folder, open, Chrome account present), record it (its folder must exist) or clear it. Machine-wide: no `--project`. |
| `from-base --profile P [--replace] [--check] [--color C]` | Make a profile as a copy of the base profile (source closed). `--check`: say what would happen; `--replace`: renew a profile without the Chrome sign-in, the old one kept aside. Exit 0 ready, 2 cannot, 3 exists without the sign-in. |
| `stop --profile P` | Graceful close (CDP `Browser.close`, SIGTERM fallback). Deletes the profile if ephemeral. |
| `status [--json] [--all]` | This project's profiles, ports, liveness (`--all`: every project). |
| `show / hide --profile P` | Restore / minimize the window (CDP). `show` puts it on top: take the desktop lock first (the rule, The Shared Desktop). |
| `persist --profile P [--forget]` | Mark long-lived / revert to ephemeral. |
| `prune [--all]` | Delete stopped ephemeral profiles (dir + registry + log). |
| `remove --profile P` | Delete any profile explicitly, `default` included (must be stopped). |
| `clone --from <name\|project/name\|dir> --to <name> [--color C]` | Slim copy of the site sessions, no Chrome sign-in (source closed). |
| `theme --profile P --color '#RRGGBB'` | Recolor (browser must be closed). |
| `cdp-url --profile P` | Print `http://localhost:<port>` for attaching. |
| `icon [--png F\|--icns F] [--color C] [--name N]` | Build the branded app bundle (`Solaris Browser`) so launches appear in the Dock with a distinct name and tinted Chrome icon. Auto-built on first `launch` (macOS only); re-run to refresh after a Playwright update. |

Drive commands (attach over CDP, leave the browser open; `--tab` defaults to the last tab):

| Command | Use |
|---|---|
| `tabs --profile P` | List open tabs (index, title, url). |
| `navigate --profile P --url U [--tab N\|--new-tab]` | Go to a URL (waits for `domcontentloaded`, best-effort `networkidle`). |
| `snapshot --profile P --out F [--tab N]` | Aria snapshot YAML - same content the MCP's `browser_snapshot` produced. |
| `screenshot --profile P --out F [--tab N] [--full-page]` | PNG for visual verification. |
| `eval --profile P --js EXPR [--tab N]` | `page.evaluate`; prints JSON. |

Bare `--out` filenames land in `~/.solaris/browserctl/out/<project>/` (never the CWD); absolute
paths are honored.

## Typical Flows

- **Unattended check / scrape:** `launch --profile default --headless --url <target>` ->
  `snapshot` / `eval` -> leave running for the session or `stop`.
- **One-off job that must not touch standing state:** `launch --profile job-x --ephemeral
  --headless --url <target>` -> work -> `stop` (auto-deletes).
- **User-visible work:** `launch --profile <purpose> --headed --url <target>` (own window, own
  color); `--minimized` + `show` for the quiet-until-needed pattern. A window that comes on top
  (a headed launch without `--minimized`, `show`) needs the desktop lock, as does any real mouse
  or key input: the rule, The Shared Desktop.
- **Login needed:** `launch --profile <purpose> --headed --url <login page>`. For a pair listed in
  `<pack>/.memory/logins.md`, let Chrome fill the saved login (the rule's Signing In); otherwise
  ask the owner to sign in once. The session persists in the profile.
- **Parallel flows on one purpose:** `launch --fresh` gives the second flow an ephemeral sibling
  instead of a lock conflict.

## Scripting Anything Else: attach()

For interactions the CLI does not wrap (hover, click, form filling, downloads, waiting on
selectors), write a short Python script against the same live browser - full Playwright API:

```python
import importlib.util
spec = importlib.util.spec_from_file_location("browserctl", "<pack>/plugins/browserctl/browserctl.py")  # or the absolute path; same resolution as the CLI above
bctl = importlib.util.module_from_spec(spec); spec.loader.exec_module(bctl)

with bctl.attach("default") as (pw, browser):
    page = browser.contexts[0].pages[-1]
    page.click("text=Sign in")
    # downloads: with page.expect_download() as dl: ...; dl.value.save_as(...)
```

Run such scripts with `uv run --with playwright python <script>` from a scratch location - never
leave them in the repo root. `attach()` disconnects on exit; the browser keeps running.

For SPA-heavy sites (Slack, SharePoint, ...) always `page.goto(url,
wait_until="domcontentloaded")` - such apps often never fire `load` and the default wait times
out.

## Bot Checks, Headless Mode and Long Crawls

Measured 2026-09-30 on 21 sites (retail, price comparison, fragrance databases) from one home
connection: headless as launched got the real page on 5 of 21, headless with a desktop Chrome
identity on 18, headed on 20.

- **Headless announces itself.** Its user agent says `HeadlessChrome/<ver>`, so Cloudflare-style
  bot checks ("Verify you are human", Turnstile) never clear, and some sites serve an empty
  shell. For such sites use `--headed` (a minimized window is fine; a server needs a virtual
  display such as Xvfb). Headless sessions can also report `navigator.webdriver` as true
  (browserctl does not hide it): check it in the page (`page.evaluate("navigator.webdriver")`)
  before relying on the desktop-identity recipe below.
- **Headless with a desktop identity**, when there is no display: set the user agent AND the
  matching client hints on each new tab, before navigating - the string alone is not enough:

  ```python
  with bctl.attach("default") as (pw, browser):
      ctx = browser.contexts[0]
      major = browser.version.split(".")[0]          # keep equal to the real Chromium major
      ua = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
            f"(KHTML, like Gecko) Chrome/{major}.0.0.0 Safari/537.36")
      page = ctx.new_page()
      ctx.new_cdp_session(page).send("Emulation.setUserAgentOverride", {
          "userAgent": ua, "acceptLanguage": "en-US,en", "platform": "MacIntel",
          "userAgentMetadata": {
              "brands": [{"brand": "Chromium", "version": major},
                         {"brand": "Google Chrome", "version": major},
                         {"brand": "Not.A/Brand", "version": "99"}],
              "fullVersion": f"{major}.0.0.0", "platform": "macOS", "platformVersion": "15.0.0",
              "architecture": "arm", "model": "", "mobile": False}})
      page.goto(url, wait_until="domcontentloaded")
  ```

  A version that differs from the real browser's is itself a bot signal. Sites can change their
  rules at any time: re-check before relying on headless.
- **Plain HTTP clients** (`curl`, `requests`, web-fetch tools) never pass a managed bot check,
  whatever user agent they send; sites often block AI crawler user agents outright. Read the
  site's `robots.txt` and try one page before planning a crawl; whether to go ahead against a
  site's rules is the owner's call - record it.
- **Long crawls: one fresh tab per page** (`ctx.new_page()` ... `page.close()`). One tab reused
  for many pages went blank ("Execution context was destroyed") and once followed a redirect
  to an ad page.
- **Lazy content**: scroll the page itself in steps (`window.scrollBy(0, 700)`) until the
  labels you need exist, with a step cap. Mouse-wheel scrolling can land in a carousel instead,
  and "scroll to the bottom" never ends on an endless feed and freezes the tab.
- **Pace requests** (a few seconds apart, one page per lookup); site firewalls answer bursts
  with HTTP 429. Sign-up overlays usually close with Escape, and the DOM stays readable
  behind them.
- A headless `screenshot` can hang after the file is written: give it a timeout.

## Hard Rules and Known Constraints

1. **browserctl is the only launch path for its profiles.** It launches with
   `--use-mock-keychain`; launching the same profile any other way (bare binary, ad-hoc
   `launch_persistent_context`) makes Chromium **silently purge every cookie**.
2. **No live headless<->headed flip.** `stop`, then `launch` in the other mode - the profile
   persists and relaunch takes seconds.
3. **Clone, from-base and theme only against a closed browser.** `clone` refuses a running source,
   and `from-base` copies only a closed one; `Singleton*` lock files are never copied (browserctl
   strips them, and clears stale ones on launch).
4. **Keep repos clean.** Snapshots/screenshots default to `~/.solaris/browserctl/out/<project>/`;
   move anything worth keeping into the project explicitly - never auto-commit captures.
5. Run `prune` at natural hygiene points (end of a sweep, project health checks) so ephemeral
   profiles do not accumulate.
6. `~/.solaris/browserctl/` is reconstructible (re-create + re-auth); nothing under it is a
   source of truth. The base profile is the one costly part: without it the owner signs in to
   Chrome again. A wedged registry entry (port shown busy, nothing running) can be fixed by
   deleting the entry from `state.json`.
7. **Tab hygiene:** `launch` always starts with exactly one tab (extra tabs auto-opened by session
   restore or crash restore are closed after boot). `stop` closes every tab before shutting the
   browser so nothing lingers for a future restore.
8. **Sandbox fallback.** Per the sandbox ladder, in an interactive session per-command
   escalation outranks these relocations - ask first; use them when running unattended,
   when the harness has no escalation, or when it is declined. In harnesses that deny
   home-dir writes, two known failure modes and their one-retry fixes (disclose when used):
   - `PermissionError` on `~/.solaris/browserctl/.state.lock` → rerun with
     `BROWSERCTL_HOME=<writable scratch>/__browserctl/`.
   - `uv` dies on `~/.cache/uv` permission errors before browserctl even starts → rerun with
     `UV_CACHE_DIR=<writable scratch>/uv-cache`.
   Both variables compose: `UV_CACHE_DIR=... BROWSERCTL_HOME=... uv run <path>/browserctl.py ...`.
   - No shell network AND a pre-warmed cache available → also set `UV_OFFLINE=1`: uv's
     resolver otherwise contacts the package index even on a full cache hit, and the DNS
     failure looks like a missing package.
   A sandbox may still block the Chromium process itself. **Known hard denial: Codex-class
   Seatbelt sandboxes kill Chromium on launch** (SIGABRT / exit `-6`, plus a macOS "quit
   unexpectedly" dialog) - do not spend an attempt there: under Codex, go straight to
   escalation for the `launch` (drive/stop commands then run in the same escalated call, since
   escalated processes do not persist between shell calls there). Cursor-class sandboxes do
   run Chromium fine once the state root is relocated. Two remaining tiers, in order:
   **request per-command escalation** where the harness supports it (Codex `approval_policy = "on-request"`: ask with a one-line
   justification; the user approves each command and it runs outside the sandbox - validated
   for the full launch/tabs/stop chain), or **split launch from drive**: have an unsandboxed
   session launch the profile, then drive it from the sandboxed one over the CDP port
   (`tabs`/`navigate`/`snapshot`/`eval` only need localhost).
9. **Icon style note (macOS 26+):** the dark and tinted icon styles re-plate full-bleed icons
   with their own squircle background, so the tinted Chrome artwork renders fully in the
   default icon style. The generated glyph fallback uses a transparent background, which works
   across all styles.
10. **Ubuntu with AppArmor (arm64): match Chromium's real path.** Ubuntu restricts unprivileged
    user namespaces through AppArmor (`kernel.apparmor_restrict_unprivileged_userns = 1`, the
    default since 23.10), so Chromium's sandbox needs a profile that allows them for its binary.
    Current Playwright installs the arm64 build under `chrome-linux-arm64/`; a local profile
    written for `chrome-linux/` no longer matches, and `launch` fails with "No usable sandbox"
    (exit -5). One glob covers every build and architecture; the profile has the shape of
    Ubuntu's own `/etc/apparmor.d/chrome` (installing it needs sudo: a system change, so ask the
    owner first; on a shared host, its owner):

    ```
    # /etc/apparmor.d/playwright-chromium
    abi <abi/4.0>,
    include <tunables/global>

    profile playwright-chromium /home/*/.cache/ms-playwright/chromium-*/chrome-linux*/chrome flags=(unconfined) {
      userns,
    }
    ```

    Load it with `sudo apparmor_parser -r /etc/apparmor.d/playwright-chromium` (adjust the path
    if `PLAYWRIGHT_BROWSERS_PATH` moves the browsers). browserctl runs on the newest `playwright`
    (its script sets only a minimum version), so a Playwright release brings a new
    `chromium-<build>/` folder, downloaded (about 115 MB) before the first launch: keep the build
    number out of the profile's path.
