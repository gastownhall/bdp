"""Independent source check for the RC5.1 five-operation profile."""

import json
import re
import subprocess

from .frozen import ROOT, digest
from .oracle import pin

SOURCE = "b52fd77d10d19a0115e2d83ad36012e9c4c2a300"
AUTHORITY = {
    "scope": "uri",
    "id": "https://pkg.gastownhall.dev/core",
    "rev": "71e0cc743517af5233f83bbafad309e82c92ad11",
}
VERSION = "0.2.3"
LOCK = ROOT / "fixtures/rc51/source.json"


def snapshot(source=SOURCE):
    def read(rev, path):
        return subprocess.check_output(
            [
                "git",
                "-C",
                pin()["repo"],
                "show",
                rev + ":specs/src/" + path + ".lumen.md",
            ]
        )

    paths = [
        "protocol",
        "packages/core/core",
        "packages/core/wire",
        "packages/package/package",
        "packages/package/expressions",
        "packages/package/distribution",
        "packages/package/values",
    ]
    docs = {k: read(source, k) for k in [*paths, "packages/stdlib/stdlib"]}
    for k in paths:
        if docs[k] != read(AUTHORITY["rev"], k):
            raise ValueError("authority content differs: " + k)
    core = docs["packages/core/core"].decode()
    if not core.startswith("---\npackage: core\nversion: " + VERSION + "\n"):
        raise ValueError("wrong Core package")
    paths = re.findall(r"^---bdp.path: core/(\w+)$", core, re.MULTILINE)
    if sorted(paths) != ["create", "delete", "list", "show", "update"]:
        raise ValueError("Core operation inventory changed")
    if re.findall(
        r"^---extern.bdp.limits: (\w+)\n---bdp.path: core/(\w+)$", core, re.MULTILINE
    ) != [("ListLimits", "list")]:
        raise ValueError("unexpected limits declaration")
    return {
        "source": source,
        "fixtureAuthority": AUTHORITY,
        "sha256": {k: digest(v) for k, v in docs.items()},
        "members": {
            k: {
                "transport": "GET" if k == "show" else "Call",
                **({"limitsFor": VERSION} if k == "list" else {}),
            }
            for k in paths
        },
    }


if __name__ == "__main__":
    if snapshot() != json.loads(LOCK.read_bytes()):
        raise SystemExit("source profile drift")
    print(
        "RC5.1 source verified, 7 matching documents, 5 declared members, no runtime evidence"
    )
