"""Read-only #1329 report. No command or location is taken from a submitted report."""
import argparse
from collections import Counter
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import re
import subprocess
import sys

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
V3 = ROOT / "conformance/v3"
sys.path.insert(0, str(V3))
from public_set1 import check_revision_targets, require

COMMAND = "python3.11 -B conformance/quality/revisions.py"
WIRE = "specs/src/packages/core/wire.lumen.md#unpinned"
CORE = "specs/src/packages/core/core.lumen.md#write-atomic"
PROFILES = ("set1", "combined")
# Commands for other layers stay absent until there are matched public inputs.
PENDING = (
    ("reflection", "Compiler", ["installed Core"], "Retain the revision intersection in live descriptors."),
    ("wire", "Wire", ["Core Call"], "Reject null and pinned write targets with bare 400 before dispatch."),
    ("state", "State", ["versioned writes"], "Refusals preserve head, history and effects. Valid guards commit once."),
    ("client", "CLI", ["Core bindings"], "Use the compatible binding once, keeping guards separate from pins."),
    ("provider", "Services", ["versioned writes"], "Demonstrate guarded writes and pinned reads on both mounts."),
    ("interop", "Integration", ["matched builds"], "Correlate argv, HTTP, exit and durable effects on both mounts."),
)


def digest(data):
    return sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def inputs():
    paths = ["conformance/quality", "conformance/v3/public_set1.py", "conformance/v3/COMBINED.md",
             "conformance/v3/combined-identities.json", "conformance/v3/set1.sha256",
             "specs/generated/set1", "specs/generated/combined", "specs/src"]
    require(not git("status", "--porcelain", "--untracked-files=all", "--", *paths),
            "commit the pilot and its inputs before reporting")
    producer, = re.findall(r"Lumen `([0-9a-f]{40})` produced", (V3 / "COMBINED.md").read_text())
    index = (V3 / "combined-identities.json").read_bytes()
    return {"commit": git("rev-parse", "HEAD"), "declaredCompiler": producer,
            "manifests": {"set1": (V3 / "set1.sha256").read_text().strip(),
                          "combined": json.loads(index)["manifest"]},
            "identityIndex": digest(index), "python": sys.version.split()[0],
            "jsonschema": version("jsonschema"), "client": None, "provider": None}


def profile(name, pin):
    folder = ROOT / "specs/generated" / name
    raw = (folder / "manifest.json").read_bytes()
    require(digest(raw) == pin, "stale manifest")
    manifest = json.loads(raw)
    # Read only fixed paths from the checkout, never follow input-supplied URLs.
    payload = {}
    for filename in ("operations.json", "set1.schema.json"):
        data = (folder / filename).read_bytes()
        require(digest(data) == manifest["sha256"][filename], "stale payload")
        payload[filename] = json.loads(data)
    for clause in (WIRE, CORE):
        filename = clause.split("#")[0]
        require(digest((ROOT / filename).read_bytes()) == manifest["sources"][filename], "stale source")
    return payload["set1.schema.json"], payload["operations.json"]


def cases():
    for action, extra in (("show", {}), ("update", {"body": {"kind": "merge", "value": {"title": "new"}}}),
                          ("preview", {"dryRun": True}), ("delete", {"dryRun": False})):
        operation = "core/" + ("delete" if action == "preview" else action)
        for guard in ([False] if action == "show" else [False, True]):
            for label, fields in (("omitted", {}), ("pin", {"rev": "r7"}),
                                  ("null", {"rev": None}), ("boolean", {"rev": False})):
                args = {"target": {"id": "a", **fields}, **extra}
                if guard:
                    args["ifRevision"] = "r7"
                valid = label == "omitted" or (action == "show" and label == "pin")
                yield f"{action}-{'guard' if guard else 'plain'}-{label}", operation, args, valid


def assess(schema, catalog):
    validator = Draft202012Validator(schema)
    observed = {}
    for key, operation, args, valid in cases():
        ref = catalog[operation]["arguments"]
        require(ref.startswith("#/$defs/"), "expected local arguments")
        accepts = validator.evolve(schema={"$ref": ref}).is_valid(args)
        observed[key] = (valid, accepts)
    # A validator that rejects every write has not demonstrated a correct refusal.
    for key, (valid, accepts) in observed.items():
        positive = key.rsplit("-", 1)[0] + "-omitted"
        if valid != accepts:
            yield key, valid, accepts, "failed"
        elif not observed[positive][1]:
            yield key, valid, accepts, "blocked"
        else:
            yield key, valid, accepts, "passed"


def report(pins):
    rows = []

    def add(key, layer, owner, required, command, expected, observations, verdict, references):
        rows.append({"id": "1329-" + key, "issue": 1329, "clause": [WIRE, CORE], "layer": layer,
                     "requiredCapabilities": required, "owner": owner, "command": command,
                     "expected": expected, "evidence": {"inputs": pins, "verdict": verdict,
                     "observations": observations, "references": references}})

    for name in PROFILES:
        refs = ["specs/generated/" + name + "/" + f for f in ("manifest.json", "operations.json", "set1.schema.json")]
        results_by_key = {}
        try:
            schema, operations = profile(name, pins["manifests"][name])
            results_by_key = {k: (actual, verdict) for k, _, actual, verdict in assess(schema, operations)}
            check_revision_targets(schema, operations)
        except Exception as exc:
            # Retain independent observations even when the shared check rejects the bundle.
            error = type(exc).__name__
        else:
            error = None
        for key, _, _, expected in cases():
            actual, verdict = results_by_key.get(key, (None, "blocked"))
            add(name + "-" + key, "schema", "Contracts", [name], COMMAND,
                {"accepted": expected}, {"accepted": actual}, verdict, refs)
        add(name + "-shared", "schema", "Contracts", [name], COMMAND, "Shared revision assertions pass",
            error or "passed", "failed" if error else "passed", refs + ["conformance/v3/public_set1.py"])
    for layer, owner, required, expected in PENDING:
        add(layer, layer, owner, required, None, expected, "Requires separate public evidence", "blocked", [])
    return rows


def unique_fields(pairs):
    # The decoder has already unescaped each name, including nested objects.
    result = {}
    for name, value in pairs:
        require(name not in result, "duplicate evidence field")
        result[name] = value
    return result


def verify(rows, expected):
    # Equality to a fresh run, including types, prevents copying a schema
    # observation into a live row or replaying a report after an input change.
    def encode(value):
        return json.dumps(value, sort_keys=True, allow_nan=False)
    require(encode(rows) == encode(expected), "different evidence, case set or inputs")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", type=Path, help="compare a saved JSON array with a fresh run")
    parser.add_argument("--summary", type=Path, help="append a fixed-format Markdown summary")
    args = parser.parse_args()
    rows = report(inputs())
    if args.verify:
        verify(json.loads(args.verify.read_bytes(), object_pairs_hook=unique_fields), rows)
    else:
        print(json.dumps(rows, indent=2))
    counts = Counter(row["evidence"]["verdict"] for row in rows)
    if args.summary:
        with args.summary.open("a") as out:
            print("### #1329 revision evidence · required offline checks\n", file=out)
            print("| Layer | Passed | Failed | Blocked |\n|---|---:|---:|---:|", file=out)
            for layer in dict.fromkeys(row["layer"] for row in rows):
                n = Counter(row["evidence"]["verdict"] for row in rows if row["layer"] == layer)
                print(f"| {layer} | {n['passed']} | {n['failed']} | {n['blocked']} |", file=out)
            print("\nNo live client, service or interoperability verdict.", file=out)
    return int(counts["failed"] > 0 or any(row["layer"] == "schema" and
               row["evidence"]["verdict"] != "passed" for row in rows))


if __name__ == "__main__":
    sys.exit(main())
