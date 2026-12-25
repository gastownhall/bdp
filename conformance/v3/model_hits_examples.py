"""Offline boundary checks for the distribution SearchLimits example."""
from pathlib import Path
import unittest

import yaml


def ceiling(limits, maximum, *, verified):
    if not verified:
        return None
    value = limits.get("maxHits", maximum)
    if type(value) is not int or not 1 <= value <= maximum:
        raise ValueError("invalid advertised maximum")
    return value


class Hits(unittest.TestCase):
    def test_example(self):
        source = Path(__file__).resolve().parents[2] / "specs/src/packages/model/distribution.lumen.md"
        section = source.read_text().split("#### [package-operation-limits]", 1)[1]
        sample = next(yaml.safe_load(block.split("```", 1)[0])
                      for block in section.split("```yaml\n")[1:]
                      if block.startswith("beadSchemas:\n  SearchLimits:"))
        hits = sample["operations"]["search"]["parameters"]["hits"]
        field = sample["beadSchemas"]["SearchLimits"]["properties"]["maxHits"]
        self.assertEqual(field, {"type": "integer", "minimum": 1, "optional": True})
        self.assertEqual((hits["minimum"], hits["maximum"]), (1, 100))
        for limits, expected in [({}, [1, 99, 100]), ({"maxHits": 99}, [1, 99]),
                                 ({"maxHits": 100}, [1, 99, 100])]:
            bound = ceiling(limits, hits["maximum"], verified=True)
            self.assertEqual([n for n in (0, 1, 99, 100, 101)
                              if hits["minimum"] <= n <= bound], expected)
        for bad in (0, 101, False, None):
            with self.assertRaises(ValueError):
                ceiling({"maxHits": bad}, hits["maximum"], verified=True)
        self.assertIsNone(ceiling({}, hits["maximum"], verified=False))


if __name__ == "__main__":
    unittest.main()
