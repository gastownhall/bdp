"""Offline identity slices of an installed List fixture. All other checks pass."""
from copy import deepcopy
from itertools import product
import unittest

from jsonschema import FormatChecker


FORMATS = FormatChecker()
ROOT = "https://example.org/"
MOUNT = ROOT + "stores/alpha/"
IDS = {
    "Package": "sys/packages/core",
    "PackageDefinition": "definitions/core",
    "Type": "types/Note",
    "Operation": "actions/list",
}
LINKED = ("Package", "Type", "Operation")


def fixture(versioned=True):
    rows = {kind: {"id": {"id": value}, "body": {}} for kind, value in IDS.items()}
    if versioned:
        for row in rows.values():
            row["id"]["rev"] = "r1"
    for kind in LINKED:
        rows[kind]["body"]["definition"] = rows["PackageDefinition"]["id"].copy()
    rows["Package"]["body"]["members"] = {
        "Note": {"id": IDS["Type"]}, "list": {"id": IDS["Operation"]},
    }
    return {"inventory": rows, "point": deepcopy(rows)}


def resolve(ref, mount, path, allowed=("id", "scope", "rev")):
    if not isinstance(ref, dict):
        raise ValueError(f"{path}: expected object")
    for key in ref:
        if key not in allowed:
            raise ValueError(f"{path}.{key}: unexpected field")
        if key == "scope" and ref[key] is None:
            continue
        if not isinstance(ref[key], str):
            raise ValueError(f"{path}.{key}: expected string")
    if not ref.get("id"):
        raise ValueError(f"{path}.id: missing ID")
    scope = ref.get("scope")
    if scope not in (None, "uri") and not FORMATS.conforms(scope, "uri"):
        raise ValueError(f"{path}.scope: invalid URI")
    return (mount if scope is None else scope, ref["id"], ref.get("rev"))


def list_once(mount, reads, send):
    """Only the installed Call is offered in this profile."""
    inventory = {}
    for phase in ("inventory", "point"):
        rows = reads[phase]
        current = {}
        for kind, expected in IDS.items():
            path = f"{phase}.{kind}.id"
            identity = resolve(rows[kind]["id"], mount, path)
            if identity[0] != mount:
                raise ValueError(f"{path}.scope: foreign mount")
            if identity[1] != expected:
                raise ValueError(f"{path}.id: wrong ID")
            if phase == "point" and identity != inventory[kind]:
                raise ValueError(f"{path}.rev: revision mismatch")
            current[kind] = identity
        if phase == "inventory":
            inventory = current
        for kind in LINKED:
            path = f"{phase}.{kind}.body.definition"
            link = resolve(rows[kind]["body"].get("definition"), mount, path, ("id", "rev"))
            if link != current["PackageDefinition"]:
                raise ValueError(f"{path}: wrong definition ID or pin")
        for name, kind in (("Note", "Type"), ("list", "Operation")):
            path = f"{phase}.Package.body.members.{name}"
            placement = rows["Package"]["body"]["members"].get(name)
            if resolve(placement, mount, path, ("id",))[1] != current[kind][1]:
                raise ValueError(f"{path}.id: wrong placement")
    return send("POST", mount + inventory["Operation"][1] + "/-/call", {"arguments": {}})


class Scope(unittest.TestCase):
    def test_pairs(self):
        for mount, versioned, kind, phases, scope_form in product(
            (ROOT, MOUNT), (False, True), IDS,
            [(), ("inventory",), ("point",), ("inventory", "point")], ("local", "null")
        ):
            reads = fixture(versioned)
            for phase in phases:
                reads[phase][kind]["id"]["scope"] = mount if scope_form == "local" else None
            sent = []

            def send(*args):
                sent.append(args)
                return ["note/1"]

            with self.subTest(mount=mount, kind=kind, phases=phases, form=scope_form):
                self.assertEqual(list_once(mount, reads, send), ["note/1"])
                self.assertEqual(sent, [("POST", mount + "actions/list/-/call", {"arguments": {}})])

    def test_invalid_discovery(self):
        for mount, phase in product((ROOT, MOUNT), ("inventory", "point")):
            def reject(kind, fields, value, reason, versioned=True):
                reads = fixture(versioned)
                row = reads[phase][kind]
                for field in fields[:-1]:
                    row = row[field]
                if value is ...:
                    del row[fields[-1]]
                else:
                    row[fields[-1]] = value
                with self.assertRaises(ValueError) as caught:
                    list_once(mount, reads, lambda *args: self.fail(f"unexpected send {args}"))
                message = str(caught.exception)
                self.assertIn(".".join((phase, kind, *fields[:-1])), message)
                self.assertIn(reason, message)

            other = ROOT if mount == MOUNT else MOUNT
            for kind in IDS:
                for foreign in (other, "https://foreign.example/", "uri"):
                    reject(kind, ("id", "scope"), foreign, "foreign mount")
                for bad in ("", "relative", "https://bad scope/"):
                    reject(kind, ("id", "scope"), bad, "invalid URI")
                reject(kind, ("id", "scope"), 0, "expected string")
                reject(kind, ("id", "extra"), None, "unexpected field")
                reject(kind, ("id", "id"), None, "expected string")
                reject(kind, ("id", "id"), "other", "wrong ID")
                reject(kind, ("id", "rev"), None, "expected string")
                if phase == "point":
                    for pin in ("r2", ...):
                        reject(kind, ("id", "rev"), pin, "revision mismatch")
                    reject(kind, ("id", "rev"), "r1", "revision mismatch", False)
            for kind in LINKED:
                for scope in (mount, None, other):
                    reject(kind, ("body", "definition", "scope"), scope, "unexpected field")
                for pin in ("r2", ...):
                    reject(kind, ("body", "definition", "rev"), pin, "wrong definition")
                reject(kind, ("body", "definition", "rev"), "r1", "wrong definition", False)
                reject(kind, ("body", "definition", "id"), "other", "wrong definition")
            for field, value in (("scope", None), ("scope", mount), ("rev", "r1"), ("extra", 0)):
                reject("Package", ("body", "members", "list", field), value, "unexpected field")

    def test_foreign_reference(self):
        self.assertEqual(resolve({"id": "a", "scope": ROOT}, MOUNT, "ref"), (ROOT, "a", None))


if __name__ == "__main__":
    unittest.main()
