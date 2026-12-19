"""Verify a pinned corpus, export blind inputs, grade captures or probe a CLI."""

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from corpus import PIN, SOURCES, corpus, cross_format, dumps
from grade import decode, grade, require
from peer import capture


def verify(rows, source=None):
    root = source or Path(__file__).resolve().parents[3] / "specs/src"
    links = {}
    for path, (digest, names) in SOURCES.items():
        raw = (root / path).read_bytes()
        if source is None and hashlib.sha256(raw).hexdigest() != digest:
            # A stacked corpus checkout may precede the exact specification tree.
            raw = subprocess.run(
                ["git", "show", f"{PIN}:specs/src/{path}"],
                cwd=root,
                capture_output=True,
                check=True,
            ).stdout
        require(hashlib.sha256(raw).hexdigest() == digest, "source drift: " + path)
        for name in names:
            token = (
                "### TransferFormat" if name == "TransferFormat" else "[" + name + "]"
            )
            line = next(
                i
                for i, s in enumerate(raw.decode().splitlines(), 1)
                if token in s and s.startswith("#")
            )
            links[name] = (
                f"https://github.com/gastownhall/bdp/blob/{PIN}/specs/src/{path}#L{line}"
            )
    require(len(rows) == len({r["id"] for r in rows}), "duplicate case")
    require(
        {rule for r in rows for rule in r["rules"]} == set(links), "unbound citation"
    )
    return links


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--inputs", action="store_true")
    actions.add_argument("--grade", type=Path)
    actions.add_argument("--adapter", type=Path)
    parser.add_argument("--save", type=Path)
    actions.add_argument("--client", type=Path)
    actions.add_argument("--controls", action="store_true")
    parser.add_argument(
        "--advisory-replay",
        action="store_true",
        help="only cross-format keyed replay, separate from the pinned corpus",
    )
    parser.add_argument("--lane", choices=["install", "client", "service", "session"])
    parser.add_argument(
        "--spec-root",
        type=Path,
        help="exact pinned specs/src directory (offline, no Git fallback)",
    )
    args = parser.parse_args()
    require(not args.save or args.client or args.adapter, "--save requires a live run")
    rows = corpus()
    links = verify(rows, args.spec_root)
    if args.advisory_replay:
        require(
            not args.client and args.lane in (None, "service"),
            "advisory replay is service-only",
        )
        args.lane = "service"
        rows = list(cross_format())
        require(len({row["id"] for row in rows}) == 12, "cross-format inventory")
        links = {k: links[k] for row in rows for k in row["rules"]}
    digest = hashlib.sha256(dumps(rows).encode()).hexdigest()
    if args.client:
        require(args.lane in (None, "client"), "CLI supports client lane only")
        args.lane = "client"
    if args.lane:
        rows = [r for r in rows if r["input"]["lane"] == args.lane]
    report = {"source": PIN, "corpus": digest, "lane": args.lane, "total": len(rows)}
    if args.advisory_replay:
        report["advisory"] = True
    if args.inputs:
        report["inputs"] = {r["id"]: r["input"] for r in rows}
    elif args.controls:
        from controls import check

        report["synthetic"] = check(rows)
    elif args.grade or args.client or args.adapter:
        if args.client:
            report["binary"] = hashlib.sha256(args.client.read_bytes()).hexdigest()
            evidence = {r["id"]: capture(args.client, r["input"]) for r in rows}
        elif args.adapter:
            evidence = {}
            report["adapter"] = hashlib.sha256(args.adapter.read_bytes()).hexdigest()
            for row in rows:
                proc = subprocess.run(
                    [str(args.adapter.resolve())],
                    input=dumps(row["input"]),
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=True,
                )
                evidence[row["id"]] = decode(proc.stdout)
        else:
            data = decode(args.grade.read_text())
            require(
                data["source"] == PIN and data["corpus"] == digest,
                "wrong source or corpus",
            )
            evidence = data["observations"]
        require(
            set(evidence) == {r["id"] for r in rows}, "missing or extra observations"
        )
        if args.save:
            with args.save.open("x") as f:
                json.dump({**report, "observations": evidence}, f)
        red = {}
        for row in rows:
            try:
                grade(row, evidence[row["id"]])
            except (ValueError, KeyError, TypeError, AttributeError, IndexError) as e:
                red[row["id"]] = str(e)
        blocked = {}
        for row in rows:
            if row["input"]["lane"] == "client" and row["id"] not in red:
                control = row["expect"].get("control")
                if control in red:
                    blocked[row["id"]] = control
        report.update(
            passed=len(rows) - len(red) - len(blocked),
            failures=red,
            inconclusive=blocked,
        )
        print(json.dumps(report, indent=2))
        return int(bool(red))
    else:
        report["citations"] = links
        report["cases"] = rows
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        OSError,
        ValueError,
        KeyError,
        StopIteration,
        subprocess.SubprocessError,
    ) as e:
        print("Incomplete corpus or evidence:", e, file=sys.stderr)
        sys.exit(2)
