"""Run with Lumen on PYTHONPATH and lumen and lumen-eval on PATH."""
import json
from pathlib import Path
import re
import subprocess
import tempfile

import lumen
from lumen.bind import load_package

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "specs/src/packages"
AMBIENT = ("any", "bool", "null", "number", "string", "Result", "Outcome", "seq", "stream", "set", "inverse", "value")


def resolve(_, key, requirement):
    if key == "annotation":
        return BASE / key / "rc7/annotation.lumen.md"
    return BASE / key / (key + ".lumen.md")


def parse(path, legacy=False):
    tree = json.loads(lumen.to_json(lumen.parse_file(path, bdp=legacy)))
    if not legacy:
        rust = subprocess.check_output(["lumen", "parse", path, "--json"])
        if tree != json.loads(rust):
            raise ValueError(f"parser disagreement on {path}")
    return tree


# Success payloads for writes and dependency reads that used to expose links.
RESULTS = {
    "addDependency": "Result<rep<Issue>,DepAddError>",
    "removeDependency": "rep<Issue>",
    "listDependencies": "[DependencyEntry]",
    "listBlockingAnnotations": "[DependencyEntry]",
    "createReference": "Result<rep<Memory>,ReferenceError>",
    "supersedeMemory": "Result<rep<Memory>,SupersedeError>",
    "createRequires": "Result<rep<Constraint>,RequiresError>",
    "createSubrequirement": "Result<rep<Constraint>,SubrequirementError>",
    "createSubjectTo": "Result<rep<Bead>,SubjectToError>",
}


def spelling(node):
    if "ArrayType" in node:
        return "[" + spelling(node["ArrayType"]["element"]) + "]"
    if "TypeRef" in node:
        return ".".join(node["TypeRef"]["name"]["path"])
    app = node["TypeApplication"]
    args = ",".join(map(spelling, app["arguments"]))
    return ".".join(app["name"]["path"]) + "<" + args + ">"


def surface(tree, legacy=False):
    def hints(d):
        return {k: v for k, v in (d["metadata"] or {}).items()
                if k.startswith("extern.cli.") or k == "bdp.path"}

    result = {}
    for item in tree["items"]:
        for kind, op in item.get("Declaration", {}).items():
            if kind not in ("FunctionDeclaration", "OperationDeclaration"):
                continue
            name = op["name"]
            if name in result or not op["metadata"]["description"]:
                raise ValueError(name)
            if not legacy and name in RESULTS and spelling(op["returns"]) != RESULTS[name]:
                raise ValueError((name, op["returns"]))
            params = []
            for param in op["parameters"]:
                if not legacy and name == "addDependency" and param["name"] == "metadata":
                    if not (param["optional"] and hints(param).get("extern.cli.hidden")
                            and param["metadata"]["description"]):
                        raise ValueError(param)
                    continue
                params.append((param["name"], param["optional"], param["default"], hints(param)))
            result[name] = (hints(op), params, kind == "FunctionDeclaration" or bool(op["readonly"]),
                            bool(op.get("idempotent")))
    return result


def check_package(name, size):
    base = BASE / name
    manifest = base / "rc7" / f"{name}.lumen.md"
    package = load_package(manifest, resolve=resolve, ambient=AMBIENT)
    if package.diagnostics:
        raise ValueError(package.diagnostics)
    parse(manifest)
    old = surface(parse(base / manifest.name, legacy=True), legacy=True)
    if name == "issue":
        # Preserve every legacy binding and require both additive comment hints.
        old["addComment"][0]["extern.cli.aliases"] = ["/comments/add"]
        old["addComment"][1].append(("author", True, None, {}))
    new = surface(parse(manifest.with_name("operations.lumen.md")))
    if len(new) != size or new != old:
        raise ValueError((name, len(new), [k for k in new.keys() | old.keys() if new.get(k) != old.get(k)]))
    print(f"{name}: both parsers, package binding and {size} CLI contracts passed")
    return manifest.read_text()


def check_navigation(documents, tmp):
    # The snapshot evaluator accepts standalone Bead records, without package imports.
    schema = tmp / "records.lumen"
    records = [block for doc in documents
               for block in re.findall(r"^```lumen!\n(.*?)^```", doc, re.M | re.S)
               if re.search(r"^type (Issue|Memory) is Bead ", block, re.M)]
    # The evaluator needs a nominal target for comment refs and cannot load inheritance.
    records.append("type Comment is Bead {}")
    schema.write_text("\n".join(records))
    issue = {"status": "open", "priority": 2, "dependencies": []}
    rows = {
        "p": ("Issue", issue),
        "c": ("Issue", {**issue, "parent": {"id": "p"}, "blockedBy": [{"id": "p"}],
                        "comments": [{"id": "z9"}, {"id": "a1"}], "dependents": [{"id": "d"}]}),
        "a": ("Memory", {"body": "", "supersededBy": {"id": "b"}}),
        "b": ("Memory", {"body": "", "supersededBy": {"id": "z"}}),
        "z": ("Memory", {"body": ""}),
    }
    snapshot = tmp / "snapshot.json"
    snapshot.write_text(json.dumps({
        "scope": "https://example.org",
        "refs": {k: t for k, (t, _) in rows.items()},
        "current": [{"id": {"id": k, "rev": "1"}, "type": t, "body": {"title": k, **v}}
                    for k, (t, v) in rows.items()],
    }))
    bindings = json.dumps({k: {"id": k} for k in rows})
    cases = {"c.commentCount": 2, "c.dependentCount": 1, "p.children.title": ["c"], "c.blockedByCount": 1,
             "a.isSuperseded": True, "z.isSuperseded": False,
             "z.supersedes.title": ["b"], "a.supersededBy.supersededBy.title": "z"}
    for expr, expected in cases.items():
        output = subprocess.check_output(["lumen-eval", "--schema", schema, "--snapshot", snapshot, expr],
                                         input=bindings, text=True)
        if json.loads(output) != expected:
            raise ValueError((expr, output, expected))
    print(f"{len(cases)} snapshot expressions passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check_navigation([check_package("issue", 25), check_package("memory", 19)], Path(directory))
