"""Offline RC8 HTTP examples. Exercise generated contracts, not a live service."""
import json
import re
from urllib.parse import unquote

import yaml
from jsonschema import Draft202012Validator

from grade import need


def query(parameters, raw):
    """Resolved types used in these examples. No form decoding or JSON sniffing."""
    def scalar(kind, text):
        if kind == "string":
            return text
        if kind == "ref":
            key, sep, rev = text.partition("@")
            need(all(p not in ("", ".", "..", "-") for p in key.split("/")), "bad ID")
            return {"id": key, **({"rev": rev} if sep else {})}
        if kind == "model.integer" and re.fullmatch(r"-?(0|[1-9][0-9]*)", text):
            return int(text)
        if kind == "bool" and text in ("true", "false"):
            return text == "true"
        raise ValueError("not a supported scalar")

    need(not re.search(r"\+|%(?![0-9a-fA-F]{2})", raw), "query encoding")
    args = {}
    for pair in raw.split("&") if raw else ():
        name, sep, value = pair.partition("=")
        name, value = unquote(name, errors="strict"), unquote(value, errors="strict")
        need(sep and name in parameters and not name.startswith("bdp-"), "unexpected argument")
        param = parameters[name]
        if param["type"] == "array":
            args.setdefault(name, []).append(scalar(param["items"]["type"], value))
        else:
            need(name not in args, "duplicate scalar")
            args[name] = scalar(param["type"], value)
    for name, param in parameters.items():
        if "default" in param:
            args.setdefault(name, param["default"])
        need(name in args or param.get("optional"), "required argument")
    return args


def permits_get(op):
    def compatible(name, field):
        if "default" in field or field.get("optional"):
            return True
        item = field["items"] if field["type"] == "array" else field
        return not name.startswith("bdp-") and item["type"] in ("string", "model.integer", "bool", "ref")

    return op.get("safe") is True and all(compatible(k, v) for k, v in op["parameters"].items())


def check_calls(payload, catalog, owners, protocol):
    validator = Draft202012Validator(json.loads(payload["set1.schema.json"]))

    def validate(name, value):
        validator.evolve(schema={"$ref": "#/$defs/core." + name}).validate(value)

    core = yaml.safe_load(payload["core.yaml"])["operations"]
    forget = yaml.safe_load(payload["memory.yaml"])["operations"]["forget"]
    backups = {(owners["core"], "export"), (owners["core"], "import")}
    calls = []

    def invoke(path, op, method, supplied, allowed=True, replacement=None):
        row = catalog[path]
        if not allowed:
            return 403
        if (row["packageAuthority"], row["memberName"]) in backups:
            return 405
        if replacement:
            op = replacement
        if method == "GET":
            if not permits_get(op):
                return 405
            try:
                args = query(op["parameters"], supplied)
            except ValueError:
                return 400
        elif method == "POST":
            validate("Request", supplied)
            args = supplied["arguments"]
        else:
            return 405
        name = row["memberName"]
        validate(name + ".arguments", args)
        if name == "show":
            ref = args["target"]
            if ref["id"] != "issues/42" or ref.get("rev") not in (None, "r7", "end"):
                return 404
            result = {"id": ref, "type": "Post", "body": {"title": "Visible"}}
            if ref.get("rev") == "end":
                result = {"id": ref, "type": "Post", "retired": True, "body": None}
        else:
            result = []
        validate(name + ".success", result)
        calls.append((method, path, args))
        outcome = {"kind": "success", "value": result}
        validate("Outcome__any__any", outcome)
        if method == "GET":
            return outcome
        reply = {"callId": "c1", "cause": "c1", "outcome": outcome}
        validate("Reply", reply)
        return reply

    show = core["show"]
    need(permits_get(show) and permits_get(core["list"]), "compatible Core reads")
    need(permits_get(core["export"]), "backup exception must override compatible inputs")
    for path, op in [("core/create", core["create"]), ("memory/forget", forget),
                     ("core/list", dict(core["list"], safe=False)),
                     ("core/list", {"cacheable": True, "idempotent": True})]:
        need(invoke(path, op, "GET", "") == 405, path)
    for member in ("export", "import"):
        for method in ("GET", "POST"):
            need(invoke("core/" + member, core[member], method, "") == 405, member)
    for param in ["stream", "sequence", "selector", "any"]:
        need(not permits_get(dict(show, parameters={"x": {"type": param}})), param)
    reserved = {"bdp-format": {"type": "string"}}
    need(not permits_get(dict(show, parameters=reserved)), "reserved required")
    reserved["bdp-format"]["optional"] = True
    need(permits_get(dict(show, parameters=reserved)), "reserved optional")
    for method in ("HEAD", "PUT", "DELETE"):
        need(invoke("core/show", show, method, "") == 405, method)
    for value, status in [("missing", 404), ("issues/42@lost", 404), ("//east/x", 400),
                          ("issues/42&select=%7B%7D", 400), ("issues/42&scope=east", 400)]:
        need(invoke("core/show", show, "GET", "target=" + value) == status, value)
    pin = "target=issues%2F42%40r7"
    need(invoke("core/show", show, "GET", pin, allowed=False) == 403, "access")
    need(invoke("core/show", show, "GET", pin, replacement=forget) == 405, "rebound writer")
    need(not calls, "refusal dispatched")
    for name, op, raw, args in [
        ("show", show, pin, {"target": {"id": "issues/42", "rev": "r7"}}),
        ("show", show, "target=issues/42@end", {"target": {"id": "issues/42", "rev": "end"}}),
        ("list", core["list"], "limit=8", {"limit": 8}),
    ]:
        get = invoke("core/" + name, op, "GET", raw)
        post = invoke("core/" + name, op, "POST", {"arguments": args})
        need(get == post["outcome"] and calls[-2][2] == args, "binding disagreement")

    fields = {"count": {"type": "model.integer", "default": 8},
              "tag": {"type": "array", "items": {"type": "string"}, "optional": True},
              "trace": {"type": "bool", "default": False},
              "target": {"type": "ref", "optional": True},
              "format": {"type": "string", "optional": True}}
    need(query(fields, "") == query(fields, "trace=false&count=8") == {"count": 8, "trace": False},
         "implicit/explicit defaults")
    args = query(fields, "tag=a%20b&format=false&tag=&tag=a%20b&target=x%2F%252D%40r%40a%2B")
    need(args["tag"] == ["a b", "", "a b"] and args["format"] == "false"
         and args["target"] == {"id": "x/%2D", "rev": "r@a+"}, "typed query")
    for raw in ("count=01", "count=1&%63ount=2", "tag=a+b", "tag=%", "trace=False", "tag=%ff"):
        try:
            query(fields, raw)
        except ValueError:
            continue
        raise ValueError(raw)
    example = protocol.split("### 5.4 ", 1)[1].split("```http\n", 1)[1].split("\n```", 1)[0]
    head, body = example.split("\n\n")
    validate("Outcome__any__any", json.loads(body))
    for key in ("BDP-Call-Id", "BDP-Cause"):
        value, = re.findall("^" + key + ": (.*)$", head, re.M)
        need(json.loads(value) == "c7", key)
