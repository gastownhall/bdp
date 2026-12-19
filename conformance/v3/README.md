# V3 conformance

**Have a running provider?** [Install `bdp-check` and check its public scope URL](service/GET.md) with anonymous GETs only.

- [Service](service/README.md) owns the independent HTTP runner, specification-derived cases, local fixtures and replay instructions.
- [Service metadata](metadata/README.md) covers RC7 discovery, flags and Call settlement separately from frozen profiles.
- [Client](client/README.md) tests projected CLIs against a disposable peer.

Run each suite from its own directory so its local Python modules resolve independently.
Both are opt-in. A passing test of the harness says nothing about a deployed provider.
The [existing Rust gate](../README.md) remains in place.
