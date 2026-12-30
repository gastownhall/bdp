"""Check relationship ownership inside the combined RC7 member descriptors."""

import argparse
import json
from pathlib import Path

from grade import loads, need
from identities import (
    PACKAGES,
    ROOT,
    expected_members,
    reviewed_index,
    source_gaps,
    verified,
)
from whole_reads import INDEX


def links(node, path):
    """Walk Model type positions only. Metadata and inline JSON are data."""
    kind = node["kind"]
    if kind == "link":
        yield path + "/relationship", node["relationship"]
    elif kind in ("array", "set", "sequence", "stream"):
        yield from links(node["element"], path + "/element")
    elif kind == "tuple":
        for i, slot in enumerate(node["elements"]):
            yield from links(slot, f"{path}/elements/{i}")
    elif kind == "rep":
        yield from links(node["body"], path + "/body")
    elif kind == "type-ref":
        for i, arg in enumerate(node.get("arguments", [])):
            yield from links(arg, f"{path}/arguments/{i}")
    elif kind == "record":
        if "additionalProperties" in node:
            yield from links(node["additionalProperties"], path + "/additionalProperties")
        for i, prop in enumerate(node["properties"]):
            yield from links(prop["type"], f"{path}/properties/{i}/type")
    elif kind == "union":
        for i, option in enumerate(node["options"]):
            yield from links(option, f"{path}/options/{i}")
    elif kind == "d-u":
        for i, arm in enumerate(node["arms"]):
            if "payload" in arm:
                yield from links(arm["payload"], f"{path}/arms/{i}/payload")
    else:
        need(
            kind in ("any", "literal", "scalar", "ref", "never", "json-type"),
            f"review {kind} at {path}",
        )


def member_links(row):
    body = row["body"]
    if row["type"] in ("BeadType", "RelationshipType"):
        yield from links(body["bodySchema"], "/body/bodySchema")
    elif row["type"] == "Operation":
        sig = body["signature"]
        for i, param in enumerate(sig["parameters"]):
            yield from links(param["type"], f"/body/signature/parameters/{i}/type")
        for role in ("success", "failure"):
            if role in sig:
                yield from links(sig[role], "/body/signature/" + role)


def comment_target(row, comment=None):
    node = row["body"]["signature"]["success"]
    if row["body"]["memberName"] == "listComments":
        need(node["kind"] == "array", "expected a comment array")
        node = node["element"]
    path = "/body/signature/success"
    fields = ("body", "target")
    if comment is not None:
        need(node["kind"] == "rep", f"expected representation at {path}")
        node = node["body"]
        if node["kind"] == "type-ref":
            need(node["id"] == {"authority": comment["packageAuthority"], "memberName": "Comment"}
                 and not node.get("arguments"), "wrong Comment declaration")
            node = comment["bodySchema"]
        fields = ("target",)
    for name in fields:
        need(node["kind"] == "record", f"expected record at {path}")
        matches = [p for p in node["properties"] if p["name"] == name]
        need(len(matches) == 1, f"missing or ambiguous {path} field {name}")
        node = matches[0]["type"]
        path += "." + name
    need(node["kind"] == "link", "expected a Comment target link")
    return node["relationship"]


def audit(owners, families, packages, *, comment_owner="issue", graph=False):
    need(len({owners[p] for p in PACKAGES}) == len(PACKAGES), "ambiguous authorities")
    known = {(owners[p], name) for p in PACKAGES for name in families[p]}
    key = "memberName" if graph else "type"
    expected = {"authority": owners["annotation"], key: "AnnotationTarget"}
    comment = None
    if graph:
        comment, = [row["body"] for row in packages["annotation"]
                    if row["type"] == "BeadType" and row["body"]["memberName"] == "Comment"]
        for package in PACKAGES:
            projected = {row["body"]["memberName"] for row in packages[package]
                         if row["type"] == "RelationshipType"}
            need(projected == set(families[package]), package + " relationship inventory")
    required = {(comment_owner, "addComment"), ("annotation", "listComments")}
    failures, counts = [], {}
    for package in PACKAGES:
        counts[package] = 0
        for row in packages[package]:
            name = row["body"].get("memberName")
            target = None
            if (package, name) in required:
                required.remove((package, name))
                target = comment_target(row, comment)
                if graph:
                    need(target == expected, "wrong Comment target")
            for path, ref in member_links(row):
                counts[package] += 1
                problem = {}
                if set(ref) != {"authority", key} or (ref["authority"], ref[key]) not in known:
                    problem["unresolved"] = ref
                if ref is target and ref != expected:
                    problem.update(actual=ref, expectedTarget=expected)
                if problem:
                    failures.append(
                        {"member": f"{package}/{name}", "path": path, **problem}
                    )
    need(not required, "missing comment operations")
    return {"links": counts, "failures": failures}


def check(directory, pin):
    manifest, members = expected_members(directory, pin)
    index, expected = reviewed_index(
        ROOT / "conformance/v3/qualification/identities.json", INDEX
    )
    need(not any(source_gaps(manifest["sources"]).values()), "review changed sources")
    need(
        manifest["authorities"] == index["authorities"] and members == expected,
        "expected the reviewed Common package identities",
    )

    def read(name):
        return loads(verified(directory / name, manifest["sha256"][name]))

    packages = {p: read(p + ".members.json") for p in PACKAGES}
    result = audit(manifest["authorities"], read("relationships.json"), packages)
    need(
        result["links"] == {"issue": 243, "memory": 24, "annotation": 4},
        "review changed link counts",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("digest")
    args = parser.parse_args()
    result = check(args.directory, args.digest)
    print(json.dumps({"manifest": args.digest, **result}, indent=2))
    raise SystemExit(int(bool(result["failures"])))
