"""Offline RC8 HTTP examples. Exercise generated contracts, not a live service."""
import json
import re
from decimal import Decimal
from urllib.parse import unquote_plus, urlencode

import yaml
from jsonschema import Draft202012Validator, ValidationError

from grade import loads, need

TRANSFER_INPUTS = ("sequence", "seq", "stream")


def sensitive(parameter):
    """Check the semantic constraint inside the open metadata map."""
    metadata = parameter.get("metadata", parameter.get("$metadata", {}))
    marker = metadata.get("sensitive", False)
    need(type(marker) is bool, "sensitive must be boolean")
    return marker


def reflected_sensitivity(parameter):
    """Absence and explicit false have equal effect but distinct authored metadata."""
    present = "sensitive" in parameter.get("metadata", parameter.get("$metadata", {}))
    return present, sensitive(parameter)


def arguments_object(text):
    def unique(pairs):
        need(len(dict(pairs)) == len(pairs), "duplicate argument key")
        return dict(pairs)

    def invalid(value):
        raise ValueError(value)

    value = json.loads(text, object_pairs_hook=unique, parse_float=Decimal, parse_constant=invalid)
    need(type(value) is dict, "arguments must be an object")
    return value


def query(parameters, raw, controls=None):
    """Decode form components once, then bind the resolved types used here."""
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

    need(not re.search(r"%(?![0-9a-fA-F]{2})", raw), "query encoding")
    ordinary, options = [], {}
    for pair in raw.split("&") if raw else ():
        name, sep, value = pair.partition("=")
        name, value = unquote_plus(name, errors="strict"), unquote_plus(value, errors="strict")
        need(sep, "missing value")
        if name.startswith("bdp-"):
            need(name in ("bdp-args", "bdp-format", "bdp-page-size") and name not in options,
                 "unknown or repeated control")
            options[name] = value
        else:
            ordinary.append((name, value))
    args = {}
    if "bdp-args" in options:
        need(not ordinary, "mixed forms")
        args = arguments_object(options.pop("bdp-args"))
        for name in args:
            need(name in parameters, "unknown argument")
            field = parameters[name]
            need(not sensitive(field) and field["type"] not in TRANSFER_INPUTS,
                 "input requires POST")
    if controls is not None:
        controls.update(options)
    for name, value in ordinary:
        need(name in parameters, "unexpected argument")
        param = parameters[name]
        need(not sensitive(param), "input requires POST")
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
    def compatible(field):
        marked = sensitive(field)
        if "default" in field or field.get("optional"):
            return True
        return not marked and field["type"] not in TRANSFER_INPUTS

    return op.get("safe") is True and all(compatible(v) for v in op["parameters"].values())


def check_string_formats(schema):
    """A format annotation cannot add a GET-only assertion."""
    string = {"type": "string", "format": "uri"}
    definitions = {**schema["$defs"], "trial.Link": string}
    relative, absolute = "next/item", "https://example.org/next"
    for field, accepts_relative in (
        (string, True),
        ({"$ref": "#/$defs/trial.Link"}, True),
        ({"$ref": "#/$defs/model.AbsoluteUri"}, False),
        ({**string, "pattern": "^https://"}, False),
    ):
        check = Draft202012Validator({"$defs": definitions, **field})
        for value in (relative, absolute):
            # All four declarations resolve to a string before query binding.
            raw = urlencode({"link": value})
            get = query({"link": {"type": "string"}}, raw)
            post = json.loads(json.dumps({"arguments": {"link": value}}))["arguments"]
            dispatched = []
            for args in (get, post):
                if check.is_valid(args["link"]):
                    dispatched.append(args)
                    result = 200
                else:
                    result = (400, "invalid-parameter")
                allowed = value == absolute or accepts_relative
                need(result == (200 if allowed else (400, "invalid-parameter")), "format assertion")
            need(dispatched == ([{"link": value}] * 2 if allowed else []), "string dispatch")


def call_refusal(access, available, state, methods, method):
    """Ordered fixture decision before decoding input. None continues to input checks."""
    if access != "authorized":
        return {"challenge": 401, "deny": 403, "conceal": 404}[access], ()
    if not available:
        return 501, ()
    if state == "retired":
        return 410, ()
    if state == "missing" or not methods:
        return 404, ()
    if method not in methods:
        return 405, methods
    return None


def check_calls(payload, catalog, owners, protocol):
    schema = json.loads(payload["set1.schema.json"])
    check_string_formats(schema)
    validator = Draft202012Validator(schema)

    def validate(name, value):
        validator.evolve(schema={"$ref": "#/$defs/core." + name}).validate(value)

    core = yaml.safe_load(payload["core.yaml"])["operations"]
    forget = yaml.safe_load(payload["memory.yaml"])["operations"]["forget"]
    special = ("types", "operations", "revisions", "changes", "export", "import", "invoke")
    fixed = {(owners["core"], name) for name in special}
    calls = []

    def invoke(path, op, method, supplied, allowed=True, replacement=None):
        row = catalog[path]
        if replacement:
            op = replacement
        methods = ()
        if (row["packageAuthority"], row["memberName"]) not in fixed:
            methods = ("GET", "POST") if permits_get(op) else ("POST",)
        refusal = call_refusal("authorized" if allowed else "deny", True, "live", methods, method)
        if refusal:
            return refusal[0]
        if method == "GET":
            try:
                args = query(op["parameters"], supplied)
            except ValueError:
                return 400
        else:
            validate("Request", supplied)
            args = {k: p["default"] for k, p in op["parameters"].items() if "default" in p}
            args.update(supplied["arguments"])
        name = row["memberName"]
        try:
            validate(name + ".arguments", args)
        except ValidationError:
            return 400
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

    # Compare installed metadata with compact $metadata for every input.
    for package in ("annotation", "issue", "memory"):
        compact = yaml.safe_load(payload[package + ".yaml"])["operations"]
        for member in json.loads(payload[package + ".members.json"]):
            if member["type"] == "Operation":
                op = compact[member["body"]["memberName"]]
                for parameter in member["body"]["signature"].get("parameters", []):
                    source = op["parameters"][parameter["name"]]
                    need(reflected_sensitivity(parameter) == reflected_sensitivity(source),
                         "sensitivity reflection")
    for key in ("metadata", "$metadata"):
        need(reflected_sensitivity({key: {"sensitive": False}}) == (True, False), "explicit false")
        need(reflected_sensitivity({key: {}}) == (False, False), "missing marker")
        for invalid in (0, 1, None, "true", [], {}):
            try:
                sensitive({key: {"sensitive": invalid}})
            except ValueError:
                continue
            raise ValueError("accepted a nonboolean sensitivity marker")

    show = core["show"]
    need(permits_get(show) and permits_get(core["list"]), "compatible Core reads")
    need(permits_get(core["export"]), "backup exception must override compatible inputs")
    for path, op in [("core/create", core["create"]), ("memory/forget", forget),
                     ("core/list", dict(core["list"], safe=False)),
                     ("core/list", {"cacheable": True, "idempotent": True})]:
        need(invoke(path, op, "GET", "") == 405, path)
    for member in special:
        for method in ("GET", "POST"):
            before = len(calls)
            need(invoke("core/" + member, core[member], method, "", allowed=False) == 403, member)
            need(invoke("core/" + member, core[member], method, "") == 404, member)
            need(len(calls) == before, "specialized member dispatched")
    for param in ["selector", "any"]:
        need(permits_get(dict(show, parameters={"x": {"type": param}})), param)
    for param in TRANSFER_INPUTS:
        need(not permits_get(dict(show, parameters={"x": {"type": param}})), param)
    reserved = {"bdp-format": {"type": "string"}}
    need(permits_get(dict(show, parameters=reserved)), "object can carry a reserved name")
    need(query(reserved, urlencode({"bdp-args": '{"bdp-format":"data"}'})) ==
         {"bdp-format": "data"}, "control confused with argument")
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

    def client(op, args, private=False, oversized=False, **context):
        # Choose before encoding. An attempted GET would expose the value
        # even if the service refused it.
        if (private or oversized or context or not permits_get(op)
                or any(sensitive(op["parameters"][k]) or op["parameters"][k]["type"] in
                       TRANSFER_INPUTS for k in args)):
            return "POST", "", {"arguments": args, **context}
        if any(k.startswith("bdp-") or v is None or isinstance(v, (list, dict))
               for k, v in args.items()):
            return "GET", urlencode({"bdp-args": json.dumps(args)}), None
        return "GET", urlencode({k: json.dumps(v) if type(v) is bool else v
                                 for k, v in args.items()}), None

    # Exercise a hypothetical marked scalar using the ordinary List argument
    # shape. No installed Core parameter acquires a marker from this example.
    need(not calls, "refusal dispatched")
    for key in ("metadata", "$metadata"):
        before = len(calls)
        marked = {"type": "model.integer", key: {"sensitive": True}}
        variants = [dict(core["list"], parameters={"limit": marked | extra})
                    for extra in ({}, {"optional": True}, {"default": 8})]
        required, optional, defaulted = variants
        for raw in ("", "limit="):
            need(invoke("core/list", required, "GET", raw) == 405, "GET unavailable")
        for operation in (optional, defaulted):
            for raw in ("limit=", "%6Cimit=8", "limit=8&limit=8",
                        urlencode({"bdp-args": '{"limit":8}'})):
                need(invoke("core/list", operation, "GET", raw) == 400, "marked input in query")
        need(len(calls) == before, "refusal dispatched")
        for operation, effective in [(optional, {}), (defaulted, {"limit": 8})]:
            invoke("core/list", operation, "GET", "")
            need(calls[-1][2] == effective, "omitted marked input")
        for operation in variants:
            need(operation["safe"] is True, "sensitivity changed safety")
            invoke("core/list", operation, "POST", {"arguments": {"limit": 8}})
            need(calls[-1][0] == "POST" and calls[-1][2] == {"limit": 8}, "POST binding")

        for operation in variants:
            method, search, request = client(operation, {"limit": 8})
            need(method == "POST" and not search and request["arguments"] == {"limit": 8},
                 "marked input exposed")
        need(client(defaulted, {}) == ("GET", "", None), "client supplied default")
    need(client(core["list"], {"limit": 8}, private=True)[0] == "POST", "other sensitive data")
    ordinary = dict(show, parameters={"token": {"type": "string", "metadata": {"sensitive": False}}})
    need(client(ordinary, {"token": "a+b c"}) == ("GET", "token=a%2Bb+c", None),
         "inferred sensitivity from name")
    for name, op, raw, args in [
        ("show", show, pin, {"target": {"id": "issues/42", "rev": "r7"}}),
        ("show", show, "target=issues/42@end", {"target": {"id": "issues/42", "rev": "end"}}),
    ]:
        get = invoke("core/" + name, op, "GET", raw)
        post = invoke("core/" + name, op, "POST", {"arguments": args})
        need(get == post["outcome"] and calls[-2][2] == args, "binding disagreement")

    listing = core["list"]
    structured = {"where": [], "sort": [], "select": {"include": []}}
    method, search, body = client(listing, structured)
    need(method == "GET" and search.startswith("bdp-args=") and body is None, "object client")
    for options in ({"oversized": True}, {"private": True}, {"provenance": {}},
                    {"calledBy": "p1"}, {"idempotencyKey": "key"}):
        need(client(listing, structured, **options)[:2] == ("POST", ""), "URL exposure")
    for kind in TRANSFER_INPUTS:
        op = dict(listing, parameters={"x": {"type": kind, "optional": True}})
        need(client(op, {"x": []})[:2] == ("POST", ""), "transfer input exposed")
        need(invoke("core/list", op, "GET", urlencode({"bdp-args": '{"x":[]}'})) == 400,
             "transfer input dispatched")
    for path, operation, args in [
        ("core/list", listing, structured),
        ("core/show", show, {"target": {"id": "issues/42"}, "select": {}}),
    ]:
        raw = urlencode({"bdp-args": json.dumps(args)})
        get = invoke(path, operation, "GET", raw)
        post = invoke(path, operation, "POST", {"arguments": args})
        need(get == post["outcome"] and calls[-2][2] == calls[-1][2], "structured parity")
    before = len(calls)
    need(invoke("core/list", listing, "GET", "bdp-args=%", allowed=False) == 403, "disclosure")
    need(invoke("core/list", listing, "GET", search, replacement=forget) == 405, "rebound")
    hidden = dict(listing, parameters={**listing["parameters"],
                  "where": {**listing["parameters"]["where"], "metadata": {"sensitive": True}}})
    need(invoke("core/list", listing, "GET", search, replacement=hidden) == 400, "stale sensitivity")
    need(invoke("core/list", listing, "GET", search, replacement=show) == 400, "stale signature")
    for invalid in ({"limit": "2"}, {"includeSystem": None}, {"sort": [{}]}, {"arguments": {}}):
        need(invoke("core/list", listing, "GET", urlencode({"bdp-args": json.dumps(invalid)}))
             == invoke("core/list", listing, "POST", {"arguments": invalid}) == 400, "validation")
    need(len(calls) == before, "invalid structured dispatch")
    for value in (None, False, True):
        args = {"limit": 8}
        raw = "limit=8"
        if value is not None:
            args["includeSystem"] = value
            raw += "&includeSystem=" + json.dumps(value)
        need(client(listing, args) == ("GET", raw, None), "List client binding")
        get = invoke("core/list", listing, "GET", raw)
        post = invoke("core/list", listing, "POST", {"arguments": args})
        effective = {"limit": 8, "includeSystem": value is True}
        need(get == post["outcome"] and all(call[2] == effective for call in calls[-2:]),
             "List binding disagreement")
    before = len(calls)
    for raw in ("includeSystem", "includeSystem=", "includeSystem=True", "includeSystem=1",
                "includeSystem=true&include%53ystem=true", "include-system=true", "type=Post"):
        need(invoke("core/list", listing, "GET", raw) == 400, raw)
    for raw in (r'{"arguments":{"includeSystem":false,"include\u0053ystem":true}}',
                '{"arguments":{"includeSystem":true,"includeSystem":true}}'):
        try:
            request = loads(raw)
        except ValueError as exc:
            need(str(exc) == "duplicate JSON key", "expected malformed-request")
        else:
            invoke("core/list", listing, "POST", request)
    need(len(calls) == before, "invalid List dispatched")

    fields = {"count": {"type": "model.integer", "default": 8},
              "tag": {"type": "array", "items": {"type": "string"}, "optional": True},
              "trace": {"type": "bool", "default": False},
              "target": {"type": "ref", "optional": True},
              "format": {"type": "string", "optional": True}}
    need(query(fields, "") == query(fields, "trace=false&count=8") == {"count": 8, "trace": False},
         "implicit/explicit defaults")
    section = protocol.split("###### [call-safe-get]", 1)[1].split("###### ", 1)[0]
    raw = re.search(r"`\?([^`]+)`", section)[1]
    expected = json.loads(section.split("```json\n", 1)[1].split("\n```", 1)[0])
    example_fields = {"target": fields["target"], "label": {"type": "string"}, "tag": fields["tag"]}
    need(query(example_fields, raw) == expected == {
        "target": {"id": "x/%2D", "rev": "r 1+@a%2B"},
        "label": "x@r 1+", "tag": ["a b", "a+b", "a b"],
    }, "GET form example")
    need(query({"a b": {"type": "string"}}, "a+b=%252B") == {"a b": "%2B"}, "form name")
    args = query(fields, "tag=a%20b&format=false&tag=&tag=a%20b&target=x%2F%252D%40r%40a%2B")
    need(args["tag"] == ["a b", "", "a b"] and args["format"] == "false"
         and args["target"] == {"id": "x/%2D", "rev": "r@a+"}, "typed query")
    for raw in ("count=01", "count=1&%63ount=2", "tag=%", "trace=False", "tag=%ff"):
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
