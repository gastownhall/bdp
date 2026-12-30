import unittest

from cli_hints import CLI, array_values, collisions, universal_flags


def hinted(**flags):
    return {"$metadata": {"extern.cli": flags}}


def command(**params):
    return {"package": "demo", "operations": {"find": {"parameters": params}}}


class CliHints(unittest.TestCase):
    def setUp(self):
        self.flags = universal_flags(CLI.read_text())

    def errors(self, doc):
        return list(collisions(doc, self.flags))

    def test_table(self):
        self.assertEqual(self.flags, {"--request-metadata", "--output-format",
                                      "--actor", "--actor-id", "--provenance"})
        text = CLI.read_text().replace("`--output-format <format>`", "`--future <uri>` / `-F`")
        doc = command(future={}, other=hinted(short="F"))
        self.assertEqual(len(list(collisions(doc, universal_flags(text)))), 2)
        for bad in ("", text.replace("`-F`", "-F"), "## 2. Universal flags\n## 3. Commands"):
            with self.assertRaises(ValueError):
                universal_flags(bad)

    def test_binding(self):
        for typ in ("selector", "core.selector"):
            self.assertEqual(self.errors(command(select={"type": typ})), [])
            param = {"type": typ, **hinted(flag="select")}
            self.assertIn("reserved --select", self.errors(command(select=param))[0])
            self.assertTrue(self.errors(command(select={"type": typ}, x=hinted(aliases=["select"]))))
        self.flags |= {"--select", "--if-revision"}
        errs = self.errors(command(a=hinted(flag="if-revision"), b=hinted(flag="if-revision")))
        self.assertIn("both bind --if-revision", errs[0])
        self.assertEqual(len(self.errors(command(select={}, ifRevision={}))), 2)
        self.assertEqual(self.errors(command(scope=hinted(positional=0),
                                             select=hinted(source={"stdin": True}),
                                             omit=hinted(filters={"from": "issue/Issue"}))), [])
        for flag in ("output-format", "request-metadata", "actor", "actor-id", "provenance"):
            self.assertTrue(self.errors(command(arg=hinted(flag=flag))))

    def test_output_format_is_client_owned(self):
        for doc in (command(outputFormat={}), command(value=hinted(flag="output-format")),
                    command(value=hinted(aliases=["output-format"])),
                    command(value=hinted(source={"file": "output-format"}))):
            self.assertIn("reserved --output-format", self.errors(doc)[0])

    def test_retired_output_spelling_is_unavailable(self):
        self.assertNotIn("--output-mode", self.flags)
        for doc in (command(outputMode={}), command(value=hinted(flag="output-mode")),
                    command(value=hinted(aliases=["output-mode"])),
                    command(value=hinted(source={"file": "output-mode"}))):
            self.assertIn("reserved --output-mode", self.errors(doc)[0])

    def test_indirect_flags(self):
        self.flags |= {"--select", "--include", "--expand", "--omit", "--principal", "--if-revision"}
        doc = command(value=hinted(aliases=["expand"], source={"file": "include"}))
        doc["operations"]["find"].update(hinted(modeOf={"of": "demo/list", "flag": "principal"}))
        doc["beadTypes"] = {"Row": {
            **hinted(selectors=[{"flag": "select"}]),
            "properties": {"title": hinted(flag="if-revision", filters=[{"flag": "omit"}])},
        }}
        errors = self.errors(doc)
        self.assertEqual(len(errors), 6)
        for flag in ("expand", "include", "principal", "select", "if-revision", "omit"):
            self.assertTrue(any("--" + flag in e for e in errors), flag)

    def test_no_service_or_command_alias_binding(self):
        doc = command(name=hinted(flag="trace"))
        doc["operations"]["find"].update(hinted(aliases=["/scope"]))
        doc["requestMetadata"] = [hinted(flag="scope")]
        self.assertEqual(self.errors(doc), [])

    def test_memory_catalog_hints(self):
        import json
        import yaml
        directory = CLI.parents[1] / "generated/combined"
        document = yaml.safe_load((directory / "memory.yaml").read_text())
        member, = (row for row in json.loads((directory / "memory.members.json").read_text())
                   if row["type"] == "Operation" and row["body"]["memberName"] == "remember")
        authored = member["metadata"]["extern.cli"]
        self.assertEqual(document["$metadata"]["extern.cli"]["mount"], "/memory")
        self.assertEqual(authored, {"name": "remember", "aliases": ["/remember"]})

    def test_command_placement(self):
        import json
        import re
        import yaml
        from copy import deepcopy

        # Synthetic Operation with no package mount. Only its installed
        # metadata and independent address reach the command reader.
        authored = {"name": "store", "aliases": ["/store"]}
        member = {"type": "Operation", "body": {"memberName": "putNote"},
                  "metadata": {"extern.cli": authored}}
        key = "bdp.cli.paths"

        def install(binding, address, source=member, mount=None):
            row = deepcopy(source)
            row["id"] = {"id": address}
            metadata = row["metadata"]
            if key in metadata:
                raise ValueError("reserved")
            if mount is None:
                root = [binding]
            elif mount.startswith("/"):
                root = [] if mount == "/" else mount[1:].split("/")
            else:
                raise ValueError("mount")
            hints = metadata["extern.cli"]
            paths = [root + hints["name"].split(" ")]
            for alias in hints.get("aliases", []):
                paths.append(([] if alias.startswith("/") else root)
                             + alias.removeprefix("/").split("/"))
            if any(not word or word == "-" or "/" in word or any(c.isspace() for c in word)
                   for words in paths for word in words):
                raise ValueError("word")
            metadata[key] = [{"words": words, "outside": words[:len(root)] != root}
                             for words in paths]
            return json.loads(json.dumps(row))

        first = install("notes", "actions/42")
        second = install("archive", "tools/add")
        calls = []

        def commands(visible, outside=False, builtins=()):
            index = {words: {"builtin"} for words in builtins}
            for row in visible:
                for path in row["metadata"].get(key, []):
                    if path["outside"] and not outside:
                        continue
                    index.setdefault(tuple(path["words"]), set()).add(row["id"]["id"])
            return index

        self.assertEqual(commands([member], True), {})
        self.assertNotIn(key, member["metadata"])
        self.assertEqual(second["metadata"]["extern.cli"], authored)
        with self.assertRaisesRegex(ValueError, "reserved"):
            install("third", "other/id", second)
        with self.assertRaisesRegex(ValueError, "word"):
            install("", "other/id")
        for mount in ("", "relative", "/a//b", "/a/-"):
            with self.subTest(mount=mount), self.assertRaises(ValueError):
                install("notes", "other/id", mount=mount)

        section = CLI.read_text().split("#### Installed command paths\n")[1].split("##### Requirements")[0]
        hints, = re.findall(r"```lumen\n(.*?)\n```", section, re.S)
        example, = re.findall(r"```json\n(.*?)\n```", section, re.S)
        extra = deepcopy(member)
        extra["metadata"]["extern.cli"] = yaml.safe_load(hints.replace("---extern.cli.", ""))
        installed = install("archive", "tools/add", extra)
        self.assertEqual(installed["metadata"][key], json.loads(example)[key])
        self.assertEqual(commands([installed])[("archive", "save")], {"tools/add"})
        self.assertEqual(installed["metadata"]["extern.cli"], extra["metadata"]["extern.cli"])
        extra["metadata"]["extern.cli"] = {
            "name": "ref add", "aliases": ["refs/save", "/archive/put", "/archives/put"]}
        overridden = install("notes", "actions/55", extra, "/archive")
        self.assertEqual(set(commands([overridden])), {
            ("archive", "ref", "add"), ("archive", "refs", "save"), ("archive", "put")})
        self.assertEqual(commands([overridden], True)[("archives", "put")], {"actions/55"})
        self.assertEqual(commands([install("notes", "actions/66", mount="/")]),
                         {("store",): {"actions/66"}})
        # A supplied mount stays fixed even when the local binding changes.
        for binding in ("notes", "archive"):
            fixed = install(binding, "tools/add", mount="/team/inbox")
            self.assertEqual(commands([fixed]), {("team", "inbox", "store"): {"tools/add"}})
        rebound = install("library", "tools/add")
        self.assertEqual(commands([rebound]), {("library", "store"): {"tools/add"}})

        def dispatch(index, words):
            matches = index.get(words, set())
            if len(matches) != 1:
                raise ValueError("ambiguous" if matches else "unknown")
            calls.append(next(iter(matches)))

        qualified = ("notes", "store")
        other = ("archive", "store")
        alias = ("store",)
        both = commands([first, second])
        self.assertEqual(set(both), {qualified, other})
        self.assertEqual(both[qualified], {"actions/42"})
        self.assertEqual(both[other], {"tools/add"})
        self.assertEqual(commands([second, first]), both)
        self.assertEqual(commands([first, second], True)[alias], {"actions/42", "tools/add"})
        self.assertEqual(commands([first], True, [alias])[alias], {"builtin", "actions/42"})
        with_aliases = commands([first, second], True)
        help_words = {words for words, ids in with_aliases.items() if len(ids) == 1}
        self.assertEqual(help_words, {qualified, other})
        dispatch(with_aliases, qualified)
        dispatch(with_aliases, other)
        with self.assertRaisesRegex(ValueError, "unknown"):
            dispatch(both, alias)
        self.assertEqual(set(commands([first], True)), {qualified, alias})
        dispatch(commands([first], True), alias)
        for index in (commands([first, second], True), commands([second, first], True),
                      commands([first], True, [alias])):
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                dispatch(index, alias)
        self.assertEqual(calls, ["actions/42", "tools/add", "actions/42"])

        # Only the installed Operations are visible. Use a synthetic second
        # binding without changing the catalog or its authored Memory mount.
        remember = deepcopy(member)
        remember["body"]["memberName"] = "remember"
        remember["metadata"]["extern.cli"] = {"name": "remember", "aliases": ["/remember"]}
        local = install("memory", "ops/17", remember)
        saved = install("archive", "moved/91", remember)
        short = ("remember",)
        calls.clear()
        for rows in ([local, saved], [saved, local]):
            index = commands(rows, True)
            self.assertEqual({words for words, ids in index.items() if len(ids) == 1},
                             {("memory", "remember"), ("archive", "remember")})
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                dispatch(index, short)
            dispatch(index, ("memory", "remember"))
            dispatch(index, ("archive", "remember"))
        self.assertEqual(calls, ["ops/17", "moved/91"] * 2)
        relocated = install("library", "new/place", remember)
        index = commands([local, relocated], True)
        self.assertNotIn(("archive", "remember"), index)
        self.assertEqual(index[short], {"ops/17", "new/place"})
        self.assertEqual(relocated["metadata"][key], [
            {"words": ["library", "remember"], "outside": False},
            {"words": ["remember"], "outside": True},
        ])
        dispatch(index, ("library", "remember"))
        dispatch(commands([local], True), short)
        self.assertEqual(calls[-2:], ["new/place", "ops/17"])

    def test_references_by_type(self):
        # Offline consumer of the examples in cli-reference-input.
        from urllib.parse import quote, urlencode


        def lower(value, *, reference=True, local=False, pinned=True):
            if not reference:
                return value
            if isinstance(value, str):
                ref = {}
                ref["id"], sep, revision = value.partition("@")
                if sep:
                    ref["rev"] = revision
            else:
                # Explicit ResourceRef objects were already shape-checked.
                # Preserve the value but enforce the parameter constraints.
                ref = value
            if local and ref.get("scope") is not None:
                raise ValueError("foreign")
            if not pinned and "rev" in ref:
                raise ValueError("unpinned")
            if ref.get("scope") != "uri":
                resource = ref["id"]
                if "@" in resource or any(part in ("", ".", "..", "-")
                                          for part in resource.split("/")):
                    raise ValueError("invalid id")
            return ref

        for mount in ("/", "/blog/"):
            reads = []
            for operand in ["A@r1", "B@r2@x", "C", "A@r1"]:
                ref = lower(operand)
                path = mount + quote(ref["id"], safe="/")
                if "rev" in ref:
                    path += "?" + urlencode({"revision": ref["rev"]})
                reads.append(path)
            self.assertEqual(reads, [mount + tail for tail in
                                     ("A?revision=r1", "B?revision=r2%40x", "C", "A?revision=r1")])
        operand = "notes/42@r1"
        values = array_values([operand + ",local", operand])
        pinned = {"id": "notes/42", "rev": "r1"}
        self.assertEqual([lower(v) for v in values], [pinned, {"id": "local"}, pinned])
        self.assertEqual(lower(operand, reference=False), operand)
        self.assertEqual(lower("local", local=True), {"id": "local"})
        self.assertEqual(lower("a/b", pinned=False), {"id": "a/b"})
        explicit = {"id": "text", "rev": "a@b"}
        self.assertEqual(lower(explicit), {"id": "text", "rev": "a@b"})
        with self.assertRaisesRegex(ValueError, "foreign"):
            lower({"scope": "https://example.org/blog/", **pinned}, local=True)
        with self.assertRaisesRegex(ValueError, "invalid id"):
            lower("//unknown/notes/42")
        with self.assertRaisesRegex(ValueError, "unpinned"):
            lower(operand, pinned=False)

        with self.assertRaisesRegex(ValueError, "unpinned"):
            lower(explicit, pinned=False)
        with self.assertRaisesRegex(ValueError, "foreign"):
            lower({"scope": "https://example.org/blog/", "id": "A"}, local=True)
        with self.assertRaisesRegex(ValueError, "invalid id"):
            lower({"id": "A@r1"})
        self.assertEqual(lower({"id": "x", "scope": None}, local=True), {"id": "x", "scope": None})
        with self.assertRaisesRegex(ValueError, "unpinned"):
            lower({"id": "x", "rev": None}, pinned=False)
        data = {"id": "x", "rev": None}
        self.assertEqual(lower(data, pinned=False, reference=False), data)
        self.assertEqual(lower({"id": "A@r1"}, reference=False), {"id": "A@r1"})
        uri = {"scope": "uri", "id": "mailto:a@example.org"}
        self.assertEqual(lower(uri), {"scope": "uri", "id": "mailto:a@example.org"})

    def test_graph_missing_option_value(self):
        """One reflected command, after discovery. No server or path lookup."""
        import argparse
        import json
        import yaml

        class Parser(argparse.ArgumentParser):
            def error(self, message):
                raise ValueError(message)

        op = yaml.safe_load((CLI.parents[1] / "generated/set1/stdlib.yaml").read_text())
        edge = op["operations"]["graph"]["parameters"]["edgeTypes"]
        flag = "--" + edge["$metadata"]["extern.cli"]["flag"]
        self.assertEqual(flag, "--edge-types")
        parser = Parser(allow_abbrev=False, add_help=False)
        parser.add_argument("roots", nargs="+")
        parser.add_argument(flag, action="append")
        parser.add_argument("--output-format", choices=["json", "markdown"])
        # A small reflected argv fixture. The legacy option is never registered.
        for mount in ("/", "/blog/"):
            calls = []

            def invoke(argv):
                try:
                    parsed = parser.parse_args(argv)
                except ValueError:
                    return 1
                args = {"roots": [{"id": root} for root in parsed.roots]}
                if parsed.edge_types:
                    args["edgeTypes"] = array_values(parsed.edge_types)
                request = {"arguments": args}
                if parsed.output_format:
                    request["outputFormat"] = parsed.output_format
                accept = "text/markdown" if parsed.output_format == "markdown" else "application/json"
                calls.append((mount + "actions/walk/-/call", accept,
                              json.loads(json.dumps(request))))
                return 0

            for name in ("--output-format", "--output-mode"):
                for argv in (["one", flag, name, "json"], ["one", name, "json", flag]):
                    self.assertEqual(invoke(argv), 1)
            self.assertEqual(invoke(["one", flag, "a", "--output-mode", "json"]), 1)
            self.assertEqual(calls, [])
            self.assertEqual(invoke(["one", flag, "a", "--output-format", "markdown"]), 0)
            self.assertEqual(calls, [(mount + "actions/walk/-/call", "text/markdown",
                                      {"arguments": {"roots": [{"id": "one"}], "edgeTypes": ["a"]},
                                       "outputFormat": "markdown"})])
            for argv, edges in [
                (["--edge-types=--output-format"], ["--output-format"]),
                (["--edge-types=--output-mode"], ["--output-mode"]),
                ([flag, '"a,b",c', flag, 'd'], ["a,b", "c", "d"]),
            ]:
                calls.clear()
                self.assertEqual(invoke(["one", *argv, "--output-format", "json"]), 0)
                self.assertEqual(calls, [(mount + "actions/walk/-/call", "application/json",
                                          {"arguments": {"roots": [{"id": "one"}],
                                                         "edgeTypes": edges},
                                           "outputFormat": "json"})])

    def test_array_values(self):
        self.assertEqual(array_values(["a", "b,c"]), ["a", "b", "c"])
        self.assertEqual(array_values(['"a,b",c', '"a""b"']), ["a,b", "c", 'a"b'])
        self.assertEqual(array_values(["a,b", "c"], positional=True), ["a,b", "c"])


if __name__ == "__main__":
    unittest.main()
