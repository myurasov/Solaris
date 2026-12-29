_Rev. 8_

# Rule: browserctl conventions <!-- omit in toc -->

- [The Browser Layer](#the-browser-layer)
- [Profile Discipline](#profile-discipline)
  - [Starting a Window](#starting-a-window)
  - [Signing In](#signing-in)
  - [Limits of a Window With the Owner's Sign-In](#limits-of-a-window-with-the-owners-sign-in)
- [The Shared Desktop](#the-shared-desktop)
- [Outputs and Hygiene](#outputs-and-hygiene)

Always-on while this plugin is attached. House rules for browser automation - the procedure and
full command reference live in [`browserctl.skill.md`](browserctl.skill.md).

## The Browser Layer

- **All browser automation in this project runs through browserctl** (`browserctl.py` in this
  plugin's overlay), not through a Playwright MCP server, ad-hoc `playwright` launches, or bare
  Chromium. If a Playwright MCP is configured in this project, prefer browserctl and flag the
  MCP entry as removable.
- Never launch Chromium on a browserctl profile by any other means: browserctl launches with
  `--use-mock-keychain`, and a foreign launch silently purges every cookie in the profile.
- One-liner health check: `uv run <overlay>/browserctl.py status`.

## Profile Discipline

The owner's rule, typed 2026-12-23 about 18:05 PST and confirmed for all Solaris agents at 18:43
PST: *"from now on start any browserclt window based on base profile where i am logged into
chrome. for sites on which i explicitly allow use chrome autofill to enter passwroids and
email/sms codes forwarded for 2fa."*

### Starting a Window

- This project's browser state is namespaced under its own project id (auto-derived from the
  ai-pack manifest) - never reuse another project's profiles or pass a foreign `--project`.
- **The base profile** is the one profile on a machine where the owner is signed in to Chrome.
  It is named once per machine with `browserctl.py base --set <project>/<profile>` (the record
  stays on that machine), and `base` shows it. It belongs to its own project: other projects only
  copy it, and never launch, change or remove it.
- **Every new window starts from it.** `launch` of a profile that does not exist yet (or is the
  empty folder `init` leaves), `--ephemeral` and `--fresh` ones included, first copies the base:
  `Local State` and `Default/` without caches and history, while the base is closed. When the
  base is open, the newest closed profile of this project with the Chrome sign-in is copied.
- **When nothing can be copied**, `launch` stops with exit 2 and says why. Ask the owner (to close
  the base or to sign in to Chrome there); do not work without the sign-in silently. On a machine
  with no base set, a new profile starts empty, and `launch` says so.
- **A profile that exists is used as it is** while its site session works: renewing it would lose
  that session and the site's "trust this browser". An expired session still counts as working
  while the site remembers the device (a listed agent gets in with no code). Once the site asks
  for a code again, renew a profile without the Chrome sign-in with
  `from-base --profile <name> --replace`; the old one is kept in
  `~/.solaris/browserctl/replaced/<project>/`.
- `launch --clean` (an empty profile) is only for a test that needs an empty browser. `clone` and
  a clean launch bring no Chrome sign-in: start no other window with them.
- The standing profile is `default`. Use purpose-named profiles (`<purpose>`, kebab-case) for
  parallel flows, `--ephemeral` for one-off jobs that should leave no state behind, and `--fresh`
  when the requested profile is busy.
- Never write session cookies or tokens into the repo or the ai-pack; profile names and hosts
  worth remembering go in `<pack>/.memory/resources.md` (`<pack>`: the project's ai-pack folder,
  default `aipack/`, `ai/` in older projects, any name).

### Signing In

- **Only pairs the owner allowed.** An agent signs in to a site only when the owner allowed that
  agent on that site. Each such pair is one line in the project's private
  `<pack>/.memory/logins.md`: the agent, the site, what is allowed (`autofill`: Chrome fills the
  saved login; `codes`: the forwarded 2FA codes; or both), the owner's words and the date:

  ```
  - <agent> | <site> | autofill, codes | "<the owner's words>" | <YYYY-MM-DD>
  ```

  This rule adds no pair. An older permission of his counts once it is written there. For any
  other site, open the sign-in page and let the owner sign in.
- **For a listed pair** the agent may let Chrome fill the saved login and submit it, and may enter
  the one-time code forwarded for that site (a text or an email).
- **Chrome may not fill by itself.** Click the field and pick Chrome's own suggestion; check only
  that the field is filled, never its value. If no suggestion comes, the owner signs in. Chrome's
  "verify it's you" step (for passwords saved in the Google Account) and an authenticator-app code
  are his steps too: stop there, leave the window open and tell him.

### Limits of a Window With the Owner's Sign-In

- The task's site only. Never the password manager (`chrome://password-manager`,
  passwords.google.com), the Google account pages, Chrome's sync settings, or another site the
  saved logins would open.
- Never read, print, copy or export a password, a cookie or a field's value.
- Being signed in permits nothing else: payments, orders, cancellations, agreements and settings
  stay under the owner's other rules.
- Stop the window when the task is done.

## The Shared Desktop

A machine has one screen, and every agent on it shares that screen. A real mouse click or key
press goes to whichever window is on top, whoever owns it: on 2026-12-29 one agent's click landed
in another agent's browser window.

- **Page actions need no lock.** `navigate`, `snapshot`, `screenshot`, `eval` and anything else
  sent to the page over CDP reach only your own profile, wherever its window is. Use them whenever
  they can do the job.
- **Take the desktop lock** `desktop:<machine>` (the Autocode lock on your own server, one holder
  at a time, mode queue, ttl 2 to 5 minutes) before:
  - any real mouse or key input (XTEST, `xdotool` and the like);
  - anything that puts a window on top: `show`, and a headed `launch` that is not `--minimized`.
    Such a window could appear between another agent's check and its click.
- **With the lock held:** check that your own window is on top, send the input, and release the
  lock at once. Hold it for nothing else, and never across a wait for the owner.
- A headless `launch`, `launch --headed --minimized` and `hide` put nothing on top and need no
  lock.
- **Without Autocode** there is no lock. On a screen other agents may use, send no real desktop
  input: keep to page actions, or ask the owner first.

## Outputs and Hygiene

- Snapshots/screenshots default to `~/.solaris/browserctl/out/<project>/` (machine-local). Copy
  anything worth keeping into the project deliberately; **never auto-commit captures**.
- Stop ephemeral profiles when their job ends (stop deletes them) and run `prune` at natural
  hygiene points; leave `default` (and other persistent profiles) running only when a standing
  task needs the session held open.
- **Sandboxed harnesses (home dir not writable):** if a command fails with a permission error
  on `~/.solaris/browserctl/` (e.g. `.state.lock`), retry once with the state root moved into
  writable scratch - `BROWSERCTL_HOME=<harness scratch dir or workspace>/__browserctl/` - and
  say you did. If `uv` itself fails on a home-cache permission error first, also set
  `UV_CACHE_DIR=<same scratch>/uv-cache`; if that cache is pre-warmed and the shell has no
  network, add `UV_OFFLINE=1` (the resolver otherwise still dials the index). Profiles created
  this way are machine-and-session local; treat them as ephemeral. **Every command in the flow
  must use the same `BROWSERCTL_HOME`** - a `stop` against a different state root reports
  "no profiles" while the browser lives on; after stopping, verify the process is gone
  (`status`, or `ps` on the user-data-dir) before calling the job done.
