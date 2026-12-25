"""Offline contrasts for Model [core-recognition]."""
from dataclasses import dataclass, replace
import unittest


@dataclass(frozen=True)
class Definition:
    authority: str
    digest: str
    imports: tuple


CORE = Definition("urn:example:local:core", "content", (("model", "urn:model", "hash"),))
TRUST = {("service", "main"): (CORE, "actions/42"), ("service", "alt"): (CORE, "ops/9")}


def dispatch(service, mount, definition, members, descriptors, sent, *, trusted=TRUST):
    # Inputs represent one snapshot. Only trusted is provisioned independently.
    expected, verified_id = trusted.get((service, mount), (None, None))
    if expected is None or definition != expected:
        raise ValueError("unverified definition")
    address = members.get("update")
    if address != verified_id or descriptors.get(address) != (expected.authority, "update"):
        raise ValueError("unverified member")
    sent.append(address)


class Recognition(unittest.TestCase):
    def test_mounts_and_relocation(self):
        sent = []
        for mount, address in [("main", "actions/42"), ("alt", "ops/9")]:
            dispatch("service", mount, CORE, {"update": address},
                     {address: (CORE.authority, "update")}, sent)
        moved = {"new/1": (CORE.authority, "update")}
        with self.assertRaises(ValueError):
            dispatch("service", "main", CORE, {"update": "new/1"}, moved, sent)
        # Reverify the binding independently before using the new address.
        renewed = TRUST | {("service", "main"): (CORE, "new/1")}
        dispatch("service", "main", CORE, {"update": "new/1"}, moved, sent, trusted=renewed)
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
            # Both service inputs agree, but the address belongs to alt.
            dict(members={"update": "ops/9"}, descriptors={"ops/9": (CORE.authority, "update")}),
            dict(members={}), dict(members={"update": "moved"}),
            dict(descriptors={"actions/42": (other.authority, "update")}),
            dict(descriptors={"actions/42": (CORE.authority, "delete")}),
        ]:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                dispatch(**(good | patch), sent=sent)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
