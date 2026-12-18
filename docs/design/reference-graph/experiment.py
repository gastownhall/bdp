"""Materialize the successor proposal without modifying the checkout or RC6 lock."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys

import yaml

BASE = "57f0fbefa703bc54e99109b379be9ee2859a0dbf"
HERE = Path(__file__).resolve().parent
PATCH = HERE / "reference-graph.patch"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def experiment(out):
    out.mkdir(parents=True, exist_ok=False)
    archive = subprocess.check_output(
        ["git", "archive", BASE, "scripts/set1", "specs/src"], cwd=HERE.parents[2]
    )
    subprocess.run(["tar", "-xf", "-"], input=archive, cwd=out, check=True)
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(out.parent))
    for flags in (["--check"], []):
        subprocess.run(["git", "apply", *flags, str(PATCH)], cwd=out, check=True, env=env)
    sys.path.insert(0, str(out / "scripts/set1"))
    from build import IMPORTS, LUMEN, Lower, Projection, encode, packages, read_package

    inputs = out / "specs/src/packages"
    for name in ("issue", "memory"):
        read_package((inputs / name / f"{name}.lumen.md").read_text())
    proposed = inputs / "stdlib-proposed"
    manifest = yaml.safe_load((proposed / "stdlib-proposed.lumen.md").read_text().split("---\n")[1])
    assert manifest["files"] == ["alias.lumen.md"]
    assert not (proposed / "relationship.lumen.md").exists()
    rev = digest(BASE.encode() + PATCH.read_bytes())
    authorities = {k: {"scope": "uri", "id": "urn:experiment:references:" + k, "rev": rev}
                   for k in IMPORTS}
    bound = packages(out)
    lower = Lower(bound)
    docs = {k: lower.package_doc(k, v, authorities) for k, v in bound.items()}
    schema, operations, graph, wire = Projection(docs).compile()
    assert "RelationshipType" not in encode(docs) and "core.rel" not in encode(schema)
    assert "rel" not in docs["core"].get("beadSchemas", {})
    assert set(operations) == {
        "core/show", "core/list", "core/create", "core/update", "core/delete",
        "stdlib/graph", "stdlib/count", "stdlib/query", "stdlib/search",
    }
    artifacts = {k + ".yaml": yaml.safe_dump(v, sort_keys=False) for k, v in docs.items()}
    for name, obj in [("schema", schema), ("operations", operations),
                      ("closure", graph), ("schema-refs", wire)]:
        artifacts[name + ".json"] = encode(obj)
    artifacts["experiment.json"] = encode({
        "base": BASE, "profile": "reference-graph-experiment", "lumenInput": LUMEN,
        "revision": rev, "sha256": {k: digest(v.encode()) for k, v in artifacts.items()},
    })
    for name, text in artifacts.items():
        (out / name).write_text(text)
    subprocess.run(["node", str(HERE / "constraints.cjs"), str(out)], check=True)
    print("Experimental revision", rev)


if __name__ == "__main__":
    experiment(Path(sys.argv[1]).resolve())
