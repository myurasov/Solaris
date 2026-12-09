# Copyright 2026 Mikhail Yurasov <me@yurasov.me>
# SPDX-License-Identifier: Apache-2.0

"""Read and write Solaris settings, the flat keys of the config files (stdlib only).

A setting is resolved key by key, and the first file that sets it wins: a project's ``<pack>/.memory/config.json``
(per machine, gitignored), then its ``<pack>/defaults.json`` (committed), then the checkout's ``.memory/config.json``
(the framework's, for every project and task of this checkout). Without ``--dir`` only the checkout's file counts::

    uv run -m solaris.tools.config get KEY [--dir PROJECT]
        Print the value (a string as it is, any other value as JSON) and exit 0; a value set to "" prints an
        empty line. Exit 3, printing nothing, when no file sets the key.
    uv run -m solaris.tools.config set KEY VALUE [--dir PROJECT] [--json]
        Write the key into the checkout's .memory/config.json, or with --dir into the project's
        <pack>/.memory/config.json, keeping every other key. VALUE is a string; with --json, a JSON value.

Exit 2: an unreadable config file, or a --dir without an ai-pack (the reason goes to stderr). The rules and tools
that read a key define it, e.g. "autocode.id_prefix": the prefix of this checkout's autocode agent IDs ("mysol"
gives "mysol:<project>:<role>"; "" means none).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from solaris.tools import pack as P
from solaris.tools.fileio import write_text_atomic

REPO_ROOT = Path(__file__).resolve().parents[2]
ERROR = 2
NOT_SET = 3
KEY = re.compile(r"^[A-Za-z0-9_-]+(\.[A-Za-z0-9_-]+)+$")


class ConfigError(Exception):
    """A config file that cannot be read, or a project without exactly one ai-pack."""


def _rel(path: Path) -> str:
    """``path`` relative to the current folder when it lies inside it, else absolute."""
    try:
        return str(path.resolve().relative_to(Path.cwd().resolve()))
    except (ValueError, OSError):
        return str(path)


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ConfigError(f"cannot read {_rel(path)}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"{_rel(path)} is not a JSON object")
    return data


def files(project=None) -> "list[Path]":
    """The config files in the order they are read: the project's two, then the checkout's."""
    out: "list[Path]" = []
    if project is not None:
        try:
            pack = P.require_pack(project)
        except P.PackError as exc:
            raise ConfigError(str(exc)) from exc
        out += [pack / ".memory" / "config.json", pack / "defaults.json"]
    return out + [REPO_ROOT / ".memory" / "config.json"]


def get(key: str, project=None) -> "tuple[bool, object]":
    """``(found, value)`` of a setting: the first file that sets the key wins."""
    for path in files(project):
        data = _read(path)
        if key in data:
            return True, data[key]
    return False, None


def set_value(key: str, value, project=None) -> Path:
    """Write the key into the checkout's config, or the project's ``<pack>/.memory/config.json``; return that file."""
    path = files(project)[0]
    data = _read(path)
    data[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    return path


def _key(text: str) -> str:
    if not KEY.match(text):
        raise argparse.ArgumentTypeError(f"not a setting key (dotted, like owner.timezone): {text!r}")
    return text


def _cmd_get(args) -> int:
    found, value = get(args.key, args.dir)
    if not found:
        return NOT_SET
    print(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))
    return 0


def _cmd_set(args) -> int:
    value = args.value
    if args.json:
        try:
            value = json.loads(args.value)
        except ValueError as exc:
            raise ConfigError(f"VALUE is not JSON: {exc}") from exc
    path = set_value(args.key, value, args.dir)
    print(f"config: {args.key} = {json.dumps(value, ensure_ascii=False)} in {_rel(path)}")
    return 0


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(prog="solaris.tools.config", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("get", help="print a setting, the project's files first (3: not set)")
    p.add_argument("key", type=_key)
    p.add_argument("--dir", help="the project root (embedded mode: the repo root); left out: the checkout only")
    p = sub.add_parser("set", help="write a setting into the checkout's config, or the project's private one")
    p.add_argument("key", type=_key)
    p.add_argument("value")
    p.add_argument("--dir", help="the project root: write its <pack>/.memory/config.json")
    p.add_argument("--json", action="store_true", help="VALUE is JSON (true, 3, \"text\", ...)")
    args = parser.parse_args(argv)
    try:
        return _cmd_get(args) if args.command == "get" else _cmd_set(args)
    except ConfigError as exc:
        print(f"config: {exc}", file=sys.stderr)
        return ERROR


if __name__ == "__main__":
    raise SystemExit(main())
