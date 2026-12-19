"""Frozen Go behavior only. Independently build minimum inputs from the path index."""
import csv
import hashlib
import json
from pathlib import Path
import sys
from uuid import uuid4

from jsonschema import ValidationError

from .corpus import Runner
from .frozen import Contracts, ROOT, PIN, canonical
from .service_smoke import provider

BINARY = "40e61892825ad043d8f359015e8cb9d6a01b46050f654c2579476927fb6a8680"


def minima(contracts, refs):
    with (ROOT/"rc6-inventory.csv").open() as f:
        paths = {r["path"] for r in csv.DictReader(f) if r["baseline"] == "unimplemented"}
    first, second = refs
    values = dict(a=first, b=second, ref=first, refs=[first], epic=first, scope=None,
                  priority=2, label="violet", text="test", key="color", value="violet",
                  type="issue/task", items=[dict(id="tag", op="stdlib/tag",
                                                arguments=dict(ref=first, label="violet"))],
                  data=canonical(dict(id="demo-sample", title="Sample", status="open",
                                      issue_type="task", priority=2))+"\n")
    for ref in refs:
        contracts.validate("core.ResourceRef", ref)
    for name, key in [("core.Scope", "scope"), ("core.PathString", "type"),
                      ("proposed.Priority", "priority")]:
        contracts.validate(name, values[key])
    contracts.validate("stdlib.BatchItem", values["items"][0])
    cases = {c["path"]: {p["name"]: values[p["name"]] for p in c["parameters"] if p["required"]}
             for c in contracts.calls if c["path"] in paths}
    if set(cases) != paths or len(paths) != 36 or sum(not args for args in cases.values()) != 11:
        raise ValueError("refusal population differs")
    return cases


def run(binary):
    with Path(binary).open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != BINARY:
            raise ValueError("comparison profile is specific to inventory13")
    contracts = Contracts()
    results = []
    with provider("bd", binary) as (port, sha):
        if sha != BINARY:
            raise ValueError("binary changed")
        r = Runner(port, contracts)
        r.setup()
        refs = []
        for i in range(2):
            name = "seed"+str(i)
            r.execute(dict(id=name, call="issue/create", args=dict(scope=None, title=name), stop=True))
            refs.append(dict(id=r.saved[name]["id"]["id"]))
        if refs[0] == refs[1]:
            raise ValueError("seeds collided")
        before = [r.exchange("/"+ref["id"]) for ref in refs]
        if any(status != 200 for status, _ in before):
            raise ValueError("cannot inspect seeds")
        for path, args in minima(contracts, refs).items():
            payload = dict(arguments=args, idempotencyKey=uuid4().hex,
                           provenance={"principals": [{"id": "urn:v3:runner"}]})
            contracts.validate("core.Request", payload)
            route = "/"+r.catalog[path]+"/-/call"
            status, obj = r.exchange(route, "POST", payload)
            try:
                contracts.validate("core.Problem", obj)
                valid = True
            except ValidationError:
                valid = False
            same = all(r.exchange("/"+ref["id"]) == state for ref, state in zip(refs, before))
            match = (valid and status == obj.get("status") == 404 and "outcome" not in obj
                     and obj.get("code") == "resource-not-found" and obj.get("retry") == "never")
            results.append(dict(route=route, arguments=args, http=status, code=obj.get("code"),
                                retry=obj.get("retry"), bare_problem=valid and "outcome" not in obj,
                                seed_gets_unchanged=same, baseline_match=match))
    print(json.dumps(dict(profile="Go observation only", target=PIN, binary=sha,
                          advertised=r.revision, probes=results), indent=2))
    return int(any(not row["baseline_match"] or not row["seed_gets_unchanged"] for row in results))


if __name__ == "__main__":
    sys.exit(run(sys.argv[1]))
