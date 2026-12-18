"""Verify the synthetic Model handoff independently. No installation evidence."""

import json
import re
import subprocess
import sys
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from .frozen import canonical, digest
from .oracle import pin
from .service_cases import decode, require
from .set1_model import Reader

MANIFEST = "83b2a310afca003dc9c0f69575923ac549f2e176c891ef883bf907c0cf1dbc9f"


CANDIDATE = "328dcc843a6d8d18479a5d65c8d023d3d3243529c4aae9938e92dc3719463466"
TOOLING = "9dd3fbd42b7a7c197c5b171a81892eaf5e7a9588"


NESTED = "39215e2528e210ea3eed44c01e4c2b7ddd1d16209aab6f9a9214fb5bfded08d8"
RELATIONSHIP = "5a9c22e745662dee36fcffb4913bd2e2a6a25afee9979f70de45f63edf34baa6"
SEPARATED = "f328443dea8f244bc36bd5d23730fd56f76a7b959305fa6dba801e7d71df436d"
FOUR = "122dfdcda66e97a8bf6b08bd93fe56d48bb733b678cf65700cb52180be4aae8a"
MODEL_RENAME = "ffe88c925bb27c6fea20246383f27ad609c5f91cc6bb3601a130467fcef00679"
WIRE = "3cba332cfb16603cc965bd49fcd5eb4846c8948c"
BUILDERS = {
    MODEL_RENAME: "57f0fbefa703bc54e99109b379be9ee2859a0dbf",
    FOUR: "02486238b82b9c41fe9bc6a6de13597902feda11",
    SEPARATED: "649d1212825e2544a93713ce1d3394371ec3dfa6",
    RELATIONSHIP: "e8dd2af121f438f23ed740f149f8a324025c89ca",
    CANDIDATE: TOOLING,
    NESTED: "b5527d73ff521e91275941ea7e6a23e893d8565a",
}


def declarations(node, parts=(), pointer=""):
    modules = node.get("modules", {})
    operations = node.get("operations", {})
    require(modules.keys().isdisjoint(operations), "module collision")
    for name in [*modules, *operations]:
        require(re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", name), "invalid segment")
    for name in operations:
        yield "/".join((*parts, name)), pointer + "/operations/" + name
    for name, child in modules.items():
        yield from declarations(child, (*parts, name), pointer + "/modules/" + name)


def closure(edges, ref):
    if ref is None:
        return None
    require(ref.startswith("#/$defs/"), "nonlocal role")
    seen = set()
    todo = [ref.removeprefix("#/$defs/")]
    while todo:
        node = todo.pop()
        require(node in edges, "unknown role dependency")
        if node not in seen:
            seen.add(node)
            todo.extend(edges[node])
    return sorted(seen)


def references(v):
    if isinstance(v, list):
        for i in v:
            yield from references(i)
    elif isinstance(v, dict):
        for k, x in v.items():
            if k == "$ref":
                require(x.startswith("#/$defs/"), "external reference")
                yield x.removeprefix("#/$defs/")
            else:
                yield from references(x)


def verify_trial(folder):
    raw = (folder / "manifest.json").read_bytes()
    manifest = digest(raw)
    require(manifest == MANIFEST or manifest in BUILDERS, "trial pin drift")
    m = decode(raw)
    source = BUILDERS[manifest] if manifest == MODEL_RENAME else m["bdp"]
    if manifest == MODEL_RENAME:
        require(
            m["bdp"] == WIRE
            and all(a["rev"] == WIRE for a in m["authorities"].values()),
            "wire identity",
        )
        wire = decode(
            subprocess.check_output(
                [
                    "git",
                    "-C",
                    pin()["repo"],
                    "show",
                    source + ":scripts/set1/rc6-wire.json",
                ]
            )
        )["set1"]
        require(
            len(wire) == 7 and all(m["sha256"][k] == v for k, v in wire.items()),
            "wire drift",
        )
    for path, sha in m["sources"].items():
        require(
            digest(
                subprocess.check_output(
                    ["git", "-C", pin()["repo"], "show", source + ":" + path]
                )
            )
            == sha,
            path,
        )
    if manifest in BUILDERS:
        for name, sha in m["tooling"].items():
            require(
                digest(
                    subprocess.check_output(
                        [
                            "git",
                            "-C",
                            pin()["repo"],
                            "show",
                            BUILDERS[manifest] + ":scripts/set1/" + name,
                        ]
                    )
                )
                == sha,
                name,
            )
    data = {}
    for path, sha in m["sha256"].items():
        data[path] = (folder / path).read_bytes()
        require(digest(data[path]) == sha, path)
    packages = {}
    for n in ["model", "core", "stdlib"]:
        obj = yaml.load(data[n + ".yaml"], Loader=Reader)
        front = data[n + ".package.md"].decode().split("---\n", 2)[1]
        require(
            canonical(obj) == canonical(yaml.load(front, Loader=Reader)),
            n + " format mismatch",
        )
        require(
            obj["package"] == n and obj["authority"] == m["authorities"][n], "identity"
        )
        packages[n] = obj
    for package in packages.values():
        for imp in package.get("imports", {}).values():
            require(
                sum(
                    o["authority"] == imp["authority"]
                    and o["version"] == imp["version"]
                    for o in packages.values()
                )
                == 1,
                "import binding",
            )
    schema = decode(data["set1.schema.json"])
    Draft202012Validator.check_schema(schema)
    defs = schema["$defs"]
    graph = {k: sorted(set(references(v))) for k, v in defs.items()}
    authored = decode(data["closure.json"])
    require(graph.keys() == authored.keys(), "node inventory")
    require(
        all(t in authored for edges in authored.values() for t in edges),
        "dangling source link",
    )
    differing = sum(graph[k] != authored[k] for k in graph)
    require(
        all(t in graph for edges in graph.values() for t in edges), "dangling schema"
    )
    ops = decode(data["operations.json"])
    require(
        set(ops)
        == {n + "/" + key for n, o in packages.items() for key, _ in declarations(o)},
        "operation drift",
    )
    candidate = manifest in BUILDERS
    if candidate:
        require(graph == decode(data["schema-refs.json"]), "schema adjacency")
    if manifest in (FOUR, MODEL_RENAME):
        require(
            {k for k, v in ops.items() if "limits" in v}
            == {"core/list", "core/update", "core/delete"},
            "limits drift",
        )
    roles = 0
    for key, op in ops.items():
        n, label = key.split("/", 1)
        if manifest in (NESTED, RELATIONSHIP, SEPARATED, FOUR, MODEL_RENAME):
            require(
                op["memberPointer"] == "/body/members/" + label.replace("/", "~1"),
                "installed pointer",
            )
            require(
                op["declaration"]
                == n + ".yaml#" + dict(declarations(packages[n]))[label],
                "declaration pointer",
            )
        require(
            op["packageAuthority"] == m["authorities"][n] and op["memberName"] == label,
            "operation identity",
        )
        for kind in (
            ["arguments", "success", "limits"]
            if candidate and "limits" in op
            else ["arguments", "success"]
        ):
            ref = op[kind]
            require(ref is not None, "missing role")
            require(closure(authored, ref) == op[kind + "Closure"], key + " " + kind)
            if candidate:
                require(
                    closure(graph, ref) == op[kind + "SchemaClosure"],
                    key + " schema " + kind,
                )
            roles += int(ref is not None)
    if manifest in (NESTED, RELATIONSHIP, SEPARATED, FOUR, MODEL_RENAME):
        for key in ("stdlib/query", "stdlib/count", "stdlib/search"):
            args = defs[ops[key]["arguments"].split("/")[-1]]
            require(
                "scope" not in args["properties"]
                and "scope" not in args.get("required", []),
                key,
            )
            require(
                "scope"
                not in packages["stdlib"]["operations"][key.split("/")[1]][
                    "parameters"
                ],
                key,
            )
    return {
        **(
            {
                "distribution": {
                    n: {
                        kind: sorted(packages[n][kind])
                        for kind in ("beadTypes", "beadSchemas")
                    }
                    for n in ("core", "stdlib")
                }
            }
            if manifest in (FOUR, MODEL_RENAME)
            else {}
        ),
        **(
            {"source": source, "wireAuthority": WIRE, "wireHashes": wire}
            if manifest == MODEL_RENAME
            else {}
        ),
        "manifest": manifest,
        "tooling": BUILDERS.get(manifest),
        "sourceRoles": roles,
        "schemaRoles": roles if candidate else 0,
        "bdp": m["bdp"],
        "reader": yaml.__version__,
        "pairs": sorted(packages),
        "definitions": len(graph),
        "differentAdjacency": differing,
        "operationCount": len(ops),
        "scopeParameters": [
            k
            for k in ops
            if "scope" in defs[ops[k]["arguments"].split("/")[-1]].get("properties", {})
        ],
        "installation": "not-run",
    }


if __name__ == "__main__":
    print(json.dumps(verify_trial(Path(sys.argv[1])), indent=2))
