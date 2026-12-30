"""Offline whole-body contrasts for a bounded subset of reflected BeadTypes.

A consistent result covers body shape only. It does not establish the validity
of defaults, display selectors, access rules or other declaration metadata.
Inputs are decoded JSON. The caller supplies the independently selected bundle,
Model root identity and two separate maps keyed by (authority, memberName).
Samples are (resource ID, resolved member key, whole live body). Never feed
projections, tombstones, operation replies or ad hoc values to this check.
"""
from jsonschema import Draft202012Validator


class Blocked(Exception):
    """No safe interpretation of this declaration in the supported subset."""


def identity(ref):
    return ref["authority"], ref["memberName"]


def lower(node):
    kind = node["kind"]
    if kind == "any":
        return {}
    if kind == "never":
        return {"not": {}}
    if kind == "scalar" and not node.get("constraints") and node["of"] != "bytes":
        return {"type": "boolean" if node["of"] == "bool" else node["of"]}
    if kind == "tuple":
        slots = [lower(item) for item in node["elements"]]
        return {"type": "array", "prefixItems": slots, "minItems": len(slots),
                "maxItems": len(slots)}
    if kind == "record":
        props = node["properties"]
        fields = {p["name"]: lower(p["type"]) for p in props}
        if len(fields) != len(props):
            raise Blocked("duplicate field")
        rest = lower(node["additionalProperties"]) if "additionalProperties" in node else False
        return {"type": "object", "properties": fields, "additionalProperties": rest,
                "required": [p["name"] for p in props if p["required"]]}
    raise Blocked("unsupported schema")


def effective(catalog, key, root, validator):
    """Verify a published effective record. Never revalidate against a closed parent."""
    chain = []
    while True:
        if key in chain:
            raise Blocked("cycle")
        record = catalog.get(key)
        if record is None or not validator.is_valid(record):
            raise Blocked("missing or malformed declaration")
        if (record.get("packageAuthority"), record["memberName"]) != key:
            raise Blocked("identity mismatch")
        chain.append(key)
        if key == root:
            if "refines" in record:
                raise Blocked("unexpected root parent")
            break
        parent = record.get("refines", {})
        if parent.get("kind") != "type-ref" or parent.get("arguments"):
            raise Blocked("unresolved parent")
        key = identity(parent["id"])

    leaf = catalog[chain[0]]
    if leaf.get("abstract"):
        raise Blocked("abstract type")
    original = schema = lower(leaf["bodySchema"])
    for index, member in enumerate(chain):
        declaration = catalog[member]
        if list(map(identity, declaration["supertypes"])) != chain[index + 1:]:
            raise Blocked("inconsistent ancestry")
        parent = lower(declaration["bodySchema"])
        # Narrowing beyond optional-to-required needs a separate implication check.
        if any(schema["properties"].get(k) != v for k, v in parent["properties"].items()):
            raise Blocked("missing or changed inherited field")
        if not set(parent["required"]).issubset(schema["required"]):
            raise Blocked("weakened presence")
        rest = parent["additionalProperties"]
        if rest and schema["additionalProperties"] not in (False, rest):
            raise Blocked("unverified remainder")
        # A descendant can restore a field missing from an intermediate type.
        schema = parent
    return original


def assess(schema, body):
    error = next(Draft202012Validator(schema).iter_errors(body), None)
    if error is None:
        return {"status": "consistent"}
    parts = list(error.absolute_path)
    if error.validator == "required":
        parts.append(next(k for k in error.validator_value if k not in error.instance))
    elif error.validator == "additionalProperties":
        parts.append(min(set(error.instance) - error.schema["properties"].keys()))
    path = "".join("/" + str(k).replace("~", "~0").replace("/", "~1") for k in parts)
    return {"status": "failed", "path": path, "constraint": error.validator}


def observations(bundle, root, declared, trusted, samples):
    """Package result concerns body compatibility only, never declaration equivalence."""
    validator = Draft202012Validator({"$defs": bundle["$defs"], "$ref": "#/$defs/model.BeadType"})
    unseen = set(declared)
    for resource, key, body in samples:
        unseen.discard(key)
        result = {"resource": resource, "type": key}
        for label, catalog in (("declared", declared), ("package", trusted)):
            try:
                result[label] = assess(effective(catalog, key, root, validator), body)
            except Blocked as reason:
                result[label] = {"status": "blocked", "reason": str(reason)}
        yield result
    for key in sorted(unseen):
        yield {"type": key, "status": "untested"}
