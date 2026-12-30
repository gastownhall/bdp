"""Check public Set 1 release inputs, then replay the standalone consumer in isolation."""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

from model_presence_examples import check_list_presence
from public_set1 import check, load, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "scripts/set1"))
from projection import Projection

PACKAGES = {"model": (), "core": ("model",), "stdlib": ("model", "core")}
SOURCES = ["protocol", "packages/model/model", "packages/model/values",
           "packages/model/expressions", "packages/model/distribution",
           "packages/core/core", "packages/core/wire", "packages/stdlib/stdlib"]
OUTPUTS = ("set1.schema.json", "operations.json", "closure.json", "schema-refs.json")


def encode(value):
    return (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def consistency(manifest, payload):
    # Reconstruct the input set independently of the manifest and private compiler.
    sources = {f"specs/src/{name}.lumen.md": digest((ROOT / f"specs/src/{name}.lumen.md").read_bytes())
               for name in SOURCES}
    require(manifest["sources"] == sources, "stale source inventory")
    snapshot = digest(encode(sources))
    authorities = {k: f"urn:bdp:rc7:{snapshot}:{k}" for k in PACKAGES}
    require(manifest["authorities"] == authorities, "wrong snapshot")
    docs = {}
    for name, deps in PACKAGES.items():
        data = payload[name + ".yaml"]
        doc = yaml.safe_load(data)
        require(yaml.safe_dump(doc, sort_keys=False).encode() == data, f"noncanonical {name}")
        require(doc["package"] == name and doc["version"] == "0.2.3" and
                doc["authority"] == authorities[name], f"wrong package identity {name}")
        require(doc.get("imports", {}) == {
            dep: {"version": "0.2.3", "authority": authorities[dep]} for dep in deps
        }, f"wrong imports {name}")
        docs[name] = doc
    graph = docs["model"]["beadTypes"]["GraphType"]
    require(graph.get("abstract") is True, "GraphType must be abstract")
    # Public YAML is sufficient to reproduce all four JSON files. Never replace
    # the files consumed by the independent vectors with this reconstruction.
    for name, value in zip(OUTPUTS, Projection(docs).compile(), strict=True):
        require(payload[name] == encode(value), f"package projection mismatch: {name}")
    return docs


def rejected(action, expected):
    try:
        action()
    except ValueError as error:
        if expected in str(error):
            return
        raise
    raise ValueError(f"negative control accepted: {expected}")


def authority_controls(manifest, files):
    """Offline #991.2 and #991.5 controls. No provider or migration is run."""
    def stage(directory, name, doc):
        payload = {**files, name: yaml.safe_dump(doc, sort_keys=False).encode()}
        hashes = {k: digest(data) for k, data in payload.items()}
        candidate = encode(dict(manifest, sha256=hashes))
        for key, data in payload.items():
            (directory / key).write_bytes(data)
        (directory / "manifest.json").write_bytes(candidate)
        # Deliberately supply the new digest to reach semantic checks.
        proposed, content = load(directory, digest(candidate))
        consistency(proposed, content)

    # Stdlib -> Core -> Model. Leave Stdlib and all package identities
    # unchanged. Swap the indirect import, then change Model in place.
    core = yaml.safe_load(files["core.yaml"])
    core["imports"]["model"]["authority"] += ":other"
    model = yaml.safe_load(files["model.yaml"])
    model["beadSchemas"]["MemberId"]["properties"]["authority"]["optional"] = True
    with tempfile.TemporaryDirectory() as tmp:
        rejected(lambda: stage(Path(tmp), "core.yaml", core), "wrong imports core")
        rejected(lambda: stage(Path(tmp), "model.yaml", model),
                 "package projection mismatch: set1.schema.json")

    # Recheck the previously verified snapshot, including actual write and
    # guard argument schemas. These are shape checks, not store effects.
    consistency(manifest, files)
    frozen = HERE / "service/fixtures/rc6"
    old = json.loads((frozen / "manifest.json").read_bytes())["authorities"]["model"]
    legacy = Draft202012Validator(json.loads((frozen / "set1.schema.json").read_bytes()),
                                  format_checker=FormatChecker())
    current = Draft202012Validator(json.loads(files["set1.schema.json"]),
                                   format_checker=FormatChecker())

    def cases(authority):
        typ = {"type": "Operation", "authority": authority}
        guard = {"kind": "is-type", "type": typ, "match": "exact"}
        return {
            "model.MemberId": {"memberName": "Operation", "authority": authority},
            "core.create.arguments": dict(typ, body={}),
            "core.update.arguments": {"target": {"id": "a"}, "precondition": [guard],
                                      "body": {"kind": "replace", "value": {}}},
        }

    def accepts(schema, name, value):
        return schema.evolve(schema={"$ref": "#/$defs/" + name}).is_valid(value)

    for name, value in cases(manifest["authorities"]["model"]).items():
        require(accepts(current, name, value), f"current authority rejected in {name}")
    for invalid in ({"memberName": "Operation"}, {"type": "Operation"},
                    {"type": "Operation", "authority": manifest["authorities"]["model"]}):
        require(not accepts(current, "model.MemberId", invalid), "unresolved declaration")
    # Choose refusal without an explicit mapping. The id alone is already
    # a valid URI, but it cannot stand in for scope and revision.
    for ref in (old, dict(old, rev="other"), dict(old, scope="https://other.example/"),
                {"id": old["id"], "scope": old["scope"]}, {"id": old["id"], "rev": old["rev"]}):
        require(accepts(current, "model.ResourceRef", ref), "ordinary reference rejected")
        for name, value in cases(ref).items():
            old_name, old_value = name, value
            if name == "model.MemberId":
                old_name, old_value = "model.TypeRef", {"authority": ref, "type": "Operation"}
            require(accepts(legacy, old_name, old_value), f"bad legacy control in {name}")
            require(not accepts(current, name, value), f"legacy authority accepted in {name}")


MODES = ("read", "create", "replace", "merge")


def access_controls(projection):
    # Validate actual body instances. The public full-representation schema
    # and the service duty to report ancestry remain independent checks.
    supplied = {"memberName": "Task", "bodySchema": {"kind": "record", "properties": []}}
    for mode in MODES:
        schema = projection.access_schema("model.BeadType", mode)
        Draft202012Validator.check_schema(schema)
        valid = Draft202012Validator(schema, format_checker=FormatChecker()).is_valid
        require(not valid(dict(supplied, bodySchema={"kind": "any"})), f"non-record admitted on {mode}")
        require(valid(supplied), f"client fields rejected on {mode}")
        require(valid({"memberName": "Task"}) == (mode == "merge"), f"required bodySchema on {mode}")
        require(valid({"bodySchema": {"kind": "record", "properties": []}}) == (mode == "merge"),
                f"inherited memberName on {mode}")
        require(valid(dict(supplied, supertypes=[])) == (mode == "read"),
                f"computed assignment on {mode}")
        require(not valid(dict(supplied, supertypes=False)), f"malformed supertypes on {mode}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--access-schema", metavar="PACKAGE.TYPE", help="emit one body schema")
    parser.add_argument("--mode", choices=MODES)
    args = parser.parse_args()
    if (args.access_schema is None) != (args.mode is None):
        parser.error("--access-schema and --mode must be supplied together")
    folder = ROOT / "specs/generated/set1"
    pin = (HERE / "set1.sha256").read_text().strip()
    manifest, files = load(folder, pin)
    docs = consistency(manifest, files)
    check_list_presence(docs["core"]["operations"]["list"]["parameters"],
                        json.loads(files["set1.schema.json"])["$defs"]["core.list.arguments"])
    projection = Projection(docs)
    if args.access_schema is not None:
        try:
            schema = projection.access_schema(args.access_schema, args.mode)
        except (ValueError, KeyError) as exc:
            parser.error(str(exc))
        Draft202012Validator.check_schema(schema)
        sys.stdout.buffer.write(encode(schema))
        return
    access_controls(projection)
    authority_controls(manifest, files)
    require(load(folder, pin) == (manifest, files), "verified bundle changed during staging")
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp) / "set1"
        shutil.copytree(folder, directory)
        shutil.copyfile(HERE / "public_set1.py", Path(tmp) / "public_set1.py")
        subprocess.run([sys.executable, "-I", "public_set1.py", "set1", pin],
                       check=True, cwd=tmp)
        rejected(lambda: load(directory, "0" * 64), "digest mismatch for manifest")
        (directory / "operations.json").write_bytes(b"{}")
        rejected(lambda: load(directory, pin), "digest mismatch for operations")
        (directory / "operations.json").unlink()
        rejected(lambda: load(directory, pin), "unexpected Set 1 inventory")
    rejected(lambda: consistency(dict(manifest, sources={}), files), "stale source")
    # An updated checksum must not make swapped bindings or divergent schemas valid.
    ops = json.loads(files["operations.json"])
    ops["stdlib/count"]["success"] = ops["stdlib/graph"]["success"]
    schema = json.loads(files["set1.schema.json"])
    schema["$defs"]["core.list.arguments"]["additionalProperties"] = True
    for name, changed in (("operations.json", ops), ("set1.schema.json", schema)):
        rejected(lambda: consistency(manifest, {**files, name: encode(changed)}),
                 f"package projection mismatch: {name}")
    schema["$defs"]["core.show.success"] = {"$ref": "https://example.org/external"}
    rejected(lambda: check(schema, json.loads(files["operations.json"]), manifest["authorities"]),
             "reference outside bundle")
    print(f"Public Set 1 release gate passed for {pin}")


if __name__ == "__main__":
    main()
