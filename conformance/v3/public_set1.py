"""Offline Set 1 conformance vectors. Requires only jsonschema and the public bundle."""
import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

PAYLOADS = {"core.yaml", "stdlib.yaml", "model.yaml", "operations.json",
            "set1.schema.json", "closure.json", "schema-refs.json"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(folder, pin):
    """Authenticate the entire inventory before interpreting payloads."""
    require(not folder.is_symlink() and {p.name for p in folder.iterdir()} ==
            PAYLOADS | {"manifest.json"}, "unexpected Set 1 inventory")

    def read(name, expected):
        path = folder / name
        require(path.is_file() and not path.is_symlink(), f"expected regular file {name}")
        data = path.read_bytes()
        require(hashlib.sha256(data).hexdigest() == expected, f"digest mismatch for {name}")
        return data

    manifest = json.loads(read("manifest.json", pin))
    require(manifest["profile"] == "rc7-model-experiment", "wrong Set 1 profile")
    require(set(manifest["sha256"]) == PAYLOADS, "incomplete Set 1 hashes")
    return manifest, {name: read(name, manifest["sha256"][name]) for name in PAYLOADS}


def check_revision_targets(schema, operations):
    """#639 and #1329. Test actual argument bindings, independent of the lowering strategy."""
    validator = Draft202012Validator(schema)
    for path, extra in (("core/show", {}),
                        ("core/update", {"body": {"kind": "merge", "value": {"title": "new"}}}),
                        ("core/delete", {"dryRun": False})):
        validate = validator.evolve(schema={"$ref": operations[path]["arguments"]})
        for guard in ([{}] if path == "core/show" else [{}, {"ifRevision": "r7"}]):
            for fields, allowed in (({}, True), ({"rev": "r7"}, path == "core/show"),
                                    ({"rev": None}, False), ({"rev": False}, False)):
                args = {"target": {"id": "a", **fields}, **extra, **guard}
                require(validate.is_valid(args) == allowed, f"{path} revision binding: {args}")


def check_intrinsics(schema, operations):
    """Account for the entire advertised surface, including the one name change."""
    capabilities = schema["$defs"]["core.IntrinsicCapabilities"]
    bindings = {"show": "GET", "list": "Call", "types": "GET", "operations": "GET",
                "revisions": "GET", "changes": "GET", "export": "GET", "import": "POST",
                "call": "Dispatch"}
    require(capabilities["properties"].keys() == bindings.keys(), "review intrinsic coverage")
    require(set(capabilities["required"]) == {"show", "list", "types", "operations"},
            "review mandatory intrinsics")
    require("core/call" not in operations and "core/apply" not in operations, "dispatch alias")
    for key, transport in bindings.items():
        member = "invoke" if key == "call" else key
        op = operations["core/" + member]
        require(op["memberName"] == member and op["transport"] == transport and
                op["packageAuthority"] == operations["core/show"]["packageAuthority"],
                f"wrong intrinsic binding {key}")
        if key == "call":
            require(op.get("intrinsic") == key and
                    not {"requestFormat", "responseFormat"}.intersection(op), "wrong Dispatch")
        else:
            require(op.get("intrinsic", key) == key, f"substituted intrinsic {key}")


def check_core_tags(schema, operations):
    """Exercise actual Core signatures and event arms in both profiles."""
    check_intrinsics(schema, operations)
    validator = Draft202012Validator(schema)

    def expect(ref, value, accepted):
        valid = validator.evolve(schema={"$ref": ref}).is_valid(value)
        require(valid == accepted, f"{ref} expected {accepted}: {value}")

    for tag, label, fields in (
        ("contains-any", "containsAny", {"field": ["body", "tags"], "values": ["blue"]}),
        ("is-type", "isType", {"type": {"type": "Post"}}),
    ):
        for spelling, ok in ((tag, True), (label, False)):
            expect("#/$defs/core.ConditionKind", spelling, ok)
            condition = {"kind": spelling, **fields}
            for term in (condition, {"kind": "not", "condition": condition}):
                for verb, args in (
                    ("list", {"where": [term]}),
                    ("update", {"target": {"id": "a"}, "precondition": [term],
                                "body": {"kind": "merge", "value": {"title": "new"}}}),
                    ("delete", {"target": {"id": "a"}, "precondition": [term]}),
                ):
                    expect(operations["core/" + verb]["arguments"], args, ok)

    at = "2026-12-01T00:00:00Z"
    base = {"epoch": "e1", "ordinal": 1, "at": at}
    row = {"id": {"id": "a", "rev": "r1"}, "type": "Post", "body": {"current": False}}
    change = {**base, "transaction": "tx", "lastInTransaction": True, "subject": row["id"]}
    call = {**base, "outputFormat": "json", "callId": "c1", "cause": "c1"}
    for tag, name, fields in (
        ("created", "Created", {**change, "representation": row}),
        ("updated", "Updated", {**change, "content": {"kind": "full", "representation": row}}),
        ("deleted", "Deleted", {**change, "provenance": {
            "principals": [], "inception": "create", "committedAt": at}}),
        ("call-enter", "CallEnter", {**call, "operation": {"id": "core/show"}}),
        ("call-leave", "CallLeave", {**call, "outcome": {"kind": "success", "value": row}}),
    ):
        for ref in ("#/$defs/core.ChangeEvent", "#/$defs/core." + name):
            expect(ref, {**fields, "kind": tag}, True)
            expect(ref, fields, False)
            expect(ref, {**fields, "kind": name}, False)
            expect(ref, {**fields, "kind": "change-envelope"}, False)

    # Resource admits backup context. Even whole installed reads do not.
    for extra in ({}, {"current": True}, {"transaction": "tx"},
                  {"current": True, "transaction": "tx"}):
        record = {**row, **extra}
        expect("#/$defs/core.ExportRecord", record, True)
        expect(operations["core/show"]["success"], record, not extra)
        expect(operations["core/list"]["success"], [record], not extra)


def check(schema, operations, authorities):
    Draft202012Validator.check_schema(schema)
    defs = schema["$defs"]

    def inspect(node):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "$ref":
                    require(value.startswith("#/$defs/") and value[8:] in defs,
                            f"reference outside bundle: {value}")
                elif key in ("$id", "$dynamicRef"):
                    raise ValueError(f"unexpected schema indirection {key}")
                elif key not in ("default", "const"):
                    inspect(value)
        elif isinstance(node, list):
            for value in node:
                inspect(value)

    inspect(schema)
    check_revision_targets(schema, operations)
    check_core_tags(schema, operations)
    ref = {"id": "a"}
    row = {"id": ref, "type": "Item", "body": {}}
    backup = [{"kind": "export-begin", "scope": "https://example.org/", "cursor": "cut"},
              {"kind": "export-end", "count": 0}]
    cases = {
        "core/show": ({"target": ref}, row),
        "core/types": ({}, []),
        "core/operations": ({}, []),
        "core/revisions": ({"target": ref, "after": "a", "limit": 2}, [row]),
        "core/changes": ({"epoch": "e", "after": 0, "limit": 3}, None),
        "core/invoke": ({"target": ref, "request": {"arguments": {}}},
                        {"outcome": {"kind": "success", "value": False}, "cause": "c1", "callId": "c1"}),
        "core/list": ({"where": [], "limit": 1}, [row]),
        "core/create": ({"type": "Item", "body": {}}, row),
        "core/update": ({"target": ref, "body": {"kind": "replace", "value": {}}}, row),
        "core/delete": ({"target": ref}, {"affected": [], "cascadeRequired": False, "dryRun": False}),
        "core/export": ({"history": False}, backup),
        "core/import": ({"records": backup}, {"imported": 0, "skipped": 0, "conflicts": [],
                                              "created": 0, "updated": 0, "unchanged": 0}),
        "stdlib/query": ({"where": {"kind": "all", "of": []}}, [row]),
        "stdlib/search": ({"text": "example"}, []),
        "stdlib/graph": ({"roots": [ref], "direction": "both", "rootSelect": {}},
                         {"nodes": [{"resource": ref, "depth": 0, "representation": row}], "edges": []}),
        "stdlib/count": ({}, 0),
        "stdlib/groupCount": ({"by": ["body", "assignee"]}, [{"key": None, "count": 2}]),
    }
    require(cases.keys() == operations.keys(), "review operation coverage")
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    # Fixed reads and target-dependent dispatch never receive a generic Call offer.
    reads = {"core/types": ["markdown", "json", "jsonl"], "core/operations": ["markdown", "json", "jsonl"],
             "core/revisions": ["json", "jsonl"], "core/changes": ["jsonl", "sse"]}
    backups = {"core/export": "GET", "core/import": "POST"}
    for path, (args, result) in cases.items():
        op = operations[path]
        package, member = path.split("/")
        # stdlib-binding and operation-limits-install
        require(op["packageAuthority"] == authorities[package] and
                op["memberName"] == member and op["memberPointer"] == f"/body/members/{member}" and
                op["declaration"] == f"{package}.yaml#/operations/{member}", f"wrong binding {path}")
        if path in reads:
            require(op["transport"] == "GET" and op["responseFormat"] == reads[path] and
                    "requestFormat" not in op, f"wrong intrinsic read {path}")
        elif path == "core/invoke":
            require(op["arguments"] == "#/$defs/core.invoke.arguments", "dispatch arguments")
        elif path in backups:
            require(op["transport"] == backups[path], f"wrong backup binding {path}")
        elif path == "core/show":
            require(op["transport"] == "GET" and op["responseFormat"] == ["markdown", "json"],
                    "wrong direct Show binding")
        else:
            require(op["transport"] == "Call", f"wrong transport {path}")
        if path in ("core/list", "stdlib/query"):
            require(op["responseItemField"] is None and
                    op["responseFormat"] == ["json", "markdown", "jsonl", "sse"],
                    f"unexpected finite read binding {path}")
        if path == "core/export":
            require(op["responseFormat"] == ["jsonl"], "wrong export encoding")

        def exercise(role, good, bad):
            pointer = op[role]
            require(pointer == "#/$defs/" + path.replace("/", ".") + "." + role,
                    f"misbound {path} {role}")
            validate = validator.evolve(schema={"$ref": pointer})
            validate.validate(good)
            require(not validate.is_valid(bad), f"{path} {role} accepted {bad!r}")

        exercise("arguments", args, dict(args, scope=None))
        if path == "core/changes":
            event = {"kind": "call-leave", "at": "2026-12-01T00:00:00Z", "epoch": "e", "ordinal": 1,
                     "callId": "c1", "cause": "c1", "outputFormat": "json",
                     "outcome": {"kind": "success", "value": False}}
            exercise("responseItem", event, {})
            require(not validator.evolve(schema={"$ref": op["success"]}).is_valid([event]),
                    "Changes stream admitted as whole array")
        else:
            exercise("success", result, None)
        if path in ("core/revisions", "core/invoke"):
            exercise("arguments", args, dict(args, target={"id": "a", "rev": "r7"}))
        if "limits" in op:
            exercise("limits", {}, {"unknown": True})
        if path == "core/list":
            for flag in (True, False):
                for bad in (None, 1, "true", [], {}):
                    exercise("arguments", dict(args, includeSystem=flag), dict(args, includeSystem=bad))
        # core-list-selection and query-result
        if path in ("core/list", "stdlib/query"):
            exercise("arguments", args, dict(args, after="token"))
            exercise("responseItem", row, {})
            exercise("success", [], {"items": [], "next": "token"})
        # export-snapshot and export-continuation concern one whole-scope file.
        if path == "core/export":
            exercise("arguments", args, {"where": []})
            exercise("responseItem", backup[0], {"kind": "partial"})
        if path == "core/import":
            for field in ("created", "updated", "unchanged"):
                exercise("success", result, {**result, field: -1})
            exercise("requestItem", backup[1], {"kind": "partial"})
    print(f"Set 1 verified {len(operations)} operations and {len(defs)} definitions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("manifest_sha256")
    args = parser.parse_args()
    manifest, files = load(args.directory, args.manifest_sha256)
    check(json.loads(files["set1.schema.json"]), json.loads(files["operations.json"]),
          manifest["authorities"])
