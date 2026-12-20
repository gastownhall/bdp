"""Summarize the Issue milestone. Only explicit product inputs earn live credit."""

import argparse
import re
from collections import Counter
from pathlib import Path

from cases import corpus
from crosswalk import backend_inventory, backend_mapping, mapping
from grade import loads, need
from paired import PILOT
from run import inventory, pin, report, steps


def plan(rows):
    paths = inventory(rows)
    manifest = loads(Path(__file__).with_name("dependency-pilot.json").read_bytes())
    need(
        manifest["corpus"] == pin(rows)["corpus"],
        "review pilot against the changed corpus",
    )
    available = {c["id"]: c for c in rows}
    required = {p for p in paths if p.startswith("issue/dep/")}
    need(len(required) == 7, "review dependency surface")
    for mode, size in [("http", 57), ("paired", 5)]:
        names = manifest[mode]
        need(
            len(names) == len(set(names)) == size and set(names) <= available.keys(),
            "invalid pilot membership",
        )
        covered = {s.get("op") for name in names for s in steps(available[name])}
        need(required <= covered, "missing dependency operation")
    need(
        sorted(PILOT) == manifest["paired"] and set(PILOT) <= set(manifest["http"]),
        "paired case mismatch",
    )
    return manifest


def http_missing(rows, manifest, capture):
    full = report(rows, capture)
    missing = sorted(set(manifest["http"]) - set(full["passedCases"]))
    print(
        f"HTTP dependency scenarios passed {len(manifest['http']) - len(missing)}/{len(manifest['http'])}"
    )
    print(
        f"Full HTTP corpus · {full['passed']} passed, {full['failed']} failed, {len(full['inconclusive'])} inconclusive, {len(full['skipped'])} skipped"
    )
    return missing


def product(rows, manifest, capture, pair, binary):
    need(
        isinstance(binary, str) and re.fullmatch("[0-9a-f]{64}", binary),
        "expected binary SHA-256",
    )
    need(
        capture.get("snapshotSha256") == pair.get("snapshotSha256"),
        "different snapshots",
    )
    need(
        capture.get("providerSha256") == pair.get("binary") == binary,
        "wrong provider build",
    )
    for k, v in pin(rows).items():
        need(pair[k] == v, "wrong paired " + k)
    missing = http_missing(rows, manifest, capture)
    for mode in ("http", "cli"):
        data = pair[mode]
        need(
            isinstance(data, dict) and sorted(data) == manifest["paired"],
            "incomplete paired " + mode,
        )
        bad = [k for k, v in data.items() if v != []]
        print(f"Paired {mode} passed {len(data) - len(bad)}/{len(data)}")
        missing.extend(mode + "/" + k for k in bad)
    if missing:
        print("Missing passes", ", ".join(missing))
    return int(bool(missing))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path)
    parser.add_argument("--pair", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument(
        "--http-only",
        action="store_true",
        help="check only the HTTP pilot, without paired CLI credit",
    )
    args = parser.parse_args()
    rows = list(corpus())
    manifest = plan(rows)
    print("### V3 Issue dependency pilot")
    print(f"Corpus `{manifest['corpus']}`")
    print(
        f"\nAuthored {len(rows)} scenarios across {len(inventory(rows))} Issue operations."
    )
    counts = Counter(x["category"] for x in mapping(rows).values())
    print(
        "\nBeads served corpus · "
        + ", ".join(
            f"{counts[k]} {k}" for k in ("analogue", "partial", "gap", "outside")
        )
    )
    routes = backend_inventory()
    original, linked = backend_mapping(rows)
    counts = Counter(route for _, route in routes.values())
    print(
        f"Backend harvest · {len(routes)} classified · {counts['issue']} Issue and "
        f"{counts['core']} Core leads. {len(linked)} functions linked across profiles "
        f"including {len(original)} original links. No parity credit."
    )
    if args.http_only:
        if not args.capture or not args.sha256 or args.pair:
            parser.error("--http-only requires --capture and --sha256 without --pair")
        capture = loads(args.capture.read_bytes())
        need(
            re.fullmatch("[0-9a-f]{64}", args.sha256)
            and capture.get("providerSha256") == args.sha256,
            "wrong provider build",
        )
        print(f"HTTP only for `{args.sha256}`. CLI untested.")
        missing = http_missing(rows, manifest, capture)
        if missing:
            print("Missing passes", ", ".join(missing))
        return int(bool(missing))
    if any((args.capture, args.pair, args.sha256)):
        if not all((args.capture, args.pair, args.sha256)):
            parser.error("product mode requires --capture, --pair and --sha256")
        print(f"\nProduct binary `{args.sha256}`")
        return product(
            rows,
            manifest,
            loads(args.capture.read_bytes()),
            loads(args.pair.read_bytes()),
            args.sha256,
        )
    print(
        "\n**Offline only.** Product runs pending in this job. Target 57 HTTP cases and five paired HTTP/CLI cases across seven dependency operations."
    )
    print("\nNext action in `conformance/v3/PLAN.md`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
