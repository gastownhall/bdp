"""Read frozen inputs for compatibility checks without maintaining duplicate specs."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RC6 = "18a819a45d7d5a73072bb27a7b81c7f0684201e1"
FILES = {
    "core": "specs/src/core/core.lumen.md",
    "basis": "specs/src/core/basis.lumen.md",
    "sketch": "docs/design/basis/core-package.lumen.md",
}


def read(name):
    result = subprocess.run(["git", "show", f"{RC6}:{FILES[name]}"], cwd=ROOT,
                            stdout=subprocess.PIPE)
    if result.returncode:
        sys.exit("RC6 history required. Run git fetch origin tag bdp-core-0.2.3-rc6")
    return result.stdout


if __name__ == "__main__":
    sys.stdout.buffer.write(read(sys.argv[1]))
