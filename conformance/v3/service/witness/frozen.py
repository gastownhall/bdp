"""Offline identity and path checks for the frozen named Call baseline."""
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urljoin

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

from .oracle import pin

ROOT = Path(__file__).resolve().parents[1]
PIN = "334454a4fbece71f7b3c6ec14532acecd91de4b7"
STAGED_LUMEN = "71084a64b87b6f2343314ab474ce7e5a000c682a"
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
    return subprocess.check_output(["git", "-C", pin()["repo"], "show", PIN+":"+path])


def snapshot():
    paths = [SOURCE, INDEX, "specs/generated/openapi/core.openapi.json"]
    paths += ["specs/generated/schema/"+n+".schema.json" for n in NAMES]
    files = {p: read(p) for p in paths}
    return dict(pin=PIN, staged_lumen=STAGED_LUMEN, hashes={p: digest(b) for p, b in files.items()}), files


def inventory(rows, calls):
    expected = sorted(c["path"] for c in calls)
    if len(expected) != 90 or len(set(expected)) != 90 or [r["path"] for r in rows] != expected:
        raise ValueError("path loss, collision or swap")
    for r, c in zip(rows, sorted(calls, key=lambda c: c["path"])):
        if (not r["beads_owner"] or r["destination"] != c["path"] or
                r["index_sha256"] != digest(canonical(c).encode()) or
                r["cli"] != canonical(c.get("metadata", {}).get("extern", {}).get("cli", {}))):
            raise ValueError("mapping or index drift: "+r["path"])
    if sum(r["baseline"] == "unimplemented" for r in rows) != 36:
        raise ValueError("implementation denominator drift")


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
        return bind(match[1], path, docs)+"<"+bind(match[2], path, docs)+">"
    if expr in ("any", "bool", "number", "string"):
        return "builtin."+expr
    options = [ns for ns, doc in docs.items() if expr in doc["$defs"]]
    if expr == "text" and set(options) == {"issue", "stdlib"}:
        options = [ns for ns in options if path.startswith(ns+"/")]
    if len(options) != 1:
        raise ValueError(f"{path}: unresolved or ambiguous type {expr}")
    return options[0]+"."+expr


def bindings(calls, docs):
    result = {}
    for call in calls:
        path = call["path"]
        params = [[p["name"], bind(p["type"], path, docs)] for p in call["parameters"]]
        if len({p[0] for p in params}) != len(params):
            raise ValueError("duplicate parameter: "+path)
        ret = bind(call["returns"], path, docs)
        if path in OVERRIDES:
            expr, target = OVERRIDES[path]
            if expr != call["returns"] or ret.strip("[]") != target:
                raise ValueError("return binding differs: "+path)
        result[path] = dict(parameters=params, returns=ret)
    return result


class Contracts:
    def __init__(self):
        lock, files = snapshot()
        expected = json.loads((ROOT/"rc6-lock.json").read_text())
        fileset = sorted((ROOT/"cases").glob("*.json")) + [ROOT/"rc6-inventory.csv"]
        fileset += sorted((ROOT/"vectors").glob("*.json"))
        actual = {str(f.relative_to(ROOT)): digest(f.read_bytes()) for f in fileset}
        if actual != expected.pop("fixtures"):
            raise ValueError("fixture or inventory drift")
        expected.pop("case_ids")
        expected_bindings = expected.pop("type_bindings_sha256")
        if lock != expected:
            raise ValueError("contract lock differs")
        self.calls = json.loads(files[INDEX])["callables"]
        with (ROOT/"rc6-inventory.csv").open() as f:
            inventory(list(csv.DictReader(f)), self.calls)
        self.docs = {n: json.loads(files["specs/generated/schema/"+n+".schema.json"]) for n in NAMES}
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
        ref = self.docs[ns]["$id"]+"#/$defs/"+item
        Draft202012Validator({"$ref": ref}, registry=self.registry,
                             format_checker=FormatChecker()).validate(obj)


if __name__ == "__main__":
    catalog = Contracts()
    count = sum(len(row["parameters"]) for row in catalog.types.values())
    print(f"Verified {len(catalog.types)} path mappings and return type bindings, "
          f"{count} parameter bindings, {len(catalog.docs)} offline schema documents")
