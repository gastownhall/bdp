"""Check the RC6 read subset against an offline operation index."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from .read_scope import EXAMPLES
from .service_cases import decode, require
from .set1_stdlib import check_rc6_inventory, scope_variants
from .set1_trial import FOUR, MODEL_RENAME, SEPARATED, verify_trial

EXCLUDED = {"stdlib." + name for name in ("Annotation", "Comment", "Label", "KvEntry")}


def dependencies(ops):
    result = {}
    for graph in ("", "Schema"):
        suffix = graph + "Closure"
        names = {
            node
            for op in ops.values()
            for role in ("arguments", "success", "limits")
            for node in op.get(role + suffix, [])
        }
        require(names and not names.intersection(EXCLUDED), "out-of-scope dependency")
        result[graph.lower() or "source"] = sorted(names)
    return result


def run(folder):
    report = verify_trial(folder)
    ops = decode((folder / "operations.json").read_bytes())
    check_rc6_inventory(ops, four=report["manifest"] in (FOUR, MODEL_RENAME))
    if report["manifest"] in (FOUR, MODEL_RENAME):
        require(
            all(
                v["transport"] == ("GET" if k == "core/show" else "Call")
                for k, v in ops.items()
            ),
            "transport drift",
        )
        report["providerQualification"] = "not-run"
        report["operationDependencies"] = dependencies(ops)
        report["excludedDeclarations"] = sorted(EXCLUDED)
        report["typeDisposition"] = "open source discrepancy"
        report["additionalRequiredContracts"] = ["Protocol", "Model"]
    if report["manifest"] in (SEPARATED, FOUR, MODEL_RENAME):
        require(not report["scopeParameters"], "unexpected scope parameter")
        report["buildOperations"] = sorted(ops)
    schema = decode((folder / "set1.schema.json").read_bytes())
    verdicts = {}
    for name, arguments in {**EXAMPLES, "graph": {"roots": [{"id": "a"}]}}.items():
        ref = ops["stdlib/" + name]["arguments"]
        validate = Draft202012Validator({"$defs": schema["$defs"], "$ref": ref})
        for variant, args in scope_variants(arguments).items():
            key = f"{name}/scope/{variant}"
            errors = list(validate.iter_errors(args))
            if variant == "omitted":
                require(not errors, key)
            else:
                require(
                    len(errors) == 1
                    and not errors[0].path
                    and errors[0].validator == "additionalProperties",
                    key,
                )
            verdicts[key] = not errors
    report["argumentSchemaAccepts"] = verdicts
    return report


if __name__ == "__main__":
    print(json.dumps(run(Path(sys.argv[1])), indent=2))
