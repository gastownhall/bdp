"""Offline ruling 51 example. No network, Git refs or real publication pins."""
import hashlib
import json
import unittest
from copy import deepcopy

# Proposed layout for a fictional release, reserved before rendering.
TAG = "example-only-v1.2.3"
VERSION = "1.2.3"
PATHS = {name: f"example-generated/{name}.package.md" for name in ("base", "child")}
ROOT = f"https://github.com/gastownhall/bdp/blob/{TAG}/"
AUTHORITY = {name: ROOT + path for name, path in PATHS.items()}
IMPORTS = {"base": {}, "child": {"base": {"authority": AUTHORITY["base"], "version": VERSION}}}


def generate(name, **changes):
    header = dict(package=name, version=VERSION, authority=AUTHORITY[name],
                  imports=IMPORTS[name])
    header.update(changes)
    return f"---\n{json.dumps(header, sort_keys=True)}\n---\n# Example {name}\n".encode()


def verify(record, observation, blobs):
    if observation["protected"] is not True or observation["ref"] != "refs/tags/" + TAG:
        raise ValueError("unprotected or wrong ref")
    if (observation["object"], observation["peeled"]) != record["target"]:
        raise ValueError("moved ref")
    for name, path in PATHS.items():
        raw = blobs.get((observation["peeled"], path))
        if not raw:
            raise ValueError("missing document")
        prefix, header, _ = raw.split(b"---\n", 2)
        if prefix:
            raise ValueError("wrong document")
        data = json.loads(header)
        if data["package"] != name or data["authority"] != AUTHORITY[name]:
            raise ValueError("wrong document")
        if data["version"] != VERSION:
            raise ValueError("wrong version")
        if data["imports"] != IMPORTS[name]:
            raise ValueError("wrong association")
        if hashlib.sha256(raw).hexdigest() != record["digests"][path]:
            raise ValueError("changed bytes")


class Publication(unittest.TestCase):
    def setUp(self):
        # Simulate independently retained generation and later offline retrieval.
        generated = {path: generate(name) for name, path in PATHS.items()}
        self.record = dict(target=("a" * 40, "b" * 40), digests={
            path: hashlib.sha256(raw).hexdigest() for path, raw in generated.items()})
        self.ref = dict(ref="refs/tags/" + TAG, protected=True,
                        object="a" * 40, peeled="b" * 40)
        self.copy = {("b" * 40, path): raw for path, raw in generated.items()}
        self.key = ("b" * 40, PATHS["child"])

    def test_offline_copy(self):
        verify(self.record, self.ref, deepcopy(self.copy))

    def test_wrong_document_or_closure(self):
        for reason, raw in [
            ("wrong document", generate("base")),
            ("wrong document", generate("child", authority=ROOT + "child.lumen.md")),
            ("wrong version", generate("child", version="1.2.4")),
            ("wrong association", generate("child", imports={
                "base": {"authority": AUTHORITY["child"], "version": VERSION}})),
            ("changed bytes", self.copy[self.key] + b"extra prose"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify(self.record, self.ref, {**self.copy, self.key: raw})
        base = ("b" * 40, PATHS["base"])
        with self.assertRaisesRegex(ValueError, "changed bytes"):
            verify(self.record, self.ref, {**self.copy, base: self.copy[base] + b"!"})
        with self.assertRaisesRegex(ValueError, "missing document"):
            verify(self.record, self.ref, {self.key: self.copy[self.key]})

    def test_ref_identity_even_with_identical_bytes(self):
        duplicate = {("c" * 40, path): raw for (_, path), raw in self.copy.items()}
        for change in (dict(object="d" * 40), dict(peeled="c" * 40),
                       dict(ref="refs/heads/" + TAG), dict(protected=False)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "ref"):
                verify(self.record, {**self.ref, **change}, {**self.copy, **duplicate})


if __name__ == "__main__":
    unittest.main()
