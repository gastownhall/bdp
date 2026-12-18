# V3 conformance

- [Service](service/README.md) owns the independent HTTP runner, specification-derived cases, local fixtures and replay instructions.
- [Client](client/README.md) tests projected CLIs against a disposable peer.

Run each suite from its own directory so its local Python modules resolve independently.
Both are opt-in. A passing test of the harness says nothing about a deployed provider.
The [existing Rust gate](../README.md) remains in place.
