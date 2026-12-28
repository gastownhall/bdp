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

from .selected_discovery import VERSION, selected, selector_refusal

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
                    for old in ("0.2.3", "0.2.3-rc.8.1", "rc7-model-experiment"):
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
                    for entries in ([entry, entry], [{**entry, "version": "0.2.3"}]):
                        with self.assertRaisesRegex(ValueError, "advertised versions"):
                            check(body={"version": VERSION, "supportedVersions": entries})
                    with self.assertRaises(ValidationError):
                        check(body={"version": VERSION, "links": {"serviceMeta": "sys/capabilities"}})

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


if __name__ == "__main__":
    unittest.main()
