"""Check draft extension indexes offline. Never execute corpus inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXTRACT = ROOT / "scripts/lumen-md-extract.py"


def require(condition, context):
    if not condition:
        raise ValueError(context)


def local(base, path):
    target = (base / path).resolve()
    require(not Path(path).is_absolute() and target.is_relative_to(base.resolve()), path)
    return target


def check(file, ids, write):
    base = file.parent
    data = json.loads(file.read_bytes())
    name = data["id"]
    require(name == base.parent.name and base.name == "v" + data["version"], file)
    source, = data["sources"]
    src = local(base, source)
    for path in data["informative"]:
        require(local(base, path).is_file(), path)
    corpus = local(base, data["corpus"])
    index = json.loads(corpus.read_bytes())
    require(index["schemaVersion"] == 1 and index["cases"], corpus)
    for case in index["cases"]:
        key = case["id"]
        require(key.startswith(f"{name}@{data['version']}/") and key not in ids, key)
        ids.add(key)
        heading = case["clause"].split("#")[-1]
        require(case["clause"] == source + "#" + heading and
                "## " + heading.replace("-", " ") in src.read_text().lower(), key)
        raw = local(corpus.parent, case["path"]).read_bytes()
        require(hashlib.sha256(raw).hexdigest() == case["sha256"], key)
        require(set(json.loads(raw)) == {"scenario", "expected"}, key)
    if file.is_relative_to(ROOT / "extensions/packages"):
        code = subprocess.check_output([sys.executable, EXTRACT, src], text=True)
        paths = re.findall(r"^---bdp.path: (\S+)$", code, re.M)
        ops = re.findall(r"^(?:readonly )?operation (\w+)\(", code, re.M)
        require(ops and len(set(ops)) == len(ops) and
                paths == [name + "/" + op for op in ops], src)
        require(data["generated"] == ["generated/operations.json"], file)
        dest = local(base, data["generated"][0])
        output = (json.dumps({"paths": paths}, indent=2) + "\n").encode()
        if write:
            dest.parent.mkdir(exist_ok=True)
            dest.write_bytes(output)
        require(dest.read_bytes() == output, dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    ids = set()
    args = parser.parse_args()
    for file in sorted((ROOT / "extensions").rglob("manifest.json")):
        check(file, ids, args.write)
    require(ids, "missing extension cases")
    print(f"Checked {len(ids)} pilot cases")
