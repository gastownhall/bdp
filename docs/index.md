---
type: documentation/web
layout: protocol
title: Beads Protocol
---

With the Beads Protocol (BDP), you can connect the **work** your team needs to do with the **knowledge** behind it. An issue tracker and a coding agent can read the same project policy over HTTP, each choosing Markdown or JSON.

In BDP, an issue, a project policy, and the reason behind a decision are all *beads*. Each bead is a typed record with its own identity and can link to other beads in a graph. Any tool that speaks the protocol can read a bead, check its type and follow its connections, without knowing what database sits behind the server.

**[Try the Rust playground](https://donnabox.github.io/bdp-rs/playground/)** · **[Get started on GitHub](https://github.com/gastownhall/bdp#readme)** · [Read the specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md)

## Work ends. Knowledge stays.

Imagine your team decides to start new branches from `integration` instead of `main`. An agent picks up the **issue** to change the team's code flow policy.

The issue links to a **memory** that holds the policy. The agent updates the policy, links it to the decision explaining why the team changed course, and closes the issue.

A week later, another agent starts with an empty conversation. Which branch should it use? It can read the current policy and follow the link to find out why. It never needs to see the original conversation.

[See how the agent reads and updates the policy using BDP](https://github.com/gastownhall/bdp#an-example).

## Why a protocol?

A database can store issues and memories. A shared protocol solves the problems that appear when many tools, agents and projects use them together.

**Everyone can use the same data.** A viewer, an agent and a script can all work with the same store, whoever built it.

**You can cite exactly what you read.** A link to the policy takes you to the current version. On a versioned service, you can also pin a reference to the revision you followed. A pinned reference never silently takes you to a newer version.

**Agents can guard against conflicting edits.** On a versioned service, an agent can ask to update the policy only if the revision it read is still current. If someone else changed it first, the service refuses the edit.

**Projects can point at each other.** A team policy can live in one place and be cited from many, without copying it into every project.

**You can bring your own types.** Issues and memories are types built on the protocol, not special cases inside it. You can define your own the same way.

**Services can start small.** A service says what it supports, so a simple read-only store and a full-featured one can speak the same protocol.

## Where to go next

| If you want to | Go to |
| --- | --- |
| See the current version, its status and how to try it | [The README](https://github.com/gastownhall/bdp#readme) |
| Explore the model, HTTP routes and packages | [Understanding BDP](understanding-bdp.md) |
| Learn exactly how BDP works | [The specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md) |
| Test a service or client | [Conformance testing](conformance-testing.md) |
| Track a project's work with Beads | [Beads](https://github.com/gastownhall/beads) |
| Ask a question or suggest a change | [GitHub issues](https://github.com/gastownhall/bdp/issues) or the [Gas Town Hall Discord](https://discord.gg/xHpUGUzZp2) |

---

This page introduces BDP. The [specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md) defines the protocol.
