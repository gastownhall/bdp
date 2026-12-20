---
layout: default
title: Beads Protocol
---

Beads Protocol (BDP) is an HTTP-based protocol for interacting with beads and
the links between beads. It defines the uniform mechanism for reading,
creating, updating, linking, and deleting beads independent of the type of the
bead (e.g. Issue, Task, Bug) or link (e.g. Dependency, Parent-Child,
Assigned-To).

Beads and links are nominally typed and have a schema for their JSON-valued
properties, but the operations on a bead are consistent across all bead and
link types. This uniformity and adherence to HTTP and JSON norms lowers the bar
of entry for people, systems, and agents to interact with beads.

## Specification

The sole specification authority is
[`specs/`](https://github.com/gastownhall/bdp/tree/main/specs). Start with the
[specification guide](https://github.com/gastownhall/bdp/blob/main/specs/README.md)
and the [generated reference](https://github.com/gastownhall/bdp/tree/main/specs/generated).

Read an exact source revision. Publishing specification source does not upgrade
an implementation or its pinned contract.

## Why a protocol

A protocol carries the two problems no single bead-store implementation can
solve alone: **versioning** — naming and citing exact states of a bead with
tokens that survive copying, syncing, and storage changes — and **federation**
— stores referencing each other's beads and resolving those references.

## Reference implementation

See [bdp-rs](https://github.com/donnabox/bdp-rs) for reference clients and services.

## Conformance

[Run the current conformance suite](conformance-testing.md) or test a separate endpoint with the provider kit.

---

This page is informative. It is not part of the specification and does not
override BDP requirements.
