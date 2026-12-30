"""Standalone fixture checks. No product binaries, network or discovery harness."""
import unittest
from copy import deepcopy

if __package__:
    from .playtest_812 import check_lookup, lookup_vectors, cases, check, check_help, help_cases, population
else:
    from playtest_812 import check_lookup, lookup_vectors, cases, check, check_help, help_cases, population


class Playtest(unittest.TestCase):
    def setUp(self):
        self.rows = cases()

    def reject(self, key, change):
        batch = deepcopy(self.rows)
        change(batch[key])
        with self.assertRaisesRegex(ValueError, key):
            check(batch)

    def test_inventory_and_symmetry(self):
        check(self.rows)
        self.assertEqual(len(self.rows), 274)
        self.assertEqual(sum(k.startswith("call.") for k in self.rows), 6)
        for name, row in self.rows.items():
            if name.startswith(("core.", "call.")) or row["requests"] and "query" in row["requests"][0]:
                continue
            other = self.rows["core." + name]
            self.assertEqual(other["argv"], ["core", *row["argv"]])
            self.assertEqual(row["result"], other["result"])
            if row["exit"] == 1:
                self.assertEqual((row["requests"], other["requests"]), ([], []))
        del self.rows["delete.commit"]
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_allocation(self):
        for bad in ["xy_", "xy", "xy_/", "xy_/-", "xy_@", "", None]:
            self.reject("create.prefix", lambda x: x.update(result=bad))
        self.reject("core.create.exact", lambda x: x.update(result="assigned"))
        self.reject("create.delegate", lambda x: arguments(x).update(requestedId=None))
        self.reject("create.slash", lambda x: x.update(result="notes42"))
        self.reject("create.slash", lambda x: arguments(x)["requestedId"].update(value="notes"))
        for name, value in [("slash", "notes/"), ("bare", "notes"), ("dot", "parentid.")]:
            self.assertEqual(arguments(self.rows["create." + name])["requestedId"],
                             {"kind": "prefix", "value": value})
        self.rows["create.bare"]["result"] = "notes42"
        check(self.rows)
        for i in range(14):
            row = self.rows[f"create.invalid{i}"]
            self.assertEqual((row["requests"], row["exit"]), ([], 1))
            if i < 2:
                self.assertEqual(row["diagnostics"], ["--id", "--id-prefix"])

    def test_intrinsic(self):
        self.assertEqual(self.rows["list.intrinsic-text"]["requests"][0]["query"], {"body.count": '"43"'})
        self.reject("list.intrinsic-number", lambda x: x["requests"][0].update(query={}))
        self.reject("list.intrinsic-complex0", lambda x: x["requests"].append(dict(method="GET")))
        self.assertEqual(self.rows["list.cost-refusal"]["requests"][0]["status"], 422)
        self.reject("list.cost-refusal", lambda x: x.update(requests=[]))

    def test_lookup(self):
        registry = lookup_vectors()
        check_lookup(registry)
        self.assertEqual(registry["Note"]["resolution"], registry["opaque/17"]["resolution"])
        for name in ("note", "ote", "n/Note", "n/list", "Bug", "Card"):
            with self.assertRaises(ValueError):
                check_lookup({**registry, name: dict(registry[name], resolution=registry["Note"]["resolution"])})
        registry["core.Bug"]["leaked"].append("hidden alternative")
        with self.assertRaises(ValueError):
            check_lookup(registry)

    def test_types(self):
        self.assertEqual(self.rows["list.type0"]["result"], ["note", "reply", "detail"])
        self.assertEqual(self.rows["list.exact"]["result"], ["note"])
        self.reject("list.type0", lambda x: arguments(x)["where"][0].update(match="exact"))
        self.reject("core.list.exact", lambda x: x["result"].append("reply"))
        self.reject("list.adhoc", lambda x: x["result"].append("drafts"))
        self.reject("list.text-property", lambda x: arguments(x)["where"][1].update(value=43))
        self.reject("list.before", lambda x: arguments(x)["where"].pop(0))
        self.reject("list.no-inclusive", lambda x: x.update(requests=self.rows["list.intrinsic-type"]["requests"]))
        self.reject("list.before", lambda x: x.update(requests=[]))
        arguments(self.rows["core.list.before"])["where"].reverse()
        check(self.rows)
        self.reject("list.reserved", lambda x: arguments(x).pop("limit"))
        self.reject("list.inherited", lambda x: arguments(x)["where"][1].update(value=1))
        for label in ("collision", "observed", "undeclared", "no-property", "no-type-test"):
            self.assertEqual(self.rows["list." + label]["requests"], [])

    def test_negation(self):
        for prefix in ("", "core."):
            key = prefix + "list.negate"
            self.assertEqual(arguments(self.rows[key])["where"], [
                {"kind": "not", "condition": {"kind": "compare", "op": "eq",
                                              "field": ["body", "count"], "value": 43}}])
            self.reject(key, lambda row: row["result"].remove("missing"))
            for profile in ("not-only", "compare-only", "intrinsic"):
                self.reject(key + "-" + profile,
                            lambda row: row.update(requests=self.rows[key]["requests"]))

    def test_matching(self):
        self.assertEqual(arguments(self.rows["list.and"]), arguments(self.rows["list.inline"]))
        self.assertEqual(arguments(self.rows["list.quoted"])["where"][0]["value"], "A and B")
        self.assertEqual(len(arguments(self.rows["core.list.combined"])["where"]), 3)
        self.reject("list.inline", lambda x: arguments(x)["where"].pop())
        hits = [r["id"] for r in population() if r["body"].get("count") == 43]
        self.assertEqual(self.rows["list.number"]["result"], hits)
        self.assertEqual([x["id"] for x in self.rows["list.project"]["result"]], hits[:1])
        self.reject("list.number", lambda x: arguments(x)["where"][0].update(value="43"))
        self.reject("list.bool", lambda x: arguments(x)["where"][0].update(value=1))
        self.reject("core.list.hint", lambda x: arguments(x)["where"].reverse())
        self.reject("list.repeated", lambda x: arguments(x)["where"].pop())
        self.reject("list.literal", lambda x: arguments(x)["where"][0].update(field=["body", "Case", "Key"]))
        self.reject("list.null", lambda x: x["result"].append("missing"))
        self.reject("list.number", lambda x: arguments(x).clear())
        self.reject("list.disabled", lambda x: x["requests"].append(dict(method="GET")))

    def test_selection(self):
        for cmd in ["show", "list", "core.show", "core.list"]:
            self.reject(cmd + ".comma", lambda row: arguments(row)["select"].update(include=["/body/a", "b"]))
            self.assertNotIn("select", arguments(self.rows[cmd + ".whole"]))
            self.assertEqual(arguments(self.rows[cmd + ".identity"])["select"], {"include": ["/id"]})
            self.assertEqual(arguments(self.rows[cmd + ".expand"])["select"]["expand"], ["owner", "author"])
            self.assertEqual(self.rows[cmd + ".removed0"]["requests"], [])
            self.reject(cmd + ".removed0", lambda x: x["requests"].append(dict(method="POST")))
            self.reject(cmd + ".refused", lambda x: x["requests"].append(dict(method="GET")))
            self.reject(cmd + ".identity", lambda x: x.update(result={}))
        self.assertEqual(self.rows["call.list.empty"]["argv"],
                         ["call", "actions/list", "--arg-json", 'select={"include":[]}'])
        for verb in ("list", "show"):
            self.assertEqual(self.rows["call." + verb + ".empty"]["result"],
                             self.rows[verb + ".identity"]["result"])
            self.assertEqual(arguments(self.rows["call." + verb + ".empty"])["select"], {"include": []})
            self.assertEqual(arguments(self.rows["call." + verb + ".fields"]), arguments(self.rows[verb + ".sugar"]))
            self.reject("call." + verb + ".whole", lambda x: arguments(x).pop("select"))
        self.assertEqual(self.rows["show.sugar"]["requests"][0]["method"], "GET")
        self.assertEqual(self.rows["core.show.sugar"]["requests"][0]["method"], "POST")
        self.assertEqual(self.rows["show.overlap"]["result"]["body"], {"title": "A"})

    def test_preview(self):
        for p in ("", "core."):
            preview = self.rows[p + "delete.guard0"]
            token = preview["result"]["affectedToken"]
            self.assertTrue(arguments(preview)["dryRun"])
            self.assertNotIn("affectedToken", self.rows[p + "delete.unguarded0"]["result"])
            self.assertEqual(arguments(self.rows[p + "delete.commit"])["ifAffected"], token)
            self.reject(p + "delete.commit", lambda x: arguments(x).update(ifAffected=token.lower()))
            self.reject(p + "delete.changed", lambda x: x["requests"].append(x["requests"][0]))
            self.reject(p + "delete.changed", lambda x: x.update(effects=["child"]))
            self.reject(p + "delete.guard0", lambda x: arguments(x).update(dryRun=1))
        check(cases(token="t%+ /="), token="t%+ /=")

    def test_help_profiles(self):
        matrix = help_cases()
        self.assertEqual(len(matrix), 12)
        reviews = {key: dict(argv=c["argv"], text=" ".join(c["topics"]),
                             excerpts={k: k for k in c["topics"]}) for key, c in matrix.items()}
        check_help(reviews)
        reviews["delete.guard"]["excerpts"]["preview first"] = "unsupported quote"
        with self.assertRaises(ValueError):
            check_help(reviews)
        del reviews["delete.guard"]["excerpts"]["preview first"]
        with self.assertRaises(ValueError):
            check_help(reviews)
        for p in ("", "core."):
            self.assertIn("actual preview token", matrix[p + "delete.guard"]["topics"])
            self.assertIn("no token", matrix[p + "delete.unguarded"]["topics"])
            self.assertIn("--where 'count = 43'", matrix[p + "list"]["topics"])


def arguments(row):
    return row["requests"][0]["arguments"]


if __name__ == "__main__":
    unittest.main()
