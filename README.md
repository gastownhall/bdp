# Beads Protocol (BDP)

**An open HTTP and JSON protocol for the work and knowledge that agents and people share.**

[Beads](https://github.com/gastownhall/beads) gave coding agents a place to keep track of their work. BDP makes that kind of store something any tool can talk to. An issue, a project policy and the reason behind a decision are all *beads*: typed records with stable IDs, connected in a graph. A viewer, an agent or a script can read a bead, check its type and follow its links without knowing what database sits behind the server.

This repository holds the specification, its machine-readable schemas and the conformance tests.

> **Status:** draft. The working edition is **BDP 0.2.3**, wire version `0.2.3-rc.8.1.3`. Expect breaking changes before 1.0. See [where things stand](#where-things-stand).

[Why BDP](#why-bdp) · [A quick look](#a-quick-look) · [Try it](#try-it) · [The model](#the-model) · [The protocol](#the-protocol) · [Packages](#packages) · [From Memory Beads to BDP](#from-memory-beads-to-bdp) · [Read the spec](#read-the-spec) · [Contributing](#contributing)

## Why BDP

Take a project's code flow policy: where to branch from, where to send a PR, which checks must pass. Agents need it while they work, so it's tempting to file it as an issue. But what does it mean to close a policy? And if a task depends on it, is that task blocked forever?

Updating the policy is work you can finish. The policy itself is knowledge that has to stay around. You want an **Issue** for the change, a **Memory** for the policy and a link between them.

```mermaid
graph LR
  A["Issue<br/>Adopt the new code flow"] -->|blocked by| B["Issue<br/>Create the integration branch"]
  A -.->|refers to| C["Memory<br/>Code flow policy"]
  C -.->|refers to| D["Memory<br/>Why we use an integration branch"]
```

Once work and knowledge share a graph, a few problems show up that a database schema can't solve for you. BDP answers each one:

- **Different tools need the same data.** Every BDP service answers the same reads over plain HTTP, and describes its own types and operations.
- **Knowledge changes while work is in flight.** A reference can follow the current policy or pin the exact revision a PR was written against. A pin returns that revision or fails. It never quietly returns a newer one.
- **Two agents edit the same thing.** A write can name the revision it started from. If someone else got there first, the write is refused and nothing is lost.
- **Knowledge crosses projects.** A reference can name a bead in another store, so a team policy can be cited without copying it into every repo. (The Issue and Memory packages [don't use this yet](#from-memory-beads-to-bdp).)

## A quick look

Suppose a service at `https://beads.example/team/` holds that policy. Every bead has a URL, and a plain `GET` returns Markdown that a person or an agent can read:

```http
GET /team/memories/code-flow
```

```markdown
---
type: memory/Memory
title: Code flow policy
$bdp:
  id: {id: memories/code-flow, rev: r7}
  bodyProperty: body
---
Branch from `main`. Merge only after CI passes.
```

Ask for JSON to get the full record. Both responses are trimmed here:

```http
GET /team/memories/code-flow
Accept: application/json
```

```json
{
  "id": { "id": "memories/code-flow", "rev": "r7" },
  "type": "memory/Memory",
  "body": {
    "title": "Code flow policy",
    "body": "Branch from `main`. Merge only after CI passes."
  }
}
```

To change it safely, call the service's `update` operation and say which revision you read. Operations have addresses too, listed at `/-/operations`. This service has `update` at `actions/update`:

```http
POST /team/actions/update/-/call
Content-Type: application/json
```

```json
{
  "arguments": {
    "target": { "id": "memories/code-flow" },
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
GET /team/memories/code-flow?revision=r7
```

## Try it

[bdp-rs](https://github.com/donnabox/bdp-rs) is the reference implementation, with a `bdp` CLI and a server in one binary. You need Git and a [Rust toolchain](https://rustup.rs). Build it and serve an empty store from a temporary directory:

```sh
git clone https://github.com/donnabox/bdp-rs.git
cd bdp-rs
cargo build --locked -p bdp-cli --bin bdp
target/debug/bdp serve --store "rust:fs:$(mktemp -d)" --rc7 --bind 127.0.0.1:18787
```

In a second terminal, from the same directory, record the policy, file an issue and link the two:

```sh
export PATH="$PWD/target/debug:$PATH"
export BDP_REMOTE=http://127.0.0.1:18787

bdp remember "Code flow policy" --key memories/code-flow \
  --body 'Branch from `main`. Merge only after CI passes.'

bdp create --type issue/task \
  --requested-id '{"kind":"exact","value":"issues/42"}' \
  --body '{"title":"Adopt the policy","status":"open","priority":2}'

bdp memory reference issues/42 memories/code-flow
```

Now do what a fresh agent would. Search the memories, see what the issue refers to and read the policy:

```sh
bdp memories policy
bdp memory references issues/42
bdp recall memories/code-flow
curl -H 'Accept: text/markdown' "$BDP_REMOTE/memories/code-flow"
```

These commands were tested with bdp-rs [`e78b27f3`](https://github.com/donnabox/bdp-rs/commit/e78b27f3df7b287af47cf5ee6a80968bd60115cb). That build runs an earlier version of the protocol, so use it to get a feel for the model and use the spec for exact wire behavior. [Where things stand](#where-things-stand) lists the differences. The filesystem store keeps current state only, so it can't serve pinned reads or history.

## The model

| Term | What it means |
| --- | --- |
| **Scope** | One store, at one base URL. Every ID is unique within its scope. |
| **Bead** | A record with an ID, a type, a JSON body and open metadata. |
| **Type** | A named schema for a bead's body. Types can refine other types: `Policy` is a `Constraint`, which is a `Memory`. |
| **Reference** | A pointer to a bead by ID. It can name another scope. |
| **Pin** | A reference that includes a revision, so it always means one exact state. |
| **Relationship** | A typed link with rules, such as "no cycles" or "one per pair". It's stored in the bead that owns it. |
| **Revision** | An opaque token for one immutable state of one bead. Compare revisions for equality only. |
| **Provenance** | Who made a change, when and with what message. Caller claims stay separate from authenticated facts. |
| **Operation** | A named, typed action such as `update` or `remember`. Services list the ones they offer. |
| **Package** | A versioned set of types and operations that a service installs. |

Two rules do much of the work:

- **Links belong to beads.** If issue A is blocked by issue B, that fact is part of A. On a versioned store, adding or removing it gives A a new revision and leaves B alone. Reading the link backwards, from B to what it blocks, is computed.
- **Services say what they support.** History, change feeds, calls and backup are optional. A service lists the ones it offers in its capabilities and refuses the rest with a clear error.

## The protocol

The spec requires every service to answer these reads:

| Request | Returns |
| --- | --- |
| `GET /` | What this service is and which BDP version it speaks |
| `GET /-/capabilities` | Its features and limits |
| `GET /-/types` | Installed types |
| `GET /-/operations` | Installed operations |
| `GET /-/list` | Current beads, with simple filters |
| `GET /{id}` | One bead, or an exact revision with `?revision=` |

That is enough for a useful read-only service. The rest is optional:

| Request | Adds |
| --- | --- |
| `POST /{operation}/-/call` | Run an operation, including every ordinary write. Safe operations also accept `GET`. |
| `GET /{id}/-/revisions` | A bead's history |
| `GET /-/changes` | A feed of changes as JSON Lines, with optional server-sent events |
| `GET /-/export`, `POST /-/import` | Backup and restore |

`/-/` separates protocol actions from bead IDs, so the two never collide. The six standard reads default to Markdown and return JSON on request. [Protocol](specs/src/protocol.lumen.md) has the full rules for errors, caching, authentication, retries and streaming.

## Packages

BDP itself knows nothing about issues or memories. Packages add that meaning on top of the same reads and calls.

| Package | What it adds |
| --- | --- |
| [Model](specs/src/packages/model/model.lumen.md) | The type system: beads, relationships, operations and packages |
| [Core](specs/src/packages/core/core.lumen.md) | `show`, `list`, `create`, `update` and `delete` for any bead, plus the [wire formats](specs/src/packages/core/wire.lumen.md) |
| [Stdlib](specs/src/packages/stdlib/stdlib.lumen.md) | Query, search, graph traversal and counting |
| [Issue](specs/src/packages/issue/rc7/issue.lumen.md) | Tasks, bugs and epics, with dependencies, ready work, claims and leases |
| [Memory](specs/src/packages/memory/rc7/memory.lumen.md) | Durable knowledge, plus policies, requirements and other constraints |
| [Annotation](specs/src/packages/annotation/rc7/annotation.lumen.md) | Labels and comments |

Model, Core and Stdlib version together with BDP. Issue, Memory and Annotation version on their own. You can define your own types and packages the same way.

## From Memory Beads to BDP

If you came here from [Extending Beads: Memories, Versions and the Wire Protocol](https://blog.gascity.com/posts/extending-beads-memories-versions-and-the-wire-protocol/) or the original [Memory Beads proposal](https://github.com/gastownhall/beads/issues/5877), the goals are the same but some of the design has changed. The old `bd remember` stored a string under a key, with no history, no authorship and no way for a task to cite it. The proposal set out to fix that, and much of it carried over into BDP.

**What carried over**

- A Memory is a peer of an Issue. It is never ready, blocked, claimed or closed.
- `remember`, `recall`, `memories` and `forget` are still the everyday commands.
- Finding memories returns short summaries. You read the full body only when you ask for it.
- A pin means one exact state, and a stale guarded write is refused.
- On a versioned store, forgetting a memory retires it. Revisions the store retains stay readable.

**What changed**

| | Then | Now |
| --- | --- | --- |
| **Memory** | A built-in kind of bead | A type in the Memory package, built on the same model as every other type |
| **Links** | Separate records with their own IDs | Values stored in the bead that owns them, with no ID or revision of their own |
| **Owned links** | A Memory's outgoing links are part of its versioned state | The same idea for every type. A Memory also stores a reference made to it by a bead that isn't a Memory. |
| **Keys** | Extra human names that resolve to an ID | `--key` is the memory's ID. A service can offer aliases for other names. |
| **History** | Required for every Memory | A capability a service advertises. `forget` returns a revision, so it needs a versioned store. |
| **Replacing knowledge** | Edit the memory, or forget it | Also `supersede`, which links an old memory to the one that replaced it |
| **Obligations** | Left to application metadata | `Policy`, `Requirement`, `Scenario` and `Specification` types that can govern other beads |

**What isn't here yet**

- **Pinned and cross-store links between issues and memories.** BDP references support both, but the current Issue and Memory drafts only accept links to the current version of a bead in the same store.
- **Derivation.** The proposal recorded what a memory was derived from, and whether that record was complete.
- **Erasure.** There's no operation that permanently removes retained revisions.

## Where things stand

**The spec is ahead of the code.** No implementation listed here serves the current wire version, `0.2.3-rc.8.1.3`, yet. Checked December 30, 2026.

| Part | State |
| --- | --- |
| Protocol and Core | Candidate: the design is ready for final review |
| Model and Stdlib | Draft |
| Issue, Memory and Annotation | Draft |
| [bdp-rs](https://github.com/donnabox/bdp-rs) | Reference client and server. The server reports `0.2.3`, and the client also knows `0.2.3-rc.8.1.2`. |
| [Beads](https://github.com/gastownhall/beads) | Experimental support in 1.5.1, through `bd serve --protocol bdp` and `bd connect --protocol bdp`. The server reports `0.2.3`. |
| [Python client](python/README.md) | Preview client and CLI, using only the standard library. Works with `0.2.3` and `0.2.3-rc.7.0`. |

Here is what the two servers do today with the routes this README describes:

| | bdp-rs `e78b27f3` with `--rc7` | Beads 1.5.1 |
| --- | --- | --- |
| **Discovery at `/`** | Yes | Yes |
| **Capabilities** | At `/sys/capabilities` | At `/sys/capabilities` |
| **`/-/types` and `/-/operations`** | Yes | No |
| **`/-/list`** | Yes | No |
| **Read a bead by ID** | Yes | Not issues. Use operations instead. |
| **Calls** | `POST` only | `POST` only, with an older argument format |
| **Changes, export and import** | Only without `--rc7`, in an older form | Changes only, at an older address |
| **Format with no `Accept` header** | Markdown, except JSON for `/-/list` | JSON |

Implementations are useful guides, but they aren't the standard. When one disagrees with the spec, the spec and its conformance tests win. Please [file an issue](https://github.com/gastownhall/bdp/issues) here either way, because it may be the spec that needs fixing.

## Read the spec

Only [`specs/`](specs/README.md) defines BDP. Everything else in this repository explains it, tests it or records how it got here.

| If you want to | Start with |
| --- | --- |
| Understand the whole protocol | [Protocol](specs/src/protocol.lumen.md), then [Core](specs/src/packages/core/core.lumen.md) |
| Build a service | [Mandatory behavior](specs/src/protocol.lumen.md#s7-1), then [choose your conformance checks](conformance/v3/README.md) |
| Build a client or CLI | [CLI specification](specs/src/bdp-cli.lumen.md) and the [Python client](python/README.md) |
| Generate code or validate payloads | [Set 1](specs/generated/set1/), the schemas and operation catalog, which you can [verify offline](scripts/set1/PUBLIC.md) |
| Define your own beads | [Model](specs/src/packages/model/model.lumen.md) and [ad hoc beads](specs/guidance/ad-hoc-beads.md) |
| Add an optional transport or login method | [Extensions](extensions/README.md) |
| Reproduce the previous edition | The frozen [RC6 tag](https://github.com/gastownhall/bdp/tree/bdp-core-0.2.3-rc6) |

The specs are written in literate Lumen: Markdown prose with type declarations in code blocks. You don't need the Lumen compiler to read them or to use the published schemas.

## Contributing

Edit the sources in `specs/src/`, never the output in `specs/generated/`. The [authoring guide](specs/authoring.md) covers style and requirement IDs. You need Python 3.11 or newer, pnpm and the Node version in [`.node-version`](.node-version).

```sh
pnpm install --frozen-lockfile
python3 scripts/check-spec-editorial.py   # links, headings and JSON examples
python3 scripts/check-generated.py        # regenerate and fail on any drift
pnpm test                                 # provider kit, schema and Markdown tests
```

These check the specification itself. Testing a running service is a separate job, covered in the [conformance guide](conformance/v3/README.md). The [Rust gate](conformance/README.md) covers the older compatibility API.

| Directory | Contents |
| --- | --- |
| [`specs/`](specs/README.md) | The specification, guidance notes and generated schemas |
| [`conformance/`](conformance/v3/README.md) | Test suites for services, clients and packages |
| [`extensions/`](extensions/README.md) | Optional, separately versioned contracts |
| [`python/`](python/README.md) | The Python client preview |
| [`docs/`](docs/README.md) | The [beadsprotocol.org](https://beadsprotocol.org) site, design notes and history |
| [`experimental/`](experimental/README.md) | Ideas that aren't part of BDP |

Questions and ideas are welcome in [GitHub issues](https://github.com/gastownhall/bdp/issues) and the [Gas Town Hall Discord](https://discord.gg/xHpUGUzZp2).

## License

[MIT](LICENSE)
