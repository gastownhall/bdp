"""Independent offline controls for the optional C0 typed write lane."""

import json
import unittest
from copy import deepcopy

import candidate_upsert as u
from beads import Intrinsic


def http(body, status=200):
    return dict(status=status, media="application/json", body=body)


def problem(status, code):
    return dict(
        status=status,
        media="application/problem+json",
        body=dict(
            status=status,
            code=code,
            type="tag:bdp.dev,2026:problem/" + code,
            title=code,
            retry="never",
        ),
    )


def reply(value):
    return http(dict(callId="call", cause="cause", outcome=dict(kind="success", value=value)))


class Fixture:
    root = "http://127.0.0.1:47139/test/"

    def __init__(self, versioned):
        self.owners, _ = u.profile()
        self.versioned = versioned
        self.posts = []
        self.initial = {}
        self.live = {}
        self.deleted = set()
        self.data = dict(
            root=self.root, providerSha256="a" * 64, adapter="pg" if versioned else "bd"
        )
        scope = dict(
            idModel="permanent" if versioned else "reusable",
            revisionModel="versioned" if versioned else "unversioned",
            storageClasses=["durable"],
        )
        self.discovery = {
            Intrinsic.ROOT: dict(
                version=u.VERSION, links=dict(serviceMeta=self.root + "-/capabilities")
            ),
            Intrinsic.CAPABILITIES: dict(
                scope=scope, basis=dict(show={}, list={}, call={}, operations={}, types={})
            ),
            Intrinsic.TYPES: [],
            Intrinsic.OPERATIONS: [],
        }

        def member(pkg, name, **extra):
            path = f"sys/packages/{pkg}/{name}"
            op = pkg == "core"
            row = dict(
                id=dict(id=path),
                authority=self.owners["model"],
                type="Operation" if op else "BeadType",
                body=dict(memberName=name, packageAuthority=self.owners[pkg], **extra),
            )
            self.discovery[Intrinsic.OPERATIONS if op else Intrinsic.TYPES].append(row)
            self.discovery[path] = row

        member("issue", "Task")
        member("memory", "Memory")
        for op, names in [
            ("create", "type body metadata requestedId"),
            ("update", "target type body metadata ifAbsent ifRevision upsert precondition"),
            ("delete", "target cascade dryRun"),
        ]:
            member(
                "core",
                op,
                limitsFor="0.2.3",
                signature=dict(parameters=[dict(name=n) for n in names.split()], success={}),
            )

    def __call__(self, path, args=None, revision=None, **context):
        if args is None and path in self.discovery:
            return http(deepcopy(self.discovery[path]))
        if args is None:
            if revision:
                assert revision == "initial"
                return http(self.initial[path])
            if path in self.live:
                return http(self.live[path])
            if self.versioned and path in self.deleted:
                r = problem(410, "resource-erased")
                r["body"]["revision"] = "tomb"
                return r
            return problem(404, "resource-not-found")
        self.posts.append(deepcopy(args))
        if path.endswith("/create"):
            rid = args["requestedId"]["value"]
            pkg, member = args["type"].split("/")
            row = dict(
                id={"id": rid},
                type=member,
                authority=self.owners[pkg],
                body=args["body"],
                metadata=args["metadata"],
            )
            if self.versioned:
                row["id"]["rev"] = "initial"
                row["provenance"] = dict(inception="create")
            self.live[rid] = self.initial[rid] = row
            return reply(row)
        rid = args["target"]["id"]
        if path.endswith("/delete"):
            assert args["dryRun"] is False and args["cascade"] is False
            self.live.pop(rid)
            self.deleted.add(rid)
            ref = dict(id=rid)
            if self.versioned:
                ref["rev"] = "tomb"
            return reply(dict(affected=[ref], cascadeRequired=False, dryRun=False))
        assert path.endswith("/update")
        if args.get("ifAbsent") and (
            not args.get("upsert") or "ifRevision" in args or "precondition" in args
        ):
            return problem(400, "invalid-parameter")
        if rid in self.live and args.get("ifAbsent"):
            return http(
                dict(
                    callId="call",
                    cause="cause",
                    outcome=dict(kind="fault", problem=problem(412, "precondition-failed")["body"]),
                ),
                412,
            )
        if rid not in self.live and (
            "type" not in args or any(args[k]["kind"] == "jsonpatch" for k in ("body", "metadata"))
        ):
            return problem(400, "invalid-parameter")
        prev = self.live.get(rid, {})
        if "type" in args:
            pkg, member = args["type"].split("/")
            authority = self.owners[pkg]
        else:
            member, authority = prev["type"], prev["authority"]
        row = dict(id=dict(id=rid), type=member, authority=authority)
        for field in ("body", "metadata"):
            edit = args[field]
            row[field] = dict(prev.get(field, {}))
            if edit["kind"] == "merge":
                row[field].update(edit["value"])
            else:
                (op,) = edit["operations"]
                row[field][op["path"][1:]] = op["value"]
        if self.versioned:
            row["id"]["rev"] = "new"
            row["provenance"] = dict(inception="revive" if rid in self.deleted else "create")
            if prev or rid in self.deleted:
                row["provenance"]["previousRevision"] = "initial" if prev else "tomb"
        self.live[rid] = row
        return reply(row)


class Upserts(unittest.TestCase):
    def capture(self, versioned=True):
        f = Fixture(versioned)
        result = u.run(f.data, f)
        self.assertEqual(result["failures"], {})
        self.assertEqual(result["passed"], 52)
        # Round-trip to avoid aliasing between different observations.
        data = json.loads(json.dumps(f.data))
        self.assertEqual(result, u.run(data))
        return data

    def test_selection_and_replay(self):
        for versioned in (False, True):
            data = self.capture(versioned)
            self.assertEqual(
                data["corpus"], "c8fee7114d1f48a94716dd922bac38d0ee073a54632f91e2f4ea8460353660b5"
            )
            traces = list(data["observations"].values())
            self.assertEqual(len(traces), 52)
            self.assertEqual(sum("pin" in t for t in traces), 34 if versioned else 0)
            self.assertEqual(sum("retire" in t for t in traces), 18)

    def test_discovery_before_posts_and_on_replay(self):
        saved = self.capture()
        for key, change in [
            (Intrinsic.ROOT, lambda r: r.update(version="0.2.3")),
            (
                Intrinsic.ROOT,
                lambda r: r["links"].update(serviceMeta="http://127.0.0.1:2/-/capabilities"),
            ),
            (Intrinsic.CAPABILITIES, lambda r: r["basis"].pop("call")),
            (Intrinsic.CAPABILITIES, lambda r: r["basis"].pop("types")),
            (Intrinsic.CAPABILITIES, lambda r: r["scope"].update(idModel="reusable")),
            (Intrinsic.TYPES, lambda r: r.pop()),
            (Intrinsic.TYPES, lambda r: r.append(r[0])),
            ("sys/packages/issue/Task", lambda r: r.update(authority="wrong")),
            ("sys/packages/memory/Memory", lambda r: r["body"].update(packageAuthority="wrong")),
            (Intrinsic.OPERATIONS, lambda r: r.append(r[0])),
            ("sys/packages/core/update", lambda r: r["body"].update(limits={"ifAbsent": False})),
            ("sys/packages/core/update", lambda r: r["body"].update(limitsFor="other")),
            ("sys/packages/core/update", lambda r: r["body"]["signature"]["parameters"].pop()),
        ]:
            with self.subTest(key=key, change=change):
                f = Fixture(True)
                change(f.discovery[key])
                with self.assertRaises(ValueError):
                    u.run(f.data, f)
                self.assertFalse(f.posts)
                altered = deepcopy(saved)
                path = ("route:" if isinstance(key, Intrinsic) else "id:") + str(key)
                change(altered["discovery"][path]["body"])
                with self.assertRaises(ValueError):
                    u.run(altered)

    def test_point_disagreement_and_reused_write_key(self):
        f = Fixture(True)
        path = "sys/packages/core/update"
        f.discovery[path] = deepcopy(f.discovery[path])
        f.discovery[path]["body"]["limits"] = {}
        with self.assertRaisesRegex(ValueError, "descriptor mismatch"):
            u.run(f.data, f)
        self.assertFalse(f.posts)
        data = self.capture()
        trace = data["observations"]["memory-deleted-create"]
        key = trace["seed"]["request"]["context"]["idempotencyKey"]
        trace["upsert"]["request"]["context"]["idempotencyKey"] = key
        self.assertEqual(list(u.run(data)["failures"]), ["memory-deleted-create"])

    def test_revival_cannot_agree_with_a_wrong_receipt(self):
        original = self.capture()
        for field, wrong in (("inception", "create"), ("previousRevision", "initial")):
            data = deepcopy(original)
            trace = data["observations"]["issue-deleted-create"]
            for obj in (
                trace["after"]["response"]["body"],
                trace["upsert"]["response"]["body"]["outcome"]["value"],
            ):
                obj["provenance"][field] = wrong
            self.assertEqual(list(u.run(data)["failures"]), ["issue-deleted-create"])

    def test_inventory_lock(self):
        original = self.capture(False)
        for change in [
            lambda d: d.update(corpus="wrong"),
            lambda d: d["observations"].popitem(),
            lambda d: d["observations"].update(extra={}),
            lambda d: d["discovery"].popitem(),
        ]:
            altered = deepcopy(original)
            change(altered)
            with self.assertRaises((KeyError, ValueError)):
                u.run(altered)

    def test_effects_and_refusals(self):
        original = self.capture()

        def drift(t):
            for obj in [
                t["after"]["response"]["body"],
                t["upsert"]["response"]["body"]["outcome"]["value"],
            ]:
                obj["metadata"]["old"] = "yes"

        for case, change in [
            ("issue-deleted-create", drift),
            ("memory-deleted-create", lambda t: t["pin"]["response"]["body"]["metadata"].clear()),
            ("issue-deleted-create", lambda t: t["retire"]["request"]["arguments"].pop("dryRun")),
            (
                "issue-live-occupied",
                lambda t: t["after"]["response"]["body"]["body"].update(title="changed"),
            ),
            ("memory-live-occupied", lambda t: t["upsert"]["response"].update(status=409)),
            ("issue-fresh-empty", lambda t: t["upsert"]["response"]["body"].update(callId="late")),
            ("issue-fresh-create", lambda t: t.pop("after")),
            (
                "memory-live-false",
                lambda t: t["upsert"]["response"]["body"]["outcome"]["value"]["metadata"].clear(),
            ),
            ("memory-live-body", lambda t: t["upsert"]["request"]["context"].update(provenance={})),
        ]:
            data = deepcopy(original)
            change(data["observations"][case])
            self.assertEqual(list(u.run(data)["failures"]), [case])
