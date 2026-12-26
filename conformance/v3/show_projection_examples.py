"""Offline #1309 pairs. Run python3 -B conformance/v3/show_projection_examples.py.

Uses the same PyYAML dependency and Model scalar reader as model_yaml_examples.
Fixed projections only. No peer, general Markdown parser or runtime verdict.
"""
import json
import unittest
from copy import deepcopy
from urllib.parse import quote, urljoin

from model_yaml_examples import read


JSON = "application/json"
MD = "text/markdown"
PAGE = "application/json;bdp=page"
ORIGIN = "https://scope.example"
MOUNTS = ("", "/v-bdp")
NOTE = {"id": {"id": "notes/7", "rev": "r7"}, "type": "Note"}
WHOLE = dict(NOTE, body={"tags": ["one"], "type": "text",
                         "$bdp": {"bodyOmitted": False}, "nested": {"$bdp": "no"},
                         "values": [1, 1000, "yes", "2026-01-02", "01", "1e3", "no"]})
# Computed, unretained descriptor. Its HTTP validator is not a ResourceId revision.
COMPUTED = {"id": {"id": "sys/types/note"}, "type": "BeadType"}
FULL = """type: Note
$bdp:
  id: {id: notes/7, rev: r7}
  fields:
    type: text
    $bdp: {bodyOmitted: false}
tags: [one]
nested: {$bdp: "no"}
values: [1, 1000, "yes", "2026-01-02", "01", "1e3", "no"]
"""
OMITTED = """type: Note
$bdp: {id: {id: notes/7, rev: r7}, bodyOmitted: true}
"""
EMPTY = """type: Note
$bdp: {id: {id: notes/7, rev: r7}}
tags: []
"""
DESCRIPTOR = """type: BeadType
$bdp: {id: {id: sys/types/note}, bodyOmitted: true}
"""


def examples():
    # [show-media], [show-resolution] and Core selector. No expand capability.
    yield None, WHOLE, FULL
    yield {"expand": []}, WHOLE, FULL
    yield {"include": []}, NOTE, OMITTED
    yield {"include": ["/body/tags/0"], "omit": ["/body/tags/0"]}, NOTE, OMITTED
    yield {"include": ["/body/tags"], "omit": ["/body/tags/0"]}, dict(NOTE, body={"tags": []}), EMPTY
    yield {"include": []}, COMPUTED, DESCRIPTOR


def path(mount, resource, selector):
    target = mount + "/" + resource["id"]["id"]
    if selector is not None:
        target += "?select=" + quote(json.dumps(selector, separators=(",", ":")), safe="")
    return target


def document(front, tail=""):
    return "---\n" + front + "---\n" + tail


def split(text):
    start, opening, content = text.partition("---\n")
    front, closing, tail = content.partition("\n---\n")
    if start or not opening or not closing:
        raise ValueError("missing front matter boundary")
    return read(front), tail


def reconstruct(markdown):
    """Inverse of [markdown-projection] for these inline object or omitted bodies."""
    front, tail = split(markdown)
    if tail:
        raise ValueError("unexpected summary")
    envelope = front.pop("$bdp")
    result = {"type": front.pop("type"), "id": envelope.pop("id")}
    if "bodyOmitted" in envelope:
        if envelope.pop("bodyOmitted") is not True or front:
            raise ValueError("contradictory omission")
    else:
        fields = envelope.pop("fields", {})
        if fields.keys() - {"type", "$bdp"}:
            raise ValueError("unexpected escape")
        result["body"] = {**front, **fields}
    if envelope:
        raise ValueError("unexpected envelope fields")
    return result


def equal(expected, actual):
    # Exact fixture numbers. In particular, True cannot stand for 1.
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and expected.keys() == actual.keys()
                and all(equal(v, actual[k]) for k, v in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(expected) == len(actual)
                and all(equal(x, y) for x, y in zip(expected, actual)))
    return isinstance(actual, bool) == isinstance(expected, bool) and expected == actual


def check_show(target, expected, exchanges):
    # One GET per independent observation, including the two default contrasts.
    offers = [(JSON, JSON), (MD, MD), (None, MD), ("*/*", JSON)]
    if len(exchanges) != len(offers):
        raise ValueError("missing observation or enrichment")
    for (accept, media), (request, actual, body) in zip(offers, exchanges):
        if request != ("GET", target, accept) or media != actual:
            raise ValueError("request or negotiation")
        value = reconstruct(body) if actual == MD else json.loads(body)
        if not equal(expected, value):
            raise ValueError("wrong projection")


def check_list(mount, machine, markdown):
    # Final installed List Page after include: []. Items stay inline.
    if machine[0] != PAGE or markdown[0] != MD:
        raise ValueError("wrong Page media")
    page, tail = split(markdown[1])
    if page != {"items": [NOTE]} or json.loads(machine[1]) != page:
        raise ValueError("wrong Page")
    label, separator, destination = tail.strip().partition("](")
    if label != "[notes/7" or not separator or not destination.endswith(")"):
        raise ValueError("missing ID link")
    base = ORIGIN + mount + "/actions/list/-/call"
    if urljoin(base, destination[:-1]) != ORIGIN + mount + "/notes/7":
        raise ValueError("wrong Show destination")


class Projection(unittest.TestCase):
    def test_pairs(self):
        for mount in MOUNTS:
            for selector, expected, front in examples():
                target = path(mount, expected, selector)
                raw, md = json.dumps(expected), document(front)
                rows = [(("GET", target, JSON), JSON, raw), (("GET", target, MD), MD, md),
                        (("GET", target, None), MD, md), (("GET", target, "*/*"), JSON, raw)]
                with self.subTest(target=target):
                    check_show(target, expected, rows)
                    for bad in [rows[:-1], rows + [rows[0]], rows[:2] + rows[:2],
                                rows[:2] + [(rows[2][0], JSON, raw)] + rows[3:],
                                rows[:3] + [(rows[3][0], MD, md)]]:
                        self.assertRaises(ValueError, check_show, target, expected, bad)
                    if selector is not None:
                        broadened = ("GET", target.split("?")[0], JSON)
                        self.assertRaises(ValueError, check_show, target, expected,
                                          [(broadened, JSON, raw), *rows[1:]])
                    # Reject the same wrong revision even if both media agree.
                    wrong = deepcopy(expected)
                    if "rev" in wrong["id"]:
                        del wrong["id"]["rev"]
                        altered = md.replace(", rev: r7", "")
                    else:
                        wrong["id"]["rev"] = "etag-9"
                        altered = md.replace("sys/types/note", "sys/types/note, rev: etag-9")
                    self.assertTrue(equal(wrong, reconstruct(altered)))
                    bad = [(req, fmt, altered if fmt == MD else json.dumps(wrong))
                           for req, fmt, _ in rows]
                    self.assertRaises(ValueError, check_show, target, expected, bad)

    def test_omission_and_literal_data(self):
        # Reader-only YAML variants, independent of the writer's quoting policy.
        plain = FULL.replace('1, 1000, "yes", "2026-01-02"', '01, 1e3, yes, 2026-01-02')
        self.assertTrue(equal(WHOLE, reconstruct(document(plain))))
        for front in [OMITTED + "tags: []\n", OMITTED.replace("true", "1"),
                      OMITTED.replace("bodyOmitted: true", "bodyOmitted: true, body: null")]:
            self.assertRaises(ValueError, reconstruct, document(front))
        self.assertFalse(equal(NOTE, reconstruct(document(OMITTED.replace(", bodyOmitted: true", "")))))
        for altered in [FULL.replace("[1,", "[true,"), FULL.replace('"01"', '01'),
                        FULL.replace("bodyOmitted: false", "bodyOmitted: true")]:
            self.assertFalse(equal(WHOLE, reconstruct(document(altered))))

    def test_navigation(self):
        for mount in MOUNTS:
            machine = (PAGE, json.dumps({"items": [NOTE]}))
            front = "items:\n- id: {id: notes/7, rev: r7}\n  type: Note\n"
            destination = mount + "/notes/7"
            for url in (destination, ORIGIN + destination):
                check_list(mount, machine, (MD, document(front, f"[notes/7]({url})\n")))
            if mount:
                self.assertRaises(ValueError, check_list, mount, machine,
                                  (MD, document(front, "[notes/7](/notes/7)")))
            for tail in ["notes/7", "[notes/7]()", "[notes/7](/other/notes/7)",
                         "[notes/7](https://other.example/notes/7)"]:
                self.assertRaises(ValueError, check_list, mount, machine, (MD, document(front, tail)))


if __name__ == "__main__":
    unittest.main()
