"""Supplement the frozen five-operation replay with RC6 limit envelope checks."""

import json
import sys
from pathlib import Path

from .service_cases import decode


def mismatches(report):
    expected = [400, "invalid-parameter", None]
    return {
        key: report["refusals"][key]
        for key in ("bound.-1", "bound.1001")
        if report["refusals"][key] != expected
    }


if __name__ == "__main__":
    evidence = decode(Path(sys.argv[1]).read_bytes())
    errors = mismatches(evidence)
    print(json.dumps({"beads": evidence["beads"], "failures": errors}))
    sys.exit(int(bool(errors)))
