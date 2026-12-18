"""Independent resolution of the synthetic operation-only Model fixture."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from .frozen import ROOT, digest
from .read_scope import verify
from .service_cases import decode, require
from .set1_trial import NESTED, declarations, verify_trial

EXAMPLE = ROOT / "fixtures/set1/nested-example.json"


def resolve(sample):
    resolved = {}
    for package, doc in sample["packages"].items():
        require(package == doc["package"], "package mismatch")
        members = sample["members"][package]
        declared = dict(declarations(doc))
        require(declared.keys() == members.keys(), "binding coverage")
        ids = set()
        for name, declaration in declared.items():
            key = package + "/" + name
            op = sample["operations"][key]
            require(
                op["memberName"] == name and op["packageAuthority"] == doc["authority"],
                "member identity",
            )
            require(
                op["declaration"] == package + ".yaml#" + declaration,
                "distribution pointer",
            )
            pointer = "/body/members/" + name.replace("~", "~0").replace("/", "~1")
            require(op["memberPointer"] == pointer, "installed pointer")
            ref = members[name]
            ident = ref.get("id")
            require(
                isinstance(ident, str)
                and ident
                and ref.get("scope") is None
                and "rev" not in ref,
                "local current ID",
            )
            require(ident not in ids, "duplicate target")
            ids.add(ident)
            resolved[key] = ident
    require(
        resolved.keys() == sample["operations"].keys()
        and resolved == sample["targets"],
        "target mismatch",
    )
    return resolved


def run(folder):
    report = verify_trial(folder)
    require(report["manifest"] == NESTED, "wrong build")
    data = EXAMPLE.read_bytes()
    require(
        digest(data)
        == "ca5c6ef390af447f4807adc7fd6414721ccbce0b52e9b10eb2de3ee74e81cf69",
        "example drift",
    )
    report["example"] = digest(data)
    report["syntheticTargets"] = resolve(decode(data))
    schema = decode((folder / "set1.schema.json").read_bytes())
    ops = decode((folder / "operations.json").read_bytes())
    inputs = verify()
    report["inputSource"] = inputs["source"]
    report["schemaAccepts"] = {}
    for case in inputs["cases"]:
        name = case["case"].split("/")[0]
        validator = Draft202012Validator(
            {"$defs": schema["$defs"], "$ref": ops["stdlib/" + name]["arguments"]}
        )
        errors = list(validator.iter_errors(case["arguments"]))
        if case["expect"] == "scope-binding-accepted":
            require(not errors, case["case"] + str(errors[:1]))
        else:
            require(
                len(errors) == 1
                and not errors[0].path
                and errors[0].validator == "additionalProperties",
                case["case"],
            )
        report["schemaAccepts"][case["case"]] = not errors
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
