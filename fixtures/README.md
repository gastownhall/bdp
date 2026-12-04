# `fixtures/` — shared test fixtures

JSON fixtures consumed by the test harnesses and checks under [`../scripts/`](../scripts/README.md) and the conformance tooling under [`../conformance/`](../conformance/README.md). **Nothing here is normative** — these are test inputs, not specification. The specification lives under [`../specs/`](../specs/README.md).

Each subdirectory groups fixtures by the behaviour they exercise — for example `read-update/`, `delete-modes/`, `scope-namespace/`, `atomic-batch/`, `reference-domain/`, `retained-events/`. The files are plain data (expected shapes, candidate payloads, sequences) loaded by the suites; see the consuming script (e.g. `ci-impact-selection.mjs`, `read-cohort-evidence.mjs`) for how a given group is used.

Edit a fixture only alongside the test that reads it; a fixture that drifts from the spec should be fixed as a test change, with the discrepancy filed as an issue in this repo.
