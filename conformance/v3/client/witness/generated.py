"""Deterministic declarations and independent expected argv, JSON and exits."""

import hashlib
import json
from dataclasses import dataclass, field
from functools import lru_cache
from jsonschema import Draft202012Validator
from . import reflected, rc8_exits

JSON = ["--output-format", "json"]


def token(seed, key):
    return hashlib.sha256(f"{seed}/{key}".encode()).hexdigest()[:12]


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@lru_cache
def validator(name):
    defs = json.loads((reflected.GENERATED / "set1.schema.json").read_bytes())["$defs"]
    return Draft202012Validator({"$defs": defs, "$ref": "#/$defs/" + name})


@dataclass
class Case:
    name: str
    argv: list
    target: str = ""
    arguments: dict = field(default_factory=dict)
    value: object = None
    exit: int = 0
    status: int = 200
    fault: str = ""
    fields: dict = field(default_factory=dict)
    help: tuple = ()
    method: str = "POST"
    query: dict = field(default_factory=dict)
    profile: str = ""
    diagnostics: list = field(default_factory=list)
    site: dict = field(default_factory=dict)


def scalar(kind):
    return dict(kind="scalar", of=kind)


TEXT = scalar("string")
ANY = dict(kind="any")
REF = dict(kind="ref")
TYPES = {
    "text": (TEXT, "false"),
    "number": (scalar("number"), -12.375),
    "integer": (scalar("integer"), 9007199254740991),
    "bool": (scalar("bool"), False),
    "bytes": (scalar("bytes"), "AAH/"),
    "tags": (dict(kind="array", element=TEXT), ["a,b", "c", "d"]),
    "grid": (dict(kind="array", element=dict(kind="array", element=TEXT)), [["x", "y"], []]),
    "record": (
        dict(
            kind="record",
            open=False,
            properties=[
                dict(name="enabled", type=scalar("bool"), required=True),
                dict(name="count", type=scalar("integer"), required=True),
            ],
        ),
        {"enabled": False, "count": 0},
    ),
    "union": (dict(kind="union", options=[TEXT, scalar("integer")]), 42),
    "reference": (REF, {"id": "a+ b/%", "rev": "r+1"}),
    "set": (dict(kind="set", element=TEXT), ["a", "b"]),
    "literal": (dict(kind="literal", value="ok"), "ok"),
    "any": (ANY, {"A": [True, None, {}, 0], "a.b": ["1", 1]}),
}
EDGE = ["", "0", "true", "null", "[]", "--help", " a b ", "a'b", '"', "x\ny", "λ🚀é", "a+b /%2F@"]


def generate(seed, full=True, *, stress=False):
    binding = "probe" + token(seed, "package")
    operations, cases = [], []

    def add(label, params, result=ANY):
        target = "actions/" + token(seed, label)
        row = reflected.fixture(binding, target)[2]
        body = row["body"]
        body.update(
            memberName="check/" + label,
            safe=False,
            idempotent=False,
            signature=dict(
                parameters=[
                    dict(name=n, type=t, required=r, about="Supply " + n + ".")
                    for n, t, r in params
                ],
                success=result,
                failure=TEXT,
            ),
        )
        row["metadata"][reflected.PATHS][0]["words"] = [binding, "check", label]
        row["body"]["packageAuthority"] = "urn:example:" + binding
        validator("core.rep__model.Operation").validate(row)
        operations.append(row)
        return target, [binding, "check", label]

    # Every spelling has its own argv, even when values have identical text.
    for label, (schema, value) in TYPES.items():
        key = "input" + token(seed, label + "flag")[:5] + "Value"
        flag = "--" + key[:-5] + "-value"
        target, words = add(
            label, [(key, schema, True), ("enabled", scalar("bool"), False)], schema
        )
        result = value
        options = [flag, value if type(value) is str else compact(value)]
        if label == "bool":
            options = [flag + "=false"]
        if label == "reference":
            options = [flag, "a+ b/%@r+1"]
        if label == "tags":
            options = [flag, '"a,b",c', flag, "d"]
        cases.append(Case(label + ".help", words + ["--help"], help=(flag, "--enabled")))
        cases.append(Case(label + ".typed", JSON + words + options, target, {key: value}, result))
        cases.append(Case(label + ".missing", JSON + words, exit=1))
        literal = ["call", target, "--arg-json", key + "=" + compact(value)]
        cases.append(Case(label + ".literal", JSON + literal, target, {key: value}, result))
        if not full:
            continue
        for b in [False, True]:
            cases.append(
                Case(
                    label + "." + str(b),
                    words + options + ["--enabled=" + compact(b)] + JSON,
                    target,
                    {key: value, "enabled": b},
                    result,
                )
            )
        for suffix, extra in [
            ("unknown", ["--not-a-flag"]),
            ("extra", ["unbound"]),
            ("bool", ["--enabled=maybe"]),
            ("absent", [flag]),
        ]:
            cases.append(Case(label + ".invalid-" + suffix, JSON + words + options + extra, exit=1))
        if label == "text":
            for i, x in enumerate(EDGE):
                cases.append(
                    Case(f"text.edge{i}", JSON + words + [flag + "=" + x], target, {key: x}, result)
                )
    target, words = add("convert", [("payload", ANY, True)])
    for i, v in enumerate([None, False, True, "false", 0, 1, [], {}, [None], {"weird.key": "λ"}]):
        cases.append(
            Case(
                f"argument.json{i}",
                JSON + ["call", target, "--arg-json", "payload=" + compact(v)],
                target,
                dict(payload=v),
                dict(index=i, expected=[v, False, 0, ""]),
            )
        )
    for i, x in enumerate(EDGE):
        cases.append(
            Case(
                f"argument.string{i}",
                JSON + ["call", target, "--arg", "payload=" + x],
                target,
                dict(payload=x),
                dict(index=i),
            )
        )
    for i, extra in enumerate(
        [
            ["--arg", "bad"],
            ["--arg-json", "payload=NaN"],
            ["--arg-json", "payload={"],
            ["--arg", "payload=a", "--arg-json", "payload=0"],
            ["--arg-json", 'payload={"a":1,"a":2}'],
        ]
    ):
        cases.append(Case(f"argument.invalid{i}", JSON + ["call", target] + extra, exit=1))
    target, words = add("settle", [("message", TEXT, True)], TEXT)
    args = dict(message="one")
    call = JSON + ["call", target, "--arg", "message=one"]
    for c in rc8_exits.cases():
        if c.name != "usage":
            cases.append(
                Case(
                    "settlement." + c.name,
                    call,
                    target,
                    args,
                    c.body,
                    c.exit,
                    c.status or 0,
                    c.name,
                )
            )
            cases.append(
                Case(
                    "projected." + c.name,
                    JSON + words + ["--message", "one"],
                    target,
                    args,
                    c.body,
                    c.exit,
                    c.status or 0,
                    c.name,
                )
            )
    for kind in ("truncated", "malformed", "duplicate"):
        cases.append(Case("transport." + kind, call, target, args, exit=5, fault=kind))
    actor = dict(displayName="Alex")
    uri = dict(id="urn:example:alex")
    for label, flags, fields in [
        ("actor", ["--actor", "Alex"], dict(provenance=dict(principals=[actor]))),
        ("id", ["--actor-id", uri["id"]], dict(provenance=dict(principals=[uri]))),
        (
            "both",
            ["--actor", "Alex", "--actor-id", uri["id"]],
            dict(provenance=dict(principals=[actor | uri])),
        ),
        (
            "full",
            ["--provenance", '{"principals":[{"displayName":"Alex"}]}'],
            dict(provenance=dict(principals=[actor])),
        ),
        ("metadata", ["--request-metadata", '{"test":"abc"}'], dict(metadata=dict(test="abc"))),
    ]:
        cases.append(Case("caller." + label, flags + call, target, args, "done", fields=fields))
    for i, flags in enumerate(
        [
            ["--actor", "bad", "--provenance", "{}"],
            ["--actor-id", "relative"],
            ["--provenance", "{"],
            ["--request-metadata", '{"a":1,"a":2}'],
            ["--principal", "bad"],
            ["--actor-roles", "bad"],
            ["--principals", "bad"],
            ["--request-metadata", "[]"],
        ]
    ):
        cases.append(Case(f"caller.invalid{i}", flags + call, exit=1))
    if full:
        # Supply references as shorthand only for declared references.
        for i, (label, element, argv, expected) in enumerate(
            [
                (
                    "related",
                    REF,
                    ["--related", "notes/42@r1,local", "--related", "notes/42@r1"],
                    [
                        dict(id="notes/42", rev="r1"),
                        dict(id="local"),
                        dict(id="notes/42", rev="r1"),
                    ],
                ),
                ("rest", TEXT, ["a,b", "0", "λ"], ["a,b", "0", "λ"]),
            ]
        ):
            address, cmd = add(label, [(label, dict(kind="array", element=element), True)])
            param = operations[-1]["body"]["signature"]["parameters"][0]
            if label == "rest":
                param["metadata"] = {"extern.cli": {"positional": 0}}
            cases.append(
                Case("array." + label, JSON + cmd + argv, address, {label: expected}, expected)
            )
        for i, part in enumerate(["a%40b", "%", "%2D", "%2d", "%61", "a", "a-b", "--"]):
            address = "actions/" + part
            add("encoded" + str(i), [("text", TEXT, True)])
            operations[-1]["id"]["id"] = address
            cases.append(
                Case(
                    "address.ok" + str(i),
                    JSON + ["call", address, "--arg", "text=x"],
                    address,
                    {"text": "x"},
                    part,
                )
            )
        for i, part in enumerate(["-", "a@b", "-/nested"]):
            cases.append(Case("address.bad" + str(i), JSON + ["call", "actions/" + part], exit=1))
        cases.append(
            Case("usage.format", ["--output-format", "bogus", *words, "--message", "one"], exit=1)
        )
        cases.append(Case("usage.missing", JSON + words + ["--message", "--help"], exit=1))
        cases.append(
            Case(
                "usage.literal",
                JSON + words + ["--message=--help"],
                target,
                {"message": "--help"},
                "ok",
            )
        )
    if stress:
        from .boundaries import extra, sweep

        cases.extend(extra(add, operations, cases))
        cases.extend(sweep(operations, tuple(cases)))
    return binding, operations, cases
