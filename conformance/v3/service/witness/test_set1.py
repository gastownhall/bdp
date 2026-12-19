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

from .blocks import execute
from .service_cases import decode
from .set1 import FOLDER
from .set1_model import analyze, run
from .set1_stdlib import TARGETS, inventory, probe_scope, query_cases, scope_variants


class SetOne(unittest.TestCase):
    def test_model(self):
        pair = run(FOLDER / "model")
        self.assertEqual([x["passed"] for x in pair], [True, True])
        self.assertEqual(
            pair[1]["observed"]["diagnostics"][0]["pointer"], "/beadSchemas/Link/type"
        )

    def test_duplicate(self):
        doc = Mock()
        doc.read_text.return_value = "---\npackage: x\npackage: x\n---\n"
        with self.assertRaisesRegex(ValueError, "duplicate"):
            analyze(doc)

    def test_unresolved(self):
        doc = Mock()
        doc.read_text.return_value = (
            (FOLDER / "model/legal/chain.package.md")
            .read_text()
            .replace("type: Node", "type: Unknown")
        )
        self.assertEqual(analyze(doc)["diagnostics"][0]["code"], "unresolved-name")

    def test_block(self):
        tree = decode((FOLDER / "core.json").read_bytes())
        rows = [{"id": {"id": n}, "body": {"title": n}} for n in ["Alpha", "Zulu"]]
        read = Mock(side_effect=[rows, rows[0]])
        self.assertEqual(
            execute(tree, read), {"titles": ["Alpha", "Zulu"], "first": "Alpha"}
        )
        self.assertEqual(
            read.call_args.args, ("core/show", {"target": {"id": "Alpha"}})
        )

    def test_foreign(self):
        tree = decode((FOLDER / "core.json").read_bytes())
        read = Mock(return_value=[{"id": {"id": "a", "scope": "https://example.org"}}])
        with self.assertRaisesRegex(ValueError, "local target"):
            execute(tree, read)
        self.assertEqual(read.call_count, 1)

    def test_wrong_namespace(self):
        r = inventory([{"id": {"id": "other/query"}, "body": {"memberName": "query"}}])
        self.assertEqual(len(r["pending"]), 4)
        self.assertEqual(r["pending"][0]["status"], "needs authority verification")

    def test_missing_value(self):
        self.assertFalse(
            any(
                r["passed"]
                for r in query_cases(
                    lambda args: (200, {"outcome": {"kind": "success"}})
                )
            )
        )


class ClosureTests(unittest.TestCase):
    def test_recursive_closure(self):
        from .set1_trial import closure

        edges = {"B": ["A", "A"], "A": ["B"], "Unused": []}
        self.assertEqual(closure(edges, "#/$defs/B"), ["A", "B"])

    def test_dangling_or_external(self):
        from .set1_trial import closure

        for ref in ["#/$defs/B", "https://example.invalid/B"]:
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                closure({"B": ["missing"]}, ref)


class StdlibTests(unittest.TestCase):
    def test_membership(self):
        self.assertEqual(
            set(TARGETS),
            {
                "query",
                "count",
                "search",
                "graph",
            },
        )
        self.assertEqual([x["name"] for x in inventory([])["pending"]], list(TARGETS))
        with self.assertRaises(ValueError):
            scope_variants({"scope": None})
        self.assertEqual(
            scope_variants({"ref": {"scope": None}})["omitted"],
            {"ref": {"scope": None}},
        )

    def test_refusal_and_effects(self):
        from contextlib import contextmanager

        @contextmanager
        def fixture(name, variant):
            state = {}

            def call(args):
                if "scope" not in args:
                    return 200, True
                error = {"code": "invalid-parameter"}
                if name == "query":
                    state["changed"] = True
                if name == "graph":
                    error["outcome"] = {}
                return 400, error

            yield (
                {},
                call,
                lambda: state,
                lambda status, body, *_: status == 200 and body is True,
            )

        rows = [row for name in TARGETS for row in probe_scope(name, fixture)]
        self.assertEqual(len({r["case"] for r in rows}), 12)
        self.assertEqual(
            {r["case"] for r in rows if not r["passed"]},
            {
                f"{verb}/scope/{case}"
                for verb in ("query", "graph")
                for case in ("null", "foreign")
            },
        )


class ReadScopeTests(unittest.TestCase):
    def test_pinned_examples(self):
        from .read_scope import verify

        report = verify()
        self.assertEqual(
            report, decode((FOLDER / "read-scope.json").read_bytes())
        )
        self.assertEqual(len(report["cases"]), 9)
        for row in report["cases"]:
            variant = row["case"].split("/")[-1]
            if variant == "omitted":
                self.assertNotIn("scope", row["arguments"])
            else:
                self.assertEqual(row["expect"], "bare-400-invalid-parameter")
                self.assertEqual(
                    row["arguments"]["scope"],
                    None if variant == "null" else "https://foreign.invalid",
                )

    def test_reintroduced_scope(self):
        import subprocess

        from .oracle import pin
        from .read_scope import FILE, SOURCE, probes

        source = subprocess.check_output(
            ["git", "-C", pin()["repo"], "show", SOURCE + ":" + FILE], text=True
        )
        for op in ("query", "count", "search"):
            marker = f"fn {op}(\n"
            with self.assertRaisesRegex(ValueError, op + " signature drift"):
                probes(source.replace(marker, marker + "    scope?: Scope,\n"))


class ReleaseInventory(unittest.TestCase):
    def test_root_graph_and_deferred_families(self):
        from .set1_stdlib import BUILD_KEYS, check_rc6_inventory

        ops = {key: {"memberName": key.split("/")[1]} for key in BUILD_KEYS}
        ops["stdlib/graph"].update(
            memberPointer="/body/members/graph",
            declaration="stdlib.yaml#/operations/graph",
        )
        check_rc6_inventory(ops)
        swapped = ops.copy()
        del swapped["stdlib/reflect"]
        swapped["stdlib/other"] = {"memberName": "other"}
        with self.assertRaisesRegex(ValueError, "inventory drift"):
            check_rc6_inventory(swapped)
        for key in [
            "stdlib/relationship/graph",
            "core/alias/set",
            "stdlib-proposed/graph",
        ]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "deferred"):
                check_rc6_inventory({**ops, key: {"memberName": key.split("/", 1)[1]}})
        ops["stdlib/graph"]["memberPointer"] = "/body/members/relationship~1graph"
        with self.assertRaisesRegex(ValueError, "root graph"):
            check_rc6_inventory(ops)
        del ops["stdlib/graph"]
        with self.assertRaisesRegex(ValueError, "missing"):
            check_rc6_inventory(ops)


class FourReadBuild(unittest.TestCase):
    def test_pins_cannot_substitute_for_each_other(self):
        from .set1_stdlib import BUILD_KEYS, FOUR_KEYS, check_rc6_inventory

        for keys, four in [(BUILD_KEYS, False), (FOUR_KEYS, True)]:
            ops = {k: {"memberName": k.split("/")[1]} for k in keys}
            ops["stdlib/graph"].update(
                memberPointer="/body/members/graph",
                declaration="stdlib.yaml#/operations/graph",
            )
            check_rc6_inventory(ops, four=four)
            with self.assertRaisesRegex(ValueError, "inventory drift"):
                check_rc6_inventory(ops, four=not four)

    def test_deferred_dependency_in_either_graph(self):
        from .rc6_reads import dependencies

        for suffix in ("Closure", "SchemaClosure"):
            op = {"argumentsClosure": ["core.A"], "argumentsSchemaClosure": ["core.A"]}
            op["success" + suffix] = ["stdlib.Annotation"]
            with self.assertRaisesRegex(ValueError, "out-of-scope"):
                dependencies({"stdlib/query": op})


if __name__ == "__main__":
    unittest.main()
