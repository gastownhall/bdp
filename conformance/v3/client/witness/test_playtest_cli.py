"""Offline caller attribution observations for POST Call."""
import json
import re
import unittest


def require(ok, field):
    if not ok:
        raise ValueError(field)


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (tuple, list)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


PRINCIPAL = "urn:example:person:alex"
ACTOR = "operator"


def attribution(route, flags, metadata, bootstrap, dispatch, exit_code, *,
                write=False, defaults=(), refused=False, effects=()):
    """Compare valid field values and flag combinations with decoded observations on the requested route."""
    require(all(meta == {} and prov is None for meta, prov in bootstrap), "bootstrap")
    invalid = bool(set(flags) - {"actor", "actor-id", "provenance"})
    invalid |= "provenance" in flags and len(flags) != 1
    invalid |= bool(flags) and route != "POST Call"
    if invalid:
        require(exit_code == 1 and not dispatch, "local refusal")
        return
    value = None
    if "provenance" in flags:
        value = json.loads(flags["provenance"])
    elif flags:
        person = {}
        if "actor" in flags:
            person["displayName"] = flags["actor"]
        if "actor-id" in flags:
            person["id"] = flags["actor-id"]
        value = {"principals": [person]}
    elif write and route == "POST Call":
        name = next((item for item in defaults if item), None)
        if name:
            value = {"principals": [{"displayName": name}]}
    if refused:
        require(not effects, "effects")
    method = "GET" if route == "GET" else "POST"
    require(exit_code == (4 if refused else 0) and same(dispatch, [(method, metadata, value)]), "attribution")


class Cli(unittest.TestCase):
    def test_caller(self):
        meta = {"attribution": "independent", "nested": [0, False]}
        full = {"principals": [{"displayName": ACTOR, "roles": ["author"]},
                               {"id": PRINCIPAL}], "metadata": {}, "message": ""}
        for flags, prov in [
            ({"actor": ACTOR}, {"principals": [{"displayName": ACTOR}]}),
            ({"actor-id": PRINCIPAL}, {"principals": [{"id": PRINCIPAL}]}),
            ({"actor": ACTOR, "actor-id": PRINCIPAL},
             {"principals": [{"displayName": ACTOR, "id": PRINCIPAL}]}),
            ({"provenance": json.dumps(full)}, full),
            ({"provenance": "{}"}, {}),
            ({"provenance": '{"principals":[]}'}, {"principals": []}),
        ]:
            args = ("POST Call", flags, meta, [({}, None)])
            call = [("POST", meta, prov)]
            attribution(*args, call, 0, write=True, defaults=("ignored",))
            with self.assertRaisesRegex(ValueError, "bootstrap"):
                attribution(*args[:3], [({}, prov)], call, 0)
            for bad in (call * 2, [("POST", meta, None)], [("POST", {}, prov)]):
                with self.assertRaises(ValueError):
                    attribution(*args, bad, 0)
            for route in ("GET", "raw Import"):
                attribution(route, flags, meta, [], [], 1)

    def test_conflicts(self):
        for flag in ("actor", "actor-id", "actor-roles", "principals", "principal"):
            args = ("POST Call", {"provenance": "{}", flag: ACTOR}, {}, [])
            attribution(*args, [], 1)
            with self.assertRaises(ValueError):
                attribution(*args, [("POST", {}, {})], 0)

    def test_defaults(self):
        for defaults, name in [(("a", "b", "c"), "a"), (("", "b", "c"), "b"),
                               ((None, "", "c"), "c"), ((), None)]:
            claim = {"principals": [{"displayName": name}]} if name else None
            for route, method, write in [("POST Call", "POST", True),
                                         ("POST Call", "POST", False), ("GET", "GET", False)]:
                expected = claim if write else None
                args = (route, {}, {}, [({}, None)])
                attribution(*args, [(method, {}, expected)], 0, write=write, defaults=defaults)
                with self.assertRaises(ValueError):
                    attribution(*args, [(method, {}, None if expected else {})], 0,
                                write=write, defaults=defaults)

    def test_refusal(self):
        args = ("POST Call", {"actor": ACTOR}, {}, [])
        call = [("POST", {}, {"principals": [{"displayName": ACTOR}]})]
        attribution(*args, call, 4, refused=True)
        for attempts, effects in [(call + [("POST", {}, None)], ()), (call, ("write",)), ([], ())]:
            with self.assertRaises(ValueError):
                attribution(*args, attempts, 4, refused=True, effects=effects)

    def test_help(self):
        def review(text, applicable):
            options = set(re.findall(r"--[a-z-]+", text))
            flags = {"--actor", "--actor-id", "--provenance"}
            if options.intersection({"--principal", "--principals", "--actor-roles"}):
                return False
            if not applicable:
                return not flags.intersection(options)
            return flags <= options and "POST Call" in text and "does not authenticate" in text

        help_text = ("--actor NAME --actor-id URI or --provenance JSON on POST Call. "
                     "Attribution does not authenticate. Example: bdp --actor A create Note")
        self.assertTrue(review(help_text, True))
        self.assertTrue(review("connect --clear", False))
        self.assertFalse(review(help_text, False))
        self.assertFalse(review(help_text.replace("--actor-id URI", ""), True))
        self.assertFalse(review(help_text + " --actor-roles", True))


if __name__ == "__main__":
    unittest.main()
