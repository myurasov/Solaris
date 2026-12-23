# Copyright 2026 Mikhail Yurasov <me@yurasov.me>
# SPDX-License-Identifier: Apache-2.0

"""Per-file revisions + content hashing for Solaris (stdlib only).

Evolving framework files carry an integer **revision** marker, bumped +1 per edit. The **content hash**
excludes the marker, so a pure rev bump never changes the hash - only real content edits move it. Together
they drive sync/merge between the framework master copies and the materialized copies inside ai-packs,
independent of semantic versions (which are release-only; see version.py).

Marker by file type (placed at the top of the file):
  .md / .mdc : first line      ``_Rev. N_``  (with YAML frontmatter: right after the closing ---,
               so GitHub still renders the frontmatter as metadata instead of a broken rule+blob)
  .py / .sh  : first line      ``# rev. N`` (after the shebang when one is present)
  .js / .ts  : first line      ``// rev. N``
  .css       : first line      ``/* rev. N */``
  .json      : first field     ``"_rev": N``

Framework ledger: ``solaris/revisions.json`` (current rev+hash + short history per tracked framework file).
Each **plugin keeps its own** ledger at ``plugins/<name>/revisions.json`` (keys relative to the plugin) so the
rev history travels inside the plugin's own git repo - it is never recorded in the framework ledger. It tracks the
plugin's ``shared/`` files of the types .md, .py, .js, .sh and .css, and a .json file there only when it carries
the marker (JSON without one may be data a project edits, and is left alone).
ai-pack baseline: the ``revisions`` map in a project's ``<pack>/manifest.json`` ({rel: {rev, hash}} recorded
at last materialization) - the merge base for detecting external user edits. ``<pack>`` is the project's
ai-pack folder, whatever its name (pack.py finds it); rel keys carry that name (``aipack/README.md``), and
the templates' ``{{PACK}}`` placeholder renders to it. A pack renamed by hand may still hold ``ai/...`` keys:
they read as ``<pack>/...``, and ff / baseline write the real name.

Run::

    uv run -m solaris.tools.revs bump <file>...
    uv run -m solaris.tools.revs hash <file>
    uv run -m solaris.tools.revs status               # framework files edited without a rev bump
    uv run -m solaris.tools.revs ledger                # rebuild solaris/revisions.json + each plugin's ledger
    uv run -m solaris.tools.revs ledger --plugin <name>    # rebuild only plugins/<name>/revisions.json
    uv run -m solaris.tools.revs classify --dir <project>   # per materialized file: verdict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from solaris.tools import pack as P
from solaris.tools.fileio import write_text_atomic

REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_DIR = REPO_ROOT / "solaris" / "templates" / "ai-pack"
PLUGINS_DIR = REPO_ROOT / "plugins"
LEDGER_PATH = REPO_ROOT / "solaris" / "revisions.json"
# The primary persona: <pack>/<role>.agent.md, "engineer" unless the manifest's
# agents.primary renames it (solaris.tools.agents does the rename). Role briefs sit beside it as
# <pack>/<role>.agent.md; every persona shares the one <pack>/instructions.md.
DEFAULT_PRIMARY = "engineer"
ROLE_RE = re.compile(r"^[a-z][a-z0-9-]*$")

# Framework master files tracked in solaris/revisions.json. Plugins are deliberately NOT here: each plugin
# keeps its own plugins/<name>/revisions.json (see plugin_dirs / rebuild_plugin_ledger) so its rev ledger
# travels inside the plugin's own repo. (Other framework files evolve too, but they are not duplicated into
# projects, so they are versioned by git + semver rather than by revisions.)
FRAMEWORK_GLOBS = [
    "solaris/templates/ai-pack/AGENTS.md",
    "solaris/templates/ai-pack/ai/README.md",
    "solaris/templates/ai-pack/ai/engineer.agent.md",
    "solaris/templates/ai-pack/ai/rules/*.rule.md",
    "solaris/templates/ai-pack/ai/skills/*.skill.md",
    "solaris/templates/ai-pack/ai/info/*.md",
]
# Per plugin, relative to plugins/<name>/: everything under shared/ in a marker-capable format
# (md docs/skills/rules, py tools, js/sh/css assets) is revision-tracked in the plugin's own ledger.
PLUGIN_SHARED_GLOBS = [
    "shared/**/*.md", "shared/**/*.py", "shared/**/*.js", "shared/**/*.sh", "shared/**/*.css",
]
# A .json file under shared/ is tracked too, but only when it carries the marker (an integer "_rev" field): a
# template or a config the plugin ships. JSON without it stays untracked: it may be data a project edits.
PLUGIN_SHARED_JSON_GLOB = "shared/**/*.json"

_MD_RE = re.compile(r"^_Rev\.\s+(\d+)_\s*$")
_PY_RE = re.compile(r"^#\s*rev\.\s+(\d+)\s*$")
_JS_RE = re.compile(r"^//\s*rev\.\s+(\d+)\s*$")
_CSS_RE = re.compile(r"^/\*\s*rev\.\s+(\d+)\s*\*/\s*$")
# Marker regex per extension; hash-comment style (.py) is shared by .sh.
_RX_BY_EXT = {
    ".md": _MD_RE, ".mdc": _MD_RE, ".py": _PY_RE, ".sh": _PY_RE,
    ".js": _JS_RE, ".ts": _JS_RE, ".css": _CSS_RE,
}


def _ext(path: "str | Path") -> str:
    return Path(path).suffix.lower()


def _marker(ext: str, rev: int) -> str:
    if ext in (".md", ".mdc"):
        return f"_Rev. {rev}_"
    if ext in (".py", ".sh"):
        return f"# rev. {rev}"
    if ext in (".js", ".ts"):
        return f"// rev. {rev}"
    if ext == ".css":
        return f"/* rev. {rev} */"
    raise ValueError(f"no text marker for {ext}")


def read_rev(text: str, ext: str) -> "int | None":
    if ext == ".json":
        try:
            val = json.loads(text).get("_rev")
        except json.JSONDecodeError:
            return None
        return int(val) if isinstance(val, int) else None
    rx = _RX_BY_EXT.get(ext)
    if rx is None:
        return None
    for line in text.splitlines():
        m = rx.match(line)
        if m:
            return int(m.group(1))
    return None


def canonical(text: str, ext: str) -> str:
    """Content with the rev marker removed, normalized for stable hashing."""
    if ext == ".json":
        obj = json.loads(text)
        obj.pop("_rev", None)
        return json.dumps(obj, sort_keys=True, indent=2) + "\n"
    rx = _RX_BY_EXT.get(ext)
    lines = text.splitlines()
    if rx is not None:
        lines = [ln for ln in lines if not rx.match(ln)]
    # strip (not rstrip): removing a leading marker line must not leave a leading blank,
    # so the content hash is identical whether the marker is at the top or absent.
    return "\n".join(lines).strip("\n") + "\n"


def content_hash(text: str, ext: str) -> str:
    return hashlib.sha256(canonical(text, ext).encode("utf-8")).hexdigest()


def set_rev(text: str, ext: str, rev: int) -> str:
    if ext == ".json":
        obj = json.loads(text)
        obj.pop("_rev", None)
        return json.dumps({"_rev": rev, **obj}, indent=2) + "\n"  # _rev first
    body = canonical(text, ext).strip("\n")
    marker = _marker(ext, rev)
    if ext in (".py", ".sh") and body.startswith("#!"):
        # keep the shebang as the first line - the marker goes right under it
        first, _, rest = body.partition("\n")
        return f"{first}\n{marker}\n{rest}\n" if rest else f"{first}\n{marker}\n"
    if ext in (".md", ".mdc") and body.startswith("---\n"):
        # YAML frontmatter must stay the first bytes of the file or GitHub
        # renders it as a horizontal rule + text blob - place the marker
        # right after the closing --- instead of on line 1.
        m = re.search(r"\n---[ \t]*(?:\n|\Z)", body)
        if m:
            # The marker line sits snug under the closing --- (no surrounding
            # blank-line changes), so the canonical content hash is identical
            # to the marker-on-line-1 form. body lost its final newline to the
            # strip above; the file ends with one, like every other form.
            fm, rest = body[:m.end()].rstrip("\n"), body[m.end():]
            return f"{fm}\n{marker}\n{rest}\n" if rest else f"{fm}\n{marker}\n"
    return f"{marker}\n\n{body}\n"


def bump_text(text: str, ext: str) -> "tuple[str, int]":
    new_rev = (read_rev(text, ext) or 0) + 1
    return set_rev(text, ext, new_rev), new_rev


def bump_file(path: Path) -> int:
    ext = _ext(path)
    text = path.read_text(encoding="utf-8")
    new_text, new_rev = bump_text(text, ext)
    write_text_atomic(path, new_text)
    return new_rev


def file_rev_hash(path: Path) -> "tuple[int | None, str]":
    text = path.read_text(encoding="utf-8")
    ext = _ext(path)
    return read_rev(text, ext), content_hash(text, ext)


def iter_tracked(repo_root: Path = REPO_ROOT) -> list[Path]:
    """Framework master files tracked in solaris/revisions.json (plugins are tracked separately)."""
    out: list[Path] = []
    for pattern in FRAMEWORK_GLOBS:
        out.extend(sorted(repo_root.glob(pattern)))
    seen, uniq = set(), []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def plugin_dirs(repo_root: Path = REPO_ROOT) -> list[Path]:
    """Installed plugins (each plugins/<name>/ with a shared/ dir); each owns its revisions.json."""
    base = Path(repo_root) / "plugins"
    if not base.is_dir():
        return []
    return sorted(d for d in base.iterdir() if d.is_dir() and (d / "shared").is_dir())


def _json_marked(path: Path) -> bool:
    """True when a .json file carries the rev marker (an integer ``"_rev"`` field)."""
    try:
        return read_rev(path.read_text(encoding="utf-8"), ".json") is not None
    except (OSError, ValueError, AttributeError):   # unreadable, not UTF-8, or valid JSON that is no object
        return False


def iter_plugin_shared(plugin_dir: Path) -> list[Path]:
    """A plugin's revision-tracked shared files: PLUGIN_SHARED_GLOBS, plus each .json file that carries the
    marker. These are the files its ledger lists and the ones classify, ff and baseline handle in a project."""
    root = Path(plugin_dir)
    seen: set = set()
    for g in PLUGIN_SHARED_GLOBS:
        for p in root.glob(g):
            if "__pycache__" not in p.parts:
                seen.add(p)
    for p in root.glob(PLUGIN_SHARED_JSON_GLOB):
        if "__pycache__" not in p.parts and _json_marked(p):
            seen.add(p)
    return sorted(seen)


# ----------------------------------------------------------------- ledger

def load_ledger(path: Path = LEDGER_PATH) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"_comment": "Managed by solaris.tools.revs; do not edit by hand.", "schema_version": 1, "files": {}}


def _rebuild_files(existing: dict, items: "list[tuple[str, Path]]") -> dict:
    """A fresh files map for exactly `items`, carrying history forward per key and pruning stale keys."""
    out: dict = {}
    for rel, p in items:
        rev, h = file_rev_hash(p)
        rev = rev if rev is not None else 1
        history = list(existing.get(rel, {}).get("history", []))
        if not history or history[-1].get("hash") != h:
            history.append({"rev": rev, "hash": h})
        out[rel] = {"rev": rev, "hash": h, "history": history[-10:]}
    return out


def rebuild_ledger(repo_root: Path = REPO_ROOT, path: Path = LEDGER_PATH) -> dict:
    """Rebuild the framework ledger (solaris/revisions.json) - framework masters only, never plugins."""
    led = load_ledger(path)
    items = [(str(p.relative_to(repo_root)), p) for p in iter_tracked(repo_root)]
    led["files"] = _rebuild_files(led.get("files", {}), items)
    write_text_atomic(path, json.dumps(led, indent=2) + "\n")
    return led


def rebuild_plugin_ledger(plugin_dir: Path) -> dict:
    """Rebuild plugins/<name>/revisions.json from that plugin's shared/ tree (all marker-capable types)."""
    plugin_dir = Path(plugin_dir)
    path = plugin_dir / "revisions.json"
    led = load_ledger(path)
    items = [(str(p.relative_to(plugin_dir)), p) for p in iter_plugin_shared(plugin_dir)]
    led["files"] = _rebuild_files(led.get("files", {}), items)
    write_text_atomic(path, json.dumps(led, indent=2) + "\n")
    return led


def rebuild_all(repo_root: Path = REPO_ROOT) -> dict:
    """Rebuild the framework ledger and every plugin's own ledger."""
    led = rebuild_ledger(repo_root, Path(repo_root) / "solaris" / "revisions.json")
    for pd in plugin_dirs(repo_root):
        rebuild_plugin_ledger(pd)
    return led


def find_plugin(name: str, repo_root: Path = REPO_ROOT) -> Path:
    """The plugin folder plugins/<name>/ (a ``plugins/`` prefix and a trailing slash are fine); ValueError,
    naming the known plugins, when there is none."""
    clean = name.strip().rstrip("/")
    clean = clean[len("plugins/"):] if clean.startswith("plugins/") else clean
    dirs = {pd.name: pd for pd in plugin_dirs(repo_root)}
    if clean not in dirs:
        known = ", ".join(sorted(dirs)) or "none"
        raise ValueError(f"no plugin {name!r} (a plugins/<name>/ folder with shared/; known: {known})")
    return dirs[clean]


def _stale_against(items: "list[tuple[str, Path]]", led_files: dict, repo_root: Path) -> list[str]:
    out: list[str] = []
    for rel, p in items:
        rev, h = file_rev_hash(p)
        rec = led_files.get(rel)
        if rec and rec.get("hash") != h and rec.get("rev") == rev:
            out.append(str(p.relative_to(repo_root)))
    return out


def status(repo_root: Path = REPO_ROOT, path: Path = LEDGER_PATH) -> list[str]:
    """Tracked files (framework + each plugin) changed since their ledger without a rev bump."""
    stale: list[str] = []
    fw = load_ledger(path).get("files", {})
    stale += _stale_against([(str(p.relative_to(repo_root)), p) for p in iter_tracked(repo_root)], fw, repo_root)
    for pd in plugin_dirs(repo_root):
        pled = load_ledger(pd / "revisions.json").get("files", {})
        stale += _stale_against([(str(p.relative_to(pd)), p) for p in iter_plugin_shared(pd)], pled, repo_root)
    return stale


# ----------------------------------------------------------------- project classification

def _plugin_home(pack: Path, name: str) -> str:
    """A plugin's pack-side home relative to the pack: plugins/<name> (0.28.0+), or the legacy <name>
    for a pre-migration pack that still has <pack>/<name>/. Pack-owned dir names never count as a
    legacy overlay (a plugin named "rules" etc. would otherwise collide with the pack's own
    rules/)."""
    if (not (pack / "plugins" / name).is_dir()
            and name not in ("rules", "skills", "info", "plugins", ".memory")
            and (pack / name).is_dir()):
        return name
    return f"plugins/{name}"


def _link_ref(pack: Path, name: str) -> str:
    """A linked plugin's pack-side pointer file relative to the pack (legacy pre-0.28 location aware)."""
    if (not (pack / "plugins" / f"{name}.link.md").exists()
            and (pack / f"{name}.link.md").exists()):
        return f"{name}.link.md"
    return f"plugins/{name}.link.md"


def primary_role(manifest: dict) -> str:
    """The primary persona's role name (<pack>/<role>.agent.md): manifest agents.primary, default engineer."""
    agents = manifest.get("agents")
    if agents is None:
        agents = {}
    if not isinstance(agents, dict):
        raise ValueError('ai-pack manifest.json: "agents" must be an object like {"primary": "engineer"}')
    unknown = sorted(set(agents) - {"primary"})
    if unknown:
        raise ValueError(f"ai-pack manifest.json: unknown agents key(s) {', '.join(unknown)}; only 'primary' is defined")
    if "primary" not in agents:
        return DEFAULT_PRIMARY
    role = agents["primary"]   # present means set: an empty or null value is a mistake, not the default
    if not isinstance(role, str) or not ROLE_RE.match(role):
        raise ValueError(f"ai-pack manifest.json: agents.primary must match {ROLE_RE.pattern}, got {role!r}")
    return role


def _load_pack(project_dir: Path) -> "tuple[Path, dict]":
    """The project's pack folder and its manifest; pack.PackError when it has no pack or more than one."""
    pack = P.require_pack(project_dir)
    return pack, json.loads((pack / "manifest.json").read_text(encoding="utf-8"))


def _revisions(manifest: dict, pack: Path) -> dict:
    """The manifest's revisions map with legacy ai/... keys read as <pack>/... when the pack has another
    name (a pack renamed by hand keeps its old keys); a key under the real folder name wins."""
    revisions = manifest.get("revisions") or {}
    if pack.name == P.LEGACY:
        return revisions
    prefix = P.LEGACY + "/"
    out = {}
    for key, val in revisions.items():
        if not key.startswith(prefix):
            out[key] = val
        elif f"{pack.name}/{key[len(prefix):]}" not in revisions:
            out[f"{pack.name}/{key[len(prefix):]}"] = val
    return out


def _pack_or_default(project_dir: Path) -> Path:
    """The project's pack folder, or where a new one would go (pack.DEFAULT) when it has none yet; the
    render helpers use it so they work on any folder."""
    return P.find_pack(project_dir) or Path(project_dir) / P.DEFAULT


def materialized_map(project_dir: Path, template_dir: Path = TEMPLATE_DIR,
                     plugins_dir: Path = PLUGINS_DIR) -> list[tuple[Path, Path, str]]:
    """(master_path, project_path, rel_in_project) for every file the framework materializes into a project.
    The template keeps its pack in ai/; the project's copies land in its own pack folder, named in rel."""
    pack, manifest = _load_pack(project_dir)
    primary = primary_role(manifest)
    tpl = template_dir / "ai"
    pairs = [
        (template_dir / "AGENTS.md", project_dir / "AGENTS.md", "AGENTS.md"),
        # the engineer template is the primary persona, materialized under the project's chosen role name
        (tpl / "engineer.agent.md", pack / f"{primary}.agent.md", f"{pack.name}/{primary}.agent.md"),
    ]
    # The generated pack README (its {{PLUGINS}} renders from the manifest); optional so template
    # fixtures without one still classify.
    readme = tpl / "README.md"
    if readme.exists():
        pairs.append((readme, pack / "README.md", f"{pack.name}/README.md"))
    # Pack rules, skills, and info sync per file like the agent; instructions/spec stay seeded-only
    # (per-project content, never fast-forwarded).
    for sub, pattern in (("rules", "*.rule.md"), ("skills", "*.skill.md"), ("info", "*.md")):
        for f in sorted((tpl / sub).glob(pattern)):
            rel = f"{pack.name}/{sub}/{f.name}"
            pairs.append((f, project_dir / rel, rel))
    for entry in manifest.get("plugins") or []:
        if isinstance(entry, dict) and entry.get("mode") == "link":
            continue  # linked plugins are never materialized; nothing to track
        name = entry.get("name") if isinstance(entry, dict) else entry
        plugin_root = plugins_dir / name
        if (plugin_root / "shared").is_dir():
            base = f"{pack.name}/{_plugin_home(pack, name)}"
            for f in iter_plugin_shared(plugin_root):
                sub = f.relative_to(plugin_root / "shared")
                rel = f"{base}/{sub}"
                pairs.append((f, project_dir / rel, rel))
    return pairs


def _plugins_block(manifest: dict, project_dir: Path) -> str:
    """Markdown bullet list of the manifest's attached plugins (the {{PLUGINS}} placeholder)."""
    pack = _pack_or_default(project_dir)
    lines = []
    for entry in manifest.get("plugins") or []:
        if not isinstance(entry, dict):
            if entry:
                lines.append(f"- `{entry}`")
            continue
        name = entry.get("name")
        if not name:
            continue  # malformed entry; the README list just skips it
        if entry.get("mode") == "link":
            lines.append(f"- `{name}` - linked (always live from the local plugin "
                         f"source; see `{_link_ref(pack, name)}`)")
        else:
            ver = entry.get("version", "")
            ver_part = f" {ver}" if ver else ""
            lines.append(f"- `{name}`{ver_part} - copied into `{_plugin_home(pack, name)}/`")
    return "\n".join(lines) if lines else "- none attached yet"


def _description_block(manifest: dict) -> str:
    """The {{DESCRIPTION}} line: the manifest's one-line project description, pointing at the spec."""
    desc = (manifest.get("project", {}).get("description") or "").strip()
    if desc:
        return f"**The project:** {desc} The full picture lives in [`spec.md`](spec.md)."
    return "**The project:** see [`spec.md`](spec.md) for what it is and does."


def _workspaces_block(manifest: dict) -> str:
    """The {{WORKSPACES}} bullets: workspace folders from the manifest."""
    p = manifest.get("project", {})
    ws = [w for w in (p.get("workspaces") or []) if w]
    if not ws:
        if p.get("mode") == "embedded":
            return "- this repo itself (embedded mode: the code and the pack share the repo)"
        return "- `source/` - the default (and only) workspace"
    if "source" not in ws and p.get("mode") != "embedded":
        ws = ["source"] + ws
    return "\n".join(f"- `{w}/` - the default workspace" if w == "source" else f"- `{w}/`"
                     for w in ws)


def _agents_block(manifest: dict, project_dir: Path) -> str:
    """The {{AGENTS}} bullets: the primary persona plus every <pack>/<role>.agent.md role brief beside it."""
    primary = primary_role(manifest)
    lines = [f"- `{primary}` - the primary persona ([`{primary}.agent.md`]({primary}.agent.md)); drives every "
             "session"]
    pack = _pack_or_default(project_dir)
    if pack.is_dir():
        from solaris.tools import agents as A  # lazy: that module imports this one
        for f in sorted(pack.glob("*.agent.md")):
            if f.name == f"{primary}.agent.md":
                continue
            try:
                role = A.load_role(f, primary)
            except ValueError:
                lines.append(f"- `{f.name}` - INVALID brief (run `uv run -m solaris.tools.agents --check "
                             "--dir <project>` for the reason)")
                continue
            tier = f"{role.tier} tier, " if role.tier else ""
            lines.append(f"- `{role.name}` - {role.description} ({tier}{role.access}; "
                         f"[`{f.name}`]({f.name}))")
    return "\n".join(lines)


def _skill_triggers(path: Path) -> tuple[str, list[str]]:
    """Best-effort (name, triggers) from a skill file's YAML frontmatter (stdlib only, tolerant)."""
    name = path.name[:-len(".skill.md")] if path.name.endswith(".skill.md") else path.stem
    triggers: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return name, triggers
    if not lines or lines[0].strip() != "---":
        return name, triggers
    in_triggers = False
    for line in lines[1:]:
        s = line.strip()
        if s == "---":
            break
        if s.startswith("name:"):
            name = s.split(":", 1)[1].strip() or name
            in_triggers = False
        elif s.startswith("triggers:"):
            rest = s.split(":", 1)[1].strip()
            if rest:
                triggers += re.findall(r'"([^"]+)"', rest)
                in_triggers = False
            else:
                in_triggers = True
        elif in_triggers and s.startswith("- "):
            # list items may pack alternates as "a" / "b" / "c" - keep the first
            item = s[2:].strip().strip('"')
            if " / " in item:
                item = item.split(" / ")[0].strip().strip('"')
            if item:
                triggers.append(item)
        elif s:
            in_triggers = False
    return name, triggers


def _skills_block(manifest: dict, project_dir: Path, template_dir: Path = TEMPLATE_DIR,
                  plugins_dir: Path = PLUGINS_DIR) -> str:
    """Markdown menu of trigger-invoked skills (the {{SKILLS}} placeholder): pack + plugin skills."""
    def entry(path: Path, ref: str) -> str:
        name, triggers = _skill_triggers(path)
        trig = ", ".join(f'"{t}"' for t in triggers[:2])
        loc = f"`{ref}`" if ref.endswith(".link.md") else f"[`{ref}`]({ref})"
        return f"- **{name}** - {trig} ({loc})" if trig else f"- **{name}** ({loc})"

    pack = _pack_or_default(project_dir)
    lines: list[str] = []
    seen: set[str] = set()
    # pack skills: the template masters (always shipped) plus extra project-local ones
    for f in sorted((Path(template_dir) / "ai" / "skills").glob("*.skill.md")):
        rel = f"skills/{f.name}"
        proj_f = pack / rel
        lines.append(entry(proj_f if proj_f.exists() else f, rel))
        seen.add(rel)
    proj_skills = pack / "skills"
    if proj_skills.is_dir():
        for f in sorted(proj_skills.glob("*.skill.md")):
            rel = f"skills/{f.name}"
            if rel not in seen:
                lines.append(entry(f, rel))
                seen.add(rel)
    # plugin skills, read from the live plugin source (covers copied and linked installs)
    for pentry in manifest.get("plugins") or []:
        pname = pentry.get("name") if isinstance(pentry, dict) else pentry
        if not pname:
            continue
        linked = isinstance(pentry, dict) and pentry.get("mode") == "link"
        shared = Path(plugins_dir) / pname / "shared"
        if shared.is_dir():
            for f in sorted(shared.rglob("*.skill.md")):
                sub = f.relative_to(shared)
                ref = (_link_ref(pack, pname) if linked
                       else f"{_plugin_home(pack, pname)}/{sub}")
                lines.append(entry(f, ref))
    return "\n".join(lines) if lines else "- none yet"


def _placeholder_subs(manifest: dict, project_dir: Path) -> dict:
    """Template placeholders resolved from a project's manifest (the rev marker is not a placeholder)."""
    p = manifest.get("project", {})
    primary = primary_role(manifest)
    return {
        "{{SLUG}}": p.get("slug", ""), "{{NAME}}": p.get("name", ""),
        "{{TYPE}}": p.get("type", ""), "{{MODE}}": p.get("mode", ""),
        "{{PACK}}": _pack_or_default(project_dir).name,   # the project's pack folder name
        "{{FRAMEWORK_VERSION}}": str(manifest.get("framework_version", "")),
        "{{DATE}}": str(manifest.get("created", "")),
        "{{PRIMARY}}": primary, "{{PRIMARY_TITLE}}": primary.replace("-", " ").title(),
        "{{PLUGINS}}": _plugins_block(manifest, project_dir),
        "{{DESCRIPTION}}": _description_block(manifest),
        "{{WORKSPACES}}": _workspaces_block(manifest),
        "{{AGENTS}}": _agents_block(manifest, project_dir),
    }


PLUGIN_PLACEHOLDERS = ("{{PACK}}",)


def _subs_for(master: Path, subs: dict, plugins_dir: Path) -> dict:
    """The placeholders to fill in one master: all of them in a framework template, only ``{{PACK}}`` in a plugin's
    shared file, whose other ``{{...}}`` names are the plugin's own (a job template's ``{{SLUG}}`` stays as written)."""
    if Path(master).is_relative_to(Path(plugins_dir)):
        return {k: subs[k] for k in PLUGIN_PLACEHOLDERS if k in subs}
    return subs


def _render_master(master: Path, subs: dict) -> str:
    """Master content with template placeholders substituted (no-op for files without placeholders)."""
    text = master.read_text(encoding="utf-8")
    for k, v in subs.items():
        text = text.replace(k, v)
    return text


def classify(project_dir: Path, template_dir: Path = TEMPLATE_DIR,
             plugins_dir: Path = PLUGINS_DIR) -> list[dict]:
    """Per materialized file, a verdict: in-sync / fast-forward / merge-up / conflict / missing. Each
    master is compared as rendered for this project (placeholders filled), so a rendered copy can be in-sync."""
    pack, manifest = _load_pack(project_dir)
    baseline = _revisions(manifest, pack)
    subs = _placeholder_subs(manifest, project_dir)
    subs["{{SKILLS}}"] = _skills_block(manifest, project_dir, template_dir, plugins_dir)
    rows: list[dict] = []
    for master, proj, rel in materialized_map(project_dir, template_dir, plugins_dir):
        if master.exists():
            mtext = _render_master(master, _subs_for(master, subs, plugins_dir))
            mext = _ext(master)
            mrev, mhash = read_rev(mtext, mext), content_hash(mtext, mext)
        else:
            mrev, mhash = None, None
        base = baseline.get(rel, {})
        if not proj.exists():
            verdict = "missing"
            prev, phash = None, None
        else:
            prev, phash = file_rev_hash(proj)
            if phash == mhash:
                verdict = "in-sync"
            elif prev is not None and mrev is not None and prev > mrev:
                # user advanced past master - never auto-overwrite, even when the baseline
                # matches (a customized-then-baselined file would otherwise "fast-forward"
                # backwards onto the older master and lose the customization)
                verdict = "merge-up"
            elif base and phash == base.get("hash"):
                verdict = "fast-forward"          # user untouched; master advanced
            else:
                verdict = "conflict"              # both changed (or no base)
        rows.append({"rel": rel, "verdict": verdict, "master_rev": mrev, "proj_rev": prev,
                     "base_rev": base.get("rev")})
    return rows


def record_baseline(project_dir: Path, template_dir: Path = TEMPLATE_DIR,
                    plugins_dir: Path = PLUGINS_DIR) -> dict:
    """Record each present materialized file's current rev+hash into <pack>/manifest.json -> revisions."""
    project_dir = Path(project_dir)
    pack, manifest = _load_pack(project_dir)
    baseline: dict = {}
    for _master, proj, rel in materialized_map(project_dir, template_dir, plugins_dir):
        if proj.exists():
            rev, h = file_rev_hash(proj)
            baseline[rel] = {"rev": rev, "hash": h}
    manifest["revisions"] = baseline
    write_text_atomic(pack / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return baseline


def fast_forward(project_dir: Path, template_dir: Path = TEMPLATE_DIR,
                 plugins_dir: Path = PLUGINS_DIR) -> dict:
    """Apply safe verdicts (missing/fast-forward copied from master; in-sync reconciled); skip merges."""
    project_dir = Path(project_dir)
    verdicts = {r["rel"]: r["verdict"] for r in classify(project_dir, template_dir, plugins_dir)}
    pack, manifest = _load_pack(project_dir)
    revisions = manifest["revisions"] = _revisions(manifest, pack)   # legacy keys move to the real name
    subs = _placeholder_subs(manifest, project_dir)
    subs["{{SKILLS}}"] = _skills_block(manifest, project_dir, template_dir, plugins_dir)
    applied, skipped = [], []
    for master, proj, rel in materialized_map(project_dir, template_dir, plugins_dir):
        v = verdicts.get(rel)
        if v in ("missing", "fast-forward", "in-sync"):
            mtext = _render_master(master, _subs_for(master, subs, plugins_dir))
            mext = _ext(master)
            if v in ("missing", "fast-forward"):
                proj.parent.mkdir(parents=True, exist_ok=True)
                write_text_atomic(proj, mtext)
            revisions[rel] = {"rev": read_rev(mtext, mext), "hash": content_hash(mtext, mext)}
            applied.append((rel, v))
        elif v in ("merge-up", "conflict"):
            skipped.append((rel, v))
    write_text_atomic(pack / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return {"applied": applied, "skipped": skipped}


# ----------------------------------------------------------------- CLI

def _cmd_bump(args):
    for f in args.files:
        print(f"{f}: rev {bump_file(Path(f))}")
    return 0


def _cmd_hash(args):
    p = Path(args.file)
    rev, h = file_rev_hash(p)
    print(f"rev={rev} hash={h}")
    return 0


def _cmd_status(args):
    stale = status()
    if stale:
        print("revs: content changed without a rev bump (run `revs bump <file>`):")
        for rel in stale:
            print(f"  {rel}")
        return 1
    n = len(iter_tracked()) + sum(len(iter_plugin_shared(pd)) for pd in plugin_dirs())
    print(f"revs: {n} tracked file(s) consistent with their ledgers")
    return 0


def _cmd_ledger(args):
    root = REPO_ROOT  # read at call time, so tests can point it at a temporary tree
    if args.plugin:
        # Resolve every name first: an unknown one fails before any ledger is written.
        dirs = [find_plugin(name, root) for name in args.plugin]
        for pd in dict.fromkeys(dirs):
            led = rebuild_plugin_ledger(pd)
            print(f"revs: plugins/{pd.name}/revisions.json rebuilt for {len(led['files'])} file(s); "
                  "no other ledger touched")
        return 0
    led = rebuild_all(root)
    plugs = plugin_dirs(root)
    print(f"revs: framework ledger rebuilt for {len(led['files'])} file(s); "
          f"{len(plugs)} plugin ledger(s) -> plugins/<name>/revisions.json")
    return 0


def _cmd_classify(args):
    rows = classify(Path(args.dir))
    rc = 0
    for r in rows:
        if r["verdict"] not in ("in-sync",):
            rc = 1
        print(f"{r['verdict']:<13} {r['rel']}  (master rev {r['master_rev']}, project rev {r['proj_rev']}, base {r['base_rev']})")
    return rc


def _cmd_baseline(args):
    b = record_baseline(Path(args.dir))
    print(f"revs: recorded baseline for {len(b)} file(s) in {P.require_pack(Path(args.dir)) / 'manifest.json'}")
    return 0


def _cmd_ff(args):
    res = fast_forward(Path(args.dir))
    print(f"revs: applied {len(res['applied'])} file(s)")
    for rel, v in res["applied"]:
        print(f"  {v:<12} {rel}")
    if res["skipped"]:
        print("revs: needs manual merge (update-project / import-plugin):")
        for rel, v in res["skipped"]:
            print(f"  {v:<12} {rel}")
    return 1 if res["skipped"] else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="solaris.tools.revs", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("bump", help="increment the rev marker in one or more files")
    sp.add_argument("files", nargs="+")
    sp.set_defaults(func=_cmd_bump)

    sp = sub.add_parser("hash", help="print a file's rev + content hash (rev excluded)")
    sp.add_argument("file")
    sp.set_defaults(func=_cmd_hash)

    sub.add_parser("status", help="framework files changed without a rev bump").set_defaults(func=_cmd_status)
    sp = sub.add_parser("ledger", help="rebuild solaris/revisions.json and every plugin's revisions.json")
    sp.add_argument("--plugin", action="append", metavar="NAME",
                    help="rebuild only plugins/NAME/revisions.json (repeatable); no other ledger is touched")
    sp.set_defaults(func=_cmd_ledger)

    sp = sub.add_parser("classify", help="per materialized file verdict for a project")
    sp.add_argument("--dir", required=True)
    sp.set_defaults(func=_cmd_classify)

    sp = sub.add_parser("baseline", help="record per-file rev+hash baseline into <pack>/manifest.json")
    sp.add_argument("--dir", required=True)
    sp.set_defaults(func=_cmd_baseline)

    sp = sub.add_parser("ff", help="apply in-sync/fast-forward/missing files; report merges needed")
    sp.add_argument("--dir", required=True)
    sp.set_defaults(func=_cmd_ff)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, P.PackError) as exc:   # user input (bad manifest, no single pack): clean error, no traceback
        print(f"revs: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
