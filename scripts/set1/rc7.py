"""Build a separate RC7 engineering snapshot. No release or RC6 lock changes."""
import argparse
from pathlib import Path

import yaml

from build import IMPORTS, ROOT, Lower, Projection, digest, encode, packages, sources


def selectors(declaration):
    """Normalize local annotations. Effective inherited fields bind at installation."""
    for name, field in declaration.get("properties", {}).items():
        for role in ("title", "body"):
            flag = "extern.bdp." + role
            metadata = field.get("$metadata", {})
            if flag not in metadata:
                continue
            if metadata[flag] is not True:
                raise ValueError(f"expected true for {flag}")
            if declaration.setdefault(role + "Property", name) != name:
                raise ValueError(f"conflicting {role} selectors")
    if "titleProperty" in declaration and declaration["titleProperty"] == declaration.get("bodyProperty"):
        raise ValueError("title and body must be distinct")


def build(root):
    inputs = sources(root)
    # One conservative closure for all three packages in this offline experiment.
    snapshot = digest(encode(inputs).encode())
    authorities = {k: f"urn:bdp:rc7:{snapshot}:{k}" for k in IMPORTS}
    bound = packages(root)
    lower = Lower(bound)
    docs = {k: lower.package_doc(k, v, authorities) for k, v in bound.items()}
    for doc in docs.values():
        for bead in doc.get("beadTypes", {}).values():
            selectors(bead)
    schema, operations, graph, wire = Projection(docs).compile()
    files = {k + ".yaml": yaml.safe_dump(doc, sort_keys=False) for k, doc in docs.items()}
    files.update({"set1.schema.json": encode(schema), "operations.json": encode(operations),
                  "closure.json": encode(graph), "schema-refs.json": encode(wire)})
    files["manifest.json"] = encode({"profile": "rc7-model-experiment", "sources": inputs,
                                    "authorities": authorities,
                                    "sha256": {k: digest(v.encode()) for k, v in files.items()}})
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    out = parser.parse_args().output
    outputs = build(ROOT)
    out.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        (out / name).write_text(data, encoding="utf-8")
    print(digest(outputs["manifest.json"].encode()), "manifest.json")
