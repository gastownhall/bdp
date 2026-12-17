"""Compile the isolated review package with the pinned Set 1 tooling."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys

import yaml

NAME = "beads-oss"
TOOLING = "e8dd2af121f438f23ed740f149f8a324025c89ca"
TOOLS = {
    "build.py": "04e041afe42daa1e5e7cbc42b7b2d9d5178bb01b302a98b1b9ffa1b0d81c9524",
    "projection.py": "b0f169616da75f58aa0bd608c28f5c8aa33c90c5ac389331f7a7a4e48a5fd0ae",
    "member_paths.py": "fa14a77fee25936536414c500757357f4d4ea78a6dc2976698a41941c6caa118",
}


def inline_types(definitions, schema):
    """Make a standalone inline value type with just its local dependencies."""
    closure = {}

    def visit(value):
        if isinstance(value, list):
            for child in value:
                visit(child)
        elif isinstance(value, dict):
            if "$ref" in value:
                ref = value["$ref"]
                if not ref.startswith("#/$defs/"):
                    raise ValueError(f"external schema reference {ref}")
                key = ref.removeprefix("#/$defs/")
                if key not in closure:
                    closure[key] = definitions[key]
                    visit(definitions[key])
            for child in value.values():
                visit(child)

    visit(schema)
    local = schema | ({"$defs": closure} if closure else {})
    return {"kind": "json-type", "jsonSchema": {
        "kind": "inline", "text": json.dumps(local, separators=(",", ":"))}}


def operation_bodies(doc, schema, operations):
    """Prepare descriptor content. The installing provider owns addresses."""
    definitions = schema["$defs"]
    result = {}
    for op in operations.values():
        name = op["memberName"]
        *segments, leaf = name.split("/")
        node = doc
        for segment in segments:
            node = node["modules"][segment]
        decl = node["operations"][leaf]
        args = definitions[op["arguments"].removeprefix("#/$defs/")]
        parameters = []
        for key, entry in args["properties"].items():
            hints = decl["parameters"][key].get("$metadata", {})
            param = {"name": key, "required": key in args.get("required", []),
                     "type": inline_types(definitions, entry)}
            if "extern.cli" in hints:
                param["metadata"] = {"extern": {"cli": hints["extern.cli"]}}
            if "description" in hints:
                param["about"] = hints["description"]
            parameters.append(param)
        signature = {"parameters": parameters,
                     "success": inline_types(definitions, {"$ref": op["success"]})}
        body = {"memberName": name, "packageAuthority": doc["authority"],
                "about": decl["about"], "signature": signature,
                "safe": decl.get("safe", False),
                "idempotent": decl.get("idempotent", False),
                "responseFormat": op["responseFormat"]}
        result[name] = {"body": body, "metadata": {
            "extern": {"cli": decl["$metadata"]["extern.cli"]}}}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bdp", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    tools = args.bdp.resolve() / "scripts/set1"
    for name, digest in TOOLS.items():
        if sha256((tools / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"expected {name} from BDP {TOOLING}")
    sys.path.insert(0, str(tools))
    import build

    # This call checks the eight source files, compiler digest and PyYAML.
    shared = json.loads(build.build(build.ROOT)["set1.schema.json"])
    model = inline_types(shared["$defs"], {"$ref": "#/$defs/model.Operation"})
    path = Path(__file__).with_name(NAME + ".lumen.md")
    raw = path.read_bytes()
    text = raw.decode()
    header = yaml.safe_load(text.split("---\n")[1])
    if header != {"package": NAME, "version": build.VERSION, "extern.cli.mount": "/"}:
        raise ValueError("review the package manifest")
    pkg = build.bind({path.name: build.read_package(text)}, package=NAME)
    errors = [d for d in pkg.diagnostics if d.severity == "error"]
    if errors:
        raise ValueError(errors)
    # Private build profile. No imports or global registry resolution.
    build.IMPORTS[NAME] = []
    authority = {"scope": "uri", "id": "https://example.invalid/beads-oss",
                 "rev": build.digest(raw)}
    doc = build.Lower({NAME: pkg}).package_doc(NAME, pkg, {NAME: authority})
    schema, ops, _, _ = build.Projection({NAME: doc}).compile()
    files = {
        NAME + ".yaml": yaml.safe_dump(doc, sort_keys=False, allow_unicode=True),
        "operations.json": build.encode(ops),
        "schema.json": build.encode(schema),
        "operation-bodies.json": build.encode(operation_bodies(doc, schema, ops)),
        "operation-model.json": build.encode(json.loads(model["jsonSchema"]["text"])),
    }
    files["manifest.json"] = build.encode({
        "source": path.name, "authority": authority, "cliMount": header["extern.cli.mount"],
        "tooling": TOOLING, "lumen": build.LUMEN, "pyyaml": yaml.__version__,
        "sha256": {k: build.digest(v.encode()) for k, v in files.items()},
    })
    args.output.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (args.output / name).write_bytes(data.encode())


if __name__ == "__main__":
    main()
