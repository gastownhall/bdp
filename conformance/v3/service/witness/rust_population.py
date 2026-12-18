"""Separate population and proposed discovery probes for pinned Rust builds."""

import os
import sys
from pathlib import Path
from uuid import uuid4

from .frozen import canonical
from .population import walk
from .rust_surface import run
from .service_cases import decode, require
from .set1_protocol import exchange


def probe(port, mount, report, schema, ops, authorities):
    def read(path, args=None, keyed=False):
        payload = None if args is None else canonical({"arguments": args})
        if keyed:
            payload = canonical({"arguments": args, "idempotencyKey": uuid4().hex})
        s, _, raw = exchange(port, path, payload, base="/")
        return s, decode(raw)

    def ids(rows):
        return sorted(r["id"]["id"] for r in rows)

    require(read("")[1]["revision"] == report["tooling"], "discovery")
    default = report["defaultVisible"]
    paths = {}
    intrinsic = ["sys/capabilities"]
    diagnostics = not default and os.getenv("BDP_EXPERIMENTAL_DISCOVERY") == "1"
    proposed = {}
    refusals = {}
    checks = {}
    for kind in ("types", "operations"):
        s, rows = read("-/" + kind)
        require(s == 200, kind)
        for keyed in (False, True) if diagnostics else ():
            status, body = read("sys/packages/core/" + kind + "/-/call", {}, keyed)
            if keyed:
                refusals[kind] = (
                    status == 501
                    and body.get("status") == 501
                    and body.get("code") == "capability-not-supported"
                    and "outcome" not in body
                    and "callId" not in body
                )
            proposed[kind + (".keyed" if keyed else ".unkeyed")] = [
                status,
                body.get("code"),
                body.get("outcome", {}).get("value") == rows,
            ]
        for row in rows:
            path = row["id"]["id"]
            intrinsic.append(path)
            require(
                read(path) == (200, row) and row["storageClass"] == "intrinsic",
                "visibility",
            )
            if kind == "operations":
                for pkg, a in authorities.items():
                    if row["body"]["packageAuthority"] == a:
                        paths[pkg + "/" + row["body"]["memberName"]] = path

    def invoke(key, args):
        data = canonical({"arguments": args, "idempotencyKey": uuid4().hex})
        s, _, raw = exchange(port, paths[key] + "/-/call", data, base="/")
        reply = decode(raw)
        require(s == 200 and reply["outcome"]["kind"] == "success", key)
        return reply["outcome"]["value"]

    ordinary = ["files/marigold.md"] if mount == "git" else []
    samples = {}

    def sample(stage):
        expected = sorted(intrinsic + ordinary)
        flat = walk(read)
        require(ids(flat) == expected, "intrinsic population")
        if default or os.getenv("BDP_EXPERIMENTAL_VISIBLE_CURRENT") == "1":
            filter = {
                "kind": "compare",
                "field": ["storageClass"],
                "op": "eq",
                "value": "intrinsic",
            }
            pred = {"kind": "cond", "condition": filter}
            for name, args in [
                ("core/list", {"where": [filter]}),
                ("stdlib/query", {"where": pred}),
                ("stdlib/count", {"where": pred}),
            ]:
                v = invoke(name, args)
                checks[stage + ".intrinsic." + name] = (
                    (type(v) is int and v == len(intrinsic))
                    if name == "stdlib/count"
                    else ids(v) == sorted(intrinsic)
                )
        core = ids(invoke("core/list", {}))
        query = ids(invoke("stdlib/query", {"where": {"kind": "all", "of": []}}))
        count = invoke("stdlib/count", {})
        checks[stage + ".core"] = core == expected
        checks[stage + ".query"] = query == expected
        checks[stage + ".count"] = type(count) is int and count == len(expected)
        typ = {"issues": "issue/issue", "git": "git/File"}.get(mount, "note")
        cond = {"kind": "is-type", "type": {"type": typ}, "match": "exact"}
        pred = {"kind": "cond", "condition": cond}
        controls = {}
        for key, args in [
            ("core/list", {"where": [cond]}),
            ("stdlib/query", {"where": pred}),
            ("stdlib/count", {"where": pred}),
        ]:
            v = invoke(key, args)
            controls[key] = (
                (type(v) is int and v == len(ordinary))
                if key == "stdlib/count"
                else ids(v) == sorted(ordinary)
            )
            checks[stage + ".filtered." + key] = controls[key]
        samples[stage] = {
            "filtered": controls,
            "missingCore": sorted(set(expected) - set(core)),
            "missingQuery": sorted(set(expected) - set(query)),
            "protocol": len(flat),
            "core": len(core),
            "query": len(query),
            "count": count,
            "ordinary": len(ordinary),
            "coreMatchesOrdinary": core == sorted(ordinary),
            "queryMatchesOrdinary": query == sorted(ordinary),
        }

    sample("initial")
    if mount != "git":
        ordinary.append(
            invoke(
                "core/create",
                {
                    "type": "issue/issue" if mount == "issues" else "note",
                    "body": {"title": "marigold"},
                },
            )["id"]["id"]
        )
        sample("seeded")
    return {
        "checks": checks,
        "visibleIntrinsic": sorted(intrinsic),
        "samples": samples,
        **({"proposedCalls": proposed} if diagnostics else {}),
        **({"bareKeyRefusal": refusals} if refusals else {}),
    }


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2]), sys.argv[3:], witness=probe))
