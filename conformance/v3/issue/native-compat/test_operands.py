"""Synthetic mutation tests only. No client qualification."""

import copy
import unittest

from operands import A, B, CASES, REFS, grade


def fixture():
    rows = {}
    for name, command in CASES.items():
        before = {i: dict(ready=True, edges=[], status="open") for i in (A, B)}
        after = copy.deepcopy(before)
        native = dict(argv=command.split() + ["--json"], exit=0, before=before,
                      after=after, json={"ok": True})
        if name == "guard":
            native.update(exit=4, json={"error": "stale"})
        elif name in ("cycles", "tracks"):
            before[A]["edges"] = [["tracks", B]]
            before[B].update(edges=[["blocks", A]], ready=False)
            native["after"] = after = copy.deepcopy(before)
            native["cycles"] = [] if name == "cycles" else [[A, B]]
            native["json"] = {"cycles": native["cycles"]}
        elif name in ("close", "partial"):
            after[A]["status"] = "closed"
            if name == "close":
                after[B]["status"] = "closed"
            else:
                native["exit"] = 1
        elif name in ("relate", "unrelate"):
            linked = after if name == "relate" else before
            linked[A]["edges"] = [["relates-to", B]]
            linked[B]["edges"] = [["relates-to", A]]
        else:
            blocked = before if name == "remove" else after
            blocked[B].update(edges=[["blocks", A]], ready=False)
        changed = [i for i in before if before[i] != after[i]]
        native["commits"] = [changed] if changed else []
        request = dict(method="POST", id="fixture/" + name, arguments={"source": B})
        rows[name] = dict(native=native, expected_request=request,
                          projected=dict(copy.deepcopy(native), requests=[copy.deepcopy(request)]))
    for name, (command, requests) in REFS.items():
        rows[name] = dict(argv=command.split(), requests=copy.deepcopy(requests),
                          exit=0 if requests else 1, commits=[], before={}, after={})
    return rows


class Tests(unittest.TestCase):
    def test_complete(self):
        self.assertEqual(list(grade(fixture()).values()).count("match"), 10)

    def test_mutations(self):
        for case, path, value in [
            ("guard", ["projected", "commits"], [[A]]),
            ("pins", ["requests", 0, 2], None),
            ("suffix", ["requests", 0, 2], "r1"),
            ("pins", ["requests"], REFS["pins"][1][:2]),
            ("pinned-write", ["requests"], [["POST", "delete"]]),
            ("reserved", ["exit"], 0),
            ("blocks", ["projected", "after", B, "ready"], True),
            ("add", ["projected", "requests", 0, "arguments", "source"], A),
            ("remove", ["projected", "argv", 1], "remove"),
            ("relate", ["projected", "after", A, "edges"], []),
            ("unrelate", ["projected", "requests", 0, "id"], "fixture/relate"),
            ("tracks", ["projected", "argv"], ["dep", "cycles", "--json"]),
            ("tracks", ["projected", "cycles"], []),
            ("close", ["projected", "commits"], [[A], [B]]),
            ("close", ["projected", "json", "ok"], 1),
            ("partial", ["projected", "after", B, "status"], "closed"),
            ("partial", ["projected", "exit"], 0),
        ]:
            with self.subTest(case=case, path=path):
                data = fixture()
                obj = data[case]
                for key in path[:-1]:
                    obj = obj[key]
                obj[path[-1]] = value
                with self.assertRaises(ValueError):
                    grade(data)

    def test_matching_wrong_partial_exit(self):
        for code in (0, 4, 5):
            with self.subTest(code=code):
                data = fixture()
                for side in ("native", "projected"):
                    data["partial"][side]["exit"] = code
                with self.assertRaisesRegex(ValueError, "native exit 1"):
                    grade(data)

    def test_unavailable(self):
        data = fixture()
        side = data["close"]["projected"]
        side.update(unavailable=True, requests=[], exit=3, after=side["before"], commits=[])
        self.assertEqual(grade(data)["close"], "unavailable")
        side["requests"].append(data["close"]["expected_request"])
        with self.assertRaises(ValueError):
            grade(data)

    def test_split_and_missing(self):
        data = fixture()
        calls = data["close"]["projected"]["requests"]
        calls.extend(calls)
        with self.assertRaises(ValueError):
            grade(data)
        del data["close"]
        with self.assertRaises(ValueError):
            grade(data)


if __name__ == "__main__":
    unittest.main()
