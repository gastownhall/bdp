"""Finite distribution examples, independent of any producer or service."""
import json
import unittest


def fold_flag(entries):
    # Authoring contrast only. Reject duplicate slots before building a map.
    keys = {key for key, _ in entries}
    if {"extern.cli", "extern.cli.flag"} <= keys:
        raise ValueError("competing flag")
    return dict(entries)


def checked(site, data):
    for key, value in data.items():
        if key == "bdp.cli.paths":
            raise ValueError("installation only")
        if key == "extern.bdp.unique" and (site != "relationship" or type(value) is not bool):
            raise ValueError("relationship Boolean required")
        if key == "extern.cli":
            # The fixture exercises only an explicit parameter flag.
            if site != "parameter" or not isinstance(value, dict) or set(value) != {"flag"}:
                raise ValueError("flag hint expected")
            if not isinstance(value["flag"], str) or not value["flag"]:
                raise ValueError("flag must be text")
    return json.loads(json.dumps(data))


def reflect(field, beads, *, endpoint=False):
    if "to" in field or "enforce" in field and (endpoint or field["type"] != "core.ref"):
        raise ValueError("invalid declaration")
    enforce = field.get("enforce", False)
    if type(enforce) is not bool:
        raise ValueError("invalid flag")
    result = {"kind": "ref"}
    if endpoint or enforce:
        arg, = field["arguments"]
        if arg["type"] not in beads:
            raise ValueError("unknown bead")
        result["to"] = beads[arg["type"]]
    return result


class Distribution(unittest.TestCase):
    def test_competing_spellings(self):
        pair = [("extern.cli", {"flag": "meta"}), ("extern.cli.flag", "other")]
        for entries in (pair, pair[::-1]):
            with self.assertRaisesRegex(ValueError, "competing flag"):
                fold_flag(entries)

    def test_sites(self):
        data = {"extern.cli": {"flag": "meta"},
                "extern.vendor": {"bdp.cli.paths": [None, 0, False, {}, []]}}
        out = checked("parameter", data)
        self.assertEqual(json.dumps(out), json.dumps(data))
        self.assertEqual(out["extern.cli"].get("flag", "metadata"), "meta")
        self.assertFalse(checked("relationship", {"extern.bdp.unique": False})["extern.bdp.unique"])
        for site, bad in [("operation", {"bdp.cli.paths": []}),
                          ("relationship", {"extern.bdp.unique": 1}),
                          ("parameter", {"extern.bdp.unique": True}),
                          ("parameter", {"extern.cli": {"flag": False}}),
                          ("operation", {"extern.cli": {"flag": "meta"}})]:
            with self.assertRaises(ValueError):
                checked(site, bad)

    def test_targets(self):
        target = {"authority": "urn:example:i", "memberName": "Issue"}
        beads = {"issue.Issue": target}
        ref = {"type": "core.ref", "arguments": [{"type": "issue.Issue"}]}
        for enforced, managed in [(False, False), (True, False), (True, True)]:
            source = ref | ({"enforce": True} if enforced and not managed else {})
            field = json.loads(json.dumps(source))
            schema = reflect(field, beads, endpoint=managed)
            self.assertEqual(field, source)
            self.assertEqual(schema.get("to"), target if enforced else None)
            for actual in [target, target | {"authority": "urn:other"}]:
                accepts = "to" not in schema or schema["to"] == actual
                self.assertEqual(accepts, actual == target or not enforced)
            family = {"authority": "urn:example:tree", "memberName": "Parent"}
            occurrence = ({"kind": "link", "compact": True, "relationship": family}
                          if managed else schema)
            policy = {("urn:example:tree", "Parent"): "restrict"}
            link = json.loads(json.dumps(occurrence)).get("relationship", {})
            restriction = policy.get((link.get("authority"), link.get("memberName")))
            self.assertEqual(restriction, "restrict" if managed else None)
        for patch in [{"to": target}, {"enforce": 1}, {"enforce": True, "arguments": []},
                      {"enforce": True, "arguments": [{"type": "string"}]},
                      {"enforce": True, "arguments": [{"type": "missing.Issue"}]}]:
            with self.assertRaises(ValueError):
                reflect(ref | patch, beads)
        with self.assertRaises(ValueError):
            reflect(ref | {"enforce": False}, beads, endpoint=True)


if __name__ == "__main__":
    unittest.main()
