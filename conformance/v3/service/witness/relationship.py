"""Offline Set 1 distribution and binding checks, independent of the producer."""

import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .read_scope import verify
from .service_cases import decode, require
from .set1_model import Reader
from .set1_stdlib import scope_variants
from .set1_trial import RELATIONSHIP, verify_trial

OLD = {"core/" + k for k in ["show", "list", "create", "update", "delete"]} | {
    "stdlib/" + k
    for k in [
        "query",
        "search",
        "graph",
        "count",
        "stale",
        "duplicates",
        "similar",
        "lint",
        "deleteMany",
        "reflect",
    ]
}
PREFIX = "stdlib/relationship/"
EDGE = {"id": "edge"}
A = {"id": "a"}
B = {"id": "b"}
PINNED = {"id": "edge", "rev": "r1"}
VALID = {
    "create": {"source": A, "target": B, "type": "demo/depends"},
    "update": {"target": EDGE, "body": {"kind": "merge", "value": {"note": "now"}}},
    "delete": {"target": EDGE},
    "show": {"target": PINNED},
    "list": {"limit": 2},
    "graph": {"roots": [A]},
}
PARAMS = {
    "create": "source target type authority body metadata requestedId",
    "update": "target body metadata ifRevision precondition",
    "delete": "target ifRevision precondition cascade dryRun",
    "show": "target select",
    "list": "where sort limit select",
    "graph": "roots edgeTypes direction depth select",
}


def cases():
    for row in verify()["cases"]:
        yield (
            "stdlib/" + row["case"],
            row["arguments"],
            row["expect"] == "scope-binding-accepted",
        )
    for verb, args in VALID.items():
        for kind, v in scope_variants(args).items():
            yield PREFIX + verb + "/scope/" + kind, v, kind == "omitted"
    for verb, variants in {
        "create": [
            ("missing-type", {"source": A, "target": B}, False),
            (
                "pinned-source",
                {
                    "source": {"id": "a", "rev": "r1"},
                    "target": B,
                    "type": "demo/depends",
                },
                True,
            ),
            ("shorthand", {**VALID["create"], "source": "a"}, False),
        ],
        "update": [
            ("pinned", {**VALID["update"], "target": PINNED}, False),
            ("bad-edit", {"target": EDGE, "body": {"note": "x"}}, False),
            ("guarded", {**VALID["update"], "ifRevision": "r1"}, True),
        ],
        "delete": [
            ("pinned", {"target": PINNED}, False),
            ("commit", {"target": EDGE, "dryRun": False, "cascade": False}, True),
            ("null-preview", {"target": EDGE, "dryRun": None}, False),
            ("numeric-consent", {"target": EDGE, "cascade": 1}, False),
        ],
        "show": [("unversioned", {"target": EDGE}, True), ("missing", {}, False)],
        "list": [("zero", {"limit": 0}, True), ("boolean", {"limit": True}, False)],
        "graph": [
            ("both", {"roots": [A, B], "direction": "both"}, True),
            ("bad-direction", {"roots": [A], "direction": "sideways"}, False),
            ("singular", {"roots": A}, False),
        ],
    }.items():
        for label, args, ok in variants:
            yield PREFIX + verb + "/" + label, args, ok


def run(folder):
    report = verify_trial(folder)
    require(
        report["manifest"] == RELATIONSHIP and not report["scopeParameters"],
        "wrong profile",
    )
    ops = decode((folder / "operations.json").read_bytes())
    defs = decode((folder / "set1.schema.json").read_bytes())["$defs"]
    require(set(ops) == OLD | {PREFIX + k for k in VALID}, "operation drift")
    docs = yaml.load((folder / "stdlib.yaml").read_bytes(), Loader=Reader)["modules"][
        "relationship"
    ]["operations"]

    def schema(key, role):
        return defs[ops[key][role].removeprefix("#/$defs/")]

    for verb, doc in docs.items():
        key = PREFIX + verb
        require(
            ops[key]["transport"] == "Call"
            and doc["$metadata"]["extern.cli"]["name"] == "link " + verb,
            key,
        )
        require(
            PARAMS[verb].split()
            == list(doc["parameters"])
            == list(schema(key, "arguments")["properties"]),
            key,
        )
    for verb, result in {
        "create": "core.rep__core.rel__any__any",
        "update": "core.rep__core.rel__any__any",
        "delete": "core.DeleteResult",
        "show": "core.ProjectedResource",
        "list": "core.ProjectedResource",
        "graph": "stdlib.Subgraph",
    }.items():
        expected_schema = {"$ref": "#/$defs/" + result}
        if verb == "list":
            expected_schema = {"type": "array", "items": expected_schema}
        require(schema(PREFIX + verb, "success") == expected_schema, verb + " result")
    for role in ("arguments", "success"):
        require(
            schema("stdlib/graph", role) == schema(PREFIX + "graph", role),
            "graph drift",
        )
    require(
        schema(PREFIX + "list", "limits") == {"$ref": "#/$defs/core.ListLimits"},
        "list limits",
    )
    for name, expected in (("dryRun", True), ("cascade", False)):
        require(
            docs["delete"]["parameters"][name]["default"] is expected
            and schema(PREFIX + "delete", "arguments")["properties"][name]["default"]
            is expected,
            name,
        )
    results = {}
    for label, args, expected in cases():
        key = (
            label.split("/scope/")[0] if "/scope/" in label else label.rsplit("/", 1)[0]
        )
        validator = Draft202012Validator({"$defs": defs, "$ref": ops[key]["arguments"]})
        errors = list(validator.iter_errors(args))
        require(label not in results and (not errors) == expected, label)
        if "/scope/" in label and not expected:
            require(
                len(errors) == 1
                and not errors[0].path
                and errors[0].validator == "additionalProperties",
                label,
            )
        results[label] = expected
    report["argumentSchemaAccepts"] = results
    report["semanticRefusalsPending"] = []
    for body in (False, {"source": A}, {"target": B}):
        args = {**VALID["create"], "body": body}
        validator = Draft202012Validator(
            {"$defs": defs, "$ref": ops[PREFIX + "create"]["arguments"]}
        )
        report["semanticRefusalsPending"].append(
            {"arguments": args, "schemaAccepts": validator.is_valid(args)}
        )
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
