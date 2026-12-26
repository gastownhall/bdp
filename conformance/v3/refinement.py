"""Offline Model refinement examples. Run python3 conformance/v3/refinement.py.

Pair with scripts/set1/test_rc7.py::ProviderExamples.test_typed_rest_refinement
and scripts/nonsettable-required.node-test.mjs for typed remainder refusals.
"""
from copy import deepcopy
import sys

from jsonschema import Draft202012Validator

from combined_gate import HERE, INDEX, ROOT, need, reviewed_index
from stored_records import fields, payload, same, stored

sys.path.insert(0, str(ROOT / "scripts/set1"))
from projection import Projection


def nearest(chain, known):
    return next((identity for identity in chain if identity in known), None)


def nominal():
    # Project identical fields along two different declared parent chains.
    label = {"label": {"type": "string"}}
    aisle = {"aisle": {"type": "string"}}
    opened = {"additionalProperties": {"type": "any"}}
    declarations = {
        "Bead": {"properties": {}},
        "Station": {"refines": "Bead", "properties": label},
        "Depot": {"refines": "Station", "properties": aisle, **opened},
        "Bin": {"refines": "Depot", "properties": {"slot": {"type": "string"}}},
        "StationCopy": {"refines": "Bead", "properties": label | aisle, **opened},
    }
    plain = {"properties": label | aisle, **opened}
    defs = Projection({"model": {"beadTypes": declarations,
                                  "beadSchemas": {"Unrelated": plain}}}).compile()[0]["$defs"]

    def accepts(name, body):
        return Draft202012Validator(defs["model." + name]).is_valid(body)

    def ancestors(name):
        while "refines" in declarations.get(name, {}):
            name = declarations[name]["refines"]
            yield name

    station = {"label": "A"}
    depot = station | {"aisle": "B"}
    full = depot | {"slot": "C"}
    need(accepts("Bin", full) and not accepts("Bin", depot), "grandchild requirements")
    need(not accepts("Bin", full | {"unexpected": False}), "grandchild closure")
    for name in ("Depot", "StationCopy", "Unrelated"):
        same(defs["model.Depot"], defs["model." + name], "structural control")
        need(accepts(name, full), name + " extra")
    known = {"Bead", "Station"}
    need(nearest(ancestors("Unrelated"), known) is None, "plain record has no ancestry")
    need(nearest(ancestors("Bin"), known) == "Station", "nearest ancestor")
    need(nearest(ancestors("StationCopy"), known) == "Bead", "structural ancestry")
    need(nearest(ancestors("StationCopy"), {"Station"}) is None, "unrelated lookalike")


def through_issue():
    index, _ = reviewed_index(HERE / "combined-identities.json", INDEX, graph=True)
    _, rows, defs = payload(ROOT / "specs/generated/combined", index["manifest"], "issue")
    records = {r["body"]["memberName"]: r["body"] for r in rows if r["type"] == "BeadType"}
    issue, gate = records["Issue"], records["Gate"]
    known = fields(issue["bodySchema"])
    identity = (issue["packageAuthority"], "Issue")
    parents = [(p["authority"], p["memberName"]) for p in gate["supertypes"]]
    need(nearest(parents, {identity}) == identity, "Issue reader")
    need(nearest(parents, {("urn:other", "Issue")}) is None, "foreign reader")
    valid = stored(defs, "issue.Gate", gate["bodySchema"])
    extra = dict(awaitType="timer", awaitId="42", timeout="PT1M", waiters=["a", "b"],
                 sourceFormula="source", sourceLocation="steps[0]")
    same(fields(gate["bodySchema"]).keys() - known.keys(), set(extra), "Gate additions")
    original = {"type": "Gate", "authority": gate["packageAuthority"],
                "body": dict(title="before", priority=0, status="open", dependencies=[],
                             description="unobserved", **extra)}
    need(valid(original["body"]), "Gate seed")
    history = [deepcopy(original)]

    # The client sees a projection. Only the store has the complete Gate.
    def apply(view, edit, replace=False):
        current = history[-1]
        if replace and not current["body"].keys() <= view.keys() & edit.keys():
            return "lossy"
        if any(k not in known or known[k].get("access") in ("readonly", "computed") for k in edit):
            return "protected"
        proposed = edit if replace else current["body"] | edit
        if not valid(proposed):
            return "invalid"
        history.append(current | {"body": proposed})
        return "saved"

    complete = {k: v for k, v in original["body"].items() if k in known}
    partial = {"title": original["body"]["title"]}
    projected = {k: v for k, v in complete.items() if k != "description"}
    for view in (complete, projected, partial):
        replacement = view | {"title": "unsafe"}
        need(apply(view, replacement, replace=True) == "lossy", "ancestor replacement")
        same(history, [original], "replacement changed history")
    # Removing the unfamiliar fields would pass the concrete stored schema.
    need(valid(complete) and valid(projected), "schema alone must not mask the lossy replacement")
    for key, value in (("ready", True), ("createdBy", "urn:other"), ("dependencies", [])):
        need(apply(partial, {"title": "unsafe", key: value}) == "protected", key)
        same(history, [original], key + " leaked an edit")
    need(apply(partial, {"title": "after"}) == "saved", "preserving edit")
    expected = deepcopy(original)
    expected["body"]["title"] = "after"
    same(history, [original, expected], "whole Gate and previous revision")


if __name__ == "__main__":
    nominal()
    through_issue()
    print("Verified nominal distinction and preserving Issue edit on Gate")
