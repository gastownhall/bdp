"""Project named operations from their installed declarations."""

import csv
import json
import os
import re
import sys
import uuid
from pathlib import Path

from . import Client, ProtocolError, Settlement, _PREFER_MARKDOWN, route
from .metadata import BUILTINS, Options, encode, is_bool

# Mirror the reviewed Set 1 manifest in the standalone wheel. Never resolve
# a discovery URI over the network or infer its package from a suffix.
SET1 = "urn:bdp:rc7:252b7e2251de2712cfe189cb801e6b092603dea1d71975ed746530e86be70aa9"
CURRENT_SET1 = "urn:bdp:rc7:1b0ff979b5102833020371772b0ec66c8d6ca1c8b0a0375b1158c01ac335dff7"
GROUPED_SET1 = "urn:bdp:rc7:d6b527c82d62dda35bc72d571d635c638a73fb8ea170b998292db83ea4c4d991"
PREFIX_SET1 = "urn:bdp:rc7:90286059ba6607b7044dcef5241c27b81889979ff3bc88a325f934842c9c0a3b"
PAGED_SET1 = "urn:bdp:rc7:707d5c5a98c64a42d2fb2d16c2e81813b89c0c8afc91e399f4ebed9afaaf11ab"
EXPORT_SET1 = "urn:bdp:rc7:67432cf2dd1e5ac8280c9a01d74f5d2050d3348495ab7e63693ed30e1dd96d40"
RC8_SET1 = "urn:bdp:rc7:8b539b9fc4a09d8e2653c323fa15f09ceae09a6a39bde720339cb5e740088fea"
RC811_SET1 = "urn:bdp:rc7:d28d8d43034e0661cd027cb6e4766da89c0d23d4a86029f7464e1760e6e4a47c"
RC812_SET1 = "urn:bdp:rc7:5999b9c0cebb08d29e7e9b880f86b759bc4b0afd0c618e287f5fbe02abd33c39"
NATIVE_SET1 = "urn:bdp:rc7:e0b849c5841b981349d2a2915f9b89f012b417ef87d9ac4062ea394c4ba657c4"
RC813_SET1 = "urn:bdp:rc7:7073a5cac4917afd3ac9159e5b7e446cd20b090255fadf7e09dcd03b17060bf4"
STANDARD = {
    f"{pin}:{name}": name
    for pin in (SET1, CURRENT_SET1, GROUPED_SET1, PREFIX_SET1, PAGED_SET1, EXPORT_SET1, RC8_SET1, RC811_SET1, RC812_SET1, NATIVE_SET1, RC813_SET1)
    for name in ("core", "stdlib")
}
LEGACY = {
    ("uri", f"https://pkg.gastownhall.dev/{name}", revision): name
    for name in ("core", "stdlib")
    for revision in (
        "3cba332cfb16603cc965bd49fcd5eb4846c8948c",  # RC6
        "v1",  # mounted compatibility peer
    )
}
LEGACY[
    (
        "uri",
        "https://pkg.gastownhall.dev/core",
        "71e0cc743517af5233f83bbafad309e82c92ad11",
    )
] = "core"  # RC5.1
USAGE = "usage: bdp-python [--scope URL] [reflected] COMMAND [--json]"


def standard_package(body):
    value = body.get("packageAuthority")
    if isinstance(value, str):
        return STANDARD.get(value)
    if isinstance(value, dict) and value.keys() == {"scope", "id", "rev"}:
        key = (value["scope"], value["id"], value["rev"])
        if all(isinstance(part, str) for part in key):
            return LEGACY.get(key)
    return None


def cli_hints(kind, *sources):
    # Current descriptors use a literal key. Legacy peers nest it under extern.
    found = None
    for source in sources:
        metadata = source.get("metadata", {})
        if not isinstance(metadata, dict) or not isinstance(metadata.get("extern", {}), dict):
            raise ProtocolError(f"invalid {kind} hints")
        for obj, key in ((metadata, "extern.cli"), (metadata.get("extern", {}), "cli")):
            if key not in obj:
                continue
            value = obj[key]
            if not isinstance(value, dict):
                raise ProtocolError(f"invalid {kind} hints")
            # Distinguish JSON booleans from integers, ignoring object key order.
            if found is not None and (
                json.dumps(found, sort_keys=True) != json.dumps(value, sort_keys=True)
            ):
                raise ProtocolError(f"conflicting {kind} hints")
            found = value
    return found or {}


def operation_hints(row, body):
    value = cli_hints("operation", row, body)
    aliases = value.get("aliases", [])
    if (
        not isinstance(value.get("name", ""), str)
        or not isinstance(value.get("hidden", False), bool)
        or not isinstance(aliases, list)
        or not all(isinstance(alias, str) for alias in aliases)
    ):
        raise ProtocolError("invalid operation hints")
    return value


def parameter_hints(param):
    value = cli_hints("parameter", param)
    if "positional" in value and (
        type(value["positional"]) is not int or value["positional"] < 0
    ):
        raise ProtocolError("invalid positional parameter hints")
    return value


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
            raise ProtocolError(f"ambiguous option {flag}")
        flags[flag] = (p, file)

    for p in params:
        h = parameter_hints(p)
        if connection(p):
            continue
        if "positional" in h:
            if h["positional"] in positions:
                raise ProtocolError("ambiguous positional argument")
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


# csv.reader(strict=True) still accepts a quote inside an unquoted field.
_CSV_FIELD = r'(?:[^",\r\n]*|"(?:[^"]|"")*")'
_CSV_RECORD = re.compile(rf"{_CSV_FIELD}(?:,{_CSV_FIELD})*(?:\r?\n)?")


def array_flag(text):
    if not text.rstrip("\r\n") or not _CSV_RECORD.fullmatch(text):
        raise ValueError("expected one CSV record per flag")
    return next(csv.reader([text], strict=True))


def bind(params, tokens, policy, *, root_show=False, legacy=False):
    flags, positions = parameter_flags(params)
    if root_show and not positions:
        # The standard root spelling is "show ID" even when discovery
        # only supplies a named target. Keep --target as an alias.
        for p in params:
            if p["name"] == "target":
                positions[0] = p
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

    targets = []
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
            if root_show and p["name"] == "target" and pos + 1 not in positions:
                targets.append(convert({"kind": "ref"}, text))
                continue
            if p["type"]["kind"] != "array" or pos + 1 in positions:
                pos += 1
        if file and p["type"]["kind"] == "array":
            value = json.loads(text)
            if not isinstance(value, list):
                raise ValueError("expected JSON array")
        elif p["type"]["kind"] == "array" and not legacy:
            # Only flags use CSV. A positional is always one whole element.
            words = array_flag(text) if token.startswith("-") else [text]
            value = [convert(p["type"]["element"], word) for word in words]
        elif (
            (root_show and p["name"] == "target")
            or p.get("metadata", {}).get("lumen", {}).get("type") == "ResourceRef"
        ):
            value = convert({"kind": "ref"}, text)
        else:
            value = convert(p["type"], text)
        add(p, value)
    if targets:
        add(positions[pos], targets[0] if len(targets) == 1 else targets)
    for p in params:
        name = p["name"]
        h = parameter_hints(p)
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
    return values, options.values, options.mode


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


def emit(client, value):
    if client.last_transfer is not None:
        sys.stdout.buffer.write(client.last_transfer)
    elif client.last_media == "text/markdown":
        sys.stdout.write(value)
    else:
        print(encode(value))


def output_mode(client, explicit, machine):
    if explicit is not None:
        return explicit
    if machine or client.legacy or not sys.stdout.isatty():
        return "json"
    return _PREFER_MARKDOWN


def show_many(client, targets, select, metadata, mode):
    # Validate the entire invocation before the first application GET.
    for ref in targets:
        if ref.get("scope") is not None or "id" not in ref:
            raise ValueError("expected local target")
        route(ref["id"])
        if "rev" in ref and (not isinstance(ref["rev"], str) or not ref["rev"]):
            raise ValueError("invalid revision")

    results = []
    missed = False
    for ref in targets:
        try:
            value = client.show(
                ref["id"], revision=ref.get("rev"), select=select,
                metadata=metadata, mode=mode,
            )
        except Settlement as exc:
            if exc.status not in (404, 410):
                raise
            value = exc.body
            missed = True
        results.append((client.last_media, value))

    if any(media == "text/markdown" for media, _ in results):
        for i, (media, value) in enumerate(results):
            if i:
                sys.stdout.write("\n\n")
            sys.stdout.write(value if media == "text/markdown" else encode(value))
    else:
        print(encode([value for _, value in results]))
    return 4 if missed else 0


def project(client, tokens, *, reflected=False, machine=False):
    caps = client.bootstrap()
    offset = command_offset(tokens, client.policy)
    prefix, tokens = tokens[:offset], tokens[offset:]
    direct = {
        "discover": client.discover,
        "capabilities": client._capabilities,
        "types": client.types,
        "operations": client.operations,
    }
    if not reflected and tokens and tokens[0] in direct:
        if "--help" in tokens:
            service_help(client.policy, ())
            return
        _, metadata, mode = bind([], prefix + tokens[1:], client.policy)
        mode = output_mode(client, mode, machine)
        if mode == "jsonl" and tokens[0] in ("discover", "capabilities"):
            raise ValueError("requested format unavailable")
        value = direct[tokens[0]](metadata=metadata, mode=mode)
        emit(client, value)
        return
    commands = {}
    listed = set()
    modes = {}
    for row in client._catalog(caps, reflected):
        body = row["body"]
        member = body["memberName"]
        # These Core declarations have no Call suffix. Keep direct commands
        # separate from both root and reflected operation projection.
        if body.get("packageAuthority") in (RC811_SET1 + ":core", RC812_SET1 + ":core", NATIVE_SET1 + ":core", RC813_SET1 + ":core") and member in (
            "types", "operations", "revisions", "changes", "export", "import", "invoke"
        ):
            continue
        if reflected:
            h = operation_hints(row, body)
        else:
            # Root words are package-relative. Keep the installed ID for dispatch.
            if standard_package(body) is None:
                continue
            h = {}
        if "modeOf" in h:
            mode = h["modeOf"]
            choices = modes.setdefault(mode["of"], {})
            option = "--" + mode["flag"]
            if option in choices:
                raise ProtocolError("ambiguous mode")
            choices[option] = row
            continue
        for name in dict.fromkeys(
            [h.get("name", kebab(member)), *h.get("aliases", [])]
        ):
            words = tuple(name.strip("/").replace("/", " ").split())
            if not words:
                raise ProtocolError("empty command name")
            if not h.get("hidden"):
                listed.add(words)
            rows = commands.setdefault(words, [])
            if not rows or rows[-1] is not row:
                rows.append(row)
    matches = [words for words in commands if tuple(tokens[: len(words)]) == words]
    if not tokens or tokens == ["--help"]:
        print("\n".join(sorted(" ".join(k) for k in listed)))
        return
    if not matches:
        raise ValueError("unknown operation")
    words = max(matches, key=len)
    if len(commands[words]) != 1:
        raise ProtocolError("ambiguous operation")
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
            print("--" + kebab(parameter_hints(p).get("flag", p["name"])), p["name"])
        return
    selected = [
        modes[arg.split("=", 1)[0]] for arg in args if arg.split("=", 1)[0] in modes
    ]
    if len(selected) > 1:
        raise ValueError("conflicting modes")
    if selected:
        row = selected[0]
    if row["id"].get("scope") is not None:
        raise ProtocolError("expected local operation")
    body = row["body"]
    show = standard_package(body) == "core" and body["memberName"] == "show"
    args, metadata, mode = bind(
        body["signature"].get("parameters", []), args, client.policy,
        root_show=show and not client.legacy,
        legacy=client.legacy,
    )
    mode = output_mode(client, mode, machine)
    if show:
        if mode == "jsonl":
            raise ValueError("requested format unavailable")
        ref = args["target"]
        if isinstance(ref, list):
            return show_many(client, ref, args.get("select"), metadata, mode)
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
    emit(client, value)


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
        machine = argv[-1:] == ["--json"]
        if machine:
            argv.pop()
        client = Client(url)
        return project(client, argv, reflected=reflected, machine=machine) or 0
    except Settlement as exc:
        if client.last_transfer is not None:
            sys.stdout.buffer.write(client.last_transfer)
        else:
            print(encode(exc.body))
        kind = exc.body.get("kind")
        if kind == "canceled":
            return 0
        if kind == "failure":
            return 4
        # A stream can settle with a fault after HTTP 200 has been sent.
        status = exc.status
        if kind == "fault":
            problem = exc.body.get("problem")
            if isinstance(problem, dict):
                status = problem.get("status", status)
        if status == 501:
            return 3
        return 4 if isinstance(status, int) and 400 <= status < 500 else 5
    except (ValueError, csv.Error) as exc:
        print(exc, file=sys.stderr)
        return 1
    except (
        ProtocolError,
        KeyError,
        TypeError,
        IndexError,
        OSError,
        AttributeError,
        RecursionError,
    ) as exc:
        print(exc, file=sys.stderr)
        return 5


def entry():
    """zipapp ignores returned exit codes."""
    raise SystemExit(main())
