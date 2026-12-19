"""Independent RC7 stimuli and expectations. No implementation or generated oracle."""

import json
from copy import deepcopy

PIN = "722d28ee481657aa153a4b4e9b8445c3d5042317"
SOURCES = {
    "protocol.lumen.md": (
        "9c0ad5f6761a27d82bcae70a886a4b4ee8101e325d09d41c486c3746fcb339a7",
        [
            "http-metadata-fields",
            "http-output-mode",
            "discovery-media",
            "capabilities-presence-means-support",
            "types-installed",
            "operations-installed",
            "reply-outcome-from-signature",
            "call-stream-retry",
            "call-create-retry",
            "call-stream-settlement",
            "call-format-selection",
            "call-sequence-signature",
        ],
    ),
    "packages/core/wire.lumen.md": (
        "5426cd85fe54646a12c71ffbd641b1565c73bdb246c240d2a798d6778e17d946",
        [
            "service-metadata",
            "service-metadata-binding",
            "service-metadata-cli",
            "service-output-mode",
        ],
    ),
    "packages/model/model.lumen.md": (
        "b4cd67379522f309796b9cf976d585cf69bd2fee98cb9797c6808b331b3f015b",
        [
            "parameter-default",
            "signature-binding",
            "signature-transfer",
            "signature-sequences",
        ],
    ),
    "packages/model/values.lumen.md": (
        "a4737bb792c951ad9be0f2fd53832ea73f69a7cd9e9116caff2930b2d5e4f70f",
        ["TransferFormat"],
    ),
}
MEDIA = {
    "json": "application/json",
    "jsonl": "application/jsonl",
    "sse": "text/event-stream",
    "markdown": "text/markdown",
}
HTTP = ["http-metadata-fields", "service-metadata-binding"]
CLI = HTTP + ["service-metadata-cli"]
DEFAULT = ["parameter-default", "signature-binding"]
FORMAT = [
    "http-output-mode",
    "service-output-mode",
    "signature-transfer",
    "TransferFormat",
    "call-format-selection",
]
RETRY = ["call-stream-retry", "call-create-retry"]
CALL = "actions/42/-/call"
SHOW = "notes/a"
PREFIX = "BDP-Meta-"


def dumps(obj):
    return json.dumps(obj, ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def param(name, kind="string", flag=None, **kw):
    t = {"kind": "scalar", "of": kind} if isinstance(kind, str) else kind
    if flag:
        kw["metadata"] = {"extern.cli": {"flag": flag}}
    return dict(name=name, type=t, **kw)


def literals(*values):
    return {
        "kind": "union",
        "options": [{"kind": "literal", "value": v} for v in values],
    }


REQUEST = [
    param("workspaceId", flag="workspace", required=True, about="Choose workspace"),
    param("trace", "bool", "trace", default=True, about="Record trace"),
    param("budget", "integer", "budget", required=True, default=10),
    param("label", flag="label", default="label"),
    param("tone", literals("red", "blue", None), "tone", default="red"),
    param("scale", "number", "scale"),
    param("nil", literals("on", None), default=None),
]
REPLY = [param("traceId", required=True)]
ARGS = [param("limit", "integer", "limit", default=2, required=True), param("metadata")]
FIXTURE = {
    "requestMetadata": REQUEST,
    "replyMetadata": REPLY,
    "parameters": ARGS,
    "result": "seq<integer>",
    "failure": "string",
    "idempotency": True,
}
BASE = {"workspaceId": "engineering"}
EFFECTIVE = dict(BASE, trace=True, budget=10, label="label", tone="red", nil=None)
EXPLICIT = dict(BASE, trace=False, budget=0, label="", tone=None)
UNKNOWN = {"opaque": {"nested": [None, False, 0, {}]}}
WORK = [("BDP-Meta-workspaceId", '"engineering"')]
TRACE = {"traceId": "t1", "extra": {"sequence": [1, 2]}}


def case(lane, name, rules, stimulus, expect, fixture=FIXTURE):
    return deepcopy(
        {
            "id": lane + "." + name,
            "rules": rules,
            "input": dict(lane=lane, fixture=fixture, **stimulus),
            "expect": expect,
        }
    )


def target(
    path=CALL,
    metadata=None,
    arguments=None,
    headers=(),
    accept=None,
    key=None,
    raw=None,
):
    fields = list(headers)
    if accept is not None:
        fields.append(("Accept", accept))
    if path != CALL:
        return {"method": "GET", "path": path, "headers": fields, "body": ""}
    body = {"arguments": arguments or {}}
    if metadata is not None:
        body["metadata"] = metadata
    if key is not None:
        body["idempotencyKey"] = key
    return {
        "method": "POST",
        "path": path,
        "headers": fields + [("Content-Type", MEDIA["json"])],
        "body": raw if raw is not None else dumps(body),
    }


def clients():
    def cli(name, argv, metadata=None, **kw):
        fixture = kw.pop("fixture", FIXTURE)
        rules = CLI + kw.pop("rules", [])
        expect = (
            {"action": "reject"}
            if metadata is None
            else {
                "action": "send",
                "mode": kw.pop("mode", None),
                "metadata": metadata,
                "arguments": kw.pop("args", {}),
                "path": kw.pop("path", CALL),
            }
        )
        if metadata is None:
            control = {
                "get-unknown": "get-raw",
                "bad-type": "explicit",
                "bad-enum": "explicit",
                "twice": "explicit",
                "output-conflict": "json-flag",
                "invalid-format": "json-flag",
                "missing": "defaults",
                "short": "precedence",
                "suppress-same": "precedence",
                "suppress-Upper": "precedence",
            }.get(name, "raw")
            if name.endswith("-raw") and name[:-4] in MEDIA:
                control = name[:-4] + "-flag"
            expect["control"] = "client." + control
        return case("client", name, rules, dict(argv=argv, **kw), expect, fixture)

    for command, path in (
        ("discover", ""),
        ("capabilities", "sys/capabilities"),
        ("types", "-/types"),
        ("operations", "-/operations"),
    ):
        yield cli(
            "direct-" + command,
            [command, "--trace=false", "--output-mode", "json"],
            {"trace": False},
            mode="json",
            path=path,
            rules=FORMAT,
        )
        yield cli("bootstrap-" + command, [command], {}, path=path)
    basic = ["list", "--workspace", "engineering"]
    raw = "--request-metadata"
    yield cli(
        "plain",
        ["list", "--limit", "2"],
        {},
        args={"limit": 2},
        fixture=dict(FIXTURE, requestMetadata=[]),
    )
    yield cli("defaults", basic, BASE, rules=DEFAULT)
    yield cli(
        "global",
        ["--workspace", "engineering", "list", "--trace"],
        dict(BASE, trace=True),
    )
    yield cli(
        "explicit",
        basic
        + [
            "--trace=false",
            "--budget",
            "0",
            "--label=",
            "--tone",
            "red",
            "--scale",
            "1.5",
        ],
        dict(BASE, trace=False, budget=0, label="", tone="red", scale=1.5),
        rules=DEFAULT,
    )
    yield cli(
        "raw",
        ["list", raw, dumps(dict(EXPLICIT, **UNKNOWN))],
        dict(EXPLICIT, **UNKNOWN),
    )
    yield cli("argument", basic + ["--metadata", "arg"], BASE, args={"metadata": "arg"})
    yield cli(
        "get",
        ["show", SHOW, "--workspace", "engineering", "--trace=false"],
        dict(BASE, trace=False),
        path=SHOW,
    )
    yield cli(
        "unicode",
        ["show", SHOW, "--workspace", "été,東"],
        {"workspaceId": "été,東"},
        path=SHOW,
    )
    yield cli("get-raw", ["show", SHOW, raw, dumps(BASE)], BASE, path=SHOW)
    yield cli("get-unknown", ["show", SHOW, raw, dumps(dict(BASE, **UNKNOWN))])
    for name, argv in {
        "missing": ["list"],
        "bad-type": basic + ["--budget", "ten"],
        "bad-enum": basic + ["--tone", "green"],
        "twice": basic + ["--trace", "--trace=true"],
        "producers": basic + [raw, dumps(BASE)],
        "raw-array": basic + [raw, "[]"],
        "escaped": basic + [raw, r'{"trace":false,"tr\u0061ce":false}'],
        "two-objects": basic + [raw, "{}", raw, "{}"],
        "output-conflict": basic
        + ["--output-mode", "json", raw, '{"outputMode":"json"}'],
        "invalid-format": basic + ["--output-mode", "xml"],
        "raw-type": basic + [raw, '{"budget":false}'],
    }.items():
        yield cli(
            name, argv, rules=FORMAT if "format" in name or "output" in name else []
        )
    for mode in MEDIA:
        get = mode == "markdown"
        for spelling in ("raw", "flag"):
            args = (
                [raw, dumps({"outputMode": mode})]
                if spelling == "raw"
                else ["--output-mode", mode]
            )
            yield cli(
                mode + "-" + spelling,
                (["show", SHOW] if get else ["list"])
                + ["--workspace", "engineering"]
                + args,
                BASE if spelling == "flag" else None,
                mode=mode if spelling == "flag" else None,
                path=SHOW if get else CALL,
                rules=FORMAT,
            )
    extra = [
        param("providerLimit", "integer", "limit"),
        param("pref", flag="output-mode"),
        param("a", flag="same"),
        param("b", flag="same"),
        param("bad", flag="Upper"),
        param("detail", metadata={"extern.cli": {"flag": "detail", "short": "z"}}),
    ]
    collision = dict(FIXTURE, requestMetadata=REQUEST + extra)
    yield cli(
        "precedence",
        basic + ["--limit", "0", "--output-mode", "json"],
        BASE,
        mode="json",
        args={"limit": 0},
        fixture=collision,
        rules=FORMAT,
    )
    yield cli("short", basic + ["-z", "extra"], fixture=collision)
    for flag in ("same", "Upper"):
        yield cli("suppress-" + flag, basic + ["--" + flag, "x"], fixture=collision)
    yield cli(
        "escape-collisions",
        basic + [raw, '{"providerLimit":1,"a":"x","b":"y"}'],
        dict(BASE, providerLimit=1, a="x", b="y"),
        fixture=collision,
    )
    yield case(
        "client",
        "help",
        CLI,
        {"argv": ["list", "--help"]},
        {
            "action": "help",
            "contains": ["--workspace", "Choose workspace", "--budget", "10"],
            "absent": ["--same", "--Upper"],
        },
        collision,
    )
    for switch in ("scope", "account"):
        yield case(
            "session",
            switch,
            CLI,
            {
                "first": basic,
                "switch": switch,
                "secondFixture": dict(
                    FIXTURE,
                    requestMetadata=[param("zone", flag="region", required=True)],
                ),
                "second": ["list", "--region", "west"],
                "oldFlag": basic,
            },
            {"first": BASE, "second": {"zone": "west"}, "oldFlag": "reject"},
        )


def installs():
    for name, decl in {
        "digit": param("1bad"),
        "underscore": param("a_b"),
        "reserved": param("OutputMODE"),
        "non-scalar": param(
            "obj", {"kind": "array", "element": {"kind": "scalar", "of": "string"}}
        ),
        "bad-default": param("size", "integer", default=False),
        "null-default": param("size", "integer", default=None),
    }.items():
        yield case(
            "install",
            name,
            ["service-metadata", "parameter-default"],
            {},
            False,
            dict(FIXTURE, requestMetadata=[decl]),
        )
    for name, override, ok in [
        ("case-collision", {"requestMetadata": [param("a"), param("A")]}, False),
        (
            "directions",
            {"requestMetadata": [param("a")], "replyMetadata": [param("a")]},
            True,
        ),
        ("reply-default", {"replyMetadata": [param("a", default="x")]}, False),
        ("reply-hints", {"replyMetadata": [param("a", flag="ignored")]}, True),
        (
            "argument-default",
            {
                "parameters": [
                    param(
                        "options",
                        {
                            "kind": "array",
                            "element": {"kind": "scalar", "of": "integer"},
                        },
                        default=[1, 2],
                    )
                ]
            },
            True,
        ),
        (
            "bad-argument-default",
            {"parameters": [param("count", "integer", default="2")]},
            False,
        ),
        ("empty-offer", {"responseFormat": []}, False),
        ("duplicate-offer", {"responseFormat": ["json", "json"]}, False),
        ("forbidden-offer", {"responseFormat": ["json", "markdown"]}, False),
        ("forbidden-request", {"requestFormat": ["json"]}, False),
        ("sequence", {"result": "seq<integer>"}, True),
        ("scalar-stream", {"result": "integer", "responseFormat": ["sse"]}, False),
    ]:
        yield case(
            "install",
            name,
            ["service-metadata", "service-metadata-binding"]
            + DEFAULT
            + ["TransferFormat", "signature-transfer", "signature-sequences"],
            {},
            ok,
            dict(FIXTURE, **override),
        )


def services():
    def step(
        req,
        status=200,
        *,
        mode="json",
        outcome="success",
        metadata=EFFECTIVE,
        args=None,
        dispatch=1,
        effects=1,
        **control,
    ):
        return dict(request=req, **control), {
            "status": status,
            "mode": mode,
            "outcome": outcome,
            "metadata": metadata,
            "arguments": {"limit": 2} if args is None else args,
            "dispatch": dispatch,
            "effects": effects,
        }

    def run(name, *pairs, rules=HTTP, fixture=FIXTURE):
        return case(
            "service",
            name,
            rules,
            {"steps": [p[0] for p in pairs]},
            [p[1] for p in pairs],
            fixture,
        )

    def refuse(req, status=400, **kwargs):
        return step(req, status, outcome="problem", dispatch=0, effects=0, **kwargs)

    def post(**kw):
        return target(**dict({"metadata": BASE}, **kw))

    yield run(
        "empty-readonly",
        *(
            step(
                target(path, headers=WORK, accept=MEDIA["json"]),
                outcome="read",
                args={},
                effects=0,
            )
            for path in ("sys/capabilities", "-/types", "-/operations")
        ),
        fixture=dict(FIXTURE, emptyReadOnly=True),
        rules=HTTP
        + [
            "discovery-media",
            "capabilities-presence-means-support",
            "types-installed",
            "operations-installed",
        ],
    )
    for name, path, fields in [
        ("root", "", []),
        ("caps", "sys/capabilities", []),
        ("root-fields", "", WORK),
        ("caps-fields", "sys/capabilities", WORK),
        ("types-bootstrap", "-/types", []),
        ("operations-bootstrap", "-/operations", []),
        ("show", SHOW, WORK),
        ("types", "-/types", WORK),
        ("operations", "-/operations", WORK),
    ]:
        yield run(
            "get-" + name,
            step(
                target(path, headers=fields, accept=MEDIA["json"]),
                outcome="read",
                metadata=EFFECTIVE
                if fields
                else {
                    "trace": True,
                    "budget": 10,
                    "label": "label",
                    "tone": "red",
                    "nil": None,
                },
                args={},
                effects=0,
            ),
        )
    yield run(
        "get-markdown",
        step(
            target(SHOW, headers=WORK, accept=MEDIA["markdown"]),
            mode="markdown",
            outcome="read",
            effects=0,
            args={},
        ),
        rules=HTTP + FORMAT,
    )
    yield run(
        "get-ascii",
        step(
            target(
                SHOW,
                headers=[("bdp-meta-workspaceid", dumps("é,東"))],
                accept=MEDIA["json"],
            ),
            outcome="read",
            metadata=dict(EFFECTIVE, workspaceId="é,東"),
            args={},
            effects=0,
        ),
    )
    yield run(
        "bootstrap-without-inputs",
        step(
            target("", accept=MEDIA["json"]),
            outcome="read",
            args={},
            metadata={},
            effects=0,
        ),
        fixture=dict(FIXTURE, requestMetadata=[REQUEST[0]]),
    )
    yield run("body-only", step(post()), rules=HTTP + DEFAULT)
    yield run(
        "get-explicit",
        step(
            target(
                SHOW,
                headers=WORK
                + [
                    ("BDP-Meta-trace", "false"),
                    ("BDP-Meta-budget", "0"),
                    ("BDP-Meta-label", '""'),
                    ("BDP-Meta-tone", "null"),
                ],
                accept=MEDIA["json"],
            ),
            outcome="read",
            args={},
            effects=0,
            metadata=dict(EXPLICIT, nil=None),
        ),
        rules=HTTP + DEFAULT,
    )
    yield run(
        "absent-declarations",
        step(target(metadata=UNKNOWN), metadata=UNKNOWN),
        fixture={"parameters": ARGS, "result": "array of integer"},
    )
    yield run(
        "explicit",
        step(
            post(
                metadata=EXPLICIT,
                arguments={"limit": 0, "metadata": "arg"},
                headers=WORK
                + [
                    ("bdp-meta-TRACE", "false"),
                    ("BDP-Meta-label", '""'),
                    ("BDP-Meta-tone", "null"),
                    ("BDP-Meta-budget", "0"),
                ],
            ),
            metadata=dict(EXPLICIT, nil=None),
            args={"limit": 0, "metadata": "arg"},
        ),
        rules=HTTP + DEFAULT,
    )
    yield run(
        "unknown",
        step(post(metadata=dict(BASE, **UNKNOWN)), metadata=dict(EFFECTIVE, **UNKNOWN)),
    )
    yield run(
        "decoded", step(post(headers=[("BDP-Meta-workspaceid", r'"engin\u0065ering"')]))
    )
    yield run(
        "literal",
        step(post(), args={"options": [1, 2]}),
        fixture=dict(
            FIXTURE,
            parameters=[
                param(
                    "options",
                    {"kind": "array", "element": {"kind": "scalar", "of": "integer"}},
                    default=[1, 2],
                    required=True,
                )
            ],
        ),
        rules=HTTP + DEFAULT,
    )
    for name, req in {
        "missing": target(),
        "wrong-case": target(metadata={"workspaceid": "engineering"}),
        "type": post(metadata=dict(BASE, budget=False)),
        "enum": post(metadata=dict(BASE, tone="green")),
        "null": post(metadata=dict(BASE, trace=None)),
        "header-only": target(headers=WORK),
        "default-mirror": post(headers=[("BDP-Meta-trace", "true")]),
        "mirror-type": post(
            metadata=dict(BASE, budget=0), headers=[("BDP-Meta-budget", "false")]
        ),
        "mirror-value": post(headers=[("BDP-Meta-workspaceId", '"other"')]),
        "escaped-key": target(
            raw=r'{"arguments":{},"metadata":{"workspaceId":"a","workspace\u0049d":"a"}}'
        ),
        "get-required": target(SHOW),
        "descriptor-required": target("actions/42"),
        "types-invalid": target("-/types", headers=[("BDP-Meta-trace", "0")]),
        "operations-invalid": target(
            "-/operations", headers=[("BDP-Meta-label", "null")]
        ),
        "bootstrap-invalid": target("", headers=[("BDP-Meta-budget", "false")]),
        "caps-invalid": target("sys/capabilities", headers=[("BDP-Meta-label", "{")]),
    }.items():
        yield run(name, refuse(req))
    for path, label in [(SHOW, "get"), (CALL, "call")]:
        for name, fields in {
            "duplicate": [("bdp-meta-WORKSPACEID", '"engineering"')],
            "unknown": [("BDP-Meta-other", "1")],
            "malformed": [("BDP-Meta-trace", "True")],
            "joined": [("BDP-Meta-budget", "0,0")],
            "structured": [("BDP-Meta-trace", "{}")],
            "reserved": [("BDP-Meta-outputMode", '"json"')],
        }.items():
            yield run(
                label + "-" + name,
                refuse(
                    target(
                        path,
                        headers=WORK + fields,
                        metadata=dict(BASE, trace=True, budget=0),
                    )
                ),
            )
    for mode in ("json", "jsonl", "sse"):
        for kind, status in [
            ("success", 200),
            ("failure", 409),
            ("fault", 400),
            ("canceled", 200),
        ]:
            yield run(
                mode + "-" + kind,
                step(
                    post(accept=MEDIA[mode], metadata=BASE),
                    status if mode == "json" else 200,
                    mode=mode,
                    outcome=kind,
                    settle=kind,
                    metadata=EFFECTIVE,
                    effects=int(kind == "success"),
                ),
                rules=HTTP
                + FORMAT
                + [
                    "call-sequence-signature",
                    "call-stream-settlement",
                    "reply-outcome-from-signature",
                ],
            )
    for name, preference, accept, status, mode in [
        ("body-format", "jsonl", None, 400, None),
        ("tie", None, "application/jsonl, application/json", 200, "json"),
        (
            "specificity",
            None,
            "application/json;q=0, text/markdown;q=0, */*;q=1",
            200,
            "jsonl",
        ),
        ("weighted", None, "application/json;q=0.1, text/event-stream", 200, "sse"),
        ("conflict", "jsonl", "application/json, application/jsonl;q=0.5", 400, None),
        ("unavailable", None, "application/xml", 406, None),
        ("unacceptable", None, "text/html", 406, None),
        ("excluded", None, "*/*;q=0", 406, None),
        ("invalid", "xml", None, 400, None),
    ]:
        m = {} if preference is None else {"outputMode": preference}
        req = post(metadata=dict(BASE, **m), accept=accept)
        yield run(
            name,
            refuse(req, status)
            if status != 200
            else step(req, mode=mode, metadata=dict(EFFECTIVE, **m)),
            rules=FORMAT + HTTP,
        )
    first = step(post(key="k", headers=WORK))
    retry = step(post(key="k"), dispatch=0, effects=0, replay=True)
    yield run("replay", first, retry, rules=RETRY + HTTP)
    yield run(
        "changed-defaults",
        first,
        step(
            post(key="k"),
            dispatch=0,
            effects=0,
            replay=True,
            newDefaults={"limit": 5, "budget": 12},
        ),
        rules=RETRY + DEFAULT,
    )
    yield run(
        "preference",
        first,
        step(
            post(key="k", metadata=BASE, accept=MEDIA["json"]),
            dispatch=0,
            effects=0,
            replay=True,
        ),
        rules=RETRY + FORMAT,
    )
    yield run(
        "object-order",
        step(
            post(key="k", metadata=dict(BASE, **UNKNOWN)),
            metadata=dict(EFFECTIVE, **UNKNOWN),
        ),
        step(
            post(key="k", metadata=dict(UNKNOWN, **BASE)),
            dispatch=0,
            effects=0,
            replay=True,
        ),
        rules=RETRY,
    )
    for name, req in [
        ("explicit-default", post(key="k", metadata=dict(BASE, budget=10))),
        ("omitted-null", post(key="k", metadata=dict(BASE, nil=None))),
        ("argument", post(key="k", arguments={"limit": 2})),
        ("context", post(key="k", metadata=dict(BASE, **UNKNOWN))),
    ]:
        yield run("key-" + name, first, refuse(req), retry, rules=RETRY + DEFAULT)
    yield run(
        "empty-equivalent",
        step(target(key="k"), metadata={}),
        step(target(key="k", metadata={}), dispatch=0, effects=0, replay=True),
        fixture=dict(FIXTURE, requestMetadata=[]),
        rules=RETRY,
    )
    yield run(
        "changed-array",
        step(
            post(key="k", metadata=dict(BASE, order=[1, 2])),
            metadata=dict(EFFECTIVE, order=[1, 2]),
        ),
        refuse(post(key="k", metadata=dict(BASE, order=[2, 1]))),
        rules=RETRY,
    )
    yield run(
        "reauthorize",
        first,
        refuse(post(key="k"), 403, authorized=False),
        retry,
        rules=RETRY,
    )
    yield run(
        "unsupported-key",
        refuse(post(key="k"), 501),
        fixture=dict(FIXTURE, idempotency=False),
        rules=RETRY,
    )


def corpus():
    return [*clients(), *installs(), *services()]


def cross_format():
    """Advisory only. Switch preferences without changing logical caller inputs."""
    modes = ("json", "jsonl", "sse")
    rules = (
        RETRY + HTTP + FORMAT + ["call-sequence-signature", "call-stream-settlement"]
    )

    def request(mode):
        return target(metadata=BASE, accept=MEDIA[mode], key="sequence")

    for first in modes:
        for second in modes:
            if first == second:
                continue
            for recovery in ("full", "unavailable"):
                retained = recovery == "full"
                yield case(
                    "service",
                    f"advisory-{first}-to-{second}-{recovery}",
                    rules,
                    {
                        "steps": [
                            {"request": request(first), "settle": "success"},
                            {
                                "request": request(second),
                                "replay": True,
                                "recovery": recovery,
                            },
                        ]
                    },
                    [
                        {
                            "status": 200,
                            "mode": first,
                            "outcome": "success",
                            "metadata": EFFECTIVE,
                            "arguments": {"limit": 2},
                            "dispatch": 1,
                            "effects": 1,
                        },
                        {
                            "status": 200 if retained else 503,
                            "mode": second if retained else "json",
                            "outcome": "success" if retained else "problem",
                            "dispatch": 0,
                            "effects": 0,
                        },
                    ],
                )
