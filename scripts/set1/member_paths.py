"""Logical names, JSON Pointers and installed targets are separate domains."""
import re


def segment(name):
    if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", name):
        raise ValueError(f"nested or invalid member segment {name!r}")
    return name


def relative(parts):
    if not parts:
        raise ValueError("empty member path")
    return "/".join(map(segment, parts))


def pointer(*parts):
    return "".join("/" + token.replace("~", "~0").replace("/", "~1") for token in parts)


def declarations(doc, parts=(), imports=None):
    """Traverse an already assembled package. Reopenings must merge before this step."""
    if imports is None:
        imports = set(doc.get("imports", {}))
    modules = doc.get("modules", {})
    seen = set()
    for group in ("beadSchemas", "beadTypes", "relationshipTypes", "operations"):
        for name, item in doc.get(group, {}).items():
            path = (*parts, segment(name))
            if name in seen or name in modules:
                raise ValueError(f"duplicate member {relative(path)}")
            seen.add(name)
            yield path, group, item
    for name, child in modules.items():
        if name in imports:
            raise ValueError(f"ambiguous qualifier {name}")
        yield from declarations(child, (*parts, segment(name)), imports)


def resolve(members, member):
    """Resolve one current local ID from an already authorized complete binding."""
    ids = set()
    for key, address in members.items():
        relative(key.split("/"))
        if (not isinstance(address, dict) or set(address) != {"id"}
                or not isinstance(address["id"], str) or not address["id"]):
            raise ValueError(f"invalid local address for {key}")
        if address["id"] in ids:
            raise ValueError("duplicate installed ID")
        ids.add(address["id"])
    return members[member]["id"]
