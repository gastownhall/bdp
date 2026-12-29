"""Compile installed point records from the public Model and Core distribution."""

from functools import lru_cache
from hashlib import sha256
import json

import yaml

from .reflected import MODEL, CORE, GENERATED, PATHS


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(text):
    return sha256(text.encode()).hexdigest()


@lru_cache
def definitions():
    return json.loads((GENERATED / "set1.schema.json").read_bytes())["$defs"]


def inline(schema):
    defs = {}

    def collect(node):
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].split("/")[-1]
                if name not in defs:
                    defs[name] = definitions()[name]
                    collect(defs[name])
            for x in node.values():
                collect(x)
        elif isinstance(node, list):
            for x in node:
                collect(x)

    collect(schema)
    return dict(
        kind="json-type",
        jsonSchema=dict(kind="inline", text=canonical(dict(schema, **{"$defs": defs}))),
    )


def pin(x):
    x["id"].pop("rev", None)
    x["id"]["rev"] = digest(canonical(x))
    return x


def record(key, kind, body, **extra):
    return pin(dict(id=dict(id=key), type=kind, authority=MODEL, body=body, **extra))


def operation(name, source, ref):
    params = definitions()[f"core.{name}.arguments"]
    success = definitions()[f"core.{name}.success"]

    def typed(decl, schema):
        k = decl.get("type")
        if k in ("sequence", "stream"):
            return dict(
                kind=k,
                element=inline(
                    {"$ref": "#/$defs/core.ChangeEvent"} if k == "stream" else schema["items"]
                ),
            )
        return inline(schema)

    inputs = []
    for key, decl in source["parameters"].items():
        meta = decl.get("$metadata", {})
        param = dict(
            name=key,
            required=not decl.get("optional", False),
            type=typed(decl, params["properties"][key]),
        )
        if "description" in meta:
            param["about"] = meta["description"]
        if "extern.cli" in meta:
            param["metadata"] = {"extern.cli": meta["extern.cli"]}
        if "default" in decl:
            param["default"] = decl["default"]
        inputs.append(param)
    body = dict(
        definition=ref,
        packageAuthority=CORE,
        memberName=name,
        safe=source.get("safe", False),
        signature=dict(parameters=inputs, success=typed(source["success"], success)),
    )
    for key in ("idempotent", "atomic"):
        if source.get(key):
            body[key] = True
    if name in ("create", "update", "delete"):
        body["atomic"] = True
    limits = {
        "list": dict(conditions=[], sort=False, selector=False, maxLimit=1000),
        "delete": dict(ifRevision=True, ifAffected=False, precondition=False),
        "update": dict(ifRevision=True, ifAbsent=False, precondition=False),
    }
    if name in limits:
        body.update(limitsFor="0.2.3", limits=limits[name])
    return record(
        "sys/packages/core/" + name,
        "Operation",
        body,
        storageClass="intrinsic",
        metadata={PATHS: [dict(words=["core", name], outside=False)]},
    )


@lru_cache
def catalog(version=None):
    from .contract import FLOOR

    if version == FLOOR:
        import gzip
        from pathlib import Path

        raw = gzip.decompress(Path(__file__).with_name("catalog811.json.gz").read_bytes())
        if (
            sha256(raw).hexdigest()
            != "04fa363456e19d6d4e59c0f2ea904a26be99c3383db374830f0ba66b7841f600"
        ):
            raise ValueError("8.1.1 catalog digest")
        return json.loads(raw)
    rows = {}
    for name, authority, parts in [
        ("model", MODEL, ["model", "values", "expressions", "distribution"]),
        ("core", CORE, ["core", "wire"]),
    ]:
        text = (GENERATED / (name + ".yaml")).read_text()
        source = yaml.safe_load(text)
        doc = "---\n" + text + "---\n"
        doc += "\n".join(
            (GENERATED.parents[1] / "src/packages" / name / (part + ".lumen.md"))
            .read_text()
            .split("\n---\n", 1)[1]
            for part in parts
        )
        key = "sys/definitions/" + digest(doc)
        rows[key] = record(key, "PackageDefinition", dict(document=doc, packageAuthority=authority))
        ref = rows[key]["id"]
        prefix = "sys/packages/" + name
        members = {}
        for member, decl in source["beadTypes"].items():
            path = prefix + "/" + member
            members[member] = dict(id=path)
            parents = []
            parent = decl.get("refines")
            while parent:
                parents.append(dict(authority=MODEL, memberName=parent.split(".")[-1]))
                parent = source["beadTypes"].get(parent, {}).get("refines")
            body = dict(
                memberName=member,
                packageAuthority=authority,
                definition=ref,
                bodySchema=inline(definitions()[name + "." + member]),
                supertypes=parents,
            )
            if parents:
                body["refines"] = dict(kind="type-ref", id=parents[0])
            if decl.get("abstract"):
                body["abstract"] = True
            rows[path] = record(path, "BeadType", body, storageClass="intrinsic")
        for member, decl in source.get("operations", {}).items():
            path = prefix + "/" + member
            members[member] = dict(id=path)
            rows[path] = operation(member, decl, ref)
        imports = {} if name == "model" else dict(model=rows["sys/packages/model"]["id"])
        rows[prefix] = record(
            prefix,
            "Package",
            dict(
                name=name,
                definition=ref,
                packageAuthority=authority,
                members=members,
                imports=imports,
                version=source["version"],
            ),
        )
    return rows
