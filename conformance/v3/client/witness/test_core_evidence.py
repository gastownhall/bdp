"""Synthetic controls for the opt-in Core CLI evidence checker."""

import json
import sys
import unittest
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "witness"

from .core_evidence import check, example, unique


class CoreEvidence(unittest.TestCase):
    def test_root_and_mount(self):
        for mount in ("", "/demo"):
            data = example(mount)
            self.assertIn("synthetic", check(data))
            cases = data["cases"]
            self.assertEqual(len(cases), 22)
            self.assertEqual([r["path"] for r in cases["show.mixed"]["requests"]], [
                mount + suffix for suffix in ("/item?revision=old%401", "/missing",
                                             "/item?revision=new", "/item?revision=absent",
                                             "/retired", "/item?revision=old%401")
            ])
            self.assertEqual(cases["delete.default"]["requests"], [
                dict(method="POST", path=mount + "/actions/delete/-/call", ifMatch=[],
                     arguments=dict(target=dict(id="item"), dryRun=True), status=200)
            ])
            for verb in ("update", "delete"):
                for variant in ("same", "current-stale", "stale-current"):
                    row = cases[verb + "." + variant]
                    self.assertEqual(row["argv"].count("--if-revision"), 2)
                    self.assertEqual((row["exit"], row["requests"], row["emitted"]), (1, [], []))
                    self.assertEqual(row["before"], row["after"])

    def test_independent_revisions_and_mixed_exit(self):
        data = example()
        row = data["cases"]["update.current"]
        row["after"]["rev"] = row["emitted"][0]["rev"] = "actual@42"
        data["cases"]["show.mixed"]["exit"] = 0
        self.assertIn("Mixed Show exit 0 for review", check(data))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            json.loads('{"ifRevision":"r0","ifRevision":"r1"}', object_pairs_hook=unique)
        for mutate in (
            lambda d: d["cases"].pop("show.flag"),
            lambda d: d["pins"].reverse(),
            lambda d: d["paths"].update(delete="/actions/-/delete"),
            lambda d: d.update(mount="/-"),
            lambda d: d["hints"]["delete"]["dryRun"].update(default=1),
            lambda d: d["hints"]["show"]["target"].pop("positional"),
            lambda d: d.update(source="verified"),
            lambda d: d.update(mount=""),
        ):
            data = example("/demo")
            mutate(data)
            with self.assertRaises(ValueError):
                check(data)

    def test_invalid_rows(self):
        for name, mutate in (
            ("show.pins", lambda r: r["requests"].pop()),
            ("show.mixed", lambda r: r["requests"].reverse()),
            ("show.mixed", lambda r: r["requests"][3].update(path="/demo/item")),
            ("show.mixed", lambda r: r["requests"][4].update(status=404)),
            ("show.mixed", lambda r: r["emitted"][1].update(problem=410)),
            ("show.mixed", lambda r: r["emitted"].pop()),
            ("show.retired", lambda r: r.update(exit=0)),
            ("echo", lambda r: r["requests"][0]["arguments"].update(target={"id": "item"})),
            ("update.current", lambda r: r["requests"].append(r["requests"][0])),
            ("delete.same", lambda r: r["requests"].append({})),
            ("update.stale-current", lambda r: r["argv"].pop()),
            ("delete.current-stale", lambda r: r.update(emitted=[dict(problem=412)])),
            ("update.same", lambda r: r.update(exit=4)),
            ("delete.default", lambda r: r["requests"][0]["arguments"].pop("dryRun")),
            ("delete.default", lambda r: r["requests"][0]["arguments"].update(scope=None)),
            ("delete.preview", lambda r: r["requests"][0]["arguments"].update(dryRun=False)),
            ("delete.omitted", lambda r: r["requests"][0]["arguments"].update(ifRevision="r1")),
            ("delete.current", lambda r: r["requests"][0].update(ifMatch=["r1"])),
            ("update.stale", lambda r: r["requests"][0]["arguments"].update(ifRevision="r1")),
            ("delete.stale", lambda r: r["requests"][0].update(status=200)),
            ("delete.stale", lambda r: r["after"].update(rev="r2")),
            ("delete.default", lambda r: r["after"].update(body={})),
            ("delete.omitted", lambda r: r.update(after=r["before"])),
            ("delete.current", lambda r: r["after"].update(rev="r1")),
            ("update.current", lambda r: r["after"].update(body=r["before"]["body"])),
            ("update.omitted", lambda r: r["after"].update(rev="r1")),
        ):
            with self.subTest(name=name, mutation=mutate.__code__.co_firstlineno):
                data = example("/demo")
                mutate(data["cases"][name])
                with self.assertRaises(ValueError):
                    check(data)


class OperandProbe(unittest.TestCase):
    def test_order_and_misses(self):
        from copy import deepcopy
        from .core_evidence import inventory
        from .operand_probe import ordered, VERSION

        for mount in ("/", "/v-bdp/"):
            expected = inventory(mount[:-1], example()["paths"], ["r6", "r7"])["show.mixed"]
            requests = []
            for request, response in zip(expected["requests"], expected["emitted"]):
                key, _, rev = request["path"].partition("?revision=")
                requests.append(dict(request, path=key, application=True, version=[VERSION],
                                     query={"revision": [rev]} if rev else {}, response=response))
            obs = dict(exit=4, stdout=json.dumps(expected["emitted"]), requests=requests)
            self.assertEqual(ordered(obs, mount, VERSION), [])
            for change in (
                lambda r: r["requests"].pop(),
                lambda r: r["requests"][0].update(query={"revision": ["r7"]}),
                lambda r: r["requests"][4].update(status=404),
                lambda r: r.update(stdout=json.dumps(expected["emitted"][::-1])),
            ):
                bad = deepcopy(obs)
                change(bad)
                self.assertTrue(ordered(bad, mount, VERSION))

    def test_operand_pairing(self):
        from .operand_probe import cases

        rows = {case.name: case for case in cases()}
        self.assertEqual(len(rows), 26)
        for verb in ("update", "delete"):
            for suffix, guards in (("slot", []), ("current", ["r7"]), ("stale", ["r6"]),
                                   ("same", ["r7", "r7"]), ("old-new", ["r6", "r7"]),
                                   ("new-old", ["r7", "r6"])):
                c = rows[verb + "." + suffix]
                self.assertEqual([c.argv[i + 1] for i, a in enumerate(c.argv) if a == "--if-revision"],
                                 guards)
                self.assertEqual(c.arguments.get("ifRevision"), guards[0] if len(guards) == 1 else None)
                self.assertEqual((bool(c.target), c.status), (len(guards) < 2, 412 if suffix == "stale" else 200))
                self.assertEqual(c.exit, 1 if len(guards) == 2 else 4 if suffix == "stale" else 0)
        self.assertIs(rows["delete.slot"].arguments["dryRun"], True)
        self.assertIs(rows["delete.preview"].arguments["dryRun"], True)
        self.assertIs(rows["delete.commit"].arguments["dryRun"], False)
        self.assertEqual(rows["delete.no-consent"].status, 409)


if __name__ == "__main__":
    unittest.main()
