#!/usr/bin/env -S uv run --no-project --script
# rev. 5
# /// script
# requires-python = ">=3.10"
# dependencies = ["playwright>=1.45", "pillow>=10"]
# ///
"""browserctl - per-project Chromium lifecycle + drive layer (CLI, no MCP).

Replaces the Playwright MCP as the project's browser layer. Playwright stays
the automation engine: browserctl launches the Playwright-managed Chromium
binary directly, one persistent profile per purpose, each on a stable CDP
port, so any number of clients (this CLI, Python scripts via
``connect_over_cdp``, another agent session) can drive the same browser
without profile-lock conflicts. Chromium is the only supported engine.

Profile model (per project, made from the machine's base profile):

- Every profile belongs to a **project** namespace. The project id comes from
  ``--project`` / ``$BROWSERCTL_PROJECT``, or is auto-derived from the
  project's ai-pack (``<pack>/manifest.json`` -> project slug, where
  ``<pack>`` is the project's ai-pack folder: default ``aipack/``, ``ai/`` in
  older projects, any name; see ``find_pack``), else the git-root / CWD
  folder name.
- **Base profile** (owner's rule, 2026-12-23): each machine may name one
  profile where the owner is signed in to Chrome (``base --set
  <project>/<profile>``). A missing profile (or the empty folder ``init``
  leaves) is made on first launch as a copy of it - ``Local State`` and
  ``Default/`` without caches and history, taken while it is closed - so the
  owner's Chrome sign-in comes along (``from-base`` does it by hand). ``launch
  --clean``, or a machine with no base set, starts an empty profile. The
  project's standing profile is ``default`` (register it with ``init`` at
  project init, or just launch it).
- **Ephemeral profiles on demand**: ``launch --ephemeral`` marks the profile
  disposable - ``stop`` deletes it immediately and ``prune`` sweeps any that
  are stopped. ``launch --fresh`` spins up an ephemeral sibling
  (``<name>-2``, ...) when the requested profile is already running.
  ``persist``/``persist --forget`` flips the flag on an existing profile.

State lives outside any repo (never in an iCloud-synced checkout):
``~/.solaris/browserctl/`` ($BROWSERCTL_HOME aware) - ``profiles/<project>/<name>/``
user-data dirs, ``state.json`` registry (profile -> port/color/pid, and the
machine's base profile), ``logs/``, ``out/<project>/`` for bare-filename
snapshots/screenshots, and ``replaced/<project>/`` for profiles renewed by
``from-base --replace``. Ports are assigned once per profile (starting at
9400) and never change.

Lifecycle commands (all take ``--project P``; omitted = auto-derived):

    init    [--profile default]                 # register the project's standing profile
    launch  --profile <name> [--headless|--headed] [--minimized] [--url U]
            [--color '#RRGGBB'] [--ephemeral] [--fresh] [--clean]
    base    [--set <project>/<profile> | --unset]   # this machine's base profile
    from-base --profile <name> [--replace] [--check] [--color C]
                                                # make a profile from the base
    stop    --profile <name>                    # graceful close (deletes an ephemeral)
    status  [--json] [--all]                    # this project's profiles (--all: every project)
    show    --profile <name>                    # restore/raise the window
    hide    --profile <name>                    # minimize the window
    clone   --from <name|project/name|dir> --to <name> [--color C]   # login-preserving slim copy
    theme   --profile <name> --color '#RRGGBB'  # browser must be closed
    persist --profile <name> [--forget]         # mark long-lived / revert to ephemeral
    prune   [--all]                             # delete stopped ephemeral profiles
    remove  --profile <name>                    # delete a profile (must be stopped)
    cdp-url --profile <name>                    # print http://localhost:<port> for attaching
    icon    [--png F | --icns F] [--color C] [--name "Solaris Browser"]
                                                # dedicated app bundle: own Dock icon/name

Drive commands (replace the Playwright MCP tools; attach over CDP to a
running profile and leave the browser open):

    tabs       --profile <name>                     # list open tabs (index, title, url)
    navigate   --profile <name> --url U [--tab N | --new-tab]
    snapshot   --profile <name> --out FILE [--tab N]    # aria snapshot YAML
    screenshot --profile <name> --out FILE [--tab N] [--full-page]
    eval       --profile <name> --js EXPR [--tab N]     # page.evaluate, JSON result

``--tab`` defaults to the last (most recently opened) tab. For interactions
beyond these (hover, click, type, downloads, waiting on selectors), write a
short Python script against ``attach()`` - full Playwright API, same session:

    from browserctl import attach
    with attach("default") as (pw, browser):
        page = browser.contexts[0].pages[-1]

Known constraints: a live browser cannot flip between headless and headed -
stop and relaunch instead (the profile persists); clone and from-base copy
only from a closed source; browserctl is the ONLY launch path for its
profiles (it launches with ``--use-mock-keychain`` - launching the same
profile without it makes Chromium silently purge every cookie).
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

BASE_PORT = 9400
DEFAULT_PROFILE = "default"
# Rotating defaults for new profiles so headed windows are distinguishable.
PALETTE = ["#6A1B9A", "#1565C0", "#2E7D32", "#E65100", "#00838F", "#AD1457"]
# The slim state set a `clone` carries over so logins survive (cookie
# encryption uses the mock keychain's fixed key, so copies decrypt fine).
# Everything else - caches, Service Worker state, GPU state - is rebuilt.
CLONE_ITEMS = [
    "Local State",
    "Default/Cookies",
    "Default/Local Storage",
    "Default/IndexedDB",
]
# What a copy of the base profile leaves out of Default/: caches (Chromium
# rebuilds them), history and the last session's tabs. The Chrome sign-in,
# saved logins, cookies, site storage and extensions come along.
BASE_SKIP = {
    "Cache", "Code Cache", "GPUCache", "Service Worker", "Sessions",
    "Sessions_Encrypted", "History", "History-journal", "Favicons",
    "Favicons-journal", "Top Sites", "Top Sites-journal", "Visited Links",
    "Shared Dictionary", "DawnGraphiteCache", "DawnWebGPUCache", "Search Logos",
    "blob_storage", "Session Storage", "SessionStorage", "Download Service",
    "BrowsingTopicsState", "BrowsingTopicsSiteData",
    "BrowsingTopicsSiteData-journal", "Network Action Predictor",
    "Network Action Predictor-journal",
}


# ---------------------------------------------------------------- paths


def home() -> Path:
    """Solaris's private browserctl root: ~/.solaris/browserctl.
    NOT the machine-shared ~/.browserctl -- sharing state.json across
    frameworks let one framework's app_bundle hijack another's launches.
    $BROWSERCTL_HOME stays the explicit override (e.g. point it at legacy
    ~/.browserctl to keep old profiles/logins)."""
    env = os.environ.get("BROWSERCTL_HOME")
    if env:
        return Path(env).expanduser()
    return Path("~/.solaris").expanduser() / "browserctl"


def sanitize_id(raw: str) -> str:
    slug = re.sub(r"[^a-z0-9-]+", "-", raw.strip().lower()).strip("-")
    if not slug:
        raise ValueError(f"cannot derive a project/profile id from {raw!r}")
    return slug


def _is_pack(d: Path) -> bool:
    """An ai-pack folder: not hidden, with a manifest.json that carries
    framework_version and a project object (plugin manifests do not)."""
    if d.name.startswith(".") or not d.is_dir():
        return False
    try:
        m = json.loads((d / "manifest.json").read_text())
    except (OSError, ValueError):
        return False
    return isinstance(m, dict) and "framework_version" in m and isinstance(m.get("project"), dict)


def _pack_in(root: Path) -> Path | None:
    """The one ai-pack folder directly under root, None when there is none."""
    try:
        packs = sorted(d for d in root.iterdir() if _is_pack(d))
    except OSError:
        return None
    if len(packs) > 1:
        raise RuntimeError(f"more than one ai-pack folder in {root} "
                           f"({', '.join(d.name for d in packs)}); pass --project")
    return packs[0] if packs else None


def find_pack() -> Path | None:
    """The project's ai-pack folder, whatever its name (aipack/ by default, ai/
    in projects made before Solaris 0.39.0): the project root is the nearest
    folder with one direct child folder holding an ai-pack manifest.json, and
    that child is the pack. Searched from the CWD up, then from this file's
    own location (a copied install lives in <project>/<pack>/plugins/<name>/).
    Works in Solaris projects and detached ai-packs alike."""
    # Home and every folder above it (the filesystem root too) are never
    # listed: no project lives there, touching ~/Desktop or ~/Documents can
    # raise macOS privacy prompts, and an auto-mounted /home can be slow.
    home = Path.home().resolve()
    off_limits = {home, *home.parents}
    cwd = Path.cwd()
    for p in (cwd, *cwd.parents):
        if p in off_limits:
            break
        pack = _pack_in(p)
        if pack:
            return pack
    here = Path(__file__).resolve()
    pack = here.parent.parent.parent  # copied install: <project>/<pack>/plugins/<name>/<this file>
    if (here.parent.parent.name == "plugins" and pack.parent not in off_limits
            and _is_pack(pack) and _pack_in(pack.parent) == pack):
        return pack
    return None


def resolve_project(explicit: str | None) -> str:
    """Project id: --project > $BROWSERCTL_PROJECT > the project's ai-pack
    manifest (project slug or name; see find_pack) > git root name > CWD name."""
    if explicit:
        return sanitize_id(explicit)
    env = os.environ.get("BROWSERCTL_PROJECT")
    if env:
        return sanitize_id(env)
    pack = find_pack()
    if pack:
        with contextlib.suppress(Exception):
            proj = json.loads((pack / "manifest.json").read_text())["project"]
            slug = proj.get("slug") or proj.get("name")
            if slug:
                return sanitize_id(str(slug))
    cwd = Path.cwd()
    git_root = next((p for p in (cwd, *cwd.parents) if (p / ".git").exists()), None)
    return sanitize_id((git_root or cwd).name)


def key(project: str, profile: str) -> str:
    # Normalize here so every lookup (launch, drive, stop, status) resolves a
    # raw name like "gpt-5.6-sol" to the same registry entry it was created
    # under; sanitize_id is idempotent, so pre-sanitized callers are unchanged.
    return f"{sanitize_id(project)}/{sanitize_id(profile)}"


def profile_dir(project: str, profile: str) -> Path:
    return home() / "profiles" / sanitize_id(project) / sanitize_id(profile)


def state_path() -> Path:
    return home() / "state.json"


def out_dir(project: str) -> Path:
    p = home() / "out" / project
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------- state


def load_state() -> dict:
    p = state_path()
    if not p.exists():
        return {"profiles": {}}
    data = json.loads(p.read_text() or "{}")
    data.setdefault("profiles", {})
    return data


def save_state(state: dict) -> None:
    home().mkdir(parents=True, exist_ok=True)
    tmp = home() / f".state.{os.getpid()}.{time.time_ns()}.tmp"
    tmp.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, state_path())


def mutate_state(fn):
    """Locked read-modify-write on the registry.

    Every writer goes through this (never hold a stale snapshot across a
    browser boot): an exclusive flock serializes concurrent browserctl
    processes, the state is re-read under the lock, ``fn(state)`` mutates it,
    and the result is saved before the lock drops. ``fn``'s return value is
    passed through. ``fn`` must not call launch/stop/clone (the lock is not
    re-entrant)."""
    home().mkdir(parents=True, exist_ok=True)
    with open(home() / ".state.lock", "w") as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX)
        state = load_state()
        result = fn(state)
        save_state(state)
        return result


def register_profile(state: dict, project: str, profile: str,
                     color: str | None = None,
                     cloned_from: str | None = None) -> dict:
    """Ensure a registry entry with a stable port; return the entry."""
    profs = state["profiles"]
    k = key(project, profile)
    if k not in profs:
        used = {e.get("port") for e in profs.values()}
        port = BASE_PORT
        # port_free guards against browsers this registry cannot see - e.g. a
        # parallel run with its own BROWSERCTL_HOME, whose fresh registry
        # would otherwise also start handing out 9400.
        while port in used or not port_free(port):
            port += 1
        profs[k] = {
            "port": port,
            "color": color or PALETTE[len(profs) % len(PALETTE)],
            "created": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        if cloned_from:
            profs[k]["cloned_from"] = cloned_from
    elif color:
        profs[k]["color"] = color
    return profs[k]


# ---------------------------------------------------------------- liveness


def pid_alive(pid: int | None) -> bool:
    if not pid:
        return False
    try:
        os.kill(pid, 0)
        return True
    except (ProcessLookupError, PermissionError, TypeError):
        return False


def cdp_alive(port: int, timeout: float = 1.0) -> dict | None:
    try:
        with urllib.request.urlopen(
                f"http://localhost:{port}/json/version", timeout=timeout) as r:
            return json.loads(r.read())
    except Exception:
        return None


def is_running(entry: dict) -> bool:
    return pid_alive(entry.get("pid")) and cdp_alive(entry["port"]) is not None


def _cdp_pages(port: int) -> list[dict]:
    try:
        with urllib.request.urlopen(
                f"http://localhost:{port}/json/list", timeout=3) as r:
            return [t for t in json.loads(r.read()) if t.get("type") == "page"]
    except Exception:
        return []


def _cdp_close_target(port: int, target_id: str) -> None:
    with contextlib.suppress(Exception):
        urllib.request.urlopen(
            f"http://localhost:{port}/json/close/{target_id}", timeout=3).read()


def _close_extra_tabs(port: int, keep_url: str | None) -> int:
    """Tab hygiene on launch: keep exactly one page (the requested URL when
    it can be identified, else the first listed) and close everything else a
    boot may have auto-opened (restored session, crash restore, stray
    about:blank). Returns the number of tabs closed."""
    pages = _cdp_pages(port)
    if len(pages) <= 1:
        return 0
    keep = None
    if keep_url:
        for t in pages:
            if t.get("url", "").rstrip("/") == keep_url.rstrip("/"):
                keep = t
                break
    if keep is None:
        keep = pages[0]
    closed = 0
    for t in pages:
        if t["id"] != keep["id"]:
            _cdp_close_target(port, t["id"])
            closed += 1
    return closed


def get_entry(project: str, profile: str) -> dict:
    entry = load_state()["profiles"].get(key(project, profile))
    if not entry:
        raise KeyError(f"unknown profile: {key(project, profile)}")
    return entry


def cdp_url(profile: str, project: str | None = None) -> str:
    """Attach endpoint for a registered profile (for scripts)."""
    return f"http://localhost:{get_entry(resolve_project(project), profile)['port']}"


@contextlib.contextmanager
def attach(profile: str, project: str | None = None):
    """Yield ``(playwright, browser)`` connected over CDP to a running profile."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(profile, project))
        try:
            yield pw, browser
        finally:
            browser.close()  # disconnects; the browser itself keeps running


# ---------------------------------------------------------------- theme


def argb_signed(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"expected #RRGGBB, got {hex_color!r}")
    val = 0xFF000000 | int(h, 16)
    return val - 0x100000000 if val > 0x7FFFFFFF else val


def _write_prefs(project: str, profile: str, mutate) -> None:
    """Locked-file-free read-modify-write of Default/Preferences (browser
    must be closed)."""
    prefs_path = profile_dir(project, profile) / "Default" / "Preferences"
    prefs = {}
    if prefs_path.exists():
        prefs = json.loads(prefs_path.read_text() or "{}")
    mutate(prefs)
    prefs_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = prefs_path.with_name(f".prefs.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(prefs))
    os.replace(tmp, prefs_path)


def write_theme(project: str, profile: str, hex_color: str) -> None:
    """Write the theme color into Default/Preferences. Browser must be closed."""
    def _mutate(prefs: dict) -> None:
        prefs.setdefault("autogenerated", {}).setdefault("theme", {})["color"] = argb_signed(hex_color)
        prefs.setdefault("browser", {}).setdefault("theme", {})["user_color2"] = argb_signed(hex_color)

    _write_prefs(project, profile, _mutate)


def sanitize_session_prefs(project: str, profile: str) -> None:
    """Pre-launch tab hygiene: mark the previous exit clean and set startup
    to a single new-tab page, so a relaunch never restores a pile of old
    tabs (session restore or crash restore). Browser must be closed."""
    def _mutate(prefs: dict) -> None:
        prof = prefs.setdefault("profile", {})
        prof["exit_type"] = "Normal"
        prof["exited_cleanly"] = True
        prefs.setdefault("session", {})["restore_on_startup"] = 5  # NTP only

    _write_prefs(project, profile, _mutate)


# ---------------------------------------------------------------- launch/stop


def _playwright_chromium_bundle() -> Path:
    """The Playwright Chromium .app bundle (resolved via the same child-process
    trick as chromium_executable, bypassing any app_bundle preference)."""
    r = subprocess.run(
        [sys.executable, "-c",
         "from playwright.sync_api import sync_playwright\n"
         "with sync_playwright() as pw: print(pw.chromium.executable_path)"],
        capture_output=True, text=True)
    exe = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    if exe is None or not exe.exists():
        raise RuntimeError(
            "Playwright's Chromium is not installed - run: "
            "uv run --with playwright playwright install chromium")
    bundle = exe.parents[2]
    if bundle.suffix != ".app":
        raise RuntimeError(f"unexpected Chromium layout: {bundle}")
    return bundle


def chromium_executable() -> str:
    """The launch binary: the custom app bundle when one was built with the
    ``icon`` command (distinct Dock icon/name vs the user's main Chrome), else
    Playwright's Chromium - cached in the registry after the first resolution
    (spinning up the Playwright driver just to read the path is slow and noisy
    on teardown, so it runs once, in a child process)."""
    state = load_state()
    bundle = state.get("app_bundle")
    if bundle:
        exe_dir = Path(bundle) / "Contents" / "MacOS"
        if exe_dir.is_dir():
            # The binary name varies by Playwright build (Chromium /
            # Google Chrome for Testing) - take the bundle's executable.
            for p in sorted(exe_dir.iterdir()):
                if p.is_file() and os.access(p, os.X_OK):
                    return str(p)
    cached = state.get("chromium_exe")
    if cached and Path(cached).exists():
        return cached
    r = subprocess.run(
        [sys.executable, "-c",
         "from playwright.sync_api import sync_playwright\n"
         "with sync_playwright() as pw: print(pw.chromium.executable_path)"],
        capture_output=True, text=True)
    exe = Path(r.stdout.strip()) if r.returncode == 0 and r.stdout.strip() else None
    if exe is None:
        raise RuntimeError(f"could not resolve Playwright's Chromium:\n{r.stderr.strip()}")
    if not exe.exists():
        raise RuntimeError(
            f"Playwright's Chromium is not installed ({exe}) - run: "
            "uv run --with playwright playwright install chromium")

    def _cache(state: dict) -> None:
        state["chromium_exe"] = str(exe)

    mutate_state(_cache)
    return str(exe)


def _tinted_chrome_png(color: str) -> Path | None:
    """The stock Chromium icon, desaturated and tinted `color` (luminance
    preserved: shadows go to a dark shade of the tint, highlights stay
    near-white). Returns None when the source icon can't be extracted."""
    import tempfile

    from PIL import Image, ImageOps

    # Prefer the user's real Chrome icon (no "TEST" ribbon) over the
    # Playwright Chrome-for-Testing artwork; both top out at 256 px.
    candidates = [
        Path("/Applications/Google Chrome.app/Contents/Resources/app.icns"),
        _playwright_chromium_bundle() / "Contents" / "Resources" / "app.icns",
    ]
    src_icns = next((p for p in candidates if p.exists()), None)
    if src_icns is None:
        return None
    with tempfile.TemporaryDirectory() as td:
        src_png = Path(td) / "src.png"
        r = subprocess.run(["sips", "-s", "format", "png", str(src_icns),
                            "--out", str(src_png)], capture_output=True)
        if r.returncode != 0 or not src_png.exists():
            return None
        img = Image.open(src_png).convert("RGBA")
        alpha = img.getchannel("A")
        # Dark/light endpoints tuned for the Solaris purple (#6A1B9A).
        tinted = ImageOps.colorize(ImageOps.grayscale(img),
                                   black="#1a0d26", mid=color,
                                   white="#f3e8ff").convert("RGBA")
        tinted.putalpha(alpha)
    out = home() / "app" / "icon-src.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    tinted.save(out)
    return out


def _generate_icon_png(color: str) -> Path:
    from PIL import Image, ImageDraw

    # The COLOR goes into the glyph, not a background plate: macOS 26+ icon
    # theming (dark / tinted styles) strips a full-bleed background and
    # re-plates the glyph on its own squircle, so color baked into the plate
    # renders gray. A colored glyph on transparency survives every style
    # (macOS supplies a light plate in the default style, dark otherwise).
    size = 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # A simple browser cue: a globe (ring + horizon + meridian), no text
    # (crisp at 16 px). Thick strokes so the glyph carries the color.
    cx, cy, r = size // 2, size // 2, int(size * 0.34)
    w = size // 14
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=w)
    d.line([cx - r + w // 2, cy, cx + r - w // 2, cy], fill=color, width=w)
    d.ellipse([cx - r // 2, cy - r, cx + r // 2, cy + r], outline=color,
              width=int(w * 0.75))
    out = home() / "app" / "icon-src.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return out


def _png_to_icns(png: Path, icns_out: Path) -> None:
    import tempfile

    from PIL import Image

    # Chrome ships 256 px max; never upscale past the source (blurry).
    # macOS 26 dark/tinted icon styles re-plate full-bleed icons -- the tint
    # shows fully in the default icon style.
    src_px = Image.open(png).width
    with tempfile.TemporaryDirectory() as td:
        iconset = Path(td) / "icon.iconset"
        iconset.mkdir()
        for pts in (16, 32, 128, 256, 512):
            for scale in (1, 2):
                px = pts * scale
                if px > src_px:
                    continue
                suffix = f"{pts}x{pts}" + ("@2x" if scale == 2 else "")
                subprocess.run(["sips", "-z", str(px), str(px), str(png),
                                "--out", str(iconset / f"icon_{suffix}.png")],
                               check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", str(iconset),
                        "-o", str(icns_out)], check=True, capture_output=True)


def build_app_bundle(png: str | None = None, icns: str | None = None,
                     color: str = "#6A1B9A",
                     name: str = "Solaris Browser") -> Path:
    """Make a dedicated Chromium app bundle with its own name + Dock icon so
    browserctl windows are visually distinct from the user's main Chrome.

    APFS clonefile copy (`cp -Rc`) - instant and near-zero extra disk. The
    icon comes from --icns, --png (converted), or the tinted Chrome artwork
    (falls back to a generated glyph). The bundle is ad-hoc re-signed;
    `launch` prefers it automatically once built (registry key `app_bundle`)."""
    if sys.platform != "darwin":
        raise RuntimeError("app bundles are a macOS feature")
    src_bundle = _playwright_chromium_bundle()

    app_dir = home() / "app"
    app_dir.mkdir(parents=True, exist_ok=True)
    bundle = app_dir / f"{name}.app"
    shutil.rmtree(bundle, ignore_errors=True)
    r = subprocess.run(["cp", "-Rc", str(src_bundle), str(bundle)],
                       capture_output=True, text=True)
    if r.returncode != 0:  # non-APFS fallback
        subprocess.run(["cp", "-R", str(src_bundle), str(bundle)], check=True)

    icns_out = bundle / "Contents" / "Resources" / "app.icns"
    if icns:
        shutil.copy2(Path(icns).expanduser(), icns_out)
    else:
        png_path = (Path(png).expanduser() if png
                    else _tinted_chrome_png(color) or _generate_icon_png(color))
        _png_to_icns(png_path, icns_out)

    plist = bundle / "Contents" / "Info.plist"
    for k, val in (("CFBundleDisplayName", name), ("CFBundleName", name),
                   ("CFBundleIdentifier", "me.yurasov.solaris.browser")):
        subprocess.run(["plutil", "-replace", k, "-string", val, str(plist)],
                       check=True, capture_output=True)
    # macOS prefers CFBundleIconName (Assets.car asset catalog) over
    # CFBundleIconFile, so the replaced app.icns would never show. Drop the
    # catalog reference and the catalog itself.
    subprocess.run(["plutil", "-remove", "CFBundleIconName", str(plist)],
                   capture_output=True)
    (bundle / "Contents" / "Resources" / "Assets.car").unlink(missing_ok=True)
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(bundle)],
                   check=True, capture_output=True)

    def _set(state: dict) -> None:
        state["app_bundle"] = str(bundle)
        state["app_bundle_src"] = str(src_bundle)

    mutate_state(_set)
    return bundle


def ensure_app_bundle() -> None:
    """Lazily (re)build the branded bundle before a launch (macOS only), so a
    fresh install gets the Solaris Browser name/icon with zero manual steps.
    Builds when no bundle is registered or its dir is gone; rebuilds when the
    recorded Chromium source was removed (a Playwright update that cleaned the
    old build). Never blocks a launch -- any failure just means the stock
    Chromium binary is used.

    Cheap by design: when a healthy bundle is registered, this is two stat
    calls. An update that leaves the old Chromium dir in place is NOT detected
    here -- re-run `icon` (documented refresh path) to re-tint."""
    if sys.platform != "darwin":
        return
    state = load_state()
    bundle = state.get("app_bundle")
    src = state.get("app_bundle_src")
    if bundle and Path(bundle).is_dir() and (src is None or Path(src).is_dir()):
        return
    try:
        build_app_bundle()
    except Exception as exc:
        print(f"note: app bundle build failed ({exc}); using stock Chromium",
              file=sys.stderr)


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("localhost", port)) != 0


def _fresh_name_in(state: dict, project: str, requested: str) -> str:
    n = 2
    while (key(project, f"{requested}-{n}") in state["profiles"]
           or profile_dir(project, f"{requested}-{n}").is_dir()):
        n += 1
    return f"{requested}-{n}"


def launch(project: str, profile: str, *, headless: bool,
           minimized: bool = False, url: str | None = None,
           color: str | None = None, ephemeral: bool = False,
           fresh: bool = False, clean: bool = False) -> dict:
    """Start a profile's browser (or report it running). A new profile is
    made from this machine's base profile first (``prepare_new_profile``;
    raises BaseProfileError when a base is set but cannot be copied);
    ``clean`` starts it empty instead. The result's ``note`` says how a new
    profile started."""
    profile = sanitize_id(profile)

    # Phase 1 (locked): resolve --fresh renaming against current liveness.
    def _resolve(state: dict) -> str:
        entry = state["profiles"].get(key(project, profile))
        if fresh and entry and is_running(entry):
            # The requested profile is busy - spin up a temporary sibling on
            # the fly instead of sharing or failing.
            return _fresh_name_in(state, project, profile)
        return profile

    resolved = mutate_state(_resolve)
    sibling = resolved != profile
    profile = resolved

    note = prepare_new_profile(project, profile, clean=clean, color=color)

    # Phase 2 (locked): register + allocate the port; re-check liveness so a
    # concurrent launch of the same profile is reported, not double-booted.
    def _register(state: dict) -> dict:
        entry = register_profile(state, project, profile, color=color)
        # A --fresh sibling is always disposable; otherwise the flag is set
        # on creation and can be flipped later with `persist`.
        if "ephemeral" not in entry:
            entry["ephemeral"] = ephemeral or sibling
        elif ephemeral:
            entry["ephemeral"] = True
        return dict(entry)

    entry = mutate_state(_register)
    pdir = profile_dir(project, profile)
    pdir.mkdir(parents=True, exist_ok=True)  # empty when nothing was copied
    if is_running(entry):
        return {**entry, "profile": profile, "project": project,
                "already_running": True, "note": note}
    if not port_free(entry["port"]):
        # A foreign process holds our registered port (typically a browser
        # under a different BROWSERCTL_HOME). Nothing of ours answers there
        # (is_running was false just above), so move to the next free port
        # instead of failing the launch.
        def _reassign(state: dict) -> dict:
            e = state["profiles"][key(project, profile)]
            used = {v.get("port") for v in state["profiles"].values()}
            p = BASE_PORT
            while p in used or not port_free(p):
                p += 1
            e["port"] = p
            return dict(e)
        entry = mutate_state(_reassign)

    # Stale locks from an unclean shutdown block relaunch; safe to clear
    # when nothing answers on the profile's CDP port.
    for lock in pdir.glob("Singleton*"):
        lock.unlink(missing_ok=True)
    if entry.get("color"):
        write_theme(project, profile, entry["color"])
    sanitize_session_prefs(project, profile)

    logs = home() / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log_path = logs / f"{project}--{profile}.log"

    ensure_app_bundle()
    cmd = [
        chromium_executable(),
        f"--user-data-dir={pdir}",
        f"--remote-debugging-port={entry['port']}",
        "--no-first-run",
        "--no-default-browser-check",
        "--hide-crash-restore-bubble",
        # Playwright-style launches always use the mock keychain, so cookies
        # are encrypted with its fixed key. Launching the same profile
        # without it makes Chromium purge every cookie it cannot decrypt -
        # sessions silently vanish. Keep it, always.
        "--use-mock-keychain",
        "--password-store=basic",
    ]
    if headless:
        cmd.append("--headless=new")
        # headless=new defaults to 800x600, which cripples scroll-and-snapshot
        # sweeps on virtualized panes; give headless sessions a tall window.
        cmd.append("--window-size=1440,2400")
    else:
        # Headed windows otherwise inherit whatever tiny size the last
        # session left behind; open at a proper working size.
        cmd.append("--window-size=1680,1050")
        if minimized:
            cmd.append("--start-minimized")
    cmd.append(url or "about:blank")

    with open(log_path, "ab") as log:
        proc = subprocess.Popen(cmd, stdout=log, stderr=log,
                                start_new_session=True, cwd=str(pdir))

    deadline = time.time() + 60
    while time.time() < deadline:
        if cdp_alive(entry["port"]) is not None:
            break
        if proc.poll() is not None:
            raise RuntimeError(
                f"browser exited (code {proc.returncode}); see {log_path}")
        time.sleep(0.3)
    else:
        raise RuntimeError(
            f"chromium did not come up on port {entry['port']} within 60s")

    # Tab hygiene: a boot may auto-open tabs beyond the requested URL
    # (restored session, stray about:blank). Keep exactly one.
    time.sleep(0.5)  # let the initial target(s) register
    _close_extra_tabs(entry["port"], url)

    # Phase 3 (locked): record the boot on a fresh read - never write back a
    # snapshot held across the (slow) browser start.
    def _record(state: dict) -> dict:
        e = state["profiles"][key(project, profile)]
        e.update(pid=proc.pid, mode="headless" if headless else "headed",
                 started=time.strftime("%Y-%m-%dT%H:%M:%S%z"))
        if url:
            e["url"] = url
        return dict(e)

    entry = mutate_state(_record)
    return {**entry, "profile": profile, "project": project,
            "already_running": False, "note": note}


def _remove_profile(project: str, profile: str) -> None:
    shutil.rmtree(profile_dir(project, profile), ignore_errors=True)
    with contextlib.suppress(OSError):  # drop the project dir once empty
        profile_dir(project, profile).parent.rmdir()
    (home() / "logs" / f"{project}--{profile}.log").unlink(missing_ok=True)

    def _drop(state: dict) -> None:
        state["profiles"].pop(key(project, profile), None)

    mutate_state(_drop)


def stop(project: str, profile: str) -> str:
    """Stop a profile's browser. Returns 'stopped', 'stopped+removed' (an
    ephemeral profile is deleted right away), 'not-running', or 'failed'
    (still alive - the registry keeps its pid so nothing downstream treats a
    live browser as gone)."""
    entry = load_state()["profiles"].get(key(project, profile))
    if not entry:
        return "not-running"
    if not is_running(entry):
        if entry.get("ephemeral") and profile != DEFAULT_PROFILE:
            _remove_profile(project, profile)
            return "stopped+removed"
        return "not-running"
    # Tab hygiene: close every tab before closing the browser, so nothing
    # lingers for a future restore. Closing the last tab may already quit
    # Chromium; the explicit Browser.close below is then a no-op.
    for t in _cdp_pages(entry["port"]):
        _cdp_close_target(entry["port"], t["id"])
    with contextlib.suppress(Exception):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.connect_over_cdp(
                f"http://localhost:{entry['port']}")
            session = browser.new_browser_cdp_session()
            session.send("Browser.close")

    def _dead_within(seconds: float) -> bool:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if not pid_alive(entry.get("pid")):
                return True
            time.sleep(0.3)
        return False

    if not _dead_within(8):
        with contextlib.suppress(ProcessLookupError):
            os.kill(entry["pid"], signal.SIGTERM)
        if not _dead_within(8):
            return "failed"

    if entry.get("ephemeral") and profile != DEFAULT_PROFILE:
        _remove_profile(project, profile)
        return "stopped+removed"

    def _clear(state: dict) -> None:
        e = state["profiles"].get(key(project, profile))
        if e:
            for k in ("pid", "started", "mode"):
                e.pop(k, None)

    mutate_state(_clear)
    return "stopped"


def set_window_state(project: str, profile: str, window_state: str) -> None:
    """CDP window control: 'normal' (show) or 'minimized' (hide)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(profile, project))
        ctx = browser.contexts[0]
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        session = ctx.new_cdp_session(page)
        win = session.send("Browser.getWindowForTarget")
        # A maximized/fullscreen window must pass through 'normal' first.
        session.send("Browser.setWindowBounds",
                     {"windowId": win["windowId"],
                      "bounds": {"windowState": "normal"}})
        if window_state != "normal":
            session.send("Browser.setWindowBounds",
                         {"windowId": win["windowId"],
                          "bounds": {"windowState": window_state}})
        if window_state == "normal":
            with contextlib.suppress(Exception):
                page.bring_to_front()
        browser.close()


# ---------------------------------------------------------------- drive


@contextlib.contextmanager
def _page(project: str, profile: str, tab: int | None = None):
    """Yield the selected page of a running profile (default: last tab)."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(profile, project))
        try:
            ctx = browser.contexts[0]
            pages = ctx.pages
            if not pages:
                pages = [ctx.new_page()]
            if tab is not None and not (0 <= tab < len(pages)):
                raise RuntimeError(
                    f"tab {tab} out of range - profile '{profile}' has "
                    f"{len(pages)} tab(s) (0..{len(pages) - 1})")
            yield pages[tab if tab is not None else -1]
        finally:
            browser.close()


def tabs(project: str, profile: str) -> list[dict]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(profile, project))
        try:
            return [{"tab": i, "title": p.title(), "url": p.url}
                    for i, p in enumerate(browser.contexts[0].pages)]
        finally:
            browser.close()


def navigate(project: str, profile: str, url: str, tab: int | None = None,
             new_tab: bool = False) -> dict:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(cdp_url(profile, project))
        try:
            ctx = browser.contexts[0]
            page = ctx.new_page() if new_tab or not ctx.pages else \
                ctx.pages[tab if tab is not None else -1]
            # domcontentloaded, not load: SPA-heavy sites often never fire load.
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            with contextlib.suppress(Exception):
                page.wait_for_load_state("networkidle", timeout=10000)
            return {"title": page.title(), "url": page.url}
        finally:
            browser.close()


def snapshot(project: str, profile: str, out: Path, tab: int | None = None) -> Path:
    """Aria snapshot of the page body (YAML) - the same content the Playwright
    MCP's browser_snapshot produced."""
    with _page(project, profile, tab) as page:
        text = page.locator("body").aria_snapshot()
        header = f"# url: {page.url}\n# title: {page.title()}\n"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(header + text + "\n", encoding="utf-8")
    return out


def screenshot(project: str, profile: str, out: Path, tab: int | None = None,
               full_page: bool = False) -> Path:
    with _page(project, profile, tab) as page:
        out.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out), full_page=full_page)
    return out


def evaluate(project: str, profile: str, js: str, tab: int | None = None):
    with _page(project, profile, tab) as page:
        return page.evaluate(js)


# ---------------------------------------------------------------- clone


def _resolve_src_dir(project: str, src: str) -> tuple[Path, str | None]:
    """Source for a clone: a path, '<project>/<profile>', or a profile name
    in the current project. Returns (dir, registry key or None)."""
    if "/" in src and (src.startswith("~") or src.startswith("/") or src.startswith(".")):
        return Path(src).expanduser(), None
    if "/" in src:
        proj, prof = src.split("/", 1)
        return profile_dir(proj, prof), key(proj, prof)
    return profile_dir(project, src), key(project, src)


def clone(project: str, src: str, dst: str, color: str | None = None) -> Path:
    dst = sanitize_id(dst)
    src_dir, src_key = _resolve_src_dir(project, src)
    if not src_dir.is_dir():
        raise FileNotFoundError(f"source profile not found: {src_dir}")

    state = load_state()
    src_entry = state["profiles"].get(src_key) if src_key else None
    if src_entry and is_running(src_entry):
        raise RuntimeError(f"source profile '{src}' is running - stop it before cloning")
    if list(src_dir.glob("SingletonSocket")):
        # A live browser launched outside browserctl still holds it.
        raise RuntimeError(f"{src_dir} appears to be in use (SingletonSocket "
                           "present); close that browser before cloning")

    dst_dir = profile_dir(project, dst)
    if dst_dir.exists() and any(dst_dir.iterdir()):
        raise FileExistsError(f"destination profile already exists: {dst_dir}")

    # Copy into a staging dir and rename into place so an interrupted clone
    # never leaves a half-profile that a later launch would silently boot.
    staging = home() / "profiles" / project / f".clone.{dst}.{os.getpid()}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        staging.mkdir(parents=True)
        for item in CLONE_ITEMS:
            s = src_dir / item
            if not s.exists():
                continue
            d = staging / item
            d.parent.mkdir(parents=True, exist_ok=True)
            if s.is_dir():
                shutil.copytree(s, d)
            else:
                shutil.copy2(s, d)
                # SQLite sidecars (Cookies-journal / -wal) keep the copy consistent.
                for side in s.parent.glob(s.name + "-*"):
                    shutil.copy2(side, d.parent / side.name)
        for lock in staging.glob("Singleton*"):
            lock.unlink(missing_ok=True)
        if dst_dir.exists():
            dst_dir.rmdir()  # empty dir from an earlier ensure; rename needs it gone
        os.rename(staging, dst_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    def _register_clone(st: dict) -> dict:
        return dict(register_profile(st, project, dst, color=color,
                                     cloned_from=src_key or str(src_dir)))

    entry = mutate_state(_register_clone)
    write_theme(project, dst, entry["color"])
    return dst_dir


# ---------------------------------------------------------------- base profile


class BaseProfileError(RuntimeError):
    """A profile cannot be made from the base profile. ``code`` is the exit
    code: 2 cannot (the message says why), 3 the profile exists without the
    owner's Chrome sign-in and --replace was not given."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def has_profile(pdir: Path) -> bool:
    """A profile folder with something in it (an empty one, as ``init``
    leaves it, counts as missing)."""
    try:
        return any(pdir.iterdir())
    except OSError:
        return False


def signed_in(pdir: Path) -> bool:
    """Whether a Chrome account is present in the profile: only whether
    Default/Preferences has a non-empty ``account_info``. Reads no password,
    cookie or account name."""
    try:
        prefs = json.loads((pdir / "Default" / "Preferences").read_text())
        return bool(prefs.get("account_info"))
    except (OSError, ValueError, AttributeError):
        return False


def is_open(pdir: Path) -> bool:
    """A browser holds the profile: Chromium's Singleton* files are there
    (they also stay after a crash, until browserctl launches it again)."""
    return any(pdir.glob("Singleton*"))


def get_base() -> str | None:
    """This machine's base profile, ``<project>/<profile>``: the one where the
    owner is signed in to Chrome. None when none is set. It lives in
    state.json, which stays on this machine."""
    return load_state().get("base")


def base_dir(base: str) -> Path:
    project, _, profile = base.partition("/")
    return profile_dir(project, profile)


def set_base(base: str | None) -> str | None:
    """Record this machine's base profile (``<project>/<profile>``, whose
    folder must exist), or clear it with None. Returns the previous one."""
    if base is not None:
        project, sep, profile = base.strip().partition("/")
        if not sep or "/" in profile:
            raise ValueError(f"expected <project>/<profile>, got {base!r}")
        base = key(project, profile)
        if not has_profile(base_dir(base)):
            raise FileNotFoundError(f"no profile folder at {base_dir(base)}")

    def _set(state: dict) -> str | None:
        old = state.get("base")
        if base is None:
            state.pop("base", None)
        else:
            state["base"] = base
        return old

    return mutate_state(_set)


def describe_base(base: str) -> str:
    d = base_dir(base)

    def yn(flag: bool) -> str:
        return "yes" if flag else "no"

    return (f"base profile {base} ({d}): folder {yn(d.is_dir())}, "
            f"open {yn(is_open(d))}, Chrome account {yn(signed_in(d))}")


def pick_source(dst: Path, base: Path) -> Path | None:
    """What a new profile is copied from: the base profile when it has the
    Chrome sign-in and is closed, else the newest closed profile of the same
    project with a Chrome sign-in (one made from the base earlier); None
    when there is none."""
    if signed_in(base) and not is_open(base):
        return base
    try:
        others = [p for p in dst.parent.iterdir()
                  if p.is_dir() and not p.name.startswith(".") and p != dst]
    except OSError:
        return None
    others = [p for p in others if signed_in(p) and not is_open(p)]
    return max(others, default=None,
               key=lambda p: (p / "Default" / "Preferences").stat().st_mtime)


def from_base(project: str, profile: str, *, replace: bool = False,
              check: bool = False, color: str | None = None) -> str:
    """Make a profile of this project as a copy of this machine's base
    profile, so the owner's Chrome sign-in comes along: ``Local State`` and
    ``Default/`` without BASE_SKIP, copied from a closed source into a
    staging folder that is renamed into place. A profile that has a Chrome
    sign-in already is left as it is; one without it is renewed only with
    ``replace`` (the old one is kept under ``replaced/<project>/``).
    ``check`` says what would happen and changes nothing. Returns what
    happened; raises BaseProfileError when it cannot (``code`` 2 or 3)."""
    profile = sanitize_id(profile)
    name = key(project, profile)
    base = get_base()
    if not base:
        raise BaseProfileError(
            f"{name}: no base profile is set on this machine (base --set "
            "<project>/<profile> names the one where the owner is signed in "
            "to Chrome)")
    src_base = base_dir(base)
    dst = profile_dir(project, profile)
    if dst == src_base:
        raise BaseProfileError(
            f"{name}: is the base profile itself; it is never made from a copy")
    exists = has_profile(dst)
    if exists and signed_in(dst):
        return f"{name}: has the owner's Chrome sign-in already; launch it"
    if exists and is_open(dst):
        raise BaseProfileError(f"{name}: is open; stop it first")
    if exists and not replace:
        raise BaseProfileError(
            f"{name}: exists without the owner's Chrome sign-in. While its "
            "site session works, use it as it is. Signed out anyway: run "
            "from-base again with --replace", code=3)
    src = pick_source(dst, src_base)
    why = ("missing" if not has_profile(src_base) else
           "open" if is_open(src_base) else "without a Chrome sign-in")
    if src is None:
        hint = {"open": "try again once it is closed",
                "missing": "ask the owner which profile is the base now"}.get(
                    why, "ask the owner to sign in to Chrome there")
        raise BaseProfileError(
            f"{name}: cannot be made: the base profile {base} is {why}, and "
            f"no other closed profile of {project} has the owner's Chrome "
            f"sign-in - {hint}")
    label = (f"the base profile {base}" if src == src_base
             else f"{project}/{src.name} (the base profile {base} is {why})")
    if check:
        return (f"{name}: would be made from {label}"
                + ("; the old one would be kept aside" if exists else ""))

    # Copy into a staging dir and rename into place, as clone does.
    stage = dst.parent / f".base.{profile}.{os.getpid()}.tmp"
    shutil.rmtree(stage, ignore_errors=True)
    aside = None
    try:
        stage.mkdir(parents=True, mode=0o700)
        shutil.copy2(src / "Local State", stage / "Local State")
        top = src / "Default"
        shutil.copytree(top, stage / "Default", symlinks=True,
                        ignore=lambda d, names: [n for n in names if Path(d) == top
                                                 and n in BASE_SKIP])
        if is_open(src):
            raise BaseProfileError(
                f"{name}: {src} was opened during the copy; try again")
        if exists:
            aside = (home() / "replaced" / project
                     / f"{profile}-{time.strftime('%Y%m%d-%H%M%S')}")
            aside.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            os.rename(dst, aside)
        elif dst.exists():
            dst.rmdir()  # the empty folder init left; rename needs it gone
        os.rename(stage, dst)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise

    def _register(state: dict) -> dict:
        entry = register_profile(state, project, profile, color=color)
        entry["cloned_from"] = f"{src.parent.name}/{src.name}"
        return dict(entry)

    entry = mutate_state(_register)
    write_theme(project, profile, entry["color"])
    size = sum(f.stat().st_size for f in dst.rglob("*") if f.is_file()) / 1e6
    done = (f"{name}: made from {label}, {size:.0f} MB, port {entry['port']}, "
            f"Chrome sign-in present: {'yes' if signed_in(dst) else 'no'}")
    return done + (f"\n{name}: the old one is kept at {aside}" if aside else "")


def prepare_new_profile(project: str, profile: str, *, clean: bool = False,
                        color: str | None = None) -> str | None:
    """The first step of ``launch``: a profile that does not exist yet (or
    is an empty folder) is made from this machine's base profile - never
    replacing one - unless ``clean`` asks for an empty one or no base is set
    here (then it starts empty, as before). Returns a line for the user, or
    None; raises BaseProfileError when a base is set but no closed profile
    with the owner's Chrome sign-in can be copied."""
    if clean or has_profile(profile_dir(project, profile)):
        return None
    if not get_base():
        return (f"{key(project, profile)}: starts empty - no base profile is "
                "set on this machine")
    return from_base(project, profile, color=color)


# ---------------------------------------------------------------- status


def status(project: str, all_projects: bool = False) -> list[dict]:
    def _scan(state: dict) -> list[dict]:
        rows = []
        for k, entry in sorted(state["profiles"].items()):
            proj, _, prof = k.partition("/")
            if not all_projects and proj != project:
                continue
            running = is_running(entry)
            if not running and entry.get("pid"):
                for stale in ("pid", "started", "mode"):
                    entry.pop(stale, None)
            rows.append({
                "project": proj,
                "profile": prof,
                "port": entry["port"],
                "color": entry.get("color"),
                "running": running,
                "mode": entry.get("mode"),
                "pid": entry.get("pid"),
                "ephemeral": entry.get("ephemeral", False),
                "dir_exists": profile_dir(proj, prof).is_dir(),
            })
        return rows

    return mutate_state(_scan)


def set_persistent(project: str, profile: str, persistent: bool = True) -> None:
    """Flip a profile's ephemeral flag (persist survives `prune`)."""
    def _flip(state: dict) -> None:
        entry = state["profiles"].get(key(project, profile))
        if not entry:
            raise KeyError(f"unknown profile: {key(project, profile)}")
        entry["ephemeral"] = not persistent

    mutate_state(_flip)


def prune(project: str, all_projects: bool = False) -> list[str]:
    """Remove stopped ephemeral profiles (dir + registry + log)."""
    def _pick(state: dict) -> list[tuple[str, str]]:
        victims = []
        for k, entry in state["profiles"].items():
            proj, _, prof = k.partition("/")
            if not all_projects and proj != project:
                continue
            if prof == DEFAULT_PROFILE or not entry.get("ephemeral"):
                continue
            if is_running(entry):
                continue
            victims.append((proj, prof))
        return victims

    removed = []
    for proj, prof in mutate_state(_pick):
        _remove_profile(proj, prof)
        removed.append(key(proj, prof))
    return removed


def remove(project: str, profile: str) -> None:
    """Delete a profile explicitly (any profile, `default` included).
    Refuses while its browser is running."""
    entry = load_state()["profiles"].get(key(project, profile))
    if not entry and not profile_dir(project, profile).is_dir():
        raise KeyError(f"unknown profile: {key(project, profile)}")
    if entry and is_running(entry):
        raise RuntimeError(
            f"profile '{key(project, profile)}' is running - stop it first")
    _remove_profile(project, profile)


def init(project: str, profile: str = DEFAULT_PROFILE) -> dict:
    """Ensure the project's standing profile exists without launching:
    registry entry + user-data dir (empty until the first launch makes it
    from the base profile). Idempotent - meant for project init."""
    def _register(state: dict) -> dict:
        entry = register_profile(state, project, profile)
        entry.setdefault("ephemeral", False)
        return dict(entry)

    entry = mutate_state(_register)
    profile_dir(project, profile).mkdir(parents=True, exist_ok=True)
    return {**entry, "profile": profile, "project": project}


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--project",
                        help="project namespace (default: auto-derived from "
                             "the nearest ai-pack manifest / git root / CWD)")

    ap = argparse.ArgumentParser(prog="browserctl",
                                 description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", parents=[common],
                       help="register the project's standing profile (no "
                            "launch; the first launch makes it from the base)")
    p.add_argument("--profile", default=DEFAULT_PROFILE)

    p = sub.add_parser("launch", parents=[common],
                       help="launch (or report) a profile's browser; a missing "
                            "profile is made from this machine's base profile")
    p.add_argument("--profile", required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--headless", action="store_true")
    mode.add_argument("--headed", action="store_true")
    p.add_argument("--minimized", action="store_true",
                   help="headed launch starts minimized (interactive-but-quiet)")
    p.add_argument("--url")
    p.add_argument("--color", help="#RRGGBB theme override (persisted)")
    p.add_argument("--ephemeral", action="store_true",
                   help="mark the profile disposable: deleted on stop / prune")
    p.add_argument("--fresh", action="store_true",
                   help="if the requested profile is already running, create "
                        "and launch an ephemeral sibling (<name>-2, ...)")
    p.add_argument("--clean", action="store_true",
                   help="a new profile starts empty instead of from the base "
                        "profile (for a test that needs an empty browser)")

    p = sub.add_parser("base",
                       help="this machine's base profile (where the owner is "
                            "signed in to Chrome): show, set or unset it")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--set", metavar="PROJECT/PROFILE",
                       help="record it (the profile folder must exist)")
    which.add_argument("--unset", action="store_true", help="clear it")

    p = sub.add_parser("from-base", parents=[common],
                       help="make a profile as a copy of the base profile "
                            "(exit 0 ready, 2 cannot, 3 exists without the "
                            "Chrome sign-in)")
    p.add_argument("--profile", required=True)
    p.add_argument("--replace", action="store_true",
                   help="renew a profile without the Chrome sign-in (the old "
                        "one is kept under replaced/)")
    p.add_argument("--check", action="store_true",
                   help="say what would happen, change nothing")
    p.add_argument("--color", help="#RRGGBB for the profile")

    p = sub.add_parser("stop", parents=[common],
                       help="gracefully close a profile's browser "
                            "(an ephemeral profile is deleted)")
    p.add_argument("--profile", required=True)

    for name in ("show", "hide"):
        p = sub.add_parser(name, parents=[common],
                           help=f"{name} the profile's window (CDP)")
        p.add_argument("--profile", required=True)

    p = sub.add_parser("clone", parents=[common],
                       help="slim-copy logins from an existing profile")
    p.add_argument("--from", dest="src", required=True,
                   help="profile name, <project>/<profile>, or a user-data dir path")
    p.add_argument("--to", dest="dst", required=True)
    p.add_argument("--color", help="#RRGGBB for the new profile")

    p = sub.add_parser("theme", parents=[common],
                       help="set theme color (browser must be closed)")
    p.add_argument("--profile", required=True)
    p.add_argument("--color", required=True)

    p = sub.add_parser("status", parents=[common],
                       help="list this project's profiles + liveness")
    p.add_argument("--json", action="store_true")
    p.add_argument("--all", action="store_true", help="every project's profiles")

    p = sub.add_parser("persist", parents=[common],
                       help="mark a profile long-lived (survives prune)")
    p.add_argument("--profile", required=True)
    p.add_argument("--forget", action="store_true", help="revert to ephemeral")

    p = sub.add_parser("prune", parents=[common],
                       help="remove stopped ephemeral profiles")
    p.add_argument("--all", action="store_true", help="across every project")

    p = sub.add_parser("remove", parents=[common],
                       help="delete a profile (must be stopped; default included)")
    p.add_argument("--profile", required=True)

    p = sub.add_parser("cdp-url", parents=[common],
                       help="print the profile's CDP attach endpoint")
    p.add_argument("--profile", required=True)

    p = sub.add_parser("icon",
                       help="build the dedicated app bundle (own Dock "
                            "icon/name for browserctl windows; macOS only)")
    src = p.add_mutually_exclusive_group()
    src.add_argument("--png", help="1024px PNG to convert into the icon")
    src.add_argument("--icns", help="ready-made .icns to use as-is")
    p.add_argument("--color", default="#6A1B9A",
                   help="fill for the generated icon (default Solaris purple)")
    p.add_argument("--name", default="Solaris Browser", help="app/Dock name")

    p = sub.add_parser("tabs", parents=[common], help="list open tabs")
    p.add_argument("--profile", required=True)

    p = sub.add_parser("navigate", parents=[common],
                       help="navigate a tab (or open a new one)")
    p.add_argument("--profile", required=True)
    p.add_argument("--url", required=True)
    p.add_argument("--tab", type=int)
    p.add_argument("--new-tab", action="store_true")

    p = sub.add_parser("snapshot", parents=[common],
                       help="save an aria snapshot (YAML)")
    p.add_argument("--profile", required=True)
    p.add_argument("--out", required=True,
                   help="output path (bare filenames land in "
                        "~/.solaris/browserctl/out/<project>/, never the CWD)")
    p.add_argument("--tab", type=int)

    p = sub.add_parser("screenshot", parents=[common], help="save a PNG screenshot")
    p.add_argument("--profile", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--tab", type=int)
    p.add_argument("--full-page", action="store_true")

    p = sub.add_parser("eval", parents=[common],
                       help="evaluate JS in the page; print JSON result")
    p.add_argument("--profile", required=True)
    p.add_argument("--js", required=True)
    p.add_argument("--tab", type=int)

    args = ap.parse_args(argv)
    project = resolve_project(getattr(args, "project", None))

    def resolve_out(raw: str) -> Path:
        p = Path(raw).expanduser()
        return p if p.is_absolute() else out_dir(project) / p

    if args.cmd == "init":
        info = init(project, sanitize_id(args.profile))
        print(f"{info['project']}/{info['profile']}: ready (port {info['port']})")
        return 0

    if args.cmd == "launch":
        try:
            info = launch(project, args.profile,
                          headless=args.headless and not args.headed,
                          minimized=args.minimized, url=args.url,
                          color=args.color, ephemeral=args.ephemeral,
                          fresh=args.fresh, clean=args.clean)
        except BaseProfileError as exc:
            print(f"{exc}\n(--clean starts an empty profile instead: only for "
                  "a test that needs an empty browser)", file=sys.stderr)
            return exc.code
        if info.get("note"):
            print(info["note"])
        verb = "already running" if info["already_running"] else "launched"
        eph = " (ephemeral)" if info.get("ephemeral") else ""
        print(f"{info['project']}/{info['profile']}: {verb} "
              f"({info.get('mode', '?')}){eph} - "
              f"port {info['port']} pid {info.get('pid')}")
        return 0

    if args.cmd == "stop":
        outcome = stop(project, args.profile)
        print(f"{project}/{args.profile}: {outcome}")
        return 1 if outcome == "failed" else 0

    if args.cmd in ("show", "hide"):
        set_window_state(project, args.profile,
                         "normal" if args.cmd == "show" else "minimized")
        print(f"{project}/{args.profile}: window "
              f"{'restored' if args.cmd == 'show' else 'minimized'}")
        return 0

    if args.cmd == "clone":
        dst_dir = clone(project, args.src, args.dst, color=args.color)
        port = load_state()["profiles"][key(project, args.dst)]["port"]
        print(f"cloned {args.src} -> {project}/{args.dst} ({dst_dir}) - port {port}")
        return 0

    if args.cmd == "base":
        if args.unset:
            old = set_base(None)
            print(f"base profile unset (was {old})" if old
                  else "no base profile was set")
            return 0
        if args.set:
            try:
                set_base(args.set)
            except (ValueError, FileNotFoundError) as exc:
                print(f"base: {exc}", file=sys.stderr)
                return 1
        base = get_base()
        if not base:
            print("no base profile is set on this machine (base --set "
                  "<project>/<profile> names the one where the owner is "
                  "signed in to Chrome)")
            return 0
        print(describe_base(base))
        if args.set and not signed_in(base_dir(base)):
            print("note: no Chrome account in it - new profiles cannot be "
                  "made from it until the owner signs in to Chrome there")
        return 0

    if args.cmd == "from-base":
        try:
            print(from_base(project, args.profile, replace=args.replace,
                            check=args.check, color=args.color))
        except BaseProfileError as exc:
            print(exc, file=sys.stderr)
            return exc.code
        return 0

    if args.cmd == "theme":
        entry = load_state()["profiles"].get(key(project, args.profile))
        if not profile_dir(project, args.profile).is_dir():
            print(f"{project}/{args.profile}: no such profile", file=sys.stderr)
            return 1
        if (entry and is_running(entry)) or \
                list(profile_dir(project, args.profile).glob("SingletonSocket")):
            print(f"{project}/{args.profile}: browser is running - stop it first",
                  file=sys.stderr)
            return 1
        write_theme(project, args.profile, args.color)
        if entry:
            def _recolor(state: dict) -> None:
                e = state["profiles"].get(key(project, args.profile))
                if e:
                    e["color"] = args.color
            mutate_state(_recolor)
        print(f"{project}/{args.profile}: theme set to {args.color}")
        return 0

    if args.cmd == "persist":
        set_persistent(project, args.profile, persistent=not args.forget)
        print(f"{project}/{args.profile}: "
              f"{'ephemeral' if args.forget else 'persistent'}")
        return 0

    if args.cmd == "prune":
        removed = prune(project, all_projects=args.all)
        print(f"pruned: {', '.join(removed) if removed else 'nothing'}")
        return 0

    if args.cmd == "remove":
        remove(project, args.profile)
        print(f"{project}/{args.profile}: removed")
        return 0

    if args.cmd == "status":
        rows = status(project, all_projects=args.all)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            scope = "all projects" if args.all else f"project {project}"
            if not rows:
                print(f"no profiles registered ({scope})")
            for r in rows:
                run = (f"RUNNING {r['mode']} pid {r['pid']}" if r["running"]
                       else "stopped")
                eph = " (ephemeral)" if r["ephemeral"] else ""
                print(f"{r['project'] + '/' + r['profile']:<32} "
                      f"port {r['port']}  {r['color'] or '-':<8} {run}{eph}")
        return 0

    if args.cmd == "cdp-url":
        print(cdp_url(args.profile, project))
        return 0

    if args.cmd == "icon":
        bundle = build_app_bundle(png=args.png, icns=args.icns,
                                  color=args.color, name=args.name)
        print(f"app bundle built: {bundle} - future chromium launches use it "
              "(relaunch running profiles to pick it up)")
        return 0

    if args.cmd == "tabs":
        for t in tabs(project, args.profile):
            print(f"[{t['tab']}] {t['title']!r} {t['url']}")
        return 0

    if args.cmd == "navigate":
        info = navigate(project, args.profile, args.url, tab=args.tab,
                        new_tab=args.new_tab)
        print(f"{info['title']!r} {info['url']}")
        return 0

    if args.cmd == "snapshot":
        print(snapshot(project, args.profile, resolve_out(args.out), tab=args.tab))
        return 0

    if args.cmd == "screenshot":
        print(screenshot(project, args.profile, resolve_out(args.out),
                         tab=args.tab, full_page=args.full_page))
        return 0

    if args.cmd == "eval":
        print(json.dumps(evaluate(project, args.profile, args.js, tab=args.tab),
                         indent=2, default=str))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
