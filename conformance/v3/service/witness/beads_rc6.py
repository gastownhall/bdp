"""Independent disposable Beads profiles. Grade RC6 discovery by GET only."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from .five import disposable
from .frozen import canonical, digest
from .population import walk
from .rc6_reads import run as verify
from .service_cases import decode, require
from .service_smoke import launch
from .set1_protocol import exchange, protocol
from .set1_stdlib import FOUR_KEYS, binding_refused
from .set1_trial import MODEL_RENAME

BEADS = "c662cee7f8adaa2e85f1d045aca5ac7d91882033"
SHA = "fb5555d08a909f1fbc059309332a1536ad0c0775963e4d4ce504ea63848a886f"
GET_ONLY = "6c5a96af180730dfc83c2646cc6844137bd3215d69c9717bbc99a32dd2466f1d"
BUILDS = {
    SHA: BEADS,
    GET_ONLY: "5092e27c581980be18b003d4eadafcc3e9e83bfb",
}
CORE = {k for k in FOUR_KEYS if k.startswith("core/")}
PROFILES = {"five": CORE, "nine": FOUR_KEYS, "empty": set()}


def population(keys, task_ids):
    return sorted(["sys/capabilities", *("sys/packages/" + k for k in keys), *task_ids])


def probe(port, profile, authority, ops, defs):
    keys = PROFILES[profile]
    checks = {}
    observed = {}

    def check(name, ok):
        require(name not in checks, "duplicate check")
        checks[name] = bool(ok)

    def read(path, args=None, base="/"):
        s, _, raw = exchange(
            port,
            path,
            None if args is None else canonical({"arguments": args}),
            base=base,
        )
        return s, decode(raw)

    def valid(ref, v):
        return Draft202012Validator({"$defs": defs, "$ref": ref}).is_valid(v)

    paths = {}
    for base in ("/", "/v-bdp/"):
        s, root = read("", base=base)
        check(base + "root", s == 200 and root["version"] == "0.2.3")
        s, caps = read("sys/capabilities", base=base)
        observed[base + "capabilityFields"] = sorted(caps["body"])
        if keys:
            check(base + "wire", root["revision"] == authority["core"]["rev"])
            check(
                base + "capabilities",
                s == 200
                and valid("#/$defs/core.Capabilities", caps["body"])
                and {"operations", "types", "show", "list", "call"}
                <= caps["body"]["basis"].keys(),
            )
        for kind in ("types", "operations"):
            label = base + kind
            s, items = read("-/" + kind, base=base)
            require(s == 200 and isinstance(items, list), label)
            observed[label] = sorted(r["id"]["id"] for r in items)
            want = (
                sorted("sys/packages/" + k for k in keys)
                if kind == "operations"
                else []
            )
            check(label + ".inventory", observed[label] == want)
            code, media, data = exchange(
                port, "-/" + kind, base=base, accept="application/jsonl"
            )
            check(
                label + ".lines",
                code == 200
                and media == "application/jsonl"
                and (data.endswith(b"\n") if items else data == b"")
                and canonical([decode(line) for line in data.splitlines()])
                == canonical(items),
            )
            for item in items:
                ident = item["id"]["id"]
                code, point = read(ident, base=base)
                check(
                    label + "." + ident + ".get",
                    code == 200 and canonical(item) == canonical(point),
                )
                if kind == "operations" and base == "/":
                    key = ident.removeprefix("sys/packages/")
                    require(key in keys, key)
                    body = item["body"]
                    check(
                        key + ".definition",
                        item["authority"] == authority["model"]
                        and item["type"] == "Operation"
                        and valid("#/$defs/model.Operation", body),
                    )
                    check(
                        key + ".identity",
                        body["packageAuthority"] == ops[key]["packageAuthority"]
                        and body["memberName"] == ops[key]["memberName"],
                    )
                    args = defs[ops[key]["arguments"].split("/")[-1]]
                    check(
                        key + ".signature",
                        [
                            (i["name"], i.get("required", False))
                            for i in body["signature"]["parameters"]
                        ]
                        == [
                            (n, n in args.get("required", []))
                            for n in args["properties"]
                        ],
                    )
                    paths[key] = ident

    result = {"checks": checks, "observed": observed}
    if not keys:
        result["coverage"] = "legacy empty collection control only"
        return result
    rows = protocol(port, expected_ids=population(keys, []))
    for row in rows:
        check("protocol." + row["case"], row["passed"])
        if not row["passed"]:
            observed[row["case"]] = row

    def call(key, args):
        return read(paths[key] + "/-/call", args)

    def success(label, key, args):
        s, body = call(key, args)
        outcome = body.get("outcome", {})
        val = outcome.get("value")
        check(
            label + ".reply",
            s == 200
            and outcome.get("kind") == "success"
            and valid(ops[key]["success"], val),
        )
        return val

    ids = []
    condition = {"kind": "is-type", "type": {"type": "issue/task"}, "match": "exact"}

    def sample(stage):
        want = population(keys, ids)
        allrows = walk(read)
        check(stage + ".intrinsic", [r["id"]["id"] for r in allrows] == want)
        check(
            stage + ".classes",
            sorted(r["id"]["id"] for r in allrows if r["storageClass"] == "intrinsic")
            == population(keys, []),
        )
        for typed in (False, True):
            name = stage + (".tasks" if typed else ".all")
            expected = sorted(ids) if typed else want
            ls = success(
                name + ".list", "core/list", {"where": [condition]} if typed else {}
            )
            check(name + ".list", sorted(r["id"]["id"] for r in ls) == expected)
            if profile == "nine":
                predicate = (
                    {"kind": "cond", "condition": condition}
                    if typed
                    else {"kind": "all", "of": []}
                )
                q = success(name + ".query", "stdlib/query", {"where": predicate})
                count = success(
                    name + ".count",
                    "stdlib/count",
                    {"where": predicate} if typed else {},
                )
                check(name + ".query", sorted(r["id"]["id"] for r in q) == expected)
                check(name + ".count", type(count) is int and count == len(expected))
                observed[name] = {"expectedIDs": expected, "count": count}
                if stage == "one" and not typed:
                    result["originalAssertion"] = {
                        "case": "stdlib/count.hit",
                        "expected": 1,
                        "observed": count,
                        "passed": count == 1,
                    }

    sample("zero")
    for idx, slug in enumerate(["demo-abc", "demo-xyz"]):
        label = ["one", "two"][idx]
        title = ["marigold", "violet"][idx]
        seed = success(
            label + ".create",
            "core/create",
            {
                "type": "issue/task",
                "requestedId": {"kind": "exact", "value": slug},
                "body": {"title": title, "priority": 2, "status": "open"},
            },
        )
        ids.append(slug)
        status, row = read(slug)
        check(
            label + ".show",
            status == 200
            and row["body"]["title"] == title
            and seed["id"]["id"] == slug,
        )
        sample(label)
    ident = ids[0]
    ref = {"id": ident}
    if profile == "nine":
        for k, a in [
            ("query", {"where": {"kind": "all", "of": []}}),
            ("count", {}),
            ("graph", {"roots": [ref]}),
            ("search", {"text": "marigold"}),
        ]:
            for v, scope in [("null", None), ("foreign", "https://foreign.invalid")]:
                check(
                    k + "." + v,
                    binding_refused(*call("stdlib/" + k, {**a, "scope": scope})),
                )
        hits = success("search", "stdlib/search", {"text": "marigold"})
        check("search.hit", [h["resource"]["id"] for h in hits] == [ident])
        graph = success("graph", "stdlib/graph", {"roots": [ref]})
        check(
            "graph.hit",
            graph["edges"] == []
            and [n["resource"]["id"] for n in graph["nodes"]] == [ident],
        )
    success(
        "edit",
        "core/update",
        {"target": ref, "body": {"kind": "merge", "value": {"title": "iris"}}},
    )
    before = read(ident)
    check("edit.effect", before[0] == 200 and before[1]["body"]["title"] == "iris")
    s, b = call(
        "core/update",
        {
            "target": ref,
            "body": {"kind": "merge", "value": {"title": "never"}},
            "ifRevision": "unsupported",
        },
    )
    check(
        "guard",
        s == 501
        and b.get("code") == "capability-not-supported"
        and "outcome" not in b
        and read(ident) == before,
    )
    for preview in (True, False):
        label = "preview" if preview else "commit"
        reply = success(
            label, "core/delete", {"target": ref, "dryRun": preview, "cascade": False}
        )
        check(
            label + ".receipt",
            reply["dryRun"] is preview
            and [r["id"] for r in reply["affected"]] == [ident],
        )
        check(
            label + ".effect",
            read(ident) == before if preview else read(ident)[0] == 404,
        )
    ids.pop(0)
    sample("after-delete")
    return result


def run(binary, folder):
    sha = digest(Path(binary).read_bytes())
    require(sha in BUILDS, "binary drift")
    report = verify(folder)
    require(report["manifest"] == MODEL_RENAME, "wrong build")
    args = [
        decode((folder / "manifest.json").read_bytes())["authorities"],
        decode((folder / "operations.json").read_bytes()),
        decode((folder / "set1.schema.json").read_bytes())["$defs"],
    ]
    out = {
        "binary": sha,
        "beads": BUILDS[sha],
        "source": report["source"],
        "wire": report["wireAuthority"],
        "manifest": report["manifest"],
        "runs": {},
    }
    for profile in ("empty", "five", "nine"):
        with disposable(binary) as (stack, root, env, port):
            if profile != "five":
                flags = (
                    {"BD_EXPERIMENTAL_STDLIB_READS": "1"}
                    if profile == "nine"
                    else {"BD_EXPERIMENTAL_CORE_WRITES": ""}
                )
                port = stack.enter_context(
                    launch(
                        [binary, "serve", "--protocol", "bdp", "--addr"],
                        root / "service",
                        env | flags,
                    )
                )
            out["runs"][profile] = probe(port, profile, *args)
    print(json.dumps(out, indent=2))
    return int(
        any(
            not all(r["checks"].values())
            # Only the historical replay retains its task-only count verdict.
            or (sha == SHA and not r.get("originalAssertion", {}).get("passed", True))
            for r in out["runs"].values()
        )
    )


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2])))
