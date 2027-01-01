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


def native(d, authority):
    if "const" in d:
        return dict(kind="literal", value=d["const"])
    if "anyOf" in d:
        return dict(kind="union", options=[native(v, authority) for v in d["anyOf"]])
    if "properties" in d:
        row = dict(kind="record", properties=[])
        for key, decl in d["properties"].items():
            item = dict(name=key, type=native(decl, authority), required=not decl.get("optional", False))
            for attr in ("access", "default"):
                if attr in decl:
                    item[attr] = decl[attr]
            row["properties"].append(item)
        if "additionalProperties" in d:
            row["additionalProperties"] = native(d["additionalProperties"], authority)
        return row
    k = d["type"]
    if k == "null":
        return dict(kind="literal", value=None)
    if k in ("array", "sequence", "stream"):
        return dict(kind=k, element=native(d["items"], authority))
    if k == "any":
        return dict(kind="any")
    if k in ("string", "bool", "bytes", "number", "integer"):
        return dict(kind="scalar", of=k)
    if k == "rep":
        return dict(kind="rep", body=native(d["arguments"][0], authority))
    if k == "ref":
        return dict(kind="ref")
    args = [native(x, authority) for x in d.get("arguments", [])]
    if k.startswith("model."):
        authority, k = MODEL, k.split(".", 1)[1]
    return dict(kind="type-ref", id=dict(authority=authority, memberName=k), **({"arguments": args} if args else {}))


def pin(x):
    x["id"].pop("rev", None)
    x["id"]["rev"] = digest(canonical(x))
    return x


def record(key, kind, body, **extra):
    return pin(dict(id=dict(id=key), type=kind, authority=MODEL, body=body, **extra))


def operation(name, source, ref):
    inputs = []
    for key, decl in source["parameters"].items():
        meta = decl.get("$metadata", {})
        param = dict(
            name=key,
            required=not decl.get("optional", False),
            type=native(decl, CORE),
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
        about=source["about"],
        packageAuthority=CORE,
        memberName=name,
        safe=source.get("safe", False),
        signature=dict(parameters=inputs, success=native(source["success"], CORE)),
    )
    for key in ("idempotent", "atomic"):
        if source.get(key):
            body[key] = True
    if name in ("create", "update", "delete"):
        body["atomic"] = True
    limits = {
        "list": dict(conditions=[], sort=False, selector=False),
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
        metadata={"extern.cli": source["$metadata"]["extern.cli"], PATHS: [dict(words=["core", name], outside=False)]},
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
            effective = {}
            for ancestor in reversed(parents):
                if ancestor["memberName"] in source["beadTypes"]:
                    effective.update(source["beadTypes"][ancestor["memberName"]]["properties"])
            effective.update(decl["properties"])
            body = dict(
                memberName=member,
                packageAuthority=authority,
                definition=ref,
                bodySchema=native(dict(decl, properties=effective), authority),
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
