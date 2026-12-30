"""Independent advisory #1329 replay. Run a reviewed copy outside the candidate."""
import argparse
import hashlib
from decimal import Decimal
import itertools
import json
import re
import subprocess
import zipfile
import io
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry

BLOCKED = ("reflection", "wire", "state", "client", "provider", "interop")
GAPS = {
    "reflection": "Retain the revision intersection in live descriptors.",
    "wire": "Reject null and pinned write targets with bare 400 before dispatch.",
    "state": "Refusals preserve head, history and effects. Valid guards commit once.",
    "client": "Use the compatible binding once, keeping guards separate from pins.",
    "provider": "Demonstrate guarded writes and pinned reads on both mounts.",
    "interop": "Correlate argv, HTTP, exit and durable effects on both mounts.",
}
PROFILES = ("set1", "combined")
STEPS = {
    "closure-review": {"Refresh GitHub closing references"},
    "revision-report": {
        "Report actual Core arguments and evidence gaps",
        "Challenge attribution and masked refusals",
        "Probe compiler fidelity offline",
        "Challenge synthetic storage observations",
        "Challenge synthetic HTTP observations",
    },
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def unique(items):
    require(len(dict(items)) == len(items), "duplicate key")
    return dict(items)


def invalid(token):
    raise ValueError("invalid JSON number")


def parse(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid, parse_float=Decimal)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def vectors():
    for op, guarded, rev in itertools.product(
        ("show", "update", "preview", "delete"), (False, True),
        ("omitted", "null", "pin", "boolean")
    ):
        if op == "show" and guarded:
            continue
        target = {"id": "a"}
        if rev != "omitted":
            target["rev"] = {"null": None, "pin": "r7", "boolean": False}[rev]
        args = {"target": target}
        if op == "update":
            args["body"] = {"kind": "merge", "value": {"title": "new"}}
        if op in ("preview", "delete"):
            args["dryRun"] = op == "preview"
        if guarded:
            args["ifRevision"] = "r7"
        name = f"{op}-{'guard' if guarded else 'plain'}-{rev}"
        yield name, ("delete" if op == "preview" else op), args, (
            rev == "omitted" or (op == "show" and rev == "pin")
        )


def roster(profile):
    names = {"core/core", "core/wire", "stdlib/stdlib", "model/model",
             "model/distribution", "model/expressions", "model/values"}
    files = {"closure.json", "core.yaml", "model.yaml", "operations.json",
             "schema-refs.json", "set1.schema.json", "stdlib.yaml"}
    if profile == "combined":
        for package in ("annotation", "issue", "memory"):
            names.add(f"{package}/rc7/{package}")
            files.update({package + ".yaml", package + ".members.json"})
        names.update({"issue/rc7/operations", "memory/rc7/operations"})
        files.add("relationships.json")
    sources = {f"specs/src/packages/{name}.lumen.md" for name in names}
    return sources | {"specs/src/protocol.lumen.md"}, files


def read_blobs(head):
    paths = {"conformance/v3/" + name for name in
             ("combined-identities.json", "set1.sha256", "COMBINED.md")}
    for profile in PROFILES:
        sources, files = roster(profile)
        paths.update(sources)
        paths.update(f"specs/generated/{profile}/{name}" for name in files | {"manifest.json"})
    ordered = sorted(paths)
    request = "".join(f"{head}:{path}\n" for path in ordered).encode()
    data = io.BytesIO(subprocess.check_output(
        ["git", "cat-file", "--batch"], input=request, timeout=45))
    result = {}
    for path in ordered:
        header = data.readline().split()
        require(len(header) == 3 and header[1] == b"blob", "missing " + path)
        result[path] = data.read(int(header[2]))
        require(data.read(1) == b"\n", "truncated " + path)
    return result


def replay(head):
    require(re.fullmatch("[0-9a-f]{40}", head), "full commit required")

    blob = read_blobs(head).__getitem__
    index = blob("conformance/v3/combined-identities.json")
    locks = {"combined": parse(index)["manifest"],
             "set1": blob("conformance/v3/set1.sha256").decode().strip()}
    producers = re.findall(rb"Lumen `([a-f0-9]{40})` produced", blob("conformance/v3/COMBINED.md"))
    require(len(producers) == 1, "ambiguous compiler")
    pins = dict(commit=head, manifests=locks, identityIndex=digest(index),
                declaredCompiler=producers[0].decode(), client=None, provider=None)
    cases = {}
    for profile in PROFILES:
        prefix = "specs/generated/" + profile + "/"
        raw = blob(prefix + "manifest.json")
        require(digest(raw) == locks[profile], "stale manifest")
        manifest = parse(raw)
        sources, files = roster(profile)
        require(set(manifest["sources"]) == sources and set(manifest["sha256"]) == files,
                "review changed profile roster")
        for path in sorted(sources):
            require(digest(blob(path)) == manifest["sources"][path], "stale " + path)
        payload = {}
        for path in sorted(files):
            data = blob(prefix + path)
            require(digest(data) == manifest["sha256"][path], "stale " + path)
            if path in ("operations.json", "set1.schema.json"):
                payload[path] = parse(data)
        validator = Draft202012Validator(payload["set1.schema.json"], registry=Registry())
        for key, op, args, expected in vectors():
            ref = "#/$defs/core." + op + ".arguments"
            require(payload["operations.json"]["core/" + op]["arguments"] == ref,
                    "unexpected argument binding")
            observed = validator.evolve(schema={"$ref": ref}).is_valid(args)
            cases[f"1329-{profile}-{key}"] = (expected, observed)
    return pins, cases


def compare(rows, pins, cases):
    shared = {"1329-" + p + "-shared" for p in PROFILES}
    blocked = {"1329-" + layer: layer for layer in BLOCKED}
    require(len(rows) == 64 and {r["id"] for r in rows} == set(cases) | shared | set(blocked),
            "wrong case inventory")
    runtime = rows[0]["evidence"]["inputs"]["python"]
    require(re.fullmatch(r"3[.]11[.][0-9]+", runtime), "review Python version")
    for row in rows:
        key, e = row["id"], row["evidence"]
        require(row["issue"] == 1329 and row["layer"] == blocked.get(key, "schema"), key)
        require(all(e["inputs"][k] == v for k, v in pins.items()), "stale inputs")
        require(e["verdict"] == ("blocked" if key in blocked else "passed"), key)
        require(e["inputs"]["python"] == runtime and e["inputs"]["jsonschema"] == "4.25.1",
                "inconsistent runtime")
        if key in blocked:
            require(row["expected"] == GAPS[blocked[key]] and row["command"] is None
                    and e.get("references") == []
                    and e.get("observations") == "Requires separate public evidence", key)
        if key in cases:
            want, got = cases[key]
            require(want is got and row["expected"]["accepted"] is want
                    and e["observations"]["accepted"] is got, key)
        if key in shared:
            require(e["observations"] == "passed", "shared check incomplete")


def evidence_jobs(jobs):
    # Older standalone runs contain exactly the two original jobs.
    if any(j["workflow_name"] == "Revision evidence pilot" for j in jobs):
        return jobs
    return [dict(j, name=j["name"].removeprefix("evidence / "))
            for j in jobs if j["workflow_name"] == "CI" and j["name"].startswith("evidence / ")]


def inventory(jobs, head):
    require(len(jobs) == len(STEPS) and {j["name"] for j in jobs} == set(STEPS),
            "missing or duplicate job")
    identifiers = [j["id"] for j in jobs]
    require(all(type(i) is int and i > 0 for i in identifiers)
            and len(set(identifiers)) == len(jobs), "invalid job identities")
    for job in jobs:
        require(job["status"] == "completed" and job["workflow_name"] in ("Revision evidence pilot", "CI"),
                "wrong workflow or pending job")
        for field in ("run_id", "run_attempt"):
            require(type(job[field]) is int and job[field] > 0, "invalid " + field)
        require(job["head_sha"] == head and job["conclusion"] == "success", "job incomplete")
        steps = job["steps"]
        require(all(s["status"] == "completed" and s["conclusion"] == "success" for s in steps)
                and STEPS[job["name"]] <= {s["name"] for s in steps}, "incomplete steps")


def hosted(folder, run, pins, cases):
    # Read the operator's independently downloaded metadata, never a file
    # selected by the candidate. Do not extract or run archive contents.
    def read(name):
        return parse((folder / f"{run}-{name}.json").read_bytes())

    jobs, artifacts = read("jobs"), read("artifacts")
    require(jobs["total_count"] == len(jobs["jobs"]) and
            artifacts["total_count"] == len(artifacts["artifacts"]), "incomplete run metadata")
    selected = evidence_jobs(jobs["jobs"])
    inventory(selected, pins["commit"])
    attempts = {j["run_attempt"] for j in selected}
    require(len(attempts) == 1 and all(j["run_id"] == run for j in selected),
            "mixed runs or attempts")
    artifact, = [a for a in artifacts["artifacts"] if a["name"] == "revision-evidence"]
    origin = artifact["workflow_run"]
    require(type(origin["id"]) is int and origin["id"] == run and origin["head_sha"] == pins["commit"]
            and artifact["name"] == "revision-evidence" and artifact["expired"] is False,
            "stale or wrong artifact")
    path = folder / f"{run}.zip"
    require(path.stat().st_size <= 4_000_000, "archive outside pilot limit")
    data = path.read_bytes()
    require(artifact["digest"] == "sha256:" + digest(data), "archive digest")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        require(len(z.namelist()) == 4 and set(z.namelist()) == {
            "fidelity.txt", "effects.txt", "wire.jsonl", "revisions.json"
        }, "incomplete file roster")
        for entry in z.infolist():
            require(0 < entry.file_size <= 4_000_000 and z.read(entry).strip(),
                    "missing or oversized evidence")
        compare(parse(z.read("revisions.json")), pins, cases)
    return {"run": run, "attempt": attempts.pop(), "inventory": "complete",
            "archive": artifact["digest"], "schemaRowsCompared": 56}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("head")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--run", type=int, action="append")
    args = parser.parse_args()
    require(bool(args.folder) == bool(args.run), "supply both folder and run")
    pins, cases = replay(args.head)
    errors = [k for k, (expected, actual) in cases.items() if expected != actual]
    print(json.dumps(dict(inputs=pins, evaluated=len(cases), mismatches=errors,
                          blocked=BLOCKED)))
    require(not errors, "schema mismatch")
    if args.report:
        compare(parse(args.report.read_bytes()), pins, cases)
    for run_id in args.run or []:
        print(json.dumps(hosted(args.folder, run_id, pins, cases)))
