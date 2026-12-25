"""Protocol 3.1, 4.8 and 6.3. Exact JSON numbers on both read and restore."""
import json
import re
from decimal import Decimal
from urllib.parse import unquote

from equality import value


def decode(raw):
    if re.search(r"%(?![\da-fA-F]{2})", raw):
        raise ValueError(raw)
    return unquote(raw, errors="strict")


def scalar(text):
    token = text.strip(" \t\r\n")
    if token in ("true", "false", "null") or re.match(r'["{\[0-9-]', token):
        result = json.loads(token, parse_float=Decimal, parse_int=Decimal)
        if isinstance(result, (list, dict)):
            raise ValueError("not a scalar")
        return result
    return text


def controls(query, keys):
    pairs = {}
    for pair in query.split("&"):
        name, separator, raw = pair.partition("=")
        key = decode(name)
        if not separator or key in pairs or key not in keys:
            raise ValueError(pair)
        pairs[key] = decode(raw)
    return pairs


def check():
    # Installed names in this fixture are unambiguous. Child refines Post.
    catalog = {"Post": ("A", "Post"), "Child": ("A", "Child")}
    fields = ["a+b", "a b", True, "true", Decimal(1), "1", None, "01", "[x]", "%2B", Decimal(2**53)]
    rows = [(catalog["Child"], {"s": True}), (catalog["Post"], {})]
    rows.extend((catalog["Post"], {"s": item}) for item in fields)

    for mount in ("/", "/v-bdp/"):
        def first(url):
            path, query = url.split("?", 1)
            if path != mount + "-/list":
                raise ValueError(path)
            args = controls(query, {"type", "body.s", "includeSystem"})
            if args.get("includeSystem", "false") not in ("true", "false"):
                raise ValueError(query)
            target = catalog[args["type"]]
            test = value(scalar(args["body.s"]))
            return [i for i, (identity, body) in enumerate(rows)
                    if identity == target and "s" in body and value(body["s"]) == test][:1]

        url = mount + "-/list?type=Post&body.s="
        for raw, index in [
            ("a+b", 2), ("a%2Bb", 2), ("a%20b", 3), ("true", 4), ("%22true%22", 5),
            ("1", 6), ("1.0", 6), ("1e0", 6), ("%221%22", 7), ("null", 8),
            ('"01"', 9), ('"[x]"', 10), ("%252B", 11), ("9007199254740992", 12),
        ]:
            assert first(url + raw) == [index]
            assert first(url + raw + "&includeSystem=%74rue") == [index]
        assert first(url + "9007199254740993") == []
        for raw in ["01", "[x]", "[1]", "{}", '"x', "%ff", "%xx", "1&debug=1", "1&body.%73=2",
                    "1&includeSystem=True", "1&includeSystem=true&include%53ystem=true"]:
            try:
                first(url + raw)
            except ValueError:
                continue
            raise AssertionError(raw)
        for raw in ("r+1", "r%2B1"):
            assert controls("revision=" + raw, {"revision"}) == {"revision": "r+1"}

    def stored(text):
        return value(json.loads(text, parse_int=Decimal, parse_float=Decimal))

    before = stored('{"x":[1,{"n":null}],"y":0}')
    for literal, unchanged in [("1.0", True), ("1.0000000000000001", False),
                               ('"1"', False), ("true", False)]:
        after = stored('{"y":0,"x":[' + literal + ',{"n":null}]}')
        assert (before == after) == unchanged
    assert before != stored('{"x":[1,{}],"y":0}')


if __name__ == "__main__":
    check()
