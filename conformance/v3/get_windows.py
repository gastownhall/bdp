"""Exercise the published GET Call queries offline against the combined List schema."""
import json
import re
from decimal import Decimal
from urllib.parse import urlencode

import yaml
from jsonschema import Draft202012Validator

from grade import need
from safe_call import query


def refuses(operation, *args):
    try:
        operation(*args)
    except ValueError:
        return
    raise ValueError(f"accepted invalid fixture {args}")


def check_encoding(protocol):
    section = protocol.split("###### [call-safe-get]", 1)[1].split("###### ", 1)[0]
    text = re.search(r"`\?(bdp-args=[^`]+)`", section)[1]
    fields = {"label": {"type": "string"}, "tag": {"type": "array"}}
    controls = {}
    example = json.loads(section.split("```json\n")[2].split("\n```")[0])
    need(query(fields, text, controls) == example == {"label": "A + %2B & café", "tag": []},
         "form decoding or example drift")
    need(controls == {"bdp-format": "json"}, "format leaked into arguments")
    value = '{"a":[null,true,{},[],{"n":9007199254740993,"d":0.1000000000000000001}]}'
    fields = {"a": {"type": "any", "optional": True}}

    def encoded(obj):
        return urlencode({"bdp-args": obj})

    need(query(fields, encoded(value)) == json.loads(value, parse_float=Decimal), "precision")
    need(query(fields, encoded("{}")) == {}, "omitted")
    need(query(fields, encoded('{"a":null}')) == {"a": None}, "null")
    for bad in ("", "{", "null", "[]", "1", '"text"', '{"a":NaN}', '{"a":1}{}',
                '{"a":1,"a":2}', r'{"a":[{"b":1,"\u0062":2}]}', '{"arguments":{"a":1}}'):
        refuses(query, fields, encoded(bad))
    optional = {k: {"type": "string", "optional": True} for k in ("a", "label", "tag")}
    for bad in ("bdp-args=%ff", "bdp-args=%", "bdp-args=%257B%257D",
                "bdp-args=%7B%7D&%62dp-args=%7B%7D", "bdp-args=%7B%7D&a=1",
                "a=1&bdp-args=%7B%7D", text + "&bdp-format=json", "bdp-unknown=1"):
        refuses(query, optional, bad)


def check_cache(method, page, protected, header):
    directives = {v.strip() for v in header.split(",")}
    if page or method == "POST":
        need("no-store" in directives, "stored Page or POST")
    if protected:
        need("public" not in directives and "private" in directives, "shared protected data")


def check_windows(payload, protocol, core):
    check_encoding(protocol)
    section = core.split("**Independent ID windows.**")[1].split("#### ")[0]
    examples = re.findall(r"```json\n(.*?)\n```\s+```http\n(.*?)\n```", section, re.S)
    need(len(examples) == 2, "two independent reads")
    params = yaml.safe_load(payload["core.yaml"])["operations"]["list"]["parameters"]
    validator = Draft202012Validator(json.loads(payload["set1.schema.json"]))

    def valid(name, value):
        validator.evolve(schema={"$ref": "#/$defs/core." + name}).validate(value)

    for mount in ("/", "/blog/"):
        path = mount + "actions/42/-/call"
        rows = [{"id": {"id": f"notes/{i}"}, "type": "Note", "body": {}}
                for i in (0, 4, 1, 3, 2)]
        attempts = []
        dispatched = []
        positions = {}

        def local(row):
            return row["id"]["id"]

        def resume(url, age, allowed=True):
            if not allowed:
                return 403
            if url not in positions:
                return 404
            if age >= 10:  # This fixture advertises ten seconds and retains exactly that long.
                return 410
            return {"items": positions[url]}


        def read(method, target, request=None, *, allowed=True, conditions=("compare",),
                 sort=True, maximum=2):
            route, _, raw = target.partition("?")
            attempts.append((method, route))
            if not allowed:
                return 403
            if route != path:
                return 404
            controls = {}
            if method == "POST":
                if raw:
                    return 400
                valid("Request", request)
                args = {"includeSystem": False, **request["arguments"]}
            else:
                if request is not None:
                    return 400
                try:
                    args = query(params, raw, controls)
                except ValueError:
                    return 400
            fmt = controls.get("bdp-format", "json")
            # Fixture offers whole JSON and machine Pages.
            if fmt not in ("json", "page"):
                return 406
            size = controls.get("bdp-page-size")
            if size is not None and (fmt != "page" or not re.fullmatch("[1-9][0-9]*", size)):
                return 400
            valid("list.arguments", args)
            if "compare" not in conditions or not sort or args["limit"] > maximum:
                return 400
            test, = args["where"]
            key, = args["sort"]
            need(test == {"field": ["id", "id"], "kind": "compare", "op": "gt",
                          "value": boundary}, "expected strict decoded lower bound")
            need(key == {"field": test["field"], "direction": "asc"}, "wrong order")
            need(args["limit"] == 2 and args["includeSystem"] is False, "window bounds")
            dispatched.append((path, args))
            ordered = sorted((row for row in rows if local(row) > test["value"]), key=local)
            result = ordered[:args["limit"]]
            valid("list.success", result)
            if fmt == "page":
                count = int(size or "1")
                first = {"items": result[:count]}
                if count < len(result):
                    url = f"https://example.org{mount}-/pages/p{len(positions)}?bdp-format=page"
                    first["next"] = url
                    positions[url] = result[count:]
                return first
            return result

        boundary = "notes/0"
        for index, (literal, http) in enumerate(examples):
            targets = re.findall(r"^GET (\S+) HTTP/1.1\nHost: example\.org$", http, re.M)
            need(len(targets) == 2, "both mounts")
            target, = [t for t in targets if t.startswith(path + "?")]
            need(target.endswith("&bdp-format=json"), "whole JSON required")
            args = json.loads(literal)
            got = read("GET", target)
            post = read("POST", path, {"arguments": args})
            need(got == post and dispatched[-2] == dispatched[-1], "GET/POST disagreement")
            ids = [row["id"]["id"] for row in got]
            need(ids == [["notes/1", "notes/2"], ["notes/3", "notes/4"]][index],
                 "filter and sort before truncation")
            before = len(dispatched)
            for options, status in (({"allowed": False}, 403), ({"sort": False}, 400),
                                    ({"conditions": []}, 400), ({"maximum": 1}, 400)):
                for method, url, req in (("GET", target, None), ("POST", path, {"arguments": args})):
                    count = len(attempts)
                    need(read(method, url, req, **options) == status and
                         attempts[count:] == [(method, path)], "refusal or fallback")
            sized = target + "&bdp-page-size=1"
            need(read("GET", sized) == 400, "size on whole JSON")
            need(read("GET", sized.replace("format=json", "format=unknown")) == 406, "offer first")
            need(read("POST", target, {"arguments": args}) == 400, "GET arguments on POST")
            need(read("GET", target, {}) == 400, "GET body")
            need(len(dispatched) == before, "refusal dispatched")
            page = sized.replace("format=json", "format=page")
            initial = read("GET", page)
            need(initial["items"] == got[:1] and "bdp-args" not in initial["next"], "delivery bound")
            if index == 0:
                boundary = ids[-1]
                rows.remove(got[-1])
                rows.append({"id": {"id": "notes/15"}, "type": "Note", "body": {}})
            # The continuation still carries the old boundary, even after deletion.
            url = initial["next"]
            need(resume(url, 1, allowed=False) == 403, "reauthorize")
            need(resume(url, 2) == resume(url, 9.999) == {"items": got[1:]}, "retry snapshot")
            need(resume(url, 10) == 410, "expired position")
        need(len(dispatched) == 6, "unexpected dispatch")

    check_cache("GET", False, False, "public, max-age=20, must-revalidate")
    check_cache("GET", False, True, "private, no-store")
    for method, page in (("GET", True), ("POST", False)):
        check_cache(method, page, False, "no-store")
        refuses(check_cache, method, page, False, "private, no-cache")
    refuses(check_cache, "GET", False, True, "public, max-age=20")
