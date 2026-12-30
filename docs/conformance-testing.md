---
layout: default
title: Conformance testing
---

BDP comes with tests for the services, clients and packages that implement it. When an implementation and the specification disagree, the specification and its tests decide.

**Start with the [conformance guide](https://github.com/gastownhall/bdp/blob/main/conformance/v3/README.md).** It lists the available checks, what a pass on each one proves and how to run it.

| If you want to | Go to |
| --- | --- |
| Test a service | [Service checks](https://github.com/gastownhall/bdp/blob/main/conformance/v3/service/README.md) |
| Test a client or CLI | [Client checks](https://github.com/gastownhall/bdp/blob/main/conformance/v3/client/README.md) |
| Validate payloads against the published schemas | [Offline schema verification](https://github.com/gastownhall/bdp/blob/main/scripts/set1/PUBLIC.md) |
| Check the older compatibility API | [Rust gate](https://github.com/gastownhall/bdp/blob/main/conformance/README.md) |
| Report a gap or a wrong result | [GitHub issues](https://github.com/gastownhall/bdp/issues) |

Some checks write to the service they test, so use a disposable store.

No single check qualifies a product. When you publish a result, say which implementation, protocol version and features you tested.

[Back to the Beads Protocol](index.md)
