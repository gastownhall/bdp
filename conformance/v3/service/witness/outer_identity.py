"""Independent outer Model identity diagnostic for the RC6 engineering pin."""

import sys
from pathlib import Path

from .frozen import canonical
from .rust_surface import WRITES, run
from .service_cases import decode, require
from .set1_protocol import exchange
from .set1_stdlib import FOUR_KEYS


def resolves(rep, declaration, authority, bindings):
    """Bindings map exact, point-verified local type addresses to Model names."""
    name = rep.get("type")
    if rep.get("authority") != authority:
        return False
    return name == declaration or bindings.get(name) == declaration


def probe(port, mount, report, schema, ops, authorities):
    def get(path):
        status, _, raw = exchange(port, path, base="/")
        require(status == 200, "unreadable " + path)
        return decode(raw)

    model = authorities["model"]
    require(get("")["revision"] == report["tooling"], "discovery drift")
    types = get("-/types")
    operations = get("-/operations")
    points = {}
    for rep in types + operations:
        ident = rep["id"]["id"]
        require(ident not in points, "ambiguous ID")
        points[ident] = get(ident)
        require(canonical(points[ident]) == canonical(rep), "GET mismatch")
    bindings = {}
    for t in types:
        b = t["body"]
        if b.get("packageAuthority") == model:
            bindings[t["id"]["id"]] = b["memberName"]
    require(
        {"BeadType", "Operation"} <= set(bindings.values()),
        "missing Model declarations",
    )
    for pkg in get("-/list"):
        body = pkg.get("body") or {}
        if (
            not isinstance(body, dict)
            or body.get("packageAuthority") != model
            or "members" not in body
        ):
            continue
        local = pkg["id"]["id"]
        require(canonical(get(local)) == canonical(pkg), "binding GET mismatch")
        for name in ("Operation", "BeadType"):
            target = body["members"][name]
            require(
                set(target) == {"id"} and bindings.get(target["id"]) == name,
                "invalid mapping",
            )
            key = local + "/" + name
            require(bindings.get(key, name) == name, "ambiguous binding")
            bindings[key] = name
    expected = {
        p + "/" + n
        for p in ("model", "core")
        for n in report["distribution"][p]["beadTypes"]
    }
    expected.update(FOUR_KEYS - WRITES if mount == "git" else FOUR_KEYS)
    checks = {}
    observed = {}
    for collection, decl in [(types, "BeadType"), (operations, "Operation")]:
        for rep in collection:
            b = rep["body"]
            pkg = next(
                (p for p, a in authorities.items() if b.get("packageAuthority") == a),
                None,
            )
            if not pkg:
                continue
            key = pkg + "/" + b["memberName"]
            require(
                key in expected and key not in checks, "unexpected or duplicate member"
            )
            checks[key] = resolves(rep, decl, model, bindings)
            pair = {"authority": rep.get("authority"), "type": rep.get("type")}
            if pair not in observed.setdefault(decl, []):
                observed[decl].append(pair)
    require(set(checks) == expected, "missing members")
    return {
        "checks": checks,
        "expectedAuthority": model,
        "observedByDeclaration": observed,
        "verifiedLocalTypes": bindings,
    }


if __name__ == "__main__":
    sys.exit(run(sys.argv[1], Path(sys.argv[2]), sys.argv[3:], witness=probe))
