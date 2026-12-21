# V3 conformance

[RC7 provider matrix and discrepancy register](qualification/README.md)

**Current milestone** · [Issue dependencies in Beads CI](PLAN.md). [Check the pilot](issue/README.md#milestone-checkpoint) from a clean checkout.

**Have a running provider?** [Install `bdp-check` and check its public scope URL](service/GET.md) with anonymous GETs by default. Use `--read-calls` for Core and Stdlib reads.

- [Public Set 1](../../scripts/set1/PUBLIC.md) checks the current schema and operation catalog offline.
- [Combined RC7 draft](COMBINED.md) adds Annotation, Issue and Memory with a compiler-free verification gate.
- [Recovery](recovery/README.md) exercises faithful restore and atomic replay against local SQLite fixtures.
- [Issue sync](issue-sync/README.md) exercises the experimental four-member contract against offline stores.
- [Service](service/README.md) owns the independent HTTP runner, specification-derived cases, local fixtures and replay instructions.
- [Service metadata](metadata/README.md) covers RC7 discovery, flags and Call settlement separately from frozen profiles.
- [Issue](issue/README.md) maps Beads behaviors to the RC7 draft and grades independent package traces.
- [Client](client/README.md) tests projected CLIs against a disposable peer.

## CI

The `conformance-v3` job runs on every CI build, including editorial changes.
The aggregate `verify` job requires it to pass. It checks the harnesses, the
frozen RC6 operation bindings and the installed checker against local peers.
It does not qualify a deployed service or run a product CLI. The [Rust
gate](../README.md) remains independent.

To reproduce from the repository root, use a full Git checkout so the
witnesses can read their pinned historical inputs.

```sh
tmp=$(mktemp -d)
python3.11 -m venv "$tmp/env"
. "$tmp/env/bin/activate"
python -m pip install -r conformance/v3/client/requirements.txt -r conformance/v3/service/requirements.txt ./conformance/v3/service
python -m pip check
python -B conformance/v3/set1_gate.py
(cd conformance/v3/recovery && python -B run.py --controls && python -B exercise.py > "$tmp/recovery.json" && python -B run.py --grade "$tmp/recovery.json")
python -B conformance/v3/metadata/retention.py
python conformance/v3/ci.py client
python conformance/v3/ci.py service
python conformance/v3/ci.py issue
python conformance/v3/issue/checkpoint.py
(cd conformance/v3/service && python -m witness.rc6_reads fixtures/rc6)
python conformance/v3/ci.py provider
```

Each suite runs in a separate process to isolate its imports. Skips fail
the job. The minimum counts are 25 Issue, 20 client, 91 service and 20 provider
checker tests. Raise the corresponding minimum in `ci.py` when adding tests.

The parallel [Python client job](../../python/README.md) runs a real
projected CLI against the frozen client suite. Its evidence is separate
from the harness self-tests and live provider qualification.
