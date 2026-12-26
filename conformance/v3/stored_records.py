"""Offline stored-record examples. Run python3 conformance/v3/stored_records.py.

Use --bounds separately for #1163. Optional --producer takes a combined
Memory Probe output directory, its reviewed manifest SHA256 and the JSON
outputs of Lumen test_literal_round_trip and test_declaring_home, in order.
These are extra producer fixtures, never replacements for the public locks.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from jsonschema import Draft202012Validator
import yaml

from combined_gate import INDEX, HERE, ROOT, loads, need, reviewed_index, verified
from package_documents import record_contract, value_key


def same(actual, expected, label):
    need(value_key(actual) == value_key(expected), label)


def payload(directory, digest, package):
    manifest = loads(verified(directory / "manifest.json", digest))

    def read(name):
        return verified(directory / name, manifest["sha256"][name])

    return (yaml.safe_load(read(package + ".yaml")), loads(read(package + ".members.json")),
            loads(read("set1.schema.json"))["$defs"])


def fields(record):
    result = {p["name"]: p for p in record["properties"]}
    need(len(result) == len(record["properties"]), "duplicate field")
    return result


def stored(defs, name, record):
    schema = defs[name]
    props = {k: p for k, p in fields(record).items() if p.get("access") != "computed"}
    same(set(schema["properties"]), set(props), name + " stored fields")
    same(set(schema["required"]), {k for k, p in props.items() if p["required"]},
         name + " stored presence")
    return Draft202012Validator({"$defs": defs, **schema}).is_valid


def issue(bounds):
    index, _ = reviewed_index(HERE / "combined-identities.json", INDEX, graph=True)
    doc, rows, defs = payload(ROOT / "specs/generated/combined", index["manifest"], "issue")
    records = {r["body"]["memberName"]: r["body"]["bodySchema"]
               for r in rows if r["type"] == "BeadType"}
    additions = dict(awaitType="timer", awaitId="42", timeout="PT1M", waiters=["a", "b"],
                     sourceFormula="source", sourceLocation="steps[0]")
    base = fields(records["Issue"])
    failures = []
    for name, count in (("Issue", 39), ("Bug", 39), ("Gate", 45)):
        record = records[name]
        record_contract(doc["beadTypes"], name, record)
        props = fields(record)
        extra = additions if name == "Gate" else {}
        need(len(props) == count and props.keys() - base.keys() == extra.keys(), name)
        same({key: props[key] for key in base}, base, name + " inherited descriptors")
        valid = stored(defs, "issue." + name, record)
        body = dict(title="before", status="open", priority=0, dependencies=[], **extra)
        need(valid(body), name + " seed")
        for key, value in (("priority", -1), ("priority", 5), ("estimatedMinutes", -1)):
            need(not valid(body | {key: value}), name + " generated " + key)
            if bounds:
                rule = props[key]["type"]
                need(rule["kind"] == "scalar" and rule["of"] == "integer", name + "." + key)
                for good in (0, 4):
                    need(valid(body | {key: good}) and
                         Draft202012Validator(rule.get("constraints", {})).is_valid(good),
                         name + " valid " + key)
                if Draft202012Validator(rule.get("constraints", {})).is_valid(value):
                    failures.append(f"{name}.{key} accepted {value}")
        if bounds:
            continue
        need(props["dependencies"]["access"] == "readonly", name + " owner")
        need(props["ready"]["access"] == "computed", name + " readiness")
        for key, prop in props.items():
            if prop.get("access") == "computed":
                need(not valid(body | {key: False}), name + " stored computed " + key)
        need(not valid(body | {"title": ""}), name + " title minimum")
        for key in ("status", "priority"):
            need("default" not in props[key], name + " CLI default leaked")
            need(not valid({k: v for k, v in body.items() if k != key}), name + " missing " + key)
        # Project a stored row through the effective field inventory on read.
        before = loads(json.dumps(body))
        edited = {k: before[k] for k in props if k in before} | {"title": "after"}
        need(valid(edited), name + " edit")
        same(loads(json.dumps(edited)), body | {"title": "after"}, name + " preservation")
    need(not failures, "#1163 reflected constraints: " + ", ".join(failures))
    print(index["manifest"], "Issue/Bug/Gate", "scalar bounds" if bounds else "stored records")


def defaults(doc, rows, defs, name, expected):
    member, = (r["body"] for r in rows if r["type"] == "BeadType"
               and r["body"]["memberName"] == name)
    record = member["bodySchema"]
    record_contract(doc["beadTypes"], name, record)
    key = "memory." + name
    valid = stored(defs, key, record)
    reflected = fields(record)
    for source in (defs[key]["properties"], reflected):
        actual = {k: p["default"] for k, p in source.items() if "default" in p}
        same(actual, expected, name + " default presence and values")
    # A synthetic refinement reuses this real record unchanged. This checks
    # the consumer only, independently of producer support for descendants.
    declarations = doc["beadTypes"] | {"Derived": {"refines": name, "properties": {}}}
    record_contract(declarations, "Derived", record)
    altered = deepcopy(record)
    del fields(altered)["p"]["default"]
    try:
        record_contract(declarations, "Derived", altered)
    except ValueError as exc:
        need("Derived.p default presence" in str(exc), str(exc))
    else:
        raise ValueError("lost inherited default")
    for explicit in ({}, {"p": 0}):
        created = deepcopy(actual) | {"title": "first"} | explicit
        same(created, expected | {"title": "first"} | explicit, name + " creation")
        need(valid(created), name + " stored")
        edited = loads(json.dumps(created)) | {"title": "second"}
        need(valid(edited), name + " title edit")
        same(edited, expected | {"title": "second"} | explicit, name + " preservation")
        if "maybe" in expected:
            del edited["maybe"]
            need(valid(edited), "optional null default became required")
            edited["data"]["x"].append(True)
            same(actual["data"], expected["data"], "shared mutable default")
        need(not valid(edited | {"p": None}), name + " explicit null")
        need(not valid({k: v for k, v in edited.items() if k != "p"}), name + " absent p")
    return valid


def producer(directory, digest, literal, inherited):
    doc, rows, defs = payload(Path(directory), digest, "memory")
    binding, = (r["body"] for r in rows if r["type"] == "Package")
    definition, = (r for r in rows if r["type"] == "PackageDefinition")
    member, = (r for r in rows if r["id"] == binding["members"]["Probe"])
    same(member["body"]["definition"], definition["id"], "Probe link")
    same(binding["definition"], definition["id"], "binding link")
    same(member["body"]["packageAuthority"], doc["authority"], "Probe authority")
    need(member["body"]["memberName"] == "Probe", "Probe address")
    header, prose = definition["body"]["document"][4:].split("\n---\n", 1)
    same(yaml.safe_load(header)["beadTypes"]["Probe"], doc["beadTypes"]["Probe"], "Probe header")
    need("p: integer = 2" in prose, "authored p")
    same(fields(member["body"]["bodySchema"])["p"]["type"]["of"], "integer", "reflected p")
    need(doc["beadTypes"]["Probe"]["properties"]["p"]["type"] == "model.integer", "integer")
    expected = dict(p=2, zero=0, flag=False)
    valid = defaults(doc, rows, defs, "Probe", expected)
    for bad in (False, 0.5):
        need(not valid(expected | dict(title="first", p=bad)), "noninteger p")
    # Explicit nullable default is introduced at the package boundary.
    data = loads(Path(literal).read_bytes())
    defaults(data["package"], data["members"], data["schema"], "Foo",
             expected | dict(data={"x": [0, False]}, maybe=None))
    data = loads(Path(inherited).read_bytes())
    child, = (r["body"] for r in data["members"] if r["type"] == "BeadType")
    record = child["bodySchema"]
    props = fields(record)
    home = data["docs"]["annotation"]["authority"]
    relationship = props["other"]["type"]["relationship"]
    same(relationship["authority"], home, "declaring home")
    need(relationship.get("memberName", relationship.get("type")) == "Arc", "relationship name")
    same(props["derived"]["type"], {"kind": "scalar", "of": "string"}, "parent alias")
    need(record["title"] == "name" and record["list"] == [], "inherited and overridden roles")
    need(props["name"]["access"] == "readonly" and props["derived"]["access"] == "computed",
         "inherited access")
    valid = stored(data["definitions"], "memory.Child", record)
    row = dict(name="kept", other={}, x=False)
    need(valid(row) and not valid(row | {"name": ""}), "inherited lower bound")
    print(digest, "supplemental producer fixtures")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--bounds", action="store_true")
    mode.add_argument("--producer", nargs=4, metavar=("OUTPUT", "SHA256", "LITERAL", "INHERITED"))
    args = parser.parse_args()
    if args.producer:
        producer(*args.producer)
    else:
        issue(args.bounds)
