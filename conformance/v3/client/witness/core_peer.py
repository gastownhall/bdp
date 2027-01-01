"""Compile a small installed Core from the public schema. No product fixture import."""

from copy import deepcopy
from uuid import uuid4
from .contract import paired


from .generated import Case, JSON, compact, token
from .loopback import Scope, read_arguments, json_query
from .playtest_812 import cases, population
from .rc8_exits import problem
from .reflected import MODEL


from .catalog import catalog, pin, record


def resource(key, body, rev="r7", kind="Note"):
    return dict(id=dict(id=key, rev=rev), type=kind, body=body)


def vectors(seed):
    from .modifiers import modifiers

    yield from modifiers()
    # Each refusal-only installation has a paired, permitted operation.
    for profile in (
        "disabled",
        "not-only",
        "compare-only",
        "type-only",
        "no-compare",
        "no-select",
        "compare-refusal",
        "select-refusal",
        "outside-refused",
    ):
        for prefix in ([], ["core"]):
            yield Case(
                "control." + ".".join(prefix + [profile]),
                JSON + prefix + ["list"],
                "sys/packages/core/list",
                value=[],
                profile=profile,
            )
    for prefix in ([], ["core"]):
        yield Case(
            "control." + ".".join(prefix + ["show"]),
            JSON + prefix + ["show", "item"],
            "sys/packages/core/show" if prefix else "item",
            {"target": {"id": "item"}},
            dict(id="item", type="Note", body=dict(title="A", count=43, extra=True)),
            method="POST" if prefix else "GET",
            profile="select-refusal",
        )
        for profile in ("membership-changed", "modifiers"):
            yield Case(
                "control." + ".".join(prefix + [profile]),
                JSON
                + prefix
                + ["delete", "item"]
                + (["--if-revision", "r7"] if profile == "modifiers" else []),
                "sys/packages/core/delete",
                {
                    "target": {"id": "item"},
                    "dryRun": True,
                    **({"ifRevision": "r7"} if profile == "modifiers" else {}),
                },
                profile=profile,
            )
    opaque = "proof+/=" + token(seed, "guard")
    for name, row in cases(opaque).items():
        req = (row["requests"] or [{}])[0]
        method = req.get("method", "POST")
        verb = req.get("operation")
        target = (
            (("actions/" if name.startswith("call.") else "sys/packages/core/") + verb)
            if verb
            else ""
        )
        args = req.get("arguments", {})
        query = {k: [v] for k, v in req.get("query", {}).items()}
        if method == "GET":
            target = "item" if verb == "show" else "-/list"
            if "select" in args:
                query["select"] = [compact(args["select"])]
        c = Case(
            "core-vector." + name,
            JSON + row["argv"],
            target,
            args,
            row["result"],
            row["exit"],
            req.get("status", 200),
            method=method,
            query=query,
            profile=row["profile"],
            diagnostics=row.get("diagnostics", []),
        )
        yield c


def lifecycle():
    yield Case(
        "read.whole",
        JSON + ["show", "item"],
        "item",
        value=dict(id="item", type="Note", body=dict(title="A", count=43, extra=True)),
        method="GET",
        profile="writes",
    )
    yield Case(
        "read.list",
        JSON + ["list"],
        "sys/packages/core/list",
        value=[dict(id="item", type="Note", body=dict(title="A", count=43, extra=True))],
        profile="writes",
    )
    base = dict(target=dict(id="item"))
    for suffix, guard, status in [("edit", "r7", 200), ("stale", "r7", 412)]:
        yield Case(
            "write." + suffix,
            JSON
            + ["update", "item", "--if-revision", guard, "--replace-properties", '{"count":0}'],
            "sys/packages/core/update",
            dict(base, body=dict(kind="replace", value={"count": 0}), ifRevision=guard),
            exit=0 if status == 200 else 4,
            status=status,
            profile="writes",
        )
    for suffix, dry, guard, status in [
        ("preview", True, "r8", 200),
        ("stale-delete", False, "r7", 412),
        ("commit", False, "r8", 200),
    ]:
        yield Case(
            "write." + suffix,
            JSON + ["delete", "item", "--if-revision", guard, "--dry-run=" + compact(dry)],
            "sys/packages/core/delete",
            dict(base, dryRun=dry, ifRevision=guard),
            exit=0 if status == 200 else 4,
            status=status,
            profile="writes",
        )


def types(profile):
    names = ["Note"]
    if profile in ("declared", "intrinsic-declared", "type-only"):
        names = [
            "Base",
            "review/Note",
            "Reply",
            "Detail",
            "Text",
            "Bug",
            "review/Note/Other",
            "other/opaque/17",
        ]
    rows = []
    for i, name in enumerate(names):
        props = {
            "Base": {"active": "bool"},
            "review/Note": {
                "count": "number",
                "priority": "number",
                "limit": "integer",
                "team-id": "number",
                "teamId": "number",
            },
            "Text": {"count": "string"},
        }.get(name, {})
        body = dict(
            memberName=name,
            definition=dict(id="definitions/n", rev="v1"),
            packageAuthority="urn:example:a",
            bodySchema=dict(
                kind="record",
                additionalProperties=dict(kind="any"),
                properties=[
                    dict(name=k, type=dict(kind="scalar", of=v), required=False)
                    for k, v in props.items()
                ],
            ),
            supertypes=(
                [dict(authority="urn:example:a", memberName=n) for n in reversed(names[:i])]
                if 1 <= i <= 3
                else []
            ),
        )
        if profile == "hint" and name == "Note":
            body["bodySchema"]["properties"] = [
                dict(name="count", required=False, type=dict(kind="scalar", of="number"))
            ]
        for prop in body["bodySchema"]["properties"]:
            if prop["name"] == "priority" or profile == "hint":
                flag, op = ("count", "eq") if profile == "hint" else ("priority-at-least", "ge")
                prop["metadata"] = {
                    "extern.cli": {"filters": [dict(flag=flag, arm="compare", op=op)]}
                }
        if body["supertypes"]:
            body["refines"] = dict(kind="type-ref", id=body["supertypes"][0])
        rows.append(
            dict(
                type="BeadType",
                id=dict(id="opaque/17" if i == 1 else "types/" + name, rev="v1"),
                authority=MODEL,
                storageClass="intrinsic",
                body=body,
            )
        )
    return rows


class Core(Scope):
    def __init__(self, mount, version, seed):
        super().__init__("core", [catalog(version)["sys/packages/core/list"]], mount, version)
        self.opaque = "proof+/=" + token(seed, "guard")
        self.state = {"item": resource("item", dict(title="A", count=43, extra=True))}
        self.packages = []
        self.documents = []
        self.capabilities = deepcopy(self.capabilities)
        self.capabilities["intrinsics"]["show"] = {"expand": True}

    def prepare(self, c):
        profile = c.profile
        self.types = []
        self.operations = []
        self.packages = []
        self.documents = []
        self.version = self.default
        if profile != "writes":
            self.state = {"item": resource("item", dict(title="A", count=43, extra=True))}
        if profile == "transfer":
            self.state = {}
        if profile == "modifiers":
            self.state["item"]["metadata"] = {"a/b": 1}
        if profile in ("unguarded", "membership-changed", "guard"):
            self.state["child"] = resource("child", {})
        if profile.startswith("intrinsic"):
            self.install_types(profile)
            return
        for op in deepcopy(list(catalog(self.default).values())):
            if op["type"] in ("Package", "PackageDefinition"):
                op.update(
                    createdAt="2026-01-01T00:00:00Z",
                    provenance=dict(
                        committedAt="2026-01-01T00:00:00Z",
                        principals=[],
                        inception="create",
                        creation=dict(committedAt="2026-01-01T00:00:00Z", principals=[]),
                    ),
                )
                (self.packages if op["type"] == "Package" else self.documents).append(op)
                continue
            if op["type"] == "BeadType":
                self.types.append(op)
                continue
            verb = op["body"]["memberName"]
            if c.name.startswith("core-vector.call.") and verb in ("show", "list"):
                op["id"]["id"] = "actions/" + verb
            b = op["body"]
            if verb == "list" and profile not in (
                "writes",
                "modifiers",
                "allocate",
                "guard",
                "unguarded",
                "membership-changed",
            ):
                conditions = {
                    "disabled": [],
                    "no-compare": ["has"],
                    "not-only": ["not"],
                    "type-only": ["is-type"],
                    "compare-only": ["compare"],
                }.get(profile, ["compare", "not", "is-type"])
                limits = dict(
                    conditions=conditions,
                    sort=False,
                    selector=profile in ("select", "select-refusal", "ordered"),
                )
                if profile.startswith("outside"):
                    limits["filterFields"] = [["body", "title"]]
                b.update(limitsFor="0.2.3", limits=limits)
            if profile == "hint" and verb == "list":
                where = next(x for x in b["signature"]["parameters"] if x["name"] == "where")
                where["metadata"] = {"extern.cli": {"filters": {"from": "n/Note"}}}
            if verb == "delete":
                b["limits"]["ifAffected"] = profile in ("guard", "membership-changed")
            self.operations.append(pin(op))
        self.install_types(profile)
        for pkg in self.packages:
            if pkg["body"]["name"] == "core":
                for op in self.operations:
                    pkg["body"]["members"][op["body"]["memberName"]] = dict(id=op["id"]["id"])

                if c.name.startswith("core-vector.call."):
                    # Provenance is stamped after the revision is computed.
                    raw = {k: v for k, v in pkg.items() if k not in ("createdAt", "provenance")}
                    pin(raw)

    def install_types(self, profile):
        if profile not in ("declared", "intrinsic-declared", "type-only", "hint"):
            return
        entries = types(profile)
        authority = "urn:example:a"
        members = {row["body"]["memberName"]: dict(id=row["id"]["id"]) for row in entries}
        document = record(
            "definitions/n",
            "PackageDefinition",
            dict(
                packageAuthority=authority,
                document="---\nname: n\nversion: 1.0.0\n---\nFixture declarations.\n",
            ),
        )
        self.documents.append(paired(document, self.default))
        for row in entries:
            row["body"]["definition"] = document["id"]
            self.types.append(paired(pin(row), self.default))
        for name in ("n", "second"):
            package = record(
                "bindings/" + name,
                "Package",
                dict(
                    name=name,
                    definition=document["id"],
                    version="1.0.0",
                    imports={},
                    members=members,
                    packageAuthority=authority,
                ),
            )
            self.packages.append(paired(package, self.default))

    def route(self, route, event):
        if self.case.profile == "transfer" and route in ("-/export", "-/import"):
            from .transfer import REPORT, data
            from .loopback import parse

            event["application"] = True
            if route == "-/export":
                event["jsonl"] = True
                return 200, [parse(line) for line in data(self.origin).splitlines()]
            return 200, REPORT
        if (
            event["method"] == "GET"
            and route in ("item", "-/list")
            and "includeSystem" not in event["query"]
        ):
            event["application"] = True
            json_query(event["query"])
            return self.answer("show" if route == "item" else "list", {}, True)
        if event["method"] == "GET" and route.endswith("/-/call"):
            event["application"] = True
            for op in self.operations:
                if route != op["id"]["id"] + "/-/call":
                    continue
                name = op["body"]["memberName"]
                if not op["body"].get("safe") or name not in ("show", "list"):
                    raise ValueError("unsafe GET")
                args = read_arguments(event["query"])
                status, reply = self.answer(name, args, False)
                event["correlation"] = reply["callId"]
                return status, reply["outcome"]
            raise ValueError("unknown read")
        if event["method"] == "POST" and route.endswith("/-/call"):
            event["application"] = True
            for op in self.operations:
                if route == op["id"]["id"] + "/-/call":
                    return self.answer(
                        op["body"]["memberName"], event["body"].get("arguments", {}), False
                    )
            return 404, problem(404, "resource-not-found", "after-state-change")
        return super().route(route, event)

    def answer(self, verb, args, direct):
        c = self.case
        err = None
        value = deepcopy(c.value)
        effects = []
        if verb in ("delete", "update"):
            current = self.state["item"]["id"]["rev"]
            if args.get("ifRevision", current) != current:
                err = (412, "revision-mismatch")
            elif verb == "update":
                if c.profile == "modifiers":
                    from .modifiers import apply

                    try:
                        value = apply(self.state["item"], args)
                        self.state["item"] = value
                        effects = ["item"]
                    except (AttributeError, ValueError, KeyError, TypeError):
                        err = (400, "invalid-parameter")
                elif args.get("body", {}).get("kind") != "replace":
                    err = (400, "invalid-parameter")
                else:
                    value = resource("item", args["body"]["value"], "r8")
                    self.state["item"] = value
                    effects = ["item"]
            else:
                dry = args.get("dryRun", False)
                cascade = c.profile != "writes"
                ids = ["item", "child"] if cascade else ["item"]
                if not dry and cascade and args.get("cascade") != True:
                    err = (409, "referential-integrity")
                elif (
                    not dry
                    and cascade
                    and (c.profile == "membership-changed" or args.get("ifAffected") != self.opaque)
                ):
                    err = (412, "precondition-failed")
                else:
                    value = dict(
                        dryRun=dry, cascadeRequired=cascade, affected=[dict(id=i) for i in ids]
                    )
                    if dry and c.profile in ("guard", "membership-changed"):
                        value["affectedToken"] = self.opaque
                    if not dry:
                        for ref in value["affected"]:
                            ref["rev"] = "r9-" + ref["id"]
                            self.state[ref["id"]] = dict(
                                resource(ref["id"], None, ref["rev"]), retired=True
                            )
                        effects = ids
        elif verb == "create":
            requested = args.get("requestedId", {})
            key = requested.get("value", "assigned") + (
                "X" if requested.get("kind") == "prefix" else ""
            )
            value = resource(key, args.get("body", {}), "r1")
            if "metadata" in args:
                value["metadata"] = args["metadata"]
            self.state[key] = value
            effects = [key]
        elif not c.name.startswith("control.") and c.profile in (
            "select-refusal",
            "compare-refusal",
        ):
            err = (403, "forbidden")
        elif not c.name.startswith("control.") and c.profile == "outside-refused":
            err = (422, "limit-exceeded")
        elif value is None:
            err = (400, "invalid-parameter")
        else:
            source = {x["id"]: x for x in population()}
            if c.profile in ("declared", "intrinsic-declared", "type-only"):
                source = {
                    k: dict(id=k, type=t, authority="urn:example:a", body=b)
                    for k, t, b in [
                        (
                            "note",
                            "review/Note",
                            {"count": 43, "priority": 2, "active": False, "team-id": 3, "limit": 8},
                        ),
                        ("reply", "Reply", {"count": 43, "priority": 1, "active": True}),
                        (
                            "detail",
                            "Detail",
                            {"count": 42, "priority": 1, "active": False, "extra": 9},
                        ),
                        ("text", "Text", {"count": "43"}),
                        ("bug", "Bug", {}),
                    ]
                }
            if c.profile == "adhoc":
                source = {
                    k: dict(id=k, type=t, body=dict(count=43))
                    for k, t in (("draft", "draft"), ("child", "draft/sub"), ("drafts", "drafts"))
                }

            def project(item):
                if isinstance(item, str):
                    item = source.get(item, dict(id=item, body={"count": 43}))
                return dict(item, id=dict(id=item["id"], rev="r7"), type=item.get("type", "Note"))

            value = list(map(project, value)) if isinstance(value, list) else project(value)
        if err:
            p = problem(*err, "after-state-change" if err[0] in (403, 409, 412) else "never")
            if direct:
                return err[0], p
            outcome = dict(kind="fault", problem=p)
        else:
            if direct:
                return 200, value
            outcome = dict(kind="success", value=value)
        correlation = str(uuid4())
        reply = dict(callId=correlation, cause=correlation, outcome=outcome)
        if effects:
            self.effects.extend(effects)
            reply["transaction"] = "tx" + str(len(self.effects))
        return err[0] if err else 200, reply
