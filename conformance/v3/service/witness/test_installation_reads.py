"""Check decoded GET observations of a stable, system-only installation.

Supply an independently verified projected catalog keyed by local ID, plus
the cold and reopened observations. Each maps a relative target to
[status, response header pairs, decoded JSON]. Prefix paged targets with
'page '. The observer verifies request headers, restart and durable state.
No network or producer is invoked by these regression tests.
"""
import json
import re
import unittest
from urllib.parse import quote


def equal(left, right, label):
    if json.dumps(left, sort_keys=True) != json.dumps(right, sort_keys=True):
        raise ValueError(label)


SYSTEM = "-/list?includeSystem=true"
FILTER = SYSTEM + "&type=PackageDefinition"
FIRST = FILTER + "&bdp-page-size=1"


def verify(catalog, wire, mount, cold, reopened):
    """Fixed placement with one unambiguous visible Model and complete inventory."""
    if not catalog or any(not k.startswith("sys/") for k in catalog):
        raise ValueError("fixture scope")
    model = catalog["sys/packages/model"]["body"]["packageAuthority"]
    baseline = None
    for address, responses in (cold, reopened):
        def read(path, page=False):
            status, headers, body = responses[("page " if page else "") + path]
            equal(status, 200, path)
            for key, value in (("bdp-version", wire), ("content-type", "application/json"
                                                      + (";bdp=page" if page else ""))):
                equal([v for k, v in headers if k.lower() == key], [value], path)
            return body

        rows = read(SYSTEM)
        ids = [row["id"]["id"] for row in rows]
        equal(sorted(ids), sorted(catalog), "inclusive inventory")
        if baseline is None:
            baseline = rows
        else:
            equal(rows, baseline, "reopened inventory")
        for key, row in zip(ids, rows):
            expected = catalog[key]
            equal({k: row[k] for k in expected}, expected, key)
            equal(read(key), row, "current " + key)
            rev = expected["id"]["rev"]
            if not rev:
                raise ValueError("missing pin")
            equal(read(key + "?revision=" + quote(rev, safe="")), row, "pinned " + key)

        def of_type(name):
            return [row for row in rows if row["type"] == name and row["authority"] == model]

        for endpoint, name in (("-/operations", "Operation"), ("-/types", "BeadType")):
            def ordered(items):
                return sorted(items, key=lambda item: item["id"]["id"])
            equal(ordered(read(endpoint)), ordered(of_type(name)), endpoint)

        definitions = of_type("PackageDefinition")
        if len(definitions) < 2:
            raise ValueError("need a multi-page definition population")
        for spelling, expected in (("Package", of_type("Package")),
                                   ("PackageDefinition", definitions),
                                   ("model/PackageDefinition", definitions),
                                   ("sys/packages/model/PackageDefinition", definitions),
                                   ("UnrelatedType", [])):
            equal(read(SYSTEM + "&type=" + spelling), expected, spelling)
            for prefix in ("", "includeSystem=false&"):
                equal(read("-/list?" + prefix + "type=" + spelling), [], "ordinary")
        for target in ("-/list", "-/list?includeSystem=false"):
            equal(read(target), [], target)

        base = "http://" + address + mount
        path = FIRST
        seen = set()
        for i, row in enumerate(definitions):
            if path in seen:
                raise ValueError("repeated page")
            seen.add(path)
            page = read(path, True)
            equal(page["items"], [row], "page order")
            if i + 1 == len(definitions):
                if "next" in page:
                    raise ValueError("unexpected continuation")
            else:
                url = page.get("next", "")
                if not url.startswith(base) or not re.fullmatch(r"-/pages/[A-Za-z0-9_-]+", url[len(base):]):
                    raise ValueError("fixture continuation")
                path = url[len(base):]


WIRE = "0.2.3-rc.8.1.3"


def example(mount):
    catalog = {}

    def add(key, kind, body, authority="trusted"):
        catalog[key] = dict(id=dict(id=key, rev="r/1"), authority=authority, type=kind, body=body)

    add("sys/packages/model", "Package", {"packageAuthority": "trusted"})
    add("sys/a", "PackageDefinition", {"document": "a"})
    add("sys/b", "PackageDefinition", {"document": "b"})
    add("sys/t", "BeadType", {})
    add("sys/o", "Operation", {"safe": True})
    model, a, b, typ, op = catalog.values()
    responses = {}

    def emit(path, body, page=False):
        media = "application/json" + (";bdp=page" if page else "")
        responses[("page " if page else "") + path] = [
            200, [("Content-Type", media), ("BDP-Version", WIRE)], body]

    for key, row in catalog.items():
        emit(key, row)
        emit(key + "?revision=r%2F1", row)
    emit("-/operations", [op])
    emit("-/types", [typ])
    emit(SYSTEM, [model, b, a, typ, op])
    emit("-/list", [])
    emit("-/list?includeSystem=false", [])
    for spelling in ("Package", "PackageDefinition", "model/PackageDefinition",
                     "sys/packages/model/PackageDefinition", "UnrelatedType"):
        result = {"UnrelatedType": [], "Package": [model]}.get(spelling, [b, a])
        emit(SYSTEM + "&type=" + spelling, result)
        emit("-/list?type=" + spelling, [])
        emit("-/list?includeSystem=false&type=" + spelling, [])
    emit(FIRST, {"items": [b], "next": "http://fixture" + mount + "-/pages/last"}, True)
    emit("-/pages/last", {"items": [a]}, True)
    # Avoid sharing even nested values between the oracle and any two replies.
    return catalog, ("fixture", json.loads(json.dumps(responses)))


class InstallationReads(unittest.TestCase):
    def test_reopen(self):
        for mount in ("/", "/v-bdp/"):
            catalog, first = example(mount)
            verify(catalog, WIRE, mount, first, example(mount)[1])

    def test_altered_reads(self):
        for change in (
            lambda r: r[FILTER][2].clear(),
            lambda r: r[FILTER][2].reverse(),
            lambda r: r[FILTER][2][0].update(authority="other"),
            lambda r: r["-/list?type=PackageDefinition"][2].append(r["sys/a"][2]),
            lambda r: r["sys/a?revision=r%2F1"][2]["id"].update(rev="other"),
            lambda r: r["-/operations"][2][0]["body"].update(safe=1),
            lambda r: r["-/types"][2].clear(),
            lambda r: r[SYSTEM][2].append(r["sys/a"][2]),
            lambda r: r["page " + FIRST][2].update(next="http://fixture/-/pages/last"),
            lambda r: r["page -/pages/last"][2].update(items=[r["sys/b"][2]]),
            lambda r: r["sys/b"][1].append(["BDP-Version", WIRE]),
        ):
            mount = "/v-bdp/"
            catalog, first = example(mount)
            _, second = example(mount)
            change(second[1])
            with self.subTest(line=change.__code__.co_firstlineno), self.assertRaises(ValueError):
                verify(catalog, WIRE, mount, first, second)


if __name__ == "__main__":
    unittest.main()
