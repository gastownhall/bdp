"""Offline RC8 contrasts on normalized CLI observations. No client or server launch."""

from .core_evidence import encode, inventory, require
from .rc8_exits import CALL, MEMBER, cases, decode, diagnostic, output_ok


def delivery(mount):
    """Fixed two-client profile. Events are projected from one traced unsafe Call."""
    rows = {}
    for tty in (False, True):
        for placement in ("before", "after"):
            for kind in ("read", "success", "failure", "markdown-failure", "usage"):
                get = kind == "read"
                command = ["show", "item"] if get else ["call", MEMBER, "--arg", "ifRevision=r7"]
                fmt = "markdown" if kind == "markdown-failure" else "json"
                flag = "--output-mode" if kind == "usage" else "--output-format"
                argv = ([flag, fmt] + command if placement == "before"
                        else command + [flag, fmt])
                requests, frames = [], []
                failed = kind.endswith("failure")
                status = 409 if failed else 200
                if get:
                    requests.append(dict(method="GET", path=mount + "/item",
                                         accept="application/json", status=200))
                elif kind != "usage":
                    body = dict(arguments=dict(ifRevision="r7"), outputFormat=fmt)
                    requests.append(dict(method="POST", path=mount + CALL, body=body,
                                         accept="text/markdown" if fmt == "markdown"
                                         else "application/json", status=status))
                    correlation = dict(callId="call-17", cause="cause-9")
                    frames = [dict(kind="CallEnter", outputFormat=fmt, **correlation),
                              dict(kind="CallLeave", outputFormat="json", **correlation,
                                   outcome="failure" if failed else "success")]
                key = (tty, placement, kind)
                rows[key] = dict(argv=argv, tty=tty, requests=requests, frames=frames,
                                 exit=1 if kind == "usage" else 4 if failed else 0,
                                 delivery="usage" if kind == "usage" else "json")
    return rows


def check_delivery(key, mount, observed):
    row = observed.copy()
    stdout, stderr = row.pop("stdout"), row.pop("stderr")
    require(encode(row) == encode(delivery(mount)[key]), "delivery trace")
    kind = key[-1]
    if kind == "read":
        expected = dict(id=dict(id="item"), type="note", body="v")
        require(any(diagnostic(other) and not diagnostic(raw) and decode(raw) == expected
                    for raw, other in ((stdout, stderr), (stderr, stdout)) if raw.strip()),
                "fixture Show bytes")
    else:
        case = next(c for c in cases() if c.name == kind.removeprefix("markdown-"))
        require(output_ok(case, stdout, stderr), "machine result")


def operands(mount):
    """Core conventions without positional hints. Reuse the original target controls."""
    paths = {k: "/actions/" + k for k in ("show", "update", "delete", "echo")}
    rows = inventory(mount, paths, ["r1", "r2"])
    # The mixed aggregate exit remains a separate observation.
    del rows["show.mixed"]["exit"]
    mixed = rows["show.mixed"]
    positions = (0, 1, 2, 5)
    result = {"ordered": dict(argv=["show", "item@r1", "missing", "item@r2", "item@r1"],
                              requests=[mixed["requests"][i] for i in positions],
                              emitted=[mixed["emitted"][i] for i in positions])}
    for member in ("update", "delete"):
        row = rows[member + ".current"]
        for variant, tokens in [
            ("both", ["item", "--target", "item"]),
            ("two", ["item", "item"]),
            ("pin", ["item@r1"]),
            ("flag-pin", ["--target", "item@r1"]),
        ]:
            result[member + "." + variant] = dict(
                argv=[member, *tokens, *row["argv"][2:]], exit=1, requests=[],
                before=row["before"], after=row["before"].copy(), changes=[])
    for name in ("show.flag", "show.pins", "show.conflict", "show.mixed", "echo",
                 "update.current", "update.omitted", "delete.current", "delete.omitted"):
        result[name] = rows[name]
    result["echo.positional"] = dict(argv=["echo", "item"], exit=1, requests=[])
    return result


def deletion(mount):
    """Versioned fixture, no membership guard, independent rows per command."""
    rows = {}
    for name in ("default", "true", "false", "direct", "dependent", "consent-missing"):
        dependent = name in ("dependent", "consent-missing")
        preview = name in ("default", "true", "dependent")
        denied = name == "consent-missing"
        before = {"item": ["r1", "live"]}
        if dependent:
            before["child"] = ["r3", "live"]
        arguments = {"target": {"id": "item"}}
        argv = ["delete", "item"]
        if name == "direct":
            argv = None  # Direct HTTP control, no shell.
        else:
            arguments["dryRun"] = preview
            if name != "default":
                argv.append("--dry-run=" + str(preview).lower())
        request = dict(method="POST", path=mount + "/actions/delete/-/call",
                       arguments=arguments, status=409 if denied else 200)
        commit = not preview and not denied
        result = (dict(problem="referential-integrity") if denied else
                  dict(dryRun=preview, cascadeRequired=dependent,
                       affected=[dict(id="item", rev="r2")] if commit else
                       [dict(id=k) for k in before]))
        rows[name] = dict(argv=argv, requests=[request], before=before,
                          after={"item": ["r2", "retired"]} if commit else before.copy(),
                          changes=[["Deleted", "item", "r2"]] if commit else [],
                          allocated=["r2"] if commit else [], result=result,
                          exit=None if name == "direct" else 4 if denied else 0)
    return rows


def check_observations(mount, targets, deletes):
    require(encode(operands(mount)) == encode(targets), "target mismatch")
    require(encode(deletion(mount)) == encode(deletes), "delete mismatch")


def check_exit(route, name, observed):
    # Native observations are compatibility examples, never BDP status mappings.
    if route == "native-oss":
        expected = {"blocked-close": 1, "missing-update": 1, "partial-close": 1,
                    "guard-only-update": 13}[name]
    else:
        require(route == "bdp", "unknown route")
        expected = next(c.exit for c in cases() if c.name == name)
    require(type(observed) is int and observed == expected, "exit mismatch")
