"""Export the reviewed Issue selection for the six-package RC7 draft.

This module constructs a new request set before execution. It never changes
an installed address in a live request or reinterprets an older capture.
"""
import argparse
from collections import Counter
from copy import deepcopy
import json

from bindings import binding_cases
from candidate_admission import INDEX, VERSION, profile
from cases import corpus
from core_edits import core_edits
from dependency_inputs import dependency_cases
from grade import loads, need
from identities import ROOT, reviewed_index, verified
from queue_views import queue_cases
from run import inputs, pin, steps

TARGET = "5cd4c960111c9f6034f4136cf50b09dfa0522aeddc7774dbd555b724da79c1cc"
PRODUCT = {
    "issue/advance": "beads-common/advance",
    "issue/sweepIssues": "beads-common/sweepIssues",
    "issue/metadata/compare-and-set": "beads-common/metadata/compare-and-set",
}
RENAMED = "issue/listBlockingDependencies"
APPEND = "annotation/comment"
SUITES = {
    "default": (corpus, 351, "ab2915a60f54cf51f63bede37a945492ff4fac10991dd213d0034f38a7dbc168"),
    "binding": (binding_cases, 12, "a96793a3a37ce4629b8b97aaf1c0df80090c0fc659de4a1347080fce55704e7d"),
    "dep": (dependency_cases, 35, "0bbc101b69bed4a371faab70454aec6f6f46e6b6da51d4076401558a25412fb7"),
    "edit": (core_edits, 12, "92d6d6a92a852021cf5b8b565124c8066f33cfd84efc8ec69fa51ea82d0e9f60"),
    "views": (queue_cases, 7, "3898f113e2b4bbb58baeecc721ef431fa051ec1c12621d11b675c497fd80f193"),
}


HISTORICAL = {
    "default": "e7862b581048d517a743f45347240cc4453f3dbee91985fb35f5a3b7fb87defd",
    "binding": "1d297ffeef62e6a04f84c8d8545bf638114cfa0be216e1ccafc007b5d9409637",
    "views": "368601521b1161234519a0a22bd8dfcca3e6f712aee9b46ee103a873bab52461",
}


def translate(row):
    case = deepcopy(row)
    for step in steps(case):
        name = step.get("op")
        if name == "issue/blocking-annotations":
            need(set(step["arguments"]) <= {"issue"}, "blocking signature changed")
            step["op"] = RENAMED
        if name == "issue/comment":
            args = step["arguments"]
            need(set(args) == {"issue", "body"}, "comment signature changed")
            step["op"] = APPEND
            args["target"] = args.pop("issue")
    return case


def selection():
    need(INDEX == TARGET, "review changed identity index")
    owners, _ = profile()
    index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", TARGET)
    base = ROOT / "specs/generated/combined"
    manifest = loads(verified(base / "manifest.json", index["manifest"]))
    need(owners == manifest["authorities"], "authority drift")
    operations = {}
    for package in ("issue", "annotation"):
        file = package + ".members.json"
        for item in loads(verified(base / file, manifest["sha256"][file])):
            if item["type"] != "Operation":
                continue
            body = item["body"]
            path = item["id"]["id"].removeprefix("sys/packages/")
            need(body["packageAuthority"] == owners[package], "wrong owner")
            need(path.startswith(package + "/") and path not in operations, "bad address")
            operations[path] = body
    for path, member, parameters in (
        (APPEND, "addComment", ["target", "body", "author"]),
        (RENAMED, "listBlockingDependencies", ["issue"]),
    ):
        body = operations[path]
        need(body["memberName"] == member, "wrong member")
        need([p["name"] for p in body["signature"]["parameters"]] == parameters,
             "wrong parameters")
    seen, suites, moved = set(), {}, {}
    used = Counter()
    for suite, (make, count, digest) in SUITES.items():
        current = suites[suite] = []
        originals = list(make())
        need(pin(originals)["corpus"] == HISTORICAL.get(suite, digest),
             "review historical source cases in " + suite)
        for original in originals:
            key = original["id"]
            need(key not in seen, "duplicate scenario")
            seen.add(key)
            product = {PRODUCT[s["op"]] for s in steps(original) if s.get("op") in PRODUCT}
            if product:
                need(len(product) == 1, "ambiguous product owner")
                moved[key] = product.pop()
                continue
            case = translate(original)
            current.append(case)
            used.update(s["op"] for s in steps(case) if "op" in s)
        need(len(current) == count and pin(current)["corpus"] == digest,
             "review changed cases in " + suite)
    need(len(seen) == 430 and len(moved) == 13, "selection drift")
    issue = {p for p in operations if p.startswith("issue/")}
    need(len(issue) == 21 and issue == {p for p in used if p.startswith("issue/")},
         "incomplete Issue coverage")
    need(used[RENAMED] == 18 and used[APPEND] == 1, "new address count changed")
    return dict(version=VERSION, index=INDEX, manifest=index["manifest"],
                sources=index["sources"], suites=suites, separateProduct=moved)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", action="store_true", help="omit expected results")
    args = parser.parse_args()
    data = selection()
    if args.inputs:
        data["suites"] = {k: inputs(v) for k, v in data["suites"].items()}
    print(json.dumps(data, sort_keys=True, allow_nan=False))
