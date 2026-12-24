"""Tests for the base profile of shared/browserctl.py: `base`, `from-base` and the first step of `launch` (pytest, offline).

Every case points browserctl's state root at a temporary folder (BROWSERCTL_HOME) and builds stand-in Chrome
profiles there: a ``Local State`` file and a ``Default/`` folder whose Preferences hold an ``account_info`` when the
profile is signed in to Chrome; a ``SingletonLock`` link marks a profile as open. No browser is started (the launch
path is stopped right before Chromium would start) and ~/.solaris is never touched.

    uv run -m pytest plugins/browserctl/tests -q
"""

import importlib.util
import json
import os
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parent.parent / "shared" / "browserctl.py"
KEPT = ("Login Data", "Cookies", "Web Data", "Secure Preferences")
SKIPPED = ("Cache", "Code Cache", "GPUCache", "Service Worker", "Sessions", "History", "History-journal",
           "Favicons", "Top Sites", "Visited Links", "Session Storage", "SessionStorage")


class Stop(Exception):
    """Stands in for Chromium starting: launch() raises it once the profile is ready."""


@pytest.fixture
def bctl(tmp_path, monkeypatch):
    monkeypatch.setenv("BROWSERCTL_HOME", str(tmp_path / "browserctl"))
    monkeypatch.setenv("BROWSERCTL_PROJECT", "demo")
    spec = importlib.util.spec_from_file_location("browserctl_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "port_free", lambda port: True)
    return mod


def make_profile(bctl, project, name, *, signed=True, open_=False):
    d = bctl.profile_dir(project, name)
    (d / "Default").mkdir(parents=True)
    (d / "Local State").write_text(json.dumps({"os_crypt": {"encrypted_key": "stand-in"}}))
    prefs = {"account_info": [{"account_id": "stand-in"}]} if signed else {"profile": {"name": "x"}}
    (d / "Default" / "Preferences").write_text(json.dumps(prefs))
    for item in KEPT:
        (d / "Default" / item).write_text(item)
    (d / "Default" / "Extensions" / "ext-id").mkdir(parents=True)
    (d / "Default" / "Extensions" / "ext-id" / "manifest.json").write_text("{}")
    # only Default/'s own entries are skipped: a nested folder with a skipped name comes along
    (d / "Default" / "IndexedDB" / "Cache").mkdir(parents=True)
    (d / "Default" / "IndexedDB" / "Cache" / "site.db").write_text("site data")
    for item in SKIPPED:
        if item.endswith("journal") or item in ("History", "Favicons", "Top Sites", "Visited Links"):
            (d / "Default" / item).write_text(item)
        else:
            (d / "Default" / item).mkdir()
            (d / "Default" / item / "data").write_text(item)
    (d / "Crashpad").mkdir()  # outside Default/: not copied
    if open_:
        open_profile(d)
    return d


def open_profile(d):
    (d / "SingletonLock").symlink_to("stand-in-host-12345")  # as Chromium makes it: a link to host-pid


def set_mtime(d, seconds_ago):
    t = 1_900_000_000 - seconds_ago
    os.utime(d / "Default" / "Preferences", (t, t))


def entry(bctl, project, name):
    return bctl.load_state()["profiles"].get(bctl.key(project, name))


def leftovers(d):
    return [p.name for p in d.parent.iterdir() if p.name.startswith(".")] if d.parent.is_dir() else []


# ------------------------------------------------------------------ the copy


def test_copy_keeps_local_state_and_default_without_caches_and_history(bctl):
    base = make_profile(bctl, "autocode", "default")
    base_prefs = (base / "Default" / "Preferences").read_text()
    bctl.set_base("autocode/default")

    out = bctl.from_base("demo", "work", color="#123456")

    dst = bctl.profile_dir("demo", "work")
    assert "demo/work: made from the base profile autocode/default" in out
    assert "Chrome sign-in present: yes" in out
    assert (dst / "Local State").read_text() == (base / "Local State").read_text()
    for item in KEPT:
        assert (dst / "Default" / item).read_text() == item
    assert (dst / "Default" / "Extensions" / "ext-id" / "manifest.json").is_file()
    assert (dst / "Default" / "IndexedDB" / "Cache" / "site.db").is_file()
    for item in SKIPPED:
        assert not (dst / "Default" / item).exists(), item
    assert not (dst / "Crashpad").exists()
    assert bctl.signed_in(dst)
    assert leftovers(dst) == []
    e = entry(bctl, "demo", "work")
    assert e["cloned_from"] == "autocode/default" and e["color"] == "#123456"
    prefs = json.loads((dst / "Default" / "Preferences").read_text())
    assert prefs["browser"]["theme"]["user_color2"] == bctl.argb_signed("#123456")
    # the base itself is only read
    assert (base / "Default" / "Preferences").read_text() == base_prefs
    assert (base / "Default" / "Cache" / "data").is_file()


def test_check_changes_nothing(bctl):
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")
    assert bctl.from_base("demo", "work", check=True) == \
        "demo/work: would be made from the base profile autocode/default"
    assert not bctl.profile_dir("demo", "work").exists()
    assert entry(bctl, "demo", "work") is None


def test_refuses_when_the_source_is_open(bctl):
    make_profile(bctl, "autocode", "default", open_=True)
    make_profile(bctl, "other", "signed")  # another project's profile is never a source
    bctl.set_base("autocode/default")

    with pytest.raises(bctl.BaseProfileError) as err:
        bctl.from_base("demo", "work")

    assert err.value.code == 2
    assert "the base profile autocode/default is open" in str(err.value)
    assert not bctl.profile_dir("demo", "work").exists()
    assert entry(bctl, "demo", "work") is None


def test_refuses_when_the_source_opens_during_the_copy(bctl, monkeypatch):
    base = make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")
    copytree = bctl.shutil.copytree

    def copy_then_open(src, dst, *args, **kwargs):
        result = copytree(src, dst, *args, **kwargs)
        if Path(src) == base / "Default":  # copytree calls itself for each subfolder
            open_profile(base)
        return result

    monkeypatch.setattr(bctl.shutil, "copytree", copy_then_open)
    with pytest.raises(bctl.BaseProfileError) as err:
        bctl.from_base("demo", "work")

    assert err.value.code == 2 and "opened during the copy" in str(err.value)
    dst = bctl.profile_dir("demo", "work")
    assert not dst.exists()
    assert leftovers(dst) == []


def test_falls_back_to_the_newest_closed_signed_in_profile_of_the_project(bctl):
    make_profile(bctl, "autocode", "default", open_=True)
    set_mtime(make_profile(bctl, "demo", "older"), 300)
    set_mtime(make_profile(bctl, "demo", "newer"), 100)
    set_mtime(make_profile(bctl, "demo", "unsigned", signed=False), 10)
    set_mtime(make_profile(bctl, "demo", "busy", open_=True), 5)
    bctl.set_base("autocode/default")

    out = bctl.from_base("demo", "work")

    assert "made from demo/newer (the base profile autocode/default is open)" in out
    assert entry(bctl, "demo", "work")["cloned_from"] == "demo/newer"
    assert bctl.signed_in(bctl.profile_dir("demo", "work"))


def test_the_base_itself_is_never_made_from_a_copy(bctl):
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")
    with pytest.raises(bctl.BaseProfileError) as err:
        bctl.from_base("autocode", "default")
    assert err.value.code == 2 and "is the base profile itself" in str(err.value)


# ------------------------------------------------------------------ a profile that exists


def test_existing_profile_without_sign_in_exits_3_without_replace(bctl, capsys):
    make_profile(bctl, "autocode", "default")
    old = make_profile(bctl, "demo", "work", signed=False)
    (old / "Default" / "site-session").write_text("kept")
    bctl.set_base("autocode/default")

    assert bctl.main(["from-base", "--profile", "work"]) == 3
    assert "--replace" in capsys.readouterr().err
    assert bctl.main(["from-base", "--profile", "work", "--check"]) == 3
    assert (old / "Default" / "site-session").read_text() == "kept"
    assert not bctl.signed_in(old)


def test_existing_profile_with_sign_in_is_left_as_it_is(bctl, capsys):
    make_profile(bctl, "autocode", "default")
    work = make_profile(bctl, "demo", "work")
    (work / "Default" / "site-session").write_text("kept")
    bctl.set_base("autocode/default")

    assert bctl.main(["from-base", "--profile", "work", "--replace"]) == 0
    assert "has the owner's Chrome sign-in already" in capsys.readouterr().out
    assert (work / "Default" / "site-session").read_text() == "kept"


def test_an_open_existing_profile_is_not_replaced(bctl, capsys):
    make_profile(bctl, "autocode", "default")
    make_profile(bctl, "demo", "work", signed=False, open_=True)
    bctl.set_base("autocode/default")

    assert bctl.main(["from-base", "--profile", "work", "--replace"]) == 2
    assert "is open; stop it first" in capsys.readouterr().err


def test_replace_keeps_the_old_profile_aside(bctl, capsys):
    make_profile(bctl, "autocode", "default")
    old = make_profile(bctl, "demo", "work", signed=False)
    (old / "Default" / "site-session").write_text("old session")
    bctl.set_base("autocode/default")

    assert bctl.main(["from-base", "--profile", "work", "--replace", "--check"]) == 0
    assert "the old one would be kept aside" in capsys.readouterr().out
    assert (old / "Default" / "site-session").exists()

    assert bctl.main(["from-base", "--profile", "work", "--replace"]) == 0
    out = capsys.readouterr().out
    assert "demo/work: made from the base profile autocode/default" in out
    dst = bctl.profile_dir("demo", "work")
    assert bctl.signed_in(dst) and not (dst / "Default" / "site-session").exists()
    aside = list((bctl.home() / "replaced" / "demo").iterdir())
    assert len(aside) == 1 and aside[0].name.startswith("work-")
    assert (aside[0] / "Default" / "site-session").read_text() == "old session"
    assert f"kept at {aside[0]}" in out
    assert leftovers(dst) == []


# ------------------------------------------------------------------ base --set / --unset


def test_base_set_show_and_unset(bctl, capsys):
    assert bctl.main(["base"]) == 0
    assert "no base profile is set" in capsys.readouterr().out

    assert bctl.main(["base", "--set", "autocode/default"]) == 1  # no such folder
    assert "no profile folder" in capsys.readouterr().err
    assert bctl.get_base() is None
    assert bctl.main(["base", "--set", "autocode"]) == 1  # not PROJECT/PROFILE
    capsys.readouterr()

    make_profile(bctl, "autocode", "default")
    assert bctl.main(["base", "--set", "AutoCode/Default"]) == 0
    assert "folder yes, open no, Chrome account yes" in capsys.readouterr().out
    assert bctl.get_base() == "autocode/default"
    state = json.loads((bctl.home() / "state.json").read_text())
    assert state["base"] == "autocode/default"

    open_profile(bctl.profile_dir("autocode", "default"))
    assert bctl.main(["base"]) == 0
    assert "base profile autocode/default" in (out := capsys.readouterr().out) and "open yes" in out

    assert bctl.main(["base", "--unset"]) == 0
    assert "unset (was autocode/default)" in capsys.readouterr().out
    assert bctl.get_base() is None
    assert bctl.profile_dir("autocode", "default").is_dir()  # unsetting removes nothing


def test_base_set_on_a_profile_without_sign_in_says_so(bctl, capsys):
    make_profile(bctl, "autocode", "default", signed=False)
    assert bctl.main(["base", "--set", "autocode/default"]) == 0
    assert "Chrome account no" in (out := capsys.readouterr().out) and "until the owner signs in" in out


def test_from_base_without_a_base_set_cannot(bctl, capsys):
    assert bctl.main(["from-base", "--profile", "work"]) == 2
    assert "no base profile is set on this machine" in capsys.readouterr().err
    assert not bctl.profile_dir("demo", "work").exists()


# ------------------------------------------------------------------ the launch path


def test_launch_helper_makes_a_missing_profile_from_the_base(bctl):
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")

    note = bctl.prepare_new_profile("demo", "work")

    assert "demo/work: made from the base profile autocode/default" in note
    assert bctl.signed_in(bctl.profile_dir("demo", "work"))


def test_launch_helper_fills_the_empty_folder_init_leaves(bctl):
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")
    bctl.init("demo")
    assert not bctl.has_profile(bctl.profile_dir("demo", "default"))

    assert "made from the base profile" in bctl.prepare_new_profile("demo", "default")
    assert bctl.signed_in(bctl.profile_dir("demo", "default"))


def test_launch_helper_leaves_an_existing_profile_alone(bctl):
    make_profile(bctl, "autocode", "default")
    work = make_profile(bctl, "demo", "work", signed=False)
    bctl.set_base("autocode/default")
    assert bctl.prepare_new_profile("demo", "work") is None
    assert not bctl.signed_in(work)


def test_launch_helper_clean_skips_the_base(bctl):
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")
    assert bctl.prepare_new_profile("demo", "work", clean=True) is None
    assert not bctl.profile_dir("demo", "work").exists()


@pytest.mark.parametrize("why", ["open", "signed out", "missing"])
def test_launch_helper_refuses_a_base_that_cannot_be_used(bctl, why):
    if why != "missing":
        make_profile(bctl, "autocode", "default", signed=why != "signed out", open_=why == "open")
        bctl.set_base("autocode/default")
    else:
        make_profile(bctl, "autocode", "default")
        bctl.set_base("autocode/default")
        bctl.shutil.rmtree(bctl.profile_dir("autocode", "default"))

    with pytest.raises(bctl.BaseProfileError) as err:
        bctl.prepare_new_profile("demo", "work")

    assert err.value.code == 2
    assert "cannot be made" in str(err.value)
    assert not bctl.profile_dir("demo", "work").exists()
    assert bctl.prepare_new_profile("demo", "work", clean=True) is None


def test_launch_helper_without_a_base_starts_empty_and_says_so(bctl):
    note = bctl.prepare_new_profile("demo", "work")
    assert note == "demo/work: starts empty - no base profile is set on this machine"
    assert not bctl.profile_dir("demo", "work").exists()


@pytest.fixture
def no_chromium(bctl, monkeypatch):
    """launch() runs up to the moment Chromium would start, then raises Stop."""
    def stop():
        raise Stop

    monkeypatch.setattr(bctl, "ensure_app_bundle", stop)
    monkeypatch.setattr(bctl, "chromium_executable", stop)
    return bctl


def test_launch_makes_new_profiles_from_the_base(no_chromium):
    bctl = no_chromium
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")

    with pytest.raises(Stop):
        bctl.launch("demo", "work", headless=True)
    assert bctl.signed_in(bctl.profile_dir("demo", "work"))
    assert entry(bctl, "demo", "work")["ephemeral"] is False

    with pytest.raises(Stop):
        bctl.launch("demo", "job", headless=True, ephemeral=True)
    assert bctl.signed_in(bctl.profile_dir("demo", "job"))
    assert entry(bctl, "demo", "job")["ephemeral"] is True


def test_launch_fresh_sibling_is_made_from_the_base(no_chromium, monkeypatch):
    bctl = no_chromium
    make_profile(bctl, "autocode", "default")
    make_profile(bctl, "demo", "work", signed=False)
    bctl.set_base("autocode/default")
    bctl.mutate_state(lambda st: bctl.register_profile(st, "demo", "work").update(pid=4242))
    monkeypatch.setattr(bctl, "is_running", lambda e: e.get("pid") == 4242)

    with pytest.raises(Stop):
        bctl.launch("demo", "work", headless=True, fresh=True)

    assert bctl.signed_in(bctl.profile_dir("demo", "work-2"))
    assert entry(bctl, "demo", "work-2")["ephemeral"] is True
    assert not bctl.signed_in(bctl.profile_dir("demo", "work"))  # the busy one is untouched


def test_launch_clean_starts_an_empty_profile(no_chromium):
    bctl = no_chromium
    make_profile(bctl, "autocode", "default")
    bctl.set_base("autocode/default")

    with pytest.raises(Stop):
        bctl.launch("demo", "test", headless=True, clean=True)

    dst = bctl.profile_dir("demo", "test")
    assert dst.is_dir() and not (dst / "Local State").exists() and not bctl.signed_in(dst)


def test_launch_refuses_a_base_that_cannot_be_used(no_chromium, capsys):
    bctl = no_chromium
    make_profile(bctl, "autocode", "default", open_=True)
    bctl.set_base("autocode/default")

    with pytest.raises(bctl.BaseProfileError):
        bctl.launch("demo", "work", headless=True)
    assert not bctl.profile_dir("demo", "work").exists()
    assert entry(bctl, "demo", "work") is None

    assert bctl.main(["launch", "--profile", "work", "--headless"]) == 2
    err = capsys.readouterr().err
    assert "the base profile autocode/default is open" in err and "--clean" in err


def test_signed_in_reads_only_whether_an_account_is_present(bctl, tmp_path):
    d = tmp_path / "p"
    (d / "Default").mkdir(parents=True)
    assert not bctl.signed_in(d)
    for prefs, expected in (("{}", False), ('{"account_info": []}', False), ("not json", False),
                            ("[1]", False), ('{"account_info": [{"account_id": "a"}]}', True)):
        (d / "Default" / "Preferences").write_text(prefs)
        assert bctl.signed_in(d) is expected, prefs
