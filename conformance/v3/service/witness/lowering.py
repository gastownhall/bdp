"""Black-box comparison on two fresh PostgreSQL clusters, with fixed input data."""

import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlencode

from jsonschema import Draft202012Validator

from .blocks import execute
from .frozen import canonical, digest
from .operation_probe import fixture, postgres, run
from .service_cases import decode, require

SOURCE = "1fc5112c94859788329bc08ae8af36c4da90b74c"
SHA = "15b56e93af376a9e4f50a96820406b83c204631af443462a0950b82448a4587e"
SCHEMA = "c1434dbf4422f5f9afca66a030347af2f5b9e83d38b0cb6ff5654746c42df682"


def lifecycle(peer, call, validator, mode):
    """Single-step wrappers preserve intervening independent observation points."""
    rid = "pilot-" + mode
    target = {"id": rid}

    def read(ref):
        status, value = peer.exchange(
            "/"
            + rid
            + ("?" + urlencode({"revision": ref["rev"]}) if "rev" in ref else "")
        )
        require(status == 200, "readback")
        return value

    def invoke(op, **args):
        if mode == "direct":
            return read(args["target"]) if op == "show" else call("core/" + op, args)
        step = {
            "label": "observed",
            "call": {
                "op": {"id": "sys/packages/core/" + op},
                "arguments": {
                    key: {"kind": "literal", "value": v} for key, v in args.items()
                },
            },
        }
        tree = {
            "body": {
                "steps": [step],
                "result": {"kind": "bindingRef", "name": "observed"},
            }
        }
        validator.validate(tree)
        return call("operation/exec", tree)

    created = invoke(
        "create",
        type="sample",
        body={"marker": rid, "stage": "one"},
        requestedId={"kind": "exact", "value": rid},
    )
    require(
        created == read(target) and created["body"] == {"marker": rid, "stage": "one"},
        "create",
    )
    old = created["id"]
    updated = invoke(
        "update",
        target=target,
        ifRevision=old["rev"],
        body={"kind": "merge", "value": {"stage": "two"}},
    )
    require(
        updated == read(target)
        and updated["id"]["rev"] != old["rev"]
        and updated["body"] == {"marker": rid, "stage": "two"},
        "update",
    )
    require(
        invoke("show", target=old) == created
        and invoke("show", target=target) == updated,
        "show",
    )
    where = [{"kind": "compare", "op": "eq", "field": ["body", "marker"], "value": rid}]
    require(invoke("list", where=where, limit=0) == [updated], "list")
    for dry in (True, False):
        result = invoke(
            "delete",
            target=target,
            ifRevision=updated["id"]["rev"],
            dryRun=dry,
            cascade=False,
        )
        require(
            result["dryRun"] is dry
            and result["cascadeRequired"] is False
            and [r["id"] for r in result["affected"]] == [rid],
            "receipt",
        )
        if dry:
            require(read(target) == updated, "preview mutated")
    code, _ = peer.exchange("/" + rid)
    require(code == 410 and read(old) == created, "retirement")
    return {
        "created": True,
        "guardedMerge": True,
        "currentAndPinnedShow": True,
        "filteredList": True,
        "previewUnchanged": True,
        "retired": code,
        "originalPinPreserved": True,
    }


def compare(binary, repo):
    def doc(name):
        return subprocess.check_output(
            [
                "git",
                "-C",
                repo,
                "show",
                SOURCE + ":docs/heads/operation/" + name + ".json",
            ]
        )

    raw = doc("operation.schema")
    require(
        digest(raw) == SCHEMA and digest(Path(binary).read_bytes()) == SHA, "pin drift"
    )
    schema = decode(raw)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    for label in ("ordered", "query"):
        require(fixture(label) == doc(label), "different shared fixture")
        validator.validate(decode(fixture(label)))

    def extra(peer, call):
        results = {}
        for label, rows, want in [
            ("empty", [], []),
            (
                "selected-null",
                [{"key": "n", "keep": True, "value": None}],
                [{"key": "n", "value": None}],
            ),
            (
                "ordered-mixed",
                [
                    {"key": "x", "keep": True, "value": 0},
                    {"key": "x", "keep": False},
                    {"key": "x", "keep": True, "value": False},
                    {
                        "key": "x",
                        "keep": True,
                        "value": {"kind": "bindingRef", "name": "absent"},
                    },
                ],
                [
                    {"key": "x", "value": 0},
                    {"key": "x", "value": None},
                    {"key": "x", "value": False},
                    {"key": "x", "value": {"kind": "bindingRef", "name": "absent"}},
                ],
            ),
        ]:
            tree = decode(fixture("ordered"))
            tree["args"]["rows"] = rows
            validator.validate(tree)
            expected = {"values": want, "tags": [False, None]}
            external = execute(tree, call)
            native = call("operation/exec", tree)
            require(
                canonical(external) == canonical(expected) == canonical(native), label
            )
            results[label] = native
        for mode in ("direct", "block"):
            results[mode] = lifecycle(peer, call, validator, mode)
        return results

    reports = {}
    for mode in ["interpret", "default"]:
        print("probe mode " + mode, file=sys.stderr, flush=True)
        flags = {"BDP_OPERATION_TRACE": "1"}
        if mode == "interpret":
            flags["BDP_OPERATION_INTERPRET"] = "1"
        with postgres() as db:
            reports[mode] = run(binary, db, sha=SHA, flags=flags, extra=extra)
    require(
        canonical(reports["interpret"]) == canonical(reports["default"]),
        "execution modes differ",
    )
    return {
        "source": SOURCE,
        "schema": SCHEMA,
        "modes": list(reports),
        "identical": reports["default"],
    }


if __name__ == "__main__":
    print(json.dumps(compare(*sys.argv[1:]), indent=2))
