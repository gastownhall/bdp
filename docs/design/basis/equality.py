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


def json_row(row):
    return json.dumps(row, sort_keys=True, allow_nan=False)


def check():
    path = Path(__file__).resolve().parents[3] / "specs/src/packages/model/values.lumen.md"
    section = path.read_text(encoding="utf-8").split("#### [value-equality]")[1]
    examples = section.split("```json\n")[1].split("```")[0]
    rows = json.loads(examples, parse_float=Decimal, parse_int=Decimal)
    for context, left, right, expected in rows:
        # A read filter and a guarded write use the same declared comparison.
        # For pair vectors the predicate tests a uniqueness collision only.
        def matches():
            return comparison_key(context, left) == comparison_key(context, right)

        selected, head, changes = [], "r7", []
        try:
            if matches():
                selected.append("A")
        except ValueError:
            selected = "invalid"
        try:
            if matches():
                head = "r8"
                changes.append(("A", head))
        except ValueError:
            guard = "invalid"
        else:
            guard = "valid"
        wanted = {
            True: ("valid", ["A"], "r8", [("A", "r8")]),
            False: ("valid", [], "r7", []),
            "invalid": ("invalid", "invalid", "r7", []),
        }
        if (guard, selected, head, changes) != wanted[expected]:
            raise AssertionError((context, left, right, expected, selected, head, changes))
    # A keyed set compares entire rows once keys are unique. Exercise
    # the revision and event consequences against a versioned example.
    stored = [{"k": "a", "weight": 1}, {"k": "b", "weight": 2}]
    revision, events = "r7", []
    for update, expected_rev, expected_events, weight in [
        (stored[::-1], "r7", [], 1),
        ([{"k": "a", "weight": 3}, stored[1]], "r8", ["r8"], 3),
    ]:
        if comparison_key("rows", stored) != comparison_key("rows", update):
            revision = "r8"
            stored = update
            events.append(revision)
        expected = [{"k": "a", "weight": weight}, {"k": "b", "weight": 2}]
        if sorted(map(json_row, stored)) != sorted(map(json_row, expected)):
            raise AssertionError("incorrect stored rows")
        if (revision, events) != (expected_rev, expected_events):
            raise AssertionError("incorrect set change")
    print(f"{len(rows)} shared value comparisons and two stored transitions passed")


if __name__ == "__main__":
    check()
