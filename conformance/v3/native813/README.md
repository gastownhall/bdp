# RC8.1.3 native conformance

Run from the repository root with Python 3.11 and the dependencies in
[client](../client/requirements.txt) and [service](../service/requirements.txt).
Use fresh output paths. Keep the exact checkout, command, return status,
stdout, stderr and output files together. These checks select
`0.2.3-rc.8.1.3`. The number 812 is a seed.

## Offline controls

```sh
python3.11 -B conformance/v3/native813/v2/controls.py
```

CI compares all ordered case IDs with the pinned inventories, verifies
the Core descriptions and CLI hints, retains the 8.1.1 catalog and
exercises both mounts against both generated schemas. Altered selectors,
requests, encoded bodies, authorities, duplicate identities and
retired inline schema shapes must fail. These are synthetic checks.

## Client

Use an absolute path to a trusted executable on a disposable runner.
The harness runs real commands against local synthetic peers.

```sh
python3.11 -B conformance/v3/native813/v2/gate.py client full "$CLIENT" run-full
python3.11 -B conformance/v3/native813/v2/gate.py client stress "$CLIENT" run-stress
```

Full has 1,328 cases across both mounts. Stress includes full and adds
570 cases. Require a zero exit with complete evidence. A consistent
report with discrepancies returns 1. Blocked-only reports, usage errors
and invalid receipts return 2. Treat any exception or incomplete run as
a hold. Preserve inventory.json, replay.json, report.json and both
mounts' observations.json. The verifier checks the harness's reported
results for consistency. Independent reviewers still need the observations.

The synthetic catalog uses intrinsic members, digest revisions and
explicit placement. Passing cannot establish support for every durable
installation, placement conflict or serialization. The general
[client harness](../client/README.md) retains its separate version floor.

## Service

Start a disposable service separately. Use a fresh path for each capture.

```sh
python3.11 -B conformance/v3/native813/v2/gate.py service PG http://127.0.0.1:8080/ root.json
python3.11 -B conformance/v3/native813/v2/gate.py service PG_M http://127.0.0.1:8080/v-bdp/ mounted.json
```

Use PG, DOLT, CEDAR or INDIGO as the run label. Append _M for the mounted
path. Use the matching loopback URL with a port and trailing slash.
The runner makes eight anonymous GETs. It records the default and
selected root, capabilities, malformed, repeated and unavailable selectors,
Types and Operations, including response bytes. A zero result requires
both schema checks to pass. A hold returns 2. Keep the capture private
when it contains local data. A saved file alone does not indicate success.

The read check requires unpaged inventories. It does not establish
complete membership, historical pin fidelity, writes, authorization,
or interoperability with a particular client.
