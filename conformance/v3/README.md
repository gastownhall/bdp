# V3 conformance

See the [checker inventory](CHECKERS.md) for reusable evidence and outstanding provider checks.

Use the [seeded client harness](client/README.md) to check a single shipping executable without a provider.

## Choose the contract first

The current [Protocol](../../specs/src/protocol.lumen.md#discovery-version)
uses `0.2.3-rc.8.1.3`. The manifest profile `rc7-model-experiment`
identifies a bundle format. Package versions, historical authority prefixes
and that profile never select a wire version.

| Check | What a pass establishes |
| --- | --- |
| [Reflected CLI product gate](client/README.md#reflected-cli-product-gate) | Required from RC8.1.2 onward. Both client binaries must discover and run domain commands. Check ordinary bindings or explicit placements separately on both services and mounts. |
| [Selected discovery](service/README.md#selected-discovery) | Protocol root and capabilities examples agree with both committed schemas and the selected-version controls. Offline only. |
| [Set 1](../../scripts/set1/PUBLIC.md) and [combined](COMBINED.md) gates | Source and package consistency, including the nine intrinsic bindings. These checks do not send requests. |
| [Installed bdp-check](service/GET.md) | Frozen RC6 compatibility, including the optional read Calls. |
| [Legacy discovery witnesses](service/README.md#legacy-023-discovery) | Earlier `0.2.3` discovery with `links.serviceMeta` and `sys/capabilities`. |
| [Metadata corpus](metadata/README.md) and [provider matrix](qualification/README.md) | Separate historical RC7 experiments. |

For a service claim, record the actual implementation, scope, selected
version and capabilities. Exercise the [mandatory reads and advertised
behavior](../../specs/src/protocol.lumen.md#s7-4) on that service. No
single check above qualifies a product.

## Other entrypoints

- [Public Set 1](../../scripts/set1/PUBLIC.md) checks the current schema and operation catalog offline.
- [Combined review build](COMBINED.md) adds Annotation, Issue and Memory with a compiler-free verification gate.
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
python -B conformance/v3/combined_gate.py
(cd conformance/v3/recovery && python -B run.py --controls && python -B exercise.py > "$tmp/recovery.json" && python -B run.py --grade "$tmp/recovery.json")
python -B conformance/v3/metadata/retention.py
python conformance/v3/ci.py client
python conformance/v3/ci.py service
python conformance/v3/ci.py issue
python conformance/v3/issue/checkpoint.py
(cd conformance/v3/service && python -m witness.rc6_reads fixtures/rc6)
python conformance/v3/ci.py provider
python conformance/v3/ci.py model-set1
python conformance/v3/ci.py model-combined
```

Each suite runs in a separate process to isolate its imports. Skips fail
the job. The minimum counts are 135 Issue, 108 client, 104 service and 20 provider
checker tests, plus 29 Model tests per profile. See the [PR evidence rules](../quality/README.md#before-merging)
for mapping changed specs to passing cases. Raise the corresponding minimum in `ci.py` when adding tests.

The parallel [Python client job](../../python/README.md) checks the installed
SDK, runs the current harness controls and exports the full expected inventory.
Real product verdicts require invoking the suite on each candidate separately.
