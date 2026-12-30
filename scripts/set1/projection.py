"""Closed-world type linker for the Set 1 engineering profile."""
import re

from member_paths import declarations, pointer, relative

SCALARS = {"string": {"type": "string"}, "number": {"type": "number"},
           "bool": {"type": "boolean"}, "null": {"type": "null"}, "any": {}}
GENERICS = {"model.LocalNode", "model.Traversal", "core.ref", "core.pinned",
            "core.unpinned", "core.rep", "core.rel", "core.Outcome", "core.Result", "core.Edit", "core.Page"}
FACETS = ("default", "minimum", "multipleOf", "format", "pattern", "minItems", "uniqueItems")


def closure(edges, roots):
    found, todo = set(), list(roots)
    while todo:
        key = todo.pop()
        if key not in found:
            found.add(key)
            todo.extend(edges[key])
    return sorted(found)


def schema_refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref":
                if not value.startswith("#/$defs/"):
                    raise ValueError(f"external schema reference {value}")
                yield value[len("#/$defs/"):]
            elif key not in ("const", "default"):
                yield from schema_refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from schema_refs(value)


def check_cycles(edges):
    complete = set()

    def visit(key, active):
        if key in active:
            raise ValueError(f"non-consuming cycle at {key}")
        if key not in complete:
            for target in edges[key]:
                visit(target, active | {key})
            complete.add(key)
    for key in edges:
        visit(key, set())


def ref(name):
    return {"$ref": "#/$defs/" + name}


class Projection:
    def __init__(self, docs):
        self.docs = docs
        self.types, self.defs, self.edges, self.direct = {}, {}, {}, {}
        self.active = set()
        self._access = None
        for package, doc in docs.items():
            for parts, group, item in declarations(doc):
                if group != "operations":
                    if len(parts) != 1:
                        raise ValueError(f"nested type outside build profile: {relative(parts)}")
                    self.types[package + "." + parts[0]] = item

    def access_schema(self, name, mode):
        """Standalone body schema. A merge supplies complete values for selected keys."""
        if mode not in ("read", "create", "replace", "merge"):
            raise ValueError(f"unknown body access mode {mode}")
        package, _, member = name.partition(".")
        if member not in self.docs.get(package, {}).get("beadTypes", {}):
            raise ValueError(f"expected a qualified BeadType name: {name}")
        # Never share cached definitions across access modes or with compile().
        view = type(self)(self.docs)
        view._access = mode
        view.identity = {}
        view.define(name, [])
        check_cycles(view.direct)
        root = dict(view.parent(name))
        if mode == "merge":
            # Omission is local to the outer delta, even on a recursive body.
            root.pop("required", None)
        wire = {key: set(schema_refs(value)) for key, value in view.defs.items()}
        reachable = closure(wire, schema_refs(root))
        return {"$schema": "https://json-schema.org/draft/2020-12/schema",
                "$defs": {key: view.defs[key] for key in reachable}, **root}

    def instance(self, package, node, env, owner, guarded):
        name = node["type"]
        args = node.get("arguments", [])
        if name in env or name in SCALARS:
            if args:
                raise ValueError(f"unexpected type arguments on {name}")
            key = env.get(name, name)
        else:
            if "." in name and name.split(".")[0] not in self.docs[package].get("imports", {}):
                raise ValueError(f"undeclared import {name}")
            target = name if "." in name else package + "." + name
            if target not in self.types:
                raise ValueError(f"unresolved type {target}")
            # Arguments participate in source closure even when ref<T> erases T.
            actual = []
            for arg in args:
                if set(arg) - {"type", "arguments"} or "type" not in arg:
                    raise ValueError("only named type arguments supported")
                actual.append(self.instance(package, arg, env, owner, True))
            key = self.define(target, actual)
        if key not in SCALARS:
            self.edges[owner].add(key)
            if not guarded:
                self.direct[owner].add(key)
        return key

    def define(self, target, args):
        node = self.types[target]
        params = list(node.get("typeParameters", {}))
        if len(args) != len(params):
            raise ValueError(f"wrong arity for {target}")
        if params and target not in GENERICS:
            raise ValueError(f"unsupported generic {target}")
        key = target + "".join("__" + a for a in args)
        if key in self.defs:
            if self.identity[key] != (target, args):
                raise ValueError(f"specialization collision {key}")
            return key
        if target in self.active:
            raise ValueError(f"expanding generic {target}")
        self.active.add(target)
        self.identity[key] = (target, args)
        self.defs[key] = None
        self.edges[key], self.direct[key] = set(args) - SCALARS.keys(), set()
        result = self.schema(target.split(".")[0], node, dict(zip(params, args)), key)
        if target == "model.AbsoluteUri":
            result["pattern"] = "^[A-Za-z][A-Za-z0-9+.-]*:"
        if target == "model.integer":
            result["type"] = "integer"
        if target in {"core.Created", "core.Updated", "core.Deleted", "core.CallEnter", "core.CallLeave"}:
            name = target.split(".")[1]
            result["properties"]["kind"] = {"const": re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()}
            result.setdefault("required", []).append("kind")
        self.defs[key] = result
        self.active.remove(target)
        return key

    def selects_arm(self, inherited, field):
        """Recognize a required literal discriminator over a named tagged union."""
        if not isinstance(inherited, dict) or "$ref" not in inherited:
            return False
        tag = field.get("properties", {}).get("kind", {}).get("const")
        if not isinstance(tag, str) or field != {
            "properties": {"kind": {"const": tag}}, "additionalProperties": {"type": "any"}
        }:
            return False
        key = inherited["$ref"].removeprefix("#/$defs/")
        return tag in self.types.get(key, {}).get("arms", {})

    def parent(self, key):
        seen = set()
        while key not in seen:
            seen.add(key)
            value = self.defs.get(key)
            if not value:
                break
            if value.get("type") == "object":
                return value
            if "$ref" not in value:
                break
            key = value["$ref"].split("/")[-1]
        raise ValueError(f"cyclic or non-record parent {key}")

    def schema(self, package, node, env, owner, guarded=False):
        def lower(value, consumed=guarded):
            return self.schema(package, value, env, owner, consumed)

        if "properties" in node:
            props, required, excluded = {}, [], []
            inherited_extra = False
            if "refines" in node:
                base = {"type": node["refines"], "arguments": node.get("arguments", [])}
                parent = self.parent(self.instance(package, base, env, owner, False))
                inherited_extra = parent.get("additionalProperties", True)
                props.update(parent["properties"])
                required.extend(parent.get("required", []))
                excluded.extend(parent.get("propertyNames", {}).get("not", {}).get("enum", []))
            for name, field in node["properties"].items():
                if (name in props or name in excluded) and not (
                        (owner.startswith(("core.pinned__", "core.unpinned__")) and name == "rev")
                        or (name not in excluded and self.selects_arm(props.get(name), field))):
                    raise ValueError(f"unsupported refinement {owner}.{name}")
                managed = self._access is not None and "access" in field
                if managed:
                    if field["access"] not in ("computed", "readonly"):
                        raise ValueError(f"unknown access for {owner}.{name}")
                    if self._access != "read":
                        excluded.append(name)
                        continue
                narrowed = lower(field, True)
                # A refinement must satisfy the inherited field too. For
                # unpinned<T>, Rev and null intersect only by omitting rev.
                if name in props and props[name] != narrowed:
                    native = "never" in self.types.get("model.BeadSchema", {}).get("arms", {})
                    if (native and name == "rev" and props[name] == ref("model.Rev")
                            and narrowed == {"type": "null"}
                            and self.defs["model.Rev"].get("type") == "string"):
                        narrowed = False
                    else:
                        narrowed = {"allOf": [props[name], narrowed]}
                props[name] = narrowed
                if not managed and not field.get("optional") and name not in required:
                    required.append(name)
            extra = lower(node["additionalProperties"], True) if "additionalProperties" in node else False
            # Closing the record or repeating the same constraint is safe.
            # Do not guess at subtyping between arbitrary schemas.
            if (isinstance(inherited_extra, dict) and inherited_extra
                    and extra is not False and extra != inherited_extra):
                raise ValueError(f"unproved typed rest refinement in {owner}")
            result = {"type": "object", "properties": props, "additionalProperties": extra}
            if excluded:
                # Preserve denied keys across refinement, including an open child.
                result["propertyNames"] = {"not": {"enum": excluded}}
            if required:
                result["required"] = required
        elif "arms" in node:
            arms = []
            for tag, item in node["arms"].items():
                arm = lower(item)
                arm["properties"]["kind"] = {"const": tag}
                arm.setdefault("required", []).append("kind")
                arms.append(arm)
            result = {"oneOf": arms}
        elif "anyOf" in node:
            result = {"anyOf": [lower(v) for v in node["anyOf"]]}
        elif "const" in node:
            result = {"const": node["const"]}
        elif node["type"] == "never":
            if node.get("arguments") or any(k in node for k in FACETS):
                raise ValueError(f"invalid never schema in {owner}")
            return False
        elif node["type"] == "tuple":
            model = self.types.get("model.BeadSchema")
            if model is not None and "tuple" not in model.get("arms", {}):
                raise ValueError(f"{owner}: linked Model lacks tuple")
            if any(key in node for key in (*FACETS[1:], "maxItems", "arguments")):
                raise ValueError(f"{owner}: unsupported tuple constraint")
            slots = node.get("elements")
            if not isinstance(slots, list) or len(slots) < 2 or "items" in node:
                raise ValueError(f"{owner}: expected at least two tuple positions")
            result = {"type": "array", "prefixItems": [lower(e, True) for e in slots],
                      "minItems": len(slots), "maxItems": len(slots)}
        elif node["type"] == "stream":
            # The slot has an item schema but no complete JSON value.
            result = {"not": {}, "x-bdp-stream": True}
        elif node["type"] in ("array", "sequence"):
            result = {"type": "array", "items": lower(node["items"], True)}
            if node["type"] == "sequence":
                result["x-bdp-sequence"] = True
        else:
            key = self.instance(package, node, env, owner, guarded)
            result = dict(SCALARS[key]) if key in SCALARS else ref(key)
        result.update((k, node[k]) for k in FACETS if k in node)
        return result

    def compile(self):
        self.identity = {}
        for target, node in self.types.items():
            if not node.get("typeParameters"):
                self.define(target, [])
            elif target not in GENERICS:
                raise ValueError(f"unsupported generic {target}")
        operations = {}
        for package, doc in self.docs.items():
            for parts, group, op in declarations(doc):
                if group != "operations":
                    continue
                name = relative(parts)
                tokens = [t for module in parts[:-1] for t in ("modules", module)]
                path = f"{package}/{name}"
                entry = {"packageAuthority": doc["authority"], "memberName": name,
                         "transport": {"core/show": "GET", "core/export": "GET",
                                       "core/import": "POST"}.get(path, "Call"),
                         "memberPointer": pointer("body", "members", name),
                         "declaration": package + ".yaml#" + pointer(*tokens, group, parts[-1])}
                if "responseFormat" in op:
                    entry["responseFormat"] = op["responseFormat"]
                else:
                    entry["responseFormat"] = ["json", "markdown"] if path != "core/show" else ["markdown", "json"]
                    if path != "core/show":
                        entry["requestFormat"] = ["json"]
                roots = {"arguments": {"properties": op["parameters"]}, "success": op["success"]}
                for role, key in (("arguments", "requestItem"), ("success", "responseItem")):
                    root = roots[role]
                    slots = [(None, root), *root.get("properties", {}).items()]
                    for field, schema in slots:
                        if schema.get("type") in ("sequence", "stream"):
                            if role == "success" and field is not None:
                                raise ValueError("sequence must be the entire success")
                            offers = [] if schema["type"] == "stream" else ["json"]
                            if role == "arguments":
                                entry["requestFormat"] = offers + ["jsonl"]
                            else:
                                entry["responseFormat"] = (offers + ["markdown"] if offers else []) + ["jsonl", "sse"]
                            entry[key + "Field"] = field
                            roots[key] = schema["items"]
                # Backup files already contain their own opening and closing
                # records. Their intrinsic bindings override Call offers.
                if path == "core/export":
                    entry.pop("requestFormat", None)
                    entry["responseFormat"] = ["jsonl"]
                elif path == "core/import":
                    entry["requestFormat"] = ["jsonl"]
                    entry["responseFormat"] = ["json"]
                if path in ("core/types", "core/operations", "core/revisions", "core/changes"):
                    entry["transport"] = "GET"
                    entry.pop("requestFormat", None)
                    entry["responseFormat"] = {
                        "core/revisions": ["json", "jsonl"],
                        "core/changes": ["jsonl", "sse"],
                    }.get(path, ["markdown", "json", "jsonl"])
                elif path == "core/invoke":
                    entry.pop("requestFormat", None)
                    entry.pop("responseFormat", None)
                    entry.update(transport="Dispatch", intrinsic="call")
                if "limits" in op:
                    roots["limits"] = op["limits"]
                for role, value in roots.items():
                    key = ".".join((package, *parts, role))
                    self.edges[key], self.direct[key] = set(), set()
                    self.defs[key] = self.schema(package, value, {}, key)
                    entry[role] = ref(key)["$ref"]
                    entry[role + "Closure"] = closure(self.edges, [key])
                operations[path] = entry
        check_cycles(self.direct)
        wire = {k: sorted(set(schema_refs(v))) for k, v in self.defs.items()}
        for key, targets in wire.items():
            if set(targets) - set(closure(self.edges, [key])):
                raise ValueError(f"schema escapes source closure at {key}")
        for entry in operations.values():
            for role in ("arguments", "success", "limits", "requestItem", "responseItem"):
                if role in entry:
                    entry[role + "SchemaClosure"] = closure(wire, [entry[role].split("/")[-1]])
        return ({"$schema": "https://json-schema.org/draft/2020-12/schema",
                 "$defs": self.defs}, operations, {k: sorted(v) for k, v in self.edges.items()}, wire)
