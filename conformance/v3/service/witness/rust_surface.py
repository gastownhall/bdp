"""Black-box checks of the nine-operation engineering profile."""

import json
import os
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlencode
from uuid import uuid4

from jsonschema import Draft202012Validator

from .frozen import canonical, digest
from .operation_probe import postgres
from .rc6_reads import run as verify
from .service_cases import decode, require
from .service_smoke import launch
from .set1_protocol import exchange
from .set1_stdlib import FOUR_KEYS, binding_refused

SHA = "fcd72fe30d00a23ce297dc35ee2e61e59b1211de2b55a184920980929643d3d6"
SOURCE = "2c94353f276d5ab0e719a9dc451c925bc1951b7b"
VISIBLE = "6947f9daf746cca18d741124f6e01be49f07c91717b235e7a41b24100d828fa0"
DEFAULT_VISIBLE = "7d9b0f043c1522262b9bc3d5d6e5c57f7ea243f4377e52c569de1644b3200d26"
BUILDS = {
    DEFAULT_VISIBLE: "90ab1c33d26f080913f9dfc87df93b7663037323",
    VISIBLE: "d81a1ad5fc4019f725b8f46cc0749b543817548c",
    SHA: SOURCE,
    "b25afdb1a216f0d6f9cb722d576bbf4e371547f5d5c078e9571e1d1781642612": "07644dc647841437315ec8e928b703453045d135",
}
WRITES = {"core/create", "core/update", "core/delete"}


def closed(value):
    """Inspect embedded definitions locally. Never resolve a peer URI."""

    def visit(node, doc):
        if isinstance(node, list):
            return all(visit(child, doc) for child in node)
        if not isinstance(node, dict):
            return True
        if "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                return False
            target = doc
            for key in ref[2:].split("/"):
                key = key.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or key not in target:
                    return False
                target = target[key]
        return all(visit(child, doc) for child in node.values())

    if isinstance(value, list):
        return all(closed(item) for item in value)
    if isinstance(value, dict):
        if value.get("kind") == "inline" and "text" in value:
            doc = decode(value["text"])
            return visit(doc, doc)
        return all(closed(item) for item in value.values())
    return True


def probe(port, mount, report, schema, ops, authorities):
    rows = {}
    notes = {}

    def check(name, ok):
        require(name not in rows, "duplicate case")
        rows[name] = bool(ok)

    def request(path, body=None, lines=False):
        s, m, b = exchange(
            port,
            path,
            canonical(body) if body is not None else None,
            accept="application/jsonl" if lines else "application/json",
            base="/",
        )
        if lines:
            check(
                path + ".framing",
                s == 200 and m == "application/jsonl" and b.endswith(b"\n"),
            )
            return s, [decode(x) for x in b.splitlines()] if s == 200 else []
        return s, decode(b)

    def valid(key, data):
        ref = key if key.startswith("#") else "#/$defs/" + key
        return Draft202012Validator({"$defs": schema["$defs"], "$ref": ref}).is_valid(
            data
        )

    root = f"http://127.0.0.1:{port}"
    s, disc = request("")
    check(
        "discovery",
        s == 200
        and disc["revision"] == report["tooling"]
        and disc["links"]["serviceMeta"] == root + "/sys/capabilities",
    )
    s, caps = request("sys/capabilities")
    check(
        "capabilities",
        s == 200
        and valid("core.Capabilities", caps["body"])
        and caps["authority"] == authorities["core"],
    )
    notes["capabilities"] = caps["body"]
    basis = caps["body"]["basis"]
    check(
        "basis",
        all(k in basis for k in ("call", "list", "show", "types", "operations")),
    )
    paths = {}
    types = {
        p + "/" + k
        for p in ("core", "model")
        for k in report["distribution"][p]["beadTypes"]
    }
    operations = FOUR_KEYS - WRITES if mount == "git" else FOUR_KEYS
    for kind, expected, role in (
        ("types", types, "model.BeadType"),
        ("operations", operations, "model.Operation"),
    ):
        path = "-/" + kind
        s, items = request(path)
        check(kind + ".json", s == 200 and isinstance(items, list) and len(items) > 0)
        _, lines = request(path, lines=True)
        check(
            kind + ".parity",
            sorted(map(canonical, items)) == sorted(map(canonical, lines)),
        )
        seen = set()
        ids = set()
        for r in items:
            body = r["body"]
            name = body["memberName"]
            ident = r["id"]["id"]
            auth = body.get("packageAuthority")
            pkg = next((p for p, a in authorities.items() if auth == a), "unknown")
            key = pkg + "/" + name
            label = kind + "." + key
            check(label + ".schema", valid(role, body))
            check(label + ".localRefs", closed(body))
            status, actual = request(ident)
            check(label + ".get", status == 200 and canonical(actual) == canonical(r))
            seen.add(key)
            ids.add(ident)
            if key in operations and kind == "operations":
                paths[key] = ident
                if "limits" in body and body["limits"] is not None:
                    notes.setdefault("limits", {})[key] = body["limits"]
                    check(
                        label + ".limits",
                        "limits" in ops[key]
                        and valid(ops[key]["limits"], body["limits"]),
                    )
                args = schema["$defs"][ops[key]["arguments"].split("/")[-1]]
                params = body["signature"]["parameters"]
                check(
                    label + ".parameters",
                    [(i["name"], i.get("required", False)) for i in params]
                    == [(n, n in args.get("required", [])) for n in args["properties"]],
                )
        notes[kind + "Outer"] = sorted(
            {(r["type"], r.get("authority", {}).get("rev")) for r in items}
        )
        notes[kind + "Extra"] = sorted(seen - expected)
        notes[kind + "Missing"] = sorted(expected - seen)
        check(
            kind + ".inventory",
            expected <= seen and len(ids) == len(items) == len(seen),
        )
    check("write.visibility", not (mount == "git" and WRITES & seen))
    s, allrows = request("-/list")
    _, lines = request("-/list", lines=True)
    check("intrinsic.list", s == 200 and allrows == lines and allrows)
    check("ordinary.missing", request("never-present")[0] == 404)
    for name in ("types", "operations", "changes", "export"):
        if name not in basis:
            status, body = request("-/" + name)
            check(
                name + ".absent",
                status == 501 and body.get("code") == "capability-not-supported",
            )

    if "revisions" not in basis:
        s, problem = request("sys/capabilities/-/revisions")
        notes["revisions"] = [s, problem.get("code")]
        check(
            "revisions.absent",
            s == 501 and problem.get("code") == "capability-not-supported",
        )
    if "import" not in basis:
        backup = '{"kind":"export-begin","scope":"https://example.org/stores/a/","cursor":"cut-a"}\n{"kind":"export-end","count":0}\n'
        s, _, raw = exchange(
            port, "-/import?dryRun=true", backup, base="/", media="application/jsonl"
        )
        problem = decode(raw)
        notes["import"] = [s, problem.get("code")]
        check(
            "import.absent",
            s == 501 and problem.get("code") == "capability-not-supported",
        )

    def call(key, args):
        return request(
            paths[key] + "/-/call", {"arguments": args, "idempotencyKey": uuid4().hex}
        )

    def success(key, args, label=None):
        label = label or key
        s, reply = call(key, args)
        outcome = reply.get("outcome", {})
        v = outcome.get("value")
        check(
            label + ".success",
            s == 200
            and outcome.get("kind") == "success"
            and "value" in outcome
            and valid(ops[key]["success"], v),
        )
        if not rows[label + ".success"]:
            notes[label] = [
                s,
                outcome.get("kind"),
                reply.get("code"),
                outcome.get("problem", {}).get("code"),
            ]
        return v

    def bounds(stage):
        for limit in (-1, 51):
            s, reply = call("core/list", {"limit": limit})
            case = f"list.{stage}.{limit}"
            check(case, binding_refused(s, reply))
            if not rows[case]:
                notes[case] = [
                    s,
                    reply.get("code"),
                    reply.get("outcome", {}).get("kind"),
                ]

    if mount != "git":
        bounds("empty")
    title = "marigold"
    if mount == "git":
        ident = "files/marigold.md"
    else:
        seed = success(
            "core/create",
            {
                "type": "issue/issue" if mount == "issues" else "note",
                "body": {"title": title},
            },
        )
        ident = seed["id"]["id"]
    bounds("seeded")
    ref = {"id": ident}
    s, current = request(ident)
    check(
        "core/show",
        s == 200
        and current["id"]["id"] == ident
        and (
            current["body"]["content"] == "# marigold\n"
            if mount == "git"
            else current["body"]["title"] == title
        ),
    )
    for key, args in [
        ("core/list", {"limit": 2}),
        ("stdlib/query", {"where": {"kind": "all", "of": []}}),
        ("stdlib/count", {}),
        ("stdlib/search", {"text": title}),
        ("stdlib/graph", {"roots": [ref]}),
    ]:
        v = success(key, args)
        if key in ("core/list", "stdlib/query"):
            ok = isinstance(v, list) and [i["id"]["id"] for i in v] == [ident]
        elif key == "stdlib/count":
            ok = type(v) is int and v == 1
        elif key == "stdlib/search":
            ok = isinstance(v, list) and [i["resource"]["id"] for i in v] == [ident]
        else:
            ok = (
                isinstance(v, dict)
                and v.get("edges") == []
                and [(i["resource"]["id"], i["depth"]) for i in v["nodes"]]
                == [(ident, 0)]
            )
        check(key + ".data", ok)
        for variant, scope in [("null", None), ("url", "https://foreign.invalid")]:
            s, body = call(key, {**args, "scope": scope})
            check(key + "." + variant, binding_refused(s, body))
    check(
        "search.miss", success("stdlib/search", {"text": "absentunique"}, "miss") == []
    )
    check("reads.unchanged", request(ident) == (200, current))
    if mount != "git":
        edit = {"target": ref, "body": {"kind": "merge", "value": {"title": "iris"}}}
        success("core/update", edit)
        s, changed = request(ident)
        check("update.effect", s == 200 and changed["body"]["title"] == "iris")
        versioned = caps["body"]["scope"]["revisionModel"] == "versioned"
        prior = current["id"].get("rev")
        if versioned:
            check(
                "revision.advanced",
                prior and changed["id"].get("rev") and changed["id"]["rev"] != prior,
            )
        challenge = {
            "target": ref,
            "body": {"kind": "merge", "value": {"title": "must-not-write"}},
            "ifRevision": prior or "unsupported",
        }
        s, body = call("core/update", challenge)
        notes["guard"] = [s, body.get("code"), body.get("outcome", {}).get("kind")]
        check(
            "guard.refusal",
            s == 412 and body.get("outcome", {}).get("kind") == "fault"
            if versioned
            else s == 501
            and body.get("code") == "capability-not-supported"
            and "outcome" not in body,
        )
        check("guard.unchanged", request(ident) == (200, changed))
        for preview in (True, False):
            label = "preview" if preview else "delete"
            value = success(
                "core/delete",
                {"target": ref, "dryRun": preview, "cascade": False},
                label,
            )
            check(
                label + ".receipt",
                value
                and value["dryRun"] is preview
                and [i["id"] for i in value["affected"]] == [ident],
            )
            status, after = request(ident)
            check(
                label + ".effect",
                (status, after) == (200, changed)
                if preview
                else status
                == (410 if caps["body"]["scope"]["idModel"] == "permanent" else 404),
            )
            if not preview:
                notes["retiredStatus"] = status
                if versioned:
                    check(
                        "old.pin",
                        request(ident + "?" + urlencode({"revision": prior}))
                        == (200, current),
                    )
                    rev = value["affected"][0].get("rev") if value else None
                    code, tomb = request(ident + "?" + urlencode({"revision": rev}))
                    notes["tombstone"] = [code, tomb.get("retired"), tomb.get("code")]
                    check(
                        "tombstone.pin",
                        rev
                        and code == 200
                        and tomb.get("retired") is True
                        and "body" in tomb
                        and tomb["body"] is None
                        and tomb["id"] == {"id": ident, "rev": rev},
                    )
    return {"checks": rows, "observations": notes}


def run(binary, folder, mounts, *, witness=probe):
    sha = digest(Path(binary).read_bytes())
    require(sha in BUILDS, "binary drift")
    require(mounts, "empty mounts")
    report = verify(folder)
    require(
        report["tooling"] == "02486238b82b9c41fe9bc6a6de13597902feda11",
        "wrong RC6 profile",
    )
    schema = decode((folder / "set1.schema.json").read_bytes())
    ops = decode((folder / "operations.json").read_bytes())
    authorities = decode((folder / "manifest.json").read_bytes())["authorities"]
    report["distribution"]["model"] = {
        "beadTypes": ["Bead", "BeadType", "Operation", "Package", "PackageMember"]
    }
    flags = {}
    if sha in (VISIBLE, DEFAULT_VISIBLE):
        require(witness is not probe, "use population probe")
    report["defaultVisible"] = sha == DEFAULT_VISIBLE
    if sha == VISIBLE:
        flags = {
            k: "1"
            for k in ("BDP_EXPERIMENTAL_VISIBLE_CURRENT", "BDP_EXPERIMENTAL_DISCOVERY")
            if os.getenv(k) == "1"
        }
    results = {}
    for mount in mounts:
        require(
            mount in ("inmem", "git", "fs", "pg", "issues") and mount not in results,
            "mount",
        )
        with ExitStack() as stack:
            tmp = stack.enter_context(tempfile.TemporaryDirectory())
            path = Path(tmp) / "store"
            path.mkdir()
            if mount == "git":
                (path / "marigold.md").write_text("# marigold\n")
                for cmd in (
                    ["init", "-q"],
                    ["add", "marigold.md"],
                    [
                        "-c",
                        "user.name=Test",
                        "-c",
                        "user.email=test@example.invalid",
                        "commit",
                        "-qm",
                        "seed",
                    ],
                ):
                    subprocess.run(["git", "-C", str(path), *cmd], check=True)
            location = (
                stack.enter_context(postgres())
                if mount == "pg"
                else "demo"
                if mount == "inmem"
                else str(path)
            )
            port = stack.enter_context(
                launch(
                    [
                        binary,
                        "--scope",
                        f"rust:{mount}:{location}",
                        "serve",
                        "--rc6",
                        "--bind",
                    ],
                    tmp,
                    {"HOME": tmp, "PATH": os.environ["PATH"], **flags},
                )
            )
            results[mount] = witness(port, mount, report, schema, ops, authorities)
    print(
        json.dumps(
            {
                "binary": sha,
                "source": BUILDS[sha],
                **({"flags": flags} if sha in (VISIBLE, DEFAULT_VISIBLE) else {}),
                "build": report["tooling"],
                "manifest": report["manifest"],
                "runs": results,
            },
            indent=2,
        )
    )
    return int(any(not all(r["checks"].values()) for r in results.values()))


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2]), sys.argv[3:]))
