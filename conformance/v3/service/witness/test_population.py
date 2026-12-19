import unittest
from unittest.mock import Mock

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from .beads_rc6 import PROFILES, population
from .population import walk


class VisiblePopulation(unittest.TestCase):
    def test_exhaust_short_pages(self):
        def item(key):
            return {"id": {"id": key}}

        page = Mock(
            side_effect=[(200, [item("a/a")]), (200, [item("sys/b")]), (200, [])]
        )
        self.assertEqual(walk(page), [item("a/a"), item("sys/b")])
        self.assertEqual(
            [c.args[0] for c in page.call_args_list],
            [
                "-/list?limit=4",
                "-/list?limit=4&after=a%2Fa",
                "-/list?limit=4&after=sys%2Fb",
            ],
        )

    def test_invalid_page(self):
        for ids in [["b", "a"], ["a", "a"]]:
            with self.assertRaisesRegex(ValueError, "non-advancing"):
                walk(Mock(return_value=(200, [{"id": {"id": v}} for v in ids])))
        with self.assertRaisesRegex(ValueError, "retired"):
            walk(Mock(return_value=(200, [{"id": {"id": "a"}, "retired": True}])))

    def test_exact_population(self):
        five = population(PROFILES["five"], [])
        nine = population(PROFILES["nine"], ["demo-abc"])
        self.assertEqual(len(five), 6)
        self.assertEqual(len(nine), 11)
        self.assertEqual(
            set(nine) - set(five),
            {
                "demo-abc",
                "sys/packages/stdlib/query",
                "sys/packages/stdlib/count",
                "sys/packages/stdlib/search",
                "sys/packages/stdlib/graph",
            },
        )


class FrozenDiscovery(unittest.TestCase):
    def test_get_only(self):
        self.check_inventory("c662cee7f")

    def test_get_candidate(self):
        from .beads_rc6 import BUILDS, GET_ONLY

        previous = self.check_inventory("c662cee7f")
        report = self.check_inventory("5092e27c")
        self.assertEqual(report["binary"], GET_ONLY)
        self.assertEqual(report["beads"], BUILDS[GET_ONLY])
        for field in ("source", "wire", "manifest"):
            self.assertEqual(report[field], previous[field])
        for name, run in report["runs"].items():
            self.assertNotIn("proposedCalls", run)
            self.assertEqual(run["checks"], previous["runs"][name]["checks"])
            self.assertEqual(run["observed"], previous["runs"][name]["observed"])

    def check_inventory(self, pin):
        import json
        from pathlib import Path

        path = Path(__file__).parents[1] / f"fixtures/regression/beads-{pin}.json"
        report = json.loads(path.read_bytes())
        self.assertEqual(set(report["runs"]), set(PROFILES))
        for name, keys in PROFILES.items():
            run = report["runs"][name]
            expected = set()
            for base in ("/", "/v-bdp/"):
                for kind in ("types", "operations"):
                    label = base + kind
                    ids = (
                        sorted("sys/packages/" + k for k in keys)
                        if kind == "operations"
                        else []
                    )
                    self.assertEqual(run["observed"][label], ids)
                    expected.update([label + ".inventory", label + ".lines"])
                    expected.update(label + "." + ident + ".get" for ident in ids)
            self.assertEqual(len(expected), {"empty": 8, "five": 18, "nine": 26}[name])
            for key in expected:
                self.assertIs(run["checks"][key], True, key)
        return report


if __name__ == "__main__":
    unittest.main()
