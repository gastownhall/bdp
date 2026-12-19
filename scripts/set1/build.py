"""Offline Set 1 engineering projection. Run with pinned Lumen on PYTHONPATH."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import lumen
import yaml
from lumen import ast, to_json
from lumen.backends.bdp_source import read_package
from lumen.bind import bind, load_package

from member_paths import relative
from projection import Projection
from reading import publish

ROOT = Path(__file__).resolve().parents[2]
PIN = "3cba332cfb16603cc965bd49fcd5eb4846c8948c"
LUMEN = "93fb35fb78d0c81f3f586ecd5761d12ded5ec7c0"
VERSION = "0.2.3"
IMPORTS = {"model": [], "core": ["model"], "stdlib": ["model", "core"]}
FILES = {"model": ["model", "values", "expressions", "distribution"],
         "core": ["core", "wire"], "stdlib": ["stdlib"]}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def unique(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"duplicate declaration {key}")
        result[key] = value
    return result


def verify_inputs(hashes):
    # Pin editorial inputs separately. Check generated artifacts against the reviewed lock below.
    if digest(encode(hashes).encode()) != "a39cbbbce202c13bbb971f91eabf23b8344682ecd26131a68cd311a2991b55c1":
        raise ValueError("Set 1 source drift")
    directory = Path(lumen.__file__).parent
    files = {str(f.relative_to(directory)): digest(f.read_bytes())
             for f in sorted(directory.rglob("*.py"))}
    if digest(encode(files).encode()) != "7c68b3d4515928b0b4821cd5addc419d59b7dcd3e75d4403e293fc080ecedb9d":
        raise ValueError("Lumen Python source drift")
    if yaml.__version__ != "6.0.5":
        raise ValueError("expected PyYAML 6.0.5")


def sources(root):
    paths = [Path("specs/src/protocol.lumen.md")]
    for folder, stems in FILES.items():
        paths.extend(Path("specs/src/packages") / folder / (s + ".lumen.md") for s in stems)
    return {str(p): digest((root / p).read_bytes()) for p in paths}


def packages(root):
    base = root / "specs/src/packages"
    model = (base / "model/model.lumen.md").resolve()

    def resolve(_, key, requirement):
        if key != "model" or requirement.package != "model":
            raise ValueError(f"outside Set 1: {key}")
        return model

    for folder in ("model", "core"):
        header = yaml.safe_load((base / folder / f"{folder}.lumen.md").read_text().split("---\n")[1])
        if (header["files"] != [s + ".lumen.md" for s in FILES[folder][1:]]
                or header["version"] != VERSION or header["package"] != folder):
            raise ValueError(f"review manifest for {folder}")
    ambient = ("any", "bool", "null", "number", "string", "Result", "Outcome", "seq")
    core = load_package((base / "core/core.lumen.md").resolve(), resolve=resolve, ambient=ambient)
    shared = core.imports["model"]
    # This Stdlib predates manifests. Make its entire ambient vocabulary explicit.
    names = unique(list(shared.root.exports.items()) + list(core.root.exports.items()))
    names["resource"] = names["Resource"]
    text = (base / "stdlib/stdlib.lumen.md").read_text()
    if yaml.safe_load(text.split("---\n")[1]) != {
        "distribution": "BDP", "status": "draft", "implementation": "partial",
        "extern.cli.mount": "/",
    }:
        raise ValueError("review Stdlib import profile")
    stdlib = bind({"stdlib.lumen.md": read_package(text)}, package="stdlib", ambient=ambient,
                  imports={"core": core, "model": shared}, imported_names=names)
    result = {"model": shared, "core": core, "stdlib": stdlib}
    for package, bound in result.items():
        errors = [d for d in bound.diagnostics if d.severity == "error"]
        if errors:
            raise ValueError(f"{package}: {errors}")
    return result


def metadata(md):
    result = {}
    for key, value in (md or {}).items():
        if key == "bdp.compat" or (key in ("title", "description") and value is None):
            continue
        if key.startswith("extern.cli."):
            result.setdefault("extern.cli", {})[key.removeprefix("extern.cli.")] = value
        else:
            result[key] = value
    return result


def annotations(node):
    value = {}
    if node.get("optional") or node.get("default") is not None:
        value["optional"] = True
    if node.get("modifier"):
        value["access"] = node["modifier"]
    if node.get("default") is not None:
        (kind, literal), = node["default"].items()
        if kind == "StringLiteral":
            value["default"] = literal["text"]
        elif kind == "LiteralExpression":
            value["default"] = literal["value"]
        else:
            raise ValueError(f"unsupported default {kind}")
    md = metadata(node.get("metadata"))
    if md:
        value["$metadata"] = md
    for key, facet in md.get("jsonschema", {}).items():
        if key == "type" and facet == "integer":
            value["multipleOf"] = 1
        elif key in {"minimum", "minItems", "uniqueItems", "format", "pattern"}:
            value[key] = facet
        elif key not in {"open", "projected"}:
            raise ValueError(f"unhandled constraint {key}")
    return value


def tag(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


class Lower:
    def __init__(self, packages):
        self.types = unique((name, package) for package, bound in packages.items()
                            for name, symbol in bound.root.members.items()
                            if isinstance(symbol.node, ast.TypeDeclaration))

    def fields(self, fields, slots=False):
        def field(f):
            value = self.schema(f["type"], slot=slots) | annotations(f)
            if value.get("type") == "sequence" and (value.get("optional") or "default" in value):
                raise ValueError("sequence must be required without default")
            return value
        result = unique((f["name"], field(f)) for f in fields)
        if sum(v.get("type") == "sequence" for v in result.values()) > 1:
            raise ValueError("multiple sequences in one direction")
        return result

    def record(self, node, slots=False):
        result = {"properties": self.fields(node["fields"], slots)}
        if node["additionalFields"]:
            result["additionalProperties"] = self.schema(node["additionalFields"])
        return result

    def schema(self, tree, slot=False, success=False):
        (kind, node), = tree.items()
        if kind in ("TypeRef", "TypeApplication"):
            name, = node["name"]["path"]
            if name == "seq":
                if not slot or len(node.get("arguments", [])) != 1:
                    raise ValueError("invalid sequence position or arity")
                return {"type": "sequence", "items": self.schema(node["arguments"][0])}
            if name == "resource" and self.package == "stdlib":
                name = "Resource"
            owner = self.types.get(name)
            if name not in self.formals and owner != self.package:
                if owner in IMPORTS[self.package]:
                    name = owner + "." + name
                elif name not in ("string", "number", "bool", "any", "null"):
                    raise ValueError(f"unresolved type {self.package}.{name}")
            result = {"type": name}
            if kind == "TypeApplication":
                result["arguments"] = [self.schema(a) for a in node["arguments"]]
            return result
        if kind == "ArrayType":
            return {"type": "array", "items": self.schema(node["element"])}
        if kind == "RecordType":
            return self.record(node, slots=success)
        if kind == "LiteralType":
            return {"const": node["value"]}
        if kind != "UnionType":
            raise ValueError(kind)
        options = [self.schema(v) for v in node["options"]]
        for v, md in zip(options, node.get("optionMetadata") or [None]*len(options), strict=True):
            if metadata(md):
                v["$metadata"] = metadata(md)
        if all("const" in v.get("properties", {}).get("kind", {}) for v in options):
            # The Model reading edition retains LocalNode.isType. Core uses is-type.
            def discriminator(value):
                raw = value["properties"].pop("kind")["const"]
                return raw if self.package == "model" and raw == "isType" else tag(raw)
            return {"arms": unique((discriminator(v), v) for v in options)}
        return {"anyOf": options}

    def declaration(self, node):
        params = unique((a["name"], {}) for a in node["parameters"] or [])
        self.formals = params
        item = annotations(node)
        if params:
            item["typeParameters"] = params
        if node.get("body"):
            if node["conformance"]:
                parent, = node["conformance"]
                base = self.schema(parent)
                item["refines"] = base["type"]
                if "arguments" in base:
                    item["arguments"] = base["arguments"]
            item.update(self.record(node["body"]))
        else:
            target, = node["conformance"]
            item.update(self.schema(target))
        if any(v.get("abstract") for v in (node["metadata"] or {}).get("bdp.compat", [])):
            item["abstract"] = True
        return item

    def operation(self, node, safe, parts):
        self.formals = {}
        if node["typeParameters"] or node.get("body"):
            raise ValueError("unsupported generic or implemented operation")
        md = metadata(node["metadata"])
        path = self.package + "/" + relative(parts)
        if md.pop("bdp.path", path) != path:
            raise ValueError(f"nested or remapped member {path}")
        if "extern.bdp.produces" in md:
            if self.package != "stdlib" or "extern.bdp.responseFormat" in md:
                raise ValueError("conflicting response formats")
            md["extern.bdp.responseFormat"] = md.pop("extern.bdp.produces")
        result = {"parameters": self.fields(node["parameters"] or [], slots=not safe),
                  "success": self.schema(node["returns"], slot=not safe, success=not safe)}
        for direction, fields, allowed in (
            ("requestFormat", result["parameters"], {"json", "jsonl"}),
            ("responseFormat", {"": result["success"], **result["success"].get("properties", {})},
             {"json", "jsonl", "sse"}),
        ):
            formats = md.pop("extern.bdp." + direction, ["json"])
            stream = any(v.get("type") == "sequence" for v in fields.values())
            if (not isinstance(formats, list) or not formats
                    or any(not isinstance(v, str) or v not in allowed for v in formats)
                    or len(set(formats)) != len(formats) or (formats != ["json"] and not stream)):
                raise ValueError(f"invalid {direction} on {path}")
            if direction == "responseFormat" or stream:
                result[direction] = formats
        # Both pure functions and readonly service operations are safe reads.
        if safe or node.get("readonly"):
            result["safe"] = True
            result["idempotent"] = True
        if "extern.bdp.limits" in md:
            result["limits"] = {"type": md.pop("extern.bdp.limits")}
        if "description" in md:
            result["about"] = md.pop("description")
        if md:
            result["$metadata"] = md
        if metadata(node.get("returnMetadata")):
            result["returns"] = {"$metadata": metadata(node["returnMetadata"])}
        return result

    def module(self, scope, parts):
        result = {}
        for name, symbol in scope.members.items():
            path = (*parts, name)
            if symbol.kind == "module":
                result.setdefault("modules", {})[name] = self.module(symbol, path)
            elif isinstance(symbol.node, (ast.OperationDeclaration, ast.FunctionDeclaration)):
                op = self.operation(json.loads(to_json(symbol.node)),
                                    isinstance(symbol.node, ast.FunctionDeclaration), path)
                result.setdefault("operations", {})[name] = op
            else:
                raise ValueError(f"nested type outside build profile: {relative(path)}")
        return result

    def package_doc(self, package, bound, authorities):
        self.package = package
        doc = {"package": package, "version": VERSION, "authority": authorities[package]}
        if IMPORTS[package]:
            doc["imports"] = {k: {"authority": authorities[k], "version": VERSION}
                              for k in IMPORTS[package]}
        if package == "stdlib":
            doc["$metadata"] = {"extern.cli": {"mount": "/"}}
        types, operations = {}, {}
        for name, symbol in bound.root.members.items():
            if symbol.kind == "module":
                doc.setdefault("modules", {})[name] = self.module(symbol, (name,))
                continue
            node = json.loads(to_json(symbol.node))
            if isinstance(symbol.node, ast.TypeDeclaration):
                types[name] = self.declaration(node)
            elif isinstance(symbol.node, (ast.OperationDeclaration, ast.FunctionDeclaration)):
                operations[name] = self.operation(node, isinstance(symbol.node, ast.FunctionDeclaration), (name,))
            else:
                raise ValueError(f"nested or unsupported member {name}")
        beads = {"Bead"} if package == "model" else {"model.Bead", "model.BeadType"}
        while more := {n for n, v in types.items() if v.get("refines") in beads} - beads:
            beads.update(more)
        for name, value in types.items():
            doc.setdefault("beadTypes" if name in beads else "beadSchemas", {})[name] = value
        if operations:
            doc["operations"] = operations
        return doc


def build(root):
    hashes = sources(root)
    verify_inputs(hashes)
    packages_by_name = packages(root)
    authorities = {k: {"scope": "uri", "id": "https://pkg.gastownhall.dev/" + k, "rev": PIN}
                   for k in IMPORTS}
    lower = Lower(packages_by_name)
    docs = {k: lower.package_doc(k, v, authorities) for k, v in packages_by_name.items()}
    # An editorial change may reorder sections without reordering the published
    # RC6 definitions. Never use this ordering for fields or parameters.
    lock = json.loads(Path(__file__).with_name("rc6-wire.json").read_text())
    for group in ("beadTypes", "beadSchemas"):
        members = docs["core"][group]
        prior = {k: members[k] for k in lock["coreOrder"] if k in members}
        docs["core"][group] = prior | members
    schema, operations, graph, wire = Projection(docs).compile()
    files = {"protocol.lumen.md": (root / "specs/src/protocol.lumen.md").read_text(),
             "set1.schema.json": encode(schema), "operations.json": encode(operations),
             "closure.json": encode(graph), "schema-refs.json": encode(wire)}
    for k, doc in docs.items():
        bundle = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100)
        files[f"{k}.yaml"] = bundle
        text = publish(root, k, docs)
        files[f"{k}.package.md"] = "---\n" + bundle + "---\n\n" + text
    for name, expected in lock["set1"].items():
        if digest(files[name].encode()) != expected:
            raise ValueError(f"RC6 wire artifact drift: {name}")
    files["manifest.json"] = encode({
        "profile": "set1-engineering", "bdp": PIN, "lumen": LUMEN, "pyyaml": yaml.__version__,
        "graphs": {"closure.json": "specialized source dependencies including inheritance and type arguments",
                   "schema-refs.json": "direct JSON Schema $refs after projection"},
        "sources": hashes, "authorities": authorities,
        "tooling": {p.name: digest(p.read_bytes()) for p in
                    [Path(__file__), Path(__file__).with_name("projection.py"),
                     Path(__file__).with_name("member_paths.py"),
                     Path(__file__).with_name("reading.py"), Path(__file__).with_name("rc6-wire.json")]},
        "sha256": {k: digest(v.encode()) for k, v in files.items()}})
    return files


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    artifacts = build(ROOT)
    args.output.mkdir(parents=True, exist_ok=False)
    for filename, data in artifacts.items():
        (args.output / filename).write_text(data, encoding="utf-8")
    print(digest(artifacts["manifest.json"].encode()), "manifest.json")
