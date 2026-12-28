"""Audit universal flag use in RC7 package documents before CLI projection."""
import argparse
import csv
import re
import sys
from pathlib import Path

import yaml

from member_paths import declarations, relative

CLI = Path(__file__).resolve().parents[2] / "specs/src/bdp-cli.lumen.md"


def universal_flags(text):
    section = re.search(r"^## 2\. Universal flags[^\n]*\n(.*?)(?=^## )", text, re.M | re.S)
    if not section:
        raise ValueError("missing CLI universal flag section")
    flags = set()
    for row in section[1].splitlines():
        if not row.startswith("|") or row.startswith(("| flag |", "|---")):
            continue
        for item in row.split("|")[1].split("/"):
            match = re.fullmatch(r"`(--[a-z0-9][a-z0-9-]*|-[A-Za-z])(?: <[^>]+>)?`", item.strip())
            if not match:
                raise ValueError(f"invalid universal flag entry {item!r}")
            flags.add(match[1])
    if not flags:
        raise ValueError("empty CLI universal flag table")
    return flags


def array_values(values, *, positional=False):
    """Split flag occurrences before converting individual element types."""
    if positional:
        return list(values)
    return [item for value in values for item in next(csv.reader([value], strict=True))]


def hints(node):
    return node.get("$metadata", {}).get("extern.cli", {})


def collisions(doc, reserved):
    """Inspect package-owned flag sources only. Service hints are caller-specific."""
    for parts, group, member in declarations(doc):
        path = doc["package"] + "/" + relative(parts)
        op = group == "operations"
        bound = {}
        selector = member.get("parameters", {}).get("select", {})
        projected = op and selector.get("type") in ("selector", "core.selector")
        applicable = reserved | {"--select"} if projected else reserved

        def check(flag, source, *, short=False):
            spelling = ("-" if short else "--") + flag
            if spelling in applicable or spelling == "--output-mode":
                yield f"{path}: {source} claims reserved {spelling}"

        cli = hints(member)
        if "modeOf" in cli:
            yield from check(cli["modeOf"]["flag"], "mode")
        for selector in cli.get("selectors", []):
            yield from check(selector["flag"], "selector")
        for name, item in member.get("parameters" if op else "properties", {}).items():
            h = hints(item)
            for alias in h.get("aliases", []):
                yield from check(alias, name + " alias")
            if "short" in h:
                yield from check(h["short"], name, short=True)
            if "file" in h.get("source", {}):
                yield from check(h["source"]["file"], name + " source.file")
            if not op:
                for filt in h.get("filters", []):
                    yield from check(filt["flag"], name + " filter")
                    if "short" in filt:
                        yield from check(filt["short"], name + " filter", short=True)
            if projected and name == "select" and "flag" not in h:
                # Built-in projection. No derived --select.
                continue
            if "flag" in h:
                flag = h["flag"]
                spelling = "--" + flag
                if (op and "filters" not in h and spelling in applicable
                        and spelling == "--if-revision"):
                    if spelling in bound:
                        yield f"{path}: {bound[spelling]} and {name} both bind {spelling}"
                    bound[spelling] = name
                else:
                    yield from check(flag, name)
            elif op and not {"positional", "source", "filters"}.intersection(h):
                yield from check(re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower(), name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", type=Path, nargs="+", help="compiled package YAML files")
    args = parser.parse_args()
    reserved = universal_flags(CLI.read_text())
    failed = False
    for path in args.packages:
        for error in collisions(yaml.safe_load(path.read_text()), reserved):
            print(error, file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
