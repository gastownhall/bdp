import base64
import hashlib
import json
import sys

from gate import BUNDLES, HERE, PINS, VERSION, decode, grade, qualify, require
from copy import deepcopy
from witness.catalog import catalog
from witness.reflected import CAPS
from jsonschema import ValidationError

import subprocess
import yaml
from witness.contract import FLOOR

require(VERSION == qualify.VERSION == "0.2.3-rc.8.1.3", "wire")
for profile in ("full", "stress"):
    data = (HERE / (profile + ".json")).read_bytes()
    require(hashlib.sha256(data).hexdigest() == PINS[profile], "pin")
    planned = decode(data)
    require(qualify.same(qualify.inventory(812, profile), planned), "inventory drift")
    ids = set(planned["ids"])
    require(
        len(ids) == len(planned["ids"]) == {"full": 1328, "stress": 1898}[profile],
        "count",
    )
    if profile == "full":
        full = ids
    else:
        require(full <= ids, "stress omitted a full case")
    print(profile, len(ids), PINS[profile])

require(len(catalog(FLOOR)) == 26, "historical catalog")
rows = catalog()
ops = {r["body"]["memberName"]: r for r in rows.values() if r["type"] == "Operation"}
for profile in ("set1", "combined"):
    source = yaml.safe_load((BUNDLES / profile / "core.yaml").read_text())["operations"]
    require(ops.keys() == source.keys(), "Core inventory")
    for name, decl in source.items():
        require(ops[name]["body"]["about"] == decl["about"], "about drift")
        require(
            qualify.same(
                ops[name]["metadata"]["extern.cli"], decl["$metadata"]["extern.cli"]
            ),
            "hint drift",
        )

for args in ([], ["service", "PG", "https://example.invalid/", "unused"]):
    result = subprocess.run(
        [sys.executable, "-B", str(HERE / "v2/gate.py"), *args], capture_output=True
    )
    require(result.returncode == 2 and b"Traceback" not in result.stderr, "usage hold")

for mount in ("/", "/v-bdp/"):

    def ok(path, body):
        return dict(
            method="GET",
            path=mount + path,
            status=200,
            request=[["BDP-Version", VERSION]],
            response=[
                ["BDP-Version", VERSION],
                ["Content-Type", "application/json"],
                ["Vary", "Accept, BDP-Version"],
            ],
            body=body,
        )

    def fault(status, *vs):
        return dict(
            method="GET",
            path=mount,
            status=status,
            request=[["BDP-Version", v] for v in vs],
            response=[["Content-Type", "application/problem+json"]],
            body=dict(
                type="about:blank",
                title="version",
                status=status,
                retry="never",
                code="invalid-parameter" if status == 400 else "unsupported-version",
            ),
        )

    good = [
        ok("", dict(version=VERSION)),
        ok("", dict(version=VERSION)),
        ok("-/capabilities", CAPS),
        fault(400, "invalid"),
        fault(400, VERSION, VERSION),
        fault(406, "99.0.0"),
    ]
    good[0]["request"] = []
    for kind, name in (("types", "BeadType"), ("operations", "Operation")):
        good.append(ok("-/" + kind, [v for v in rows.values() if v["type"] == name]))
    for row in good:
        row["request"].insert(0, ["Accept", "application/json"])
        row["body64"] = base64.b64encode(json.dumps(row["body"]).encode()).decode()
    for bundle in ("set1", "combined"):
        path = BUNDLES / bundle
        grade(good, mount, path)
        for position in (1, 2, 6, 7, "model", "duplicate", "inline", "wrong-body"):
            bad = deepcopy(good)
            if type(position) == int:
                bad[position]["response"][0][1] = "0.2.3-rc.8.1.2"
            elif position == "model":
                bad[6]["body"][0]["authority"] = "urn:stale:model"
            elif position == "duplicate":
                bad[7]["body"] *= 2
            elif position == "inline":
                bad[7]["body"][0]["body"]["signature"]["success"] = {
                    "kind": "json-type",
                    "jsonSchema": {"kind": "inline", "text": "{}"},
                }
            else:
                bad[1]["body"]["version"] = "0.2.3-rc.8.1.2"
            for row in bad:
                row["body64"] = base64.b64encode(
                    json.dumps(row["body"]).encode()
                ).decode()
            try:
                grade(bad, mount, path)
            except (ValidationError, ValueError):
                continue
            raise AssertionError(position)
        for key, value in (
            ("body64", "e30="),
            ("method", "POST"),
            ("request", []),
            ("path", "/foreign/"),
        ):
            bad = deepcopy(good)
            bad[7][key] = value
            try:
                grade(bad, mount, path)
            except ValueError:
                continue
            raise AssertionError(key)
        print(bundle, mount, "PASS 12 negatives")
