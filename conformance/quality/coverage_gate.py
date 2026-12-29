"""Join changed contract hunks to passed V3 tests. Never execute text from the PR."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys


def changes(base, merge):
    # Compare the proposed integration with its actual base, excluding base drift.
    diff = ["git", "diff", "--no-renames", "--no-ext-diff", "--no-textconv"]
    paths = subprocess.check_output([*diff, "--name-only", "-z", base, merge, "--", "specs/src/"])
    for name in paths.decode().split("\0"):
        if not name.endswith(".lumen.md"):
            continue
        if not re.fullmatch(r"specs/src/[A-Za-z0-9_./-]+", name):
            raise ValueError("Unsupported spec path. Review the coverage mapping.")
        patch = subprocess.check_output([*diff, "--unified=0", base, merge, "--", name], text=True)
        hunks = re.findall(r"^@@ -[0-9,]+ \+([0-9]+)(?:,([0-9]+))? @@", patch, re.M)
        if not hunks:
            raise ValueError(f"Cannot identify changed lines for {name}")
        for start, length in hunks:
            # A deletion anchors to the preceding line, including zero at file start.
            yield name, int(start), int(start) + max(1, int(length or 1)) - 1


def check(hunks, body, passed):
    missing = set(hunks)
    errors = []
    for number, line in enumerate(body.splitlines(), 1):
        if not line.startswith("Coverage:"):
            continue
        match = re.fullmatch(r"Coverage: (specs/src/\S+\.lumen\.md):(\d+)(?:-(\d+))? \| (\S+) \| (\S+)", line)
        if not match:
            errors.append(f"Malformed Coverage line {number}")
            continue
        path, start, end, positive, negative = match.groups()
        covered = {h for h in hunks if h[0] == path and int(start) <= h[1] and h[2] <= int(end or start)}
        if not covered:
            errors.append(f"Coverage line {number} matches no change")
        if positive == negative or not {positive, negative} <= passed:
            errors.append(f"Coverage line {number} needs distinct passing positive and negative tests")
        missing -= covered
    for path, start, end in sorted(missing):
        errors.append(f"Missing Coverage: {path}:{start}-{end} | positive-test | negative-test")
    return errors


def receipts(folder):
    for suite in ("client", "service", "provider", "issue", "model-set1", "model-combined"):
        tests = json.loads((folder / f"passed-{suite}.json").read_text())
        if not isinstance(tests, list) or not tests or not all(isinstance(t, str) and t for t in tests):
            raise ValueError(f"Missing passing tests for {suite}")
        for name in tests:
            yield f"{suite}:{name}"


if __name__ == "__main__":
    pr = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["pull_request"]
    hunks = set(changes(pr["base"]["sha"], os.environ["GITHUB_SHA"]))
    passed = set(receipts(Path(os.environ["RUNNER_TEMP"])))
    errors = check(hunks, pr["body"] or "", passed)
    for message in errors:
        print("::error::" + message)
    print(f"Checked {len(hunks)} contract hunks against {len(passed)} passing V3 tests.")
    if errors:
        print("See conformance/quality/README.md for the PR evidence format.")
        sys.exit(1)
