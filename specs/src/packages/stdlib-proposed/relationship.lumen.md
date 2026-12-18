---
distribution: BDP
status: proposed
implementation: none
---

# Relationship operations

A relationship is a resource with structural `source` and `target` endpoints.
The six operations below apply to any installed relationship type. A
dependency's meaning, such as which issue blocks another, belongs to Issue.

Resolve the installed `stdlib-proposed` binding and look up the exact package-relative
member key, for example `relationship/create`. Invoke the installed operation
ID returned by that binding. The qualified name `stdlib-proposed/relationship/create`
is for display. Neither that name nor the CLI spelling determines a URL.
All six members use Call, including the relationship-specific read. The
intrinsic Core `show` remains a GET. The addressed store supplies the scope.

## Writes

`create` accepts two endpoints and a relationship type. Its optional `body`
contains only additional fields. Reject a non-object body or either endpoint
field in it, even if the values agree. Build the complete body with the two
original references before validating the type and dispatching the create.
Preserve pins. The native Beads command resolves its default dependency type
before sending the call. Other clients must supply a type too.

`update` and `delete` address the edge itself. Reject a non-relationship
target. Apply Core write semantics, including ownership, authorization,
revision and state guards, idempotency and commit-time validation. An edit
must leave a complete, valid relationship. Check endpoint types, uniqueness
and cycle constraints against the resulting graph in the same transaction.
Changing a relationship never retires its endpoints merely because they
are endpoints.

Deletion previews by default. Only explicit `dryRun: false` requests a
commit. Cascade consent is independent. Apply Core deletion rules to the
edge and its dependents. A preview mints no revision and grants no authority
to bypass a guard on a later attempt.

## Reads

`show` takes one reference and honors its revision. Verify that the
selected resource is a relationship before projection. For `list`, start
with relationships only, then apply Core list filtering, ordering, limit
and projection in that order. Evaluate restrictions on this installed
operation independently of Core list. Neither read follows the endpoints.

`relationship/graph` shares the arguments, result, depth bounds and
cycle rules of the existing [Stdlib graph](../stdlib/stdlib.lumen.md#graph) operation. Keep both
addresses available during migration. An incomplete traversal cannot
establish the absence of cycles.

```lumen!
using model
using core
using stdlib

module relationship {
  ---: Create an edge between two resources.
  ---extern.cli.name: "link create"
  ---bdp.path: stdlib-proposed/relationship/create
  operation create(
    ---extern.cli.positional: 0
    source: ref<any>,
    ---extern.cli.positional: 1
    target: ref<any>,
    ---extern.cli.flag: type
    type: PathString,
    authority?: Authority | null,
    body?: any,
    metadata?: Metadata,
    requestedId?: RequestedId
  ) -> rep<rel<any, any>>

  ---: Edit an existing edge under the supplied guards.
  ---extern.cli.name: "link update"
  ---bdp.path: stdlib-proposed/relationship/update
  operation update(
    ---extern.cli.positional: 0
    target: unpinned<rel<any, any>>,
    body?: Edit<any>,
    metadata?: Edit<Metadata>,
    ifRevision?: Rev,
    precondition?: Filter
  ) -> rep<rel<any, any>>

  ---: Preview or commit deletion of one edge.
  ---extern.cli.name: "link delete"
  ---bdp.path: stdlib-proposed/relationship/delete
  operation delete(
    ---extern.cli.positional: 0
    target: unpinned<rel<any, any>>,
    ifRevision?: Rev,
    precondition?: Filter,
    cascade: bool = false,
    dryRun: bool = true
  ) -> DeleteResult

  ---: Read one relationship at the requested revision.
  ---extern.cli.name: "link show"
  ---bdp.path: stdlib-proposed/relationship/show
  fn show(
    ---extern.cli.positional: 0
    target: ref<rel<any, any>>,
    select?: selector
  ) -> ProjectedResource

  ---: List matching relationships.
  ---extern.cli.name: "link list"
  ---extern.bdp.limits: core.ListLimits
  ---bdp.path: stdlib-proposed/relationship/list
  fn list(
    where?: Filter,
    sort?: [SortKey],
    limit?: integer,
    select?: selector
  ) -> [ProjectedResource]

  ---: Traverse relationships from one or more roots.
  ---extern.cli.name: "link graph"
  ---bdp.path: stdlib-proposed/relationship/graph
  fn graph(
    ---extern.cli.positional: 0
    roots: [ ref<Resource> ],
    ---extern.cli.flag: edge-types
    edgeTypes?: [ PathString ],
    direction: "out" | "in" | "both" = "out",
    ---extern.cli.short: d
    depth: integer = 1,
    select?: selector
  ) -> Subgraph
}
```
