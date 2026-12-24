"""Check the shared-value examples with exact numbers and already canonical IDs."""
import json
from decimal import Decimal
from pathlib import Path


def value(item):
    # Python otherwise treats True and 1 as the same dictionary key.
    if isinstance(item, list):
        return tuple(map(value, item))
    if isinstance(item, dict):
        return frozenset((k, value(v)) for k, v in item.items())
    return type(item), item


def comparison_key(context, item):
    if context == "json":
        return value(item)
    if context == "pair":
        return item["from"], item["to"]
    if context == "ref":
        scope = item.get("scope")
        return ("https://local.example" if scope is None else scope, item["id"], item.get("rev"))
    if context not in ("set", "rows"):
        raise AssertionError(context)
    keys = [value(row["k"] if context == "rows" else row) for row in item]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate key")
    return frozenset(map(value, item))


def check():
    path = Path(__file__).resolve().parents[3] / "specs/src/packages/model/values.lumen.md"
    section = path.read_text(encoding="utf-8").split("#### [value-equality]")[1]
    examples = section.split("```json\n")[1].split("```")[0]
    rows = json.loads(examples, parse_float=Decimal, parse_int=Decimal)
    for context, left, right, expected in rows:
        try:
            result = comparison_key(context, left) == comparison_key(context, right)
        except ValueError:
            result = "invalid"
        if result != expected:
            raise AssertionError((context, left, right, expected, result))
    print(f"{len(rows)} shared value comparisons passed")


if __name__ == "__main__":
    check()
