# Copyright 2026 Mikhail Yurasov <me@yurasov.me>
# SPDX-License-Identifier: Apache-2.0

"""Tests for solaris.tools.config: a setting is read from the project's files first, then the checkout's
(temporary trees only)."""

from __future__ import annotations

import json

import pytest

from solaris.tools import config as T


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "REPO_ROOT", tmp_path)
    (tmp_path / ".memory").mkdir()
    return tmp_path


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def project(root, name="demo"):
    proj = root / "projects" / "my" / name
    write(proj / "aipack" / "manifest.json", {"framework_version": "0.50.0", "project": {"slug": name}})
    (proj / "aipack" / ".memory").mkdir()
    return proj


def run(capsys, *argv):
    code = T.main([str(a) for a in argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def test_get_from_the_checkout(root, capsys):
    write(root / ".memory" / "config.json", {"autocode.id_prefix": "mysol"})
    assert run(capsys, "get", "autocode.id_prefix") == (0, "mysol\n", "")


def test_get_not_set_exits_3_and_prints_nothing(root, capsys):
    assert run(capsys, "get", "autocode.id_prefix") == (3, "", "")
    write(root / ".memory" / "config.json", {"owner.timezone": "Europe/London"})
    assert run(capsys, "get", "autocode.id_prefix") == (3, "", "")


def test_get_empty_value_is_set(root, capsys):
    write(root / ".memory" / "config.json", {"autocode.id_prefix": ""})
    assert run(capsys, "get", "autocode.id_prefix") == (0, "\n", "")


def test_get_prints_other_values_as_json(root, capsys):
    write(root / ".memory" / "config.json", {"yagni.enabled": True, "x.list": [1, "a"]})
    assert run(capsys, "get", "yagni.enabled") == (0, "true\n", "")
    assert run(capsys, "get", "x.list") == (0, '[1, "a"]\n', "")


def test_get_project_files_win_key_by_key(root, capsys):
    proj = project(root)
    pack = proj / "aipack"
    write(root / ".memory" / "config.json", {"autocode.id_prefix": "mysol", "owner.timezone": "UTC"})
    write(pack / "defaults.json", {"autocode.id_prefix": "team"})
    write(pack / ".memory" / "config.json", {"autocode.id_prefix": "me"})
    assert run(capsys, "get", "autocode.id_prefix", "--dir", proj) == (0, "me\n", "")
    assert run(capsys, "get", "owner.timezone", "--dir", proj) == (0, "UTC\n", "")
    (pack / ".memory" / "config.json").unlink()
    assert run(capsys, "get", "autocode.id_prefix", "--dir", proj) == (0, "team\n", "")
    (pack / "defaults.json").unlink()
    assert run(capsys, "get", "autocode.id_prefix", "--dir", proj) == (0, "mysol\n", "")
    assert run(capsys, "get", "autocode.id_prefix") == (0, "mysol\n", "")


def test_get_project_empty_value_overrides_the_checkout(root, capsys):
    proj = project(root)
    write(root / ".memory" / "config.json", {"autocode.id_prefix": "mysol"})
    write(proj / "aipack" / ".memory" / "config.json", {"autocode.id_prefix": ""})
    assert run(capsys, "get", "autocode.id_prefix", "--dir", proj) == (0, "\n", "")


def test_dir_without_a_pack_is_an_error(root, capsys):
    (root / "projects" / "bare").mkdir(parents=True)
    code, out, err = run(capsys, "get", "autocode.id_prefix", "--dir", root / "projects" / "bare")
    assert (code, out) == (2, "") and "no ai-pack" in err


def test_unreadable_config_is_an_error(root, capsys):
    write(root / ".memory" / "config.json", "{")
    code, out, err = run(capsys, "get", "autocode.id_prefix")
    assert (code, out) == (2, "") and "cannot read" in err
    write(root / ".memory" / "config.json", "[1]")
    code, out, err = run(capsys, "get", "autocode.id_prefix")
    assert (code, out) == (2, "") and "not a JSON object" in err


def test_set_in_the_checkout_keeps_other_keys(root, capsys):
    path = root / ".memory" / "config.json"
    write(path, {"economy.level": "full", "owner.timezone": "UTC"})
    code, out, _ = run(capsys, "set", "autocode.id_prefix", "mysol")
    assert code == 0 and "autocode.id_prefix" in out
    text = path.read_text(encoding="utf-8")
    assert text.endswith("}\n")
    assert list(json.loads(text).items()) == [("economy.level", "full"), ("owner.timezone", "UTC"),
                                              ("autocode.id_prefix", "mysol")]
    run(capsys, "set", "autocode.id_prefix", "")
    assert run(capsys, "get", "autocode.id_prefix") == (0, "\n", "")


def test_set_in_a_project_writes_its_private_config(root, capsys):
    proj = project(root)
    write(root / ".memory" / "config.json", {"autocode.id_prefix": "mysol"})
    assert run(capsys, "set", "autocode.id_prefix", "team", "--dir", proj)[0] == 0
    assert json.loads((proj / "aipack" / ".memory" / "config.json").read_text(encoding="utf-8")) == {
        "autocode.id_prefix": "team"}
    assert json.loads((root / ".memory" / "config.json").read_text(encoding="utf-8")) == {
        "autocode.id_prefix": "mysol"}


def test_set_creates_a_missing_file(root, capsys):
    (root / ".memory").rmdir()
    assert run(capsys, "set", "owner.timezone", "UTC")[0] == 0
    assert json.loads((root / ".memory" / "config.json").read_text(encoding="utf-8")) == {"owner.timezone": "UTC"}


def test_set_json_values(root, capsys):
    assert run(capsys, "set", "yagni.enabled", "true", "--json")[0] == 0
    assert run(capsys, "set", "selfcompact.limit", "500000", "--json")[0] == 0
    data = json.loads((root / ".memory" / "config.json").read_text(encoding="utf-8"))
    assert data == {"yagni.enabled": True, "selfcompact.limit": 500000}
    code, _, err = run(capsys, "set", "yagni.enabled", "yes", "--json")
    assert code == 2 and "not JSON" in err


def test_a_key_must_be_dotted(root, capsys):
    for bad in ("prefix", "bad key.x", ".x", "x."):
        with pytest.raises(SystemExit) as exc:
            T.main(["get", bad])
        assert exc.value.code == 2
    capsys.readouterr()
