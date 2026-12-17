"""Derive projected-client probes from the pinned package index, without a live provider."""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .frozen import PIN, Contracts, canonical, digest
from .projected import CONTEXT, REFLECT, invocation, unique, valid_request


def shape(expr, docs):
    if expr.startswith("["):
        return dict(kind="array", element=shape(expr[1:-1], docs))
    if expr.startswith(("core.ref<", "core.unpinned<")):
        return {"kind": "ref"}
    if expr == "core.Scope":
        return {
            "kind": "union",
            "options": [
                {"kind": "literal", "value": None},
                {"kind": "scalar", "of": "string", "constraints": {"format": "uri"}},
                {"kind": "literal", "value": "uri"},
            ],
        }
    if expr.startswith('"'):
        return dict(
            kind="union",
            options=[
                dict(kind="literal", value=json.loads(x)) for x in expr.split("|")
            ],
        )
    ns, name = expr.split(".", 1)
    if ns == "builtin" and name != "any":
        return dict(kind="scalar", of=name)
    if ns == "builtin":
        schema = {}
    else:
        name = name.split("<")[0]
        doc = docs[ns]
        definition = doc["$defs"][name]
        if "enum" in definition:
            return dict(
                kind="union",
                options=[dict(kind="literal", value=x) for x in definition["enum"]],
            )
        if definition.get("type") in ("string", "integer", "number", "boolean"):
            return dict(
                kind="scalar",
                of={"boolean": "bool"}.get(definition["type"], definition["type"]),
            )
        schema = {"$ref": doc["$id"] + "#/$defs/" + name}
    return dict(
        kind="json-type", jsonSchema={"kind": "inline", "text": canonical(schema)}
    )


def fixture(c):
    def bead(path, kind, body, metadata=None):
        item = dict(
            id=dict(id=path, rev=digest(canonical([body, metadata]).encode())),
            type=kind,
            storageClass="intrinsic",
            body=body,
            authority=dict(
                scope="uri",
                rev=PIN,
                id="https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md",
            ),
        )
        if metadata:
            item["metadata"] = metadata
        c.validate("core.Resource", item)
        return item

    caps = dict(
        scope=dict(
            revisionModel="versioned", idModel="permanent", storageClasses=["durable"]
        ),
        core=dict(show=dict(selector=False), call={}),
    )
    c.validate("core.Capabilities", caps)
    members = {}
    for row in c.calls:
        path = row["path"]
        types = c.types[path]
        params = [
            dict(p, type=shape(t, c.docs))
            for p, (_, t) in zip(row["parameters"], types["parameters"], strict=True)
        ]
        body = dict(
            memberName=path.split("/", 1)[1],
            about=row.get("about", ""),
            signature=dict(parameters=params, success=shape(types["returns"], c.docs)),
        )
        for key in ("safe", "pure", "idempotent", "atomic"):
            if key in row:
                body[key] = row[key]
        c.validate("core.Operation", body)
        ident = "sys/packages/" + path
        members["/" + ident] = bead(ident, "operation", body, row.get("metadata"))
    return [PIN, bead("sys/capabilities", "capabilities", caps), members]


@contextmanager
def client(kind, binary, catalog):
    # File inputs belong to the group. Client state and captured HTTP events
    # belong to one invocation, even on timeout or failed output decoding.
    with tempfile.TemporaryDirectory() as tmp:
        inputs = Path(tmp)

        def invoke(argv, stdin=None):
            with tempfile.TemporaryDirectory() as state:
                home = Path(state) / "home"
                home.mkdir()
                cwd = shutil.copytree(inputs, Path(state) / "client")
                with capture(catalog, Path(state) / "events") as (url, events):
                    if kind != "bdp":
                        setup = invocation(
                            binary, ["connect", url, "--protocol", "bdp"], home, cwd
                        )
                        if setup.returncode or PIN not in setup.stdout + setup.stderr:
                            raise RuntimeError("connect failed: " + setup.stderr[:300])
                        if any(
                            e[0] == "POST" and e[1] not in (CONTEXT, REFLECT)
                            for e in map(json.loads, events)
                        ):
                            raise RuntimeError("unexpected setup Call")
                    env = dict(
                        PATH="/usr/bin:/bin",
                        HOME=str(home),
                        BD_DISABLE_METRICS="1",
                        BD_DISABLE_EVENT_FLUSH="1",
                    )
                    if kind == "bdp":
                        env["BDP_SCOPE"] = url
                    elif argv[0] == "reflected":
                        env["BD_EXPERIMENTAL_PROPOSED"] = "1"
                    result = subprocess.run(
                        [binary, *argv],
                        cwd=cwd,
                        timeout=6,
                        text=True,
                        input=stdin,
                        stdin=subprocess.DEVNULL if stdin is None else None,
                        capture_output=True,
                        env=env,
                        check=False,
                    )
                    return result, list(map(json.loads, events))

        yield invoke, inputs


@contextmanager
def capture(catalog, trace):
    # Keep stderr available for diagnostics. Only the peer writes event rows.
    with subprocess.Popen(
        [sys.executable, "-m", "witness.cli_peer", str(trace)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        cwd=Path(__file__).resolve().parents[1],
    ) as peer:
        try:
            json.dump(catalog, peer.stdin)
            peer.stdin.close()
            port = peer.stdout.readline()
            if not port:
                raise RuntimeError("capture peer failed to start")
            with trace.open() as events:
                yield "http://127.0.0.1:" + str(int(port)), events
        finally:
            peer.kill()
            peer.wait()


def hints(obj):
    return obj.get("metadata", {}).get("extern", {}).get("cli", {})


def prefix(kind, row):
    if kind == "bd":
        return ["package", *row["path"].split("/")]
    if "modeOf" in hints(row):
        return ["reflected", *hints(row)["modeOf"]["of"].split("/")[1:]]
    name = (
        row.get("cli")
        or re.sub(r"([A-Z])", r"-\1", row["path"].split("/", 1)[1]).lower()
    )
    return ["reflected", *name.split()]


def arguments(kind, row, cwd):
    pos, flags, want, defaults = {}, [], {}, {}
    for p in row["parameters"]:
        name, t, cli = p["name"], p["type"], hints(p)
        if "default" in cli:
            defaults[name] = cli["default"]
        if not p["required"]:
            continue
        if t == "Scope":
            want[name] = None
            continue
        token = {
            "type": "issue/task",
            "priority": "2",
            "assignment": "phase=ready",
            "q": "sample",
            "assignee": "alex",
        }.get(name, "value-" + name)
        value = token
        if "ref<" in t or "unpinned<" in t:
            token = "demo-" + name
            value = {"id": token}
        if t == "Priority":
            value = int(token)
        if t == "any":
            token = canonical(value)
        if t.startswith("["):
            value = [value]
        if "source" in cli and "positional" not in cli:
            file = "sample-" + name + ".json"
            if name == "items":
                value = [dict(id="a", op="ops/ping", arguments={})]
            if name == "plan":
                value = dict(nodes=[], edges=[])
            text = value if isinstance(value, str) else canonical(value)
            if kind != "bdp" and not (
                kind == "bd-reflected" and "modeOf" in hints(row)
            ):
                flags.extend(["--" + name, text])
            else:
                (cwd / file).write_text(text)
                flags.extend(["--" + cli["source"]["file"], file])
        elif "positional" in cli:
            pos[cli["positional"]] = token
        else:
            flags.extend(["--" + cli.get("flag", name), token])
        want[name] = value
    return [pos[i] for i in sorted(pos)] + flags, want, defaults


def observe(invoke, argv, route, mode, want, defaults, help_route=None):
    try:
        result, events = invoke(argv)
    except (subprocess.TimeoutExpired, ValueError) as exc:
        return dict(argv=argv, errors=[type(exc).__name__])
    seen = [r for r in events if r[0] == "POST" and r[1] != REFLECT]
    errors = []
    record = dict(argv=argv, exit=result.returncode, errors=errors)
    output = result.stdout + result.stderr
    if mode in ("help", "unknown", "missing"):
        if seen:
            errors.append("unexpected dispatch")
        if mode == "help" and (
            result.returncode
            or (help_route or route)
            .removesuffix("/-/call")
            .removeprefix("/sys/packages/")
            not in result.stdout
        ):
            errors.append("help lacks target")
        if mode == "help" and help_route and "--graph" not in result.stdout:
            errors.append("help lacks graph mode")
        if mode == "missing" and (result.returncode <= 0 or not output.strip()):
            errors.append("unconfirmed refusal")
        if mode == "unknown" and (
            result.returncode <= 0 or "v3-no-such-flag" not in output
        ):
            errors.append("unconfirmed refusal")
    else:
        record.update(expected=want, defaults=defaults)
        if mode == "success":
            if result.returncode or "v3-wire-marker" not in result.stdout:
                errors.append("lost success value")
        if [e[1] for e in seen] != [route]:
            errors.append("no dispatch" if not seen else "wrong dispatch")
            record["routes"] = [e[1] for e in seen]
        else:
            try:
                req = json.loads(seen[0][2], object_pairs_hook=unique)
            except ValueError:
                req = None
            if not isinstance(req, dict):
                errors.append("invalid Request")
                return record
            args = req.get("arguments")
            record["actual"] = args
            if not valid_request(req):
                errors.append("invalid Request")
            if not isinstance(args, dict) or any(
                k not in args or canonical(args[k]) != canonical(v)
                for k, v in want.items()
            ):
                errors.append("wrong required arguments")
            if isinstance(args, dict):
                if any(
                    k not in defaults or canonical(v) != canonical(defaults[k])
                    for k, v in args.items()
                    if k not in want
                ):
                    errors.append("unexpected optional value")
                record["omitted_defaults"] = sorted(defaults.keys() - args.keys())
            if record.get("omitted_defaults"):
                errors.append("omitted CLI defaults")
            if mode != "success" and (
                result.returncode <= 0 or "fixture refusal" not in output
            ):
                errors.append("lost refusal")
    if errors:
        record["diagnostic"] = output[:230]
    return record


def main(kind, path):
    if kind not in ("bd", "bdp", "bd-reflected"):
        raise ValueError("use bd or bdp")
    binary = str(Path(path).resolve(strict=True))
    with open(binary, "rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    contracts = Contracts()
    catalog = fixture(contracts)
    rows = {}
    with client(kind, binary, catalog) as (invoke, cwd):
        for row in contracts.calls:
            path = row["path"]
            route = "/sys/packages/" + path + "/-/call"
            args, want, defaults = arguments(kind, row, cwd)
            probes = rows[path] = {}
            for label, extra in [
                ("help", ["--help"]),
                ("unknown", args + ["--v3-no-such-flag"]),
                ("call", args),
            ]:
                argv = prefix(kind, row) + extra
                parent = (
                    hints(row).get("modeOf", {}).get("of") if kind != "bd" else None
                )
                help_route = "/sys/packages/" + parent + "/-/call" if parent else None
                probes[label] = observe(
                    invoke, argv, route, label, want, defaults, help_route
                )
            if args and "modeOf" not in hints(row):
                probes["missing"] = observe(
                    invoke, prefix(kind, row), route, "missing", {}, {}
                )
            if kind != "bd":
                for alias in hints(row).get("aliases", []):
                    argv = ["reflected", *alias.strip("/").split("/"), *args]
                    probes[alias] = observe(invoke, argv, route, "call", want, defaults)
        show = next(r for r in contracts.calls if r["path"] == "stdlib/show")
        extra = {}
        for key, args, expected in [
            ("success", ["demo-hit"], {"refs": [{"id": "demo-hit"}]}),
            (
                "explicit-false",
                ["demo-a", "--current=false"],
                {"refs": [{"id": "demo-a"}], "current": False},
            ),
            (
                "plural",
                ["demo-b", "demo-a"],
                {"refs": [{"id": "demo-b"}, {"id": "demo-a"}]},
            ),
        ]:
            extra[key] = observe(
                invoke,
                prefix(kind, show) + args,
                "/sys/packages/stdlib/show/-/call",
                "success" if key == "success" else "call",
                dict(expected, scope=None),
                {},
            )
        extra["zero"] = observe(
            invoke,
            prefix(kind, next(r for r in contracts.calls if r["path"] == "stdlib/list"))
            + ["--limit", "0"],
            "/sys/packages/stdlib/list/-/call",
            "call",
            dict(scope=None, limit=0),
            {},
        )
        for row in contracts.calls:
            name = row["path"]
            if name in ("stdlib/import", "stdlib/batch", "stdlib/createGraph"):
                args, want, defaults = arguments("bdp", row, cwd)
                extra["file/" + name] = observe(
                    invoke,
                    prefix(kind, row) + args,
                    "/sys/packages/" + name + "/-/call",
                    "call",
                    want,
                    defaults,
                )
            if name == "stdlib/delete":
                surfaces = [prefix(kind, row)]

                for start in surfaces:
                    for option in (None, True, False):
                        args = ["demo-abc"]
                        if option is not None:
                            args.append(
                                ("--dry-run=" if kind == "bdp" else "--dryRun=")
                                + str(option).lower()
                            )
                        want = dict(
                            refs=[dict(id="demo-abc")],
                            dryRun=True if option is None else option,
                        )
                        extra[start[0] + "/delete/" + str(option)] = observe(
                            invoke,
                            start + args,
                            "/sys/packages/stdlib/delete/-/call",
                            "call",
                            want,
                            {},
                        )
    variants = scope_cases(kind, binary, contracts)
    print(
        json.dumps(
            dict(
                target=PIN,
                sha256=sha,
                catalog=digest(canonical(catalog).encode()),
                client=kind,
                rows=rows,
                extra=extra,
                scopes=variants,
            ),
            indent=2,
        )
    )
    return int(
        len(rows) != 90
        or any(r["errors"] for item in rows.values() for r in item.values())
        or any(r["errors"] for r in extra.values())
        or any(r["errors"] for group in variants.values() for r in group.values())
    )


def scope_cases(kind, binary, contracts):
    result = {}
    for profile in ("annotated", "cited", "domain"):
        catalog = fixture(contracts)
        group = result[profile] = {}
        selected = []
        for row in contracts.calls:
            if not any(
                p["name"] == "scope" and p["required"] and p["type"] == "Scope"
                for p in row["parameters"]
            ):
                continue
            if profile != "annotated" and row["path"] != "stdlib/show":
                continue
            selected.append(row)
            ident = "/sys/packages/" + row["path"]
            item = catalog[2][ident]
            param = next(
                p
                for p in item["body"]["signature"]["parameters"]
                if p["name"] == "scope"
            )
            if profile == "annotated":
                param["metadata"] = {"lumen": {"type": "Scope"}}
            elif profile == "cited":
                param["type"] = dict(
                    kind="json-type",
                    id="/$defs/Scope",
                    jsonSchema=dict(kind="url", url=contracts.docs["core"]["$id"]),
                )
            else:
                param["type"] = dict(kind="scalar", of="string")
                param["metadata"] = {"extern": {"cli": {"flag": "region"}}}
            item["id"]["rev"] = digest(
                canonical([item["body"], item.get("metadata")]).encode()
            )
            contracts.validate("core.Operation", item["body"])
        if len(selected) != (25 if profile == "annotated" else 1):
            raise RuntimeError("scope probe count changed")
        with client(kind, binary, catalog) as (invoke, cwd):
            for row in selected:
                argv, want, defaults = arguments(kind, row, cwd)
                if profile == "domain":
                    argv += ["--region", "regional"]
                    want["scope"] = "regional"
                group[row["path"]] = observe(
                    invoke,
                    prefix(kind, row) + argv,
                    "/sys/packages/" + row["path"] + "/-/call",
                    "call",
                    want,
                    defaults,
                )
    return result


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
