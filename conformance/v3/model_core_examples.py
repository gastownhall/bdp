"""Offline contrasts for Model [core-recognition]."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Definition:
    authority: str
    digest: str
    imports: tuple


CORE = Definition("urn:example:local:core", "content", (("model", "urn:model", "hash"),))
TRUST = {("service", "main"): CORE, ("service", "alt"): CORE}


def dispatch(service, mount, definition, members, descriptors, sent):
    # Inputs represent one snapshot. Only TRUST is provisioned independently.
    expected = TRUST.get((service, mount))
    if expected is None or definition != expected:
        raise ValueError("unverified definition")
    address = members.get("update")
    if not address or descriptors.get(address) != (expected.authority, "update"):
        raise ValueError("unverified member")
    sent.append(address)


class Recognition(unittest.TestCase):
    def test_mounts_and_relocation(self):
        sent = []
        for mount, address in [("main", "actions/42"), ("alt", "ops/9"), ("main", "new/1")]:
            dispatch("service", mount, CORE, {"update": address},
                     {address: (CORE.authority, "update")}, sent)
        self.assertEqual(sent, ["actions/42", "ops/9", "new/1"])

    def test_refuse_before_invocation(self):
        sent = []
        good = dict(service="service", mount="main", definition=CORE,
                    members={"update": "actions/42"},
                    descriptors={"actions/42": (CORE.authority, "update")})
        other = replace(CORE, authority="urn:other")
        for patch in [
            dict(service="other"), dict(mount="unknown"),
            dict(definition=other, descriptors={"actions/42": (other.authority, "update")}),
            dict(definition=replace(CORE, digest="changed")),
            dict(definition=replace(CORE, imports=(("model", "urn:model", "changed"),))),
            dict(members={}), dict(members={"update": "moved"}),
            dict(descriptors={"actions/42": (other.authority, "update")}),
            dict(descriptors={"actions/42": (CORE.authority, "delete")}),
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                dispatch(**(good | patch), sent=sent)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
