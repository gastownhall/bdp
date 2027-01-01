---
layout: default
type: documentation/overview
title: Understanding BDP
---

# Understanding BDP

This guide explains wire version `0.2.3-rc.8.1.3`. The [specification](https://github.com/gastownhall/bdp/blob/main/specs/README.md) defines the contract.

In the [README example](https://github.com/gastownhall/bdp#an-example), an agent picks up an issue asking it to change the team’s code flow policy. The issue and the policy are separate beads. How can the agent find the policy, tell which version it read, and avoid overwriting another agent’s work?

## Three ideas behind BDP

1. **Beads are web resources.** Open a bead’s URL in a browser or read it with HTTP GET. When a service returns an ETag, a client can send it back in `If-None-Match` to check whether a cached response is still current.
2. **References connect beads across services.** An issue can refer to the policy by its ID, `policies/code-flow`. At a service rooted at `https://beads.example/team/`, that ID resolves to `https://beads.example/team/policies/code-flow`. If another service hosts the policy, the reference supplies that service’s base URL. Following the link still requires access to the policy.
3. **Services describe themselves over HTTP.** Start at the service’s base URL. From there you can explore its capabilities, types, operations, and beads with GET requests. People can read the Markdown in a browser. Agents and systems can parse the structured front matter in the same document or request JSON.

## The model

| Term | What it means |
| --- | --- |
| **Scope** | A store identified by a base URL. Each bead ID is unique within that store. |
| **Bead** | A record with an ID, a type, a JSON body and open metadata. |
| **Type** | A named schema for a bead's body. Types can refine other types: `Policy` is a `Constraint`, which is a `Memory`. |
| **Reference** | A bead ID, optionally qualified by a scope. Without a scope, the ID refers to a bead in the current store. |
| **Relationship** | A typed link with rules, such as "no cycles" or "one per pair". It's stored in the bead that owns it. |
| **Revision** | An opaque token for one immutable state of one bead. Compare revisions for equality only. |
| **Provenance** | Who made a change, when and with what message. Caller claims stay separate from authenticated facts. |
| **Pinned reference** | A reference that names a particular revision. It continues to identify that state even after the bead changes. |
| **Operation** | A named, typed action such as `update` or `remember`. Services list the ones they offer. |
| **Package** | A versioned set of types and operations that a service installs. |

## The protocol

Every service supports six basic reads. The paths below are relative to the service’s base URL.

| Request | Returns |
| --- | --- |
| `GET /` | What this service is and which BDP version it speaks |
| `GET /-/capabilities` | Its features and limits |
| `GET /-/types` | Installed types |
| `GET /-/operations` | Installed operations |
| `GET /-/list` | Current beads, with simple filters |
| `GET /{id}` | The current representation of a bead |

On a versioned service, append `?revision=<token>` to the bead’s URL to read a specific revision. For example, `/policies/code-flow?revision=r7` asks for exactly `r7`. If the service no longer retains it, the read fails. A service can support pinned reads without offering a browsable history.

Check the service’s capabilities before using these additional routes.

| Request | Adds |
| --- | --- |
| `GET /{opPath}/-/call` | Invoke an eligible safe operation with arguments in the query string |
| `POST /{opPath}/-/call` | Invoke an operation with a request body, including operations that change data |
| `GET /{id}/-/revisions` | A bead's history |
| `GET /-/changes` | A feed of changes as JSON Lines, with optional server-sent events |
| `GET /-/export`, `POST /-/import` | Backup and restore |

`/-/` separates protocol actions from bead IDs, so the two never collide. The six standard reads default to Markdown and return JSON on request. [Protocol](https://github.com/gastownhall/bdp/blob/main/specs/src/protocol.lumen.md) has the full rules for errors, caching, authentication, retries and streaming.

For the policy change, the agent reads the policy’s revision and passes it as `ifRevision` to Core Update. If someone has edited the policy in the meantime, the service returns HTTP 412 (`revision-mismatch`). The agent can then read the new version and reconcile the edits. [See the requests and responses in the README](https://github.com/gastownhall/bdp#an-example).

## Packages

Model and Core form the package layer of the BDP kernel. Protocol defines the HTTP contract. The CLI specification describes how clients turn those contracts into commands.

A project can add optional packages to the same service. For example, Issue tracks the work of revising a policy, Memory holds the policy, and Annotation lets a reviewer comment on either bead.

| Package | What it adds |
| --- | --- |
| [Model](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/model/model.lumen.md) | The type system: beads, relationships, operations and packages |
| [Core](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/core/core.lumen.md) | `show`, `list`, `create`, `update` and `delete` for any bead, plus the [wire formats](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/core/wire.lumen.md) |
| [Stdlib](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/stdlib/stdlib.lumen.md) | Query, search, graph traversal and counting |
| [Issue](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/issue/rc7/issue.lumen.md) | Tasks, bugs and epics, with dependencies, ready work, claims and leases |
| [Memory](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/memory/rc7/memory.lumen.md) | Durable knowledge, plus policies, requirements and other constraints |
| [Annotation](https://github.com/gastownhall/bdp/blob/main/specs/src/packages/annotation/rc7/annotation.lumen.md) | Labels and comments |

Issue, Memory, and Annotation have their own versions. Stdlib currently follows the kernel’s version schedule. The plan is to version it independently so its operations can evolve faster.
