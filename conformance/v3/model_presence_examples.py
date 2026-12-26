"""Offline operation presence checks for Core List and the published Common package pairs."""
import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from model_installation import check_parameters, rejected
from package_documents import require, value_key


def literal(field):
    return {"default": field["default"]} if "default" in field else {}


def reflect(fields):
    # Project just the presence facets. Keep type validation in the linked schema.
    return [{"name": name, "required": not field.get("optional", False), **literal(field)}
            for name, field in fields.items()]


def distribute(parameters):
    return {p["name"]: {**({} if p.get("required", True) else {"optional": True}), **literal(p)}
            for p in parameters}


def validate(fields, schema, supplied, expected):
    before = value_key(supplied)
    effective = {name: f["default"] for name, f in fields.items() if "default" in f} | supplied
    required = {name for name, f in fields.items() if not f.get("optional")}
    valid = required <= effective.keys() and schema.is_valid(effective)
    require(valid == (expected is not None), f"admission {supplied}")
    if valid:
        require(value_key(effective) == value_key(expected), "effective arguments")
    require(value_key(supplied) == before, "changed wire input")


def check_list_presence(fields, arguments):
    """Core List has no members file. Check each bundle against the declared contract."""
    names = ("where", "sort", "limit", "select", "includeSystem")
    expected = {name: {"optional": True} for name in names}
    expected["includeSystem"]["default"] = False
    require(tuple(fields) == names, "Core List parameters")
    require(all(field.get("optional") is True for field in fields.values()), "Core List optional")
    parameters = reflect(fields)
    check_parameters(expected, parameters)
    require(arguments.get("required", []) == [], "Core List required arguments")
    props = arguments["properties"]
    require(props.keys() == expected.keys(), "Core List argument names")

    def reject_change(index, replacement, reason):
        changed = parameters.copy()
        changed[index] = replacement
        rejected(lambda: check_parameters(expected, changed), reason)

    for index, name in enumerate(names):
        require(value_key(literal(props[name])) == value_key(literal(expected[name])),
                "Core List argument default " + name)
        # Omission still binds when a required input has a default. Test the
        # declaration independently, including the implicit required case.
        original = parameters[index]
        implicit = {"name": name, **literal(original)}
        for bad in (implicit, dict(original, required=True)):
            reject_change(index, bad, "requiredness")
        wrong = ({"name": name, "required": False} if name == "includeSystem"
                 else dict(original, default=False))
        reject_change(index, wrong, "default")
    for bad in (True, 0, None):
        reject_change(-1, dict(parameters[-1], default=bad), "default")

    schema = Draft202012Validator(arguments)
    validate(fields, schema, {}, {"includeSystem": False})
    for flag in (False, True):
        validate(fields, schema, {"includeSystem": flag}, {"includeSystem": flag})
    validate(fields, schema, {"includeSystem": None}, None)


def check_presence(directory):
    def read(name):
        return json.loads((directory / name).read_bytes())

    definitions = read("set1.schema.json")["$defs"]
    # Core shares the declaration shape. Never run Signature conversion on metadata.
    validator = Draft202012Validator({"$defs": definitions})
    for direction in ("requestMetadata", "replyMetadata"):
        rule = definitions["core.Capabilities"]["properties"][direction]
        accepts = validator.evolve(schema=rule).is_valid
        key = {"name": "trace", "type": {"kind": "scalar", "of": "bool"}}
        for flag in ({}, {"required": True}, {"required": False}):
            require(accepts([key | flag]), direction)
        require(not accepts([dict(key, required=None)]), direction + " null required")

    catalog = read("operations.json")
    count = total = 0
    for package in ("issue", "memory", "annotation"):
        operations = yaml.safe_load((directory / f"{package}.yaml").read_bytes())["operations"]
        rows = read(f"{package}.members.json")
        for row in rows:
            if row["type"] != "Operation":
                continue
            body = row["body"]
            name = body["memberName"]
            fields = operations.pop(name).get("parameters", {})
            params = body["signature"].get("parameters", [])
            check_parameters(fields, params)
            require(all(type(p.get("required")) is bool for p in params), "implicit generated flag")
            require(value_key(reflect(distribute(params))) == value_key(reflect(fields)), name)
            entry = catalog[f"{package}/{name}"]
            args = definitions[entry["arguments"].split("/")[-1]]
            require(set(args.get("required", [])) == {p["name"] for p in params if p["required"]},
                    name + " required names")
            require(args["properties"].keys() == fields.keys(), name + " argument names")
            for key, field in fields.items():
                require(value_key(literal(args["properties"][key])) == value_key(literal(field)),
                        name + " argument default")
            count += 1
            total += len(params)
        require(not operations, "missing reflected operations")

    # A real call, including the defaulted flag and a missing required string.
    original = yaml.safe_load((directory / "annotation.yaml").read_bytes())
    fields = original["operations"]["renameLabel"]["parameters"]
    signature = next(r["body"]["signature"] for r in read("annotation.members.json")
                     if r["body"].get("memberName") == "renameLabel")
    params = signature["parameters"]
    for i in range(len(params)):
        changed = [dict(p) for p in params]
        changed[i]["required"] = not changed[i]["required"]
        rejected(lambda: check_parameters(fields, changed), "requiredness")
    current = [dict(p) for p in params]
    del current[0]["required"]
    check_parameters(fields, current)
    del current[-1]["required"]
    rejected(lambda: check_parameters(fields, current), "requiredness")
    schema = Draft202012Validator(definitions["annotation.renameLabel.arguments"])
    names = {"oldLabel": "a", "newLabel": "b"}
    for form in (fields, distribute(params)):
        validate(form, schema, names, dict(names, dryRun=False))
        validate(form, schema, dict(names, dryRun=True), dict(names, dryRun=True))
        validate(form, schema, {"oldLabel": "a"}, None)
        validate(form, schema, dict(names, dryRun=None), None)

    # Only an independently identified older Signature takes this migration.
    old = [{"name": "a"}, {"name": "b", "required": True}, {"name": "c", "required": False}]
    migrated = [{"required": False, **p} for p in old]
    require(distribute(migrated) == {"a": {"optional": True}, "b": {}, "c": {"optional": True}},
            "legacy optional omission")
    require(distribute(old)["a"] == {} and "required" not in old[0], "current omission")

    fields = {"n": {"optional": False, "default": 0}, "flag": {"default": False},
              "note": {"default": None}, "title": {}, "extra": {"optional": True}}
    schema = Draft202012Validator({"type": "object", "additionalProperties": False,
        "properties": {"n": {"type": "integer"}, "flag": {"type": "boolean"},
                       "note": {"type": ["null", "string"]}, "title": {"type": ["null", "string"]},
                       "extra": {"type": "string"}}})
    defaults = {"n": 0, "flag": False, "note": None}
    for form in (fields, distribute(reflect(fields))):
        validate(form, schema, {}, None)
        validate(form, schema, {"title": None}, dict(defaults, title=None))
        explicit = {"title": "", "note": "x", "flag": True, "n": 3}
        validate(form, schema, explicit, explicit)
        for bad in ({"flag": None}, {"n": False}, {"extra": None}):
            validate(form, schema, {"title": "a", **bad}, None)
    print(f"Verified {total} parameters across {count} published operations")


if __name__ == "__main__":
    generated = Path(__file__).resolve().parents[2] / "specs/generated"
    for profile in ("set1", "combined"):
        directory = generated / profile
        core = yaml.safe_load((directory / "core.yaml").read_bytes())
        definitions = json.loads((directory / "set1.schema.json").read_bytes())["$defs"]
        check_list_presence(core["operations"]["list"]["parameters"], definitions["core.list.arguments"])
        print(f"Verified {profile} Core List presence and defaults")
    check_presence(generated / "combined")
