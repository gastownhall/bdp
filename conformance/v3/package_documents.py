"""Check this offline snapshot's assembled documents, links and effective records.

These placement and serialization conventions belong to the producer fixture.
They do not prescribe a service's local IDs or require anonymous access.
"""
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import json

import yaml
from jsonschema import Draft202012Validator


def require(condition, message):
    if not condition:
        raise ValueError(message)


def registry(header):
    """Compare the public registry's compact field spellings to the full header."""
    def spelling(field):
        kind = field["type"]
        if kind == "set":
            return "set<" + spelling(field["items"]) + ">"
        if kind == "core.ref":
            target, = field["arguments"]
            return "ref<" + target["type"] + ">"
        return kind

    doc = deepcopy(header)
    for record in doc["beadTypes"].values():
        for field in record["properties"].values():
            if field["type"] in {"set", "core.ref"}:
                field["type"] = spelling(field)
                field.pop("items", None)
                field.pop("arguments", None)
    return doc


def value_key(item):
    """Value comparison after decoding, independent of the document's byte check."""
    if isinstance(item, list):
        return tuple(map(value_key, item))
    if isinstance(item, dict):
        return frozenset((key, value_key(value)) for key, value in item.items())
    if type(item) in (int, float, Decimal):
        return Decimal, Decimal(str(item))
    return type(item), item


def record_contract(declarations, name, schema, root="Bead"):
    """Follow local refinements up to the expected Model root."""
    lineage = []
    base = name
    while base != "model." + root:
        require(base in declarations and base not in lineage, name + " ancestry")
        lineage.append(base)
        base = declarations[base]["refines"]
    fields, roles = {}, {}
    for base in reversed(lineage):
        record = declarations[base]
        fields.update(record["properties"])
        roles.update({key: record[key] for key in ("title", "body", "list", "show")
                      if key in record})
    actual = {row["name"]: row for row in schema["properties"]}
    require(len(actual) == len(schema["properties"]) and fields.keys() == actual.keys(),
            name + " effective properties")
    for key in ("title", "body", "list", "show"):
        require((key in roles) == (key in schema) and
                value_key(roles.get(key)) == value_key(schema.get(key)), name + " presentation " + key)
    for key, source in fields.items():
        prop = actual[key]
        label = name + "." + key
        require(prop["required"] is (not source.get("optional", False)), label + " presence")
        require(prop.get("access") == source.get("access"), label + " access")
        require(("default" in prop) == ("default" in source), label + " default presence")
        if "default" in source:
            require(source.get("access") != "computed" and
                    value_key(prop["default"]) == value_key(source["default"]), label + " default value")
    return lineage


def relationships(schemas):
    """Resolve the entire authored family, including abstract parents."""
    result = {}
    while True:
        added = {k: item for k, item in schemas.items() if k not in result and
                 (item.get("refines") == "model.Relationship" or item.get("refines") in result)}
        if not added:
            return result
        result.update(added)


def check_ancestry(records, declarations, owner, model, root):
    for key, body in records.items():
        schema = body["bodySchema"]
        require(body.get("abstract", False) is declarations[key].get("abstract", False),
                key + " abstract flag")
        lineage = record_contract(declarations, key, schema, root)
        ancestors = [{"authority": owner, "memberName": base} for base in lineage[1:]]
        ancestors.append({"authority": model, "memberName": root})
        require(body.get("refines") == {"kind": "type-ref", "id": ancestors[0]} and body.get("supertypes") == ancestors,
                key + " declaring chain")
        if len(lineage) == 1:
            continue
        # In this snapshot all non-root refinements are local. Compare the
        # entire field, including nested reference authorities and bounds.
        parent = records[lineage[1]]["bodySchema"]
        fields = {row["name"]: row for row in schema["properties"]}
        for inherited in parent["properties"]:
            name = inherited["name"]
            if name not in declarations[key]["properties"]:
                require(value_key(fields[name]) == value_key(inherited),
                        key + "." + name + " inherited field")


def check_links(rows, name, owners, declaration, prose):
    packages = [row for row in rows if row["type"] == "Package"]
    definitions = [row for row in rows if row["type"] == "PackageDefinition"]
    require(len(packages) == len(definitions) == 1, name + " package and definition")
    definition = definitions[0]
    document = definition["body"]["document"]
    reference = {"id": "sys/definitions/" + sha256(document.encode()).hexdigest()}
    require(definition["id"] == reference, name + " document identity")
    require(document.startswith("---\n") and "\n---\n" in document, name + " front matter")
    header, body = document[4:].split("\n---\n", 1)
    require(body == prose, name + " incomplete definition")
    data = yaml.safe_load(header)
    require(yaml.safe_dump(data, sort_keys=False) == header + "\n", name + " noncanonical header")
    require(json.dumps(registry(data), sort_keys=True) == json.dumps(declaration, sort_keys=True),
            name + " declaration mismatch")
    package = packages[0]["body"]
    require(package["name"] == name and package["version"] == data["version"],
            name + " binding mismatch")
    require(package["imports"] == {key: {"id": "sys/packages/" + key} for key in data["imports"]},
            name + " imports")
    expected = {key: kind for kind, group in (("BeadType", "beadTypes"), ("Operation", "operations"))
                for key in data[group]}
    family = relationships(data["beadSchemas"])
    require(not expected.keys() & family.keys(), name + " collision")
    expected.update(dict.fromkeys(family, "RelationshipType"))
    require(expected.keys() == package["members"].keys(), name + " member inventory")
    records, links = {}, {}
    for row in rows:
        require(row["id"].keys() == {"id"}, name + " unversioned local ID")
        value = row["body"]
        require(row["authority"] == owners["model"] and value["packageAuthority"] == owners[name],
                name + " authority")
        if row is definition:
            continue
        require(value.get("definition") == reference, name + " definition reference")
        if row["type"] == "Package":
            continue
        key = value["memberName"]
        require(expected.pop(key, None) == row["type"] and package["members"][key] == row["id"],
                name + " installed path")
        if row["type"] == "BeadType":
            records[key] = value
        elif row["type"] == "RelationshipType":
            links[key] = value
    require(not expected, name + " missing member")
    check_ancestry(records, data["beadTypes"], owners[name], owners["model"], "Bead")
    check_ancestry(links, family, owners[name], owners["model"], "Relationship")


def authored_prose(root, name):
    path = root / "specs/src/packages" / name / "rc7" / (name + ".lumen.md")
    _, metadata, text = path.read_text(encoding="utf-8").split("---\n", 2)
    header = yaml.safe_load(metadata)
    parts = header.get("files", [])
    require(parts == ([] if name == "annotation" else ["operations.lumen.md"]),
            name + " unexpected source list")
    sources = [text] + [path.with_name(part).read_text(encoding="utf-8") for part in parts]
    return "\n".join(sources).replace("```lumen!\n", "```lumen\n")


def check_positions(docs, name, rows, families):
    """Compare the signature and graph identities in this build with their declarations."""
    doc = docs[name]
    family = relationships(doc["beadSchemas"])
    require(set(family) == set(families), name + " family catalog")

    def identity(path, arity=0):
        package, _, member = path.rpartition(".")
        owner = package or name
        if package:
            require(doc["imports"][package]["authority"] == docs[owner]["authority"], path)
        target = docs[owner]
        declaration = target["beadTypes"].get(member, target["beadSchemas"].get(member))
        require(declaration is not None and len(declaration.get("typeParameters", {})) == arity, path + " arity")
        return {"memberName": member, "authority": target["authority"]}

    def signature(source, node):
        kind = source["type"]
        if kind == "array":
            require(node["kind"] == "array", "array position")
            signature(source["items"], node["element"])
        elif kind == "core.rep":
            require(node["kind"] == "rep", "representation position")
            argument, = source["arguments"]
            signature(argument, node["body"])
        elif kind in ("core.ref", "model.ResourceRef"):
            require(node == {"kind": "ref"}, "ordinary reference")
        elif kind == "any":
            require(node == {"kind": "any"}, "any position")
        elif kind in ("string", "bool", "number"):
            require(node == {"kind": "scalar", "of": kind}, kind + " position")
        else:
            # A named application carries both the constructor identity
            # and the ordered type arguments from the authored declaration.
            arguments = source.get("arguments", [])
            actual = node.get("arguments", [])
            require(node["kind"] == "type-ref" and node["id"] == identity(kind, len(arguments))
                    and isinstance(actual, list) and len(actual) == len(arguments),
                    "signature identity " + kind)
            for expected, observed in zip(arguments, actual):
                signature(expected, observed)

    for row in rows:
        body = row["body"]
        if row["type"] == "Operation":
            operation = doc["operations"][body["memberName"]]
            sig = body["signature"]
            parameters = operation.get("parameters", {})
            require([p["name"] for p in sig["parameters"]] == list(parameters), "parameters")
            for param in sig["parameters"]:
                signature(parameters[param["name"]], param["type"])
            for role in ("success", "failure"):
                require((role in sig) == (role in operation), role + " presence")
                if role in sig:
                    signature(operation[role], sig[role])
        elif row["type"] == "RelationshipType":
            key = body["memberName"]
            catalog = families[key]
            require(catalog["refines"] == body["refines"]["id"] and
                    value_key(catalog["properties"]) == value_key(body["bodySchema"]["properties"]),
                    key + " catalog projection")
            while family[key]["refines"] in family:
                key = family[key]["refines"]
            fields = {p["name"]: p for p in catalog["properties"]}
            for role in ("source", "target"):
                target, = family[key]["properties"][role]["arguments"]
                require(fields[role]["type"] == {"kind": "ref", "to": identity(target["type"])},
                        key + " " + role + " endpoint")


def check_documents(root, members, owners, payload, definitions):
    validator = Draft202012Validator({"$defs": definitions})
    docs = {key: yaml.safe_load(payload[key + ".yaml"]) for key in owners}
    families = json.loads(payload["relationships.json"])
    addresses = set()
    for name, rows in members.items():
        prose = authored_prose(root, name)
        doc = docs[name]
        for row in rows:
            address = row["id"]["id"]
            require(address not in addresses, "duplicate address")
            addresses.add(address)
            ref = "#/$defs/model." + row["type"]
            validator.evolve(schema={"$ref": ref}).validate(row["body"])
        check_links(rows, name, owners, doc, prose)
        check_positions(docs, name, rows, families[name])


def negative_controls(members, owners, payload, root):
    """Exercise the semantic checks even on internally rehashed wrong inputs."""
    for name, rows in members.items():
        doc = yaml.safe_load(payload[name + ".yaml"])
        prose = authored_prose(root, name)

        def reject(changed, diagnostic):
            try:
                check_links(changed, name, owners, doc, prose)
            except ValueError as exc:
                require(diagnostic in str(exc), str(exc))
                return
            raise ValueError(name + " accepted " + diagnostic)

        bad = deepcopy(rows)
        definition, = [r for r in bad if r["type"] == "PackageDefinition"]
        bad.remove(definition)
        reject(bad, "package and definition")
        for kind in ("Package", "Operation", "BeadType", "RelationshipType"):
            bad = deepcopy(rows)
            item = next(r for r in bad if r["type"] == kind)["body"]
            for field, invalid in (("rev", "wrong"), ("scope", None), ("scope", "https://example.org/")):
                item["definition"][field] = invalid
                reject(bad, "definition reference")
                del item["definition"][field]
            del item["definition"]
            reject(bad, "definition reference")
        bad = deepcopy(rows)
        relation = next(r for r in bad if r["type"] == "RelationshipType")
        relation["body"]["abstract"] = not relation["body"].get("abstract", False)
        reject(bad, "abstract flag")
        bad = deepcopy(rows)
        relation = next(r for r in bad if r["type"] == "RelationshipType")
        relation["body"]["refines"]["id"]["memberName"] = "Bead"
        reject(bad, "declaring chain")
        bad = deepcopy(rows)
        entry = next(r for r in bad if r["type"] == "Operation")
        entry["id"]["scope"] = None
        reject(bad, "unversioned local ID")
        del entry["id"]["scope"]
        binding = next(r for r in bad if r["type"] == "Package")["body"]
        model = binding["imports"]["model"]
        binding["imports"]["model"] = binding["imports"]["core"]
        reject(bad, "imports")
        binding["imports"]["model"] = model
        entry["body"]["memberName"] = "unknown"
        reject(bad, "installed path")
        bad = deepcopy(rows)
        definition = next(r for r in bad if r["type"] == "PackageDefinition")
        definition["body"]["packageAuthority"] = owners["core"]
        reject(bad, "authority")
        definition["body"]["packageAuthority"] = owners[name]
        definition["body"]["document"] += "Changed description"
        reject(bad, "document identity")
        ref = {"id": "sys/definitions/" + sha256(definition["body"]["document"].encode()).hexdigest()}
        definition["id"] = ref
        for row in bad:
            if row is not definition:
                row["body"]["definition"] = ref
        reject(bad, "incomplete definition")

    # Exact inherited structure is independent of the concrete leaf's required fields.
    # Both substitutions below name real declarations and remain well-shaped.
    # A membership-only check cannot distinguish them from the authored types.
    docs = {key: yaml.safe_load(payload[key + ".yaml"]) for key in owners}
    # Constructor and argument have different owners. Matching just the
    # arity or the outer member would accept a pinned or unrelated key.
    for field in ("constructor", "argument", "owner", "missing", "extra"):
        changed = deepcopy(members["memory"])
        op = next(r["body"] for r in changed if r["body"].get("memberName") == "forget")
        key = next(p["type"] for p in op["signature"]["parameters"] if p["name"] == "key")
        if field == "constructor":
            key["id"]["memberName"] = "pinned"
        elif field == "argument":
            key["arguments"][0]["id"]["memberName"] = "Policy"
        elif field == "owner":
            key["arguments"][0]["id"]["authority"] = owners["core"]
        elif field == "missing":
            del key["arguments"]
        else:
            key["arguments"] *= 2
        try:
            check_positions(docs, "memory", changed, json.loads(payload["relationships.json"])["memory"])
        except ValueError as exc:
            require("signature identity" in str(exc), str(exc))
            continue
        raise ValueError("accepted wrong forget key " + field)

    catalog = json.loads(payload["relationships.json"])["issue"]
    for label in ("signature identity", "endpoint"):
        changed = deepcopy(members["issue"])
        families = deepcopy(catalog)
        if label == "signature identity":
            op = next(r["body"] for r in changed if r["body"].get("memberName") == "addDependency")
            op["signature"]["success"]["body"]["id"]["memberName"] = "Bug"
        else:
            link = next(r["body"] for r in changed if r["body"].get("memberName") == "Dependency")
            for record in (link["bodySchema"], families["Dependency"]):
                target = next(field for field in record["properties"] if field["name"] == "target")
                target["type"]["to"]["memberName"] = "Bug"
        try:
            check_positions(docs, "issue", changed, families)
        except ValueError as exc:
            require(label in str(exc), str(exc))
            continue
        raise ValueError("accepted wrong " + label)

    for label in ("refines", "supertypes", "type", "constraint"):
        bad = deepcopy(members["issue"])
        bug = next(r["body"] for r in bad if r["body"].get("memberName") == "Bug")
        fields = {p["name"]: p for p in bug["bodySchema"]["properties"]}
        if label == "refines":
            bug["refines"]["id"]["memberName"] = "Gate"
        elif label == "supertypes":
            bug["supertypes"][0]["authority"] = owners["memory"]
        elif label == "type":
            fields["priority"]["type"] = {"kind": "scalar", "of": "string"}
        else:
            fields["title"]["type"]["constraints"]["minLength"] = 0
        try:
            check_links(bad, "issue", owners, yaml.safe_load(payload["issue.yaml"]),
                        authored_prose(root, "issue"))
        except ValueError as exc:
            require("Bug" in str(exc), str(exc))
            continue
        raise ValueError("accepted altered Bug " + label)

    declarations = {"Sample": {"refines": "model.Bead", "properties": {
        "amount": {"default": 0}, "color": {"optional": True, "default": None}}}}
    amount = {"name": "amount", "required": True, "default": 0}
    color = {"name": "color", "required": False, "default": None}
    record_contract(declarations, "Sample", {"properties": [amount, color]})
    record_contract(declarations, "Sample", {"properties": [dict(amount, default=0.0), color]})
    for changed in ([amount], [amount, dict(color, required=True)],
                    [dict(amount, default=False), color], [amount, {"name": "color", "required": False}]):
        try:
            record_contract(declarations, "Sample", {"properties": changed})
        except ValueError:
            continue
        raise ValueError("accepted a changed presence or default")
