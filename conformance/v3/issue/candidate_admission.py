"""Opt-in RC7 candidate 0 POST query checks on fresh disposable stores."""

import argparse
import json
import os
import re
import sys
from functools import partial
from pathlib import Path

from jsonschema import Draft202012Validator

from beads import Intrinsic, connect_http, handle_termination
from grade import loads, need
from graph_profile import read, resolve_members
from identities import ROOT, reviewed_index, source_gaps, verified
from run import digest
from write_admission import JSON, OPS, cases as media_cases, execute

VERSION = "0.2.3-rc.7.0"
INDEX = "1fee30d2c1d2db85ffddb2e7255607b4577469e7557aa3da31e0cbc079696134"
SET1 = "16f261f1073b8680af13c5f50acac92c12dfd14ba00acc2a6140790f9bd669b5"


def cases():
    """Use only the plain successful Task fixture for each Core write."""
    for base in media_cases():
        if base["expected"] != 200:
            continue
        for name, query, media, status in (
            ("plain", [], JSON, 200),
            ("format", [["format", "json"]], JSON, 400),
            ("size", [["pageSize", "2"]], JSON, 400),
            ("zero", [["pageSize", "0"]], JSON, 400),
            ("twice", [["pageSize", "1"], ["pageSize", "2"]], JSON, 400),
            ("media", [["pageSize", "2"]], "text/plain", 415),
        ):
            key = OPS[base["op"]] + "-" + name
            rid = "demo-candidate-" + key
            seed = dict(base["seed"], requestedId={"kind": "exact", "value": rid})
            args = seed if base["op"] == "core/create" else dict(base["arguments"], target={"id": rid})
            yield dict(
                id=key, op=base["op"], rid=rid, seed=seed, arguments=args,
                headers={"Accept": JSON, "Content-Type": media}, query=query, expected=status,
            )


def profile():
    index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", INDEX)
    need(not any(source_gaps(index["sources"]).values()), "review changed candidate sources")
    folder = ROOT / "specs/generated/set1"
    manifest = loads(verified(folder / "manifest.json", SET1))
    owners = index["authorities"]
    for name, uri in manifest["authorities"].items():
        need(owners[name] == uri, "different Set 1 authority")
    schema = loads(verified(folder / "set1.schema.json", manifest["sha256"]["set1.schema.json"]))
    return owners, schema["$defs"]


def lock(rows):
    return dict(
        format="candidate-write-query-v1",
        version=VERSION,
        indexSha256=INDEX,
        set1Sha256=SET1,
        corpus=digest(json.dumps(rows, sort_keys=True).encode()),
    )


def run(data, request=None):
    owners, defs = profile()
    rows = list(cases())
    need(data.get("format") == "candidate-write-query-v1", "expected candidate 0 query capture")
    root = data["root"]
    need(re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/(?:[a-zA-Z0-9_-]+/)*", root),
         "expected a disposable loopback mount")
    if request is not None:
        need(request.root == root, "unexpected fixture mount")

    def validate(name, value):
        schema = {"$defs": defs, "$ref": "#/$defs/core." + name}
        error = next(Draft202012Validator(schema).iter_errors(value), None)
        if error:
            raise ValueError(f"invalid {name} at {error.json_path}")

    def bootstrap(get):
        descriptor = read(get(Intrinsic.ROOT), "root")
        need(isinstance(descriptor, dict) and descriptor.get("version") == VERSION,
             "unsupported Protocol version before capability discovery")
        validate("ServiceDescriptor", descriptor)
        # Compare the absolute link, never connect to an address from the response.
        need(descriptor["links"]["serviceMeta"] == root + "-/capabilities",
             "wrong mounted capabilities link")
        caps = read(get(Intrinsic.CAPABILITIES), "capabilities")
        validate("Capabilities", caps)
        need("call" in caps["basis"], "Call unavailable")
        return caps["scope"], partial(resolve_members, owners=owners)

    return execute(data, request, rows, lock(rows), bootstrap)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    for name in ("bd", "pg", "grade"):
        group.add_argument("--" + name, type=Path)
    group.add_argument("--export", action="store_true")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    binary = args.bd or args.pg
    if bool(binary) != bool(args.save):
        parser.error("use --save only with a disposable provider executable")
    rows = list(cases())
    if args.export:
        profile()
        print(json.dumps({**lock(rows), "scenarios": rows}, indent=2))
        return 0
    if binary:
        if args.bd and os.environ.get("V3_ISSUE_SHA256"):
            index, _ = reviewed_index(ROOT / "conformance/v3/combined-identities.json", INDEX)
            if os.environ["V3_ISSUE_SHA256"] != index["manifest"]:
                parser.error("expected the reviewed combined snapshot")

        data = dict(lock(rows), providerSha256=digest(binary.read_bytes()))
        def capture(request, out):
            data["root"] = request.root
            try:
                return run(data, request)
            finally:
                # Retain partial preflight evidence. Replay must reject short traces.
                json.dump(data, out, allow_nan=False)

        with args.save.open("x") as out:
            if args.bd:
                sys.path.insert(0, str(ROOT / "conformance/v3/service"))
                from witness.five import disposable

                with disposable(str(binary.resolve()), issue_snapshot=True) as (_, _, _, port):
                    result = capture(connect_http(port), out)
            else:
                from postgres import disposable

                with disposable(binary.resolve()) as request:
                    result = capture(request, out)
    else:
        result = run(loads(args.grade.read_bytes()))
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(bool(result["failures"]))


if __name__ == "__main__":
    handle_termination()
    try:
        raise SystemExit(main())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SystemExit(f"candidate admission incomplete: {exc}") from exc
