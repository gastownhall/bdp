"""Offline reader examples for the reviewed Model package."""
from copy import deepcopy
from itertools import product

from jsonschema import Draft202012Validator

from grade import need
from safe_call import permits_get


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
        need(all(map(accepts, [node, wrapper, ref])), "qualified identity")
        resolved = wrapper["arguments"][0]["id"]
        need(declarations[resolved["authority"], resolved["memberName"]] == expected, "same-name collision")
        for invalid in [None, ""]:
            identity["authority"] = invalid
            need(not any(map(accepts, [node, wrapper, ref])), "invalid authority")
        del identity["authority"]
        need(not any(map(accepts, [node, wrapper, ref])), "missing authority")
    need(accepts({"kind": "ref"}), "ordinary reference")


def check_effects(definitions):
    valid = Draft202012Validator({"$defs": definitions, "$ref": "#/$defs/model.Operation"}).is_valid
    op = {"memberName": "work", "signature": {}}
    for flags, get, same_effect, keyed in [
        ({}, False, False, False),
        ({"safe": True, "idempotent": True}, True, True, False),
        ({"idempotent": True, "idempotency": False}, False, True, False),
        ({"idempotent": False, "idempotency": True}, False, False, True),
        ({"atomic": True}, False, False, False),
    ]:
        need(valid({**op, **flags}), "valid markers")
        need(permits_get({**flags, "parameters": {}}) is get, "GET eligibility")
        # After an uncertain POST, neither atomicity nor a retry hint supplies
        # protection. Never convert a refused protected request to an unkeyed one.
        need((flags.get("idempotent") is True) is same_effect, "repeat effect")
        for original_key, unchanged, within_window in product((False, True), repeat=3):
            protected = flags.get("idempotency") is True and original_key and unchanged and within_window
            need(protected == (keyed and original_key and unchanged and within_window), "protected retry")
    for flag in (True, False):
        need(not valid({**op, "pure": flag}), "legacy pure")


def check_parent_link(rows):
    """Recover inherited policy from an installed compact Link without source YAML."""
    package, = [r["body"] for r in rows if r["type"] == "Package"]
    model = next(r["authority"] for r in rows if r["type"] == "Package")
    by_id = {r["id"]["id"]: r for r in rows}

    def lookup(identity, kind):
        need(identity["authority"] == package["packageAuthority"], "foreign binding")
        name = identity["memberName"]
        row = by_id[package["members"][name]["id"]]
        need(row["type"] == kind and row["body"]["memberName"] == name, "member name or kind")
        need(row["body"]["packageAuthority"] == identity["authority"], "wrong declaring authority")
        return row

    issue = {"authority": package["packageAuthority"], "memberName": "Issue"}
    fields = lookup(issue, "BeadType")["body"]["bodySchema"]["properties"]
    parent, = [p["type"] for p in fields if p["name"] == "parent"]
    need(parent["kind"] == "link" and parent["compact"], "compact parent")
    current = parent["relationship"]
    policy = {}
    for name in ("ParentChild", "SchedulingDependency", "Dependency"):
        row = lookup(current, "RelationshipType")
        need(current["memberName"] == name, "parent lineage")
        for key, value in row.get("metadata", {}).items():
            policy.setdefault(key, value)
        current = row["body"]["refines"]["id"]
    need(current == {"authority": model, "memberName": "Relationship"}, "relationship root")
    need(policy["extern.bdp.acyclic"] is True and policy["extern.bdp.unique"] is True, "inherited relationship constraints")
    for field in ("source", "target"):
        endpoint, = [p for p in row["body"]["bodySchema"]["properties"] if p["name"] == field]
        need(endpoint["type"] == {"kind": "ref", "to": issue}, "endpoint membership")


def check_model(definitions, members):
    check_identity(definitions)
    check_effects(definitions)
    rows = members["issue"]
    check_parent_link(rows)
    for name, key in [("SchedulingDependency", "extern.bdp.acyclic"), ("Dependency", "extern.bdp.unique")]:
        changed = deepcopy(rows)
        ancestor, = [r for r in changed if r["body"].get("memberName") == name]
        del ancestor["metadata"][key]
        try:
            check_parent_link(changed)
        except (KeyError, ValueError):
            continue
        raise ValueError("lost ancestor policy " + key)
