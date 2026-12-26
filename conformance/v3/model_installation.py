"""Offline Model controls. Only Model definitions and synthetic reads are used."""
from copy import deepcopy
from itertools import product

import yaml
from jsonschema import Draft202012Validator

from package_documents import require, value_key


def check_identity(definitions):
    schema = Draft202012Validator({"$defs": definitions})
    accepts = schema.evolve(schema=definitions["model.BeadSchema"]).is_valid
    # The declaration context resolves the import, even under a generic.
    here, imported = "urn:test:here", "urn:test:other"
    declarations = {(here, "Task"): "string", (imported, "Task"): "number"}
    for authority, expected in [(here, "string"), (imported, "number")]:
        identity = {"authority": authority, "memberName": "Task"}
        node = {"kind": "type-ref", "id": identity}
        wrapper = {"kind": "type-ref", "id": {"authority": here, "memberName": "Box"},
                   "arguments": [node]}
        ref = {"kind": "ref", "to": identity}
        require(all(map(accepts, [node, wrapper, ref])), "qualified identity")
        resolved = wrapper["arguments"][0]["id"]
        require(declarations[resolved["authority"], resolved["memberName"]] == expected, "same-name collision")
        for invalid in [None, ""]:
            identity["authority"] = invalid
            require(not any(map(accepts, [node, wrapper, ref])), "invalid authority")
        del identity["authority"]
        require(not any(map(accepts, [node, wrapper, ref])), "missing authority")
    require(accepts({"kind": "ref"}), "ordinary reference")


def check_effects(definitions, permits_get):
    valid = Draft202012Validator({"$defs": definitions, "$ref": "#/$defs/model.Operation"}).is_valid
    op = {"memberName": "work", "signature": {}}
    for flags, get, same_effect, keyed in [
        ({}, False, False, False),
        ({"safe": True, "idempotent": True}, True, True, False),
        ({"idempotent": True, "idempotency": False}, False, True, False),
        ({"idempotent": False, "idempotency": True}, False, False, True),
        ({"atomic": True}, False, False, False),
    ]:
        require(valid({**op, **flags}), "valid markers")
        require(permits_get({**flags, "parameters": {}}) is get, "GET eligibility")
        # After an uncertain POST, neither atomicity nor a retry hint supplies
        # protection. Never convert a refused protected request to an unkeyed one.
        require((flags.get("idempotent") is True) is same_effect, "repeat effect")
        for original_key, unchanged, within_window in product((False, True), repeat=3):
            protected = flags.get("idempotency") is True and original_key and unchanged and within_window
            require(protected == (keyed and original_key and unchanged and within_window), "protected retry")
    for flag in (True, False):
        require(not valid({**op, "pure": flag}), "legacy pure")


def verify_installation(expected, inventory, get, trusted, closure, package_visible):
    """Compare a complete authorized capture to the verified local installation.

    expected is the trusted set of whole rows, including placement and revisions.
    inventory contains only the declared installation's advertised members.
    get takes a local ResourceRef and returns the whole observed representation.
    """
    definition, = [r for r in expected if r["type"] == "PackageDefinition"]
    if package_visible:
        package, = [r for r in expected if r["type"] == "Package"]
        require(value_key(get(package["id"])) == value_key(package), "installed Package")
        require(package["body"]["definition"] == definition["id"], "Package definition")
    # The publication and installed authorities may differ. Trust the exact
    # selection independently, even if a caller cannot enumerate the Package.
    publication = definition["body"]["packageAuthority"]
    descriptors = {r["body"]["memberName"]: r for r in expected if "memberName" in r["body"]}
    installed, = {r["body"]["packageAuthority"] for r in descriptors.values()}
    require(trusted.get(installed) == (publication, closure), "resolution evidence")
    addresses = {k: {"id": r["id"]["id"]} for k, r in descriptors.items()}
    if package_visible:
        require(package["body"]["packageAuthority"] == installed, "binding authority")
        require(package["body"]["members"] == addresses, "installed names")
    seen = set()
    for row in inventory:
        body = row["body"]
        name = body["memberName"]
        require(name in descriptors and name not in seen, "unexpected member")
        seen.add(name)
        address = addresses[name]
        require(address == {"id": row["id"]["id"]}, "local binding")
        require(body["packageAuthority"] == installed, "member authority")
        ref = body.get("definition")
        require(ref == definition["id"], "member definition")
        require(value_key(get(address)) == value_key(row), "inventory vs point")
        require(value_key(row) == value_key(descriptors[name]), "unexpected descriptor")
        require(value_key(get(ref)) == value_key(definition), "observed definition")
    require(seen == descriptors.keys(), "incomplete inventory")


def rejected(action, reason):
    try:
        action()
    except ValueError as exc:
        require(str(exc) == reason, str(exc))
        return
    raise ValueError("accepted " + reason)


def check_parameters(source, reflected):
    require(list(source) == [p["name"] for p in reflected], "parameter order")
    for param in reflected:
        field = source[param["name"]]
        require(param.get("required", True) is (not field.get("optional", False)), "requiredness")
        require(("default" in field) == ("default" in param)
                and value_key(field.get("default")) == value_key(param.get("default")), "default")


def exercise_installation(schema, model, installed, ref):
    # One exact, preselected import with no further dependencies.
    publication = "urn:example:notes:1"
    evidence = {installed: (publication, (("model", "0.2.3", model),))}
    document = f"""---
package: notes
version: 1.0.0
authority: {publication}
imports:
  model: {{version: 0.2.3, authority: "{model}"}}
operations:
  write:
    parameters:
      value: {{type: any, default: null}}
      audit: {{type: bool, optional: true, default: false}}
      label: {{type: string, optional: true}}
  clear: {{}}
---
# Notes
"""
    header = yaml.safe_load(document.split("---\n")[1])
    require(header["authority"] == publication, "publication identity")
    closure = tuple((alias, dep["version"], dep["authority"]) for alias, dep in header["imports"].items())
    source = header["operations"]["write"]["parameters"]
    params = [{"name": "value", "type": {"kind": "any"}, "required": True, "default": None},
              {"name": "audit", "type": {"kind": "scalar", "of": "bool"}, "required": False, "default": False},
              {"name": "label", "type": {"kind": "scalar", "of": "string"}, "required": False}]
    check_parameters(source, params)
    for index, key, value in [(0, "required", False), (1, "default", 0), (2, "default", None)]:
        bad = deepcopy(params)
        bad[index][key] = value
        rejected(lambda: check_parameters(source, bad), "requiredness" if key == "required" else "default")
    bad = deepcopy(params)
    del bad[0]["default"]
    rejected(lambda: check_parameters(source, bad), "default")
    rejected(lambda: check_parameters(source, params[::-1]), "parameter order")

    def row(address, kind, **body):
        schema.evolve(schema={"$ref": "#/$defs/model." + kind}).validate(body)
        return {"id": address, "type": kind, "authority": model, "body": body}

    links = {"packageAuthority": installed, "definition": ref}
    addresses = {"write": {"id": "actions/42"}, "clear": {"id": "tools/9"}}
    package = row({"id": "local/17"}, "Package", name="notes", version="1.0.0",
                  imports={"model": {"id": "deps/6"}}, members=addresses, **links)
    definition = row(ref, "PackageDefinition", packageAuthority=publication, document=document)
    first = row(addresses["write"], "Operation", memberName="write",
                signature={"parameters": params}, **links)
    second = row(addresses["clear"], "Operation", memberName="clear", signature={}, **links)
    members = [first, second]
    points = {r["id"]["id"]: deepcopy(r) for r in [package, definition, *members]}
    reads = []

    def get(address):
        reads.append(address)
        return points[address["id"]]

    def check(inventory, trusted=evidence, visible=True):
        reads.clear()
        # The restricted reader knows only write's binding, with no Package map.
        expected = [package, definition, *members] if visible else [definition, first]
        verify_installation(expected, inventory, get, trusted, closure, visible)

    check(deepcopy(members))
    require(reads == [package["id"], first["id"], ref, second["id"], ref], "read addresses or revision")
    check([deepcopy(first)], visible=False)
    require(reads == [first["id"], ref], "hidden binding or missed revision")
    rejected(lambda: check(members, visible=False), "unexpected member")
    for wrong in ({}, {installed: ("urn:other", closure)}, {installed: (publication, ())}):
        rejected(lambda: check(members, wrong, False), "resolution evidence")
        require(not reads, "read without evidence")

    transient = row({"id": "temporary/1"}, "Operation", memberName="temporary", signature={})
    rejected(lambda: check(members + [transient]), "unexpected member")
    rejected(lambda: check(members[1:]), "incomplete inventory")
    bad = deepcopy(members)
    bad[0]["body"]["signature"]["parameters"].reverse()
    points["actions/42"] = deepcopy(bad[0])
    rejected(lambda: check(bad), "unexpected descriptor")
    points["actions/42"] = deepcopy(first)
    rejected(lambda: check(members + [first]), "unexpected member")
    other_mode = {"id": "docs/7"} if "rev" in ref else {"id": "docs/7", "rev": "r2"}
    for wrong in (None, other_mode, {**ref, "scope": "https://other.example/"},
                  {"id": "docs/7", "rev": "r1"}):
        bad = deepcopy(members)
        if wrong is None:
            del bad[0]["body"]["definition"]
        else:
            bad[0]["body"]["definition"] = wrong
        rejected(lambda: check(bad), "member definition")
        require(reads == [package["id"]], "followed invalid link")
    bad = deepcopy(members)
    bad[0]["id"] = {"id": "guessed/path"}
    rejected(lambda: check(bad), "local binding")
    bad = deepcopy(members)
    bad[0]["body"]["packageAuthority"] = "urn:other"
    rejected(lambda: check(bad), "member authority")
    del points["actions/42"]["body"]["definition"]
    rejected(lambda: check(members), "inventory vs point")
    points["actions/42"] = deepcopy(first)
    # Hiding clear's binding does not permit withholding its declaration.
    points["docs/7"]["body"]["document"] = document.replace("  clear: {}\n", "")
    rejected(lambda: check([first], visible=False), "observed definition")
    points["docs/7"] = deepcopy(definition)
    points["docs/7"]["id"]["rev"] = "old"
    rejected(lambda: check(members), "observed definition")
    points["docs/7"] = deepcopy(definition)
    points["local/17"]["body"]["members"].clear()
    rejected(lambda: check(members), "installed Package")


def check_inherited_link(schema, model):
    """Resolve a compact Link through the binding, including both declaring ancestors."""
    owner = "urn:example:tree"
    addresses = {"Parent": "edges/3", "Directed": "edges/8", "Pair": "edges/1"}
    node = {"authority": owner, "memberName": "Node"}
    endpoints = [{"name": role, "type": {"kind": "ref", "to": node}, "required": True}
                 for role in ("source", "target")]
    endpoints[0]["access"] = "computed"
    rows = {}
    ancestors = [{"authority": model, "memberName": "Relationship"}]
    for name, metadata in [("Pair", {"extern.bdp.unique": True}),
                           ("Directed", {"extern.bdp.acyclic": True}), ("Parent", {})]:
        body = {"packageAuthority": owner, "memberName": name, "definition": {"id": "defs/tree"},
                "bodySchema": {"kind": "record", "properties": deepcopy(endpoints), "open": False},
                "refines": {"kind": "type-ref", "id": ancestors[0]}, "supertypes": ancestors}
        schema.evolve(schema={"$ref": "#/$defs/model.RelationshipType"}).validate(body)
        rows[addresses[name]] = {"body": body, "metadata": metadata}
        ancestors = [{"authority": owner, "memberName": name}, *ancestors]
    link = {"kind": "link", "compact": True, "relationship": ancestors[0]}
    schema.evolve(schema={"$ref": "#/$defs/model.BeadSchema"}).validate(link)

    def resolve(inventory):
        current = link["relationship"]
        policy = {}
        for name in ("Parent", "Directed", "Pair"):
            require(current == {"authority": owner, "memberName": name}, "lineage")
            row = inventory[addresses[current["memberName"]]]
            body = row["body"]
            require(body["memberName"] == name and body["packageAuthority"] == owner, "binding")
            for role in ("source", "target"):
                endpoint, = [p for p in body["bodySchema"]["properties"] if p["name"] == role]
                require(endpoint["type"] == {"kind": "ref", "to": node}, "endpoint membership")
            for key, value in row["metadata"].items():
                policy.setdefault(key, value)
            current = body["refines"]["id"]
        require(current == {"authority": model, "memberName": "Relationship"}, "relationship root")
        require(all(policy.get(k) is True for k in ("extern.bdp.unique", "extern.bdp.acyclic")),
                "inherited constraints")

    resolve(rows)
    for index in (0, 1):
        changed = deepcopy(rows)
        endpoint = changed[addresses["Pair"]]["body"]["bodySchema"]["properties"][index]
        endpoint["type"]["to"] = {"authority": "urn:other", "memberName": "Node"}
        rejected(lambda: resolve(changed), "endpoint membership")
    for name in ("Directed", "Pair"):
        changed = deepcopy(rows)
        changed[addresses[name]]["metadata"].clear()
        rejected(lambda: resolve(changed), "inherited constraints")
    changed = deepcopy(rows)
    changed[addresses["Directed"]]["body"]["refines"]["id"]["authority"] = "urn:other"
    rejected(lambda: resolve(changed), "lineage")


def check_kernel(definitions, model, permits_get):
    check_identity(definitions)
    check_effects(definitions, permits_get)
    schema = Draft202012Validator({"$defs": definitions})
    check_inherited_link(schema, model)
    for authority in ("urn:example:notes:1", "urn:installed:notes:1"):
        for ref in ({"id": "docs/7"}, {"id": "docs/7", "rev": "r2"}):
            exercise_installation(schema, model, authority, ref)
