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
    ref = {"id": "a"}
    row = {"id": ref, "type": "Item", "body": {}}
    backup = [{"kind": "export-begin", "scope": "https://example.org/", "cursor": "cut"},
              {"kind": "export-end", "count": 0}]
    cases = {
        "core/show": ({"target": ref}, row),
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
    # Show prefers direct GET. Only the backups have exclusive special routes.
    backups = {"core/export": "GET", "core/import": "POST"}
    for path, (args, result) in cases.items():
        op = operations[path]
        package, member = path.split("/")
        # stdlib-binding and operation-limits-install
        require(op["packageAuthority"] == authorities[package] and
                op["memberName"] == member and op["memberPointer"] == f"/body/members/{member}" and
                op["declaration"] == f"{package}.yaml#/operations/{member}", f"wrong binding {path}")
        if path in backups:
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
        exercise("success", result, None)
        if "limits" in op:
            exercise("limits", {}, {"unknown": True})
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
