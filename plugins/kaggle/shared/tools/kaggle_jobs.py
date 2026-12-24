# rev. 6

"""kaggle_jobs: the project's autocode jobs, kept as files in the pack.

An autocode job (a fresh session that runs a prompt, on a trigger or when an agent starts it: an outside review,
say) is defined on the autocode server. This tool keeps each definition as a file in the pack as well, so a change
starts from a saved copy and a lost definition can be set again.

    python3 <plugin-dir>/tools/kaggle_jobs.py list [--json]              the pack's files against the server's jobs
    python3 <plugin-dir>/tools/kaggle_jobs.py backup [NAME ...]          write the server's definitions into the pack
    python3 <plugin-dir>/tools/kaggle_jobs.py apply NAME ...             set the pack's definitions on the server
    python3 <plugin-dir>/tools/kaggle_jobs.py show NAME [--tool]         print one definition, or the agent's tool call
    python3 <plugin-dir>/tools/kaggle_jobs.py new NAME --template T [--set KEY=VALUE ...] [--force]

  --root DIR       the project root (default: found from the working directory)
  --autocode PATH  the autocode command (default: autocode on PATH, else ~/.autocode/bin/autocode)

A job file, <pack>/jobs/<file>.json, holds one definition with the fields of autocode's job:

    {"name": "<the job's name on the server>", "host": "<its host>", "model": "<provider/model>",
     "variant": "<variant>", "prompt": "<what each run is told>", "trigger": "<every 1h | at 09:00 | cron ... |
     fire-only>", "to": "<who gets the results>", "description": "<what it does>", "timeout": "<1h>",
     "run_usd": <the most a run may spend>, "keep_session": <true to keep each run's session>}

and, when the job runs as an OpenCode agent of its own, "opencode_agent"; and "max_runs", how many of the job's
runs may work at the same time (a whole number; left out, one; autocode 1.6.0 or later). A job set again without
"max_runs" has one run at a time again, so the file is where the number is kept. A field whose name starts with
_ is a note and is ignored. Text in {{BRACES}} is a placeholder of a template: a file that still has one is never
applied.

list    compares each file with the server's job of the same name (a file whose name has no colon also matches
        the one job of this project that ends with :<name>, as an agent's own jobs are named <agent ID>:<name>):
        same, differs (the fields named), pack only, or server only (a job that runs in this project's folder and
        has no file). A field the file leaves empty is not compared: the server chose it. It reads `autocode job
        list --json`. Where that command is not available (an agent's shell, no autocode) it lists the files
        alone and says so. It also checks that each file's job starts from an agent file: its prompt begins
        with "Act as <pack>/jobs/<agent>.agent.md", so a run reads its role from that file. A file whose prompt
        begins otherwise is marked "no agent file", and one whose agent file is not in the pack "agent file
        missing" (--json: "agent" and "agent_file"). A job made from plan-review (an outside reviewer, who must
        not read the team's files) is the one kind that starts from no agent file.
backup  writes the server's definition of each job named, or with no name of every job that runs in this
        project's folder, to <pack>/jobs/<file>.json: the file that already holds that job, else the part of the
        name after the last colon. NAME is the job's full name or that last part. The file is written whole (a
        temp file, then a rename).
apply   sets each file named (by file name, or by the job's name) on the server with `autocode job set NAME
        --host ... --model ... [--variant ...] --prompt ... --trigger ... [--to ...] [--description ...]
        [--timeout ...] [--run-usd ...] [--keep-session] [--agent ...] [--max-runs ...]`, then reads the job back and
        compares.
        This changes the server: it is the owner's step.
show    prints the file's definition. With --tool it prints, as one JSON object, the arguments of the agent's
        own call `autocode_me action=job_set` (job: the name's part after the last colon; the server names the
        job <agent ID>:<job>; run_usd is required there). The call names the variant, the OpenCode agent,
        keep_session and max_runs every time ("default", "default", false and 1 where the file names none),
        because the agent's job_set on a job that exists changes only the settings it is given. The other
        empty fields are left out: a "to", a timeout or a description that the file leaves out stays as the
        server has it, and list does not compare it; the four that are always named it does compare. apply
        goes through the owner's command line, which replaces the whole job. It needs autocode 1.6.7 or later.
new     writes <pack>/jobs/NAME.json from a template of the plugin (the jobs/ folder beside tools/), with each
        {{KEY}} replaced by --set KEY=VALUE (KEY= sets it empty). The templates: plan-review, an outside review
        as a job on the reviewer's own model; and one for each job of the standard set, whose runs act as a job
        agent of the pack: build-large and build-small (the agent build), runner, research, review,
        experiment-pdf and plan-pdf (the agent reports), dashboard. Filled in when not set, where the template
        has the placeholder: {{PROJECT_DIR}} the project folder, {{PACK}} the ai-pack folder's name, {{TOOLS}}
        the folder this tool is in (relative to the project when inside it, as a copied plugin's is; the full
        path of a linked plugin's), {{ZONE}} the pack's "owner.timezone" when that is set, {{MODEL}} and
        {{VARIANT}} from the entry for NAME in the pack's "kaggle.job_models" ({"<a job's short name, or a
        pattern with *>": "<provider/model>" or "<provider/model#variant>", ...}: the entry of that very name,
        else the first whose pattern matches it), and, with --set REVIEWER=<name>, {{REVIEW_MODEL}} and
        {{REVIEW_VARIANT}} from that reviewer's entry in the pack's "kaggle.review.pool" ({"<name>":
        {"model": "<provider/model>", "variant": "<variant>"}, ...}). A setting's variant goes only with the
        setting's model: with another model set by hand, set its variant by hand too. A model that is known
        with no variant named gets an empty variant; with no model known, both stay open. A "kaggle.job_models"
        that is not such an object is not used here: the hourly pass reports it. Only --set fills {{COMPETITION}}, the
        competition's slug, and {{RUN_USD}}, the most a run may spend: a number above zero, which the file
        holds as a number. The plugin names no model and no cap: both are the owner's and the master's choice.
        A pack setting is read from <pack>/.memory/config.json, else <pack>/defaults.json. It names the
        placeholders still open, and the agent file the new job starts from when that is not in the pack. An
        existing file is kept unless --force.

backup and apply need the owner's autocode CLI. A script in an agent's shell can call only `autocode me`, `fire
me` and `send`, so there both stop with exit 3 and say so: the owner runs them in a terminal, or the agent sets
its own job with the autocode_me tool from `show NAME --tool`.

Exit codes: 0 done, 1 the autocode command failed or a job read back differs from its file, 2 bad usage or a bad
job file (unknown name, not JSON, a required field missing, a placeholder left), 3 the owner's CLI is needed.
Stdlib only.
"""

import argparse
import fnmatch
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = "kaggle_jobs"
EXIT_FAILED, EXIT_USAGE, EXIT_OWNER = 1, 2, 3
# a job file's fields, in the order they are written; the first five are needed to set a job
FIELDS = ("name", "host", "model", "variant", "prompt", "trigger", "to", "description", "timeout", "run_usd",
          "keep_session")
REQUIRED = ("name", "host", "model", "prompt", "trigger")
OPTIONAL = ("opencode_agent", "max_runs")
COMPARED = tuple(f for f in FIELDS + OPTIONAL if f != "name")
FILE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
JOB_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")
PLACEHOLDER_RE = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")
# how a job's prompt starts when its runs act as a job agent; %s is the pack folder's name, the group the agent's
AGENT_START = r"\s*Act as `?%s/jobs/([A-Za-z0-9._-]+)\.agent\.md(?![A-Za-z0-9_-])"
JOB_MODELS = "kaggle.job_models"
# what a set from the file always decides, also where the file names none: the effort, the OpenCode agent, whether
# the runs' sessions are kept, and the runs at a time
ALWAYS_SET = ("variant", "opencode_agent", "keep_session", "max_runs")
AGENT_SHELL = "agent's shell"
OWNER_HELP = ("needs the owner's autocode CLI: a script in an agent's shell can call only `autocode me`, `fire me` "
              "and `send`. The owner runs it in a terminal; an agent sets its own job with the autocode_me tool "
              "(`kaggle_jobs.py show NAME --tool` prints the arguments)")


class Stop(Exception):
    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class NoServer(Exception):
    """The server's jobs cannot be read here: in an agent's shell (owner), or for another reason."""

    def __init__(self, text, owner=False):
        super().__init__(text)
        self.owner = owner


# ---- the project and its pack

def is_pack(d):
    # an ai-pack manifest carries framework_version and a project object; a plugin's has neither
    try:
        m = json.loads((Path(d) / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(m, dict) and "framework_version" in m and isinstance(m.get("project"), dict)


def pack_of(d):
    """The ai-pack folder of d: its one direct child folder holding an ai-pack manifest.json, else None."""
    try:
        packs = sorted(c for c in Path(d).iterdir() if not c.name.startswith(".") and is_pack(c))
    except OSError:
        return None
    if len(packs) > 1:
        raise Stop(EXIT_USAGE, f"{d}: more than one ai-pack ({', '.join(p.name for p in packs)})")
    return packs[0] if packs else None


def walk_up(d):
    """d and the folders above it, stopping before the home folder, any folder above it, or /."""
    home = Path(os.path.expanduser("~"))
    homes = (home, home.resolve()) if home.is_absolute() else ()
    chain = []
    for f in (d, *d.parents):
        if f.parent == f or any(f == h or f in h.parents for h in homes):
            break
        chain.append(f)
    return chain


def find_root(start=None):
    """The project root (a folder with an ai-pack) at or above start, else a copied overlay's project, else None."""
    for d in walk_up(Path(start or os.getcwd()).resolve()):
        if pack_of(d):
            return d
    if start:
        return None
    # a copied overlay sits at <project>/<pack>/plugins/kaggle/tools/kaggle_jobs.py
    up = Path(__file__).resolve().parents
    if len(up) > 4 and up[2].name == "plugins" and walk_up(up[4]) and is_pack(up[3]) and pack_of(up[4]) == up[3]:
        return up[4]
    return None


def pack_setting(pack, key):
    """A pack setting: <pack>/.memory/config.json wins over <pack>/defaults.json; None where neither sets it."""
    for f in (pack / ".memory" / "config.json", pack / "defaults.json"):
        try:
            cfg = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(cfg, dict) and key in cfg:
            return cfg[key]
    return None


def write_atomic(path, text):
    """Write a file whole: a temp file beside it, then a rename."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


# ---- a definition, in one form whatever its source

def blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def number(v):
    """A dollar cap as a number; None when there is none."""
    if blank(v) or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return v
    return int(n) if n == int(n) else n


def runs(v):
    """A job's runs at a time ("max_runs") as a whole number; None where none is named. What is no whole number is
    given back as it is, for checked to refuse."""
    if blank(v):
        return None
    if isinstance(v, bool):
        return v
    try:
        n = float(v)
    except (TypeError, ValueError):
        return v
    return int(n) if n == int(n) else v


def definition(job):
    """A job as a job file holds it: the fields in order, empty ones as "", the cap as a number."""
    out = {}
    for f in FIELDS + OPTIONAL:
        v = job.get(f)
        if f == "keep_session":
            # the server speaks of the opposite: delete_session, true unless the job keeps its sessions
            v = bool(v) if "keep_session" in job else not job.get("delete_session", True)
        elif f == "run_usd":
            v = number(v)
        elif f == "opencode_agent":
            v = v if not blank(v) else job.get("agent")
            if blank(v):
                continue
        elif f == "max_runs":
            # one run at a time is the server's default: it is left out, as a file that names none leaves it out
            v = runs(v)
            if v is None or (v == 1 and not isinstance(v, bool)):
                continue
        elif blank(v):
            v = ""
        out[f] = v
    return out


def differences(job, other, exact=False):
    """The fields in which a job file differs from another definition. A field the file leaves empty is not
    compared unless exact: it leaves the choice to the server. The four that every set names (ALWAYS_SET) are
    compared also when the file names none: setting the job from the file takes them away."""
    a, b = definition(job), definition(other)
    return [f for f in COMPARED if a.get(f) != b.get(f) and (exact or f in ALWAYS_SET or not blank(a.get(f)))]


def placeholders(job):
    """{placeholder: [fields]} still open in a definition."""
    found = {}
    for f, v in job.items():
        for key in PLACEHOLDER_RE.findall(v) if isinstance(v, str) else ():
            found.setdefault(key, []).append(f)
    return found


def short(name):
    return str(name).rsplit(":", 1)[-1]


# ---- the pack's files

def jobs_dir(pack):
    return pack / "jobs"


def agent_of(job, pack):
    """The job agent a job starts from: the name in "Act as <pack>/jobs/<name>.agent.md" at the start of its prompt
    (white space may come first, and a backtick may open the path), else None."""
    prompt = job.get("prompt")
    m = re.match(AGENT_START % re.escape(pack.name), prompt) if isinstance(prompt, str) else None
    return m[1] if m else None


def agent_file(pack, agent):
    return jobs_dir(pack) / f"{agent}.agent.md"


def read_file(path):
    try:
        job = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise Stop(EXIT_USAGE, f"cannot read {path}: {e.strerror or type(e).__name__}") from None
    except ValueError as e:
        raise Stop(EXIT_USAGE, f"{path} is not JSON ({e})") from None
    if not isinstance(job, dict):
        raise Stop(EXIT_USAGE, f"{path} is not a JSON object")
    return {k: v for k, v in job.items() if not str(k).startswith("_")}


def pack_files(pack):
    """{file name without .json: definition} of the pack's job files; a file that cannot be read stops the run."""
    d = jobs_dir(pack)
    return {p.stem: definition(read_file(p)) for p in sorted(d.glob("*.json"))} if d.is_dir() else {}


def write_file(path, job):
    write_atomic(path, json.dumps(definition(job), indent=1, ensure_ascii=False) + "\n")


def find_file(files, name):
    """The file a NAME argument means: by file name, else by the job's name, else by the name's last part."""
    if name in files:
        return name
    for test in (lambda j: j["name"] == name, lambda j: short(j["name"]) == name):
        hits = [stem for stem, job in files.items() if test(job)]
        if len(hits) == 1:
            return hits[0]
        if hits:
            raise Stop(EXIT_USAGE, f"{name} names more than one job file: {', '.join(hits)}")
    raise Stop(EXIT_USAGE, f"no job file for {name} (the pack has: {', '.join(files) or 'none'})")


# ---- the server's jobs

def find_autocode(given):
    path = given or shutil.which("autocode") or os.path.expanduser("~/.autocode/bin/autocode")
    if not Path(path).is_file():
        raise NoServer(f"the autocode command is not there: {path} (pass --autocode)")
    return str(path)


def autocode(cmd, *args):
    try:
        p = subprocess.run([cmd, *args], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=120)
    except subprocess.TimeoutExpired:
        return 124, "", "timed out after 120 s"
    except OSError as e:
        return 126, "", f"cannot run {cmd}: {e.strerror or type(e).__name__}"
    return p.returncode, p.stdout, p.stderr


def tail(text, n=300):
    return " ".join(str(text or "").strip()[-n:].split()) or "no output"


def server_jobs(given):
    """{name: job} of every job on the server, from `autocode job list --json`."""
    cmd = find_autocode(given)
    code, out, err = autocode(cmd, "job", "list", "--json")
    if code != 0:
        if AGENT_SHELL in out + err:
            raise NoServer("this is an agent's shell: its autocode CLI has only me, fire and send", owner=True)
        raise NoServer(f"`autocode job list --json` failed (exit {code}): {tail(err or out)}")
    try:
        data = json.loads(out[min(i for i in (out.find("["), out.find("{")) if i >= 0):])
    except ValueError:
        raise NoServer("`autocode job list --json` gave no JSON") from None
    if isinstance(data, dict):
        data = data["jobs"] if isinstance(data.get("jobs"), list) else [
            {"name": k, **v} for k, v in data.items() if isinstance(v, dict)]
    return {str(j["name"]): j for j in data if isinstance(j, dict) and j.get("name")}


def here(job, root):
    """Whether a server job runs in this project's folder."""
    d = job.get("directory")
    try:
        return bool(d) and Path(str(d)).resolve() == root
    except OSError:
        return False


def match(name, jobs, root):
    """The server job a pack file's name means: the same name, else the one job of this project ending :<name>."""
    if name in jobs:
        return name
    if ":" not in name:
        hits = [n for n, j in jobs.items() if n.endswith(f":{name}") and here(j, root)]
        if len(hits) == 1:
            return hits[0]
    return None


def owner_only(what, e):
    if e.owner:
        raise Stop(EXIT_OWNER, f"{what} {OWNER_HELP}")
    raise Stop(EXIT_FAILED, f"{what} cannot read the server's jobs: {e}")


# ---- the commands

def cmd_list(a, root, pack):
    files = pack_files(pack)
    try:
        jobs, note = server_jobs(a.autocode), None
    except NoServer as e:
        jobs, note = None, str(e)
    rows, seen = [], set()
    for stem, job in files.items():
        agent = agent_of(job, pack)
        row = {"file": stem, "name": job["name"], "state": "not compared", "differs": [], "trigger": job["trigger"],
               "next": None, "last_run": None, "agent": agent,
               "agent_file": agent_file(pack, agent).is_file() if agent else None}
        open_keys = sorted(placeholders(job))
        if jobs is not None:
            on = match(job["name"], jobs, root)
            if on is None:
                row["state"] = "pack only"
            else:
                seen.add(on)
                row["differs"] = differences(job, jobs[on])
                row["state"] = "differs" if row["differs"] else "same"
                row.update(name=on, next=jobs[on].get("next"),
                           last_run=(jobs[on].get("last_run") or {}).get("state"))
        if open_keys:
            row["placeholders"] = open_keys
        rows.append(row)
    for name, job in sorted((jobs or {}).items()):
        if name not in seen and here(job, root):
            rows.append({"file": None, "name": name, "state": "server only", "differs": [],
                         "trigger": job.get("trigger"), "next": job.get("next"),
                         "last_run": (job.get("last_run") or {}).get("state")})
    where = f"{pack.name}/jobs"
    if a.json:
        print(json.dumps({"pack": where, "server": "read" if jobs is not None else f"not read: {note}",
                          "jobs": rows}, indent=1))
        return 0
    if jobs is None:
        print(f"{len(files)} job file(s) in {where}; the server's jobs were not read: {note}")
    else:
        print(f"{len(files)} job file(s) in {where}; {sum(here(j, root) for j in jobs.values())} job(s) on the "
              "server run in this project's folder")
    width = max([len(r["file"] or "-") for r in rows] + [4])
    for r in rows:
        state = r["state"] + (f": {', '.join(r['differs'])}" if r["differs"] else "")
        if r.get("placeholders"):
            state += f"; placeholders left: {', '.join(r['placeholders'])}"
        # a job file's runs read their role from an agent file: only what is wrong with that is said
        if r["file"] and not r["agent"]:
            state += f'; no agent file (its prompt does not start with "Act as {where}/<name>.agent.md")'
        elif r["file"] and not r["agent_file"]:
            state += f"; agent file missing: {where}/{r['agent']}.agent.md"
        if r["state"] == "server only":
            state += f" (kaggle_jobs.py backup {short(r['name'])})"
        more = "".join(f"; {k.replace('_', ' ')} {r[k]}" for k in ("trigger", "next", "last_run") if r[k])
        print(f"{r['file'] or '-':<{width}}  {r['name']}  {state}{more}")
    return 0


def cmd_backup(a, root, pack):
    try:
        jobs = server_jobs(a.autocode)
    except NoServer as e:
        owner_only("backup", e)
    mine = {n: j for n, j in jobs.items() if here(j, root)}
    names = []
    for want in a.names:
        hits = [want] if want in jobs else [n for n in mine if short(n) == want] or [
            n for n in jobs if short(n) == want]
        if len(hits) != 1:
            raise Stop(EXIT_USAGE, f"{want} names more than one job: {', '.join(sorted(hits))}" if hits else
                       f"no job {want} on the server (this project's: {', '.join(sorted(mine)) or 'none'})")
        names.append(hits[0])
    names = list(dict.fromkeys(names)) if a.names else sorted(mine)
    if not names:
        print("backup: no job on the server runs in this project's folder; nothing written")
        return 0
    files = pack_files(pack)
    for name in names:
        new = definition(jobs[name])
        held = [stem for stem, job in files.items() if job["name"] == name or match(job["name"], jobs, root) == name]
        stem = held[0] if held else short(name)
        if not held and (stem in files or not FILE_RE.fullmatch(stem)):
            # that file holds another job: take the whole name
            stem = re.sub(r"[^A-Za-z0-9._-]+", ".", name).strip(".")
        path = jobs_dir(pack) / f"{stem}.json"
        was = differences(files[stem], new, exact=True) if stem in files else None
        if stem in files and not was and files[stem]["name"] == name:
            print(f"backup: {name} -> {path.relative_to(root)} (unchanged)")
            continue
        write_file(path, new)
        files[stem] = new
        print(f"backup: {name} -> {path.relative_to(root)} "
              + (f"(updated: {', '.join(was) or 'name'})" if was is not None else "(written)"))
    return 0


def checked(stem, job, path):
    """A definition that may be set: complete, and no placeholder left."""
    missing = [f for f in REQUIRED if blank(job.get(f))]
    if missing:
        raise Stop(EXIT_USAGE, f"{path} lacks {', '.join(missing)}")
    if not JOB_RE.fullmatch(job["name"]):
        raise Stop(EXIT_USAGE, f"{path}: not a job name: {job['name']!r}")
    left = placeholders(job)
    if left:
        raise Stop(EXIT_USAGE, f"{path} still has placeholders: "
                   + "; ".join(f"{{{{{k}}}}} ({', '.join(v)})" for k, v in sorted(left.items())))
    n = runs(job.get("max_runs"))
    if n is not None and (isinstance(n, bool) or not isinstance(n, int) or n < 1):
        raise Stop(EXIT_USAGE, f"{path}: max_runs is how many runs may work at the same time, a whole number of 1 "
                   f"or more: {job.get('max_runs')!r}")
    return job


def set_args(job):
    """The arguments of `autocode job set` for one definition."""
    args = ["job", "set", job["name"], "--host", job["host"], "--model", job["model"]]
    if not blank(job.get("variant")):
        args += ["--variant", job["variant"]]
    args += ["--prompt", job["prompt"], "--trigger", job["trigger"]]
    for flag, f in (("--to", "to"), ("--description", "description"), ("--timeout", "timeout")):
        if not blank(job.get(f)):
            args += [flag, str(job[f])]
    if job.get("run_usd") is not None:
        args += ["--run-usd", str(job["run_usd"])]
    if job.get("keep_session"):
        args.append("--keep-session")
    if not blank(job.get("opencode_agent")):
        args += ["--agent", job["opencode_agent"]]
    if runs(job.get("max_runs")) not in (None, 1):
        args += ["--max-runs", str(runs(job["max_runs"]))]
    return args


def cmd_apply(a, root, pack):
    files = pack_files(pack)
    todo = [(stem, checked(stem, files[stem], jobs_dir(pack) / f"{stem}.json"))
            for stem in dict.fromkeys(find_file(files, n) for n in a.names)]
    try:
        cmd = find_autocode(a.autocode)
        server_jobs(a.autocode)
    except NoServer as e:
        owner_only("apply", e)
    worst = 0
    for stem, job in todo:
        code, out, err = autocode(cmd, *set_args(job))
        if code != 0:
            print(f"apply: {job['name']} FAILED (autocode job set, exit {code}): {tail(err or out)}")
            worst = EXIT_FAILED
            continue
        try:
            now = server_jobs(a.autocode).get(job["name"])
        except NoServer as e:
            now, out = None, str(e)
        diff = differences(job, now) if now else ["the job is not on the server"]
        if diff:
            print(f"apply: {job['name']} set, but the server differs from {pack.name}/jobs/{stem}.json in: "
                  f"{', '.join(diff)}")
            worst = EXIT_FAILED
        else:
            print(f"apply: {job['name']} set from {pack.name}/jobs/{stem}.json")
    return worst


def cmd_show(a, root, pack):
    files = pack_files(pack)
    stem = find_file(files, a.name)
    job = files[stem]
    if not a.tool:
        print(json.dumps(job, indent=1, ensure_ascii=False))
        return 0
    path = jobs_dir(pack) / f"{stem}.json"
    checked(stem, {**job, "host": job.get("host") or "-"}, path)  # an agent's own job runs in its own folder
    if job.get("run_usd") is None:
        raise Stop(EXIT_USAGE, f"{path} has no run_usd: autocode_me action=job_set needs the most a run may spend")
    call = {"action": "job_set", "job": short(job["name"]), "model": job["model"]}
    for f in ("variant", "prompt", "trigger", "run_usd", "host", "to", "timeout", "description", "opencode_agent"):
        if not blank(job.get(f)):
            call[f] = job[f]
        elif f in ("variant", "opencode_agent"):
            # the agent's job_set changes only the settings it is given: "default" takes the one the job has away
            call[f] = "default"
    call["keep_session"] = bool(job.get("keep_session"))
    call["max_runs"] = runs(job.get("max_runs")) or 1
    print(f"{NAME}: the arguments of autocode_me for {pack.name}/jobs/{stem}.json; the server names the job "
          f"<your agent ID>:{call['job']}, and the owner may have to approve it", file=sys.stderr)
    print(json.dumps(call, indent=1, ensure_ascii=False))
    return 0


def model_values(given, model_key, variant_key, model, variant):
    """The values of a model placeholder and of its variant placeholder: what --set gives, else the model and the
    variant a pack setting names (None: it names none). The setting's variant goes only with the setting's model: a
    model named by hand that is another one does not take it. A model that is known with no variant named gets an
    empty variant, so that placeholder does not stay open."""
    values = {}
    if model_key in given:
        values[model_key] = given[model_key]
    elif model:
        values[model_key] = model
    if variant_key in given:
        values[variant_key] = given[variant_key]
    elif variant and values.get(model_key) == model:
        values[variant_key] = variant
    if model_key in values:
        values.setdefault(variant_key, "")
    return values


def reviewer_values(pack, given):
    """{{REVIEW_MODEL}} and {{REVIEW_VARIANT}} of a review job: what --set gives, else what the entry of --set
    REVIEWER=<name> in the pack's "kaggle.review.pool" holds (model_values says which wins)."""
    pool, name = pack_setting(pack, "kaggle.review.pool"), given.get("REVIEWER")
    entry = pool.get(name) if isinstance(pool, dict) and name else None
    entry = entry if isinstance(entry, dict) else {}
    model, variant = [v.strip() if isinstance(v, str) and v.strip() else None
                      for v in (entry.get("model"), entry.get("variant"))]
    return model_values(given, "REVIEW_MODEL", "REVIEW_VARIANT", model, variant)


def job_model(pack, name):
    """(model, variant or None) that the pack's JOB_MODELS sets for the job called name; (None, None) where it sets
    none. The setting is an object: a job's short name, or a pattern with *, to "provider/model" or
    "provider/model#variant". The entry of that very name is taken, else the first whose pattern matches the name
    (fnmatch), as the hourly pass reads it. A setting that is not such an object is not used here: the hourly pass
    reports it."""
    setting = pack_setting(pack, JOB_MODELS)
    models = {}
    for key, value in (setting if isinstance(setting, dict) else {}).items():
        model, mark, variant = (value.strip() if isinstance(value, str) else "").partition("#")
        model, variant = model.strip(), variant.strip()
        if not key.strip() or not model or (mark and not variant):
            return None, None
        models[key.strip()] = (model, variant or None)
    key = name if name in models else next((k for k in models if fnmatch.fnmatchcase(name, k)), None)
    return models[key] if key is not None else (None, None)


def job_values(pack, name, given):
    """{{MODEL}} and {{VARIANT}} of a job: what --set gives, else what the pack's JOB_MODELS sets for the job
    (model_values says which wins)."""
    return model_values(given, "MODEL", "VARIANT", *job_model(pack, name))


def above_zero(text):
    """Whether a text is a number above zero, as the most a run may spend must be."""
    try:
        n = float(text)
    except ValueError:
        return False
    return math.isfinite(n) and n > 0


def cmd_new(a, root, pack):
    if not FILE_RE.fullmatch(a.name):
        raise Stop(EXIT_USAGE, f"not a file name: {a.name!r} (letters, digits, . _ -)")
    templates = Path(__file__).resolve().parent.parent / "jobs"
    source = templates / f"{a.template}.json"
    if not FILE_RE.fullmatch(a.template) or not source.is_file():
        known = ", ".join(sorted(p.stem for p in templates.glob("*.json"))) or "none"
        raise Stop(EXIT_USAGE, f"no template {a.template} in {templates} (known: {known})")
    # what the project itself answers: its folder, its pack, where it has this plugin's tools, the owner's zone
    tools = Path(__file__).resolve().parent
    values = {"PROJECT_DIR": str(root), "PACK": pack.name,
              "TOOLS": str(tools.relative_to(root)) if root in tools.parents else str(tools)}
    zone = pack_setting(pack, "owner.timezone")
    if isinstance(zone, str) and zone.strip():
        values["ZONE"] = zone.strip()
    given = {}
    for pair in a.set:
        key, eq, value = pair.partition("=")
        if not eq or not re.fullmatch(r"[A-Za-z0-9_]+", key):
            raise Stop(EXIT_USAGE, f"--set takes KEY=VALUE, not {pair!r}")
        given[key] = value
    if "RUN_USD" in given and not above_zero(given["RUN_USD"]):
        raise Stop(EXIT_USAGE, "--set RUN_USD takes the most a run may spend, a number above zero, not "
                   f"{given['RUN_USD']!r}")
    # and a reviewer's model and variant, and a job's own from the pack's models by job; like the values above,
    # they go only where the template has the placeholder
    values.update(reviewer_values(pack, given))
    values.update(job_values(pack, a.name, given))
    values.update(given)
    path = jobs_dir(pack) / f"{a.name}.json"
    if path.exists() and not a.force:
        raise Stop(EXIT_USAGE, f"{path.relative_to(root)} is there already (--force writes it again)")
    job = {k: PLACEHOLDER_RE.sub(lambda m: values.get(m[1], m[0]), v) if isinstance(v, str) else v
           for k, v in read_file(source).items()}
    unused = sorted(set(given) - set(PLACEHOLDER_RE.findall(source.read_text())))
    if unused:
        raise Stop(EXIT_USAGE, f"the template {a.template} has no placeholder {', '.join(unused)}")
    # a cap that was filled in is a number in the file: definition makes it one
    write_file(path, job)
    left = sorted(placeholders(definition(job)))
    agent = agent_of(job, pack)
    print(f"new: {path.relative_to(root)} written from the template {a.template}"
          + (f"; still to fill: {', '.join('{{%s}}' % k for k in left)}" if left else "")
          + (f"; its agent file {agent_file(pack, agent).relative_to(root)} is missing: a run reads its role from it"
             if agent and not agent_file(pack, agent).is_file() else ""))
    return 0


def parse(argv):
    p = argparse.ArgumentParser(prog="kaggle_jobs.py", description="The project's autocode jobs as files in the "
                                "pack (<pack>/jobs/<name>.json): list, backup, apply, show, new.")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", metavar="DIR", help="the project root (default: found from the working directory)")
    common.add_argument("--autocode", metavar="PATH", help="the autocode command")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list", parents=[common], help="the pack's job files against the server's jobs")
    s.add_argument("--json", action="store_true", help="print one JSON document")
    s = sub.add_parser("backup", parents=[common], help="write the server's definitions into the pack")
    s.add_argument("names", nargs="*", metavar="NAME", help="a job (default: every job of this project's folder)")
    s = sub.add_parser("apply", parents=[common], help="set the pack's definitions on the server (the owner's step)")
    s.add_argument("names", nargs="+", metavar="NAME", help="a job file, or the job's name")
    s = sub.add_parser("show", parents=[common], help="print one definition")
    s.add_argument("name", metavar="NAME", help="a job file, or the job's name")
    s.add_argument("--tool", action="store_true", help="print the arguments of autocode_me action=job_set")
    s = sub.add_parser("new", parents=[common], help="write a job file from a template of the plugin")
    s.add_argument("name", metavar="NAME", help="the new file's name, without .json")
    s.add_argument("--template", required=True, metavar="T", help="the template's name: plan-review (an outside "
                   "review), or a job of the standard set: build-large, build-small, runner, research, review, "
                   "experiment-pdf, plan-pdf, dashboard")
    s.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="fill the placeholder {{KEY}}; "
                   "a job of the standard set takes COMPETITION (the competition's slug), RUN_USD (the most a run may "
                   "spend, a number above zero) and, where the pack's \"kaggle.job_models\" does not name the job, "
                   "MODEL and VARIANT; plan-review takes REVIEWER")
    s.add_argument("--force", action="store_true", help="write over an existing file")
    return p.parse_args(argv)


def main(argv=None):
    a = parse(argv)
    try:
        root = find_root(a.root)
        if root is None:
            raise Stop(EXIT_USAGE, "no project here: run it from the project root, or pass --root")
        pack = pack_of(root)
        return {"list": cmd_list, "backup": cmd_backup, "apply": cmd_apply, "show": cmd_show,
                "new": cmd_new}[a.cmd](a, root, pack)
    except Stop as e:
        print(f"{NAME}: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
