# `get` with relationships: a speclet to prototype against

> **A proposal, not the specification.** Nothing here is in force. Core says none of it, no
> conformance case tests it, and the names may change. Core has one writer, and this note does
> not change `core.lumen`. It exists so that a service author can implement the idea, try it
> with a real client, and tell us what is wrong with it.

Status on 2026-12-09: one client speaks it (`bd`, on a branch) and one stand-in service answers
it (the proxy in this folder). The open questions are at the end.

## What it is for

`bd show X` should show everything connected to X: what it depends on, what depends on it, its
parent, its children. That is the default asked for on 2026-12-09, for discoverability.

bd sends one request for one command. In Core today a relationship is its own resource, so one
`get` of X returns X and none of its relationships. This proposal lets a `get` ask for them:
the relationships that start at X, the ones that end at X, and optionally a short summary of
the resource at the far end of each.

## What a service does, in short

1. Says it can: two flags in its capabilities.
2. Takes two new clauses in the `select` parameter of `get`: `outbound` and `inbound`.
3. Adds two members to its answer: `outbound` and `inbound`, each a count and a list.

Everything else about `get` stays as it is.

## 1. Say you can

Add to `core.get` in `/sys/capabilities`:

```json
{ "core": { "get": { "selector": true, "relationships": true, "relationshipsFar": true } } }
```

- `relationships: true` means the service takes the two clauses.
- `relationshipsFar: true` means it also takes `far` inside them (section 4). Leave it out, or
  say `false`, to return references only.

A client sends the clauses only to a service that advertises them. bd reads capabilities once,
at `bd connect`, so run `bd connect <url>` again after changing them.

## 2. The request

The clauses ride the selector's JSON form, the `select` query parameter. They have no
`?outbound=` short form.

```
GET /imp-write?select={"outbound":{"limit":50},"inbound":{"limit":50}}
```

(URL-encode the JSON.) As a sketch in Lumen, added to Core's `selector`:

```lumen
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ],
  ---: Also return the relationships whose `source` is this resource.
  outbound?: EdgeSelect,
  ---: Also return the relationships whose `target` is this resource.
  inbound?:  EdgeSelect
}

type EdgeSelect {
  ---: Only relationships of these types, or of types beneath them. Absent means all.
  types?: [ PathString ],
  ---: The most relationships to return. Absent means the service's own maximum.
  limit?: integer,
  ---: How much of the resource at the far end to return. Absent means a reference only.
  far?:   selector
}
```

An empty clause is valid: `{"outbound":{}}` asks for the outbound relationships with the
service's defaults.

## 3. The answer

The answer is what `get` returns today, plus one member for each clause that was asked for.

```json
{
  "id": { "id": "imp-write", "rev": "39cad219-..." },
  "type": "issue/task",
  "body": { "title": "Write rows", "status": "open", "priority": 2 },
  "outbound": {
    "total": 4,
    "items": [
      {
        "type": "rel/dependency/blocks",
        "id": { "id": "edges/imp-write.blocks.imp-parse", "rev": "adb6ed1b-..." },
        "far": { "id": "imp-parse" }
      },
      {
        "type": "rel/dependency/blocks",
        "id": { "id": "edges/imp-write.blocks.imp-schema", "rev": "b277529f-..." },
        "far": { "id": "imp-schema" }
      }
    ]
  },
  "inbound": {
    "total": 2,
    "items": [
      {
        "type": "rel/dependency/blocks",
        "id": { "id": "edges/imp-docs.blocks.imp-write", "rev": "86e77b10-..." },
        "far": { "id": "imp-docs" }
      },
      {
        "type": "rel/dependency/discovered-from",
        "id": { "id": "edges/imp-schema.discovered-from.imp-write", "rev": "cbc81267-..." },
        "far": { "id": "imp-schema" }
      }
    ]
  }
}
```

That answer was to `{"outbound":{"limit":2},"inbound":{}}`: four outbound relationships exist
and two came back, so `total` is 4 and `items` holds 2.

As a sketch in Lumen, added to Core's `ProjectedResource`:

```lumen
type Relationships {
  ---: How many relationships match, before `limit`. Never less than the length of `items`.
  total: integer,
  items: [ RelationshipEntry ]
}

type RelationshipEntry {
  ---: The relationship's type path.
  type: PathString,
  ---: The relationship itself. It is a resource and can be read with `get`.
  id:   ResourceId,
  ---: The resource at the other end: the target for outbound, the source for inbound.
  far:  ResourceId,
  ---: That resource, shaped by `far`. Present only when `far` was asked for and it can be read.
  rep?: ProjectedResource
}
```

## 4. The far end

With no `far`, an item is the relationship's type, its id and a reference to the other end.
That is enough to follow, and not enough to read: a client prints `→ imp-parse`.

With `far`, each item also carries `rep`: the resource at the other end, cut down by the
selector in `far`. Its `id` and `type` are always present, as on any projected read.

```
GET /imp-write?select={"outbound":{"far":{"include":["/body/title","/body/status","/body/priority"]}}}
```

```json
{
  "type": "rel/dependency/blocks",
  "id": { "id": "edges/imp-write.blocks.imp-parse", "rev": "adb6ed1b-..." },
  "far": { "id": "imp-parse" },
  "rep": {
    "id": { "id": "imp-parse", "rev": "94c7bc3d-..." },
    "type": "issue/task",
    "body": { "title": "Parse the file", "status": "closed", "priority": 1 }
  }
}
```

bd asks for exactly those three members. With them it prints the line its users already know:
`→ ✓ imp-parse: Parse the file P1`.

## 5. The rules

1. **What counts as a relationship.** A resource of a relationship type: one whose body holds
   `source` and `target` (`core.lumen#rel`). A plain reference inside some other body, such as
   a `next` or an `entries` member, is data and does not count. To show one here, model it as
   a relationship resource.
2. **Direction.** Outbound: `source` is this resource. Inbound: `target` is this resource. A
   relationship from a resource to itself is in both.
3. **`types`** matches a type path and everything beneath it, on whole segments.
   `rel/dependency` matches `rel/dependency/blocks` and does not match `rel/dependency-x`.
4. **`total` is the truth.** It counts every match, after `types` and before `limit`. A service
   may return fewer than `limit` (its own maximum), and never more. A short list always has
   its true total beside it, so a client can print "50 of 2,311 shown" and never passes a cut
   list off as the whole list.
5. **`limit: 0`** returns the totals and no items. It is the cheap way to ask "how many".
6. **Order is stable.** The same request returns the same order. The stand-in sorts by type
   path, then by the far end's id.
7. **A clause not asked for is absent.** Ask for `outbound` only and the answer has no
   `inbound` member. Asked for, with nothing to return, it is `{"total":0,"items":[]}`.
8. **A far end that cannot be read** (retired, or hidden from the caller) keeps its item and
   has no `rep`. The caller can already read the relationship, which names that id.
9. **A relationship the caller cannot read is left out** and is not counted. `total` is of what
   this caller may see. (The stand-in has no authorization, so this rule is untested.)
10. **`get` only, at the current revision.** A relationship has its own revisions and never
    touches the revisions of its ends, so an old revision of a resource has no relationships
    of its own. With `revision=`, and on `list` or `revisions`, a clause is refused: `400`,
    `invalid-parameter`.
11. **The members sit beside the envelope, not in `body`.** A client that reads a resource and
    writes it back does not send them. A write that carries them is refused, as any unknown
    envelope member is today.
12. **The resource's revision does not cover the answer.** A relationship can change while the
    resource does not. A service must not offer the resource's revision as the validator
    (`ETag`) of an answer that carries relationships. The stand-in sends none.
13. **Refuse what you do not take.** A service that does not take a clause, or a member inside
    one, answers `400`, `invalid-parameter`. It does not ignore it. A client reads a missing
    `inbound` member as "the service did not say", never as "there are none". (typegraph-bdp
    and chris-bot already answer `400` to a selector member they do not know.)

## 6. Try it

This folder holds everything but the client.

- [`edgeproxy.py`](edgeproxy.py): a stand-in. It sits in front of any BDP service that stores
  relationships as resources and can `list` them by `body.source.id` and `body.target.id`. It
  passes every request through and answers the two clauses itself. Python 3, no packages.
- [`seed-edges.sh`](seed-edges.sh): six issues and seven relationships to look at.
  `HUB=1` adds one issue with 60 inbound relationships.
- [`check-service.sh`](check-service.sh): nine checks of a service against this note. Needs
  `curl` and `jq`.

```sh
python3 edgeproxy.py --upstream http://127.0.0.1:56587 --port 56588            # with far
python3 edgeproxy.py --upstream http://127.0.0.1:56587 --port 56589 --no-far   # references only
./seed-edges.sh http://127.0.0.1:56587
./check-service.sh http://127.0.0.1:56588 imp-write
```

The client is `bd` on the branch `stage2/command-routing` of
[donnabox/beads](https://github.com/donnabox/beads/tree/stage2/command-routing)
(draft [donnabox/beads#390](https://github.com/donnabox/beads/pull/390)).

```sh
git clone -b stage2/command-routing https://github.com/donnabox/beads && cd beads
bazel build //cmd/bd:bd            # needs Bazelisk, installed as bazel
BD=$PWD/bazel-bin/cmd/bd/bd_/bd
mkdir /tmp/try && cd /tmp/try
$BD connect http://127.0.0.1:56588  # reads the capabilities; run again after changing them
$BD show imp-write
$BD show imp-write --no-inbound     # also --no-outbound, --no-relationships
$BD show imp-write --json           # the answer as the service gave it
$BD bdp explain show imp-write      # what bd would send, and why
```

What bd prints, and where each part comes from:

| On the page | From the answer |
|---|---|
| The heading (`DEPENDS ON`, `BLOCKS`, `PARENT`, `CHILDREN`, `RELATED`, ...) | the last segment of the item's `type`, and the direction. A name bd does not know prints as itself: `ENTRY`, and `ENTRY (INBOUND)`. |
| `→ ✓ imp-parse: Parse the file P1` | `far.id`, and `rep.body.title`, `status`, `priority` |
| `→ posts/a: A post` | a `rep` with a title and no status or priority |
| `→ imp-parse` | no `rep` |
| `inbound: 50 of 60 shown` | `total` greater than the number of items |
| `not shown: this service has no way to ...` | the service does not advertise `relationships` |

## 7. What is not settled

- **Whether this belongs in Core at all.** Core says "Reachability and traversal through
  relationships are a corelib surface, not Core" (`core.lumen#rel`). One hop from one resource
  is arguably a read and not a traversal. The other homes are the issue package (which can
  project both directions as computed members, for issues only) and the standard library's
  `graph` (for traversal). See [#770](https://github.com/gastownhall/bdp/issues/770).
- **Which shape.** There are two, and neither is ruled. The other is draft
  [#772](https://github.com/gastownhall/bdp/pull/772), which is written as Core text. They
  agree on what counts as a relationship, on `get` only at the current revision, on a true
  `total`, and on answering beside the envelope. They differ here:

  | | This note | #772 (at `bc52a7af`) |
  |---|---|---|
  | The request | two clauses, `outbound` and `inbound`, each an object | one clause, `relationships: ["outbound", "inbound"]`, also `?relationships=` |
  | The answer | two members, each `{ total, items }` | one member, `relationships: { total, items }`, each item carrying its `direction` |
  | `total` | one for each direction | one across the directions asked for |
  | The cap | the client's `limit`, in each direction | the service's advertised `maxItems`, across both |
  | A filter by type | `types` | none |
  | The far end | `far`, a reference, and `rep` when `far` is asked for | `opposite`, a reference only |
  | A far end the caller cannot read | the item stays, with no `rep` | the relationship is left out and not counted |
  | The capability | `relationships: true`, `relationshipsFar: true` | `relationships: { maxItems? }` |
  | The validator | none on an answer that carries relationships | the resource's own, which covers the resource and not the list |

  For the trial, services build against this note's shape (Donna, 2026-12-09). That chooses
  what to try first. It does not choose Core's shape.
  #772 is marked "experimental, do not land" and is no longer kept current with `main`. It
  stays open as the record of the other shape.

  What a trial should settle: whether one cap across both directions is enough when one
  direction is very long (an issue with thousands of dependents and three dependencies), and
  whether a client needs a count for each direction.
- **Whether `far` is in.** The narrow form is type, id and reference only. It is smaller, and
  a client then prints ids with no titles. Both forms run here: start the stand-in with and
  without `--no-far` and compare.
- **The names:** `outbound`, `inbound`, `far`, `rep`, `relationships`, `relationshipsFar`.
- **New clauses, or reserved `expand` names.**
- **Which release.** Core's wire is frozen for 0.2.3.
- **A default and a maximum for `limit`.** bd asks for 50 in each direction.
- **Paging past the cap.** There is none. A client that wants the rest lists the relationship
  resources itself.

Related: [#770](https://github.com/gastownhall/bdp/issues/770) (the question and the first
sketch) and [#737](https://github.com/gastownhall/bdp/pull/737) (the routing design this
serves; its decisions D9, D10 and D11).
