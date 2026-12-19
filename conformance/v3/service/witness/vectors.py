"""Private fixture expansion experiment. Compile cases locally before starting a server."""
import json
import sys

from jsonschema import Draft202012Validator

from .corpus import Runner, at
from .frozen import ROOT, PIN, Contracts, canonical, digest
from .service_smoke import provider


LIMIT = 128
KINDS = {str:"string", int:"integer", bool:"boolean", dict:"object",
         list:"array", float:"number", type(None):"null"}


def infer(node, schema):
    """Check both arms against the closed fixture vocabulary, without reading a row."""
    if isinstance(node, str) and node.startswith("@/"):
        field = schema
        for part in node[2:].split("/"):
            field = field["properties"][part.replace("~1", "/").replace("~0", "~")]
        return field["type"]
    if isinstance(node, dict):
        if "literal" in node:
            if set(node) != {"literal"}:
                raise ValueError("literal must stand alone")
            return KINDS[type(node["literal"])]
        if "conditional" in node:
            if set(node) != {"conditional", "then", "else"}:
                raise ValueError("conditional needs exactly two branches")
            cond = node["conditional"]
            if not isinstance(cond, str) or not cond.startswith("@/") or infer(cond, schema) != "boolean":
                raise ValueError("condition must be a boolean fixture field")
            left, right = infer(node["then"], schema), infer(node["else"], schema)
            if left != right:
                raise ValueError("branch result types differ")
            return left
        for value in node.values():
            infer(value, schema)
    if isinstance(node, list):
        for value in node:
            infer(value, schema)
    return KINDS[type(node)]


def render(node, item):
    if isinstance(node, str) and node.startswith("@/"):
        return at(item, node[1:])
    if isinstance(node, list):
        return [render(child, item) for child in node]
    if not isinstance(node, dict):
        return node
    if "literal" in node:
        return node["literal"]
    if "conditional" in node:
        if set(node) != {"conditional", "then", "else"}:
            raise ValueError("conditional needs exactly two branches")
        condition = node["conditional"]
        if not isinstance(condition, str) or not condition.startswith("@/"):
            raise ValueError("condition must reference a fixture field")
        test = at(item, condition[1:])
        if type(test) is not bool:
            raise ValueError("expected boolean fixture field")
        return render(node["then" if test else "else"], item)
    return {key: render(value, item) for key, value in node.items()}


def compile_steps(plan):
    if set(plan) != {"schema", "map", "step", "after"} or not isinstance(plan["map"], list):
        raise ValueError("invalid vector plan")
    if not plan["map"] or not all(isinstance(v, dict) for v in plan["map"]):
        raise ValueError("map needs nonempty fixture rows")
    if not isinstance(plan["after"], list) or len(plan["map"]) + len(plan["after"]) > LIMIT:
        raise ValueError("too many fixture cases")
    schema = plan["schema"]
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    infer(plan["step"], schema)
    for item in plan["map"]:
        validator.validate(item)
    steps = [render(plan["step"], item) for item in plan["map"]] + plan["after"]
    names = [s["id"] for s in steps]
    if len(set(names)) != len(names) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError("invalid or duplicate step ID")
    return steps


def run(kind, binary):
    contracts = Contracts()
    folder = ROOT/"vectors"
    plan = (folder/"show.json").read_bytes()
    seeds = (folder/"fixtures.json").read_bytes()
    steps = compile_steps(json.loads(plan))
    setup = json.loads(seeds)[kind]
    if [s["id"] for s in steps] != ["second", "absent", "first", "mixed", "reverse"]:
        raise ValueError("show coverage changed")
    expanded = canonical(setup + steps).encode()
    with provider(kind, binary) as (port, sha):
        runner = Runner(port, contracts)
        runner.setup()
        for step in json.loads(expanded):
            runner.execute(step)
        for row in runner.rows[len(setup):]:
            value = runner.saved[row["id"]]
            if isinstance(value, dict):
                for key in ("found", "missing"):
                    if isinstance(value.get(key), list):
                        row[key] = [v.get("ref") for v in value[key] if isinstance(v, dict)]
        result = dict(target=PIN, advertised=runner.revision, binary=sha, provider=kind,
                      expanded_sha256=digest(expanded), vectors=digest(plan), fixtures=digest(seeds),
                      setup=runner.rows[:len(setup)], checks=runner.rows[len(setup):])
    print(json.dumps(result, indent=2))
    return int(any(r["errors"] for r in runner.rows))


if __name__ == "__main__":
    sys.exit(run(*sys.argv[1:]))
