"""Optional #1329 semantic pilot. Run from a checkout with jsonschema installed.

python3 conformance/v3/revision_fidelity.py [--reflection whole-operations.json]

The optional input is a JSON array of whole Operation representations from
one Core installation. This probe supports inline JSON Schema parameters.
It never contacts a service. Supply an independently trusted capture.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry
from referencing.exceptions import NoSuchResource

from public_set1 import check_revision_targets, require

ROOT = Path(__file__).resolve().parents[2] / "specs/generated"
VERBS = ("show", "update", "delete")


def offline(uri):
    raise NoSuchResource(ref=uri)


def validator(schema):
    return Draft202012Validator(schema, registry=Registry(retrieve=offline))


def target_checks(verb, accepts):
    # Wire unpinned<T> intersects an optional null with inherited Rev (string).
    for extra, allowed in [({}, True), ({"rev": "r7"}, verb == "show"),
                           ({"rev": None}, False), ({"rev": 0}, False),
                           ({"rev": False}, False)]:
        require(accepts({"id": "A", **extra}) == allowed, f"{verb}: {extra}")
    require(not accepts({}), f"{verb}: inherited id required")


def parameter_schema(verb, params, name, required):
    matches = [p for p in params if p["name"] == name]
    require(len(matches) == 1, f"{verb}: expected one {name}")
    param, = matches
    require(param.get("required", False) is required and "default" not in param,
            f"{verb}: {name} presence")
    node = param["type"]
    if node["kind"] != "json-type" or node["jsonSchema"]["kind"] != "inline":
        raise NotImplementedError(f"{verb}: expected inline {name} schema")
    schema = json.loads(node["jsonSchema"]["text"])
    Draft202012Validator.check_schema(schema)
    return validator(schema).is_valid


def reflected(rows, owners):
    for verb in VERBS:
        matches = [r for r in rows if r["type"] == "Operation" and r["authority"] == owners["model"]
                   and r["body"].get("packageAuthority") == owners["core"]
                   and r["body"].get("memberName") == verb]
        require(len(matches) == 1, f"{verb}: expected one matching Operation")
        params = matches[0]["body"]["signature"]["parameters"]
        target_checks(verb, parameter_schema(verb, params, "target", True))
        if verb != "show":
            accepts = parameter_schema(verb, params, "ifRevision", False)
            require(accepts("r7") and not accepts(None) and not accepts(False), verb + ": ifRevision")


def profile(folder):
    source = (folder / "manifest.json").read_bytes()
    manifest = json.loads(source)

    def load(name):
        data = (folder / name).read_bytes()
        require(sha256(data).hexdigest() == manifest["sha256"][name], name + " drift")
        return json.loads(data)

    schema, operations = load("set1.schema.json"), load("operations.json")
    check_revision_targets(schema, operations)
    for verb in VERBS:
        op = operations["core/" + verb]
        require(op["packageAuthority"] == manifest["authorities"]["core"]
                and op["memberName"] == verb, verb + " identity")
        args = schema["$defs"][op["arguments"].removeprefix("#/$defs/")]
        target = args["properties"]["target"]
        target_checks(verb, validator(schema).evolve(schema=target).is_valid)

        # Reproduce the original defect at one use site at a time. Keep the
        # argument and sibling target fields intact. Show gets the opposite
        # mutation: an over-restrictive projection that loses pinned reads.
        broken = deepcopy(schema)
        record = broken["$defs"][op["arguments"].removeprefix("#/$defs/")]
        fields = record["properties"]
        if verb == "show":
            fields["target"] = {"allOf": [target, {"not": {"required": ["rev"]}}]}
            witness = {"id": "a", "rev": "r7"}
        else:
            key = target["$ref"].removeprefix("#/$defs/")
            weakened = deepcopy(schema["$defs"][key])
            weakened["properties"]["rev"] = {"type": "null"}
            fields["target"] = weakened
            witness = {"id": "a", "rev": None}
        accepts = validator(broken).evolve(schema=fields["target"]).is_valid
        require(accepts(witness) == (verb != "show") and accepts({"id": "a"}), verb + " mutation")
        try:
            check_revision_targets(broken, operations)
        except ValueError as exc:
            require(str(exc).startswith(f"core/{verb} revision binding:") and str(witness) in str(exc),
                    f"wrong rejection: {exc}")
        else:
            raise ValueError(verb + " mutation survived")
    return sha256(source).hexdigest(), manifest["authorities"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reflection", type=Path)
    args = parser.parse_args()
    for name in ("set1", "combined"):
        digest, owners = profile(ROOT / name)
        print(name, digest, "arguments passed, pinned Show passed, 3 mutations rejected")
        if args.reflection:
            data = args.reflection.read_bytes()
            reflected(json.loads(data), owners)
            print(name, sha256(data).hexdigest(), "reflected targets passed")
    if not args.reflection:
        print("Reflection blocked: no capture supplied")


if __name__ == "__main__":
    main()
