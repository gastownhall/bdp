"""Synthetic checks for the #1434 data-only transfer vectors."""
import json
import unittest

if __package__:
    from .data_only import DATA, REQUIREMENTS, ROLES, check, check_trace, vectors
else:
    from data_only import DATA, REQUIREMENTS, ROLES, check, check_trace, vectors


class DataOnly(unittest.TestCase):
    def setUp(self):
        self.batch = vectors()

    def reject(self, section, name, **mutation):
        changed = vectors()
        changed[section][name].update(mutation)
        with self.assertRaises(ValueError):
            check(changed)

    def test_inventory(self):
        check(json.loads(json.dumps(self.batch)))
        del self.batch["imports"]["missing.replace.preview"]
        with self.assertRaises(ValueError):
            check(self.batch)

    def test_role_and_mode(self):
        ex = self.batch["exports"]
        self.assertEqual(set(ex["mixed"]["images"]), {k for k in ROLES if ROLES[k] == "data"})
        self.assertEqual([ex[k]["count"] for k in ("history", "baseline", "mixed", "empty")],
                         [10, 7, 3, 0])
        self.reject("exports", "mixed", emitted=["x2", "y1"])
        self.reject("exports", "mixed", mode="whole-current")
        self.reject("exports", "empty", normative_opening=False)
        self.reject("exports", "empty", count=False)
        self.reject("exports", "history-first", application_attempts=["export"])
        self.reject("exports", "history-last", successful_file=True)

    def test_authorization_and_cut(self):
        self.reject("exports", "unauthorized-empty", disclosed=["count"])
        self.reject("exports", "revoked", second_segment_bytes=1)
        self.reject("exports", "segmented", checks=["cut1", "cut2"])
        self.reject("exports", "unsupported", fallback=True)
        self.reject("exports", "annotations", dependencies=[])
        for name in self.batch["files"]:
            self.reject("files", name, verified_export=True)

    def test_no_prerequisite_bypass(self):
        for name, case in self.batch["imports"].items():
            if case["outcome"] == "refusal":
                self.reject("imports", name, no_writes=False)
        self.reject("imports", "missing.replace.commit", forbidden_effects=["install"])
        self.reject("imports", "wrong-pin.fail.commit", forbidden_effects=["rewrite"])
        self.reject("imports", "divergent.skip.preview", outcome="success")

    def test_preview_commit_replay(self):
        self.reject("imports", "matched.replace.preview", data_changes=3)
        self.reject("imports", "matched.replace.commit", omitted_unchanged=False)
        self.reject("imports", "matched.fail.commit", destination_revision_origin="source")
        self.reject("imports", "repeat.fail.commit", data_changes=1)
        self.reject("imports", "repeat.fail.preview", report={"imported": 0})
        state = self.batch["imports"]["matched.fail.commit"]["stored"]
        state["x"][-1]["required"]["id"] = "other"
        self.reject("imports", "matched.fail.commit", stored=state)

    def test_first_write_barrier(self):
        verified = [("verified", name) for name in REQUIREMENTS]
        changes = [("write", key) for key in DATA]
        check_trace(verified, "matched", "preview")
        check_trace(verified[::-1] + changes[::-1], "matched", "commit")
        check_trace(verified, "repeat", "commit")
        check_trace([], "empty", "commit")
        for i in range(len(verified)):
            with self.assertRaises(ValueError):
                check_trace(verified[:i] + changes + verified[i:], "matched", "commit")
        for extra in [("write", "sys/i"), ("write", "x"), ("fetch", "A"), ("delete", "outside")]:
            with self.assertRaises(ValueError):
                check_trace(verified + changes + [extra], "matched", "commit")
        with self.assertRaises(ValueError):
            check_trace(verified[:-1], "matched", "preview")


if __name__ == "__main__":
    unittest.main()
