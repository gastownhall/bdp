"""Build a separate RC7 engineering snapshot. No release or RC6 lock changes."""
import argparse
from pathlib import Path

import yaml

from build import IMPORTS, ROOT, Lower, Projection, digest, encode, packages, sources


ROLES = ("title", "body", "show", "list")


def selectors(docs):
    """Keep authored selectors local and validate them against inherited fields."""
    records = {package + "." + name: node for package, doc in docs.items()
               for group in ("beadTypes", "beadSchemas")
               for name, node in doc.get(group, {}).items()}

    def qualified(package, name):
        return name if "." in name else package + "." + name

    def text(package, field, seen):
        if "anyOf" in field:
            variants = [v for v in field["anyOf"] if v.get("type") != "null"]
            return bool(variants) and all(text(package, v, seen) for v in variants)
        name = field.get("type", "")
        if name == "string" or isinstance(field.get("const"), str):
            return True
        key = qualified(package, name)
        return (key in records and key not in seen and
                text(key.split(".")[0], records[key], seen | {key}))

    for key, record in records.items():
        md = record.get("$metadata", {})
        for role in ROLES:
            flag = "extern.bdp." + role
            if flag in md:
                if "properties" not in record or role in record:
                    raise ValueError(f"invalid selector on {key}")
                record[role] = md.pop(flag)
        if not md:
            record.pop("$metadata", None)
        for field in record.get("properties", {}).values():
            if any("extern.bdp." + role in field.get("$metadata", {}) for role in ROLES):
                raise ValueError("presentation selectors belong on the record")

    for key in records:
        cursor, fields, roles, seen = key, {}, {}, set()
        while cursor in records:
            if cursor in seen:
                raise ValueError("cyclic refinement")
            seen.add(cursor)
            package = cursor.split(".")[0]
            node = records[cursor]
            for name, field in node.get("properties", {}).items():
                fields.setdefault(name, (package, field))
            for role in ROLES:
                if role in node:
                    roles.setdefault(role, node[role])
            if "refines" not in node:
                break
            cursor = qualified(package, node["refines"])
        for role, value in roles.items():
            names = [value] if role in ("title", "body") else value
            if (not isinstance(names, list)
                    or any(not isinstance(n, str) or n not in fields for n in names)
                    or len(set(names)) != len(names)):
                raise ValueError(f"invalid {role} selector on {key}")
            if role in ("title", "body"):
                package, field = fields[value]
                if field.get("access") == "computed" or not text(package, field, set()):
                    raise ValueError(f"{role} requires stored text on {key}")
        if "title" in roles and roles["title"] == roles.get("body"):
            raise ValueError("title and body must be distinct")


def build(root, *, memory=False):
    inputs = sources(root)
    # One conservative closure for all three packages in this offline experiment.
    snapshot = digest(encode(inputs).encode())
    authorities = {k: f"urn:bdp:rc7:{snapshot}:{k}" for k in IMPORTS}
    bound = packages(root)
    lower = Lower(bound)
    docs = {k: lower.package_doc(k, v, authorities) for k, v in bound.items()}
    projection = Projection
    if memory:
        from memory import MemoryProjection, add_memory
        docs["memory"] = add_memory(root, inputs, authorities, bound)
        projection = MemoryProjection
    selectors(docs)
    schema, operations, graph, wire = projection(docs).compile()
    if memory:
        from memory import installed, registry_document
        members = installed(docs, schema["$defs"], operations)
        registry_document(docs["memory"])
        # Go accepts only assertion keywords and standard annotations. The
        # sequence item and transfer offers remain in operations.json.
        for definition in schema["$defs"].values():
            if isinstance(definition, bool):
                continue
            definition.pop("x-bdp-sequence", None)
            for slot in definition.get("properties", {}).values():
                if isinstance(slot, dict):
                    slot.pop("x-bdp-sequence", None)
    files = {k + ".yaml": yaml.safe_dump(doc, sort_keys=False) for k, doc in docs.items()}
    if memory:
        files["memory.members.json"] = encode(members)
    files.update({"set1.schema.json": encode(schema), "operations.json": encode(operations),
                  "closure.json": encode(graph), "schema-refs.json": encode(wire)})
    files["manifest.json"] = encode({"profile": "rc7-model-experiment", "sources": inputs,
                                    "authorities": authorities,
                                    "sha256": {k: digest(v.encode()) for k, v in files.items()}})
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--memory", action="store_true", help="include the RC7 Memory package")
    args = parser.parse_args()
    out = args.output
    outputs = build(ROOT, memory=args.memory)
    out.mkdir(parents=True, exist_ok=False)
    for name, data in outputs.items():
        (out / name).write_text(data, encoding="utf-8")
    print(digest(outputs["manifest.json"].encode()), "manifest.json")
