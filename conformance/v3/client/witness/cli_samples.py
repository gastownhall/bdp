"""Bounded examples from the frozen type inventory. Validate before use."""

import json
from functools import lru_cache
from urllib.parse import urljoin

SCALARS = {
    "string": "v3-marker",
    "integer": 2,
    "number": 0.5,
    "boolean": False,
    "bool": False,
    "text": "v3-marker",
    "any": {"sample": "v3-marker"},
    "null": None,
}
FORMATS = {
    "date-time": "2026-01-01T00:00:00Z",
    "uri": "https://example.invalid/x",
    "duration": "PT1H",
    "date": "2026-01-01",
}


def build(c, ns, schema, depth=0):
    if depth > 10:
        raise ValueError("recursive fixture")
    if "$ref" in schema:
        url, name = schema["$ref"].split("#/$defs/")
        if url:
            ns = next(
                k
                for k, d in c.docs.items()
                if d["$id"] == urljoin(c.docs[ns]["$id"], url)
            )
        return build(c, ns, c.docs[ns]["$defs"][name], depth + 1)
    if "const" in schema:
        return schema["const"]
    if "enum" in schema:
        return schema["enum"][0]
    for tag in ("oneOf", "anyOf"):
        if tag in schema:
            for option in schema[tag]:
                try:
                    return build(c, ns, option, depth + 1)
                except (ValueError, RecursionError):
                    continue
            raise ValueError("no finite branch")
    t = schema.get("type")
    if t == "object" or "properties" in schema:
        return {
            k: build(c, ns, schema["properties"][k], depth + 1)
            for k in schema.get("required", [])
        }
    if t == "array":
        return [
            build(c, ns, schema["items"], depth + 1)
            for _ in range(schema.get("minItems", 0))
        ]
    if t == "string":
        return FORMATS.get(schema.get("format"), "v3-marker")
    return SCALARS.get(t, "v3-marker")


@lru_cache(maxsize=256)
def sample(c, expr):
    if expr.startswith("["):
        return [sample(c, expr[1:-1])]
    if expr.startswith('"'):
        return json.loads(expr.split("|")[0])
    ns, name = expr.split(".", 1)
    base = name.split("<")[0]
    if ns == "builtin":
        return SCALARS[name]
    if base == "rep":
        body = name[4:-1]
        value = dict(
            id=dict(id="demo-sample", rev="r1"),
            type=body.split(".")[-1],
            body=sample(c, body),
        )
    elif base in ("ref", "unpinned"):
        value = dict(id="demo-sample")
    else:
        value = build(c, ns, c.docs[ns]["$defs"][base])
    c.validate(ns + "." + base, value)
    return value
