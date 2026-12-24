"""Offline tests for shared/tools/kaggle_jobs.py (stdlib unittest; a fake `autocode` command, no server).

    python3 -m unittest discover -s plugins/kaggle/tests -p 'test_kaggle_jobs.py'

The fake stands in for the autocode CLI: it keeps the server's jobs in a file, answers `job list --json` and
`job set` as the owner's CLI does, and refuses both as an agent's shell does. No autocode server is touched.
"""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kaggle_standin import PACK_MANIFEST, TOOLS, Project  # noqa: E402

REFUSAL = ("in an agent's shell the CLI has only me, fire and send (and the machine's own setup: info, serve, "
           "install, uninstall, plugin); in the conversation, use the autocode_* tools")
FAKE = r'''#!%s
import json, os, sys
here = os.path.dirname(os.path.abspath(__file__))
state_path = os.path.join(here, "state.json")
with open(state_path) as f:
    state = json.load(f)
args = sys.argv[1:]
with open(os.path.join(here, "calls.jsonl"), "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:1] != ["job"]:
    sys.exit(2)
if state["mode"] == "agent":
    sys.stderr.write(%r + "\n")
    sys.exit(2)
if state["mode"] == "down":
    sys.stderr.write("autocode: cannot reach the server at http://127.0.0.1:1\n")
    sys.exit(1)
if args[1:] == ["list", "--json"]:
    print(json.dumps(list(state["jobs"].values()), indent=1))
    sys.exit(0)
if args[1:2] == ["set"]:
    name, rest, job = args[2], args[3:], {}
    flags = {"--host": "host", "--model": "model", "--variant": "variant", "--prompt": "prompt",
             "--trigger": "trigger", "--to": "to", "--description": "description", "--timeout": "timeout",
             "--run-usd": "run_usd", "--agent": "opencode_agent", "--max-runs": "max_runs"}
    i = 0
    while i < len(rest):
        if rest[i] == "--keep-session":
            job["delete_session"] = False
            i += 1
        else:
            job[flags[rest[i]]] = rest[i + 1]
            i += 2
    if "run_usd" in job:
        job["run_usd"] = float(job["run_usd"])
    if "max_runs" in job:
        job["max_runs"] = int(job["max_runs"])
    old = state["jobs"].get(name, {})
    # a set replaces the definition; the server keeps its own facts
    new = {"name": name, "variant": None, "to": None, "description": "", "timeout": "1h", "run_usd": None,
           "delete_session": True, "max_runs": 1, **{k: old[k] for k in ("directory", "machine", "last_run") if k in old}, **job}
    if state.get("ignore") in new:
        new[state["ignore"]] = old.get(state["ignore"])
    state["jobs"][name] = new
    with open(state_path, "w") as f:
        json.dump(state, f)
    print("job " + name + " set")
    sys.exit(0)
sys.exit(2)
''' % (sys.executable, REFUSAL)

PROMPT = "You are an outside reviewer.\nRead prompt.md, then STATE.md.\nEnd with autocode_me action=finish."
# what list says of a job file whose prompt starts from no agent file, as PROMPT does
NO_AGENT = '; no agent file (its prompt does not start with "Act as aipack/jobs/<name>.agent.md")'


class Jobs(Project):
    def setUp(self):
        super().setUp()
        bin_dir = self.tmp / "bin"
        bin_dir.mkdir()
        self.autocode = bin_dir / "autocode"
        self.autocode.write_text(FAKE)
        self.autocode.chmod(0o755)
        # the server: two jobs of this project, one of another project
        self.server(jobs=[
            self.job("kaggle:demo:master:review-astra", trigger="fire-only", run_usd=30, to="kaggle:demo:master"),
            self.job("kaggle:demo:master:review-argon", trigger='cron "0 7 * * *" America/Los_Angeles', run_usd=2,
                     timeout="50m", delete_session=False, next="2026-11-23T15:00:00.000Z",
                     last_run={"id": "x", "state": "succeeded", "started": "2026-11-22T15:00:00.068Z"}),
            self.job("kaggle:other:master:review-astra", directory=str(self.tmp / "other"), run_usd=5),
        ])
        # the plugin's templates sit beside tools/ in a copied install
        shutil.copytree(TOOLS.parent / "jobs", self.tools.parent / "jobs")

    def job(self, name, **fields):
        return {"name": name, "description": f"Daily review ({name})", "host": "box:demo:a487b5d0",
                "machine": "box", "directory": str(self.root), "online": True, "model": "hub/vendor/reviewer-1",
                "model_name": "Reviewer 1", "variant": "max", "prompt": PROMPT, "trigger": "fire-only", "next": None,
                "to": "kaggle:demo:master", "timeout": "1h", "run_usd": 30, "delete_session": True,
                "created_by": None, "last_run": None, "created_at": "2026-11-18T08:41:42.661Z",
                "updated_at": "2026-11-18T08:50:32.196Z", **fields}

    def server(self, jobs=None, mode="owner", **more):
        path = self.autocode.parent / "state.json"
        state = json.loads(path.read_text()) if path.exists() else {"jobs": {}}
        if jobs is not None:
            state["jobs"] = {j["name"]: j for j in jobs}
        state.update(mode=mode, **more)
        path.write_text(json.dumps(state))

    def server_job(self, name):
        return json.loads((self.autocode.parent / "state.json").read_text())["jobs"][name]

    def cli_calls(self):
        log = self.autocode.parent / "calls.jsonl"
        return [json.loads(x) for x in log.read_text().splitlines()] if log.exists() else []

    def jobs(self, *args):
        return self.tool("kaggle_jobs.py", *args, "--autocode", str(self.autocode))

    def file(self, stem):
        return self.root / "aipack" / "jobs" / f"{stem}.json"

    def put(self, stem, **fields):
        job = {"name": stem, "host": "box:demo:a487b5d0", "model": "hub/vendor/reviewer-1", "variant": "max",
               "prompt": PROMPT, "trigger": "fire-only", "to": "kaggle:demo:master", "description": "A job",
               "timeout": "1h", "run_usd": 30, "keep_session": False, **fields}
        self.file(stem).parent.mkdir(parents=True, exist_ok=True)
        self.file(stem).write_text(json.dumps(job, indent=1))
        return job

    def written(self, stem):
        return json.loads(self.file(stem).read_text())

    def settings(self, private=None, defaults=None):
        """The pack's settings: its private .memory/config.json and its defaults.json (None: no such file)."""
        pack = self.root / "aipack"
        (pack / ".memory").mkdir(exist_ok=True)
        for path, doc in ((pack / ".memory" / "config.json", private), (pack / "defaults.json", defaults)):
            if doc is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(json.dumps(doc))

    def agent(self, *names):
        """The job agents' files in the pack: <pack>/jobs/<name>.agent.md."""
        for name in names:
            path = self.file(name).with_name(f"{name}.agent.md")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"**Owns:** the work of {name}.\n")


class BackupTests(Jobs):
    def test_backup_writes_this_projects_jobs_with_the_fields_of_a_job(self):
        code, out, err = self.jobs("backup")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "backup: kaggle:demo:master:review-argon -> aipack/jobs/review-argon.json (written)",
            "backup: kaggle:demo:master:review-astra -> aipack/jobs/review-astra.json (written)"])
        self.assertEqual(sorted(p.name for p in self.file("x").parent.iterdir()),
                         ["review-argon.json", "review-astra.json"])
        text = self.file("review-argon").read_text()
        job = json.loads(text)
        # exactly a job's own fields, in order; none of the server's facts (machine, next, last run, dates)
        self.assertEqual(list(job), ["name", "host", "model", "variant", "prompt", "trigger", "to", "description",
                                     "timeout", "run_usd", "keep_session"])
        self.assertEqual(job, {
            "name": "kaggle:demo:master:review-argon", "host": "box:demo:a487b5d0",
            "model": "hub/vendor/reviewer-1", "variant": "max", "prompt": PROMPT,
            "trigger": 'cron "0 7 * * *" America/Los_Angeles', "to": "kaggle:demo:master",
            "description": "Daily review (kaggle:demo:master:review-argon)", "timeout": "50m", "run_usd": 2,
            "keep_session": True})
        self.assertTrue(text.endswith("\n"))
        # nothing but the list was asked of the server
        self.assertEqual(self.cli_calls(), [["job", "list", "--json"]])

    def test_a_second_backup_changes_nothing_and_a_changed_job_updates_its_file(self):
        self.assertEqual(self.jobs("backup")[0], 0)
        self.assertIn("review-astra.json (unchanged)", self.jobs("backup")[1])
        self.server(jobs=[self.job("kaggle:demo:master:review-astra", run_usd=5, prompt="New words.")])
        code, out, _err = self.jobs("backup", "review-astra")
        self.assertEqual(code, 0)
        self.assertEqual(out, "backup: kaggle:demo:master:review-astra -> aipack/jobs/review-astra.json "
                         "(updated: prompt, run_usd)\n")
        self.assertEqual(json.loads(self.file("review-astra").read_text())["run_usd"], 5)

    def test_a_job_is_named_in_full_or_by_its_last_part(self):
        code, out, _err = self.jobs("backup", "kaggle:other:master:review-astra")
        self.assertEqual(code, 0)
        self.assertIn("kaggle:other:master:review-astra -> aipack/jobs/review-astra.json (written)", out)
        # the short name means this project's job; its file name is taken, so the whole name is used
        code, out, _err = self.jobs("backup", "review-astra")
        self.assertEqual(code, 0)
        self.assertIn("kaggle:demo:master:review-astra -> aipack/jobs/kaggle.demo.master.review-astra.json", out)
        code, _out, err = self.jobs("backup", "none")
        self.assertEqual(code, 2)
        self.assertIn("no job none on the server (this project's: kaggle:demo:master:review-argon, "
                      "kaggle:demo:master:review-astra)", err)

    def test_a_file_that_holds_the_job_under_a_short_name_is_the_one_updated(self):
        self.put("morning", name="review-astra", run_usd=1)
        code, out, _err = self.jobs("backup", "review-astra")
        self.assertEqual(code, 0)
        self.assertIn("kaggle:demo:master:review-astra -> aipack/jobs/morning.json (updated: description, run_usd)",
                      out)
        self.assertEqual(json.loads(self.file("morning").read_text())["name"], "kaggle:demo:master:review-astra")
        self.assertFalse(self.file("review-astra").exists())

    def test_no_job_of_this_project_writes_nothing(self):
        self.server(jobs=[self.job("kaggle:other:master:x", directory=str(self.tmp / "other"))])
        code, out, _err = self.jobs("backup")
        self.assertEqual((code, out), (0, "backup: no job on the server runs in this project's folder; nothing "
                                       "written\n"))
        self.assertFalse(self.file("x").parent.exists())


class ListTests(Jobs):
    def test_list_compares_the_files_with_the_server(self):
        self.assertEqual(self.jobs("backup", "review-argon")[0], 0)
        self.put("review-astra", name="review-astra", run_usd=5, prompt="Other words.", description="")
        self.put("worker", name="worker")
        code, out, err = self.jobs("list")
        self.assertEqual(code, 0, err)
        lines = out.splitlines()
        self.assertEqual(lines[0], "3 job file(s) in aipack/jobs; 2 job(s) on the server run in this project's folder")
        # the prompts of these jobs start from no agent file, and each row says so
        self.assertEqual(lines[1], f"review-argon  kaggle:demo:master:review-argon  same{NO_AGENT}; trigger cron "
                         "\"0 7 * * *\" America/Los_Angeles; next 2026-11-23T15:00:00.000Z; last run succeeded")
        # the description, left empty in the file, is the server's to choose: not a difference
        self.assertEqual(lines[2], "review-astra  kaggle:demo:master:review-astra  differs: prompt, run_usd"
                         f"{NO_AGENT}; trigger fire-only")
        self.assertEqual(lines[3], f"worker        worker  pack only{NO_AGENT}; trigger fire-only")
        self.assertEqual(len(lines), 4)
        self.file("review-argon").unlink()
        self.assertIn("-             kaggle:demo:master:review-argon  server only (kaggle_jobs.py backup "
                      "review-argon)", self.jobs("list")[1])
        doc = json.loads(self.jobs("list", "--json")[1])
        self.assertEqual((doc["pack"], doc["server"]), ("aipack/jobs", "read"))
        self.assertEqual([(j["file"], j["state"]) for j in doc["jobs"]],
                         [("review-astra", "differs"), ("worker", "pack only"), (None, "server only")])

    def test_in_an_agents_shell_list_shows_the_files_and_says_so(self):
        self.put("review-astra", name="kaggle:demo:master:review-astra")
        self.server(mode="agent")
        code, out, _err = self.jobs("list")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), [
            "1 job file(s) in aipack/jobs; the server's jobs were not read: this is an agent's shell: its autocode "
            "CLI has only me, fire and send",
            f"review-astra  kaggle:demo:master:review-astra  not compared{NO_AGENT}; trigger fire-only"])
        self.server(mode="down")
        self.assertIn("were not read: `autocode job list --json` failed (exit 1): autocode: cannot reach the server",
                      self.jobs("list")[1])
        code, out, _err = self.tool("kaggle_jobs.py", "list", "--autocode", str(self.tmp / "none"))
        self.assertEqual(code, 0)
        self.assertIn("the autocode command is not there", out)

    def test_a_file_that_is_not_json_stops_the_run(self):
        self.file("broken").parent.mkdir(parents=True)
        self.file("broken").write_text("{not json")
        code, _out, err = self.jobs("list")
        self.assertEqual(code, 2)
        self.assertIn("broken.json is not JSON", err)


class ApplyTests(Jobs):
    def test_apply_sets_the_job_with_every_field_and_reads_it_back(self):
        self.put("review-astra", name="kaggle:demo:master:review-astra", run_usd=7.5, keep_session=True,
                 prompt="New words.", timeout="45m")
        code, out, err = self.jobs("apply", "review-astra")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "apply: kaggle:demo:master:review-astra set from aipack/jobs/review-astra.json\n")
        sets = [c for c in self.cli_calls() if c[:2] == ["job", "set"]]
        self.assertEqual(sets, [[
            "job", "set", "kaggle:demo:master:review-astra", "--host", "box:demo:a487b5d0", "--model",
            "hub/vendor/reviewer-1", "--variant", "max", "--prompt", "New words.", "--trigger", "fire-only", "--to",
            "kaggle:demo:master", "--description", "A job", "--timeout", "45m", "--run-usd", "7.5",
            "--keep-session"]])
        self.assertEqual(self.server_job("kaggle:demo:master:review-astra")["prompt"], "New words.")
        self.assertIn("review-astra  kaggle:demo:master:review-astra  same", self.jobs("list")[1])

    def test_empty_fields_are_left_out_of_the_call(self):
        self.put("plain", variant="", to="", description="", timeout="", run_usd=None, opencode_agent="review")
        code, out, err = self.jobs("apply", "plain")
        self.assertEqual(code, 0, out + err)
        self.assertEqual([c for c in self.cli_calls() if c[:2] == ["job", "set"]], [[
            "job", "set", "plain", "--host", "box:demo:a487b5d0", "--model", "hub/vendor/reviewer-1", "--prompt",
            PROMPT, "--trigger", "fire-only", "--agent", "review"]])

    def test_a_backup_applied_again_changes_nothing_on_the_server(self):
        before = self.server_job("kaggle:demo:master:review-argon")
        self.assertEqual(self.jobs("backup")[0], 0)
        code, out, err = self.jobs("apply", "kaggle:demo:master:review-argon", "review-astra")
        self.assertEqual(code, 0, out + err)
        after = self.server_job("kaggle:demo:master:review-argon")
        for field in ("host", "model", "variant", "prompt", "trigger", "to", "description", "timeout", "run_usd",
                      "delete_session", "directory"):
            self.assertEqual(after[field], before[field], field)
        self.assertEqual(len([c for c in self.cli_calls() if c[:2] == ["job", "set"]]), 2)

    def test_a_file_with_a_placeholder_or_a_missing_field_is_never_applied(self):
        self.put("template", prompt="Review {{PROJECT_DIR}} with {{REVIEW_MODEL}}.", model="{{REVIEW_MODEL}}")
        self.put("no-host", host="")
        self.put("bad-name", name="a job")
        cases = {"template": "still has placeholders: {{PROJECT_DIR}} (prompt); {{REVIEW_MODEL}} (model, prompt)",
                 "no-host": "no-host.json lacks host", "bad-name": "not a job name: 'a job'",
                 "none": "no job file for none (the pack has: bad-name, no-host, template)"}
        for name, words in cases.items():
            with self.subTest(name):
                code, _out, err = self.jobs("apply", name)
                self.assertEqual(code, 2)
                self.assertIn(words, err)
        self.assertEqual(self.cli_calls(), [])

    def test_in_an_agents_shell_backup_and_apply_stop_and_point_at_the_tool_call(self):
        self.put("review-astra", name="kaggle:demo:master:review-astra")
        self.server(mode="agent")
        for cmd in (["backup"], ["apply", "review-astra"]):
            with self.subTest(cmd[0]):
                code, out, err = self.jobs(*cmd)
                self.assertEqual((code, out), (3, ""))
                self.assertIn(f"kaggle_jobs: {cmd[0]} needs the owner's autocode CLI: a script in an agent's shell "
                              "can call only `autocode me`, `fire me` and `send`.", err)
                self.assertIn("`kaggle_jobs.py show NAME --tool` prints the arguments", err)
        self.assertEqual([c for c in self.cli_calls() if c[:2] == ["job", "set"]], [])

    def test_a_server_that_cannot_be_reached_or_does_not_take_the_job_exits_1(self):
        self.put("review-astra", name="kaggle:demo:master:review-astra", timeout="45m")
        self.server(mode="down")
        code, _out, err = self.jobs("apply", "review-astra")
        self.assertEqual(code, 1)
        self.assertIn("apply cannot read the server's jobs: `autocode job list --json` failed (exit 1)", err)
        self.assertEqual(self.jobs("backup")[0], 1)
        # a set the server did not take in full
        self.server(mode="owner", ignore="timeout")
        code, out, _err = self.jobs("apply", "review-astra")
        self.assertEqual(code, 1)
        self.assertIn("apply: kaggle:demo:master:review-astra set, but the server differs from "
                      "aipack/jobs/review-astra.json in: timeout", out)


class RunsAtATimeTests(Jobs):
    """A job's "max_runs" (autocode 1.6.0): how many of its runs may work at the same time."""

    def test_apply_names_the_runs_at_a_time_and_a_file_without_them_sets_one_again(self):
        self.put("gpu", name="kaggle:demo:master:gpu", max_runs=3)
        code, out, err = self.jobs("apply", "gpu")
        self.assertEqual(code, 0, out + err)
        call = [c for c in self.cli_calls() if c[:2] == ["job", "set"]][-1]
        self.assertEqual(call[-2:], ["--max-runs", "3"])
        self.assertEqual(self.server_job("kaggle:demo:master:gpu")["max_runs"], 3)
        self.assertIn("kaggle:demo:master:gpu  same", self.jobs("list")[1])
        # set again from a file that names none: the server has one run at a time again
        self.put("gpu", name="kaggle:demo:master:gpu")
        self.assertEqual(self.jobs("apply", "gpu")[0], 0)
        call = [c for c in self.cli_calls() if c[:2] == ["job", "set"]][-1]
        self.assertNotIn("--max-runs", call)
        self.assertEqual(self.server_job("kaggle:demo:master:gpu")["max_runs"], 1)

    def test_one_run_at_a_time_is_left_out_and_more_is_a_difference(self):
        self.put("review-astra", name="review-astra", description="", max_runs=1)
        self.assertIn("review-astra  kaggle:demo:master:review-astra  same", self.jobs("list")[1])
        self.put("review-astra", name="review-astra", description="", max_runs=4)
        self.assertIn("review-astra  kaggle:demo:master:review-astra  differs: max_runs", self.jobs("list")[1])
        # the agent's tool call names it all the same: its job_set changes only the settings it is given
        self.put("one", max_runs=1)
        self.assertEqual(json.loads(self.jobs("show", "one", "--tool")[1])["max_runs"], 1)

    def test_what_every_set_names_is_compared_also_where_the_file_names_none(self):
        # the server's job has an effort, an OpenCode agent and three runs at a time, and the file names none of
        # them: a set from the file would take them away, so list says so
        self.server(jobs=[self.job("kaggle:demo:master:review-astra", run_usd=30, to="kaggle:demo:master",
                                   agent="reviewer", max_runs=3)])
        self.put("review-astra", name="review-astra", description="", variant="")
        self.assertIn("review-astra  kaggle:demo:master:review-astra  differs: variant, opencode_agent, max_runs",
                      self.jobs("list")[1])
        # a description, a timeout or a receiver that the file leaves empty stays the server's choice
        self.server(jobs=[self.job("kaggle:demo:master:review-astra", run_usd=30, to="kaggle:demo:master")])
        self.put("review-astra", name="review-astra", description="", timeout="", to="")
        self.assertIn("review-astra  kaggle:demo:master:review-astra  same", self.jobs("list")[1])

    def test_the_tool_call_and_a_backup_carry_them(self):
        self.put("gpu", max_runs="2")
        call = json.loads(self.jobs("show", "gpu", "--tool")[1])
        self.assertEqual(call["max_runs"], 2)
        self.server(jobs=[self.job("kaggle:demo:master:gpu", max_runs=5),
                          self.job("kaggle:demo:master:build", max_runs=1)])
        self.assertEqual(self.jobs("backup")[0], 0)
        self.assertEqual(json.loads(self.file("gpu").read_text())["max_runs"], 5)
        self.assertNotIn("max_runs", json.loads(self.file("build").read_text()))

    def test_what_is_no_whole_number_of_runs_is_refused(self):
        for bad in (0, -1, 2.5, "many", True):
            self.put("bad", max_runs=bad)
            code, _out, err = self.jobs("show", "bad", "--tool")
            self.assertEqual(code, 2, repr(bad))
            self.assertIn("max_runs is how many runs may work at the same time", err)
            self.assertEqual(self.jobs("apply", "bad")[0], 2, repr(bad))
        self.assertEqual([c for c in self.cli_calls() if c[:2] == ["job", "set"]], [])


class ShowTests(Jobs):
    def test_show_prints_the_definition_and_tool_the_agents_call(self):
        job = self.put("review-astra", name="kaggle:demo:master:review-astra", _note="ignored", to="", variant="")
        code, out, _err = self.jobs("show", "review-astra")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), {k: v for k, v in job.items() if k != "_note"})
        code, out, err = self.jobs("show", "kaggle:demo:master:review-astra", "--tool")
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out), {
            "action": "job_set", "job": "review-astra", "model": "hub/vendor/reviewer-1", "variant": "default",
            "prompt": PROMPT, "trigger": "fire-only", "run_usd": 30, "host": "box:demo:a487b5d0", "timeout": "1h",
            "description": "A job", "opencode_agent": "default", "keep_session": False, "max_runs": 1})
        self.assertEqual(list(json.loads(out)), [
            "action", "job", "model", "variant", "prompt", "trigger", "run_usd", "host", "timeout", "description",
            "opencode_agent", "keep_session", "max_runs"])
        self.assertIn("the server names the job <your agent ID>:review-astra", err)
        # no server is asked
        self.assertEqual(self.cli_calls(), [])

    def tool_call(self, **fields):
        """The agent's tool call for a job file; a field given as None is not in the file."""
        job = self.put("own", **fields)
        self.file("own").write_text(json.dumps({k: v for k, v in job.items() if v is not None}))
        code, out, err = self.jobs("show", "own", "--tool")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_the_tool_call_names_the_variant_and_a_file_with_none_takes_it_away(self):
        # the agent's job_set changes only the settings it is given, so a file that drops the effort says so
        for name, variant in (("blank", ""), ("no key", None)):
            with self.subTest(name):
                self.assertEqual(self.tool_call(variant=variant)["variant"], "default")
        self.assertEqual(self.tool_call(variant="high")["variant"], "high")

    def test_the_tool_call_names_the_opencode_agent_and_a_file_with_none_takes_it_away(self):
        self.assertEqual(self.tool_call()["opencode_agent"], "default")
        self.assertEqual(self.tool_call(opencode_agent="review")["opencode_agent"], "review")

    def test_the_tool_call_says_every_time_whether_the_sessions_are_kept(self):
        for name, in_file, want in (("no key", None, False), ("false", False, False), ("true", True, True)):
            with self.subTest(name):
                self.assertIs(self.tool_call(keep_session=in_file)["keep_session"], want)

    def test_the_tool_call_names_the_runs_at_a_time_every_time(self):
        for name, in_file, want in (("no key", None, 1), ("one", 1, 1), ("twelve", 12, 12)):
            with self.subTest(name):
                runs = self.tool_call(max_runs=in_file)["max_runs"]
                self.assertEqual((type(runs), runs), (int, want))

    def test_the_owners_command_line_still_leaves_out_what_the_file_does_not_name(self):
        # `autocode job set` replaces the whole job: a flag left out goes back to its default
        job = self.put("own", variant="", keep_session=False, max_runs=1)
        args = self.module("kaggle_jobs").set_args(job)
        for flag in ("--variant", "--keep-session", "--agent", "--max-runs"):
            self.assertNotIn(flag, args)
        self.assertEqual(args, [
            "job", "set", "own", "--host", "box:demo:a487b5d0", "--model", "hub/vendor/reviewer-1", "--prompt", PROMPT,
            "--trigger", "fire-only", "--to", "kaggle:demo:master", "--description", "A job", "--timeout", "1h",
            "--run-usd", "30"])

    def test_the_tool_call_needs_a_cap_and_no_placeholder_but_no_host(self):
        self.put("own", host="", keep_session=True)
        call = json.loads(self.jobs("show", "own", "--tool")[1])
        self.assertNotIn("host", call)
        self.assertIs(call["keep_session"], True)
        self.put("no-cap", run_usd=None)
        code, _out, err = self.jobs("show", "no-cap", "--tool")
        self.assertEqual(code, 2)
        self.assertIn("has no run_usd", err)
        self.put("template", prompt="{{REVIEWER}}")
        self.assertEqual(self.jobs("show", "template", "--tool")[0], 2)
        self.assertEqual(self.jobs("show", "template")[0], 0)


class TemplateTests(Jobs):
    PLACEHOLDERS = {"PROJECT_DIR", "PACK", "REVIEWER", "REVIEW_MODEL", "REVIEW_VARIANT"}
    WRITTEN = "new: aipack/jobs/%s.json written from the template plan-review\n"
    # a template of the tests' own, for the values the plan-review template does not use: the tools and the zone
    TIMED = {"_comment": ["A timed job, for the tests."], "name": "timed-{{WHO}}", "host": "", "model": "{{MODEL}}",
             "variant": "", "prompt": "From {{PROJECT_DIR}}, run python3 {{TOOLS}}/kaggle_lb.py for {{WHO}}.",
             "trigger": 'cron "0 7 * * *" {{ZONE}}', "to": "", "description": "Daily at 07:00 {{ZONE}}",
             "timeout": "10m", "run_usd": 1, "keep_session": False}
    TIMED_FILL = ("--set", "WHO=argon", "--set", "MODEL=hub/vendor/small")

    def new(self, name, *sets, force=False):
        args = [x for pair in sets for x in ("--set", pair)] + (["--force"] if force else [])
        return self.jobs("new", name, "--template", "plan-review", *args)

    def test_the_plan_review_template_is_a_job_definition_with_its_placeholders(self):
        m = self.module("kaggle_jobs")
        text = (TOOLS.parent / "jobs" / "plan-review.json").read_text()
        doc = json.loads(text)
        self.assertEqual(list(doc)[0], "_rev")
        self.assertEqual([k for k in doc if not k.startswith("_")], list(m.FIELDS))
        self.assertEqual(set(m.PLACEHOLDER_RE.findall(text)), self.PLACEHOLDERS)
        # the job's own session is the reviewer: its model and variant are the reviewer's, one job per reviewer
        self.assertEqual((doc["name"], doc["model"], doc["variant"]),
                         ("review-{{REVIEWER}}", "{{REVIEW_MODEL}}", "{{REVIEW_VARIANT}}"))
        # a review runs when the master starts it, under a cap; an agent's own job names no host
        self.assertEqual((doc["trigger"], doc["run_usd"], doc["timeout"], doc["host"], doc["keep_session"]),
                         ("fire-only", 5, "45m", "", False))
        # the run reads the package, writes one file into it and finishes with the verdict
        for words in ("prompt.md", "STATE.md", "files.txt", "review-{{REVIEWER}}.md in the package folder",
                      "{{PROJECT_DIR}}", "{{PACK}}/.memory", "start no other model and no subagent",
                      "autocode_me action=finish", "inputs not ready"):
            self.assertIn(words, doc["prompt"])
        # nothing of the retired runner: no proxy model, no command to start, no READY file
        for words in ("kaggle_review.py", "JOB_MODEL", "READY", "python3", "{{REVIEW_MODEL}}"):
            self.assertNotIn(words, doc["prompt"])
        for words in ("kaggle_review", "JOB_MODEL", "PACKAGE_FOLDER", "{{TOOLS}}", "{{ZONE}}", "cron"):
            self.assertNotIn(words, text)

    def test_new_with_the_reviewers_model_sets_the_job_on_that_model(self):
        code, out, err = self.new("review-x", "REVIEWER=x", "REVIEW_MODEL=p/m")
        self.assertEqual((code, out), (0, self.WRITTEN % "review-x"), err)
        job = self.written("review-x")
        self.assertEqual(list(job), list(self.module("kaggle_jobs").FIELDS))
        # the model is the reviewer's own; no variant was named anywhere, so the job has none
        self.assertEqual((job["name"], job["model"], job["variant"], job["trigger"]),
                         ("review-x", "p/m", "", "fire-only"))
        self.assertEqual((job["host"], job["timeout"], job["run_usd"], job["keep_session"]), ("", "45m", 5, False))
        self.assertNotIn("{{", json.dumps(job))
        self.assertIn(f"the project in {self.root} (this folder)", job["prompt"])
        self.assertIn("review-x.md in the package folder", job["prompt"])
        self.assertIn("Never open aipack/.memory", job["prompt"])
        self.assertNotIn("kaggle_review.py", job["prompt"])
        self.assertIn("Outside review by x: the job's own session is the reviewer, on p/m,", job["description"])
        # an agent sets it as its own job: no host is needed, and an empty variant takes the job's effort away
        code, out, err = self.jobs("show", "review-x", "--tool")
        self.assertEqual(code, 0, err)
        call = json.loads(out)
        self.assertEqual((call["job"], call["model"], call["trigger"], call["run_usd"], call["timeout"]),
                         ("review-x", "p/m", "fire-only", 5, "45m"))
        for field in ("host", "to"):
            self.assertNotIn(field, call)
        self.assertEqual((call["variant"], call["opencode_agent"], call["max_runs"]), ("default", "default", 1))
        self.assertIs(call["keep_session"], False)
        self.assertEqual(self.cli_calls(), [])

    def test_new_takes_the_reviewers_model_and_variant_from_the_pool(self):
        self.settings(private={"kaggle.review.pool": {"x": {"model": "p/m", "variant": "high"},
                                                      "y": {"model": "q/n"}}})
        code, out, err = self.new("review-x", "REVIEWER=x")
        self.assertEqual((code, out), (0, self.WRITTEN % "review-x"), err)
        job = self.written("review-x")
        self.assertEqual((job["name"], job["model"], job["variant"]), ("review-x", "p/m", "high"))
        self.assertNotIn("{{", json.dumps(job))
        # the tool call of the agent's own job: the reviewer's model and variant, started by hand, capped
        code, out, err = self.jobs("show", "review-x", "--tool")
        self.assertEqual(code, 0, err)
        for line in ('"model": "p/m"', '"variant": "high"', '"trigger": "fire-only"', '"run_usd": 5'):
            self.assertIn(f" {line}", out)
        call = json.loads(out)
        self.assertEqual({k: v for k, v in call.items() if k not in ("prompt", "description")}, {
            "action": "job_set", "job": "review-x", "model": "p/m", "variant": "high", "trigger": "fire-only",
            "run_usd": 5, "timeout": "45m", "opencode_agent": "default", "keep_session": False, "max_runs": 1})
        self.assertNotIn("host", call)
        self.assertEqual((call["prompt"], call["description"]), (job["prompt"], job["description"]))
        # a pool entry without a variant: the model is known, so the variant is empty, not left open
        code, out, err = self.new("review-y", "REVIEWER=y")
        self.assertEqual((code, out), (0, self.WRITTEN % "review-y"), err)
        self.assertEqual([self.written("review-y")[f] for f in ("name", "model", "variant")], ["review-y", "q/n", ""])
        self.assertEqual(json.loads(self.jobs("show", "review-y", "--tool")[1])["variant"], "default")

    def test_a_set_value_wins_over_the_pool(self):
        self.settings(private={"kaggle.review.pool": {"x": {"model": "p/m", "variant": "high"}}})
        cases = {"the variant": (["REVIEW_VARIANT=max"], ("p/m", "max")),
                 "an empty variant": (["REVIEW_VARIANT="], ("p/m", "")),
                 # the pool's variant goes only with the pool's model: another model named by hand does not take it
                 "another model": (["REVIEW_MODEL=q/n"], ("q/n", "")),
                 "the pool's own model, named by hand": (["REVIEW_MODEL=p/m"], ("p/m", "high")),
                 "both": (["REVIEW_MODEL=q/n", "REVIEW_VARIANT=max"], ("q/n", "max")),
                 "both, the variant empty": (["REVIEW_MODEL=q/n", "REVIEW_VARIANT="], ("q/n", ""))}
        for name, (sets, want) in cases.items():
            with self.subTest(name):
                code, out, err = self.new("review-x", "REVIEWER=x", *sets, force=True)
                self.assertEqual((code, out), (0, self.WRITTEN % "review-x"), err)
                job = self.written("review-x")
                self.assertEqual((job["model"], job["variant"]), want)
                self.assertNotIn("{{", json.dumps(job))

    def test_a_pool_in_the_defaults_is_used_when_the_private_settings_have_none(self):
        pool = {"kaggle.review.pool": {"x": {"model": "p/m", "variant": "high"}}}
        # the zone is filled in by itself too: a template without {{ZONE}} just does not use it
        self.settings(defaults={**pool, "owner.timezone": "America/Los_Angeles"})
        (self.root / "aipack" / ".memory").rmdir()
        code, out, err = self.new("review-x", "REVIEWER=x")
        self.assertEqual((code, out), (0, self.WRITTEN % "review-x"), err)
        self.assertEqual([self.written("review-x")[f] for f in ("model", "variant")], ["p/m", "high"])
        # private settings that do not name the pool leave it to the defaults
        self.settings(private={"owner.timezone": "Asia/Tokyo"}, defaults=pool)
        self.assertEqual(self.new("a", "REVIEWER=x")[0], 0)
        self.assertEqual([self.written("a")[f] for f in ("model", "variant")], ["p/m", "high"])
        # a private pool is the pool, whole: it wins for a reviewer it names, and hides one it does not
        self.settings(private={"kaggle.review.pool": {"x": {"model": "q/n"}}},
                      defaults={"kaggle.review.pool": {**pool["kaggle.review.pool"], "z": {"model": "r/o"}}})
        self.assertEqual(self.new("b", "REVIEWER=x")[0], 0)
        self.assertEqual([self.written("b")[f] for f in ("model", "variant")], ["q/n", ""])
        self.assertIn("still to fill: {{REVIEW_MODEL}}, {{REVIEW_VARIANT}}", self.new("c", "REVIEWER=z")[1])

    def test_new_without_a_model_names_what_is_left_and_such_a_file_is_never_set(self):
        left = "; still to fill: {{REVIEW_MODEL}}, {{REVIEW_VARIANT}}\n"
        code, out, err = self.new("review-x", "REVIEWER=x")
        self.assertEqual((code, out), (0, (self.WRITTEN % "review-x")[:-1] + left), err)
        job = self.written("review-x")
        self.assertEqual((job["name"], job["model"], job["variant"]),
                         ("review-x", "{{REVIEW_MODEL}}", "{{REVIEW_VARIANT}}"))
        self.assertIn("review-x.md in the package folder", job["prompt"])
        # a variant alone does not make the model known
        code, out, _err = self.new("review-x", "REVIEWER=x", "REVIEW_VARIANT=max", force=True)
        self.assertEqual((code, out), (0, (self.WRITTEN % "review-x")[:-1] + "; still to fill: {{REVIEW_MODEL}}\n"))
        # neither does a pool that lacks the reviewer, or one that is not what the setting should hold
        for pool in ({"y": {"model": "p/m", "variant": "high"}}, {"x": "p/m"}, {"x": {"model": "", "variant": "high"}},
                     {"x": {"model": ["p/m"]}}, ["x"], "p/m", None):
            with self.subTest(pool=pool):
                self.settings(private={"kaggle.review.pool": pool})
                code, out, err = self.new("review-x", "REVIEWER=x", force=True)
                self.assertEqual(code, 0, err)
                # a variant the entry does hold is taken by itself, as one given with --set is
                own_variant = isinstance(pool, dict) and isinstance(pool.get("x"), dict) and pool["x"].get("variant")
                self.assertTrue(out.endswith("; still to fill: {{REVIEW_MODEL}}\n" if own_variant else left), out)
        self.settings()
        self.assertEqual(self.new("review-x", "REVIEWER=x", force=True)[1], (self.WRITTEN % "review-x")[:-1] + left)
        # the file is there, and it is refused wherever a job would be set from it
        placeholders = ("review-x.json still has placeholders: {{REVIEW_MODEL}} (model, description); "
                        "{{REVIEW_VARIANT}} (variant)")
        code, out, err = self.jobs("show", "review-x", "--tool")
        self.assertEqual((code, out), (2, ""))
        self.assertIn(placeholders, err)
        code, _out, err = self.jobs("apply", "review-x")
        self.assertEqual(code, 2)
        self.assertIn("review-x.json lacks host", err)
        self.file("review-x").write_text(json.dumps({**self.written("review-x"), "host": "box:demo:a487b5d0"}))
        code, _out, err = self.jobs("apply", "review-x")
        self.assertEqual(code, 2)
        self.assertIn(placeholders, err)
        self.assertEqual(self.cli_calls(), [])
        self.assertIn(f"review-x  review-x  pack only; placeholders left: REVIEW_MODEL, REVIEW_VARIANT{NO_AGENT}; "
                      "trigger fire-only", self.jobs("list")[1])
        # an existing file is kept unless --force; filled in, it can be set
        code, _out, err = self.new("review-x", "REVIEWER=x", "REVIEW_MODEL=p/m")
        self.assertEqual(code, 2)
        self.assertIn("aipack/jobs/review-x.json is there already (--force writes it again)", err)
        self.assertEqual(self.written("review-x")["model"], "{{REVIEW_MODEL}}")
        self.assertEqual(self.new("review-x", "REVIEWER=x", "REVIEW_MODEL=p/m", force=True)[0], 0)
        self.assertEqual(self.jobs("show", "review-x", "--tool")[0], 0)

    def test_new_fills_in_the_tools_and_the_zone_where_a_template_has_them(self):
        (self.tools.parent / "jobs" / "timed.json").write_text(json.dumps(self.TIMED))
        code, out, err = self.jobs("new", "timed-argon", "--template", "timed", "--set", "WHO=argon")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "new: aipack/jobs/timed-argon.json written from the template timed; still to fill: "
                         "{{MODEL}}, {{ZONE}}\n")
        self.assertEqual(self.jobs("apply", "timed-argon")[0], 2)
        self.assertEqual(self.jobs("new", "timed-argon", "--template", "timed")[0], 2)
        code, out, err = self.jobs("new", "timed-argon", "--template", "timed", "--force", *self.TIMED_FILL,
                                   "--set", "ZONE=Europe/London")
        self.assertEqual((code, out), (0, "new: aipack/jobs/timed-argon.json written from the template timed\n"), err)
        job = self.written("timed-argon")
        self.assertEqual(list(job), list(self.module("kaggle_jobs").FIELDS))
        self.assertEqual((job["name"], job["model"], job["run_usd"]), ("timed-argon", "hub/vendor/small", 1))
        self.assertEqual(job["trigger"], 'cron "0 7 * * *" Europe/London')
        # the tools as this project has them: a copied plugin's, inside the pack
        self.assertEqual(job["prompt"], f"From {self.root}, run python3 aipack/plugins/kaggle/tools/kaggle_lb.py for "
                         "argon.")
        self.assertNotIn("{{", json.dumps(job))
        call = json.loads(self.jobs("show", "timed-argon", "--tool")[1])
        self.assertEqual((call["job"], call["model"], call["timeout"]), ("timed-argon", "hub/vendor/small", "10m"))
        self.assertNotIn("host", call)
        # a reviewer's model is filled in only where a template asks for it: this one has no such placeholder
        self.settings(private={"kaggle.review.pool": {"argon": {"model": "p/m", "variant": "high"}}})
        code, _out, err = self.jobs("new", "t", "--template", "timed", *self.TIMED_FILL, "--set", "REVIEWER=argon")
        self.assertEqual(code, 2)
        self.assertIn("the template timed has no placeholder REVIEWER", err)

    def test_new_takes_the_zone_from_the_packs_settings(self):
        (self.tools.parent / "jobs" / "timed.json").write_text(json.dumps(self.TIMED))
        self.settings(defaults={"owner.timezone": "America/Los_Angeles"})
        (self.root / "aipack" / ".memory").rmdir()
        code, out, err = self.jobs("new", "timed-argon", "--template", "timed", *self.TIMED_FILL)
        self.assertEqual((code, out), (0, "new: aipack/jobs/timed-argon.json written from the template timed\n"), err)
        job = self.written("timed-argon")
        self.assertEqual(job["trigger"], 'cron "0 7 * * *" America/Los_Angeles')
        self.assertEqual(job["description"], "Daily at 07:00 America/Los_Angeles")
        # the private setting wins, and --set wins over both
        self.settings(private={"owner.timezone": "Asia/Tokyo"}, defaults={"owner.timezone": "America/Los_Angeles"})
        self.assertEqual(self.jobs("new", "a", "--template", "timed", *self.TIMED_FILL)[0], 0)
        self.assertEqual(self.written("a")["trigger"], 'cron "0 7 * * *" Asia/Tokyo')
        self.assertEqual(self.jobs("new", "b", "--template", "timed", *self.TIMED_FILL, "--set", "ZONE=UTC")[0], 0)
        self.assertEqual(self.written("b")["trigger"], 'cron "0 7 * * *" UTC')

    def test_a_linked_plugins_tools_are_named_by_their_full_path(self):
        # the tool run from a plugin folder outside the project, as a linked plugin's is, with the project named
        linked = self.tmp / "linked" / "kaggle" / "shared"
        (linked / "tools").mkdir(parents=True)
        (linked / "jobs").mkdir()
        shutil.copyfile(TOOLS / "kaggle_jobs.py", linked / "tools" / "kaggle_jobs.py")
        (linked / "jobs" / "timed.json").write_text(json.dumps(self.TIMED))
        p = subprocess.run([sys.executable, str(linked / "tools" / "kaggle_jobs.py"), "new", "timed-argon",
                            "--template", "timed", *self.TIMED_FILL, "--set", "ZONE=UTC", "--root", str(self.root)],
                           capture_output=True, text=True, env=self.env, cwd=self.tmp)
        self.assertEqual((p.returncode, p.stdout),
                         (0, "new: aipack/jobs/timed-argon.json written from the template timed\n"), p.stderr)
        self.assertEqual(self.written("timed-argon")["prompt"],
                         f"From {self.root}, run python3 {linked}/tools/kaggle_lb.py for argon.")

    def test_the_plugins_own_tool_writes_a_review_job_into_the_project_named(self):
        # the live copy, with the plugin's own template and the project's pool: what a linked project runs
        self.settings(private={"kaggle.review.pool": {"argon": {"model": "hub/vendor/reviewer-2", "variant": "max"}}})
        p = subprocess.run([sys.executable, str(TOOLS / "kaggle_jobs.py"), "new", "review-argon", "--template",
                            "plan-review", "--set", "REVIEWER=argon", "--root", str(self.root)],
                           capture_output=True, text=True, env=self.env, cwd=self.tmp)
        self.assertEqual((p.returncode, p.stdout), (0, self.WRITTEN % "review-argon"), p.stderr)
        job = self.written("review-argon")
        self.assertEqual((job["name"], job["model"], job["variant"]),
                         ("review-argon", "hub/vendor/reviewer-2", "max"))
        self.assertIn(f"the project in {self.root} (this folder)", job["prompt"])
        self.assertNotIn("{{", json.dumps(job))

    def test_new_refuses_what_it_cannot_use(self):
        cases = {"an unknown template": (["x", "--template", "none"], "no template none"),
                 "a bad name": (["a/b", "--template", "plan-review"], "not a file name"),
                 "a bad pair": (["x", "--template", "plan-review", "--set", "REVIEWER"], "--set takes KEY=VALUE"),
                 "an unknown key": (["x", "--template", "plan-review", "--set", "MODEL=m"],
                                    "the template plan-review has no placeholder MODEL"),
                 # what the template of the retired runner took, and what this one never fills in
                 "the old keys": (["x", "--template", "plan-review", "--set", "REVIEWER=x", "--set", "JOB_MODEL=m",
                                   "--set", "PACKAGE_FOLDER=f", "--set", "ZONE=UTC", "--set", "TOOLS=t"],
                                  "the template plan-review has no placeholder JOB_MODEL, PACKAGE_FOLDER, TOOLS, "
                                  "ZONE")}
        for name, (args, words) in cases.items():
            with self.subTest(name):
                code, _out, err = self.jobs("new", *args)
                self.assertEqual(code, 2)
                self.assertIn(words, err)
        self.assertFalse(self.file("x").exists())


class StandardJobTests(Jobs):
    """The templates of the standard set of jobs: each starts from a job agent's file, and names no model and no
    cap."""

    ANY, NA = "allowed|held|n/a", "n/a"
    # template: (the job agent its runs act as, its time limit, what its done call takes as --launch)
    JOBS = {"build-large": ("build", "3h", ANY), "build-small": ("build", "3h", ANY),
            "runner": ("runner", "24h", ANY), "research": ("research", "90m", ANY), "review": ("review", "2h", ANY),
            "experiment-pdf": ("reports", "1h", NA), "plan-pdf": ("reports", "1h", NA),
            "dashboard": ("dashboard", "10m", NA)}
    PLACEHOLDERS = {"MODEL", "VARIANT", "RUN_USD", "PACK", "TOOLS", "COMPETITION"}
    START = ("The text added to this run names the run record's ID and the brief, a file. First step: python3 -B "
             "{{TOOLS}}/kaggle_runs.py {{COMPETITION}} start ID.")
    DONE = ("Before finishing, record the result, a failure too: python3 -B {{TOOLS}}/kaggle_runs.py {{COMPETITION}} done ID "
            "--ran yes|no --test pass|fail|none --launch %s --result TEXT --evidence PATH --needs none|master|owner "
            "--next TEXT")
    WRITTEN = "new: aipack/jobs/%s.json written from the template %s\n"
    FILL = ("COMPETITION=demo", "RUN_USD=4", "MODEL=hub/m", "VARIANT=high")
    AGENTS = ("build", "runner", "research", "review", "reports", "dashboard")

    def new(self, name, *sets, template=None, force=False):
        args = [x for pair in sets for x in ("--set", pair)] + (["--force"] if force else [])
        return self.jobs("new", name, "--template", template or name, *args)

    def test_the_project_type_seeds_a_compact_brief_for_each_job_agent_and_the_main_agents(self):
        """A new project gets the briefs from the project type's overlay: one for every agent a template starts
        from, compact, and the planner's and the dispatcher's beside the master's."""
        seeds = TOOLS.parent.parent / "project-types" / "competition" / "{{PACK}}"
        if not seeds.is_dir():
            self.skipTest("the project type is not beside this copy of the plugin")
        self.assertEqual(sorted(f.name for f in (seeds / "jobs").glob("*.agent.md")),
                         sorted(f"{agent}.agent.md" for agent in self.AGENTS))
        for agent in self.AGENTS:
            with self.subTest(agent):
                text = (seeds / "jobs" / f"{agent}.agent.md").read_text()
                self.assertTrue(text.startswith("---\ndescription: "), text[:40])
                self.assertLessEqual(len(text.splitlines()), 40, "a job agent is compact: about 30 lines")
                self.assertEqual(set(re.findall(r"\{\{([A-Za-z0-9_]+)\}\}", text)), {"PACK", "ANSWER_COMPETITION"})
                self.assertIn("{{PACK}}/plugins/kaggle/tools/kaggle_runs.py {{ANSWER_COMPETITION}} done ID", text)
                for part in ("**Owns:**", "**Works from:**", "**Returns:**", "**Never:**"):
                    self.assertIn(part, text)
                description = text.splitlines()[1]
                for name, (starts_from, _timeout, _launch) in self.JOBS.items():
                    if starts_from == agent:
                        self.assertIn(name, description)
        dispatcher = (seeds / "dispatcher.agent.md").read_text()
        for name, (agent, _timeout, _launch) in self.JOBS.items():
            self.assertIn(f"| `{name}` | `{agent}` |", dispatcher)
        self.assertIn("Act as `{{PACK}}/jobs/<agent>.agent.md`", dispatcher)
        planner = (seeds / "planner.agent.md").read_text()
        self.assertIn("Morning plan review", planner)
        for brief in (dispatcher, planner):
            self.assertTrue(brief.startswith("---\ndescription: "))
        self.assertEqual(sorted(f.name for f in seeds.glob("*.agent.md")), ["dispatcher.agent.md", "planner.agent.md"])

    def test_no_shared_file_uses_a_placeholder_that_a_copy_into_a_pack_fills(self):
        """The framework fills its own placeholders when it copies the plugin's shared files into a project's pack
        ({{SLUG}} becomes the project's name, not the competition's), so a template of this plugin may use none of
        them but {{PACK}}, which is meant to become the pack folder's name."""
        filled = {"SLUG", "NAME", "TYPE", "MODE", "FRAMEWORK_VERSION", "DATE", "PRIMARY", "PRIMARY_TITLE", "PLUGINS",
                  "DESCRIPTION", "WORKSPACES", "AGENTS"}
        shared = TOOLS.parent
        for path in sorted(p for p in shared.rglob("*") if p.is_file() and p.suffix in (".json", ".py", ".md", ".sh")):
            with self.subTest(str(path.relative_to(shared))):
                found = set(re.findall(r"\{\{([A-Z_]+)\}\}", path.read_text(errors="replace")))
                self.assertEqual(found & filled, set())

    def test_each_template_starts_from_its_agent_file_and_names_no_model_and_no_cap(self):
        m = self.module("kaggle_jobs")
        self.assertEqual(sorted({agent for agent, _timeout, _launch in self.JOBS.values()}), sorted(self.AGENTS))
        for name, (agent, timeout, launch) in self.JOBS.items():
            with self.subTest(name):
                text = (TOOLS.parent / "jobs" / f"{name}.json").read_text()
                doc = json.loads(text)
                self.assertEqual(list(doc)[:2], ["_rev", "_comment"])
                self.assertEqual([k for k in doc if not k.startswith("_")], list(m.FIELDS))
                self.assertEqual(set(m.PLACEHOLDER_RE.findall(text)), self.PLACEHOLDERS)
                # the job is named as its file, and its runs act as the job agent: the prompt starts with its file
                self.assertEqual(doc["name"], name)
                start = f"Act as {{{{PACK}}}}/jobs/{agent}.agent.md"
                self.assertTrue(doc["prompt"].startswith(start), doc["prompt"][:80])
                self.assertIn(doc["prompt"][len(start)], ".,")
                # then the run's record: started first, and closed with the done call the prompt ends with
                self.assertIn(f". {self.START} ", doc["prompt"])
                self.assertTrue(doc["prompt"].endswith(". " + self.DONE % launch), doc["prompt"][-250:])
                self.assertNotIn("\n", doc["prompt"])
                # started by the dispatcher, never on a clock; an agent's own job names no host
                self.assertEqual((doc["trigger"], doc["timeout"], doc["host"], doc["to"], doc["keep_session"]),
                                 ("fire-only", timeout, "", "", False))
                # the model and the cap are the owner's and the master's choice: the template leaves them open
                self.assertEqual((doc["model"], doc["variant"], doc["run_usd"]),
                                 ("{{MODEL}}", "{{VARIANT}}", "{{RUN_USD}}"))
                # and names neither anywhere: no dollar figure, and no word with a slash in what a run is told but
                # the pack's and the tools' paths and the done call's n/a
                self.assertNotIn("$", text)
                slashed = [w for w in f"{doc['prompt']} {doc['description']}".split() if "/" in w]
                self.assertEqual([w for w in slashed if not w.startswith(("{{PACK}}/", "{{TOOLS}}/"))
                                  and w not in (self.ANY, self.NA)], [])
                self.assertTrue(doc["description"].strip())
                # the comment says how the job is made and set
                comment = " ".join(doc["_comment"])
                for words in (f"Template of the job {name}. Its runs act as the job agent {agent}:",
                              f'"Act as {{{{PACK}}}}/jobs/{agent}.agent.md"',
                              f"`kaggle_jobs.py new {name} --template {name} --set COMPETITION=<slug> --set "
                              "RUN_USD=<dollars>`", '"kaggle.job_models"', "the plugin names none",
                              f"`kaggle_jobs.py show {name} --tool`"):
                    self.assertIn(words, comment)
                self.assertLessEqual(max(len(line) for line in doc["_comment"]), 110)

    def test_the_tools_own_text_and_its_help_name_every_template(self):
        names = sorted(p.stem for p in (TOOLS.parent / "jobs").glob("*.json"))
        self.assertEqual(names, sorted([*self.JOBS, "plan-review"]))
        code, out, _err = self.jobs("new", "--help")
        self.assertEqual(code, 0)
        doc = self.module("kaggle_jobs").__doc__
        for name in names:
            with self.subTest(name):
                # the help breaks its lines where it likes, at a hyphen too
                self.assertIn(name, "".join(out.split()))
                self.assertIn(name, doc)
        for key in ("COMPETITION", "RUN_USD", "MODEL", "VARIANT"):
            self.assertIn(key, out)
            self.assertIn("{{%s}}" % key, doc)

    def test_new_with_every_value_writes_a_complete_job_that_can_be_set(self):
        self.agent(*self.AGENTS)
        code, out, err = self.new("build-small", *self.FILL)
        self.assertEqual((code, out), (0, self.WRITTEN % ("build-small", "build-small")), err)
        job = self.written("build-small")
        self.assertEqual(list(job), list(self.module("kaggle_jobs").FIELDS))
        self.assertEqual((job["name"], job["host"], job["model"], job["variant"], job["trigger"], job["timeout"]),
                         ("build-small", "", "hub/m", "high", "fire-only", "3h"))
        # the cap is a number in the file, not the text that was given
        self.assertIs(type(job["run_usd"]), int)
        self.assertEqual(job["run_usd"], 4)
        self.assertIn('\n "run_usd": 4,\n', self.file("build-small").read_text())
        # the pack, the tools as this project has them, and the competition are filled in
        self.assertTrue(job["prompt"].startswith("Act as aipack/jobs/build.agent.md. The text added to this run"))
        self.assertIn("First step: python3 -B aipack/plugins/kaggle/tools/kaggle_runs.py demo start ID.",
                      job["prompt"])
        self.assertIn("aipack/plugins/kaggle/tools/kaggle_runs.py demo done ID --ran yes|no", job["prompt"])
        self.assertNotIn("{{", json.dumps(job))
        # nothing is left to fill, so the agent that owns the jobs can set it as its own
        code, out, err = self.jobs("show", "build-small", "--tool")
        self.assertEqual(code, 0, err)
        call = json.loads(out)
        self.assertEqual({k: v for k, v in call.items() if k not in ("prompt", "description")}, {
            "action": "job_set", "job": "build-small", "model": "hub/m", "variant": "high", "trigger": "fire-only",
            "run_usd": 4, "timeout": "3h", "opencode_agent": "default", "keep_session": False, "max_runs": 1})
        self.assertEqual((call["prompt"], call["description"]), (job["prompt"], job["description"]))
        self.assertEqual(self.cli_calls(), [])
        self.assertIn("build-small  build-small  pack only; trigger fire-only", self.jobs("list")[1])

    def test_every_template_fills_in_whole(self):
        self.agent(*self.AGENTS)
        for name, (agent, timeout, launch) in self.JOBS.items():
            with self.subTest(name):
                code, out, err = self.new(name, *self.FILL)
                self.assertEqual((code, out), (0, self.WRITTEN % (name, name)), err)
                job = self.written(name)
                self.assertNotIn("{{", json.dumps(job))
                self.assertTrue(job["prompt"].startswith(f"Act as aipack/jobs/{agent}.agent.md"))
                self.assertTrue(job["prompt"].endswith(
                    f"aipack/plugins/kaggle/tools/kaggle_runs.py demo done ID --ran yes|no --test pass|fail|none "
                    f"--launch {launch} --result TEXT --evidence PATH --needs none|master|owner --next TEXT"))
                call = json.loads(self.jobs("show", name, "--tool")[1])
                self.assertEqual((call["job"], call["model"], call["variant"], call["run_usd"], call["timeout"]),
                                 (name, "hub/m", "high", 4, timeout))
        # each starts from an agent file that is there: list has nothing to say of any
        rows = json.loads(self.jobs("list", "--json")[1])["jobs"]
        self.assertEqual({r["file"]: (r["agent"], r["agent_file"]) for r in rows if r["file"]},
                         {name: (agent, True) for name, (agent, _timeout, _launch) in self.JOBS.items()})
        self.assertNotIn("agent file", self.jobs("list")[1])

    def test_the_calls_a_prompt_names_are_ones_the_runs_tool_takes(self):
        self.agent(*self.AGENTS)
        # a run makes each choice and fills in each word; here no autocode is asked who runs it
        picks = {"yes|no": "yes", "pass|fail|none": "pass", self.ANY: "held", "TEXT": "Done, 12 checks pass.",
                 "PATH": "__out/r1/report.md", "none|master|owner": "none"}
        env = {**self.env, "KAGGLE_RUNS_AUTOCODE": "off"}
        for name, launch in (("build-small", "held"), ("plan-pdf", "n/a")):
            with self.subTest(name):
                self.assertEqual(self.new(name, *self.FILL)[0], 0)
                # the two calls of the prompt: the first step, which ends its sentence, and the close, which ends it
                first, last = (part.split() for part in self.written(name)["prompt"].split("python3 -B ")[1:])
                start, done = [word.rstrip(".") for word in first[:4]], last
                self.assertEqual((start[1:], done[:4]), (["demo", "start", "ID"], [start[0], "demo", "done", "ID"]))
                run = f"r-{name}"
                self.assertEqual(self.tool("kaggle_runs.py", "demo", "new", run, "--what", "One brief", "--owner",
                                           name)[0], 0)
                for call in (start, done):
                    p = subprocess.run([sys.executable, "-B", *({**picks, "ID": run}.get(w, w) for w in call)],
                                       cwd=self.root, env=env, capture_output=True, text=True, timeout=120)
                    self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(p.stdout, f"{run}: done (ran yes, test pass, launch {launch})\n")

    def test_new_takes_the_model_and_variant_from_the_packs_models_by_job(self):
        self.agent(*self.AGENTS)
        self.settings(private={"kaggle.job_models": {"build-*": "p/any#low", "build-small": "p/m#high",
                                                     "runner": "q/n", " re* ": " r/o # max ", "*-pdf": "s/p"}})
        cases = {"build-small": ("p/m", "high"),  # the entry of that very name, though a pattern before it matches
                 "build-large": ("p/any", "low"),  # else the first pattern that matches
                 "runner": ("q/n", ""),  # a model with no variant named: the variant is empty, not left open
                 "review": ("r/o", "max"), "research": ("r/o", "max"), "plan-pdf": ("s/p", "")}
        for name, want in cases.items():
            with self.subTest(name):
                code, out, err = self.new(name, "COMPETITION=demo", "RUN_USD=4")
                self.assertEqual((code, out), (0, self.WRITTEN % (name, name)), err)
                job = self.written(name)
                self.assertEqual((job["model"], job["variant"]), want)
                self.assertNotIn("{{", json.dumps(job))
        self.assertEqual(json.loads(self.jobs("show", "build-small", "--tool")[1])["variant"], "high")
        self.assertEqual(json.loads(self.jobs("show", "runner", "--tool")[1])["variant"], "default")
        # a job the setting does not name: both stay open, and a variant alone does not make the model known
        left = "; still to fill: {{MODEL}}, {{VARIANT}}\n"
        self.assertEqual(self.new("dashboard", "COMPETITION=demo", "RUN_USD=4")[1],
                         (self.WRITTEN % ("dashboard", "dashboard"))[:-1] + left)
        self.assertEqual([self.written("dashboard")[f] for f in ("model", "variant")], ["{{MODEL}}", "{{VARIANT}}"])
        self.assertEqual(self.new("dashboard", "COMPETITION=demo", "RUN_USD=4", "VARIANT=max", force=True)[1],
                         (self.WRITTEN % ("dashboard", "dashboard"))[:-1] + "; still to fill: {{MODEL}}\n")
        # the entry is the one of the file's name, whatever template the file is made from
        self.assertEqual(self.new("runner-2", "COMPETITION=demo", "RUN_USD=4", template="runner")[0], 0)
        self.assertEqual(self.written("runner-2")["model"], "{{MODEL}}")
        self.assertEqual(self.new("build-2", "COMPETITION=demo", "RUN_USD=4", template="runner")[0], 0)
        self.assertEqual([self.written("build-2")[f] for f in ("name", "model", "variant")], ["runner", "p/any", "low"])
        # the setting in the defaults is used when the private settings name none
        self.settings(private={"owner.timezone": "Asia/Tokyo"}, defaults={"kaggle.job_models": {"*": "d/m#mid"}})
        self.assertEqual(self.new("dashboard", "COMPETITION=demo", "RUN_USD=4", force=True)[1],
                         self.WRITTEN % ("dashboard", "dashboard"))
        self.assertEqual([self.written("dashboard")[f] for f in ("model", "variant")], ["d/m", "mid"])

    def test_a_set_model_wins_over_the_packs_models_by_job(self):
        self.agent("build")
        self.settings(private={"kaggle.job_models": {"build-small": "p/m#high"}})
        cases = {"the variant": (["VARIANT=max"], ("p/m", "max")),
                 "an empty variant": (["VARIANT="], ("p/m", "")),
                 # the setting's variant goes only with the setting's model: another model does not take it
                 "another model": (["MODEL=q/n"], ("q/n", "")),
                 "the setting's own model, named by hand": (["MODEL=p/m"], ("p/m", "high")),
                 "both": (["MODEL=q/n", "VARIANT=max"], ("q/n", "max")),
                 "both, the variant empty": (["MODEL=q/n", "VARIANT="], ("q/n", ""))}
        for name, (sets, want) in cases.items():
            with self.subTest(name):
                code, out, err = self.new("build-small", "COMPETITION=demo", "RUN_USD=4", *sets, force=True)
                self.assertEqual((code, out), (0, self.WRITTEN % ("build-small", "build-small")), err)
                job = self.written("build-small")
                self.assertEqual((job["model"], job["variant"]), want)
                self.assertNotIn("{{", json.dumps(job))

    def test_a_setting_that_is_not_models_by_job_is_not_used(self):
        self.agent("build")
        left = (self.WRITTEN % ("build-small", "build-small"))[:-1] + "; still to fill: {{MODEL}}, {{VARIANT}}\n"
        # not an object, an entry that is no model, and one such entry beside a good one: the hourly pass reports
        # the setting, and new takes nothing from it
        for models in (["build-small", "p/m"], "p/m", 5, {"build-small": 5}, {"build-small": ""},
                       {"build-small": ["p/m"]}, {"build-small": "p/m#"}, {"build-small": "#high"},
                       {"build-small": "p/m#high", "runner": None}, {"build-small": "p/m", " ": "q/n"}, {}, None):
            with self.subTest(models=models):
                self.settings(private={"kaggle.job_models": models})
                code, out, err = self.new("build-small", "COMPETITION=demo", "RUN_USD=4", force=True)
                self.assertEqual((code, out), (0, left), err)
        # a model given by hand still makes the job whole
        self.assertEqual(self.new("build-small", *self.FILL, force=True)[1],
                         self.WRITTEN % ("build-small", "build-small"))
        # a template without these placeholders takes nothing from the setting, and still refuses the keys
        self.settings(private={"kaggle.job_models": {"*": "p/m#high"}})
        code, out, err = self.jobs("new", "review-x", "--template", "plan-review", "--set", "REVIEWER=x")
        self.assertEqual((code, out), (0, "new: aipack/jobs/review-x.json written from the template plan-review; "
                                       "still to fill: {{REVIEW_MODEL}}, {{REVIEW_VARIANT}}\n"), err)
        code, _out, err = self.jobs("new", "review-y", "--template", "plan-review", "--set", "REVIEWER=y", "--set",
                                    "MODEL=p/m")
        self.assertEqual(code, 2)
        self.assertIn("the template plan-review has no placeholder MODEL", err)

    def test_the_cap_is_a_number_above_zero_in_the_file(self):
        self.agent("build")
        for bad in ("0", "-1", "abc", "", "0.0", "nan", "inf", "4 dollars", "$4"):
            with self.subTest(bad):
                code, out, err = self.new("build-small", "COMPETITION=demo", f"RUN_USD={bad}", "MODEL=hub/m")
                self.assertEqual((code, out), (2, ""))
                self.assertIn("kaggle_jobs: --set RUN_USD takes the most a run may spend, a number above zero, not "
                              f"{bad!r}", err)
        self.assertFalse(self.file("build-small").exists())
        for given, want in {"25": 25, "4": 4, "2.5": 2.5, "4.0": 4, "0.5": 0.5}.items():
            with self.subTest(given):
                self.assertEqual(self.new("build-small", "COMPETITION=demo", f"RUN_USD={given}", "MODEL=hub/m",
                                          force=True)[0], 0)
                self.assertEqual(self.written("build-small")["run_usd"], want)
                self.assertIs(type(self.written("build-small")["run_usd"]), type(want))
                self.assertEqual(json.loads(self.jobs("show", "build-small", "--tool")[1])["run_usd"], want)

    def test_a_job_without_its_cap_is_never_set(self):
        self.agent("build")
        code, out, err = self.new("build-small", "COMPETITION=demo", "MODEL=hub/m")
        self.assertEqual((code, out), (0, (self.WRITTEN % ("build-small", "build-small"))[:-1]
                                       + "; still to fill: {{RUN_USD}}\n"), err)
        # the placeholder stays in the file as it is, and the file is refused wherever a job would be set from it
        self.assertEqual(self.written("build-small")["run_usd"], "{{RUN_USD}}")
        refused = "build-small.json still has placeholders: {{RUN_USD}} (run_usd)"
        code, out, err = self.jobs("show", "build-small", "--tool")
        self.assertEqual((code, out), (2, ""))
        self.assertIn(refused, err)
        self.file("build-small").write_text(json.dumps({**self.written("build-small"), "host": "box:demo:a487b5d0"}))
        code, _out, err = self.jobs("apply", "build-small")
        self.assertEqual(code, 2)
        self.assertIn(refused, err)
        self.assertEqual(self.cli_calls(), [])
        self.assertIn("build-small  build-small  pack only; placeholders left: RUN_USD; trigger fire-only",
                      self.jobs("list")[1])
        # the competition has no value of its own either: only --set names it
        code, out, _err = self.new("build-small", "RUN_USD=4", "MODEL=hub/m", force=True)
        self.assertEqual(out, (self.WRITTEN % ("build-small", "build-small"))[:-1] + "; still to fill: {{COMPETITION}}\n")
        self.assertEqual(self.jobs("show", "build-small", "--tool")[0], 2)

    def test_new_says_when_the_jobs_agent_file_is_not_in_the_pack(self):
        written = (self.WRITTEN % ("plan-pdf", "plan-pdf"))[:-1]
        missing = "; its agent file aipack/jobs/reports.agent.md is missing: a run reads its role from it\n"
        code, out, err = self.new("plan-pdf", *self.FILL)
        self.assertEqual((code, out), (0, written + missing), err)
        self.assertTrue(self.file("plan-pdf").exists())
        # it comes last, after what is still to fill
        code, out, err = self.new("plan-pdf", "COMPETITION=demo", force=True)
        self.assertEqual((code, out), (0, written + "; still to fill: {{MODEL}}, {{RUN_USD}}, {{VARIANT}}" + missing),
                         err)
        # another agent's file does not stand in for it; its own does
        self.agent("build")
        self.assertEqual(self.new("plan-pdf", *self.FILL, force=True)[1], written + missing)
        self.agent("reports")
        code, out, err = self.new("plan-pdf", *self.FILL, force=True)
        self.assertEqual((code, out), (0, written + "\n"), err)
        # a job that starts from no agent file has none to miss: an outside reviewer's
        code, out, err = self.jobs("new", "review-x", "--template", "plan-review", "--set", "REVIEWER=x", "--set",
                                   "REVIEW_MODEL=p/m")
        self.assertEqual((code, out), (0, "new: aipack/jobs/review-x.json written from the template plan-review\n"),
                         err)


class AgentFileTests(Jobs):
    """A job starts from an agent file: its prompt begins with "Act as <pack>/jobs/<agent>.agent.md"."""

    def test_what_counts_as_starting_from_an_agent_file(self):
        m = self.module("kaggle_jobs")
        pack = self.root / "aipack"
        cases = {"Act as aipack/jobs/build.agent.md. Read only that brief.": "build",
                 "Act as aipack/jobs/reports.agent.md, the one author of the experiment reports.": "reports",
                 "Act as aipack/jobs/review.agent.md": "review",
                 # white space may come first, and a backtick may open the path
                 "\n  Act as `aipack/jobs/review.agent.md`. Review the candidate.": "review",
                 "Act as aipack/jobs/gpu-2_b.v1.agent.md.": "gpu-2_b.v1",
                 # anything else at the start is no agent file
                 "Please act as aipack/jobs/build.agent.md.": None,
                 "act as aipack/jobs/build.agent.md.": None,
                 "You are a builder. Act as aipack/jobs/build.agent.md.": None,
                 "Act as other/jobs/build.agent.md.": None,
                 "Act as {{PACK}}/jobs/build.agent.md.": None,
                 "Act as aipack/build.agent.md.": None,
                 "Act as aipack/jobs/sub/build.agent.md.": None,
                 "Act as aipack/jobs/build.md.": None,
                 "Act as aipack/jobs/build.agent.mdx.": None,
                 "Act as aipack/jobs/.agent.md.": None,
                 "Act as the builder.": None, PROMPT: None, "": None}
        for prompt, want in cases.items():
            with self.subTest(prompt):
                self.assertEqual(m.agent_of({"prompt": prompt}, pack), want)
        for job in ({}, {"prompt": None}, {"prompt": 5}):
            self.assertIsNone(m.agent_of(job, pack))
        # the pack's folder is taken by its name, letter for letter
        self.assertEqual(m.agent_of({"prompt": "Act as ai.pack/jobs/build.agent.md."}, Path("ai.pack")), "build")
        self.assertIsNone(m.agent_of({"prompt": "Act as aixpack/jobs/build.agent.md."}, Path("ai.pack")))

    def test_list_names_a_job_that_starts_from_no_agent_file_or_from_one_that_is_missing(self):
        self.agent("build")
        self.put("build-small", prompt="Act as aipack/jobs/build.agent.md. Read only that brief.")
        self.put("runner", prompt="Act as `aipack/jobs/runner.agent.md`. Read only that brief.")
        self.put("worker")
        self.server(jobs=[self.job("kaggle:demo:master:review-astra")])
        code, out, err = self.jobs("list")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "3 job file(s) in aipack/jobs; 1 job(s) on the server run in this project's folder",
            # an agent file that is there: nothing is said
            "build-small  build-small  pack only; trigger fire-only",
            "runner       runner  pack only; agent file missing: aipack/jobs/runner.agent.md; trigger fire-only",
            f"worker       worker  pack only{NO_AGENT}; trigger fire-only",
            # a job that is only on the server has no file to judge
            "-            kaggle:demo:master:review-astra  server only (kaggle_jobs.py backup review-astra); trigger "
            "fire-only"])
        doc = json.loads(self.jobs("list", "--json")[1])
        self.assertEqual([(j["file"], j.get("agent", "-"), j.get("agent_file", "-")) for j in doc["jobs"]],
                         [("build-small", "build", True), ("runner", "runner", False), ("worker", None, None),
                          (None, "-", "-")])
        # the file appears, and the note goes
        self.agent("runner")
        self.assertIn("runner       runner  pack only; trigger fire-only", self.jobs("list")[1])
        self.assertIs(json.loads(self.jobs("list", "--json")[1])["jobs"][1]["agent_file"], True)

    def test_the_note_stands_with_the_others_and_where_the_server_is_not_read(self):
        self.put("review-astra", name="review-astra", run_usd=5, description="",
                 prompt="Act as aipack/jobs/review.agent.md. Review {{WHAT}}.")
        code, out, _err = self.jobs("list")
        self.assertEqual(code, 0)
        self.assertIn("review-astra  kaggle:demo:master:review-astra  differs: prompt, run_usd; placeholders left: "
                      "WHAT; agent file missing: aipack/jobs/review.agent.md; trigger fire-only", out)
        self.server(mode="agent")
        code, out, _err = self.jobs("list")
        self.assertEqual(code, 0)
        self.assertIn("review-astra  review-astra  not compared; placeholders left: WHAT; agent file missing: "
                      "aipack/jobs/review.agent.md; trigger fire-only", out)
        row = json.loads(self.jobs("list", "--json")[1])["jobs"][0]
        self.assertEqual((row["agent"], row["agent_file"], row["placeholders"]), ("review", False, ["WHAT"]))

    def test_the_agent_file_is_looked_for_in_the_packs_own_folder_whatever_its_name(self):
        # a second project, whose pack is the folder ai; no job of the server runs in it
        other = self.tmp / "renamed"
        (other / "ai" / "jobs").mkdir(parents=True)
        (other / "ai" / "manifest.json").write_text(PACK_MANIFEST)
        (other / "ai" / "jobs" / "build.agent.md").write_text("**Owns:** one brief.\n")
        for stem, prompt in (("a", "Act as ai/jobs/build.agent.md."), ("b", "Act as ai/jobs/runner.agent.md."),
                             ("c", "Act as aipack/jobs/build.agent.md.")):
            (other / "ai" / "jobs" / f"{stem}.json").write_text(json.dumps(
                {"name": stem, "host": "", "model": "hub/m", "prompt": prompt, "trigger": "fire-only"}))
        code, out, err = self.jobs("list", "--root", str(other))
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), [
            "3 job file(s) in ai/jobs; 0 job(s) on the server run in this project's folder",
            "a     a  pack only; trigger fire-only",
            "b     b  pack only; agent file missing: ai/jobs/runner.agent.md; trigger fire-only",
            'c     c  pack only; no agent file (its prompt does not start with "Act as ai/jobs/<name>.agent.md"); '
            "trigger fire-only"])
        # and new fills in that name, and looks there
        code, out, err = self.jobs("new", "runner", "--template", "runner", "--set", "COMPETITION=demo", "--set",
                                   "RUN_USD=4", "--set", "MODEL=hub/m", "--root", str(other))
        self.assertEqual((code, out), (0, "new: ai/jobs/runner.json written from the template runner; its agent file "
                                       "ai/jobs/runner.agent.md is missing: a run reads its role from it\n"), err)
        job = json.loads((other / "ai" / "jobs" / "runner.json").read_text())
        self.assertTrue(job["prompt"].startswith("Act as ai/jobs/runner.agent.md. "))
        self.assertIn(f"python3 -B {self.tools}/kaggle_runs.py demo start ID.", job["prompt"])


class PlaceTests(Jobs):
    def test_outside_a_project_it_stops(self):
        code, _out, err = self.tool("kaggle_jobs.py", "list", "--root", str(self.tmp))
        self.assertEqual(code, 2)
        self.assertIn("no project here", err)


if __name__ == "__main__":
    unittest.main()
