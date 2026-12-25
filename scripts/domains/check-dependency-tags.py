"""Compare package-only tag derivation with source, reflection and validation."""
import json
from pathlib import Path
import re
import subprocess
import sys

import yaml


ROOT = Path(__file__).resolve().parents[2]
EXPECTED = """blocks conditional-blocks waits-for parent-child related discovered-from
replies-to relates-to duplicates supersedes authored-by assigned-to approved-by attests
tracks until caused-by validates delegated-from""".split()


def derive(package):
    # Use only the distribution document. Neither the reflected names nor
    # the generated constants participate in deriving this mapping.
    types = package["beadSchemas"]
    assert types["SchedulingDependency"]["refines"] == "Dependency"
    for base in ("Dependency", "SchedulingDependency"):
        assert types[base]["abstract"] is True
        assert "kind" not in types[base]["properties"]
    result = {}
    for name, decl in types.items():
        parent = decl.get("refines")
        if parent not in ("Dependency", "SchedulingDependency") or decl.get("abstract"):
            continue
        assert "kind" not in decl["properties"]
        tag = re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()
        assert tag not in result
        result[tag] = [name, parent]
    vocabulary = [arm["const"] for arm in types["DependencyTypeName"]["anyOf"]]
    assert sorted(vocabulary) == sorted(result)
    return result


def check(folder):
    package = yaml.safe_load((folder / "issue.yaml").read_text())
    tags = derive(package)
    assert sorted(tags) == sorted(EXPECTED)
    source = (ROOT / "specs/src/packages/issue/rc7/issue.lumen.md").read_text()
    union = source.split("type DependencyTypeName is ", 1)[1].split("\n\n", 1)[0]
    assert sorted(re.findall(r'"([^"]+)"', union)) == sorted(tags)
    declarations = re.findall(r"^type (\w+) is (SchedulingDependency|Dependency) \{\}", source, re.M)
    assert sorted(map(list, declarations)) == sorted(tags.values())
    members = json.loads((folder / "issue.members.json").read_text())
    for name, parent in tags.values():
        row, = [r for r in members if r["body"].get("memberName") == name]
        assert row["type"] == "RelationshipType"
        body = row["body"]
        assert body["packageAuthority"] == package["authority"]
        assert body["refines"]["id"] == {"authority": package["authority"], "memberName": parent}
        assert "kind" not in {p["name"] for p in body["bodySchema"]["properties"]}
    subprocess.run(["node", str(Path(__file__).with_name("dependency-tags.cjs")),
                    str(folder / "set1.schema.json")], input=json.dumps(tags), text=True, check=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions are required")
    check(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "specs/generated/combined")
