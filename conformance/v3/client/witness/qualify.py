"""Black-box executable qualification. No product provider or existing client state."""

import argparse
import hashlib
import json
import secrets
import subprocess
import sys
import tempfile
import re
from decimal import Decimal
from urllib.parse import quote
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from . import reflected, evidence, transfer
from .contract import FLOOR, revision, VERSION
from .generated import Case, JSON, generate
from .loopback import Scope, parse, serve, empty_get, read_arguments, json_query
from .process import invocation
from .rc8_exits import diagnostic


def same(a, b):
    if isinstance(a, (float, Decimal)) and isinstance(b, (float, Decimal)):
        return Decimal(str(a)) == Decimal(str(b))
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def grade(c, obs, mount, version):
    errors = []
    requests = obs["requests"]
    apps = [r for r in requests if r["application"]]
    if obs["exit"] != c.exit:
        errors.append("exit")
    if any(
        (r["method"] == "GET" and not empty_get(r))
        or r.get("invalid")
        or r["version"] != [version]
        and not (r["path"] == mount and not r["version"])
        for r in requests
    ):
        errors.append("contract")
    if len(apps) != int(bool(c.target)):
        errors.append("application count")
    if any(not r["application"] and r["status"] != 200 for r in requests):
        errors.append("discovery")
    if c.target and apps:
        a = apps[0]
        call = c.method == "POST" and c.profile != "transfer"
        export = c.target == "-/export"
        route = mount + quote(c.target, safe="/-") + ("/-/call" if call else "")
        safe_get = (
            a["method"] == "GET"
            and c.method == "POST"
            and not c.fields
            and c.target
            in ("sys/packages/core/show", "sys/packages/core/list", "actions/show", "actions/list")
        )
        try:
            if export:
                query = dict(a["query"])
                if query.pop("bdp-format", ["jsonl"]) != ["jsonl"]:
                    raise ValueError("export format")
            else:
                query = json_query(a["query"]) if a["method"] == "GET" else a["query"]
        except ValueError:
            query = None
        if a["path"].split("?")[0] != route or (
            not safe_get and (a["method"] != c.method or query != c.query)
        ):
            errors.append("binding")
        accepts = [v for k, v in a.get("headers", []) if k.lower() == "accept"]
        if (
            a["accept"] != ("application/jsonl" if export else "application/json")
            or len(accepts) > 1
        ):
            errors.append("accept")
        if c.target == "-/import":
            media = [v for k, v in a["headers"] if k.lower() == "content-type"]
            if media != ["application/jsonl"] or a.get("raw") != c.arguments["upload"]:
                errors.append("request")
        if call:
            expected = dict(arguments=c.arguments, outputFormat="json", **c.fields)
            if safe_get:
                if not a.get("correlation"):
                    errors.append("correlation")
                try:
                    actual = dict(arguments=read_arguments(a["query"]), outputFormat="json")
                except ValueError:
                    actual = None
            else:
                actual = parse(a["raw"], exact=True) if "raw" in a else a.get("body")
            if not same(actual, expected):
                if c.name.endswith(".before"):
                    expected["arguments"] = {"where": list(reversed(c.arguments["where"]))}
                if not same(actual, expected):
                    errors.append("request")
            if any(k.lower() == "if-match" for k, v in a.get("headers", [])):
                errors.append("HTTP guard")
        if a["status"] != c.status:
            errors.append("settlement")
    out, err = obs["stdout"], obs["stderr"]
    if c.diagnostics:
        if not set(c.diagnostics) <= set(re.findall(r"--[a-z0-9-]+", err)):
            errors.append("missing conflict names")
    if c.help:
        from .boundaries import check_help

        if not check_help(c, out):
            errors.append("help")
    elif c.name in ("connect", "core-connect") or c.name.startswith("connect.setup"):
        if not any(r["path"] == mount and r["method"] == "GET" for r in requests):
            errors.append("bootstrap")
    elif c.name in ("scope", "operations", "types"):
        from urllib.parse import urlsplit

        paths = [urlsplit(r["path"]).path for r in requests if r["method"] == "GET"]
        required = (
            [mount, mount + "-/capabilities"] if c.name == "scope" else [mount + "-/" + c.name]
        )
        if any(path not in paths for path in required):
            errors.append("missing live discovery")
        try:
            if not same(parse(out, exact=True), c.value):
                errors.append("JSON value")
        except (ValueError, RecursionError):
            errors.append("JSON document")
    elif c.name == "saved" or c.name.startswith("unchanged"):
        if requests or out.strip() != c.value:
            errors.append("saved target")
    elif c.name.startswith("connect.invalid"):
        if requests or not diagnostic(out.encode()) or not diagnostic(err.encode()):
            errors.append("invalid connection form")
    elif c.target == "-/export" and apps:
        try:
            if not out.endswith("\n") or not same(
                [parse(line, exact=True) for line in out[:-1].split("\n")], apps[0]["response"]
            ):
                errors.append("JSON value")
        except (ValueError, RecursionError):
            errors.append("JSON document")
        if err:
            errors.append("stderr")
    elif c.name == "clear":
        if requests:
            errors.append("local clear")
    elif c.exit == 1 or c.fault in (
        "interrupted",
        "malformed",
        "duplicate",
        "truncated",
        "unterminated",
    ):
        if not diagnostic(out.encode()) or not diagnostic(err.encode()):
            errors.append("unexpected settlement")
    else:
        expected = apps[0]["response"] if apps else c.value
        try:
            actual = parse(out, exact=True)
            if not same(actual, expected):
                errors.append("JSON value")
        except (ValueError, RecursionError):
            errors.append("JSON document")
        if c.exit == 0 and err:
            errors.append("stderr")
    return errors


def exercise(scope, binary, c, home, work):
    scope.case = c
    start = len(scope.events)
    try:
        if c.profile == "transfer" and c.name.endswith((".stdin", ".unterminated")):
            p = invocation(binary, c.argv, home, work, stdin_text=c.arguments["upload"])
        else:
            p = invocation(binary, c.argv, home, work)
        obs = dict(exit=p.returncode, stdout=p.stdout, stderr=p.stderr)
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        obs = dict(exit=None, stdout="", stderr=str(exc))
    if scope.error:
        raise RuntimeError(scope.error)
    obs.update(requests=scope.events[start:], case=asdict(c))
    obs["errors"] = grade(c, obs, scope.mount, scope.version)
    return obs


def write(path, obj):
    with path.open("x") as out:
        json.dump(obj, out, indent=2, allow_nan=False)
        out.write("\n")


def core_cases(seed, profile):
    from .core_peer import vectors

    yield from vectors(seed)
    if profile in ("stress", "exhaustive"):
        from .boundaries import core

        yield from core(seed)
        yield from transfer.vectors()


def core_suite(binary, seed, mount, profile, version, folder, focus=None):
    from .core_peer import Core, lifecycle, resource
    from .catalog import catalog

    scope = Core(mount, version, seed)
    rows = {}
    write(folder / "core.json", catalog(version))
    with tempfile.TemporaryDirectory() as tmp, serve(scope) as base:
        home = Path(tmp) / "home"
        work = Path(tmp) / "work"
        home.mkdir()
        work.mkdir()

        if profile in ("stress", "exhaustive") and version != FLOOR:
            scope.origin = base
            scope.capabilities["intrinsics"].update(
                {
                    "export": dict(history=True, dataOnly=True),
                    "import": dict(history=True, dataOnly=True, atomic=True),
                }
            )
            (work / transfer.BACKUP).write_bytes(transfer.data(base).encode())

        def call(c):
            if c.target == "-/import":
                c.arguments = {"upload": transfer.data(base)}
            if c.fault == "unterminated":
                c.arguments = {"upload": transfer.data(base).partition("\n")[0] + "\n"}
            scope.prepare(c)
            before = scope.state.copy()
            start = len(scope.effects)
            row = exercise(scope, binary, c, home, work)
            effects = scope.effects[start:]
            row.update(before=before, after=scope.state.copy(), effects=effects)
            rows[c.name] = row
            scope.events.clear()
            return row

        connected = call(Case("core-connect", ["connect", base], profile="writes"))
        if connected["errors"]:
            return rows
        for c in lifecycle():
            if (
                focus
                and c.name != focus
                and not (focus.startswith("write.") and c.name == "write.edit")
            ):
                continue
            if (
                c.name.startswith("write.")
                and c.name != "write.edit"
                and rows["write.edit"]["errors"]
            ):
                rows[c.name] = dict(blocked="write.edit", case=asdict(c))
                continue
            row = call(c)
            if c.name == "write.edit":
                expected = resource("item", dict(count=0), "r8")
                if not same(row["after"], {"item": expected}):
                    row["errors"].append("edit")
            if c.name == "write.commit" and not row["after"]["item"].get("retired"):
                row["errors"].append("retirement")
            if c.name not in ("write.edit", "write.commit") and row["before"] != row["after"]:
                row["errors"].append("unexpected effect")

        sequence = list(core_cases(seed, profile))
        goal = next((c for c in sequence if c.name == focus), None)
        for c in sequence:
            if focus and c.name != focus:
                if not goal or not goal.exit or c.exit:
                    continue
                key = route_key(vars(goal))
                controls = {key}
                if key == ("intrinsic", "core", "list"):
                    controls.update([("intrinsic", "list"), ("select", "core", "list")])
                if route_key(vars(c)) not in controls:
                    continue
            if profile == "quick" and not c.name.endswith(
                (".exact", ".number", ".sugar", ".guard0", ".commit", ".changed")
            ):
                continue
            if c.profile == "transfer" and version == FLOOR:
                rows[c.name] = dict(blocked="no dataOnly parameter on 8.1.1", case=asdict(c))
                continue
            row = call(c)
            verb = c.target.split("/")[-1]
            if (
                c.exit == 1
                or c.status != 200
                or verb not in ("create", "update", "delete")
                or c.arguments.get("dryRun")
            ):
                expected = []
            elif verb == "update":
                expected = ["item"]
            elif verb == "create":
                request = c.arguments.get("requestedId", {})
                expected = [
                    request.get("value", "assigned")
                    + ("X" if request.get("kind") == "prefix" else "")
                ]
            else:
                expected = ["item", "child"]
            if not same(row["effects"], expected):
                row["errors"].append("effects")
            if not expected and not same(row["before"], row["after"]):
                row["errors"].append("state drift")
        bind_controls(rows)
    return rows


def route_key(case):
    words = case["argv"][2:]
    return (case["profile"], *words[: 2 if words[0] == "core" else 1])


def bind_controls(rows):
    """An unrelated unknown-command error must never prove an operand check."""
    positives = {
        route_key(r["case"])
        for r in rows.values()
        if not r.get("blocked") and not r["errors"] and r["case"]["target"] and r["exit"] == 0
    }
    for label, row in rows.items():
        if (
            not label.startswith(("core-vector.", "modifier.", "transfer."))
            or row.get("blocked")
            or row["errors"]
            or not row["case"]["exit"]
        ):
            continue
        key = route_key(row["case"])
        # Explicit Core List must be unavailable on the intrinsic-only peer.
        # Pair it with Core List elsewhere and intrinsic List on that peer.
        if key == ("intrinsic", "core", "list"):
            valid = ("intrinsic", "list") in positives and ("select", "core", "list") in positives
        else:
            valid = key in positives
        if valid and label.startswith("transfer."):
            site = "file" if "--file" in row["case"]["argv"] else "default"
            valid = any(
                not r.get("blocked")
                and not r["errors"]
                and r["exit"] == 0
                and r["case"]["target"]
                and route_key(r["case"]) == key
                and ("file" if "--file" in r["case"]["argv"] else "default") == site
                for r in rows.values()
            )
        if valid and label.startswith("modifier."):
            # Flags invalid for Create by definition have no same-verb positive.
            forbidden = (
                {"--replace-properties", "--patch-metadata", "--unset-property", "--include"}
                if key[-1] == "create"
                else set()
            )
            needed = set(row["case"]["argv"][2:]) - forbidden
            flags = {word.partition("=")[0] for word in needed if word.startswith("--")}
            for other in rows.values():
                if (
                    not other.get("blocked")
                    and not other["errors"]
                    and not other["exit"]
                    and other["case"]["target"]
                    and route_key(other["case"]) == key
                ):
                    flags.difference_update(
                        word.partition("=")[0] for word in other["case"]["argv"][2:]
                    )
            if flags:
                row["blocked"] = "missing positive for " + ", ".join(sorted(flags))
        if not valid:
            row["blocked"] = "missing positive for " + "/".join(key)


def positive(label):
    family = label.partition(".")[0]
    return {
        "argument": "argument.json1",
        "array": "array.related",
        "caller": "settlement.success",
        "address": "address.ok0",
        "usage": "usage.literal",
    }.get(family, family + ".typed")


def run_mount(binary, seed, mount, profile, folder, version, focus=None):
    binding, ops, cases = generate(
        seed, profile != "quick", stress=profile in ("stress", "exhaustive")
    )
    scope = Scope(binding, ops, mount, version)
    rows = {}
    folder.mkdir()
    with tempfile.TemporaryDirectory() as tmp, serve(scope) as base:
        home = Path(tmp) / "home"
        work = Path(tmp) / "work"
        home.mkdir()
        work.mkdir()

        if profile in ("stress", "exhaustive"):
            (work / "body fixture.txt").write_bytes("white space λ".encode())
        selected = {focus, "connect"}
        if focus:
            if any(c.name == focus and c.exit == 1 for c in cases):
                selected.add(positive(focus))
            if focus.startswith(("connect.invalid", "unchanged")):
                selected.update(["connect.setup" + focus[-1], "connect.invalid" + focus[-1]])

        def run(c):
            if focus and c.name not in selected:
                return None
            if c.name in rows:
                raise ValueError(c.name)
            row = exercise(scope, binary, c, home, work)
            rows[c.name] = row
            return row

        connect = run(Case("connect", ["connect", base]))
        if not connect["errors"]:
            run(Case("saved", ["connect"], value=base))
            run(
                Case(
                    "scope",
                    JSON + ["scope"],
                    value=dict(
                        service=dict(version=scope.version, about="Client test scope."),
                        capabilities=scope.capabilities,
                    ),
                )
            )
            run(Case("operations", JSON + ["operations"], value=scope.operations))
            run(Case("types", JSON + ["types"], value=[]))
            for c in cases:
                run(c)
            run(Case("clear", ["connect", "--clear"]))
            # An invalid connect may damage the save. Isolate each attempted
            # replacement from every other command and check it immediately.
            for i, case in enumerate(connection_cases(base)):
                if focus and f"connect.setup{i}" not in selected:
                    continue
                with tempfile.TemporaryDirectory() as fresh:
                    home = Path(fresh) / "home"
                    work = Path(fresh) / "work"
                    home.mkdir()
                    work.mkdir()
                    ready = run(Case(f"connect.setup{i}", ["connect", base]))
                    if ready["errors"]:
                        continue
                    run(case)
                    run(Case(f"unchanged{i}", ["connect"], value=base))
        else:
            for c in cases:
                if focus and c.name not in selected:
                    continue
                rows[c.name] = dict(blocked="connect", case=asdict(c))
    write(
        folder / "catalog.json",
        dict(operations=scope.operations, packages=scope.packages, version=scope.version),
    )
    for key, row in rows.items():
        if row.get("errors") or row.get("blocked"):
            continue
        if key.startswith("connect."):
            continue
        if row["case"]["exit"] == 1:
            control = positive(key)
            if rows.get(control, {}).get("errors", True):
                row["blocked"] = control
    if scope.version and not connect["errors"]:
        if not focus or focus.startswith(
            ("read.", "write.", "core-", "transfer.", "control.", "modifier.")
        ):
            rows.update(core_suite(binary, seed, mount, profile, scope.version, folder, focus))
    if scope.version and not connect["errors"] and (not focus or focus.startswith("reflection.")):
        report = reflected.run(
            binary,
            mount,
            scope.version,
            seed=seed,
            **({"only": focus.partition(".")[2]} if focus else {}),
        )
        write(folder / "reflection.json", report)
        for label, row in report["observations"].items():
            rows["reflection." + label] = row
        for label in report["failures"]:
            if label not in report["observations"]:
                rows["reflection.connect"]["errors"].append(label)
    write(folder / "observations.json", rows)
    return scope.version, rows


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def connection_cases(base):
    for i, suffix in enumerate(
        [["--show"], ["--clear", "--clear"], [base, "--clear"], [base, base]]
    ):
        yield Case("connect.invalid" + str(i), ["connect", *suffix], exit=1)


def inventory(seed, profile):
    from .core_peer import lifecycle

    ids = []
    for index in range(3 if profile == "exhaustive" else 1):
        current = seed + index
        names = [
            "connect",
            "saved",
            "scope",
            "operations",
            "types",
            "clear",
            "core-connect",
            "reflection.connect",
        ]
        for i, c in enumerate(connection_cases("base")):
            names.extend([c.name, f"connect.setup{i}", f"unchanged{i}"])
        names.extend(
            c.name
            for c in generate(
                current, profile != "quick", stress=profile in ("stress", "exhaustive")
            )[2]
        )
        names.extend(c.name for c in lifecycle())
        names.extend(
            c.name
            for c in core_cases(current, profile)
            if profile != "quick"
            or c.name.endswith((".exact", ".number", ".sugar", ".guard0", ".commit", ".changed"))
        )
        names.extend(
            "reflection." + case[0] for case in reflected.cases("survey", "actions/address")
        )
        if len(set(names)) != len(names):
            raise ValueError("duplicate case ID")
        ids.extend(f"{index}-{mount}/{name}" for mount in ("root", "mounted") for name in names)
    return dict(seed=seed, profile=profile, ids=sorted(ids))


def prerequisite(focus, rows):
    """Check setup again after late discovery and version checks have settled."""
    needs = ["connect"]
    if focus.startswith("reflection."):
        needs.append("reflection.connect")
    if focus.startswith(("core-", "transfer.", "modifier.", "read.", "write.", "control.")):
        needs.append("core-connect")
    if focus.startswith("write."):
        needs.append("write.edit")
    if focus.startswith(("connect.invalid", "unchanged")):
        needs.append("connect.setup" + focus[-1])
    if focus.startswith("unchanged"):
        needs.append("connect.invalid" + focus[-1])
    for key in needs:
        if key == focus:
            continue
        row = rows.get(key, {})
        if row.get("blocked") or row.get("errors", True) or row.get("exit") is None:
            return key
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--executable", type=Path)
    p.add_argument("--seed", type=int, default=secrets.randbits(48))
    p.add_argument("--profile", choices=["quick", "full", "stress", "exhaustive"], default="full")
    p.add_argument("--output", type=Path)
    p.add_argument("--replay", type=Path)
    p.add_argument("--default-version", default=VERSION)
    p.add_argument("--inventory", action="store_true")
    p.add_argument("--case", help="one scheduled case ID and its setup controls")
    p.add_argument("--expect-version")
    args = p.parse_args()
    if args.replay:
        prior = parse(args.replay.read_text())
        args.seed, args.profile, args.default_version = (
            prior["seed"],
            prior["profile"],
            prior["default"],
        )
        args.expect_version = args.expect_version or prior.get("expected")
        args.case = args.case or prior.get("case")
        if type(args.seed) != int or args.profile not in ("quick", "full", "stress", "exhaustive"):
            p.error("invalid replay")
    revision(args.default_version)
    if args.expect_version:
        revision(args.expect_version)
    manifest = inventory(args.seed, args.profile)
    if args.case:
        if args.case not in manifest["ids"]:
            p.error("case outside inventory")
        manifest["ids"] = [args.case]
    if args.inventory:
        print(json.dumps(manifest))
        return 0
    if not args.executable:
        p.error("missing --executable")
    binary = args.executable.resolve(strict=True)
    sha = digest(binary)
    out = args.output or Path("results-" + secrets.token_hex(5))
    out.mkdir(parents=True, mode=0o700)
    config = dict(
        case=args.case,
        expected=args.expect_version,
        seed=args.seed,
        profile=args.profile,
        default=args.default_version,
        binary=str(binary),
        sha256=sha,
    )
    write(out / "inventory.json", manifest)
    write(out / "replay.json", config)
    print(out.resolve(), config, flush=True)
    summary = {}
    problems = {}
    versions = {}
    for round_no in range(3 if args.profile == "exhaustive" else 1):
        for name, mount in [("root", "/"), ("mounted", "/v-bdp/")]:
            key = f"{round_no}-{name}"
            if args.case and not args.case.startswith(key + "/"):
                continue
            focus = args.case.split("/", 1)[1] if args.case else None
            version, rows = run_mount(
                binary,
                args.seed + round_no,
                mount,
                args.profile,
                out / key,
                args.default_version,
                focus,
            )
            versions[key] = version
            if args.expect_version and version != args.expect_version:
                rows["connect"]["errors"].append("unexpected wire version")
                write(
                    out / key / "version-error.json",
                    dict(expected=args.expect_version, actual=version),
                )
            if focus and (missing := prerequisite(focus, rows)):
                rows.setdefault(focus, {})["blocked"] = missing
            for label, row in rows.items():
                if focus and label != focus:
                    continue
                status = (
                    "BLOCKED"
                    if row.get("blocked") or row.get("exit", 0) is None
                    else "FAIL" if row["errors"] else "PASS"
                )
                summary[key + "/" + label] = status
                if status != "PASS":
                    problems[key + "/" + label] = dict(
                        status=status,
                        dimensions=evidence.dimensions(row),
                        reason=row.get("blocked") or row.get("errors") or ["no process exit"],
                        argv=row.get("argv", row.get("case", {}).get("argv")),
                        evidence=key + "/observations.json",
                    )
            print(key, version, Counter(summary.values()), flush=True)
    if digest(binary) != sha:
        raise RuntimeError("executable changed")
    if set(summary) - set(manifest["ids"]):
        raise ValueError("unscheduled result")
    for name in manifest["ids"]:
        if name not in summary:
            problems[name] = dict(status="BLOCKED", reason="prerequisite failed")
            summary[name] = "BLOCKED"
    evidence.summarize(out, config, summary, problems, write)
    write(out / "discrepancies.json", problems)
    counts = Counter(summary.values())
    write(out / "report.json", dict(config, versions=versions, counts=counts, results=summary))
    return 1 if counts["FAIL"] else 2 if counts["BLOCKED"] or not counts["PASS"] else 0


def cli():
    try:
        return main()
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        print("Incomplete run:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(cli())
