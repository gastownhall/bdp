"""Run one V3 suite in its own process and reject missing or skipped coverage."""

import argparse
import os
import shutil
import unittest
from pathlib import Path

# Ratchet these floors when expanding the baseline. New cases run automatically.
SUITES = {
    "issue": ("issue", "test_issue.py", 25),
    "client": ("client", "witness/test*.py", 20),
    "service": ("service", "witness/test*.py", 101),
    "provider": ("service", "test_provider.py", 20),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    name = parser.parse_args().suite
    directory, pattern, minimum = SUITES[name]
    os.chdir(Path(__file__).resolve().parent / directory)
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
    result = unittest.TextTestRunner(verbosity=2).run(tests)
    if not result.wasSuccessful():
        return 1
    if result.testsRun < minimum or result.skipped:
        parser.error(f"{name} requires at least {minimum} tests and no skips")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
