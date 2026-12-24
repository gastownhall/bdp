"""Grade normalized recovery evidence offline. Never contact a service."""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from cases import HISTORY, NEWER, PIN, PINNED, SOURCES, A, B, cases


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate observation key")
    return obj


def check(got, want, path):
    if encode(got) != encode(want):
        raise ValueError(f"{path} mismatch")


def restore(name, obs):
    check(obs["sourceReads"], HISTORY, "source pinned reads")
    backup = obs["export"]
    check(backup["history"], True, "history marker")
    check(backup["complete"], True, "closing record and transport")
    check(backup["count"], len(HISTORY), "export count")
    check(
        backup["records"],
        [dict(row, current=row["rev"] not in ("a1", "d1")) for row in HISTORY],
        "export history",
    )
    check(obs["externalPin"], PINNED, "retained pin")
    after = obs["destination"]
    if name in ("981.restore", "981.unsupported"):
        check(obs["before"], [], "empty destination")
    if name == "981.unsupported":
        check(
            obs["problem"],
            {"status": 501, "code": "capability-not-supported"},
            "refusal",
        )
        check(after, [], "destination after refusal")
        return
    check(obs["status"], 200, "completed evaluation")
    expected = HISTORY + [NEWER] if name == "981.no-rewind" else HISTORY
    if name == "981.conflict":
        check(obs["conflicts"], [3], "one-based conflict positions")
        check(obs["before"], HISTORY, "original history before replacement")
    else:
        check(obs["conflicts"], [], "compatible history")
    if name in ("981.repeat", "981.no-rewind"):
        check(obs["before"], expected, "before replay")
    if name == "981.extend":
        check(obs["before"], HISTORY[:2], "before extension")
    check(after, expected, "destination history")
    check(
        obs["currentA"],
        expected[-1] if name == "981.no-rewind" else HISTORY[2],
        "current A",
    )
    check(obs["currentD"], 410, "retired current D")
    check(obs["tombstone"], HISTORY[4], "pinned tombstone")
    check(obs["holder"], HISTORY[1], "holder")
    check(obs["followed"], HISTORY[0], "holder target")
    check(obs["externalRead"], HISTORY[0], "independent external pin")


BASE = {"A": "old", "B": "old", "epoch": "e1", "checkpoint": 42, "commits": 0}
DONE = {"A": "new", "B": "new", "epoch": "e1", "checkpoint": 49, "commits": 1}


def replica(name, fixture, obs):
    check(obs["baseline"], BASE, "snapshot cut")
    schedule = fixture["delivery"]
    check(len(obs["samples"]), len(schedule), "observation count")
    if not fixture["markers"] or not fixture["atomicDestination"]:
        check(obs["decision"], "decline", "capability refusal")
        check(obs["final"], BASE, "destination after refusal")
        check(obs["publications"], [], "no publication after refusal")
        return
    complete = name in ("982.split", "982.restart")
    if complete:
        check(obs["decision"], "published", "completed transaction")
    elif obs["decision"] not in ("stopped", "resync"):
        raise ValueError("must stop or reestablish a proven boundary")
    if name == "982.restart":
        check(obs["resumeEpoch"], BASE["epoch"], "resume epoch")
        # A volatile receiver must actually reacquire the missing prefix.
        if obs["durablePrefix"] != []:
            check(obs["durablePrefix"], [A], "durable receive log")
            check(obs["resumeAfter"], 45, "resume from durable prefix")
        else:
            check(obs["resumeAfter"], 42, "resume from published cut")
            check(obs["refetched"], [A], "refetched prefix")
    published = False
    for index, (event, sample) in enumerate(zip(schedule, obs["samples"], strict=True)):
        check(sample["event"], event, f"delivery {index}")
        if complete and event == B:
            published = True
        check(
            sample["destination"],
            DONE if published else BASE,
            f"destination after {index}",
        )
    check(obs["final"], DONE if complete else BASE, "final state")
    check(obs["publications"], [DONE] if complete else [], "atomic publication log")


def grade(name, fixture, obs):
    if name.startswith("981."):
        restore(name, obs)
    else:
        replica(name, fixture, obs)


def source_pin():
    """Retain the original archive and verify current sources against the public lock."""
    root = Path(__file__).resolve().parents[3]
    hashes = {
        path: hashlib.sha256((root / "specs/src" / path).read_bytes()).hexdigest()
        for path in SOURCES
    }
    if hashes == SOURCES:
        return PIN
    digest = (root / "conformance/v3/set1.sha256").read_text().strip()
    manifest = (root / "specs/generated/set1/manifest.json").read_bytes()
    check(hashlib.sha256(manifest).hexdigest(), digest, "Set 1 manifest")
    sources = json.loads(manifest, object_pairs_hook=unique)["sources"]
    for path, value in hashes.items():
        check(value, sources["specs/src/" + path], path)
    return "sha256:" + digest


def inventory(rows):
    check(len(rows), 16, "unique case inventory")
    digest = hashlib.sha256(encode(rows).encode()).hexdigest()
    return {"pin": source_pin(), "corpus": digest, "total": len(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true")
    mode.add_argument("--grade", type=Path)
    args = parser.parse_args()
    rows = dict(cases())
    report = inventory(rows)
    if args.controls:
        from controls import controls

        report["synthetic"] = controls(rows, grade)
    elif args.grade:
        data = json.loads(args.grade.read_text(), object_pairs_hook=unique)
        for k in ("pin", "corpus"):
            check(data[k], report[k], k)
        evidence = data["observations"]
        check(sorted(evidence), sorted(rows), "case inventory")
        failures = {}
        for name, row in rows.items():
            try:
                grade(name, row["fixture"], evidence[name])
            except (ValueError, KeyError, TypeError) as exc:
                failures[name] = str(exc)
        report["offlineFailures"] = failures
    else:
        report["cases"] = rows
    print(json.dumps(report, indent=2))
    return int(bool(report.get("offlineFailures")))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print("Invalid recovery input", exc, file=sys.stderr)
        sys.exit(2)
