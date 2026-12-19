"""Core 0.2.3 profile, from the 5b19f782 and 334454a4 prose.

Keep the older profile's lexical comparison independent. No catalog access.
"""
import hashlib
import json
from . import filtering, reads


def scalar(value):
    if value is None:
        return (1, 0)
    if isinstance(value, bool):
        return (2, value)
    if isinstance(value, (int, float)):
        return (3, value)
    if isinstance(value, str):
        return (4, value)
    return (0, 0)


def equal(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)):
        return (type(a) is type(b) and len(a) == len(b)
                and all(equal(x, y) for x, y in zip(a, b)))
    return scalar(a) == scalar(b)


def matches(row, conditions):
    for cond in conditions:
        if cond["kind"] != "compare":
            if not filtering.satisfies(row, [cond]):
                return False
            continue
        a, b, op = filtering._lookup(row, cond["field"]), cond["value"], cond["op"]
        if a is filtering._ABSENT:
            return False
        if op == "in":
            ok = any(equal(a, v) for v in b)
        elif op in ("eq", "ne"):
            ok = equal(a, b) == (op == "eq")
        else:
            x, y = scalar(a), scalar(b)
            ok = bool(x[0] and x[0] == y[0] and
                      {"lt": x < y, "le": x <= y, "gt": x > y, "ge": x >= y}[op])
        if not ok:
            return False
    return True


def ordered(rows, keys):
    for path, reverse in reversed(keys):
        rows.sort(key=lambda row: scalar(filtering._lookup(row, path)), reverse=reverse)
    return rows


def intrinsic(ident, name, body, revision):
    rev = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    return {"type": name, "body": body, "storageClass": "intrinsic",
            "authority": {"scope": "uri", "rev": revision,
                          "id": "https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md"},
            "id": {"id": ident, "rev": rev}}


def capabilities():
    return {"scope": {"revisionModel": "versioned", "idModel": "permanent",
                      "storageClasses": ["durable", "ephemeral"]},
            "core": {"show": {"selector": False}, "call": {}, "changes": {"sse": True},
                     "put": {"ifAbsent": True, "ifRevision": True,
                             "precondition": True, "revive": False},
                     "enumerate": {"conditions": ["compare", "has", "missing"],
                                   "compactFilter": False, "maxLimit": reads.MAX_LIMIT,
                                   "selector": True, "sort": True},
                     "revisions": {"selector": True},
                     "export": {"selector": True, "revisions": True}}}


def unique(pairs):
    obj = {}
    for name, value in pairs:
        if name in obj:
            raise ValueError("duplicate property")
        obj[name] = value
    return obj


def arguments(raw, named):
    if named:
        if not isinstance(raw, dict):
            raise ValueError("expected argument object")
        return raw
    if not isinstance(raw, list) or not all(
            isinstance(x, dict) and set(x) == {"name", "value"}
            and isinstance(x["name"], str) for x in raw):
        raise ValueError("expected named pairs")
    return unique((x["name"], x["value"]) for x in raw)


def parameters():
    return [{"name": "tags", "required": True,
             "type": {"kind": "array", "element": {"kind": "scalar", "of": "string"}}},
            {"name": "limit", "required": False, "type": {"kind": "scalar", "of": "integer"}}]


def accepts(args):
    return (args.keys() <= {"tags", "limit"} and isinstance(args.get("tags"), list)
            and all(isinstance(t, str) for t in args["tags"])
            and ("limit" not in args or type(args["limit"]) is int))

def selector(params):
    from . import projecting
    try:
        if "select" in params:
            if {"include", "omit", "expand"} & params.keys():
                raise ValueError("ambiguous selector")
            include, omit = projecting.parse_select(params["select"])
        else:
            projecting.check_expand(params.get("expand"))
            include, omit = params.get("include"), params.get("omit")
        return tuple(None if part is None else projecting._pointers(part)
                     for part in (include, omit))
    except projecting.BadSelector as exc:
        raise ValueError(exc.detail) from exc


def project(rep, include, omit):
    """Decide membership by original path, then compact surviving array entries."""
    absent = object()

    def walk(value, path):
        if path and path[0] in ("id", "type"):
            return value
        if any(path[:len(p)] == p for p in omit or []):
            return absent
        whole = include is None or any(path[:len(p)] == p for p in include)
        if not whole and path and not any(p[:len(path)] == path for p in include):
            return absent
        if isinstance(value, dict):
            out = {}
            for key, child in value.items():
                kept = walk(child, path + [key])
                if kept is not absent:
                    out[key] = kept
        elif isinstance(value, list):
            out = []
            for i, child in enumerate(value):
                kept = walk(child, path + [str(i)])
                if kept is not absent:
                    out.append(kept)
        else:
            return value if whole else absent
        return out if out or whole else absent

    return rep if include is None and omit is None else walk(rep, [])
