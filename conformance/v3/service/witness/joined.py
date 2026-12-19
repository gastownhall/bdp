"""Verify the exact RC5.1 source and generator outputs before live replay."""

import json
import sys
from pathlib import Path

from .frozen import digest
from .rc51 import AUTHORITY, LOCK, VERSION, snapshot

BUILD = "0f52b3a482fbf9c87f0ef95a4354c559725b0f12"
MANIFEST = "37f4ffc8bc69a35bf56836df1042c03ce85713e87d41f2a46570e59ce5b191d1"


def verify(folder):
    source = snapshot(BUILD)
    if source != {**json.loads(LOCK.read_bytes()), "source": BUILD}:
        raise ValueError("joined source drift")
    raw = (folder / "manifest.json").read_bytes()
    if digest(raw) != MANIFEST:
        raise ValueError("unreviewed fixture manifest")
    manifest = json.loads(raw)
    if manifest["packageAuthority"] != AUTHORITY:
        raise ValueError("fixture authority drift")
    hashes = {
        "specs/src/" + k + ".lumen.md": v
        for k, v in source["sha256"].items()
        if k.startswith(("packages/core/", "packages/package/"))
    }
    if {s["path"]: s["sha256"] for s in manifest["sources"]} != hashes:
        raise ValueError("input hashes differ")
    files = {}
    for name, expected in manifest["sha256"].items():
        data = (folder / name).read_bytes()
        if digest(data) != expected:
            raise ValueError("fixture drift: " + name)
        files[name] = json.loads(data)
    ops = files["operations.json"]
    if {k: v["transport"] for k, v in ops.items()} != {
        "core/" + k: v["transport"] for k, v in source["members"].items()
    }:
        raise ValueError("transport mapping drift")
    if {k: v["limits"] for k, v in ops.items() if v.get("limits") is not None} != {
        "core/list": "#/$defs/ListLimits"
    }:
        raise ValueError("limits mapping drift")
    fragment = files["adapter-cases.json"]["candidate"]["installedListBodyFragment"]
    if (
        fragment["packageAuthority"],
        fragment["memberName"],
        fragment["limitsFor"],
    ) != (AUTHORITY, "list", VERSION):
        raise ValueError("installed list identity drift")
    return {
        "build": BUILD,
        "manifest": MANIFEST,
        "outputs": manifest["sha256"],
        "runtime": "unverified",
    }


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1])), indent=2))
