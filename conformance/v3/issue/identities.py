"""Compare trusted RC7 engineering inputs and two complete discovery GET bodies."""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

from grade import loads, need

ROOT = Path(__file__).resolve().parents[3]
C0 = ROOT / "conformance/v3/frozen/c0"


def historical_input(key):
    # Use archived C0 bytes for every source that has since diverged.
    stored = C0 / (key + ".txt")
    if stored.is_file():
        return stored.read_bytes()
    return (ROOT / key).read_bytes()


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
            historical_input("specs/src/" + name) if root == C0 else (root / "specs/src" / name).read_bytes()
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


# The Issue replay stays pinned to the original combined profile. These
# reviewed changes clarify computed reads and add history-only report
# fields, add groupCount and release the bdp/ prefix for ordinary IDs. The paging draft changes
# sequence delivery. These historical cases use unpaged JSON, with
# negative media checks for scalar writes. They cannot qualify paging.
# They do not change any of its requests or expected results. Never apply
# this mapping to installation checks or to the source identity report.
# The old Issue corpus exercises the original owners and paths. These
# exact pairs permit replay of that cohort only. Moved workflows, the
# generic comment target and renamed read require new candidate evidence.
REPLAY_INPUTS = {
    "specs/src/packages/annotation/rc7/annotation.lumen.md": (
        "f54e0909615fabac5a73a058d79217187091ac1feec5cfc5b3b7dd0cf0b0c433",
        "a17b46991b02bc80aa0d005b5544192d02c990decbf2b842df5b20f031a2cb4b",
    ),
    "specs/src/packages/issue/rc7/issue.lumen.md": (
        "2423f63da8c494a1d578acbbd50fd21e6a7c4d3695d5084ec4bc343edacbb77b",
        "c1e58c1e7fe8eaa077ccd56345ab80b855f0842e1c58665b33f679d4df3f0cc8",
    ),
    "specs/src/packages/issue/rc7/operations.lumen.md": (
        "5008f3fb1947d7b8458069f59c3032883feb9d949323d0998644ab2a5792dbdb",
        "bc77d10cd172eefbacd0bb55a31f215b31b5ac0859b6d8b04f0327d0b866168e",
    ),
    "specs/src/packages/model/distribution.lumen.md": (
        "ccfadd41c008631e19f6afc41abcbc6deb4308a0907645ed177f21cfb1ffff6a",
        "06e7e69c39af3c4d45f6859a70e4b724242bf00aa798b69abc13177684f7f880",
    ),
    "specs/src/packages/model/model.lumen.md": (
        "c7a0f8e326998131c09afe36c65f9115d4f8e120d764eba31ce3348fa8815781",
        "8fc11e6dbb11d904df56227e9891210bd8b27db75bf05c93d51e5267cbb10a26",
    ),
    "specs/src/packages/stdlib/stdlib.lumen.md": (
        "ad40a8d5d4d0ca9b051af1eefad7443e05c0a2633b1c31490e73cca4057b3e73",
        "c27ac6661f611ae45cb3c532ca147e04b15a02395c6aae8620acb3128eb2f356",
    ),
    "specs/src/protocol.lumen.md": (
        "df3c4c258a75b1c8879aad0ff9eac617dd6664e86efb22afddfa1cf782d5fd32",
        "fe2bcaadafc1a055df43b409bedc4ee87a89dadef959d6596ae947f8726b63f5",
    ),
    "specs/src/packages/core/core.lumen.md": (
        "be4063b3a4b2f2a63c7cf515a64e36595a0b26fd4d881b9835d2daedf7ec5dda",
        "6bd126634eea1a5655f337d2c27e3fc11f56342ad2e2415d0690b6b0700ca51d",
    ),
    "specs/src/packages/core/wire.lumen.md": (
        "38a0d784bde6c4700dd573c4e3377d04d99acaa9043510152bea4ff455473e1f",
        "e2383e8a90b258fa996dcee524bcb52afe65dab49941f49421f2e9e0416e9afd",
    ),
}


def replay_hash(path, original):
    pair = REPLAY_INPUTS.get(path)
    return pair[1] if pair and original == pair[0] else original


def replay_gaps(sources):
    return source_gaps({k: replay_hash(k, v) for k, v in sources.items()}, C0)


def bindings(authorities, expected, packages, types, operations, *, relationships=()):
    """Check each selected installation independently of definition deduplication."""
    need(isinstance(packages, list), "expected complete Package array")
    wanted = {authorities[p]: {} for p in PACKAGES}
    for kind, authority, name in expected:
        need(name not in wanted[authority], "cross-kind collision")
        wanted[authority][name] = kind
    rows = {}
    for kind, entries in (
        ("Operation", operations),
        ("BeadType", types),
        ("RelationshipType", relationships),
        ("Package", packages),
    ):
        for entry in entries:
            address = entry["id"]["id"]
            need(
                isinstance(address, str) and address and address not in rows,
                "repeated or invalid address",
            )
            rows[address] = (kind, entry)
    seen = set()
    referenced = set()
    errors = []
    for package in packages:
        address = package["id"]["id"]
        body = package["body"]
        authority = body["packageAuthority"]
        need(
            isinstance(authority, str) and authority in wanted,
            "unexpected Package authority",
        )
        seen.add(authority)
        if (
            package["type"] != "Package"
            or package.get("authority") != authorities["model"]
        ):
            errors.append([address, "envelope"])
        members = body["members"]
        need(isinstance(members, dict), "expected member map")
        for name in sorted(wanted[authority].keys() | members.keys()):
            if name not in members:
                errors.append([address, "missing", name])
                continue
            if name not in wanted[authority]:
                errors.append([address, "unknown", name])
                continue
            ref = members[name]
            target = ref.get("id") if isinstance(ref, dict) else None
            if not isinstance(target, str) or set(ref) != {"id"} or target not in rows:
                errors.append([address, "unresolved", name])
                continue
            kind, row = rows[target]
            if (
                kind != wanted[authority][name]
                or row.get("type") != kind
                or row.get("authority") != authorities["model"]
                or row["body"].get("packageAuthority") != authority
                or row["body"].get("memberName") != name
            ):
                errors.append([address, "wrong-target", name])
                continue
            referenced.add(target)
    return {
        "installations": len(packages),
        "missingPackages": sorted(wanted.keys() - seen),
        "errors": errors,
        "unbound": sorted(
            key
            for key, (kind, row) in rows.items()
            if kind != "Package"
            and row["body"].get("packageAuthority") in tuple(wanted)
            and key not in referenced
        ),
    }


# Reviewed direct imports in the combined RC7 snapshot. An import alias is
# a declaration key, never a convention for constructing an installed ID.
IMPORT_MANIFEST = "ffd5072a8279d30cd1633c50ce87f369b6891227b2715b9b16a0f3ab068153ab"
VERSIONS = {
    "model": "0.2.3",
    "core": "0.2.3",
    "issue": "0.1.0-draft.1",
    "memory": "0.1.0-draft.1",
    "annotation": "0.1.0",
}


def import_errors(authorities, packages, reads):
    """Check direct imports per installed domain Package against captured GETs."""
    owners = {authorities[name]: name for name in PACKAGES}
    mounted = {p["id"]["id"]: p for p in packages}
    need(isinstance(reads, dict) and reads.keys() == mounted.keys(), "import mounts")
    errors = []
    # A floating read and its resolved pin must agree. An older revision
    # of that same address may legitimately describe different members.
    observed = {}

    def record(scope, address, pin, row):
        revision = row["id"].get("rev")
        value = (revision, row["body"])
        for rev in (pin, revision):
            key = (scope, address, rev)
            if observed.setdefault(key, value) != value:
                return False
        return True

    for address, package in mounted.items():
        record(None, address, None, package)
    for address, package in mounted.items():
        body = package["body"]
        name = owners[body["packageAuthority"]]
        if body.get("version") != VERSIONS[name]:
            errors.append([address, None, "version"])
        targets = reads[address]
        imports = body.get("imports")
        aliases = {"core", "model"}
        if name == "issue":
            aliases.add("annotation")
        if not all(
            isinstance(x, dict) and x.keys() == aliases for x in (imports, targets)
        ):
            errors.append([address, None, "aliases"])
            continue
        for alias in sorted(aliases):
            ref, target = imports[alias], targets[alias]
            need(isinstance(target, dict), "expected Package GET")
            # In a foreign response an unqualified ID is local to the
            # responding service. Never infer that service from the import.
            observed_scope = None
            if set(target) == {"observedScope", "response"}:
                observed_scope = target["observedScope"]
                need(
                    isinstance(observed_scope, str)
                    and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9+.\-]*:\S+", observed_scope),
                    "expected absolute scope URI",
                )
                target = target["response"]
                need(isinstance(target, dict), "expected Package GET")
            # The alias can be visible even when its target map is not.
            # A failed GET cannot verify an import or disprove installation.
            status = target.get("status")
            if type(status) is int and 400 <= status <= 599:
                errors.append([address, alias, f"unverified-{status}"])
                continue
            actual = target.get("id")
            data = target.get("body")
            need(
                isinstance(actual, dict) and isinstance(data, dict),
                "invalid Package GET",
            )
            if (
                not isinstance(ref, dict)
                or not isinstance(ref.get("id"), str)
                or not ref["id"]
                or not isinstance(ref.get("scope"), (str, type(None)))
                or ("rev" in actual and not isinstance(actual["rev"], str))
                or ref["id"] != actual.get("id")
                or (
                    observed_scope is not None
                    and actual.get("scope") not in (None, observed_scope)
                )
                or ref.get("scope") != (observed_scope or actual.get("scope"))
            ):
                errors.append([address, alias, "target"])
            elif "rev" in ref and (
                not isinstance(ref["rev"], str) or ref["rev"] != actual.get("rev")
            ):
                errors.append([address, alias, "revision"])
            elif (
                target.get("type") != "Package"
                or target.get("authority") != authorities["model"]
                or data.get("packageAuthority") != authorities[alias]
                or data.get("version") != VERSIONS[alias]
            ):
                errors.append([address, alias, "identity"])
            elif not record(ref.get("scope"), ref["id"], ref.get("rev"), target):
                errors.append([address, alias, "inconsistent"])
    return errors


def incomplete(result):
    return bool(
        result["errors"]
        or result["missingPackages"]
        or result["unbound"]
        or result.get("importErrors")
    )


def reviewed_index(path, digest, *, graph=False):
    """Load only the reviewed identity subset, without claiming bundle verification."""
    index = loads(verified(path, digest))
    need(index["format"] == "bdp-domain-identities-1", "unexpected identity format")
    need(re.fullmatch("[0-9a-f]{64}", index["manifest"]), "invalid manifest digest")
    need(set(index["members"]) == set(PACKAGES), "missing domain")
    expected = {}
    for package, groups in index["members"].items():
        kinds = {"Operation", "BeadType"}
        if graph:
            kinds.add("RelationshipType")
        need(set(groups) == kinds, "missing member kind")
        for kind, names in groups.items():
            need(isinstance(names, list) and names, "missing names")
            for name in names:
                key = (kind, index["authorities"][package], name)
                need(
                    isinstance(name, str) and name and key not in expected,
                    "invalid or repeated definition",
                )
                expected[key] = package + "/" + name
    return index, expected


def expected_members(directory, digest, *, definitions=False, graph=False):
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
    all_rows = []
    for package in PACKAGES:
        name = package + ".members.json"
        rows = loads(verified(directory / name, manifest["sha256"][name]))
        need(
            any(row["type"] == "BeadType" for row in rows),
            "missing types for " + package,
        )
        all_rows.extend(rows)
        for row in rows:
            kind = row["type"]
            if kind == "Package" or (definitions and kind == "PackageDefinition"):
                continue
            body = row["body"]
            need(
                (kind in ("BeadType", "Operation") or (graph and kind == "RelationshipType"))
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
    check = bindings(
        authorities,
        expected,
        *(
            [r for r in all_rows if r["type"] == k]
            for k in ("Package", "BeadType", "Operation")
        ),
        relationships=[r for r in all_rows if r["type"] == "RelationshipType"],
    )
    need(
        check["installations"] == len(PACKAGES) and not incomplete(check),
        "incomplete snapshot member maps",
    )
    return manifest, expected


def compare(authorities, expected, types, operations, *, relationships=None):
    seen = set()
    matched = set()
    invalid = []
    groups = [("BeadType", types), ("Operation", operations)]
    if relationships is not None:
        groups.append(("RelationshipType", relationships))
    for kind, rows in groups:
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
    parser.add_argument(
        "snapshot", type=Path, help="bundle directory or reviewed identity index"
    )
    parser.add_argument("digest")
    parser.add_argument("types", type=Path)
    parser.add_argument("operations", type=Path)
    parser.add_argument(
        "--packages", type=Path, help="array of installed domain Package GETs"
    )
    parser.add_argument(
        "--import-reads", type=Path, help="direct Package GETs by mount and import alias"
    )
    parser.add_argument("--graph-types", action="store_true",
                        help="check RC8 Types including RelationshipType and definition-bearing bundles")
    args = parser.parse_args()
    if args.import_reads and not args.packages:
        parser.error("--import-reads requires --packages")
    if args.snapshot.is_file():
        manifest, expected = reviewed_index(args.snapshot, args.digest, graph=args.graph_types)
        pins = {"index": args.digest, "manifest": manifest["manifest"]}
    else:
        manifest, expected = expected_members(
            args.snapshot, args.digest, definitions=args.graph_types, graph=args.graph_types
        )
        pins = {"manifest": args.digest}
    sources = source_gaps(manifest["sources"])
    types = loads(args.types.read_bytes())
    operations = loads(args.operations.read_bytes())
    relationships = []
    if args.graph_types:
        need(isinstance(types, list), "expected complete Types array")
        relationships = [row for row in types if row.get("type") == "RelationshipType"]
        types = [row for row in types if row.get("type") != "RelationshipType"]
    result = compare(
        manifest["authorities"],
        expected,
        types,
        operations,
        relationships=relationships,
    )
    maps = None
    if args.packages:
        packages = loads(args.packages.read_bytes())
        maps = bindings(
            manifest["authorities"],
            expected,
            packages,
            types,
            operations,
            relationships=relationships,
        )
        if args.import_reads:
            need(pins["manifest"] == IMPORT_MANIFEST, "review import profile")
            maps["importErrors"] = import_errors(
                manifest["authorities"], packages, loads(args.import_reads.read_bytes())
            )
    print(
        json.dumps(
            {
                **pins,
                "sources": sources,
                "members": result,
                "bindings": maps,
            },
            indent=2,
        )
    )
    return int(
        (maps is not None and incomplete(maps))
        or any(sources.values())
        or bool(result["invalid"] or result["unmatched"])
    )


if __name__ == "__main__":
    raise SystemExit(main())
