"""Scope-local service declarations and lossless JSON scalar mirrors."""

import json
import re

MEDIA = {
    "json": "application/json",
    "markdown": "text/markdown",
    "jsonl": "application/jsonl",
    "sse": "text/event-stream",
}
BUILTINS = {"--scope", "--help", "--json", "--request-metadata", "--output-mode"}


def encode(value):
    return json.dumps(value, allow_nan=False, separators=(",", ":"))


def decode(text):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate JSON key")
        return obj

    value = json.loads(text, object_pairs_hook=unique)
    encode(value)
    return value


def accepts(schema, value):
    kind = schema["kind"]
    if kind == "union":
        return any(accepts(s, value) for s in schema["options"])
    if kind == "literal":
        return type(value) is type(schema["value"]) and value == schema["value"]
    if kind == "scalar":
        return type(value) in {
            "string": (str,),
            "bool": (bool,),
            "integer": (int,),
            "number": (int, float),
        }.get(schema["of"], ())
    return False


def declarations(rows, *, reply=False):
    by_name = {}
    seen = {"outputmode"}
    for p in rows:
        name = p["name"]
        if not re.fullmatch("[A-Za-z][A-Za-z0-9-]*", name) or name.lower() in seen:
            raise ValueError("invalid or duplicate metadata declaration")
        seen.add(name.lower())
        schema = p["type"]
        options = schema["options"] if schema["kind"] == "union" else [schema]
        if not options or any(
            not (
                s["kind"] == "scalar"
                and s["of"] in ("string", "bool", "number", "integer")
                or s["kind"] == "literal"
                and (s["value"] is None or isinstance(s["value"], str))
            )
            for s in options
        ):
            raise ValueError("expected scalar metadata declaration")
        if "default" in p and (reply or not accepts(schema, p["default"])):
            raise ValueError("invalid metadata default")
        by_name[name] = p
    return by_name


def validate(params, values, *, bootstrap=False):
    if not isinstance(values, dict):
        raise TypeError("expected metadata object")
    for name, p in params.items():
        if name in values:
            if not accepts(p["type"], values[name]):
                raise ValueError(f"invalid metadata type for {name}")
        elif not bootstrap and p.get("required") and "default" not in p:
            raise ValueError(f"missing required metadata {name}")


class Metadata:
    def __init__(self, caps):
        self.request = declarations(caps.get("requestMetadata", []))
        self.reply = declarations(caps.get("replyMetadata", []), reply=True)

    def headers(self, values, *, read, bootstrap=False, mode="json"):
        validate(self.request, values, bootstrap=bootstrap)
        if any(k.lower() == "outputmode" for k in values):
            raise ValueError("use Accept for output selection")
        if not isinstance(mode, str) or mode not in MEDIA:
            raise ValueError("invalid output mode")
        if read and mode == "sse":
            raise ValueError("unsupported transfer for this request")
        headers = {"Accept": MEDIA[mode]}
        for name, value in values.items():
            if name in self.request:
                headers["BDP-Meta-" + name] = encode(value)
            elif read and name != "outputMode":
                raise ValueError(f"GET cannot carry undeclared metadata {name}")
        return headers

    def read_fields(self, headers):
        names = {k.lower(): k for k in self.reply}
        result = {}
        for field, text in headers:
            if field.lower().startswith("bdp-meta-"):
                name = names.get(field[9:].lower())
                if not name or name in result or not text.isascii():
                    raise ValueError("invalid or duplicate response metadata field")
                result[name] = decode(text)
        validate(self.reply, result)
        return result

    def flags(self, occupied=()):
        flags = {}
        blocked = BUILTINS.union(occupied)
        for p in self.request.values():
            hint = p.get("metadata", {}).get("extern.cli")
            flag = hint.get("flag") if isinstance(hint, dict) else None
            if isinstance(flag, str) and re.fullmatch("[a-z][a-z0-9-]*", flag):
                option = "--" + flag
                if option in flags:
                    blocked.add(option)
                flags[option] = p
        return {k: p for k, p in flags.items() if k not in blocked}


def is_bool(schema):
    return accepts(schema, True)


class Options:
    """Collect explicit service inputs independently of operation arguments."""

    def __init__(self):
        self.values = {}
        self.raw = False
        self.mode = None

    def consume(self, token, it, flags):
        flag, eq, text = token.partition("=")
        if flag not in flags and flag not in ("--output-mode", "--request-metadata"):
            return False
        p = flags.get(flag)
        if not eq:
            text = "true" if p and is_bool(p["type"]) else next(it, None)
        if text is None:
            raise ValueError(f"missing value for {flag}")
        if flag == "--request-metadata":
            incoming = decode(text)
            if self.raw or not isinstance(incoming, dict):
                raise ValueError("expected a single --request-metadata object")
            if any(k.lower() == "outputmode" for k in incoming):
                raise ValueError("use --output-mode instead of reserved outputMode")
            self.raw = True
        elif flag == "--output-mode":
            if self.mode is not None:
                raise ValueError("duplicate --output-mode")
            self.mode = text
            return True
        else:
            schema = p["type"]
            incoming = {p["name"]: text if accepts(schema, text) else decode(text)}
        if self.values.keys() & incoming.keys():
            raise ValueError("multiple producers for the same metadata key")
        self.values.update(incoming)
        return True
