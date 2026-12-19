"""Collect all independent lanes before returning nonzero on a failure or gap."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from witness.frozen import ROOT, PIN, Contracts, canonical, digest

LANES = ("projected", "provider_catalog", "corpus")


def ids(lane, data):
    if lane == "vectors":
        return [[r["id"] for r in data[k]] for k in ("setup", "checks")]
    if lane == "projected":
        return [[r["case"], r["argv"]] for r in data["rows"]]
    if lane == "provider_catalog":
        return [[r["path"], r["args"], r["duplicate"]] for r in data["cases"]]
    return [[k, [r["id"] for r in v["steps"]]] for k, v in data["cases"].items()]


def check(lane, kind, data, expected, binary_hash):
    if data.get("target", data.get("pin")) != PIN:
        raise ValueError("wrong contract")
    if data.get("sha256", data.get("binary")) != binary_hash:
        raise ValueError("wrong executable")
    actual = ids(lane, data)
    if not actual or canonical(actual) != canonical(expected):
        raise ValueError("missing, duplicate, reordered or changed case")
    if lane == "provider_catalog":
        if kind == "bd":
            with (ROOT/"rc6-inventory.csv").open() as f:
                paths = ["sys/packages/"+r["path"] for r in csv.DictReader(f)]
            if paths != data["installed"]:
                raise ValueError("installed path drift")
        if not data["installed"] or sum(data["lookup"].values()) != len(data["installed"]):
            raise ValueError("lookup coverage")
    if lane == "corpus" and ("blocked" in data or any(
            r["planned"] != len(r["steps"]) for r in data["cases"].values())):
        raise ValueError("blocked corpus")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--bd", type=Path, required=True)
    ap.add_argument("--bdp", type=Path, required=True)
    ap.add_argument("--vectors", action="store_true", help="include local show fixture expansion")
    args = ap.parse_args()
    Contracts()
    expected = json.loads((ROOT/"rc6-lock.json").read_text())["case_ids"]
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    tmp = out/"tmp"
    tmp.mkdir()
    env = dict(os.environ, TMPDIR=str(tmp), V3_CORE_PROFILE="named", PYTHONDONTWRITEBYTECODE="1")
    if env.get("V3_BDP_REPO"):
        env["V3_BDP_REPO"] = os.path.abspath(env["V3_BDP_REPO"])
    report = {"target": PIN, "lock": digest((ROOT/"rc6-lock.json").read_bytes()),
              "harness": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                                  text=True).strip(),
              "dirty": bool(subprocess.check_output(["git", "status", "--porcelain", "--", "."],
                                                     cwd=ROOT)), "jobs": {}}
    for kind in ("bd", "bdp"):
        binary = getattr(args, kind).resolve(strict=True)
        with binary.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        for lane in LANES + (("vectors",) if args.vectors else ()):
            job = lane+"."+kind
            row = report["jobs"][job] = dict(sha256=sha)
            path = out/(job+".json")
            cmd = [sys.executable, "-m", "witness."+lane, kind, str(binary)]
            try:
                with path.open("wb") as stream, (out/(job+".log")).open("wb") as log:
                    run = subprocess.run(cmd, cwd=ROOT, env=env, stdout=stream, stderr=log)
                row.update(exit=run.returncode, evidence=digest(path.read_bytes()))
                data = json.loads(path.read_text())
                check(lane, kind, data, expected[job], sha)
                row["case_ids"] = "matched"
                if lane == "corpus":
                    row["exclusions"] = data["skips"]
            except (KeyError, ValueError, OSError, TypeError) as exc:
                row["error"] = str(exc)[:240]
            print(job, row, flush=True)
            (out/"summary.json").write_text(json.dumps(report, indent=2)+"\n")
    return int(any(job.get("exit") != 0 or "error" in job for job in report["jobs"].values()))


if __name__ == "__main__":
    sys.exit(main())
