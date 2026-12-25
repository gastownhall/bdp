"""Executable Model examples. Run with python3 docs/design/basis/model_checks.py."""

import unittest


def resolve(uri, trusted, installed, offline, retrieve=None):
    # Each fixture value includes definition bytes and transitive import pins.
    if uri not in trusted:
        raise ValueError("untrusted authority")
    if uri in installed and installed[uri] != trusted[uri]:
        raise ValueError("conflicting installation")
    candidate = offline.get(uri, installed.get(uri))
    if candidate is None and retrieve is not None and uri.startswith("https://"):
        candidate = retrieve(uri)
    if candidate is None or candidate != trusted[uri]:
        raise ValueError("unverified definition or imports")
    return candidate


class Resolution(unittest.TestCase):
    def test_fresh_and_protected(self):
        a, b = ("urn:example:a", "Bug"), ("urn:example:b", "Bug")
        installed = {"first": a, "mirror": a}

        def fresh(name, authority=None):
            # Bare suffixes only. No installed ID or binding prefix in these inputs.
            matches = {pair for pair in installed.values()
                       if (pair == (authority, name) if authority is not None
                           else pair[1].split("/")[-1] == name)}
            if len(matches) != 1:
                raise ValueError("missing or ambiguous")
            return matches.pop()

        journal = {}

        def bind_request(key, name):
            if key in journal:
                original, identity = journal[key]
                if original != name:
                    raise ValueError("different input")
                return identity
            identity = fresh(name)
            journal[key] = name, identity
            return identity

        self.assertEqual(bind_request("request-1", "Bug"), a)
        installed["second"] = b
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            fresh("Bug")
        self.assertEqual(fresh("Bug", a[0]), a)
        self.assertEqual(fresh("Bug", b[0]), b)
        del installed["first"], installed["mirror"]
        self.assertEqual(bind_request("request-2", "Bug"), b)
        with self.assertRaisesRegex(ValueError, "missing"):
            fresh("Bug", a[0])
        self.assertEqual(bind_request("request-1", "Bug"), a)
        with self.assertRaisesRegex(ValueError, "different input"):
            bind_request("request-1", "Task")

    def test_consuming_recursion(self):
        # Fixture reader for the zero-argument record, array and alias subset.
        local, foreign = "urn:example:local", "urn:example:foreign"
        operation = {"signature": {"success": {
            "kind": "type-ref", "id": {"authority": local, "memberName": "Node"}}}}
        definitions = {
            local: {"imports": {"lib": {"authority": foreign, "version": "1.0.0"}},
                    "beadSchemas": {
                        "Node": {"properties": {
                            "label": {"type": "lib.Label"},
                            "children": {"type": "array", "items": {"type": "Node"}}}},
                        "Label": {"type": "number"}}},
            foreign: {"beadSchemas": {"Label": {"type": "string"}}},
        }

        def bind():
            # Allocate before visiting children. Only a field or element
            # consumes input. A chain of aliases alone cannot close a cycle.
            readers = {}

            def compile_type(owner, spec, aliases=()):
                kind = spec["type"]
                if kind in ("string", "number"):
                    return lambda value: type(value) in ((str,) if kind == "string" else (float, int))
                if kind == "array":
                    element = compile_type(owner, spec["items"])
                    return lambda value: isinstance(value, list) and all(map(element, value))
                alias, _, name = kind.rpartition(".")
                if alias:
                    owner = definitions[owner]["imports"][alias]["authority"]
                key = owner, name
                if key in aliases:
                    raise ValueError("non-consuming alias cycle")
                declaration = definitions[owner]["beadSchemas"].get(name)
                if declaration is None:
                    raise ValueError("unresolved type")
                if "properties" not in declaration:
                    return compile_type(owner, declaration, (*aliases, key))
                if key not in readers:
                    readers[key] = None
                    fields = {k: compile_type(owner, field)
                              for k, field in declaration["properties"].items()}
                    readers[key] = lambda value: (
                        isinstance(value, dict) and value.keys() == fields.keys()
                        and all(test(value[k]) for k, test in fields.items()))
                return lambda value: readers[key](value)

            identity = operation["signature"]["success"]["id"]
            return compile_type(identity["authority"], {"type": identity["memberName"]})

        accepts = bind()
        leaf = {"label": "leaf", "children": []}
        tree = {"label": "root", "children": [{"label": "child", "children": [leaf]}]}
        self.assertTrue(accepts(tree))
        leaf["label"] = 7
        self.assertFalse(accepts(tree))
        imported = definitions[foreign]["beadSchemas"]
        del imported["Label"]
        with self.assertRaisesRegex(ValueError, "unresolved"):
            bind()
        imported.update(Label={"type": "Other"}, Other={"type": "Label"})
        with self.assertRaisesRegex(ValueError, "non-consuming"):
            bind()


class Authority(unittest.TestCase):
    def test_definition_visibility(self):
        definition = b'{"operations":{"A":{},"B":{}}}'
        bindings = {"A": "actions/42", "B": "private/17"}
        before = bindings.copy()

        def read(visible, invocable, *, imports_visible=True, definition_visible=False):
            return (definition if visible or definition_visible else None,
                    bindings.copy() if imports_visible and bindings.keys() <= visible else None,
                    {name: bindings[name] for name in visible},
                    "B" in invocable)

        admin = read({"A", "B"}, {"A", "B"})
        limited = read({"A"}, {"A"})
        self.assertEqual(admin, (definition, before, before, True))
        self.assertEqual(limited, (admin[0], None, {"A": "actions/42"}, False))
        self.assertNotIn(b"private/17", limited[0])
        self.assertEqual(read({"B"}, set()), (definition, None, {"B": "private/17"}, False))
        self.assertEqual(read({"A", "B"}, set(), imports_visible=False),
                         (definition, None, before, False))
        self.assertEqual(read(set(), set(), definition_visible=True), (definition, None, {}, False))
        self.assertEqual(read(set(), set()), (None, None, {}, False))
        self.assertEqual(bindings, before)

    def test_resolution(self):
        urn, url = "urn:example:tasks", "https://example.org/tasks"
        copy = (b"Tasks", (("common", "a"), ("base", "b")))
        trusted = {urn: copy, url: copy}
        installed = {urn: copy}
        self.assertNotEqual((urn, "Task"), (url, "Task"))
        self.assertEqual(resolve(urn, trusted, installed, {}, self.fail), copy)
        self.assertEqual(resolve(url, trusted, installed, {url: copy}, self.fail), copy)

        calls = []

        def retrieve(key):
            calls.append(key)
            return copy

        wrong = (b"Tasks", (("common", "a"), ("base", "c")))
        for known, bindings, cache in [
            ({}, {}, {}),
            (trusted, {url: wrong}, {url: copy}),
            (trusted, {url: wrong}, {}),
            (trusted, {url: copy}, {url: wrong}),
        ]:
            before = bindings.copy()
            with self.assertRaises(ValueError):
                resolve(url, known, bindings, cache, retrieve)
            self.assertEqual(calls, [])
            self.assertEqual(bindings, before)
        self.assertEqual(resolve(url, trusted, installed, {}, retrieve), copy)
        self.assertEqual(calls, [url])

        def unreachable(uri):
            raise ConnectionError(uri)

        with self.assertRaises(ConnectionError):
            resolve(url, trusted, installed, {}, unreachable)
        self.assertEqual(resolve(url, trusted, installed, {url: copy}, unreachable), copy)
        self.assertEqual(resolve(url, trusted, installed, {}, trusted.get), copy)
        for bad in [(b"Other", copy[1]), (copy[0], (("common", "a"), ("base", "c")))]:
            with self.assertRaises(ValueError):
                resolve(urn, trusted, installed, {urn: bad})
        self.assertEqual(installed, {urn: copy})


# Hard and Conditional share an acyclic ancestor. Notes are independent.
FAMILY = {"Hard": "Order", "Conditional": "Order", "Note": "Note"}


def valid(nodes, edges, families):
    # nodes is the eligible subset after retyping, including isolated nodes.
    for family in families:
        remaining = set(nodes)
        pairs = [(a, b) for a, kind, b in edges if FAMILY[kind] == family]
        if any(a not in nodes or b not in nodes for a, b in pairs):
            return False
        while remaining:
            targets = {b for a, b in pairs if a in remaining}
            roots = remaining - targets
            if not roots:
                return False
            remaining -= roots
    return True


class Graph(unittest.TestCase):
    def test_final_state(self):
        nodes, edges = set("ABC"), set()

        def commit(after, proposed, expected):
            nonlocal nodes, edges
            changed = nodes ^ after
            affected = {FAMILY[k] for _, k, _ in edges ^ proposed}
            affected.update(FAMILY[k] for a, k, b in edges | proposed
                            if a in changed or b in changed)
            self.assertEqual(valid(after, proposed, set(FAMILY.values())), expected)
            self.assertEqual(valid(after, proposed, affected), expected)
            if expected:
                nodes, edges = after, proposed

        first = ("A", "Hard", "B")
        second = ("B", "Conditional", "A")
        # Both writers prepared against the empty snapshot.
        self.assertTrue(valid(nodes, {second}, {"Order"}))
        commit(nodes, {first}, True)
        commit(nodes, edges | {second}, False)
        self.assertEqual(edges, {first})
        note = ("B", "Note", "A")
        commit(nodes, edges | {note}, True)
        for endpoint in "AB":
            commit(nodes - {endpoint}, edges, False)
        commit(nodes, edges - {first}, True)
        commit(nodes, edges | {second}, True)
        commit(nodes - {"B"}, set(), True)


if __name__ == "__main__":
    unittest.main()
