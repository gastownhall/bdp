"""Check the three Stdlib read signatures and materialize scope probes offline."""

import json
import re
import subprocess

from .frozen import digest
from .oracle import pin
from .service_cases import decode, require
from .set1_stdlib import scope_variants

SOURCE = "366a26530d57fc825105125b817f463af7bfc7c0"
FILE = "specs/src/packages/stdlib/stdlib.lumen.md"
SIGNATURES = {
    "query": ["where", "sort?", "select?", "limit?"],
    "count": ["where?"],
    "search": ["text", "where?", "mode", "select?", "limit?"],
}
EXAMPLES = {
    "query": {"where": {"kind": "all", "of": []}},
    "count": {},
    "search": {"text": "migration"},
}


def probes(text):
    """Restricted to the pinned one-parameter-per-line declarations."""
    rows = []
    for op, expected in SIGNATURES.items():
        blocks = re.findall(rf"^fn {op}\(\n(.*?)^  \)", text, re.MULTILINE | re.DOTALL)
        require(len(blocks) == 1, op + " declaration")
        params = []
        for line in blocks[0].splitlines():
            line = line.strip()
            if line and not line.startswith("---"):
                params.append(line.partition(":")[0].strip())
        require(params == expected, op + " signature drift")
        values = re.findall(rf"^\| `{op}` \| `(.+)` \|$", text, re.MULTILINE)
        require(
            len(values) == 1 and decode(values[0]) == EXAMPLES[op],
            op + " example drift",
        )
        for variant, args in scope_variants(EXAMPLES[op]).items():
            rows.append(
                {
                    "case": f"{op}/scope/{variant}",
                    "arguments": args,
                    "expect": "scope-binding-accepted"
                    if variant == "omitted"
                    else "bare-400-invalid-parameter",
                }
            )
    return rows


def verify():
    def read(path):
        return subprocess.check_output(
            ["git", "-C", pin()["repo"], "show", SOURCE + ":" + path]
        )

    raw = read(FILE)
    protocol = read("specs/src/protocol.lumen.md")
    require(b"[call-local-scope]" in protocol, "missing Protocol rule")
    return {
        "source": SOURCE,
        "stdlibSHA256": digest(raw),
        "protocolSHA256": digest(protocol),
        "runtime": "not-run",
        "signatures": SIGNATURES,
        "cases": probes(raw.decode()),
    }


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
