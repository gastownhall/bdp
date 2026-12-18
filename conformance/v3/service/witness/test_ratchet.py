"""The pass->skip alarm, watched firing. Run: python -m witness.test_ratchet"""
import os
import sys
import tempfile

# The artifact route runs this file directly from the repository root.
if __name__ == "__main__" and not __package__:
    import os
    import sys
    from pathlib import Path

    os.chdir(Path(__file__).resolve().parents[1])
    sys.path.insert(0, os.getcwd())
    __package__ = "witness"

from . import ratchet

PASSED = [("p | a", "claim one", True, ""), ("p | b", "claim two (3 lines)", True, ""),
          ("p | c", "claim three", True, ""), ("p | d", "claim four", True, "")]


def main():
    results = []

    def expect(name, ok):
        results.append(ok)
        print("%s  %s" % ("ok  " if ok else "FAIL", name))

    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "PASSED.json")
        alarm, note = ratchet.check(PASSED, path)
        expect("a first run seeds and says it compared nothing",
               not alarm and "NO PREVIOUS RUN" in note)

        same = [PASSED[0], ("p | b", "claim two (7 lines)", True, "")] + PASSED[2:]
        alarm, _ = ratchet.check(same, path)
        expect("a changed count in the wording is the same claim", not alarm)

        now = [("p | a", "claim one", "n/a", "no id to probe"),
               ("p | b", "claim two (3 lines)", "blocked", "catalog"),
               ("p | c", "claim three", False, "")]
        for attempt in ("first", "second"):
            alarm, _ = ratchet.check(now, path)
            expect("PASS to N/A alarms (%s run)" % attempt, "1 now N/A" in alarm)
            expect("PASS to BLOCKED alarms (%s run)" % attempt,
                   "1 now BLOCKED" in alarm)
            expect("PASS to no row alarms (%s run)" % attempt, "1 now GONE" in alarm)
            expect("PASS to FAIL is left to the report (%s run)" % attempt,
                   "claim three" not in alarm)
        expect("the skip reason is printed", "no id to probe" in alarm)

        alarm, _ = ratchet.check([("p | c", "claim three", "n/a", "")], path)
        expect("FAIL then N/A still alarms", "claim three" in alarm)

        alarm, note = ratchet.check(PASSED[:1], path, accept=True)
        expect("accepting is quiet but still lists what was dropped",
               not alarm and "ACCEPTED" in note)
        alarm, _ = ratchet.check(PASSED[:1], path)
        expect("after accepting, the alarm stays off", not alarm)

    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
