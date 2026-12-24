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


def record_contract(declarations, name, schema):
    """The reviewed domains refine local records rooted at model.Bead."""
    lineage = []
    base = name
    while base != "model.Bead":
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


def check_ancestry(records, declarations, owner, model):
    for key, body in records.items():
        schema = body["bodySchema"]
        lineage = record_contract(declarations, key, schema)
        ancestors = [{"authority": owner, "type": base} for base in lineage[1:]]
        ancestors.append({"authority": model, "type": "Bead"})
        require(body.get("refines") == ancestors[0] and body.get("supertypes") == ancestors,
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
    require(expected.keys() == package["members"].keys(), name + " member inventory")
    records = {}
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
    require(not expected, name + " missing member")
    check_ancestry(records, data["beadTypes"], owners[name], owners["model"])


def authored_prose(root, name):
    path = root / "specs/src/packages" / name / "rc7" / (name + ".lumen.md")
    _, metadata, text = path.read_text(encoding="utf-8").split("---\n", 2)
    header = yaml.safe_load(metadata)
    parts = header.get("files", [])
    require(parts == ([] if name == "annotation" else ["operations.lumen.md"]),
            name + " unexpected source list")
    sources = [text] + [path.with_name(part).read_text(encoding="utf-8") for part in parts]
    return "\n".join(sources).replace("```lumen!\n", "```lumen\n")


def check_documents(root, members, owners, payload, definitions):
    validator = Draft202012Validator({"$defs": definitions})
    addresses = set()
    for name, rows in members.items():
        prose = authored_prose(root, name)
        doc = yaml.safe_load(payload[name + ".yaml"])
        for row in rows:
            address = row["id"]["id"]
            require(address not in addresses, "duplicate address")
            addresses.add(address)
            ref = "#/$defs/model." + row["type"]
            validator.evolve(schema={"$ref": ref}).validate(row["body"])
        check_links(rows, name, owners, doc, prose)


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
        for kind in ("Package", "Operation", "BeadType"):
            bad = deepcopy(rows)
            item = next(r for r in bad if r["type"] == kind)["body"]
            for field, invalid in (("rev", "wrong"), ("scope", None), ("scope", "https://example.org/")):
                item["definition"][field] = invalid
                reject(bad, "definition reference")
                del item["definition"][field]
            del item["definition"]
            reject(bad, "definition reference")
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
    for label in ("refines", "supertypes", "type", "constraint"):
        bad = deepcopy(members["issue"])
        bug = next(r["body"] for r in bad if r["body"].get("memberName") == "Bug")
        fields = {p["name"]: p for p in bug["bodySchema"]["properties"]}
        if label == "refines":
            bug["refines"]["type"] = "Gate"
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
