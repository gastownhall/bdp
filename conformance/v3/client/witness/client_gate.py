"""Client acceptance view. Preserve every verdict and verify the run inventory."""

import json
import sys
from pathlib import Path

from .client_suite import PIN, Contracts, canonical, digest, index, read, suite_digest


def assess(root):
    report = read(root / "report.json")
    if report["infrastructure"] or report["target"] != PIN:
        raise ValueError("incomplete run or wrong protocol")
    go = {
        "bd.projected",
        "bd.cli_package",
        "bd.cli_values",
        "bd-reflected.cli_package",
        "bd-reflected.cli_values",
    }
    rust = {"bdp.projected", "bdp.cli_package", "bdp.cli_values"}
    if set(report["runs"]) not in (go, rust, go | rust):
        raise ValueError("missing or unexpected jobs")
    if report["suite"] != suite_digest():
        raise ValueError("suite digest differs")
    c = Contracts()
    builds = {}
    result = dict(target=PIN, suite=report["suite"], builds=builds, jobs={})
    for job, run in report["runs"].items():
        surface, module = job.split(".")
        kind = surface.split("-")[0]
        sha = run["sha256"]
        if builds.setdefault(kind, sha) != sha:
            raise ValueError("binary mismatch")
        path = root / (job + ".json")
        if run["trace"] != digest(path.read_bytes()):
            raise ValueError("changed trace")
        cases = index(c, surface, module, path, sha)
        red = {k: v for k, v in cases.items() if v}
        if (
            red != run["failed"]
            or run["status"] != int(bool(red))
            or run["inventory"] != digest(canonical(sorted(cases)).encode())
        ):
            raise ValueError("inconsistent case report")
        failures = sorted(red)
        result["jobs"][job] = dict(
            total=len(cases),
            passed=len(cases) - len(red),
            failures=failures,
            trace=run["trace"],
        )
    return result


if __name__ == "__main__":
    try:
        result = assess(Path(sys.argv[1]))
    except Exception as exc:
        print("Invalid evidence:", repr(exc), file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2))
    sys.exit(int(any(job["failures"] for job in result["jobs"].values())))
