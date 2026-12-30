"""Check native bundle projections. Pass generated Set 1 and combined directories."""
import json
from pathlib import Path
import sys

from jsonschema import Draft202012Validator


def check(folder):
    defs = json.loads((folder / "set1.schema.json").read_bytes())["$defs"]
    root = Draft202012Validator({"$defs": defs})
    schema = root.evolve(schema=defs["model.BeadSchema"])
    assert "model.JsonSchemaSource" not in defs
    record = {"kind": "record", "properties": []}
    for value in [record, {"kind": "never"}, dict(record, additionalProperties={"kind": "any"}),
                  dict(record, additionalProperties=dict(record, additionalProperties={"kind": "never"}))]:
        schema.validate(value)
    for value in [dict(record, open=False), dict(record, additionalProperties=True),
                  {"kind": "json-type", "jsonSchema": {"kind": "inline", "text": "{}"}}]:
        assert not schema.is_valid(value), value
    scalar = {"kind": "scalar", "of": "string"}
    root.evolve(schema=defs["model.Type"]).validate({"memberName": "Text", "bodySchema": scalar})
    pair = {"kind": "tuple", "elements": [scalar, {"kind": "literal", "value": None}]}
    schema.validate(pair)
    schema.validate({"kind": "tuple", "elements": [pair, pair]})
    root.evolve(schema=defs["model.Type"]).validate({"memberName": "Pair", "bodySchema": pair})
    for invalid in [dict(pair, elements=slots) for slots in ([], [scalar], [None, scalar])]:
        assert not schema.is_valid(invalid), invalid
    assert not schema.is_valid(dict(pair, element=scalar))
    invalid_bodies = (pair, scalar, {"kind": "any"}, {"kind": "record"}, dict(record, surprise=True))
    for kind in ("GraphType", "BeadType", "RelationshipType"):
        validator = root.evolve(schema=defs["model." + kind])
        for abstract in (True, False):
            body = {"memberName": "Node", "abstract": abstract, "supertypes": [], "bodySchema": record}
            validator.validate(body)
            for invalid in invalid_bodies:
                assert not validator.is_valid(dict(body, bodySchema=invalid)), (kind, invalid)
    members = root.evolve(schema=defs["model.Package"]["properties"]["members"])
    members.validate({"module/member": {"id": "other/42"}})
    assert not members.is_valid({"module/member": {"id": 42}})
    for verb in ("update", "delete"):
        args = defs["core." + verb + ".arguments"]
        target = root.evolve(schema=args["properties"]["target"])
        target.validate({"id": "A"})
        for rev in (None, "r1"):
            assert not target.is_valid({"id": "A", "rev": rev})
    root.evolve(schema=defs["core.show.arguments"]["properties"]["target"]).validate(
        {"id": "A", "rev": "r1"})
    count = refusals = 0
    graph_types = set()
    for file in sorted(folder.glob("*.members.json")):
        for row in json.loads(file.read_bytes()):
            contract = root.evolve(schema=defs["model." + row["type"]])
            error = next(contract.iter_errors(row["body"]), None)
            if error:
                raise ValueError(f"{file.name} {row['id']} {error.json_path}: {error.message[:150]}")
            count += 1
            if row["type"] in ("BeadType", "RelationshipType"):
                graph_types.add(row["type"])
                for invalid in invalid_bodies:
                    mutated = dict(row["body"], bodySchema=invalid)
                    assert not contract.is_valid(mutated), (file.name, row["id"], invalid)
                    refusals += 1
    if "issue.Issue" in defs:
        assert all((folder / f"{name}.members.json").is_file()
                   for name in ("issue", "memory", "annotation"))
        assert graph_types == {"BeadType", "RelationshipType"}, graph_types
    print(folder.name, count, "installed bodies checked,", refusals, "invalid graph bodies rejected")


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) < 2:
        raise SystemExit("run with assertions enabled and at least one bundle directory")
    for source in sys.argv[1:]:
        check(Path(source))
