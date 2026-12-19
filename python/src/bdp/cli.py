"""Project named operations from their installed declarations."""

import csv
import json
import os
import re
import sys
import uuid
from pathlib import Path

from . import Client, ProtocolError, Settlement
from .metadata import BUILTINS, Options, encode, is_bool

CORE = "https://pkg.gastownhall.dev/core"
STDLIB = "https://pkg.gastownhall.dev/stdlib"
USAGE = "usage: bdp-python [--scope URL] [reflected] COMMAND [--json]"


def hints(obj):
    return obj.get("metadata", {}).get("extern", {}).get("cli", {})


def kebab(name):
    return re.sub("([A-Z])", r"-\1", name).lower()


def connection(p):
    t = p["type"]
    return p["name"] == "scope" and (
        t.get("id") == "/$defs/Scope"
        or (
            t["kind"] == "union"
            and any(x.get("value") == "uri" for x in t["options"])
            and any(x.get("value", 1) is None for x in t["options"])
        )
    )


def convert(t, text):
    kind = t["kind"]
    if kind == "ref":
        if text.startswith("{"):
            return json.loads(text)
        ident, sep, rev = text.partition("@")
        return {"id": ident, **({"rev": rev} if sep else {})}
    if kind == "array":
        if text.startswith("[") and t["element"]["kind"] != "json-type":
            return json.loads(text)
        words = next(csv.reader([text])) if text.startswith('"') else [text]
        return [convert(t["element"], v) for v in words]
    if kind == "union":
        for opt in t["options"]:
            if opt.get("value") == text:
                return text
        return json.loads(text)
    if kind == "scalar":
        name = t["of"]
        if name == "string":
            return text
        if name == "integer":
            return int(text)
        if name == "number":
            return float(text)
        if name == "bool" and text in ("true", "false"):
            return text == "true"
        raise ValueError(f"invalid {name}")
    schema = t.get("jsonSchema", {})
    if schema.get("kind") == "inline":
        doc = json.loads(schema["text"])
        if isinstance(doc, dict):
            ref = doc.get("$ref", "")
            if ref.startswith("#/$defs/"):
                doc = doc.get("$defs", {}).get(ref[8:], {})
            if doc.get("type") == "string":
                return text
    return json.loads(text)


def parameter_flags(params):
    flags = {}
    positions = {}

    def register(flag, p, file=False):
        if flag in BUILTINS:
            return
        if flag in flags and flags[flag] != (p, file):
            raise ValueError(f"ambiguous option {flag}")
        flags[flag] = (p, file)

    for p in params:
        h = hints(p)
        if connection(p):
            continue
        if "positional" in h:
            if h["positional"] in positions:
                raise ValueError("ambiguous positional argument")
            positions[h["positional"]] = p
        name = h.get("flag", p["name"])
        for alias in [name, kebab(name), *h.get("aliases", [])]:
            register("--" + alias, p)
        if "short" in h:
            register("-" + h["short"], p)
        source = h.get("source", {})
        if "file" in source:
            register("--" + source["file"], p, True)

    return flags, positions


def bind(params, tokens, policy):
    flags, positions = parameter_flags(params)
    service = policy.flags(flags)
    options = Options()
    values = {}

    def add(p, value):
        name = p["name"]
        if name in values:
            if p["type"]["kind"] != "array":
                raise ValueError(f"duplicate {name}")
            values[name].extend(value)
        else:
            values[name] = value

    pos = 0
    it = iter(tokens)
    for token in it:
        if options.consume(token, it, service):
            continue
        file = False
        if token.startswith("-"):
            flag, eq, text = token.partition("=")
            if flag not in flags:
                raise ValueError(f"unknown option {flag}")
            p, file = flags[flag]
            if not eq:
                if p["type"].get("of") == "bool" and not file:
                    text = "true"
                else:
                    text = next(it, None)
            if text is None:
                raise ValueError(f"missing value for {flag}")
            if file:
                text = Path(text).read_text(encoding="utf-8")
        else:
            if pos not in positions:
                raise ValueError("unexpected positional argument")
            p = positions[pos]
            text = token
            if p["type"]["kind"] != "array" or pos + 1 in positions:
                pos += 1
        if file and p["type"]["kind"] == "array":
            value = json.loads(text)
            if not isinstance(value, list):
                raise ValueError("expected JSON array")
        elif p.get("metadata", {}).get("lumen", {}).get("type") == "ResourceRef":
            value = convert({"kind": "ref"}, text)
        else:
            value = convert(p["type"], text)
        add(p, value)
    for p in params:
        name = p["name"]
        h = hints(p)
        if name in values:
            continue
        if connection(p):
            if p.get("required"):
                values[name] = None
            continue
        if h.get("source", {}).get("stdin") and not sys.stdin.isatty():
            data = sys.stdin.read()
            if data:
                if p["type"]["kind"] == "array":
                    for line in data.splitlines():
                        add(p, convert(p["type"], line))
                else:
                    add(p, convert(p["type"], data))
                continue
        if "default" in p:
            continue
        if "default" in h:
            values[name] = h["default"]
        elif p.get("required"):
            raise ValueError(f"missing {name}")
    return values, options.values, options.mode if options.mode is not None else "json"


def service_help(policy, occupied):
    print("--request-metadata JSON", "--output-mode FORMAT")
    for flag, p in policy.flags(occupied).items():
        default = " (default " + encode(p["default"]) + ")" if "default" in p else ""
        print(flag, p.get("about", "") + default)


def command_offset(tokens, policy):
    # Only determine global option widths here. The selected operation's
    # flags take precedence during binding, including for prefix flags.
    flags = policy.flags()
    i = 0
    while i < len(tokens):
        flag, eq, _ = tokens[i].partition("=")
        if flag not in flags and flag not in ("--output-mode", "--request-metadata"):
            break
        i += 1
        if not eq and (flag not in flags or not is_bool(flags[flag]["type"])):
            i += 1
    if i and i >= len(tokens):
        raise ValueError("missing command")
    return i


def emit(client, value, mode):
    if client.last_transfer is not None:
        sys.stdout.buffer.write(client.last_transfer)
    elif mode == "markdown":
        sys.stdout.write(value)
    else:
        print(encode(value))


def project(client, tokens, *, reflected=False):
    caps = client.bootstrap()
    offset = command_offset(tokens, client.policy)
    prefix, tokens = tokens[:offset], tokens[offset:]
    direct = {
        "discover": client.discover,
        "capabilities": lambda **kw: client.show("sys/capabilities", **kw),
        "types": client.types,
        "operations": client.operations,
    }
    if not reflected and tokens and tokens[0] in direct:
        if "--help" in tokens:
            service_help(client.policy, ())
            return
        _, metadata, mode = bind([], prefix + tokens[1:], client.policy)
        value = direct[tokens[0]](metadata=metadata, mode=mode)
        emit(client, value, mode)
        return
    commands = {}
    modes = {}
    for row in client._catalog(caps, reflected):
        body = row["body"]
        h = hints(row) or hints(body)
        member = body["memberName"]
        if not reflected:
            # Root words are package-relative. Keep the installed ID for dispatch.
            if body.get("packageAuthority", {}).get("id") not in (CORE, STDLIB):
                continue
            h = {}
        if "modeOf" in h:
            mode = h["modeOf"]
            choices = modes.setdefault(mode["of"], {})
            option = "--" + mode["flag"]
            if option in choices:
                raise ValueError("ambiguous mode")
            choices[option] = row
            continue
        for name in dict.fromkeys(
            [h.get("name", kebab(member)), *h.get("aliases", [])]
        ):
            words = tuple(name.strip("/").replace("/", " ").split())
            if not words:
                raise ValueError("empty command name")
            rows = commands.setdefault(words, [])
            if not rows or rows[-1] is not row:
                rows.append(row)
    matches = [words for words in commands if tuple(tokens[: len(words)]) == words]
    if not tokens or tokens == ["--help"]:
        print("\n".join(sorted(" ".join(k) for k in commands)))
        return
    if not matches:
        raise ValueError("unknown operation")
    words = max(matches, key=len)
    if len(commands[words]) != 1:
        raise ValueError("ambiguous operation")
    row = commands[words][0]
    args = prefix + tokens[len(words) :]
    path = row["id"]["id"].removeprefix("sys/packages/")
    modes = modes.get(path, {})
    if "--help" in args:
        print(*words, path, *modes)
        params = row["body"]["signature"].get("parameters", [])
        flags, _ = parameter_flags(params)
        service_help(client.policy, flags)
        for p in params:
            print("--" + kebab(hints(p).get("flag", p["name"])), p["name"])
        return
    selected = [
        modes[arg.split("=", 1)[0]] for arg in args if arg.split("=", 1)[0] in modes
    ]
    if len(selected) > 1:
        raise ValueError("conflicting modes")
    if selected:
        row = selected[0]
    if row["id"].get("scope") is not None:
        raise ValueError("expected local operation")
    args, metadata, mode = bind(
        row["body"]["signature"].get("parameters", []), args, client.policy
    )
    body = row["body"]
    if (
        body.get("packageAuthority", {}).get("id") == CORE
        and body["memberName"] == "show"
    ):
        ref = args["target"]
        if ref.get("scope") is not None:
            raise ValueError("expected local target")
        value = client.show(
            ref["id"],
            revision=ref.get("rev"),
            select=args.get("select"),
            metadata=metadata,
            mode=mode,
        )
    else:
        kind = body["signature"].get("success", {}).get("kind")
        if kind == "stream" or (mode in ("sse", "jsonl") and kind != "sequence"):
            raise ValueError("requested format unavailable")
        key = uuid.uuid4().hex if client.legacy or body.get("idempotency") else None
        value = client.call(
            row["id"]["id"], args, key=key, metadata=metadata, mode=mode
        )
    emit(client, value, mode)


def main():
    argv = sys.argv[1:]
    try:
        url = os.getenv("BDP_SCOPE")
        if argv[:1] == ["--scope"]:
            if len(argv) < 2:
                raise ValueError(USAGE)
            url, argv = argv[1], argv[2:]
        if not url:
            if not argv or argv == ["--help"]:
                print(USAGE)
                print(
                    "Core and Stdlib commands are available at the root of a connected scope."
                )
                return 0
            raise ValueError(USAGE)
        reflected = argv[:1] == ["reflected"]
        if reflected:
            argv = argv[1:]
        # Preserve flag values verbatim. JSON is already the default.
        if argv[-1:] == ["--json"]:
            argv.pop()
        client = Client(url)
        project(client, argv, reflected=reflected)
        return 0
    except Settlement as exc:
        if client.last_transfer is not None:
            sys.stdout.buffer.write(client.last_transfer)
        else:
            print(encode(exc.body))
        kind = exc.body.get("kind")
        if kind == "canceled":
            return 0
        if exc.status in (405, 501):
            return 3
        if kind in ("failure", "fault") or "code" in exc.body:
            return 4
        return 5
    except ProtocolError as exc:
        print(exc, file=sys.stderr)
        return 5
    except (
        KeyError,
        TypeError,
        ValueError,
        IndexError,
        OSError,
        AttributeError,
        RecursionError,
        csv.Error,
    ) as exc:
        print(exc, file=sys.stderr)
        return 2


def entry():
    """zipapp ignores returned exit codes."""
    raise SystemExit(main())
