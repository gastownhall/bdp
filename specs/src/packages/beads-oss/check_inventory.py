"""Check the reviewed coverage ledger against the native tree and built declarations."""
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys

import yaml

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ["BEADS"]).resolve()
# These flags deliberately remain outside operation parameters and source hints.
LOCAL = {
    "bd orphans": {"fix"},
    "bd migrate issues": {"ids-file"},
    "bd federation add-peer": {"password"},
    "bd sql": {"csv"},
    "bd audit record": {"stdin"},
    "bd config set-many": {"force-git-tracked"},
    "bd info": {"thanks", "whats-new"},
}
TYPES = {
    "bool": "bool", "int": "Integer", "int64": "Integer",
    "string": "string", "stringSlice": "array", "stringArray": "array",
    "duration": "string", "float64": "number",
}


def require(ok, *details):
    if not ok:
        raise ValueError(details)


def inventory():
    tree = (ROOT / "cmd/bd/testdata/command_tree/tree.golden").read_text()
    commands = {}
    for section in re.split(r"(?m)(?=^bd(?: |$))", tree):
        if not section.startswith("bd "):
            continue
        path, body = section.split("\n", 1)
        cmd = {k: json.loads(v) for k, v in re.findall(
            r"^  (aliases|runnable|hidden): (.+)$", body, re.M)}
        if not cmd["runnable"]:
            continue
        cmd["flags"] = {}
        for line in body.splitlines():
            if not line.startswith(("  flag --", "  persistent-flag --")):
                continue
            match = re.match(
                r'^  (?:persistent-)?flag --(\S+) (?:-(.) )?type=(\S+) '
                r'default=("(?:[^"\\]|\\.)*")(.*?) usage=', line)
            require(match, path, line)
            name, short, kind, default, rest = match.groups()
            if "hidden" not in rest:
                cmd["flags"][name] = (kind, short, json.loads(default))
        commands[path] = cmd
    return commands


def hints(node):
    return node.get("$metadata", {}).get("extern.cli", {})


def check_member(command, row, native, op):
    cli = hints(op)
    require("bd " + cli["name"] == command, command, cli)
    require(cli.get("hidden", False) == native["hidden"], command, "hidden")
    prefix = "/" + "/".join(command.split()[1:-1])
    expected = [prefix + "/" + name for name in native.get("aliases", [])]
    require(cli.get("aliases", []) == expected, command, "aliases")
    require((ROOT / row["native_source"]).is_file(), command, "missing source")
    flags, positions = set(), []
    for key, param in op["parameters"].items():
        cli = hints(param)
        if "positional" in cli:
            positions.append(cli["positional"])
            continue
        source = cli.get("source", {})
        if source.get("file"):
            flags.add(source["file"])
        if source.get("stdin") and "stdin" in native["flags"]:
            flags.add("stdin")
        if command == "bd admin compact" and key == "summaryText":
            require(source == {"file": "summary", "stdin": True}, command, source)
            continue
        flag = cli.get("flag", key)
        require(flag not in flags, command, flag, "duplicate")
        flags.add(flag)
        kind, short, default = native["flags"][flag]
        actual = param["type"]
        if actual in ("EventTime", "EventKind", "RefKind"):
            actual = "string"
        require(actual == TYPES[kind], command, key, kind, param)
        if param["type"] == "array":
            require(param["items"] == {"type": "string"}, command, key)
        require(cli.get("short") == short, command, flag, short)
        if default not in ("", "[]", "false", "0"):
            value = default if kind in ("string", "duration") else json.loads(default)
            require(cli.get("default") == value, command, flag, cli)
    require(positions == list(range(len(positions))), command, positions)
    require(set(native["flags"]) - flags == LOCAL.get(command, set()),
            command, "unaccounted flags", native["flags"].keys() - flags)
    require(flags <= set(native["flags"]), command, flags - native["flags"].keys())


def main(folder):
    entries = list(csv.DictReader((HERE / "coverage.csv").read_text().splitlines()))
    by_cmd = {entry["command"]: entry for entry in entries}
    require(len(by_cmd) == len(entries) == 212, "candidate count")
    # Freeze the 210 reviewed names plus the two deliberate transfers.
    require(sha256("\n".join(sorted(by_cmd)).encode()).hexdigest() == "001ac59c0eae692f51d2a6dbe7639e86202e0ddd47b36ca5ca97451186dde9f0", "path drift")
    commands = inventory()
    doc = yaml.safe_load((folder / "beads-oss.yaml").read_bytes())
    operations = json.loads((folder / "operations.json").read_bytes())
    drafts = set()
    for command, row in by_cmd.items():
        native = commands[command]
        require(row["aliases"].split() == native.get("aliases", []), command, "alias drift")
        require(row["hidden"] == str(native["hidden"]).lower(), command, "visibility drift")
        require(row["visible_flags"].split() == sorted(native["flags"]), command, "flags")
        key = row["member"]
        if row["disposition"] == "alias":
            require("beads-oss/" + key in operations, command, "missing alias target")
        if row["disposition"] != "draft":
            continue
        require(key not in drafts, command, "duplicate member", key)
        drafts.add(key)
        record = operations["beads-oss/" + key]
        node = doc
        filename, pointer = record["declaration"].split("#/")
        require(filename == "beads-oss.yaml", key)
        for token in pointer.split("/"):
            node = node[token]
        check_member(command, row, native, node)
    require(len(drafts) == len(operations), "unreviewed declarations")
    print(f"{len(entries)} inventory paths checked, {len(drafts)} draft bindings")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
