"""Optional RC7 Memory package. Keep the frozen Set 1 builder independent."""
import json
import re

import yaml
from lumen import ast, to_json
from lumen.bind import load_package

from build import VERSION, Lower, annotations, digest, metadata, encode, read_package, unique
from member_paths import declarations
from projection import Projection, closure


# Reviewed migration of legacy paths to local installation choices. No CLI
# spelling or arbitrary bdp.path may change a declaration's identity.
MOUNTS = {
    "createReference": "reference", "supersedeMemory": "supersede",
    "createRequires": "requires", "createSubrequirement": "subrequirement",
    "createSubjectTo": "subject-to", "listReferences": "references",
    "listReferencedBy": "referenced-by", "getSuccessorChain": "successor",
    "listSupersedes": "supersedes", "listRequirements": "requirements",
    "listRequiredBy": "required-by", "getSubrequirements": "subrequirements",
    "getParent": "parent", "listConstraints": "constraints", "listSubjects": "subjects",
}


def inferred(expr, owner, fields):
    """Only infer the two computed forms used by the Memory package."""
    def path(value):
        return value["ReferenceExpression"]["name"]["QualifiedName"]["path"]

    if call := expr.get("CallExpression"):
        arg, = call["arguments"]
        name, key = path(arg["value"])
        if (path(call["callee"]["Expression"]) == ["inverse"] and name == owner
                and key in fields and fields[key].get("modifier") != "computed"):
            return {"type": "set", "items": {"type": "core.ref", "arguments": [{"type": name}]}}
    if binary := expr.get("BinaryExpression"):
        name, key = path(binary["left"])
        if (binary["operator"] == "not-equals" and name == "value" and key in fields
                and binary["right"] == {"LiteralExpression": {"value": None}}):
            return {"type": "bool"}
    raise ValueError(f"unsupported inferred computation in {owner}")


class MemoryLower(Lower):
    package = "memory"

    def schema(self, tree, **kwargs):
        (kind, node), = tree.items()
        if kind == "TypeApplication" and node["name"]["path"] == ["set"]:
            element, = node["arguments"]
            return {"type": "set", "items": self.schema(element)}
        if kind in ("TypeRef", "TypeApplication"):
            name, = node["name"]["path"]
            if name in ("string", "bool", "number", "any", "null"):
                return {"type": name}
            owner = self.types[name]
            if owner not in ("memory", "core", "model"):
                raise ValueError(f"undeclared import {owner}")
            out = {"type": name if owner == "memory" else owner + "." + name}
            if kind == "TypeApplication":
                out["arguments"] = [self.schema(t) for t in node["arguments"]]
            return out
        return super().schema(tree, **kwargs)

    def fields(self, fields, slots=False):
        by_name = unique((f["name"], f) for f in fields)
        def facets(f):
            md = metadata(f.get("metadata"))
            if set(md.get("jsonschema", {})) == {"minLength"}:
                return (annotations(f | {"metadata": None}) | {"$metadata": md}
                        | md["jsonschema"])
            return annotations(f)

        return {key: (inferred(f["computation"], self.owner, by_name)
                      if "InferredType" in f["type"] else self.schema(f["type"])) | facets(f)
                for key, f in by_name.items()}

    def document(self, package, header, authorities, abstract):
        doc = {"package": "memory", "version": header["version"], "authority": authorities["memory"],
               "imports": {k: {"authority": authorities[k], "version": VERSION} for k in header["imports"]},
               "$metadata": {"extern.cli": {"mount": header["extern.cli.mount"]}}}
        types, calls = {}, []
        for name, symbol in package.root.members.items():
            node = json.loads(to_json(symbol.node))
            self.owner = name
            if isinstance(symbol.node, ast.TypeDeclaration):
                types[name] = self.declaration(node)
                if name in abstract:
                    types[name]["abstract"] = True
                continue
            if not isinstance(symbol.node, ast.OperationDeclaration):
                raise ValueError(f"unsupported Memory member {name}")
            legacy = node["metadata"].pop("bdp.path")
            if legacy != "memory/" + MOUNTS.get(name, name):
                raise ValueError(f"unreviewed legacy path for {name}")
            op = self.operation(node, False, (name,))
            if node.get("idempotent"):
                op["idempotent"] = True
            if op["success"].get("type") == "core.Result":
                op["success"], op["failure"] = op["success"]["arguments"]
            calls.append((name, op))
        beads = {"model.Bead"}
        while more := {n for n, v in types.items() if v.get("refines") in beads} - beads:
            beads.update(more)
        for name, value in types.items():
            doc.setdefault("beadTypes" if name in beads else "beadSchemas", {})[name] = value
        doc["operations"] = unique(calls)
        validate_graph_fields(doc)
        return doc


ACYCLIC = "extern.bdp.acyclic"


RELATIONSHIP = "extern.bdp.relationship"


def validate_graph_fields(doc):
    """Validate the four direct compact bindings in the Memory profile."""
    expected = {
        ("Memory", "supersededBy"): ("Supersession", "Memory", False),
        ("Memory", "subjectTo"): ("Governance", "Constraint", True),
        ("Constraint", "subrequirementOf"): ("Containment", "Constraint", False),
        ("Constraint", "requirements"): ("Requires", "Constraint", True),
    }
    for name, op in doc["operations"].items():
        for loc in (op, *op["parameters"].values(), op.get("returns", {})):
            if {ACYCLIC, RELATIONSHIP} & loc.get("$metadata", {}).keys():
                raise ValueError(f"invalid graph annotation on operation {name}")
    for group in ("beadTypes", "beadSchemas"):
        for name, node in doc.get(group, {}).items():
            md = node.get("$metadata", {})
            if RELATIONSHIP in md or (ACYCLIC in md and name not in ("Supersession", "Containment")):
                raise ValueError(f"invalid graph annotation on {name}")
            for key, field in node.get("properties", {}).items():
                md = field.get("$metadata", {})
                if ACYCLIC in md:
                    raise ValueError(f"invalid {ACYCLIC} on {name}.{key}")
                binding = expected.pop((name, key), None)
                if binding is None:
                    if RELATIONSHIP in md:
                        raise ValueError(f"unexpected relationship on {name}.{key}")
                    continue
                family, target, many = binding
                decl = doc["beadSchemas"].get(family, {})
                endpoint = {"type": "core.ref", "arguments": [{"type": target}]}
                source = {"type": "core.ref", "arguments": [{"type": name}], "access": "computed"}
                stored = {"type": "set", "items": endpoint} if many else endpoint
                if (md.get(RELATIONSHIP) != family or field.get("access") == "computed"
                        or any(field.get(k) != v for k, v in stored.items())
                        or decl.get("refines") != "model.Relationship"
                        or decl.get("properties") != {"source": source, "target": endpoint}):
                    raise ValueError(f"invalid relationship on {name}.{key}")
                if not many and decl.get("$metadata", {}).get(ACYCLIC) is not True:
                    raise ValueError(f"invalid {ACYCLIC} on {family}")
    if expected:
        raise ValueError(f"missing Memory bindings: {sorted(expected)}")


def add_memory(root, inputs, authorities, bound):
    base = root / "specs/src/packages"
    source = base / "memory/rc7/memory.lumen.md"
    text = source.read_text()
    header = yaml.safe_load(text.split("---\n")[1])
    if (header["package"] != "memory" or header["files"] != ["operations.lumen.md"]
            or header["imports"] != {"model": "^0.2", "core": "^0.2"}):
        raise ValueError("review Memory package closure")
    for path in (source, source.with_name("operations.lumen.md")):
        inputs[str(path.relative_to(root))] = digest(path.read_bytes())
    authorities["memory"] = f"urn:bdp:rc7:{digest(encode(inputs).encode())}:memory"

    def resolve(_, key, requirement):
        if key not in header["imports"] or key != requirement.package:
            raise ValueError(f"unexpected import {key}")
        return base / key / (key + ".lumen.md")

    ambient = ("any", "bool", "null", "number", "string", "Result", "Outcome",
               "seq", "stream", "set", "inverse", "value")
    package = load_package(source, resolve=resolve, ambient=ambient)
    if package.diagnostics:
        raise ValueError(package.diagnostics)
    # Native AST currently erases abstract. Recover that marker from the same input.
    abstract = set()
    for item in json.loads(to_json(read_package(text)))["items"]:
        node = item.get("Declaration", {}).get("TypeDeclaration", {})
        if any(v.get("abstract") for v in (node.get("metadata") or {}).get("bdp.compat", [])):
            abstract.add(node["name"])
    return MemoryLower(bound | {"memory": package}).document(package, header, authorities, abstract)


class MemoryProjection(Projection):
    def instance(self, package, node, env, owner, guarded):
        # Memory -> ref<Constraint> -> Constraint extends Memory. The target
        # contributes to the authored closure, but ref<T> stores only an ID.
        if package == "memory" and node["type"] == "core.ref":
            arg, = node["arguments"]
            target = arg["type"]
            if "." not in target:
                target = "memory." + target
            if target not in self.types or set(arg) != {"type"}:
                raise ValueError(f"invalid reference target {target}")
            key = self.define("core.ref", [target])
            self.edges[owner].update((target, key))
            return key
        return super().instance(package, node, env, owner, guarded)

    def schema(self, package, node, env, owner, guarded=False):
        if self._access and package == "memory":
            # The registry form emitted by registry_document spells these
            # fields as strings. Expand only the two supported constructors.
            if match := re.fullmatch(r"set<(.+)>", node.get("type", "")):
                node = node | {"type": "set", "items": {"type": match[1]}}
            elif match := re.fullmatch(r"ref<([^<>]+)>", node.get("type", "")):
                node = node | {"type": "core.ref", "arguments": [{"type": match[1]}]}
        if node.get("type") == "set":
            node = node | {"type": "array", "uniqueItems": True}
        if package == "memory" and node.get("type") == "core.rep":
            target, = node["arguments"]
            if target["type"] == "model.Bead":
                # Subject-to can return any concrete Bead. A closed empty
                # base record would reject every nonempty subtype body.
                self.edges[owner].add("model.Bead")
                self.types["memory.__openBead"] = {"properties": {}, "additionalProperties": {"type": "any"}}
                node = node | {"arguments": [{"type": "__openBead"}]}
            else:
                name = target["type"]
                read = name + "__read"
                if read in self.docs["memory"]["beadTypes"] or read in self.docs["memory"]["beadSchemas"]:
                    raise ValueError(f"reserved read schema {read}")
                self.types["memory." + read] = self.read_body(name)
                self.edges[owner].add("memory." + name)
                node = node | {"arguments": [{"type": read}]}
        if self._access is None and package == "memory" and "properties" in node:
            # Stored validators reject computed input, including inherited fields.
            node = node | {"properties": {k: f for k, f in node["properties"].items()
                                          if f.get("access") != "computed"}}
        result = super().schema(package, node, env, owner, guarded)
        if "minLength" in node:
            result["minLength"] = node["minLength"]
        return result

    def read_body(self, name):
        # Reads may include computed values. Preserve the stored validators
        # for writes and include fields of concrete subtypes on reads.
        beads = self.docs["memory"]["beadTypes"]
        options = []
        for child in beads:
            if not beads[child]["properties"] and child != name:
                continue
            cursor, fields, ancestors = child, {}, set()
            while cursor in beads:
                if cursor in ancestors:
                    raise ValueError("cyclic Memory ancestry")
                ancestors.add(cursor)
                fields = beads[cursor]["properties"] | fields
                cursor = beads[cursor]["refines"]
            if name in ancestors:
                for key, field in fields.items():
                    if field.get("access") == "computed":
                        fields[key] = field | {"access": "readonly", "optional": True}
                options.append({"properties": fields})
        if not options:
            raise ValueError(f"unknown Memory representation {name}")
        return {"anyOf": options}

    def compile(self):
        schema, ops, graph, wire = super().compile()
        for name, op in self.docs["memory"]["operations"].items():
            if "failure" not in op:
                continue
            target = "memory." + op["failure"]["type"]
            entry = ops["memory/" + name]
            entry["failure"] = "#/$defs/" + target
            entry["failureClosure"] = closure(graph, [target])
            entry["failureSchemaClosure"] = closure(wire, [target])
        return schema, ops, graph, wire


def registry_document(doc):
    """The 1.5 index reads field.Declaration as a single source type spelling."""
    def spelling(node):
        if node["type"] == "core.ref":
            arg, = node["arguments"]
            return "ref<" + arg["type"] + ">"
        if node["type"] == "set":
            return "set<" + spelling(node["items"]) + ">"
        return node["type"]

    for bead in doc["beadTypes"].values():
        for field in bead["properties"].values():
            if field["type"] in ("core.ref", "set"):
                field["type"] = spelling(field)
                field.pop("items", None)
                field.pop("arguments", None)


def installed(docs, definitions, operations):
    """Project the linked Memory subset into Model descriptors for a local binding."""
    doc = docs["memory"]
    prefix = "sys/packages/memory"
    authority = doc["authority"]
    model = docs["model"]["authority"]

    computed = {key for bead in doc["beadTypes"].values() for key, field in bead["properties"].items()
                if field.get("access") == "computed"}

    native = "never" in docs["model"].get("beadSchemas", {}).get("BeadSchema", {}).get("arms", {})

    def shape(node):
        if native and node is False:
            return {"kind": "never"}
        if "$ref" in node:
            key = node["$ref"].split("/")[-1]
            if key.startswith("core.ref__") or key == "model.ResourceRef":
                return {"kind": "ref"}
            if key.startswith("memory.") and key.endswith("__read"):
                variants = definitions[key]["anyOf"]
                records = [shape(option) for option in variants]
                for record in records:
                    for prop in record["properties"]:
                        if prop["name"] in computed:
                            prop["access"] = "computed"
                return records[0] if len(records) == 1 else {"kind": "union", "options": records}
            return shape(definitions[key])
        if "const" in node:
            return {"kind": "literal", "value": node["const"]}
        if "anyOf" in node:
            return {"kind": "union", "options": [shape(x) for x in node["anyOf"]]}
        if not node:
            return {"kind": "any"}
        kind = node["type"]
        if kind == "null":
            return {"kind": "literal", "value": None}
        if native and "prefixItems" in node:
            slots = node["prefixItems"]
            if (kind != "array" or not isinstance(slots, list) or len(slots) < 2
                    or node.get("minItems") != len(slots) or node.get("maxItems") != len(slots)
                    or set(node) - {"type", "prefixItems", "minItems", "maxItems"}):
                raise ValueError("unsupported tuple projection")
            return {"kind": "tuple", "elements": [shape(slot) for slot in slots]}
        if kind == "array":
            return {"kind": "set" if node.get("uniqueItems") else "array", "element": shape(node["items"])}
        if kind == "object":
            # A typed dictionary cannot be expressed by Record.open. Embed
            # only the dictionary, never the containing record. A local
            # definition reference cannot be moved into a standalone schema.
            additional = node.get("additionalProperties", True)
            if not native and isinstance(additional, dict) and additional:
                pending = [node]
                while pending:
                    value = pending.pop()
                    if isinstance(value, dict):
                        if "$ref" in value or "$dynamicRef" in value:
                            raise ValueError("dictionary schema requires reference resolution")
                        pending.extend(value.values())
                    elif isinstance(value, list):
                        pending.extend(value)
                text = json.dumps(node, separators=(",", ":"), allow_nan=False)
                return {"kind": "json-type", "jsonSchema": {"kind": "inline", "text": text}}
            props = [{"name": k, "type": shape(v), "required": k in node.get("required", [])}
                     for k, v in node.get("properties", {}).items()]
            if native:
                record = {"kind": "record", "properties": props}
                if additional is not False:
                    record["additionalProperties"] = shape({} if additional is True else additional)
                return record
            return {"kind": "record", "properties": props, "open": additional is not False}
        if kind not in ("integer", "string", "number", "boolean"):
            raise ValueError(f"unsupported signature scalar {kind}")
        value = {"kind": "scalar", "of": "bool" if kind == "boolean" else kind}
        if facets := {k: v for k, v in node.items() if k != "type"}:
            value["constraints"] = facets
        return value

    def description(node):
        md = dict(node.get("$metadata", {}))
        result = {}
        if "description" in md:
            result["about"] = md.pop("description")
        if md:
            result["metadata"] = md
        return result

    def ref(name):
        return {"id": prefix + "/" + name}

    members, reps = {}, []
    for parts, group, item in declarations(doc):
        if group == "beadSchemas":
            continue
        name, = parts
        address = ref(MOUNTS.get(name, name) if group == "operations" else name)
        if address in members.values():
            raise ValueError(f"duplicate installed address for {name}")
        members[name] = address
        body = {"packageAuthority": authority, "memberName": name}
        info = description(item)
        if "about" in info:
            body["about"] = info.pop("about")
        if group == "operations":
            kind = "Operation"
            entry = operations["memory/" + name]
            entry["installedId"] = address["id"]
            args = definitions[entry["arguments"].split("/")[-1]]["properties"]
            params = [{"name": k, "type": shape(args[k]), "required": not v.get("optional"),
                       **description(v), **({"default": v["default"]} if "default" in v else {})}
                      for k, v in item["parameters"].items()]
            sig = {"parameters": params}
            for role in ("success", "failure"):
                if role in entry:
                    sig[role] = shape({"$ref": entry[role]})
            if "returns" in item:
                sig["returns"] = description(item["returns"])
            body["signature"] = sig
            body.update({k: item[k] for k in ("safe", "idempotent", "about") if k in item})
        else:
            kind = "BeadType"
            chain, cursor = [], name
            while cursor in doc["beadTypes"]:
                cursor = doc["beadTypes"][cursor]["refines"]
                chain.append({"authority": model if cursor == "model.Bead" else authority,
                              "type": cursor.split(".")[-1]})
            body.update(refines=chain[0], supertypes=chain)
            if item.get("abstract"):
                body["abstract"] = True
            record = shape(definitions["memory." + name])
            stored = {p["name"]: p for p in record["properties"]}
            props = []
            for key, field in item["properties"].items():
                if field.get("access") == "computed":
                    target = {"kind": "ref"}
                    if field["type"] == "bool":
                        target = {"kind": "scalar", "of": "bool"}
                    elif field["type"] == "set":
                        target = {"kind": "set", "element": target}
                    elif field["type"] != "core.ref":
                        raise ValueError(f"unsupported computed field {key}")
                    prop = {"name": key, "access": "computed", "type": target, "required": True}
                else:
                    prop = stored[key]
                    if field.get("access") == "readonly":
                        prop["access"] = "readonly"
                    if family := field.get("$metadata", {}).get(RELATIONSHIP):
                        link = {"kind": "link", "compact": True,
                                "relationship": {"authority": authority, "type": family}}
                        prop["type"] = ({"kind": "set", "element": link}
                                        if field["type"] == "set" else link)
                props.append(prop | description(field))
            record["properties"] = props
            record.update({k: item[k] for k in ("title", "body", "show", "list") if k in item})
            body["bodySchema"] = record
        reps.append({"id": members[name], "type": kind, "authority": model, "body": body, **info})
    package = {"id": {"id": prefix}, "type": "Package", "authority": model,
               "body": {"name": "memory", "version": doc["version"], "packageAuthority": authority,
                        "imports": {k: {"id": "sys/packages/" + k} for k in doc["imports"]},
                        "members": members}, "metadata": doc["$metadata"]}
    return [package, *reps]
