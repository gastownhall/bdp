"""Run the pinned synthetic CLI suite against a single freshly built executable."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

VERSION = "0.2.3-rc.8.1.2"
SEED = 812
MOUNTS = ("0-root", "0-mounted")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def parse(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict):
        raise ValueError("expected JSON object")
    return obj


def digest(binary):
    with binary.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_metadata(data):
    require(data.get("profile") == "full", "wrong profile")
    require(type(data.get("seed")) is int and data["seed"] == SEED, "wrong seed")


def inventory(raw):
    data = parse(raw)
    check_metadata(data)
    ids = data["ids"]
    require(isinstance(ids, list) and ids == sorted(set(ids)), "invalid inventory")
    by_mount = {m: set() for m in MOUNTS}
    for key in ids:
        mount, _, name = key.partition("/")
        require(mount in by_mount and name, "unexpected case identifier")
        by_mount[mount].add(name)
    require(by_mount["0-root"] == by_mount["0-mounted"], "different mount inventories")
    for name in (
        "connect",
        "core-connect",
        "reflection.auto-search",
        "reflection.auto-search-limit",
    ):
        require(name in by_mount["0-root"], "missing mandatory case " + name)
    expected = "7d4ce527d8565cf05960606987d699f2de7aa5aede0152a3e148ead344ea1965"
    require(
        hashlib.sha256("\n".join(ids).encode()).hexdigest() == expected, "required case IDs changed"
    )
    return ids


def verify(output, binary, sha, ids):
    report = parse((output / "report.json").read_text(encoding="utf-8"))
    check_metadata(report)
    require(report["versions"] == dict.fromkeys(MOUNTS, VERSION), "incorrect negotiated version")
    require(report["binary"] == str(binary) and report["sha256"] == sha, "wrong executable")
    require(digest(binary) == sha, "executable changed")
    require(report["results"] == dict.fromkeys(ids, "PASS"), "missing, extra or non-passing cases")
    counts = report["counts"]
    require(counts == {"PASS": len(ids)} and type(counts["PASS"]) is int, "inconsistent counts")
    for mount in MOUNTS:
        rows = parse((output / mount / "observations.json").read_text(encoding="utf-8"))
        require(
            sorted(mount + "/" + k for k in rows) == [k for k in ids if k.startswith(mount + "/")],
            "observation inventory mismatch",
        )
        for key, row in rows.items():
            require(
                row["errors"] == [] and not row.get("blocked") and type(row["exit"]) is int,
                f"incomplete observation {mount}/{key}",
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    binary = args.executable.resolve(strict=True)
    output = args.output.absolute()
    require(binary.is_file() and os.access(binary, os.X_OK), "expected built executable")
    require(not os.path.lexists(output), "output must be a new directory")
    sha = digest(binary)
    root = Path(__file__).resolve().parents[3]
    cmd = [str(root / "bdp-conformance"), "client", "--profile", "full", "--seed", str(SEED)]
    raw = subprocess.check_output([*cmd, "--inventory"], cwd=root)
    ids = inventory(raw)
    print(f"Testing {binary} ({sha}) against {len(ids)} cases", flush=True)
    result = subprocess.run(
        [*cmd, "--executable", str(binary), "--output", str(output), "--expect-version", VERSION],
        cwd=root,
    )
    if result.returncode:
        return 1 if result.returncode == 1 else 2
    verify(output, binary, sha, ids)
    print(f"PASS {len(ids)} CLI cases on {VERSION}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        TypeError,
        AttributeError,
        KeyError,
        subprocess.SubprocessError,
    ) as error:
        print(f"Invalid client conformance run: {error}", file=sys.stderr)
        sys.exit(2)
