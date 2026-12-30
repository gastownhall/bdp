"""Exercise actual transport framing, controls and missed destructive dispatch."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen

if __name__ == "__main__" and not __package__:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from . import transfer, qualify
from .contract import FLOOR, VERSION
from .core_peer import Core
from .generated import generate, TYPES
from .loopback import serve


def scan_cases():
    # Offline RC8.1.3 spelling controls, separate from the RC8.1.2 product peer.
    from .generated import Case
    return [
        Case("first", ["list", "--scan", "--limit", "500"]),
        Case("next", ["list", "--scan", "--after-id", "notes/499", "--limit", "500"]),
        Case("missing-scan", ["list", "--after-id", "notes/499"], exit=1),
        Case("sort", ["list", "--scan", "--sort", "title"], exit=1),
        Case("repeat", ["list", "--scan", "--scan"], exit=1),
        Case("boundary", ["list", "--scan", "--after-id", "x@r"], exit=1),
    ]


def scan_query(argv):
    """Render only the offline intrinsic List scan example, without form encoding."""
    from urllib.parse import quote, urlencode

    if argv[:1] != ["list"]:
        raise ValueError("expected list")
    controls = {}
    tokens = iter(argv[1:])
    for token in tokens:
        name, inline, value = token.partition("=")
        if name not in ("--scan", "--after-id", "--limit") or name in controls:
            raise ValueError("invalid or repeated scan control")
        if name == "--scan":
            if inline:
                raise ValueError("expected bare --scan")
        elif not inline:
            value = next(tokens, None)
            if value is None or value.startswith("--"):
                raise ValueError("missing scan value")
        controls[name] = value
    if "--scan" not in controls:
        raise ValueError("missing scan")
    query = {"orderById": "true"}
    if "--after-id" in controls:
        value = controls["--after-id"]
        if "@" in value or any(s in ("", ".", "..", "-") for s in value.split("/")):
            raise ValueError("invalid boundary")
        query["afterId"] = value
    if "--limit" in controls:
        limit = controls["--limit"]
        if not (limit.isascii() and limit.isdecimal()):
            raise ValueError("invalid limit")
        query["limit"] = limit
    return urlencode(query, quote_via=quote)


class Boundaries(unittest.TestCase):
    def test_scan(self):
        first, second = scan_cases()[:2]
        self.assertEqual(scan_query(first.argv), "orderById=true&limit=500")
        self.assertEqual(scan_query(second.argv), "orderById=true&afterId=notes%2F499&limit=500")

    def test_scan_wire_bytes(self):
        for value, encoded in (("a b", "a%20b"), ("a+b", "a%2Bb"), ("notes/2", "notes%2F2"),
                               ("x%2Fy", "x%252Fy"), ("é", "%C3%A9"), ("a=b&c", "a%3Db%26c")):
            for args in (["--after-id", value, "--limit=0"], ["--limit", "0", "--after-id=" + value]):
                with self.subTest(args=args):
                    self.assertEqual(scan_query(["list", "--scan", *args]),
                                     "orderById=true&afterId=" + encoded + "&limit=0")

    def test_scan_control_forms(self):
        for name, a, b in (("--limit", "2", "3"), ("--after-id", "a", "b")):
            for first in ([name, a], [name + "=" + a]):
                for second in ([name, b], [name + "=" + b], first):
                    with self.subTest(args=first + second), self.assertRaises(ValueError):
                        scan_query(["list", "--scan", *first, *second])
        for args in (["--sort=title"], ["--after-id", "--limit=2"], ["--limit"], ["--limit="],
                     ["--limit=-1"], ["--after-id="], ["--after-id=a/../b"], ["--scan=true"]):
            with self.subTest(args=args), self.assertRaises(ValueError):
                scan_query(["list", "--scan", *args])

    def test_scan_refusals(self):
        for case in scan_cases()[2:]:
            with self.subTest(case=case.name), self.assertRaises(ValueError):
                scan_query(case.argv)

    def test_spelling_pairs(self):
        from .boundaries import sweep
        from .reflected import PATHS
        from copy import deepcopy

        prior = None
        for seed in (811, 812):
            _, ops, cases = generate(seed, stress=True)
            pairs = {c.name: c for c in cases if c.site}
            self.assertEqual(len(pairs), 100)
            if prior is not None:
                self.assertEqual(prior, set(pairs))
            prior = set(pairs)
            tested = set()
            for c in pairs.values():
                if c.exit:
                    continue
                refusal = pairs[c.name.replace(".typed", ".invalid")]
                self.assertEqual((refusal.exit, refusal.target), (1, ""))
                self.assertEqual(c.site, refusal.site)
                self.assertEqual(c.target, c.site["target"])
                self.assertIn(c.site["parameter"], c.arguments)
                for row in [c, refusal]:
                    self.assertIn(c.site["flag"], [a.partition("=")[0] for a in row.argv])
                    self.assertEqual(row.argv[2:5], c.site["words"])
                tested.add(c.target)
            self.assertEqual(
                tested, {o["id"]["id"] for o in ops if o["body"]["memberName"] != "check/rest"}
            )
            changed = deepcopy(ops)
            changed[-1]["body"]["signature"]["parameters"][1]["metadata"]["extern.cli"][
                "aliases"
            ].append("uncovered")
            with self.assertRaisesRegex(ValueError, "No positive"):
                list(sweep(changed, cases))
            changed = deepcopy(ops)
            changed[0]["metadata"][PATHS][0]["words"][-1] = "changed"
            with self.assertRaisesRegex(ValueError, "No positive"):
                list(sweep(changed, cases))

    def test_optional_inputs_and_depth(self):
        _, ops, cases = generate(812, stress=True)
        mixes = [c for c in cases if c.name.startswith("mix.") and not c.exit]
        self.assertEqual(len(mixes), 16)
        self.assertEqual(len({frozenset(c.arguments) for c in mixes}), 16)
        for c in mixes:
            self.assertEqual(c.arguments["depth"], 0)
            self.assertEqual(c.arguments["subject"], "item")
        paths = {tuple(c.argv[:-1]) for c in cases if c.help}
        for op in ops:
            words = op["metadata"]["bdp.cli.paths"][0]["words"]
            for depth in range(len(words) + 1):
                self.assertIn(tuple(words[:depth]), paths)

    def test_help_entries(self):
        from .boundaries import check_help

        cases = {c.name: c for c in generate(812, stress=True)[2]}
        for depth in ("root", "package", "group"):
            c = cases["sweep-" + depth + ".help"]
            word = "set" if depth == "group" else c.help[0]
            lines = ["  * bdp " + " ".join([*c.argv[:-1], x]) + ":  description" for x in c.help]
            good = "\n".join(lines)
            self.assertTrue(check_help(c, good))
            for bad in (
                good.replace(word + ":", "re" + word + ":"),
                good + "\n" + word + "  again",
                word,
                good.replace(":  description", ""),
            ):
                self.assertFalse(check_help(c, bad))

    def test_leaf_descriptions(self):
        from .boundaries import check_help

        cases = {c.name: c for c in generate(812, stress=True)[2]}
        for name in ("sweep-mix.help", "sweep-forms.help", "text.help"):
            c = cases[name]
            good = "\n".join(c.help)
            self.assertTrue(check_help(c, good))
            self.assertFalse(check_help(c, c.argv[-2]))
            for token in c.help:
                if token.startswith("-") or " " in token:
                    self.assertFalse(check_help(c, good.replace(token, token + "suffix")), token)

    def test_spec_spellings(self):
        from . import evidence
        from .core_peer import lifecycle
        from .generated import Case

        inventory = evidence.requirements()
        cited = {flag for rule in inventory["rules"] for flag in rule["flags"]}
        cases = (
            generate(812, stress=True)[2]
            + list(qualify.core_cases(812, "stress"))
            + list(lifecycle())
            + list(qualify.connection_cases("base"))
            + [Case("clear", ["connect", "--clear"])]
            + scan_cases()
        )
        # A spelling occurrence is weaker than proof of the rejection reason.
        flags = {
            success: {
                word.partition("=")[0]
                for case in cases
                if (case.exit == 0) == success
                for word in case.argv
                if word.startswith("--")
            }
            for success in (False, True)
        }
        self.assertEqual(cited - flags[True], set(inventory["refusalOnly"]))
        self.assertFalse(cited - flags[False])
        self.assertFalse(flags[True] - flags[False])

    def test_site_controls(self):
        from . import evidence
        from dataclasses import asdict

        _, _, cases = generate(812, stress=True)
        root = "sweep-forms-1-3"
        rows = {
            c.name: dict(case=asdict(c), errors=[]) for c in cases if c.name.startswith(root + ".")
        }
        self.assertEqual(len(rows), 2)
        for row in rows.values():
            self.assertEqual(row["case"]["site"]["flag"], "--body-file")
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / "0-root").mkdir()
            qualify.write(out / "0-root" / "observations.json", rows)
            summary = {"0-root/" + k: "PASS" for k in rows}
            evidence.summarize(out, dict(seed=812, sha256="sample"), summary, {}, qualify.write)
            site = json.loads((out / "flags.json").read_text())["sites"]["0-root/" + root]
            self.assertEqual(site["flag"], "--body-file")
            for kind in ("typed", "invalid"):
                self.assertEqual(site[kind]["id"], "0-root/" + root + "." + kind)

    def test_type_matrix(self):
        for seed in [0, 812]:
            _, ops, cases = generate(seed, stress=True)
            for name in TYPES:
                bounds = [c for c in cases if c.name.startswith(name + ".boundary")]
                self.assertTrue(bounds)
                for c in bounds:
                    self.assertTrue(qualify.same(json.loads(c.argv[-1].split("=", 1)[1]), c.value))
            for token in ["--title", "--body-file", "--description", "-d", "--body", "--labels"]:
                self.assertEqual({c.exit for c in cases if token in c.argv}, {0, 1})

    def test_unsafe_repetition(self):
        checked = 0
        for c in qualify.core_cases(812, "stress"):
            if not c.name.startswith("modifier.") or not c.name.endswith(
                (
                    ".repeat-dry",
                    ".numeric",
                    ".repeat-cascade",
                    ".repeat-properties",
                    ".repeat-metadata",
                )
            ):
                continue
            checked += 1
            self.assertEqual((c.target, c.exit), ("", 1))
            obs = dict(requests=[], exit=1, stdout="", stderr="usage")
            self.assertFalse(qualify.grade(c, obs, "/", VERSION))
            obs["requests"] = [dict(method="POST", application=True, version=[VERSION])]
            self.assertIn("application count", qualify.grade(c, obs, "/", VERSION))

        self.assertEqual(checked, 10)

    def test_data_only_floor(self):
        with tempfile.TemporaryDirectory() as d, patch.object(
            qualify, "exercise", return_value=dict(exit=0, errors=[], case={"target": ""})
        ):
            key = "transfer.export.bare"
            rows = qualify.core_suite(None, 812, "/", "stress", FLOOR, Path(d), key)
            self.assertIn("8.1.1", rows[key]["blocked"])

    def test_framing(self):
        from io import BytesIO
        from http.client import HTTPMessage
        from .loopback import read_post

        headers = HTTPMessage()
        headers["Transfer-Encoding"] = "chunked"
        self.assertEqual(
            read_post(headers, BytesIO(b"2;ext=yes\r\nab\r\n0\r\nX-End: done\r\n\r\n"), 2), b"ab"
        )
        for raw in [
            b"2\r\na",
            b"2\r\nab\r\n",
            b"1\r\naXX0\r\n\r\n",
            b"3\r\nabc\r\n0\r\n\r\n",
            b"-1\r\n",
            b"0\r\n\r\n",
            b"1\r\na\r\n0\r\n",
            b"1\r\na\r\n0\r\ninvalid\r\n\r\n",
        ]:
            with self.assertRaises(ValueError):
                read_post(headers, BytesIO(raw), 2)
        headers["Content-Length"] = "1"
        with self.assertRaises(ValueError):
            read_post(headers, BytesIO(b"1\r\na\r\n0\r\n\r\n"))
        del headers["Transfer-Encoding"]
        with self.assertRaises(ValueError):
            read_post(headers, BytesIO(b""))

    def test_chunked(self):
        from http.client import HTTPConnection
        from urllib.parse import urlsplit, urlencode

        for mount in ["/", "/v-bdp/"]:
            peer = Core(mount, VERSION, 812)
            with serve(peer) as base:
                peer.origin = base
                for c in transfer.vectors():
                    if not c.name.endswith(("import.stdin", "import.failtrue")):
                        continue
                    peer.case = c
                    peer.prepare(c)
                    raw = transfer.data(base)
                    c.arguments = {"upload": raw}
                    for chunked in [False, True]:
                        client = HTTPConnection(urlsplit(base).netloc, timeout=3)
                        body = iter(raw.encode().splitlines(True)) if chunked else raw.encode()
                        client.request(
                            "POST",
                            mount + c.target + "?" + urlencode(c.query, doseq=True),
                            body=body,
                            headers={
                                "BDP-Version": VERSION,
                                "Accept": "application/json",
                                "Content-Type": "application/jsonl",
                            },
                            encode_chunked=chunked,
                        )
                        response = client.getresponse()
                        out = response.read().decode()
                        client.close()
                        self.assertEqual(response.status, 200)
                        event = peer.events[-1]
                        self.assertEqual(event["raw"], raw)
                        self.assertFalse(
                            qualify.grade(
                                c,
                                dict(requests=[event], exit=0, stdout=out, stderr=""),
                                mount,
                                VERSION,
                            )
                        )

    def test_transfer(self):
        for mount in ["/", "/v-bdp/"]:
            peer = Core(mount, VERSION, 812)
            with serve(peer) as base:
                peer.origin = base
                for c in transfer.vectors():
                    if c.name not in ("transfer.export.bare", "transfer.core.import.skiptrue"):
                        continue
                    peer.case = c
                    peer.prepare(c)
                    upload = c.method == "POST"
                    headers = {
                        "BDP-Version": VERSION,
                        "Accept": "application/json" if upload else "application/jsonl",
                    }
                    raw = None
                    query = "dataOnly=true"
                    if upload:
                        headers["Content-Type"] = "application/jsonl"
                        query = "conflict=skip&dryRun=true"
                        c.arguments = {"upload": transfer.data(base)}
                        raw = c.arguments["upload"].encode()
                    entry = Request(base + c.target + "?" + query, data=raw, headers=headers)
                    with urlopen(entry, timeout=3) as result:
                        out = result.read().decode()
                    event = peer.events[-1]
                    obs = dict(requests=[event], exit=0, stdout=out, stderr="")
                    self.assertFalse(qualify.grade(c, obs, mount, VERSION))
                    if upload:
                        event["raw"] = event["raw"].replace(": ", ":")
                        self.assertIn("request", qualify.grade(c, obs, mount, VERSION))
                    else:
                        obs["stdout"] = out.splitlines()[0] + "\n"
                        self.assertIn("JSON value", qualify.grade(c, obs, mount, VERSION))


if __name__ == "__main__":
    unittest.main()
