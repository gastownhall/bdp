"""Offline response checks for #1437 and #1438. Run from conformance/v3."""
import json
from pathlib import Path
import unittest
from decimal import Decimal
from itertools import product

import yaml
from markdown_it import MarkdownIt
from model_yaml_examples import value

MD = "text/markdown"
JSON = "application/json"
PROBLEM = "application/problem+json"
NAV = "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
ROUTES = ("", "-/capabilities", "-/types", "-/operations", "-/list", "note")
CELLS = tuple(product(("PG", "Dolt"), ("/", "/v-bdp/")))


def require(ok, field):
    if not ok:
        raise ValueError(field)


def cases(show_tie=MD):
    """RC8.1.2 defaults to Markdown on ties. JSON is a historical contrast only."""
    require(show_tie in (JSON, MD), "Show tie")
    for (provider, mount), route in product(CELLS, ROUTES):
        tie = show_tie if route == "note" else MD
        for accept, query, expected in (
            (None, "", MD), (NAV, "", tie), ("*/*", "", tie),
            (JSON + ", " + MD, "", tie), (JSON, "", JSON), (MD, "", MD),
            ("text/markdown;q=0.7, application/json;q=0.7", "", tie),
            ("application/json;q=0.8, text/markdown;q=0.2", "", JSON),
            ("application/json;q=0.2, text/markdown;q=0.8", "", MD),
            ("*/*, text/markdown;q=0", "", JSON),
            ("*/*, application/json;q=0", "", MD),
            (MD, "?bdp-format=json", JSON), (JSON, "?bdp-format=markdown", MD),
            (NAV, "?bdp-format=markdown", MD), (NAV, "?bdp-format=json", JSON),
        ):
            yield provider, mount, mount + route + query, accept, expected


def pairs(entries):
    result = {}
    for key, item in entries:
        require(key not in result, "duplicate")
        result[key] = item
    return result


def parse(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                      parse_float=Decimal, parse_constant=lambda x: require(False, x))


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def media(header):
    # Bounded fixture offers UTF-8, no Page or other parameters.
    base, *params = header.lower().split(";")
    require([p.strip() for p in params] in ([], ["charset=utf-8"], ['charset="utf-8"']), "parameters")
    return base.strip()


def success(status, content_type, raw, expected, structured, prose):
    """Supply independent authorized JSON or projected front matter and exact body."""
    require(status == 200 and type(status) is int, "status")
    require(media(content_type) == expected, "media")
    if expected == JSON:
        require(same(parse(raw), structured), "JSON")
        return
    require(expected == MD and raw.startswith(b"---\n"), "opening")
    front, sep, body = raw[4:].partition(b"\n---\n")
    require(sep and front.strip(), "closing")
    text = front.decode("utf-8")
    for event in yaml.parse(text, Loader=yaml.BaseLoader):
        require(getattr(event, "anchor", None) is None and
                getattr(event, "tag", None) is None, "tag or anchor")
    node = yaml.compose(text, Loader=yaml.BaseLoader)
    require(node is not None and same(value(node), structured), "front matter")
    body.decode("utf-8")
    require(body == prose, "visible prose")


def access(context, status, content_type, raw, readable, allow_origin=None):
    """Fixed local profile. readable is cross-origin script visibility, not HTTP status."""
    require(type(readable) is bool and type(status) is int, "observation")
    if context == "navigate-root":
        require(status == 200 and media(content_type) in (JSON, MD), "public")
    elif context == "navigate-protected":
        require(status == 403, "known protected fixture")
    elif context == "script-blocked":
        require(not readable and allow_origin is None and status in (200, 403), "origin")
    elif context == "script-allowed":
        require(readable and allow_origin == "https://reader.example" and status == 200, "allowed")
    else:
        raise ValueError("unknown context")
    if status == 403:
        refusal(status, content_type, raw, 403, "forbidden", "after-state-change")


def refusal(status, content_type, raw, expected, code, retry):
    require(type(status) is int and status == expected and media(content_type) == PROBLEM, "Problem")
    p = parse(raw)
    require(isinstance(p, dict) and all(type(p.get(k)) is str and p[k] for k in ("type", "title"))
            and type(p.get("status")) is int and p["status"] == status
            and p.get("code") == code and p.get("retry") == retry, "Problem fields")


def navigation(case, observed, status, content_type, raw, structured, prose):
    """Observed tuple is (provider, mount, path + query, Accept, mode, destination)."""
    provider, mount, path, accept, expected = case
    require(observed == (provider, mount, path, accept, "navigate", "document"), "request")
    if path.split("?")[0] == mount:
        access("navigate-root", status, content_type, raw, False)
    success(status, content_type, raw, expected, structured, prose)


def public_pair(first, second):
    """For one mount and representation compare (decoded structure, body bytes, HTTP links)."""
    require(len(first) == len(second) == 3 and same(first, second), "personalized public root")


class Browser(unittest.TestCase):
    def test_matrix(self):
        pinned, ruled = list(cases(JSON)), list(cases())
        self.assertEqual(len(set(ruled)), 360)
        self.assertEqual(len(set(pinned) - set(ruled)), 16)
        for a, b in zip(pinned, ruled, strict=True):
            self.assertEqual(a[:-1], b[:-1])
            if a != b:
                self.assertTrue(a[2].endswith("/note"))
                self.assertEqual((a[-1], b[-1]), (JSON, MD))
            for case in (a, b):
                kind = case[-1]
                raw = b'{"x":false}' if kind == JSON else b'---\n{\n"x":false\n}\n---\nAbout'
                observation = (*case[:-1], "navigate", "document")
                navigation(case, observation, 200, kind, raw, {"x": False}, b"About")
                for i, wrong in enumerate(("other", "/other/", "/wrong", "text/html", "cors", "empty")):
                    bad = list(observation)
                    bad[i] = wrong
                    with self.assertRaises(ValueError):
                        navigation(case, tuple(bad), 200, kind, raw, {"x": False}, b"About")
                for status, header in ((403, kind), (200, MD if kind == JSON else JSON),
                                       (200, JSON + ";bdp=page")):
                    with self.assertRaises(ValueError):
                        success(status, header, raw, kind, {"x": False}, b"About")

    def test_show_absent_accept(self):
        # Protocol §4 Show already defaults to Markdown on the old pin.
        for policy in (JSON, MD):
            absent = [c for c in cases(policy) if c[2] == c[1] + "note" and c[3] is None]
            self.assertCountEqual(absent, [(p, m, m + "note", None, MD) for p, m in CELLS])
            for case in absent:
                raw = b'---\n{"$bdp":{"id":{"id":"note"}}}\n---\n'
                front = {"$bdp": {"id": {"id": "note"}}}
                observation = (*case[:-1], "navigate", "document")
                navigation(case, observation, 200, MD, raw, front, b"")
                for header in ("", "*/*", NAV):
                    with self.assertRaises(ValueError):
                        navigation(case, (*case[:3], header, "navigate", "document"),
                                   200, MD, raw, front, b"")
                with self.assertRaises(ValueError):
                    navigation(case, observation, 200, JSON, b"{}", {}, b"")

    def test_reject_old_show_ties(self):
        changed = 0
        for current, old in zip(cases(), cases(JSON), strict=True):
            self.assertEqual(current[:-1], old[:-1])
            if current == old:
                continue
            changed += 1
            self.assertEqual(current[2], current[1] + "note")
            self.assertEqual((current[-1], old[-1]), (MD, JSON))
            observed = (*current[:-1], "navigate", "document")
            with self.assertRaises(ValueError):
                navigation(current, observed, 200, JSON, b'{"x":false}', {"x": False}, b"")
        self.assertEqual(changed, 16)

    def test_show_ruling(self):
        for provider, mount in CELLS:
            offers = {(path[len(mount + "note"):], accept): expected
                      for p, m, path, accept, expected in cases()
                      if (p, m) == (provider, mount) and path.startswith(mount + "note")}
            for tied in (NAV, "*/*", JSON + ", " + MD,
                         "text/markdown;q=0.7, application/json;q=0.7"):
                self.assertEqual(offers["", tied], MD)
            for preferred, header in ((JSON, "application/json;q=0.8, text/markdown;q=0.2"),
                                      (MD, "application/json;q=0.2, text/markdown;q=0.8"),
                                      (JSON, "*/*, text/markdown;q=0"),
                                      (MD, "*/*, application/json;q=0"),
                                      (JSON, JSON), (MD, MD)):
                self.assertEqual(offers["", header], preferred)
            for key, header, expected in (("json", MD, JSON), ("markdown", JSON, MD),
                                          ("json", NAV, JSON), ("markdown", NAV, MD)):
                self.assertEqual(offers["?bdp-format=" + key, header], expected)

    def test_visible_show(self):
        front = {"type": "Note", "title": "Draft",
                 "$bdp": {"id": {"id": "note"}, "bodyProperty": "text"}}
        prose = b"First line\n---\nLast line"
        raw = b"---\ntype: Note\ntitle: Draft\n$bdp:\n  id: {id: note}\n  bodyProperty: text\n---\n" + prose
        for case in cases():
            if case[2] != case[1] + "note" or case[3] != NAV:
                continue
            seen = (*case[:-1], "navigate", "document")
            navigation(case, seen, 200, MD, raw, front, prose)
            for bad in (raw.replace(b"id: note", b"id: other"), raw.replace(b"text", b"hidden"),
                        raw.removesuffix(prose), raw + b"\n", raw.replace(b"Draft", b"Other")):
                with self.assertRaises(ValueError):
                    navigation(case, seen, 200, MD, bad, front, prose)

    def test_projection(self):
        root = b"---\n$bdp:\n  bodyProperty: about\n---\nRead me\n---\n"
        front = {"$bdp": {"bodyProperty": "about"}}
        success(200, MD + "; charset=UTF-8", root, MD, front, b"Read me\n---\n")
        success(200, MD, b"---\n{}\n---\n", MD, {}, b"")
        success(200, MD, b"---\n- id: x\n---\n", MD, [{"id": "x"}], b"")
        for bad in (root[:-1], root.replace(b"about", b"hidden"), b'{}', b"---\nx: 1\nx: 1\n---\n"):
            with self.assertRaises(ValueError):
                success(200, MD, bad, MD, front, b"Read me\n---\n")
        for bad in (b'{"x":0}', b'{"x":false,"x":false}', b'{"x":NaN}'):
            with self.assertRaises(ValueError):
                success(200, JSON, bad, JSON, {"x": False}, b"")

    def test_url_refusals(self):
        for suffix, expected, code in (("?bdp-format=", 400, "invalid-parameter"),
                                       ("?bdp-format=json&bdp-format=json", 400, "invalid-parameter"),
                                       ("?bdp-format=bogus", 406, "not-acceptable")):
            raw = json.dumps(dict(status=expected, type="urn:error", title="Refusal",
                                  code=code, retry="never")).encode()
            with self.subTest(suffix=suffix):
                refusal(expected, PROBLEM, raw, expected, code, "never")
                with self.assertRaises(ValueError):
                    refusal(expected, MD, raw, expected, code, "never")
                with self.assertRaises(ValueError):
                    refusal(200, PROBLEM, raw, expected, code, "never")

    def test_public_identity(self):
        public = ({"public": True}, b"Read", ("<-/types>",))
        public_pair(public, public)
        for i, wrong in enumerate(({"public": 1}, b"Private", ("<-/hidden>",))):
            changed = list(public)
            changed[i] = wrong
            with self.assertRaises(ValueError):
                public_pair(public, tuple(changed))

    def test_access(self):
        denial = b'{"status":403,"type":"urn:denied","title":"No","code":"forbidden","retry":"after-state-change"}'
        for provider, mount in CELLS:
            with self.subTest(provider=provider, mount=mount):
                access("navigate-root", 200, MD, b"", False)
                access("navigate-protected", 403, PROBLEM, denial, False)
                access("script-blocked", 403, PROBLEM, denial, False)
                access("script-blocked", 200, JSON, b"{}", False)
                access("script-allowed", 200, JSON, b"{}", True, "https://reader.example")
                for args in (("navigate-root", 403, PROBLEM, denial, False),
                             ("navigate-protected", 403, JSON, denial, False),
                             ("navigate-protected", 403, PROBLEM, denial.replace(b"forbidden", b"other"), False),
                             ("script-blocked", 200, JSON, b"{}", True, "*"),
                             ("script-allowed", 200, JSON, b"{}", False)):
                    with self.assertRaises(ValueError):
                        access(*args)


def login_trace(base, login, trace):
    """Normalized fresh-session trace. Record roles and URLs only, never secrets."""
    protected = base + "-/capabilities"
    require(same(trace, [
        ("navigate", base, "anonymous", 200),
        ("api", protected, "anonymous", 401, "Bearer"),
        ("navigate", login, "anonymous", "interactive"),
        ("navigate", base, "signed-in", 200),
        ("api", protected, "signed-in", 200),
        ("api", base + "restricted", "signed-in", 403),
    ]), "login or access boundary")


def check_link(descriptor):
    """A literal URL or a code example does not give the reader a login link."""
    login = descriptor["authentication"].get("browserLogin")
    require(login and any(child.type == "link_open" and child.attrGet("href") == login
                          for block in MarkdownIt().parse(descriptor.get("about", ""))
                          for child in block.children or []), "missing interactive login link")


class Interactive(unittest.TestCase):
    def test_bootstrap(self):
        guidance = Path(__file__).resolve().parents[4] / "specs/guidance/authentication.md"
        root, challenge, denied = [json.loads(block.split("\n```")[0])
                                   for block in guidance.read_text().split("```json\n")[1:]]
        refusal(401, PROBLEM, json.dumps(challenge).encode(), 401, "unauthenticated", "after-state-change")
        refusal(403, PROBLEM, json.dumps(denied).encode(), 403, "forbidden", "after-state-change")
        for provider, mount in CELLS:
            base = "https://example.org" + mount
            url = base + "login"
            about = f"[Sign in]({url})"
            descriptor = {**root, "about": about, "scope": "urn:example:notes",
                          "authentication": {**root["authentication"], "browserLogin": url}}
            check_link(descriptor)
            for missing in ("", url, f"`{about}`", "[Sign in](/wrong)"):
                with self.assertRaises(ValueError):
                    check_link({**descriptor, "about": missing})
            front = {k: v for k, v in descriptor.items() if k != "about"}
            front["$bdp"] = {"bodyProperty": "about"}
            raw = b"---\n" + json.dumps(front).encode() + b"\n---\n" + about.encode()
            case = (provider, mount, mount, NAV, MD)
            observed = (*case[:-1], "navigate", "document")
            navigation(case, observed, 200, MD, raw, front, about.encode())
            success(200, JSON, json.dumps(descriptor).encode(), JSON, descriptor, b"")
            for bad in (raw.replace(url.encode(), b"/wrong", 1),
                        raw.removesuffix(about.encode()), raw + b" Welcome Alice"):
                with self.assertRaises(ValueError):
                    navigation(case, observed, 200, MD, bad, front, about.encode())

            trace = [("navigate", base, "anonymous", 200),
                     ("api", base + "-/capabilities", "anonymous", 401, "Bearer"),
                     ("navigate", url, "anonymous", "interactive"),
                     ("navigate", base, "signed-in", 200),
                     ("api", base + "-/capabilities", "signed-in", 200),
                     ("api", base + "restricted", "signed-in", 403)]
            login_trace(base, url, trace)
            for i, wrong in enumerate((("navigate", base, "signed-in", 200),
                                       trace[1][:-1], ("navigate", url, "api-token", "interactive"),
                                       ("navigate", base + "other/", "signed-in", 200),
                                       (*trace[4][:-1], 401), (*trace[5][:-1], 200))):
                with self.assertRaises(ValueError):
                    login_trace(base, url, trace[:i] + [wrong] + trace[i+1:])
