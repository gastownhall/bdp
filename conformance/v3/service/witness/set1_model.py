"""Independent closed subset for record properties and alias resolution."""

import json
import re
from pathlib import Path

import yaml

from .frozen import canonical, digest
from .service_cases import require


class Reader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = {}
        for key, value in node.value:
            k = self.construct_object(key, deep=True)
            require(
                isinstance(k, str) and k not in result, "duplicate or non-string key"
            )
            result[k] = self.construct_object(value, deep=True)
        return result


def analyze(doc):
    front = doc.read_text().split("---\n", 2)
    require(len(front) == 3 and not front[0], "missing manifest")
    data = yaml.load(front[1], Loader=Reader)
    canonical(data)
    require(
        set(data) == {"package", "authority", "version", "beadSchemas"},
        "unsupported manifest",
    )
    schemas = data.pop("beadSchemas")
    aliases = {}
    nodes = []
    edges = []

    def edge(src, key, to, **kw):
        require(isinstance(to, str), "unsupported reference")
        edges.append(
            {"from": src, "pointer": "/beadSchemas/" + src + "/" + key, "to": to, **kw}
        )

    for n, d in schemas.items():
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_]*", n), "name")
        if set(d) == {"properties"}:
            form = "record"
            for k, p in d["properties"].items():
                require(
                    set(p) in ({"type"}, {"type", "optional"})
                    and type(p.get("optional", False)) is bool,
                    "property",
                )
                edge(
                    n,
                    "properties/" + k + "/type",
                    p["type"],
                    optional=p.get("optional", False),
                )
        else:
            require(set(d) == {"type"}, "unsupported schema")
            form = "alias"
            aliases[n] = d["type"]
            edge(n, "type", d["type"])
        nodes.append({"module": [], "kind": "beadSchemas", "name": n, "form": form})
    diagnostics = []

    def reject(code, pointer):
        diagnostics.append(
            {
                "phase": "resolution",
                "code": code,
                "document": doc.name,
                "pointer": pointer,
            }
        )

    for e in edges:
        if e["to"] not in schemas:
            reject("unresolved-name", e["pointer"])
    done = set()
    for start in aliases:
        seen = set()
        key = start
        while key in aliases and key not in done:
            seen.add(key)
            if aliases[key] in seen:
                reject("non-consuming-alias-cycle", "/beadSchemas/" + key + "/type")
                break
            key = aliases[key]
        done.update(seen)
    graph = {**data, "nodes": nodes, "edges": edges}
    return {
        "publication": "pass",
        "resolution": "fail" if diagnostics else "pass",
        "installation": "not-run",
        "diagnostics": diagnostics,
        "graph": None if diagnostics else graph,
    }


def run(folder: Path):
    results = []
    for name in ["legal", "cycle"]:
        doc = folder / name / "chain.package.md"
        expected = (folder / name / "expected.json").read_bytes()
        actual = analyze(doc)
        results.append(
            {
                "case": name,
                "input": digest(doc.read_bytes()),
                "oracle": digest(expected),
                "observed": actual,
                "passed": canonical(actual) == canonical(json.loads(expected)),
            }
        )
    return results
