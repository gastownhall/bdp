"""Check public Set 1 release inputs, then replay the standalone consumer in isolation."""
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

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
    # Public YAML is sufficient to reproduce all four JSON files. Never replace
    # the files consumed by the independent vectors with this reconstruction.
    for name, value in zip(OUTPUTS, Projection(docs).compile(), strict=True):
        require(payload[name] == encode(value), f"package projection mismatch: {name}")


def rejected(action, expected):
    try:
        action()
    except ValueError as error:
        if expected in str(error):
            return
        raise
    raise ValueError(f"negative control accepted: {expected}")


def main():
    folder = ROOT / "specs/generated/set1"
    pin = (HERE / "set1.sha256").read_text().strip()
    manifest, files = load(folder, pin)
    consistency(manifest, files)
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
