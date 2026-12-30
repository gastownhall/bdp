---
layout: default
title: Beads Protocol
---

Agents and people working on the same project need to share two things: the **work** to be done and the **knowledge** behind it. The Beads Protocol (BDP) is an open way to store, read and connect both, using ordinary HTTP and JSON.

In BDP, an issue, a project policy and the reason behind a decision are all *beads*: typed records with their own identity, connected in a graph. Any tool that speaks the protocol can read a bead, check its type and follow its connections, without knowing what database sits behind the server.

**[Get started on GitHub](https://github.com/gastownhall/bdp#readme)** · [Read the specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md)

## Work ends. Knowledge stays.

Take a project's code flow policy: where to branch from, where to send a pull request and which checks must pass.

Changing that policy is work. Someone claims it, does it and closes it. The policy itself is different. It's never "done", and closing it wouldn't mean anything. It has to stay around, stay findable and change as the project does.

So they are two different beads, and they're connected:

- An **issue** tracks the work of changing the policy.
- A **memory** holds the policy itself.
- The issue refers to the memory, so whoever picks up the work can find the policy it depends on.
- The memory can refer to another one that explains *why* the policy exists.

When the conversation ends and the next agent starts fresh, all of it is still there.

## Why a protocol?

A database can store issues and memories. A shared protocol solves the problems that appear when many tools, agents and projects use them together.

**Everyone can use the same data.** A viewer, an agent and a script can all work with the same store, whoever built it.

**You can cite exactly what you read.** Knowledge changes while work is in flight. You can refer to a policy as it is now, or to the exact version you followed. An exact citation never quietly turns into something newer.

**Nobody's work is silently lost.** When two agents edit the same bead, each can say which version it started from. If someone else got there first, the later write can be refused instead of overwriting it.

**Projects can point at each other.** A team policy can live in one place and be cited from many, without copying it into every project.

**You can bring your own types.** Issues and memories are types built on the protocol, not special cases inside it. You can define your own the same way.

**Services can start small.** A service says what it supports, so a simple read-only store and a full-featured one can speak the same protocol.

## Where to go next

| If you want to | Go to |
| --- | --- |
| See the current version, its status and how to try it | [The README](https://github.com/gastownhall/bdp#readme) |
| Learn exactly how BDP works | [The specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md) |
| Test a service or client | [Conformance testing](conformance-testing.md) |
| Track a project's work with Beads | [Beads](https://github.com/gastownhall/beads) |
| Ask a question or suggest a change | [GitHub issues](https://github.com/gastownhall/bdp/issues) or the [Gas Town Hall Discord](https://discord.gg/xHpUGUzZp2) |

---

This page introduces BDP. The [specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md) defines it.
