"""Offline identity and path checks for the frozen named Call profile."""

import hashlib
import json
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from urllib.parse import urljoin

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[1]
PIN = "334454a4fbece71f7b3c6ec14532acecd91de4b7"
NAMES = ["core", "stdlib", "proposed", "memory", "ops", "issue"]
INDEX = "specs/generated/callables/proposed.callables.json"
SOURCE = "specs/src/packages/proposed/proposed.lumen.md"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def refs(node):
    if isinstance(node, dict):
        if "$ref" in node:
            yield node["$ref"]
        for v in node.values():
            yield from refs(v)
    if isinstance(node, list):
        for v in node:
            yield from refs(v)


def read(path):
    return subprocess.check_output(
        [
            "git",
            "-C",
            str(os.environ.get("V3_BDP_REPO", ROOT)),
            "show",
            PIN + ":" + path,
        ]
    )


def snapshot():
    paths = [SOURCE, INDEX, "specs/generated/openapi/core.openapi.json"]
    paths += ["specs/generated/schema/" + n + ".schema.json" for n in NAMES]
    files = {p: read(p) for p in paths}
    return dict(pin=PIN, hashes={p: digest(b) for p, b in files.items()}), files


# Names in the callable index are separate from JSON Schema reference resolution.
OVERRIDES = {
    "stdlib/delete": ("[ DeleteOutcome ]", "stdlib.DeleteOutcome"),
    "issue/mol/burn": ("[ DeleteOutcome ]", "stdlib.DeleteOutcome"),
    "stdlib/show": ("ShowResult", "proposed.ShowResult"),
    "stdlib/update": ("[ UpdateOutcome ]", "proposed.UpdateOutcome"),
    "issue/update": ("[ UpdateOutcome ]", "proposed.UpdateOutcome"),
}


def bind(expr, path, docs):
    """Resolve the frozen vocabulary only. Do not guess an unknown type."""
    expr = expr.strip()
    if expr.startswith("[") and expr.endswith("]"):
        return "[" + bind(expr[1:-1], path, docs) + "]"
    if re.fullmatch(r'"[a-z-]+"(?: *[|] *"[a-z-]+")+', expr):
        return expr
    match = re.fullmatch(r"(rep|ref|unpinned)<(.+)>", expr)
    if match:
        return bind(match[1], path, docs) + "<" + bind(match[2], path, docs) + ">"
    if expr in ("any", "bool", "number", "string"):
        return "builtin." + expr
    options = [ns for ns, doc in docs.items() if expr in doc["$defs"]]
    if expr == "text" and set(options) == {"issue", "stdlib"}:
        options = [ns for ns in options if path.startswith(ns + "/")]
    if len(options) != 1:
        raise ValueError(f"{path}: unresolved or ambiguous type {expr}")
    return options[0] + "." + expr


def bindings(calls, docs):
    result = {}
    for call in calls:
        path = call["path"]
        params = [[p["name"], bind(p["type"], path, docs)] for p in call["parameters"]]
        if len({p[0] for p in params}) != len(params):
            raise ValueError("duplicate parameter: " + path)
        ret = bind(call["returns"], path, docs)
        if path in OVERRIDES:
            expr, target = OVERRIDES[path]
            if expr != call["returns"] or ret.strip("[]") != target:
                raise ValueError("return binding differs: " + path)
        result[path] = dict(parameters=params, returns=ret)
    return result


class Contracts:
    def __init__(self):
        lock, files = snapshot()
        expected = json.loads((ROOT / "rc6-lock.json").read_text())
        expected_bindings = expected.pop("type_bindings_sha256")
        if lock != expected:
            raise ValueError("contract lock differs")
        self.calls = json.loads(files[INDEX])["callables"]
        if len(self.calls) != 90 or len({row["path"] for row in self.calls}) != 90:
            raise ValueError("expected 90 distinct frozen operations")
        if FormatChecker().conforms("uri", "uri") or FormatChecker().conforms(
            "invalid", "date-time"
        ):
            raise RuntimeError("install jsonschema[format-nongpl]")
        self.docs = {
            n: json.loads(files["specs/generated/schema/" + n + ".schema.json"])
            for n in NAMES
        }
        registry = Registry()
        seen = set()
        for doc in self.docs.values():
            uri = doc["$id"]
            if uri in seen or "2020-12" not in doc["$schema"]:
                raise ValueError("schema identity collision or dialect")
            seen.add(uri)
            registry = registry.with_resource(uri, Resource.from_contents(doc))
        for doc in self.docs.values():
            for ref in set(refs(doc)):
                registry.resolver().lookup(urljoin(doc["$id"], ref))
        self.registry = registry
        self.types = bindings(self.calls, self.docs)
        if digest(canonical(self.types).encode()) != expected_bindings:
            raise ValueError("type binding drift")

    def validate(self, name, obj):
        ns, item = name.split(".")
        ref = self.docs[ns]["$id"] + "#/$defs/" + item
        Draft202012Validator(
            {"$ref": ref}, registry=self.registry, format_checker=FormatChecker()
        ).validate(obj)


@lru_cache(maxsize=1)
def contracts():
    return Contracts()


def valid(name, obj):
    contracts().validate("core." + name, obj)
    return obj
