# Beads Protocol (BDP)

**An open protocol for the work and knowledge that people, agents, and systems share.**

BDP gives each bead a URL. A browser can read a project policy as Markdown, and a script can request the same policy as JSON over HTTP.

> **Status:** draft. The working edition is **BDP 0.2.3**, wire version `0.2.3-rc.8.1.3`. Expect breaking changes before 1.0. See [where things stand](#where-things-stand).

This repository holds the specification, its machine-readable schemas and conformance tests.

[Beads and BDP](#beads-protocol-bdp-and-beads) · [Example](#an-example) · [Packages](#packages) · [Try it](#try-it) · [Read the spec](#read-the-spec) · [Qualification](QUALIFICATION.md) · [Contributing](#contributing)

## Beads Protocol (BDP) and Beads

[Beads](https://github.com/gastownhall/beads) gave coding agents a place to keep track of their work. Work is organized as a graph of beads called *issues* that are interconnected by relationships called *dependencies*. The issue/dependency graph is simple, self-descriptive, and most importantly, effective for driving and monitoring deterministic execution across agents.

People, agents, and systems work with Beads through a common CLI (`bd`), which uses Dolt as its default storage provider. The CLI has proven to be natural for agents to interact with, and the storage system has support for versioning, sync, and federation.

With Beads, the CLI and storage engine work together as a single system.

With BDP, clients and services communicate through an open protocol, so they can evolve independently.

A BDP service can be backed by a general-purpose database, a versioned repository, a file system directory, or an adapter to an existing work management or information system. The protocol defines how clients interact with the data and leaves storage choices to the service.

Any software that sends BDP requests over HTTP can be a client. To give people, agents, and systems a common command line for working with bead graphs, BDP defines how to map a service’s types and operations to commands, arguments, and flags. The same CLI can adapt to each service it connects to.

BDP builds on the web. Each bead is an HTTP resource with a URL you can open in a browser, share with a teammate, or pass to an agent. For example, `GET /issues/42` reads a bead, while `GET /-/list` lists beads. The `/-/` in the URL sets protocol actions apart from bead IDs.

Clients use GET for reads and POST for changes or calls that need a request body.

BDP embraces the native languages of people, agents, and systems. Clients and services exchange structured data using JSON, JSON Lines (JSONL), and Server-Sent Events (SSE).

Markdown is equally fundamental to BDP. People and agents can read the same document, while structured YAML or JSON front matter gives software deterministic access to its contents. Even BDP packages, which define new bead types and operations, are Markdown documents.

BDP returns Markdown by default for common reads. Clients can request other supported formats using the HTTP `Accept` header.

BDP extends the Beads model with seven fundamental capabilities.

1. **Federated Work and Knowledge Graphs**. A bead can refer to a bead on another service. An issue in one team's tracker can point to a design note in another team's repository.
1. **Storage Neutrality**. A client can use the same commands to read beads from a database, a directory of files, or an existing issue tracker. Each service decides how to store and retrieve its data.
1. **Data Versioning and Provenance**. On a versioned service, a reference can follow the latest state of a bead or pin a specific revision. Provenance can record who contributed to a change.
1. **User-Defined Bead Types**. Teams can define the data a bead holds and how it relates to other beads. A team might define a decision with a title, a rationale, and links to the issues it affects.
1. **User-Defined Operations**. A service can offer actions specific to its domain, such as approving a decision. Clients can discover what each operation does, what arguments it accepts, and what it returns.
1. **Packages**. A package groups related types and operations so other teams can reuse them. A person who learns those operations or an agent trained to use them can apply that knowledge on any service that installs the package.
1. **Canonical CLI Projection**. BDP-aware CLIs turn installed packages into commands, using operation descriptions for help and parameters for flags. For example, installing a package as `decisions` can give users a `bdp decisions approve` command without a client update.

Every BDP service supports six basic GET requests. You can open the service root, check its capabilities, discover its types and operations, list beads, and read an individual bead. Try them in a browser, with `curl`, or from a program.

Beyond that common starting point, each service advertises what it supports. A read-only directory of notes and a versioned issue tracker can both speak BDP, even if only the tracker offers revision history and a live change feed.

## An Example

Let's look at a simple example involving beads that represent work and knowledge. Take a project's code flow policy: where to branch from, where to send a PR, which checks must pass. Agents need it while they work, so it's tempting to file it as an issue. But what does it mean to close a policy? And if a task depends on it, is that task blocked forever?

Updating the policy is work you can finish. The policy itself is knowledge that has to stay around. You want an **Issue** for the change, a **Memory** for the policy and a link between them.

```mermaid
graph LR
  A["Issue<br/>Adopt the new code flow"] -->|blocked by| B["Issue<br/>Create the integration branch"]
  A -.->|refers to| C["Memory<br/>Code flow policy"]
  C -.->|refers to| D["Memory<br/>Why we use an integration branch"]
```

Suppose a versioned BDP service hosts this graph at `https://beads.example/team/`. Every bead has a URL, and a plain `GET` returns Markdown that a person or an agent can read. The examples below show selected fields from the same policy.

```http
GET /team/policies/code-flow
```

```markdown
---
type: memory/policy
title: Code flow policy
$bdp:
  id: {id: policies/code-flow, rev: r7}
  bodyProperty: body
---
Branch from `main`. Merge only after CI passes.
```

Ask for JSON to see the same data as a record.

```http
GET /team/policies/code-flow
Accept: application/json
```

```json
{
  "id": { "id": "policies/code-flow", "rev": "r7" },
  "type": "memory/policy",
  "body": {
    "title": "Code flow policy",
    "body": "Branch from `main`. Merge only after CI passes."
  }
}
```

To change it safely, call the service's `update` operation and say which revision you read. Operations have addresses too, listed at `/-/operations`. In this example the service lists Core’s `update` operation at `core/update`.

```http
POST /team/core/update/-/call
Content-Type: application/json
```

```json
{
  "arguments": {
    "target": { "id": "policies/code-flow" },
    "ifRevision": "r7",
    "body": {
      "kind": "merge",
      "value": { "body": "Branch from `integration`. Merge only after CI passes." }
    }
  }
}
```

If `r7` is still current, the policy moves to a new revision. If not, you get a `412` with the code `revision-mismatch`, and the policy is untouched. Either way, work that cited the old policy can still read it for as long as the service retains that revision:

```http
GET /team/policies/code-flow?revision=r7
```

## Packages

The BDP kernel brings together Protocol, Model, Core and the CLI specification. Model describes types and operations. Core defines common actions on beads. Protocol carries them over HTTP, and the CLI maps them to commands.

Services can add optional packages such as Stdlib for queries and graph traversal, Issue for work tracking, Memory for durable knowledge, and Annotation for labels and comments. You can also define your own. [Understanding BDP](docs/understanding-bdp.md) explains how these pieces fit together.

## Try it

The [bdp-rs project](https://github.com/donnabox/bdp-rs#readme) maintains the reference client and service. Check its setup instructions and supported features before trying the example above. The example assumes a versioned service with Issue, Memory and Core Update installed.

## Where things stand

**The specification leads development.** This repository defines BDP and maintains its schemas and conformance tests. [bdp-rs](https://github.com/donnabox/bdp-rs) follows the specification closely. [Beads](https://github.com/gastownhall/beads) brings BDP into the existing Beads ecosystem. Each project documents the features it currently supports.

## Read the spec

Start with the [specification guide](specs/README.md). The sources are Markdown with Lumen declarations. You can read them without installing a compiler.

| To | Start with |
| --- | --- |
| Understand the model and HTTP routes | [Understanding BDP](docs/understanding-bdp.md) |
| Build a service | [Protocol](specs/src/protocol.lumen.md) and [Core](specs/src/packages/core/core.lumen.md) |
| Build a CLI | [CLI specification](specs/src/bdp-cli.lumen.md) |
| Define types and operations | [Model](specs/src/packages/model/model.lumen.md) |
| Validate payloads or generate code | [Schemas and operation catalog](specs/generated/set1/) |
| Test an implementation | [Conformance guide](conformance/v3/README.md) |

The first implementation of BDP drew on the [Memory Beads proposal](https://github.com/gastownhall/beads/issues/5877) and the ideas in [Extending Beads](https://blog.gascity.com/posts/extending-beads-memories-versions-and-the-wire-protocol/). This specification supersedes the earlier protocol and describes the contract for new implementations.

## Contributing

Read the [authoring guide](specs/authoring.md) before changing the specification. Bring questions and ideas to [GitHub issues](https://github.com/gastownhall/bdp/issues) or the [Gas Town Hall Discord](https://discord.gg/xHpUGUzZp2).

## License

[MIT](LICENSE)
