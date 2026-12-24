"""Legacy 0.2.3 discovery, using an independent visible inventory as the oracle."""

import argparse
import http.client
import json
import sys
from functools import cache
from pathlib import Path
from urllib.parse import quote

from jsonschema import Draft202012Validator, FormatChecker

from bdp_provider import (
    JSON, LINES, Failure, Incomplete, decode, exchange, require, scope, service_links,
)

V3 = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(V3))
from public_set1 import load

INDEXES = {"types": "model.BeadType", "operations": "model.Operation"}


@cache
def schema():
    # This witness checks the original sys/capabilities resource and basis.
    frozen = V3 / "frozen/c0"
    _, payloads = load(
        frozen / "generated/set1", (frozen / "set1.sha256").read_text().strip()
    )
    return json.loads(payloads["set1.schema.json"])["$defs"]


def validate(name, value):
    validator = Draft202012Validator(
        {"$defs": schema(), "$ref": "#/$defs/" + name}, format_checker=FormatChecker()
    )
    error = next(validator.iter_errors(value), None)
    if error:
        raise Failure(f"{name} {error.json_path}: {error.validator}")


def path_for(identifier):
    parts = identifier.split("/")
    require(all(p not in ("", ".", "..") for p in parts), "invalid installed ID")
    return "/".join("%2D" if p == "-" else quote(p, safe="") for p in parts)


def read(root, path, accept=JSON, *, resource=False):
    status, headers, raw = exchange(root, path, accept)
    if path and status in (401, 403):
        raise Incomplete(f"GET {path}: HTTP {status}, anonymous read denied")
    require(status == 200, f"GET {path}: HTTP {status}")
    require(headers.get_content_type() == accept, f"GET {path}: expected {accept}")
    vary = ",".join(headers.get_all("Vary", [])).lower().split(",")
    require("accept" in map(str.strip, vary), f"GET {path}: missing Vary: Accept")
    if resource:
        require(service_links(headers, root + path) == {root},
                f"GET {path}: expected exactly one public service target")
    if accept == LINES:
        require(not raw or raw.endswith(b"\n"), f"GET {path}: missing LF")
        return [decode(line) for line in raw.split(b"\n")[:-1]]
    return decode(raw)


def point(root, identifier, body_type):
    row = read(root, path_for(identifier), resource=True)
    validate("core.Resource", row)
    require(row["id"]["id"] == identifier and not row.get("retired"),
            "expected a live resource at the requested ID")
    validate(body_type, row["body"])
    return row


def validate_inventory(expected):
    require(isinstance(expected, dict) and expected.keys() == INDEXES.keys(),
            "supply both types and operations inventories")
    seen = set()
    for ids in expected.values():
        require(isinstance(ids, list), "expected a list of installed IDs")
        for identifier in ids:
            require(isinstance(identifier, str) and identifier not in seen,
                    "expected unique string IDs")
            path_for(identifier)
            seen.add(identifier)


def check(root, expected):
    """Check a stable caller view. Never issue a request to peer-supplied IDs or URLs."""
    validate_inventory(expected)
    descriptor = read(root, "")
    validate("core.ServiceDescriptor", descriptor)
    require(descriptor["version"] == "0.2.3", "expected BDP 0.2.3")
    require(descriptor["links"]["serviceMeta"] == root + "sys/capabilities",
            "serviceMeta must use the effective public mount")
    point(root, "sys/capabilities", "core.Capabilities")

    for kind, body_type in INDEXES.items():
        points = {}
        for identifier in expected[kind]:
            row = point(root, identifier, body_type)
            require("packageAuthority" in row["body"], f"{kind}: missing packageAuthority")
            points[identifier] = row
        for accept in (JSON, LINES):
            rows = read(root, "-/" + kind, accept)
            require(isinstance(rows, list), f"{kind}: expected an array")
            remaining = points.copy()
            for row in rows:
                validate("core.Resource", row)
                identifier = row["id"]["id"]
                require(identifier in remaining, f"{kind}: unexpected or duplicate ID")
                require(Draft202012Validator({"const": remaining.pop(identifier)}).is_valid(row),
                        f"{kind}: whole representation differs from GET")
            require(not remaining, f"{kind}: missing visible descriptor")
    return descriptor.get("scope")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=scope)
    parser.add_argument("inventory", type=Path)
    args = parser.parse_args()
    try:
        check(args.root, decode(args.inventory.read_bytes()))
    except Failure as error:
        print("FAIL", error)
        return 1
    except (Incomplete, OSError, http.client.HTTPException, ValueError) as error:
        print("INCOMPLETE", error)
        return 2
    print("PASS current discovery and whole JSON/JSONL parity")


if __name__ == "__main__":
    sys.exit(main())
