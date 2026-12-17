"""Compact three independent CLI traces, enforcing the frozen case inventory."""

import json
import sys
from pathlib import Path

from .cli_package import PIN, Contracts, canonical, digest, fixture, hints, unique


def summarize(c, path, surface):
    raw = Path(path).read_bytes()
    data = json.loads(raw, object_pairs_hook=unique)
    if (
        data["client"] != surface
        or data["target"] != PIN
        or data["catalog"] != digest(canonical(fixture(c)).encode())
        or set(data["rows"]) != set(c.types)
    ):
        raise ValueError("unexpected client, target, fixture, or path set")
    groups = {}

    def add(label, key, result):
        g = groups.setdefault(label, {"passed": 0, "total": 0, "failures": {}})
        g["total"] += 1
        if result["errors"]:
            g["failures"][key] = {k: v for k, v in result.items() if k != "diagnostic"}
        else:
            g["passed"] += 1

    required_scope = set()
    for row in c.calls:
        name = row["path"]
        probes = data["rows"][name]
        labels = {"help", "call", "unknown"}
        if surface != "bd":
            labels.update(hints(row).get("aliases", []))
        if "modeOf" not in hints(row) and any(
            p["required"] and p["type"] != "Scope" for p in row["parameters"]
        ):
            labels.add("missing")
        if any(p["type"] == "Scope" and p["required"] for p in row["parameters"]):
            required_scope.add(name)
        if set(probes) != labels:
            raise ValueError("probe inventory changed at " + name)
        for label, result in probes.items():
            add(
                "aliases" if label.startswith("/") else label,
                label if label.startswith("/") else name,
                result,
            )
    start = "package" if surface == "bd" else "reflected"
    expected = {
        "success",
        "zero",
        "plural",
        "explicit-false",
        "file/stdlib/import",
        "file/stdlib/batch",
        "file/stdlib/createGraph",
    }
    expected.update(start + "/delete/" + str(x) for x in (None, True, False))
    if set(data["extra"]) != expected or set(data["scopes"]) != {
        "annotated",
        "domain",
        "cited",
    }:
        raise ValueError("incomplete control probes")
    for label, result in data["extra"].items():
        add("controls", label, result)
    for label, rows in data["scopes"].items():
        if set(rows) != (required_scope if label == "annotated" else {"stdlib/show"}):
            raise ValueError("incomplete scope controls")
        for name, result in rows.items():
            add(label, name, result)

    def nulls(rows):
        return sum(
            isinstance(r.get("actual"), dict)
            and "scope" in r["actual"]
            and r["actual"]["scope"] is None
            for r in rows
        )

    return dict(
        binary=data["sha256"],
        trace=digest(raw),
        groups=groups,
        inlineNull=nulls(data["rows"][n]["call"] for n in required_scope),
        annotatedNull=nulls(data["scopes"]["annotated"].values()),
        delete=[
            data["extra"][start + "/delete/" + str(x)] for x in (None, True, False)
        ],
    )


if __name__ == "__main__":
    c = Contracts()
    results = {
        k: summarize(c, p, k)
        for k, p in zip(("bd", "bd-reflected", "bdp"), sys.argv[1:], strict=True)
    }
    if results["bd"]["binary"] != results["bd-reflected"]["binary"]:
        raise ValueError("different bd builds")
    print(
        json.dumps(
            dict(
                target=PIN,
                catalog=digest(canonical(fixture(c)).encode()),
                surfaces=results,
            ),
            indent=2,
        )
    )
    sys.exit(
        int(any(g["failures"] for r in results.values() for g in r["groups"].values()))
    )
