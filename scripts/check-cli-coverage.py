#!/usr/bin/env python3
"""Check the current CLI binding table against pinned Set 1 and combined inputs."""
from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "specs/src/bdp-cli.lumen.md"
BUNDLES = ROOT / "specs/generated"


def check(text, bundles):
    protocol = SPEC.with_name("protocol.lumen.md").read_text()
    rule = protocol.split("###### [discovery-version]", 1)[1].split("\n###### ", 1)[0]
    version = re.search(r"`ServiceDescriptor\.version` MUST be\s+`([^`]+)`", rule)
    if not version:
        raise ValueError("missing Protocol discovery version")
    if re.findall(r"\[Protocol ([^\]]+)\]\(protocol\.lumen\.md#discovery-version\)", text) != [version[1]]:
        raise ValueError("CLI contract does not match Protocol discovery version")
    if re.findall(r"`BDP-Version: ([^`]+)`", text) != [version[1]]:
        raise ValueError("CLI request header does not match Protocol discovery version")

    section = text.split("### Protocol routes and installed Core bindings\n", 1)[1].split("\n### ", 1)[0]
    matches = re.findall(r"^\| `(core/[^|\s`]+)` \| (GET|POST|Call|Dispatch) \| ([^|]+) \| ([^|]+) \|$", section, re.M)
    rows = {name: (method, fields, detail) for name, method, fields, detail in matches}
    if len(matches) != len(rows) or len(matches) != section.count("\n| `"):
        raise ValueError("duplicate or malformed Core binding")
    direct = {"show": "GET /{id}", "list": "GET /-/list", "types": "GET /-/types",
              "operations": "GET /-/operations", "revisions": "GET /{id}/-/revisions",
              "changes": "GET /-/changes", "import": "POST /-/import", "export": "GET /-/export"}
    for profile in ("set1", "combined"):
        path = bundles / profile
        ops = json.loads((path / "operations.json").read_bytes())
        expected = {k: op["transport"] for k, op in ops.items() if k.startswith("core/")}
        if not expected or {k: v[0] for k, v in rows.items()} != expected:
            raise ValueError(f"{profile} Core members or bindings disagree")
        defs = json.loads((path / "set1.schema.json").read_bytes())["$defs"]
        for member, (_, inputs, _) in rows.items():
            ref = ops[member]["arguments"]
            if not ref.startswith("#/$defs/"):
                raise ValueError(f"unexpected arguments reference for {member}")
            properties = defs[ref.removeprefix("#/$defs/")].get("properties", {})
            documented = [] if inputs == "None" else inputs.split(", ")
            if sorted(documented) != sorted(f"`{name}`" for name in properties):
                raise ValueError(f"{profile} argument mismatch for {member}")
        if set(defs["core.IntrinsicCapabilities"]["properties"]) != set(direct) | {"call"}:
            raise ValueError("intrinsic inventory changed")
        for key, route in direct.items():
            if "`" + route + "`" not in rows["core/" + key][2]:
                raise ValueError("missing or changed route for " + key)
        if ops["core/invoke"]["intrinsic"] != "call" or "`/{installed-id}/-/call`" not in text:
            raise ValueError("missing Call binding")
    return len(rows)


if __name__ == "__main__":
    print(check(SPEC.read_text(), BUNDLES), "Core bindings verified against both profiles")
