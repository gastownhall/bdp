"""Offline receipt checks for CLI writer attribution. No product or network."""
import unittest


def accept(provenance, explicit, write, env, method, calls, bootstrap, refused, base, route, stale, before, after):
    if type(provenance) is not bool or type(refused) is not bool:
        return False
    if [r.get("path") for r in bootstrap] != [base, base + "-/capabilities"]:
        return False
    if (refused or not write) and before != after:
        return False
    if any("provenance" in read for read in bootstrap):
        return False
    if explicit is not None and not provenance:
        return refused and calls == []
    if refused != stale or len(calls) != 1:
        return False
    if calls[0].get("target") != (base, route, method) or method not in ("POST", "GET"):
        return False
    if write and method != "POST":
        return False
    if explicit is not None and method != "POST":
        return False
    expected = explicit
    if expected is None and write and provenance and method == "POST":
        name = next((env.get(k) for k in ("BEADS_ACTOR", "git.user.name", "USER") if env.get(k)), None)
        if name:
            expected = {"principals": [{"displayName": name}]}
    return ("provenance" not in calls[0] if expected is None
            else calls[0].get("provenance") == expected)


class Attribution(unittest.TestCase):
    def test_unsupported(self):
        for base in ("/", "/v-bdp/"):
            reads = [{"path": base}, {"path": base + "-/capabilities"}]
            for attempts in ([], [{"target": (base, "create", "POST")}]):
                self.assertEqual(accept(False, {}, True, {}, "POST", attempts, reads, True,
                                        base, "create", False, 0, 0), not attempts)

    def test_receipts(self):
        for base in ("/", "/v-bdp/"):
            for route in ("create", "survey publish", "call actions/read"):
                write = route != "call actions/read"
                with self.subTest(base=base, route=route):
                    env = {"BEADS_ACTOR": "Ada", "git.user.name": "Bob", "USER": "Cyd"}
                    boot = [{"path": base}, {"path": base + "-/capabilities"}]
                    def ok(support, explicit, calls, method="POST", reads=boot, refused=False,
                           stale=False, after=0):
                        calls = [{"target": (base, route, method), **c} for c in calls]
                        return accept(support, explicit, write, env, method, calls, reads, refused,
                                      base, route, stale, 0, after)
                    for label in ("Ada", "Bob", "Cyd"):
                        body = {"provenance": {"principals": [{"displayName": label}]}}
                        self.assertTrue(ok(False, None, [{}]))
                        self.assertFalse(ok(False, None, [body]))
                        self.assertTrue(ok(True, None, [body if write else {}]))
                        self.assertFalse(ok(True, None, [{} if write else body]))
                        self.assertFalse(ok(True, None, [body, {}]))
                        env.pop(next(iter(env)))
                    self.assertTrue(ok(True, None, [{}]))
                    env["BEADS_ACTOR"] = "Ada"
                    for explicit in ({}, {"principals": [{"id": "urn:example:writer"}]},
                                     {"principals": [{"displayName": "Zoe"}]}):
                        req = {"provenance": explicit}
                        self.assertTrue(ok(False, explicit, [], refused=True))
                        self.assertFalse(ok(False, explicit, []))
                        self.assertFalse(ok(False, explicit, [req], refused=True))
                        self.assertFalse(ok(None, explicit, [], refused=True))
                        self.assertFalse(ok(True, explicit, [req, {}], refused=True))
                        self.assertFalse(ok(False, explicit, [{}]))
                        self.assertFalse(ok(False, explicit, [req]))
                        self.assertTrue(ok(True, explicit, [req]))
                        self.assertFalse(ok(True, explicit, [req], refused=True))
                        self.assertTrue(ok(True, explicit, [req], refused=True, stale=True))
                        self.assertFalse(ok(True, explicit, [req], refused=True, stale=True, after=1))
                        for target in (("/wrong/", route, "POST"), (base, "other", "POST"),
                                       (base, route, "GET")):
                            self.assertFalse(ok(True, explicit, [dict(req, target=target)]))
                        if not write:
                            self.assertTrue(ok(True, None, [{}], "GET"))
                            self.assertFalse(ok(True, explicit, [req], after=1))
                        self.assertFalse(ok(True, explicit, [req], "GET"))
                        self.assertFalse(ok(True, explicit, [req], reads=[req]))
                        self.assertFalse(ok(True, explicit, [req, {}]))


if __name__ == "__main__":
    unittest.main()
