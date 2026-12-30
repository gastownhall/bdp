"""Offline RC9 Beads write-result contrasts for #813. No service or native run.

The expected values follow the pinned native sources in
specs/src/packages/beads-common/rc9/write-receipts.md. One trace covers one
command after discovery. The verification reader is outside that command.
"""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock


def require(condition, message):
    if not condition:
        raise ValueError(message)


def exact(value):
    # Keep Boolean, integer, null and absent fields distinct.
    return json.dumps(value, sort_keys=True, allow_nan=False)


def compare(argv, expected, events):
    """Compare the producer's receipt AND machine output before any readback."""
    require([event[0] for event in events] == ["POST", "settled", "output"],
            "extra dispatch or read")
    require(events[0][1] == argv, "changed command")
    outcome = events[1][1]
    _, code, stdout = events[2]
    require(outcome["kind"] == "success" and code == 0, "not a successful write")
    value = outcome["value"]
    if argv[1] in ("comment", "comments"):
        require(isinstance(value, dict) and "comment" in value, "missing comment")
        value = value["comment"]
    require(exact(value) == exact(expected), "receipt mismatch")
    require(exact(json.loads(stdout)) == exact(expected), "machine output mismatch")


def capture(argv, receipt, output):
    return [("POST", argv), ("settled", {"kind": "success", "value": deepcopy(receipt)}),
            ("output", 0, json.dumps(output))]


def label(status, name="blue"):
    return {"issue_id": "bd-123", "label": name, "status": status}


class ProductReceipts(unittest.TestCase):
    def check(self, argv, native, wrong):
        compare(argv, native, capture(argv, native, native))
        # Correct-looking output cannot repair an incomplete write result.
        with self.assertRaisesRegex(ValueError, "receipt mismatch"):
            compare(argv, native, capture(argv, wrong, native))
        with self.assertRaisesRegex(ValueError, "machine output mismatch"):
            compare(argv, native, capture(argv, native, wrong))

    def test_label_sequence(self):
        present = False
        for verb, expected in [("remove", "unchanged"), ("add", "added"),
                               ("add", "unchanged"), ("remove", "removed"),
                               ("remove", "unchanged")]:
            with self.subTest(verb=verb, before=present):
                argv = ["bd", "label", verb, "bd-123", "blue", "--json"]
                moved = "added" if verb == "add" else "removed"
                actual = moved if present != (verb == "add") else "unchanged"
                present = verb == "add"
                compare(argv, [label(expected)], capture(argv, [label(actual)], [label(actual)]))
                wrong = moved if expected == "unchanged" else "unchanged"
                self.check(argv, [label(expected)], [label(wrong)])
        argv = ["bd", "label", "remove", "bd-123", "have,ghost", "--json"]
        self.check(["bd", "label", "remove", "bd-123", "ghost", "--json"],
                   [label("unchanged", "ghost")], [])
        self.check(argv, [label("removed", "have"), label("unchanged", "ghost")],
                   [label("removed", "have"), label("removed", "ghost")])

    def test_memory_existence_not_value_equality(self):
        for prior, text, action in [(None, "first", "remembered"), ("first", "new", "updated"),
                                    ("new", "new", "updated"), ("", "new", "updated")]:
            with self.subTest(prior=prior, text=text):
                argv = ["bd", "remember", text, "--key", "k", "--json"]
                native = {"key": "k", "value": text, "action": action}
                result = native | {"action": "remembered" if prior is None else "updated"}
                compare(argv, native, capture(argv, result, result))
                self.check(argv, native, {"key": "k", "value": text})
                for wrong in {"remembered", "updated", "unchanged"} - {action}:
                    self.check(argv, native, native | {"action": wrong})
        warning = native | {"committed": False, "commit_error": "unknown commit",
                            "commit_indeterminate": True}
        self.check(argv, warning, native)
        self.check(argv, warning, warning | {"committed": 0})

    def test_tag_repeat_and_intervening_edit(self):
        argv = ["bd", "tag", "bd-123", "blue", "--json"]
        initial = {"id": "bd-123", "title": "First", "description": "Keep me",
                   "status": "open", "issue_type": "task", "priority": 2,
                   "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-02T00:00:00Z",
                   "labels": ["red"]}
        expected = initial | {"labels": ["red", "blue"]}
        for repeat in (False, True):
            with self.subTest(repeat=repeat):
                head = deepcopy(expected if repeat else initial)
                if "blue" not in head["labels"]:
                    head["labels"].append("blue")
                receipt = deepcopy(head)
                # Another writer wins before the original reply is delivered.
                head.update(title="Later", labels=["green"])
                get = Mock(return_value=head)
                trace = capture(argv, receipt, receipt)
                def verify(events):
                    compare(argv, expected, events)
                    return get()

                with self.assertRaisesRegex(ValueError, "machine output mismatch"):
                    verify(capture(argv, receipt, head))
                with self.assertRaisesRegex(ValueError, "receipt mismatch"):
                    verify(capture(argv, head, receipt))
                get.assert_not_called()
                later = verify(trace)
                get.assert_called_once_with()
                self.assertNotEqual(later, expected)
                self.check(argv, expected, later)
                self.check(argv, expected, [label("added")])
                self.check(argv, expected, expected | {"change": "unchanged"})
                with self.assertRaisesRegex(ValueError, "extra dispatch or read"):
                    compare(argv, expected, trace[:2] + [("GET", later)] + trace[2:])
                with self.assertRaisesRegex(ValueError, "extra dispatch or read"):
                    compare(argv, expected, [trace[0]] + trace)

    def test_comment_attribution(self):
        comment = {"id": "c1", "issue_id": "bd-123", "author": "alice", "text": "Ready",
                   "created_at": "2026-01-01T00:00:00Z"}
        for args in [["comment"], ["comments", "add"]]:
            argv = ["bd", *args, "bd-123", "Ready", "--json"]
            value = {"comment": comment, "targetTitle": "First"}
            compare(argv, comment, capture(argv, value, comment))
            with self.assertRaisesRegex(ValueError, "receipt mismatch"):
                compare(argv, comment, capture(argv, {"comment": comment | {"author": "bob"}}, comment))
            with self.assertRaisesRegex(ValueError, "machine output mismatch"):
                compare(argv, comment, capture(argv, value, value))

    def test_denied_attribution(self):
        argv = ["bd", "comments", "add", "bd-123", "Ready", "--author", "bob", "--json"]

        def denied(events, before, after):
            require([event[0] for event in events] == ["POST", "denied", "output"], "retry")
            require(events[0][1] == argv, "author dropped")
            require(events[2][1] != 0 and events[2][2] is None, "success on denial")
            require(before == after, "append on denial")

        # Abstract refusal and no success value. No transport status or error format assumed.
        trace = [("POST", argv), ("denied",), ("output", 1, None)]
        denied(trace, ["c1"], ["c1"])
        for bad in [trace + trace, [("POST", argv[:5] + ["--json"])] + trace[1:],
                    trace[:2] + [("output", 0, {"author": "alice"})]]:
            with self.assertRaises(ValueError):
                denied(bad, ["c1"], ["c1"])
        with self.assertRaisesRegex(ValueError, "append on denial"):
            denied(trace, ["c1"], ["c1", "c2"])


if __name__ == "__main__":
    unittest.main()
