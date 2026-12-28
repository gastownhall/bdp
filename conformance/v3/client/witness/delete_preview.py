"""Offline #1435 checks. Never interpret a command with a shell."""
import json
import re
import shlex
from itertools import product


def require(ok, why):
    if not ok:
        raise ValueError(why)


def exact(actual, expected):
    require(json.dumps(actual, sort_keys=True, allow_nan=False) ==
            json.dumps(expected, sort_keys=True, allow_nan=False), "observation mismatch")


# Lex one line of POSIX literal words. shlex alone also accepts substitutions,
# redirections and operators as text. Validate the original quoting first.
ATOM = re.compile(r"""[a-zA-Z0-9_./,:+=@%-]+|'[^']*'|"[^"\\$`!]*"|\\'""")


def words(line):
    require(type(line) is str and line and line.isprintable(), "single printable line")
    i = 0
    while i < len(line):
        if line[i] == " ":
            i += 1
            continue
        match = ATOM.match(line, i)
        require(match is not None, "nonliteral command")
        i = match.end()
    return shlex.split(line, comments=False, posix=True)


def operands(line, binding):
    argv = words(line)
    exact(argv[:len(binding)], binding)
    flags = {}
    tail = iter(argv[len(binding):])
    for word in tail:
        name, sep, value = word.partition("=")
        if not word.startswith("-"):
            name, value = "--target", word
        elif name == "--cascade":
            require(not sep or value == "true", "cascade spelling")
            value = True
        else:
            require(name in ("--dry-run", "--target", "--if-revision", "--if-affected"),
                    "unexpected option")
            if not sep:
                require(name != "--dry-run", "explicit --dry-run=false required")
                value = next(tail, None)
                require(value is not None and not value.startswith("-"), "missing operand")
        require(name not in flags, "duplicate operand")
        flags[name] = value
    return flags


def cases():
    for core, protected, cascade, revision in product((False, True), repeat=4):
        binding = ["bdp", *(["core"] if core else []), "delete"]
        target = "notes/42" if not revision else "notes/A's draft"
        args = dict(target=dict(id=target), dryRun=True)
        argv = binding + [target]
        if revision:
            args["ifRevision"] = "rev+1/old="
            argv += ["--if-revision", args["ifRevision"]]
        affected = [target] + (["child/2"] if cascade else [])
        name = ".".join(["core" if core else "ordinary", "guard" if protected else "unsupported",
                         "cascade" if cascade else "single", "revision" if revision else "plain"])
        yield name, dict(binding=binding, protected=protected, affected=affected,
                         argv=argv, arguments=args)


def review(row, topics):
    # Human reviewer supplies visible verbatim evidence, never front matter.
    text = row["visible"]
    exact(sorted(row["excerpts"]), sorted(topics))
    for excerpt in row["excerpts"].values():
        require(type(excerpt) is str and excerpt.strip() and excerpt in text, "missing visible evidence")


def check(case, row, scope, credential):
    """case and scope come from independent setup. row contains one preview."""
    exact(row["argv"], case["argv"])
    exact(row["reviewed_commands"], 1)
    exact(row["requests"], [[scope, case["arguments"]]])
    exact([row["exit"], row["effects"], row["automatic"]], [0, [], []])
    require(scope and credential, "fixture inputs")
    for stream in (row["visible"], row["stderr"]):
        require(credential not in stream, "credential leak")
    exact(row["outcome"]["kind"], "success")
    result = row["outcome"]["value"]
    ids = case["affected"]
    exact(result["dryRun"], True)
    exact(result["affected"], [dict(id=x) for x in ids])
    exact(result["cascadeRequired"], len(ids) > 1)
    expected = {"--target": ids[0], "--dry-run": "false"}
    if "ifRevision" in case["arguments"]:
        expected["--if-revision"] = case["arguments"]["ifRevision"]
    if len(ids) > 1:
        expected["--cascade"] = True
    topics = ["unchanged", "same scope"]
    if case["protected"]:
        token = result.get("affectedToken")
        require(type(token) is str and token and token.isprintable(), "unrepresentable fixture token")
        expected["--if-affected"] = token
    else:
        require("affectedToken" not in result, "unexpected token")
        topics += ["membership may change", "no token", "unguarded"]
    # Dedicated, unwrapped plain text fixture. Check the actual displayed line.
    lines = row["visible"].splitlines()
    commands = [s.strip() for s in lines if re.match(r"^\s*bdp(?:\s|$)", s)]
    require(len(commands) == 1, "one visible command")
    exact(operands(commands[0], case["binding"]), expected)
    description = "\n".join(s for s in lines if s.strip() != commands[0])
    review(dict(row, visible=description), topics)
    for target in ids:
        require(target in description, "affected list")
    exact(row["reviewed_ids"], ids)


def check_machine(case, row, scope, reply_bytes):
    """One separate redirected or explicit JSON observation with original Reply bytes."""
    exact(row["requests"], [[scope, case["arguments"]]])
    exact([row["exit"], row["stderr"], row["effects"], row["automatic"]], [0, "", [], []])
    def unique(items):
        require(len(items) == len(dict(items)), "duplicate field")
        return dict(items)

    def decode(raw):
        require(type(raw) is bytes, "expected machine bytes")
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)

    require(row["mode"] in ("explicit-json", "redirected-json"), "output mode")
    original = decode(reply_bytes)
    exact(original["outcome"]["kind"], "success")
    exact(original["outcome"]["value"]["dryRun"], True)
    exact(decode(row["stdout"]), original)


def check_stale(case, preview, row, scope, credential):
    """A separate, deliberately requested commit after a membership change."""
    check(case, preview, scope, credential)
    require(case["protected"], "guard required")
    args = dict(case["arguments"], dryRun=False,
                ifAffected=preview["outcome"]["value"]["affectedToken"])
    if len(case["affected"]) > 1:
        args["cascade"] = True
    exact(row["requests"], [[scope, args]])
    exact([row["status"], row["problem"], row["exit"], row["effects"], row["automatic"]],
          [412, "precondition-failed", 4, [], []])
    review(row, ["fresh preview"])
    require(credential not in row["visible"] + row["stderr"], "credential leak")
