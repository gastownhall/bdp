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
        self.assertTrue({"--scope", "--principal", "--select", "--include", "--omit",
                         "--expand", "--if-revision", "--request-metadata", "--output-format"} <= self.flags)
        text = CLI.read_text().replace("`--scope <uri>`", "`--future <uri>` / `-F`")
        doc = command(future={}, other=hinted(short="F"))
        self.assertEqual(len(list(collisions(doc, universal_flags(text)))), 2)
        for bad in ("", text.replace("`-F`", "-F"), "## 2. Universal flags\n## 3. Commands"):
            with self.assertRaises(ValueError):
                universal_flags(bad)

    def test_binding(self):
        self.assertEqual(self.errors(command(select=hinted(flag="select"))), [])
        errs = self.errors(command(a=hinted(flag="select"), b=hinted(flag="select")))
        self.assertIn("both bind --select", errs[0])
        self.assertEqual(len(self.errors(command(scope={}, ifRevision={}))), 2)
        self.assertEqual(self.errors(command(scope=hinted(positional=0),
                                             select=hinted(source={"stdin": True}),
                                             omit=hinted(filters={"from": "issue/Issue"}))), [])
        for flag in ("output-format", "request-metadata"):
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
        doc = command(value=hinted(aliases=["expand"], source={"file": "include"}))
        doc["operations"]["find"].update(hinted(modeOf={"of": "demo/list", "flag": "principal"}))
        doc["beadTypes"] = {"Row": {
            **hinted(selectors=[{"flag": "select"}]),
            "properties": {"title": hinted(flag="scope", filters=[{"flag": "omit"}])},
        }}
        errors = self.errors(doc)
        self.assertEqual(len(errors), 6)
        for flag in ("expand", "include", "principal", "select", "scope", "omit"):
            self.assertTrue(any("--" + flag in e for e in errors), flag)

    def test_no_service_or_command_alias_binding(self):
        doc = command(name=hinted(flag="trace"))
        doc["operations"]["find"].update(hinted(aliases=["/scope"]))
        doc["requestMetadata"] = [hinted(flag="scope")]
        self.assertEqual(self.errors(doc), [])

    def test_array_values(self):
        self.assertEqual(array_values(["a", "b,c"]), ["a", "b", "c"])
        self.assertEqual(array_values(['"a,b",c', '"a""b"']), ["a,b", "c", 'a"b'])
        self.assertEqual(array_values(["a,b", "c"], positional=True), ["a,b", "c"])


if __name__ == "__main__":
    unittest.main()
