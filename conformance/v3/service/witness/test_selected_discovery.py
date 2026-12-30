"""Cross-check Protocol §§4.1 and 7 against both committed bundles. Offline only."""
from email.parser import Parser
import json
from pathlib import Path
import re
import sys
import unittest

from jsonschema import ValidationError

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .declared_bodies import observations
from .selected_discovery import VERSION, bootstrap, selected, selector_refusal

ROOT = Path(__file__).resolve().parents[4]
PROTOCOL = (ROOT / "specs/src/protocol.lumen.md").read_text(encoding="utf-8")


def example(section, language):
    blocks = re.findall(r"^```" + language + r"\n(.*?)\n```$", section, re.M | re.S)
    block, = blocks
    return block


class SelectedDiscovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        discovery = PROTOCOL.split("###### [service-descriptor-root]", 1)[1].split("### 4.2 ", 1)[0]
        features = PROTOCOL.split("###### [capabilities-presence-means-support]", 1)[1].split("### 7.4 ", 1)[0]
        cls.descriptor = json.loads(example(discovery, "json"))
        cls.capabilities = json.loads(example(features, "json"))
        cls.status, headers = example(discovery, "http").split("\n", 1)
        cls.response = [(k, v) for k, v in Parser().parsestr(headers).items()
                        if k.lower() in ("vary", "bdp-version")]
        cls.request = [("bdp-version", VERSION)]
        cls.markdown = example(discovery, "markdown")
        cls.schemas = {name: json.loads((ROOT / "specs/generated" / name / "set1.schema.json").read_bytes())
                       for name in ("set1", "combined")}

    def test_root_projection(self):
        # The published example uses JSON-compatible front matter.
        self.assertEqual(self.status, "HTTP/1.1 200 OK")
        prefix, front, prose = self.markdown.split("---\n", 2)
        self.assertEqual(prefix, "")
        value = json.loads(front)
        self.assertEqual(value.pop("$bdp"), {"bodyProperty": "about"})
        self.assertEqual({**value, "about": prose}, self.descriptor)

    def test_confirmation(self):
        for profile, schema in self.schemas.items():
            for mount in ("/", "/v-bdp/"):
                with self.subTest(profile=profile, mount=mount):
                    def check(request=self.request, response=self.response, body=self.descriptor):
                        selected(schema, mount, mount, request, response, body)

                    check()
                    for old in ("0.2.3", "0.2.3-rc.8.1", "0.2.3-rc.8.1.1", "rc7-model-experiment"):
                        with self.assertRaisesRegex(ValueError, "root confirmation"):
                            check(body={"version": old})
                        with self.assertRaisesRegex(ValueError, "selected version"):
                            check(response=[("BDP-Version", old), ("Vary", "Accept, BDP-Version")])
                    for bad in ([], self.request * 2, [("BDP-Version", "")]):
                        with self.assertRaisesRegex(ValueError, "selected version"):
                            check(request=bad)
                        with self.assertRaisesRegex(ValueError, "selected version"):
                            check(response=bad)
                    check(response=self.request + [("Vary", "Accept"), ("vary", "bdp-version")])
                    for missing in ("Accept", "BDP-Version"):
                        with self.assertRaisesRegex(ValueError, "selection dimensions"):
                            check(response=self.request + [("Vary", missing)])
                    entry = {"version": VERSION, "spec": "https://example.org/spec"}
                    check(body={"version": VERSION, "supportedVersions": [entry]})
                    for bad in (dict(entry, version="bad version"),
                                dict(entry, version="1.2.3", spec="urn:example:spec")):
                        with self.assertRaises(ValueError):
                            check(body={"version": VERSION, "supportedVersions": [entry, bad]})
                    for entries in ([entry, entry], [{**entry, "version": "0.2.3"}]):
                        with self.assertRaisesRegex(ValueError, "advertised versions"):
                            check(body={"version": VERSION, "supportedVersions": entries})
                    with self.assertRaises(ValidationError):
                        check(body={"version": VERSION, "links": {"serviceMeta": "sys/capabilities"}})

    def test_default_then_explicit_root(self):
        previous = "0.2.3-rc.8.1"
        entries = [{"version": v, "spec": "https://example.org/spec/" + v}
                   for v in (previous, VERSION)]
        floor = {"version": previous, "supportedVersions": entries, "priorOnly": True}
        confirmed = {"version": VERSION, "supportedVersions": entries}
        for profile, schema in self.schemas.items():
            for mount in ("/", "/v-bdp/"):
                with self.subTest(profile=profile, mount=mount):
                    initial = dict(method="GET", path=mount, request=[("Accept", "application/json")],
                                   status=200, response=[("BDP-Version", previous),
                                                         ("Vary", "Accept, BDP-Version")], body=floor)
                    final = dict(initial, request=initial["request"] + self.request,
                                 response=self.response, body=confirmed)
                    bootstrap(schema, mount, [initial, final])

                    def with_extra(row, extra):
                        body = dict(row["body"], supportedVersions=entries + [extra])
                        return dict(row, body=body)

                    third = {"version": "0.2.3-rc.9", "spec": "http://example.org/next"}
                    reordered = dict(confirmed, supportedVersions=[third, *reversed(entries)])
                    bootstrap(schema, mount, [with_extra(initial, dict(third, priorOnly=True)),
                                              dict(final, body=reordered)])
                    for extra in (third, dict(third, version="bad version"),
                                  dict(third, spec="ftp://example.org/spec"), dict(third, spec="https:/spec")):
                        for i in (0, 1):
                            pair = [initial, final]
                            pair[i] = with_extra(pair[i], extra)
                            with self.assertRaises(ValueError):
                                bootstrap(schema, mount, pair)
                        if extra != third:
                            with self.assertRaises(ValueError):
                                bootstrap(schema, mount, [with_extra(row, extra) for row in (initial, final)])
                    # The same two reads are legal but redundant for a current-only service.
                    current = dict(final, body={"version": VERSION})
                    bootstrap(schema, mount, [dict(current, request=[]), current])
                    for trace in ([initial], [final, initial], [initial, final, final]):
                        with self.assertRaises(ValueError):
                            bootstrap(schema, mount, trace)
                    for i, version, other in ((0, previous, final), (1, VERSION, initial)):
                        for change in (dict(method="POST"), dict(path=mount + "-/capabilities"),
                                       dict(path=mount + "task/-/call"), dict(status=503),
                                       dict(response=[]), dict(response=[("BDP-Version", version)]),
                                       dict(response=other["response"]),
                                       dict(request=other["request"]),
                                       dict(body={"version": version}),
                                       dict(body={**confirmed, "version": other["body"]["version"]})):
                            trace = [initial, final]
                            trace[i] = {**trace[i], **change}
                            with self.assertRaises(ValueError, msg=(i, change)):
                                bootstrap(schema, mount, trace)
                    with self.assertRaises(ValueError):
                        bootstrap(schema, mount, [dict(initial, request=[("BDP-Version", "")]), final])
                    with self.assertRaises(ValueError):
                        bootstrap(schema, mount, [dict(initial, body={}), final])
                    for inventory in (entries[:1], entries[1:], entries * 2,
                                      [entries[0], {"version": VERSION}]):
                        with self.assertRaises((ValueError, ValidationError)):
                            bootstrap(schema, mount, [dict(initial, body={**floor, "supportedVersions": inventory}),
                                                      final])
                    with self.assertRaises(ValidationError):
                        bootstrap(schema, mount, [initial, dict(final, body={**confirmed, "priorOnly": True})])

    def test_nonempty_malformed_selector(self):
        problem = dict(type="about:blank", title="Version selection", status=400,
                       code="invalid-parameter", retry="never")
        for profile, schema in self.schemas.items():
            for value in ("bad version", "0.2", "0.2.3-rc.08", VERSION + ", " + VERSION):
                with self.subTest(profile=profile, value=value):
                    headers = [("BDP-Version", value)]
                    selector_refusal(schema, headers, 400, problem)
                    for change in ({"retry": "after-state-change"}, {"code": "malformed-request"},
                                   {"status": 406, "code": "unsupported-version"}):
                        with self.assertRaisesRegex(ValueError, "selector refusal"):
                            selector_refusal(schema, headers, change.get("status", 400), {**problem, **change})
            for value in ("0.2.3-rc.8.1", "0.2.3-rc.8.1.1", VERSION, "0.2.3-rc.9+build.01"):
                with self.assertRaises(ValueError):
                    selector_refusal(schema, [("BDP-Version", value)], 400, problem)

    def test_selector_refusals(self):
        unavailable = "0.2.3-rc.999"
        for profile, schema in self.schemas.items():
            for value, status, code in (("", 400, "invalid-parameter"),
                                        (VERSION, 400, "invalid-parameter"),
                                        (unavailable, 406, "unsupported-version")):
                with self.subTest(profile=profile, selector=value):
                    headers = [("BDP-Version", value)]
                    if value == VERSION:
                        headers += self.request
                    problem = dict(type="about:blank", title="Version selection", status=status,
                                   code=code, retry="never")

                    def check(body, http=status):
                        selector_refusal(schema, headers, http, body, unavailable={unavailable})

                    check(problem)
                    for change in ({"code": "malformed-request"}, {"retry": "after-delay"},
                                   {"status": 200}):
                        with self.assertRaisesRegex(ValueError, "selector refusal"):
                            check({**problem, **change})
                    with self.assertRaisesRegex(ValueError, "selector refusal"):
                        check(problem, 200)
                    with self.assertRaises(ValidationError):
                        check({"version": VERSION})

    def test_list_ceilings(self):
        from jsonschema import Draft202012Validator
        for profile, schema in self.schemas.items():
            for name in ("core.ListLimits", "core.IntrinsicListLimits"):
                with self.subTest(profile=profile, name=name):
                    check = Draft202012Validator({"$defs": schema["$defs"], "$ref": "#/$defs/" + name})
                    check.validate({})
                    check.validate({"maxResultSize": 1})
                    for value in (0, -1, True, 1.5, "1", None):
                        self.assertFalse(check.is_valid({"maxResultSize": value}))
                    self.assertFalse(check.is_valid({"maxLimit": 1}))
                    self.assertEqual(check.is_valid({"sort": True}), name == "core.ListLimits")

    def test_capabilities(self):
        for profile, schema in self.schemas.items():
            for mount in ("/", "/v-bdp/"):
                with self.subTest(profile=profile, mount=mount):
                    caps = self.capabilities
                    path = mount + "-/capabilities"

                    def check(body, route=path):
                        selected(schema, mount, route, self.request, self.response, body)

                    check(caps)
                    with self.assertRaisesRegex(ValueError, "selected version"):
                        selected(schema, mount, path, [], self.response, caps)
                    with self.assertRaisesRegex(ValueError, "selected version"):
                        selected(schema, mount, path, self.request, [], caps)
                    minimal = {key: {} for key in ("show", "list", "types", "operations")}
                    check({"scope": caps["scope"], "intrinsics": minimal})
                    for key in minimal:
                        with self.assertRaises(ValidationError):
                            check({**caps, "intrinsics": {k: {} for k in minimal if k != key}})
                    if mount != "/":
                        with self.assertRaisesRegex(ValueError, "discovery route"):
                            check(caps, "/-/capabilities")
                    for wrong in (mount + "sys/capabilities", mount + "-/capabilities/"):
                        with self.assertRaisesRegex(ValueError, "discovery route"):
                            check(caps, wrong)
                    with self.assertRaises(ValidationError):
                        check({"id": {"id": "sys/capabilities"}, "body": caps})
                    for change in ({"provenance": False}, {"idModel": "reusable"},
                                   {"revisionModel": "unversioned"}):
                        with self.assertRaises(ValueError):
                            check({**caps, "scope": {**caps["scope"], **change}})


class DeclaredBodies(unittest.TestCase):
    def setUp(self):
        self.bundle = json.loads((ROOT / "specs/generated/set1/set1.schema.json").read_bytes())
        self.root = ("urn:example:model", "Bead")
        self.child = ("urn:example:inventory", "Stock")
        self.text = {"kind": "scalar", "of": "string"}
        self.count = {"kind": "scalar", "of": "integer"}
        base = {"authority": self.root[0], "memberName": self.root[1]}
        label = {"name": "label", "required": True, "type": self.text}
        pair = {"kind": "tuple", "elements": [self.text, self.count]}
        slot = {"name": "slot", "required": True, "type": pair}
        self.record = {"kind": "record", "properties": [label, slot]}
        self.catalog = {
            self.root: {"packageAuthority": self.root[0], "memberName": self.root[1],
                        "supertypes": [], "abstract": True,
                        "bodySchema": {"kind": "record", "properties": [label]}},
            self.child: {"packageAuthority": self.child[0], "memberName": self.child[1],
                         "refines": {"kind": "type-ref", "id": base},
                         "supertypes": [base], "bodySchema": self.record}}
        self.body = {"label": "red", "slot": ["A", 3]}

    def check_body(self, body, trusted=None):
        sample = ("row", self.child, body)
        result, other = observations(self.bundle, self.root, self.catalog, trusted or {}, [sample])
        self.assertEqual(other, {"type": self.root, "status": "untested"})
        self.assertEqual((result["resource"], result["type"]), ("row", self.child))
        return result

    def test_whole_body(self):
        result = self.check_body(self.body)
        self.assertEqual(result["declared"]["status"], "consistent")
        self.assertEqual(result["package"]["status"], "blocked")
        for body, path in (({"label": "red"}, "/slot"), ({"slot": ["A", 3]}, "/label"),
                           (dict(self.body, label=1), "/label"),
                           (dict(self.body, extra=True), "/extra"),
                           (dict(self.body, slot=["A"]), "/slot"),
                           (dict(self.body, slot=["A", True]), "/slot/1"),
                           (dict(self.body, slot=["A", 3, 4]), "/slot")):
            with self.subTest(body=body):
                self.assertEqual(self.check_body(body)["declared"]["path"], path)

    def test_independent_package_and_remainders(self):
        trusted = json.loads(json.dumps(self.catalog[self.child]))
        package = {self.root: self.catalog[self.root], self.child: trusted}
        self.record["additionalProperties"] = self.count
        result = self.check_body(dict(self.body, other=1), package)
        self.assertEqual(result["declared"]["status"], "consistent")
        self.assertEqual(result["package"]["path"], "/other")
        result = self.check_body({**self.body, "a/b~": False})
        self.assertEqual(result["declared"]["path"], "/a~1b~0")
        self.record["additionalProperties"] = {"kind": "never"}
        self.assertEqual(self.check_body(dict(self.body, other=1))["declared"]["path"], "/other")

    def test_intermediate_omission(self):
        mid = ("urn:example:inventory", "BaseStock")
        leaf = self.catalog[self.child]
        parent = leaf["refines"]["id"]
        self.catalog[mid] = dict(leaf, memberName=mid[1], bodySchema={"kind": "record", "properties": []})
        link = {"authority": mid[0], "memberName": mid[1]}
        leaf.update(refines={"kind": "type-ref", "id": link}, supertypes=[link, parent])
        sample = ("row", self.child, self.body)
        def result():
            return next(observations(self.bundle, self.root, self.catalog, {}, [sample]))["declared"]
        self.assertEqual(result()["status"], "blocked")
        self.catalog[mid]["bodySchema"] = self.catalog[self.root]["bodySchema"]
        self.assertEqual(result()["status"], "consistent")

    def test_incomplete(self):
        self.record["properties"].pop(0)
        self.assertEqual(self.check_body(self.body)["declared"]["status"], "blocked")
        del self.catalog[self.root]
        result, = observations(self.bundle, self.root, self.catalog, {}, [("row", self.child, {})])
        self.assertEqual(result["declared"]["status"], "blocked")


if __name__ == "__main__":
    unittest.main()
