"""Run pinned, isolated client jobs. Compare case identities and red/green transitions."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from .cli_package import PIN, Contracts, canonical, digest, fixture, unique
from .cli_report import summarize
from .cli_values import adverse, success, vectors


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


def identity(binary):
    with open(binary, "rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def index(c, surface, module, path, sha):
    data = read(path)
    if data["client"] != surface or data["sha256"] != sha:
        raise ValueError("client mismatch")
    cases = {}

    def add(name, row):
        if name in cases or not isinstance(row.get("errors"), list):
            raise ValueError("missing verdict or duplicate case " + name)
        cases[name] = row["errors"]

    if module == "projected":
        if data["pin"] != PIN:
            raise ValueError("wrong protocol")
        for row in data["rows"]:
            add("synthetic/" + row["argv"][1] + "/" + row["case"], row)
        roots = ("flora", "kiln") if surface == "bd" else ("find-petal", "inspect-tile")
        if set(cases) != {
            "synthetic/" + k + "/" + v
            for k in roots
            for v in ("help", "omitted", "false", "true", "missing", "unknown")
        }:
            raise ValueError("synthetic inventory")
    elif module == "cli_package":
        summarize(c, path, surface)
        for name, row in data["rows"].items():
            for label, result in row.items():
                add(("alias" if label.startswith("/") else label) + "/" + name, result)
        for name, r in data["extra"].items():
            add("controls/" + name, r)
        for group, rows in data["scopes"].items():
            for name, r in rows.items():
                add(group + "/" + name, r)
    elif module == "cli_values":
        faults = dict(adverse(c))
        expected = digest(canonical([fixture(c), success(c), faults]).encode())
        if data["target"] != PIN or data["fixtures"] != expected:
            raise ValueError("wrong value fixtures")
        with tempfile.TemporaryDirectory() as tmp:
            wanted = {key for key, *_ in vectors(c, surface, Path(tmp))}
        wanted.update("http/" + k for k in faults)
        if len(wanted) != 459 or set(data["records"]) != wanted:
            raise ValueError("wrong value inventory")
        for label, resp in faults.items():
            if data["records"]["http/" + label]["response"] != resp:
                raise ValueError("wrong HTTP response")
        for name, r in data["records"].items():
            add(
                name
                if name.startswith("http/")
                else ("optional/" if "#" in name else "success/") + name,
                r,
            )
    else:
        raise ValueError(module)
    return cases


def compare(old, new):
    if old["target"] != new["target"] or old["suite"] != new["suite"]:
        raise ValueError("incomparable suite or protocol")
    delta = {}
    for name, run in new["runs"].items():
        previous = old["runs"][name]
        if previous["inventory"] != run["inventory"]:
            raise ValueError("case inventory changed")
        before, after = set(previous["failed"]), set(run["failed"])
        delta[name] = dict(
            fixed=sorted(before - after),
            regressed=sorted(after - before),
            stillRed=len(before & after),
        )
    return delta


def execute(binary, module, surface, dest):
    with dest.open("xb") as stream, dest.with_suffix(".log").open("xb") as log:
        return subprocess.run(
            [sys.executable, "-m", "witness." + module, surface, str(binary)],
            stdout=stream,
            stderr=log,
            timeout=1500,
        ).returncode


def suite_digest():
    root = Path(__file__).resolve().parents[1]
    files = [root / "rc6-lock.json", *(root / "witness").glob("*.py")]
    return digest(
        canonical(
            {str(p.relative_to(root)): digest(p.read_bytes()) for p in files}
        ).encode()
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bd", type=Path)
    parser.add_argument("--bdp", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    if not (args.bd or args.bdp):
        parser.error("provide at least one binary")
    args.out.mkdir(parents=True, exist_ok=False)
    c = Contracts()
    suite = suite_digest()
    report = dict(target=PIN, suite=suite, runs={}, infrastructure={})
    binaries = {}
    for surface, binary in [
        ("bd", args.bd),
        ("bd-reflected", args.bd),
        ("bdp", args.bdp),
    ]:
        if not binary:
            continue
        for module in ("projected", "cli_package", "cli_values"):
            if module == "projected" and surface == "bd-reflected":
                continue
            name = surface + "." + module
            dest = args.out / (name + ".json")
            print("Running", name, file=sys.stderr, flush=True)
            try:
                sha = identity(binary)
                if binaries.setdefault(binary, sha) != sha:
                    raise ValueError("binary changed between jobs")
                status = execute(binary, module, surface, dest)
                cases = index(c, surface, module, dest, sha)
                failed = {k: v for k, v in cases.items() if v}
                if status != int(bool(failed)) or identity(binary) != sha:
                    raise ValueError("unexpected exit or binary changed")
                counts = Counter(k.split("/")[0] for k in cases)
                red = Counter(k.split("/")[0] for k in failed)
                report["runs"][name] = dict(
                    sha256=sha,
                    trace=digest(dest.read_bytes()),
                    status=status,
                    inventory=digest(canonical(sorted(cases)).encode()),
                    groups={k: [v - red[k], v] for k, v in counts.items()},
                    failed=failed,
                )
                print(
                    name,
                    len(cases) - len(failed),
                    "/",
                    len(cases),
                    file=sys.stderr,
                    flush=True,
                )
            except Exception as exc:
                report["infrastructure"][name] = str(exc) or type(exc).__name__
    if args.compare:
        try:
            old = read(args.compare)
            report["delta"] = compare(old, report)
        except Exception as exc:
            report["infrastructure"]["compare"] = str(exc)
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if report["infrastructure"]:
        print(report["infrastructure"], file=sys.stderr)
        return 2
    return int(any(r["failed"] for r in report["runs"].values()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("Client suite infrastructure error:", exc, file=sys.stderr)
        sys.exit(2)
