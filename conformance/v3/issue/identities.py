"""Compare trusted RC7 engineering inputs and two complete discovery GET bodies."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from grade import loads, need

ROOT = Path(__file__).resolve().parents[3]
PACKAGES = ("issue", "memory", "annotation")
DOCUMENTS = (
    "protocol.lumen.md",
    "packages/model/model.lumen.md",
    "packages/model/distribution.lumen.md",
    "packages/model/expressions.lumen.md",
    "packages/model/values.lumen.md",
    "packages/core/core.lumen.md",
    "packages/core/wire.lumen.md",
    "packages/stdlib/stdlib.lumen.md",
    "packages/issue/rc7/issue.lumen.md",
    "packages/issue/rc7/operations.lumen.md",
    "packages/memory/rc7/memory.lumen.md",
    "packages/memory/rc7/operations.lumen.md",
    "packages/annotation/rc7/annotation.lumen.md",
)


def verified(path, expected):
    data = path.read_bytes()
    need(sha256(data).hexdigest() == expected, "wrong digest for " + path.name)
    return data


def source_gaps(sources, root=ROOT):
    # Only read fixed local paths. Extra manifest inputs stay unverified.
    actual = {
        "specs/src/" + name: sha256(
            (root / "specs/src" / name).read_bytes()
        ).hexdigest()
        for name in DOCUMENTS
    }
    return {
        "changed": sorted(
            k for k in sources.keys() & actual.keys() if sources[k] != actual[k]
        ),
        "missing": sorted(actual.keys() - sources.keys()),
        "unverified": sorted(sources.keys() - actual.keys()),
    }


def reviewed_index(path, digest):
    """Load only the reviewed identity subset, without claiming bundle verification."""
    index = loads(verified(path, digest))
    need(index["format"] == "bdp-domain-identities-1", "unexpected identity format")
    need(re.fullmatch("[0-9a-f]{64}", index["manifest"]), "invalid manifest digest")
    need(set(index["members"]) == set(PACKAGES), "missing domain")
    expected = {}
    for package, groups in index["members"].items():
        need(set(groups) == {"Operation", "BeadType"}, "missing member kind")
        for kind, names in groups.items():
            need(isinstance(names, list) and names, "missing names")
            for name in names:
                key = (kind, index["authorities"][package], name)
                need(isinstance(name, str) and name and key not in expected,
                     "invalid or repeated definition")
                expected[key] = package + "/" + name
    return index, expected


def expected_members(directory, digest):
    manifest = loads(verified(directory / "manifest.json", digest))
    authorities = manifest["authorities"]
    need(
        all(
            isinstance(authorities[p], str)
            and re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:\S+$", authorities[p])
            for p in (*PACKAGES, "model")
        ),
        "expected authority URIs",
    )
    expected = {}
    for package in PACKAGES:
        name = package + ".members.json"
        rows = loads(verified(directory / name, manifest["sha256"][name]))
        need(
            any(row["type"] == "BeadType" for row in rows),
            "missing types for " + package,
        )
        for row in rows:
            kind = row["type"]
            if kind == "Package":
                continue
            body = row["body"]
            need(
                kind in ("BeadType", "Operation")
                and row["authority"] == authorities["model"]
                and body["packageAuthority"] == authorities[package],
                "inconsistent member authority",
            )
            path = body["memberName"]
            key = (kind, authorities[package], path)
            need(
                isinstance(path, str) and path and key not in expected,
                "invalid or repeated definition",
            )
            expected[key] = package + "/" + path
    return manifest, expected


def compare(authorities, expected, types, operations):
    seen = set()
    matched = set()
    invalid = []
    for kind, rows in [("BeadType", types), ("Operation", operations)]:
        need(isinstance(rows, list), "expected complete GET arrays")
        for row in rows:
            id_ = row["id"]["id"]
            need(
                isinstance(id_, str) and id_ and id_ not in seen,
                "invalid or duplicate installed ID",
            )
            seen.add(id_)
            body = row["body"]
            issues = []
            if row.get("type") != kind:
                issues.append("/type")
            if row.get("authority") != authorities["model"]:
                issues.append("/authority")
            authority = body.get("packageAuthority")
            member = body.get("memberName")
            if not isinstance(authority, str) or authority not in authorities.values():
                issues.append("/body/packageAuthority")
            if not isinstance(member, str) or not member:
                issues.append("/body/memberName")
            if not issues and authority in {authorities[p] for p in PACKAGES}:
                key = (kind, authority, member)
                if key in expected:
                    matched.add(key)
                else:
                    issues.append("/body/memberName")
            if issues:
                invalid.append({"id": id_, "pointers": issues})
    return {
        "expected": len(expected),
        "matched": len(matched),
        "unmatched": sorted(expected[k] for k in expected.keys() - matched),
        "invalid": invalid,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="bundle directory or reviewed identity index")
    parser.add_argument("digest")
    parser.add_argument("types", type=Path)
    parser.add_argument("operations", type=Path)
    args = parser.parse_args()
    if args.snapshot.is_file():
        manifest, expected = reviewed_index(args.snapshot, args.digest)
        pins = {"index": args.digest, "manifest": manifest["manifest"]}
    else:
        manifest, expected = expected_members(args.snapshot, args.digest)
        pins = {"manifest": args.digest}
    sources = source_gaps(manifest["sources"])
    result = compare(
        manifest["authorities"],
        expected,
        loads(args.types.read_bytes()),
        loads(args.operations.read_bytes()),
    )
    print(
        json.dumps(
            {**pins, "sources": sources, "members": result}, indent=2
        )
    )
    return int(any(sources.values()) or bool(result["invalid"] or result["unmatched"]))


if __name__ == "__main__":
    raise SystemExit(main())
