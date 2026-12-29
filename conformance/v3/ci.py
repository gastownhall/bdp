"""Run one V3 suite in its own process and reject missing or skipped coverage."""

import argparse
import json
import os
import shutil
import unittest
from pathlib import Path

# Ratchet these floors when expanding the baseline. New cases run automatically.
SUITES = {
    "model-set1": (".", "model_*_examples.py", 29),
    "model-combined": (".", "model_*_examples.py", 29),
    "issue": ("issue", "test_*.py", 135),
    "client": ("client", "witness/test*.py", 100),
    "service": ("service", "witness/test*.py", 104),
    "provider": ("service", "test_provider.py", 20),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    name = parser.parse_args().suite
    directory, pattern, minimum = SUITES[name]
    os.chdir(Path(__file__).resolve().parent / directory)
    if name.startswith("model-"):
        profile = name.removeprefix("model-")
        root = Path(__file__).resolve().parents[2]
        os.environ["BDP_SCHEMA"] = str(root / "specs/generated" / profile / "set1.schema.json")
    if name == "provider":
        binary = shutil.which("bdp-check")
        if not binary:
            parser.error("install the provider checker before running its tests")
        os.environ["BDP_CHECK_BIN"] = binary
    if name == "service":
        os.environ["V3_CORE_PROFILE"] = "named"
    path = Path(pattern)
    tests = unittest.defaultTestLoader.discover(
        str(path.parent), path.name, top_level_dir="."
    )
    passed = []

    class Receipt(unittest.TextTestResult):
        def addSuccess(self, test):
            super().addSuccess(test)
            passed.append(test.id())

    result = unittest.TextTestRunner(verbosity=2, resultclass=Receipt).run(tests)
    if not result.wasSuccessful():
        return 1
    if result.testsRun < minimum or result.skipped:
        parser.error(f"{name} requires at least {minimum} tests and no skips")
    if os.environ.get("RUNNER_TEMP"):
        (Path(os.environ["RUNNER_TEMP"]) / f"passed-{name}.json").write_text(json.dumps(passed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
