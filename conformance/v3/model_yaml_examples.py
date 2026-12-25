"""Executable front matter contrasts for [package-yaml], independent of projection."""
from decimal import Decimal
import json
import re
import unittest

import yaml


def scalar(node):
    # BaseLoader supplies decoded text without the host's YAML 1.1 resolver.
    text = node.value.encode("utf-16", "surrogatepass").decode("utf-16")
    if node.style:
        return text
    if text in ("", "~", "null", "Null", "NULL"):
        return None
    if text in ("true", "True", "TRUE", "false", "False", "FALSE"):
        return text.lower() == "true"
    if re.fullmatch(r"[+-]?[0-9]+", text):
        return int(text)
    if re.fullmatch(r"0o[0-7]+|0x[0-9a-fA-F]+", text):
        return int(text, 0)
    if re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        return Decimal(text)
    if re.fullmatch(r"[+-]?[.](?:inf|Inf|INF)|[.](?:nan|NaN|NAN)", text):
        raise ValueError("nonfinite")
    return text


def value(node):
    if isinstance(node, yaml.ScalarNode):
        return scalar(node)
    if isinstance(node, yaml.SequenceNode):
        return [value(item) for item in node.value]
    result = {}
    for key, item in node.value:
        name = value(key)
        if not isinstance(name, str) or name in result:
            raise ValueError("invalid or repeated key")
        result[name] = value(item)
    return result


def read(front):
    for event in yaml.parse(front, Loader=yaml.BaseLoader):
        if getattr(event, "anchor", None) is not None or getattr(event, "tag", None) is not None:
            raise ValueError("unsupported annotation")
    root = yaml.compose(front, Loader=yaml.BaseLoader)
    if not isinstance(root, yaml.MappingNode):
        raise ValueError("mapping required")
    return value(root)


class Writer(yaml.SafeDumper):
    def ignore_aliases(self, data):
        return True


def number(writer, n):
    if not n.is_finite():
        raise ValueError("nonfinite")
    return writer.represent_scalar("tag:yaml.org,2002:float", str(n))


# Permit exponent-only decimal spellings without emitting an explicit tag.
Writer.add_implicit_resolver("tag:yaml.org,2002:float",
                             re.compile(r"^[+-]?[0-9]+(?:[.][0-9]*)?[eE][+-]?[0-9]+$"),
                             list("+-0123456789"))
Writer.add_representer(Decimal, number)
Writer.add_representer(str, lambda w, s: w.represent_scalar("tag:yaml.org,2002:str", s, style='"'))


def write(data):
    front = yaml.dump(data, Dumper=Writer, sort_keys=False, default_flow_style=False)
    if read(front) != data:
        raise ValueError("lossy output")
    return front


class FrontMatter(unittest.TestCase):
    def test_styles(self):
        expected = {"color": "red", "no": "no", "items": [7, "007", "1.10", None, "null", False]}
        for source in ['color: red\nno: no\nitems:\n- 007\n- "007"\n- "1.10"\n- null\n- "null"\n- false',
                       '{color: red, no: no, items: [007, "007", "1.10", null, "null", false]}',
                       json.dumps(expected)]:
            self.assertEqual(read(source), expected)
        shared = {"a: b": "no", "null": "~", "007": "2026-12-25"}
        self.assertEqual(read(write({"a": shared, "b": shared})), {"a": shared, "b": shared})
        output = write(expected)
        for quoted in ('"no"', '"007"', '"1.10"', '"null"'):
            self.assertIn(quoted, output)
        self.assertEqual(read('x: [{a: 0}, {a: 1}]'), {"x": [{"a": 0}, {"a": 1}]})

    def test_precision(self):
        raw = 'values: [9007199254740993, 1.10000000000000001, 1.10, 0o10, 0x10]'
        exact = read(raw)
        self.assertEqual(exact["values"], [9007199254740993, Decimal("1.10000000000000001"),
                                            Decimal("1.10"), 8, 16])
        self.assertEqual(read(write(exact)), exact)
        self.assertEqual(binary64(Decimal("0.5")), 0.5)
        self.assertEqual(read(write(read("n: 1e30"))), {"n": Decimal("1e30")})
        for n in exact["values"][:2]:
            with self.assertRaises(ValueError):
                binary64(n)

    def test_invalid(self):
        for source in ['x: {a: 1, "\\u0061": 2}', 'x:\n  key: a\n  "key": b',
                       '{"x":[{"a/b":0,"a\\/b":1}]}', 'x: [{null: 1}]', '{7: x}',
                       'x: !!str 007', 'x: &x 1', 'x: &x [*x]', 'x: .NaN', 'x: -.inf']:
            with self.subTest(source=source), self.assertRaises(ValueError):
                read(source)


def binary64(n):
    converted = float(n)
    if Decimal.from_float(converted) != n:
        raise ValueError("would round")
    return converted


if __name__ == "__main__":
    unittest.main()
