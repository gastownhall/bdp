"""Verify the reviewed RC8 combined draft without a compiler or provider."""
import hashlib
import json
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "issue"), str(HERE / "service")]
from grade import loads, need
from identities import PACKAGES, ROOT, expected_members, reviewed_index, source_gaps, verified
from relationship_refs import audit
from package_documents import check_documents, negative_controls
from safe_call import check_calls, permits_get
from get_windows import check_windows
from model_installation import check_kernel
from model_presence_examples import check_list_presence, check_presence
from public_set1 import check_core_tags, check_revision_targets

INDEX = "a993563b03673fe7c4503441e2f5f8a69c47dd598713cff6f5b0a16443811681"
STANDARD = ("model", "core", "stdlib")
OUTPUTS = ("set1.schema.json", "operations.json", "closure.json", "schema-refs.json")


def check_type_tests(schema):
    """Shorthand and explicit ad hoc operands share the same read and write filters."""
    validator = Draft202012Validator(schema)
    for verb, field in (("list", "where"), ("update", "precondition"), ("delete", "precondition")):
        rule = schema["$defs"][f"core.{verb}.arguments"]["properties"][field]
        accepts = validator.evolve(schema=rule).is_valid
        for authority, valid in (({}, True), ({"authority": None}, True),
                                 ({"authority": "urn:example:tools"}, True),
                                 ({"authority": False}, False)):
            operand = {"type": "Bug", **authority}
            for match in ({}, {"match": "exact"}, {"match": "is-a"}):
                condition = {"kind": "is-type", "type": operand, **match}
                need(accepts([condition]) == valid, f"{verb}.{field} TypeTest {condition}")


def check_issue_bounds(rows, definitions):
    """Validate the native scalar independently of the metadata schema hint."""
    validator = Draft202012Validator({"$defs": definitions})
    cases = {
        "priority": ((-1, False), (0, True), (4, True), (5, False), (0.5, False)),
        "estimatedMinutes": ((-1, False), (0, True), (1, True), (0.5, False), (False, False)),
    }
    records = [r["body"] for r in rows if r["type"] == "BeadType"]
    need(len(records) == 14, "expected 14 Issue-family descriptors")
    for record in records:
        name = "issue." + record["memberName"]
        properties = definitions[name]["properties"]
        fields = {p["name"]: p["type"] for p in record["bodySchema"]["properties"]}
        for key, examples in cases.items():
            scalar = fields[key]
            label = f"{name}.{key}"
            need(scalar["kind"] == "scalar" and scalar["of"] == "integer", label + " type")
            constraints = scalar["constraints"]
            need(constraints.get("multipleOf") == 1, label + " multipleOf")
            native = Draft202012Validator({**constraints, "type": scalar["of"]})
            linked = validator.evolve(schema=properties[key])
            for value, valid in examples:
                need(native.is_valid(value) == valid, f"{label} reflected {value!r}")
                need(linked.is_valid(value) == valid, f"{label} linked {value!r}")


def check(directory):
    index, expected = reviewed_index(HERE / "combined-identities.json", INDEX, graph=True)
    manifest, actual = expected_members(directory, index["manifest"], definitions=True, graph=True)
    need(expected == actual, "changed domain inventory")
    sources = manifest["sources"]
    need(index["sources"] == sources and not any(source_gaps(sources).values()), "source drift")
    owners = index["authorities"]
    need(owners == manifest["authorities"], "authority drift")
    files = {*OUTPUTS, "relationships.json"}
    files.update(name + ".yaml" for name in (*STANDARD, *PACKAGES))
    files.update(name + ".members.json" for name in PACKAGES)
    need(set(manifest["sha256"]) == files, "payload list")
    need({p.name for p in directory.iterdir()} == files | {"manifest.json"}, "bundle contents")
    payload = {name: verified(directory / name, manifest["sha256"][name]) for name in files}
    standard = ROOT / "specs/generated/set1"
    base = loads((standard / "manifest.json").read_bytes())["sources"]
    for name, uri in owners.items():
        dependencies = {"issue": ("annotation", "issue"), "memory": ("memory",),
                        "annotation": ("annotation",)}.get(name, ())
        closure = base | {key: value for dep in dependencies for key, value in sources.items()
                          if f"/{dep}/rc7/" in key}
        digest = hashlib.sha256((json.dumps(closure, indent=2) + "\n").encode()).hexdigest()
        need(uri == f"urn:bdp:rc7:{digest}:{name}", name + " identity")
        file = name + ".yaml"
        doc = yaml.safe_load(payload[file])
        need(doc["authority"] == uri and doc["package"] == name, file)
        for dep, target in doc.get("imports", {}).items():
            need(target["authority"] == owners[dep], file + " imports")
        if name in STANDARD:
            need(payload[file] == (standard / file).read_bytes(), file + " Set 1 mismatch")
    for file in OUTPUTS:
        subset = loads((standard / file).read_bytes())
        combined = loads(payload[file])
        if file == "set1.schema.json":
            Draft202012Validator.check_schema(combined)
            check_type_tests(subset)
            check_type_tests(combined)
            subset, combined = subset["$defs"], combined["$defs"]
            for definitions in (subset, combined):
                check_kernel({k: v for k, v in definitions.items() if k.startswith("model.")},
                             owners["model"], permits_get)
            # Only the standalone projection adds these non-asserting transfer hints.
            for operation in ("core.list", "core.types", "core.operations", "core.revisions", "core.export", "stdlib.query"):
                need(subset[operation + ".success"].pop("x-bdp-sequence") is True, operation)
            records = subset["core.import.arguments"]["properties"]["records"]
            need(records.pop("x-bdp-sequence") is True, "import")
        need(all(combined[k] == v for k, v in subset.items()), file + " Set 1 mismatch")
    operations = loads(payload["operations.json"])
    need(len(operations) == 64, "catalog size")
    check_revision_targets(loads(payload["set1.schema.json"]), operations)
    check_core_tags(loads(payload["set1.schema.json"]), operations)
    protocol = (ROOT / "specs/src/protocol.lumen.md").read_text()
    check_calls(payload, operations, owners, protocol)
    check_windows(payload, protocol, (ROOT / "specs/src/packages/core/core.lumen.md").read_text())
    core = yaml.safe_load(payload["core.yaml"])["operations"]
    for name in ("show", "list"):
        need(core[name]["safe"] is True and core[name]["idempotent"] is True, name)
    forget = yaml.safe_load(payload["memory.yaml"])["operations"]["forget"]
    need(forget["idempotent"] is True and not forget.get("safe"), "forget is a write")
    effects = loads(payload["set1.schema.json"])["$defs"]["model.Operation"]["properties"]
    need("pure" not in effects and {"safe", "idempotent", "idempotency", "atomic"} <= effects.keys(),
         "Operation effects")
    need({"annotation/addComment", "issue/listBlockingDependencies"} <= operations.keys(),
         "missing replacement operation")
    retired = {"issue/" + name for name in (
        "addComment", "listBlockingAnnotations", "advanceMolecule", "sweepIssues",
        "compareAndSetMetadata",
    )}
    need(retired.isdisjoint(operations), "unexpected former Issue operation")
    definitions = loads(payload["set1.schema.json"])["$defs"]
    check_list_presence(core["list"]["parameters"], definitions["core.list.arguments"])
    comment = definitions["annotation.addComment.arguments"]
    need(set(comment["required"]) == {"target", "body"}
         and comment["properties"]["target"] == {"$ref": "#/$defs/core.ref__model.Bead"}
         and "issue" not in comment["properties"], "expected generic comment target")
    for name, row in operations.items():
        need(row["packageAuthority"] == owners[name.split("/")[0]], name)
    members = {name: loads(payload[name + ".members.json"]) for name in PACKAGES}
    check_issue_bounds(members["issue"], definitions)
    check_documents(ROOT, members, owners, payload, definitions)
    check_presence(directory)
    negative_controls(members, owners, payload, ROOT)
    result = audit(owners, loads(payload["relationships.json"]), members, comment_owner="annotation", graph=True)
    need(result == {"links": {"issue": 28, "memory": 22, "annotation": 3}, "failures": []},
         "relationship resolution")
    print("Verified combined draft", index["manifest"])


if __name__ == "__main__":
    check(ROOT / "specs/generated/combined")
