"""Offline #1397 examples. Run python3 -B conformance/v3/list_population_examples.py.

Protocol §4.3 and [page-resume], Core [core-list-selection]. Fixed decoded
inputs after binding. This fixture orders by ID and delivers two at a time.
It chooses stable URLs and denies lost visibility. No provider or wire grade.
"""
from copy import deepcopy
from itertools import product
import unittest

from package_documents import value_key


def row(key, rev="r1", value=0):
    return {"id": {"id": key, "rev": rev}, "type": "Note", "body": {"n": value}}


class Scope:
    def __init__(self, mount, rows):
        self.path = "https://example.org" + mount + "/-/pages/"
        self.rows = deepcopy(rows)
        self.denied = {"sys/00"}
        self.positions = {}
        self.dispatches = 0

    def start(self, binding, arguments):
        self.dispatches += 1
        system = arguments.get("includeSystem", False)
        if binding.endswith("GET"):
            system = system == "true"
        limit = int(arguments["limit"])
        selected = [self.rows[k] for k in sorted(self.rows)
                    if k not in self.denied and (system or not k.startswith("sys/"))]
        # Construct the continuation chain from the end of this one result.
        result = deepcopy(selected[:limit])
        page = {"items": []}
        for offset in reversed(range(0, len(result), 2)):
            part = {"items": result[offset:offset + 2]}
            if page["items"]:
                link = self.path + str(len(self.positions))
                self.positions[link] = page
                part["next"] = link
            page = part
        return page

    def resume(self, url):
        page = self.positions[url]
        if any(r["id"]["id"] in self.denied for r in page["items"]):
            raise PermissionError
        return deepcopy(page)


class Population(unittest.TestCase):
    def authorized(self, scope, url):
        try:
            return scope.resume(url)
        except PermissionError:
            self.fail("authorized continuation refused")

    def walk(self, scope, first, expected):
        initial = scope.dispatches
        seen, rows = set(), []
        page = first
        while True:
            self.assertLessEqual(len(page["items"]), 2)
            rows.extend(page["items"])
            if "next" not in page:
                break
            self.assertTrue(page["items"])
            url = page["next"]
            self.assertNotIn(url, seen)
            seen.add(url)
            page = self.authorized(scope, url)
            self.assertEqual(value_key(self.authorized(scope, url)), value_key(page))
        self.assertEqual(scope.dispatches, initial)
        self.assertEqual(value_key(rows), value_key(expected))

    def test_population(self):
        # Expected IDs are independent of the fixture's filtering code.
        ordinary = ["Sys/a", "notes/sys/x", "sysadmin/x", "z", "zz", "zzz"]
        system = ["sys/a", "sys/b", "sys/c", "sys/d", "sys/e", "sys/f"]
        before = ordinary[:2] + system + ordinary[2:]
        for mount, binding, flag, only in product(
                ("", "/v-bdp"), ("intrinsic GET", "Core GET", "Core POST"),
                (None, False, True), (False, True)):
            with self.subTest(mount=mount, binding=binding, flag=flag, only=only):
                ids = system if only else before
                scope = Scope(mount, {k: row(k) for k in reversed(ids + ["sys/00"])})
                args = {"limit": 5 if binding == "Core POST" else "5"}
                if flag is not None:
                    args["includeSystem"] = flag if binding == "Core POST" else str(flag).lower()
                expected = ids[:5] if flag else ([] if only else ordinary[:5])
                first = scope.start(binding, args)
                self.assertEqual(scope.dispatches, 1)
                if not expected:
                    self.assertEqual(first, {"items": []})
                    continue

                # Both changes to old members occur beyond the first page.
                url = first["next"]
                old = self.authorized(scope, url)
                edited, retired = expected[2:4]
                scope.rows[edited]["body"]["n"] = 1
                scope.rows[edited]["id"]["rev"] = "r2"
                del scope.rows[retired]
                added = "sys/0" if only else "a"
                scope.rows[added] = row(added)
                fresh = scope.start(binding, args)
                self.assertEqual(scope.dispatches, 2)
                self.assertEqual(value_key(self.authorized(scope, url)), value_key(old))
                self.walk(scope, first, [row(k) for k in expected])
                if only:
                    current = ["sys/0", "sys/a", "sys/b", "sys/c", "sys/e"]
                elif flag:
                    current = ["Sys/a", "a", "notes/sys/x", "sys/a", "sys/c"]
                else:
                    current = ["Sys/a", "a", "notes/sys/x", "sysadmin/x", "zz"]
                self.walk(scope, fresh, [row(k, "r2", 1) if k == edited else row(k)
                                         for k in current])
                scope.denied.add(edited)
                with self.assertRaises(PermissionError):
                    scope.resume(url)
                self.assertEqual(scope.dispatches, 2)


if __name__ == "__main__":
    unittest.main()
