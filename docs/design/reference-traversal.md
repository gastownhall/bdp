---
title: Traversing stored references and nominal relationships
status: draft
---

# Traversing stored references and nominal relationships

An issue C has parent P and depends on B through a blocking dependency.
It also depends on D through a soft link. Which issues block C? Following
every dependency returns B and D. Following the scheduling family also
finds P. Selecting **Blocks** returns just B.

This draft describes one change across Model, Stdlib, Issue and Memory.
It leaves the RC7 candidate 0 contracts, artifacts and scoring unchanged.
Examples use illustrative authorities. Implementations resolve names against
the installed package closure before sending selectors.

## The same question three ways

Suppose the stored body of C contains these fields.

```json
{
  "parent": {"id":"P"},
  "dependencies": [
    {"kind":"blocks","target":{"id":"B"}},
    {"kind":"related","target":{"id":"D"}}
  ]
}
```

| Selector from C | Matched targets | Reason |
|---|---|---|
| Property Issue.parent | P | Compact ParentChild |
| Property Issue.dependencies.target | B, D | Target of each stored record |
| Relationship Blocks | B | Concrete type recovered from the tag |
| Relationship SchedulingDependency | B, P | Declared descendants, including compact links |
| Relationship Dependency, exact | None | The base is abstract |
| Union of Dependency and Blocks | B, D, P | The overlap contributes B once |

From B, an incoming Blocks walk finds C. Its occurrence still has source C,
target B, declared path `dependencies/target` and pointer
`/dependencies/0/target` for this particular serialization.
The computed inverse `Issue.blocks` contributes no stored edge.

## Model

### Select an occurrence

Add this union beside [Traversal](../../specs/src/packages/model/expressions.lumen.md).
Model uses a local array of field names so it has no dependency on Core.
The path has the same representation as Core FieldPath.

```lumen
type EdgeSelector is union {
  Property { owner: TypeRef, path: [string] }
  Relationship { type: TypeRef, match: "is-a" | "exact" = "is-a" }
}
```

* A property selector names a stored reference path on the indicated
  owner type. Include its refinements. Walk nested fields through arrays
  and sets without specifying element positions. Require a nonempty path
  relative to the body. Reject indexes, computed fields and nonreference
  terminals. The wire path for the example is `["dependencies","target"]`.
* A relationship selector names a nominal family. Match the concrete
  relationship against that type and its declared descendants by default.
  Exact matching compares the declaring authority and relative type name.
  A name prefix conveys no ancestry. The Model Relationship sentinel selects
  all managed links. A plain reference never matches a relationship selector,
  even if its target is an Issue.
* Omitted `edges` selects every declared stored reference. An empty array
  selects none. Multiple selectors form a union. Match each occurrence
  once, even when several selectors or both directions reach it.
* Validate every arm before walking, even on empty input. Refuse the whole
  request on unknown types, invalid paths or unsupported selectors.
  At each hop apply valid selectors wherever their declarations match.
  A valid selector inapplicable at this node contributes nothing. For an
  incoming step test the stored owner, even when starting at the target.

For example, a union of Issue.assignee, Issue.project, Project.owner and
Person.manager can reach a Person through either the issue or its project.
A Person only continues through manager. Recompute applicability at every
hop. Infer the union of reachable endpoint types from the declarations.

### Occurrence context and equality

Amend [relationship endpoints and occurrences](../../specs/src/packages/model/model.lumen.md#relationship)
to allow a nullable computed source. For example, the source of Dependency
has type `ref<Issue> | null`. The non-null arm still constrains the owner
to Issue or a refinement. The stored target remains required.

| Evaluation context | Computed source | `occurrence(d)` |
|---|---|---|
| Constructed or decoded as a detached stored value | null | null |
| Read from an owner, including through a nested collection | Owner reference | Source, path and pointer |
| Stored under a different owner and read back | New owner reference | New coordinates |

The occurrence is immutable context from the observed owner revision.
A versioned source includes that revision. On an unversioned store its
coordinates apply only within the snapshot. A pointer is a JSON Pointer
relative to the stored body, including escaped property names and array
positions. A set position has no stability across revisions. Detached null
never substitutes for a failed or unauthorized read.

Compare relationship values by their stored contents under the ordinary
value equality rules. Computed properties and occurrence coordinates do
not participate. Two owners can store equal values whose computed sources
differ. Do not deduplicate values before evaluating a source-dependent
expression. Serializing the stored value drops its context. Reject attempts
to write computed source, path or pointer as occurrence metadata.

### Language projection

```lumen
outbound(i, Blocks | ConditionalBlocks)
inbound(i, Blocks exactly)
outbound(i, Issue.assignee | Blocks)
outbound(i, Blocks, edges=true)
```

The static Boolean `edges` option chooses the projection. Its name is local
to the language. On the wire, `edges` is the selector array.

* Default to a set of far references. The mixed example has type
  `set<ref<Person> | ref<Issue>>`. Preserve distinct pins. Applying
  `unique` to a set is idempotent.
* With `edges=true`, return a bag of occurrences. A Blocks selection yields
  `bag<Blocks>` with its declared payload and nullable computed source.
  `occurrence(d)` exposes the coordinates without a wrapper.
  A plain reference yields an anonymous record with source, target, path
  and pointer. Two properties pointing at the same address yield one
  endpoint and two occurrences. Explicit `unique` on equal relationship
  values can collapse occurrences.
* Preserve stored orientation in both directions. An inverse or another
  computed value adds no occurrence. Count a record link once at its target
  and visit other declared references in its payload separately. Ignore
  reference-shaped JSON in opaque data.

## Stdlib and Model predicates

Replace the singular string `edge` on Model Traversal and
[Stdlib QueryExpr](../../specs/src/packages/stdlib/stdlib.lumen.md#queryexpr)
with the same selector list. In Stdlib qualify EdgeSelector with Model.
Preserve the respective recursive predicate types.

```lumen
via {
    edges?: [EdgeSelector],
    direction: "out" | "in" = "out",
    depth: integer = 1,
    where?: E
}
```

For [graph](../../specs/src/packages/stdlib/stdlib.lumen.md#graph) replace
`edgeTypes?: [PathString]` with `edges?: [model.EdgeSelector]`. Keep
`both` exclusive to graph. Keep GraphEdge.type as the declared path and
GraphEdge.pointer as the concrete location. Retain source, target and the
existing node projections. A nominal selector does not overload the path
with a type name.

The following predicate asks whether the current issue has an outgoing
blocking dependency. Use this in place of the old `edge: "blocks"` example.

```json
{"kind":"via","edges":[
  {"kind":"relationship","type":{"authority":"urn:example:issue","type":"Blocks"}}
]}
```

The following graph request also selects the parent. For C it returns
C at depth zero, B and P at depth one and exactly two occurrences.

```json
{"roots":[{"id":"C"}],"edges":[
  {"kind":"property","owner":{"authority":"urn:example:issue","type":"Issue"},"path":["parent"]},
  {"kind":"relationship","type":{"authority":"urn:example:issue","type":"Blocks"},"match":"exact"}
]}
```

Evaluate `via` existentially over reached non-root endpoints. Check
`where` against each far endpoint type, with that endpoint as the current
resource. Omission means true. The predicate tests results and does not
prune intermediate hops. No matching visible endpoint means false.
Validate nested expressions even under short circuit. Retain
`query-capability-unsupported` for unavailable traversal. Never turn an
evaluation fault, unsupported selector or exhausted budget into a nonmatch.

### Depth and visibility

Use one visible snapshot. Start all roots together at depth zero and expand
each resource at most once, breadth first. First discovery gives minimum
depth. Default to one hop. Zero gives no occurrences or endpoint matches.
Graph still includes each visible root. Exclude roots from endpoint results,
even when a cycle returns to them. A walk through soft links terminates
without requiring an acyclicity constraint.

Only visible occurrences between visible resources contribute to remote
reachability. Never use a hidden node as a bridge or substitute a local
namesake for a foreign or missing pinned target. Local projection can
still return a stored address without dereferencing it.

An explicit unbounded language walk runs to exhaustion or faults. Omission
on the wire still means one hop. Do not encode unbounded traversal as zero
or silently cap it at an advertised maximum. The wire spelling for unbounded
requests needs agreement before enabling that option remotely.

### Proposed frontier rule for review

Expand nodes strictly below the depth bound. Emit every selected occurrence
encountered in an allowed direction during expansion, even when the far
node is already visited. Do not add edges solely because both endpoints
are visible on the last frontier. Deduplicate by the observed source
address and body pointer across roots and directions. Count distinct
visible nodes and occurrences after deduplication, before projection.

For the three soft links AB, BC and CA, each stored on its first endpoint,
assume all nodes and edges are visible. Order below is immaterial.

| Roots | Direction | Depth | Nodes | Edges | Does maxEdges 2 fit? |
|---|---|---:|---|---|---|
| A | both | 0 | A | none | Yes |
| A | both | 1 | A B C | AB CA | Yes |
| A | both | 2 | A B C | AB BC CA | No |
| A | out | 2 | A B C | AB BC | Yes |
| A | out | 3 | A B C | AB BC CA | No |
| A B | both | 1 | A B C | AB BC CA | No |

At depth one from A, B and C are discovered but neither is expanded.
With A and B as roots, AB is encountered twice and counted once.
A ceiling of three fits all rows. Above the edge or node ceiling, fault
with `limit-exceeded` and no partial graph. Preserve the independent
`graph-depth-exceeded` check. This proposal does not regrade candidate 0.

## Package changes and acceptance checks

* [Issue](../../specs/src/packages/issue/rc7/issue.lumen.md) changes the
  computed Dependency source to nullable. Preserve all concrete tag mappings,
  compact parent reconstruction and ordered-pair uniqueness. Test the C
  fixture above with both property and nominal selection, including reverse
  traversal. Reject a property selector for computed `blocks`.
* [Memory](../../specs/src/packages/memory/rc7/memory.lumen.md) makes the
  computed source nullable for Supersession, Containment, Governance and
  Requires. Retain their respective owner constraints. For A superseded by B,
  walking Supersession into B finds A once. For A citing B through
  `references`, ordinary traversal reaches B and Relationship does not.
  For an external citation stored on B as `externalSources`, B remains
  the owner. A semantic inverse never reverses the stored coordinates.
* Test sets and arrays of references and records in both directions. Check
  that selectors overlap without double counting, that equal occurrences
  preserve separate owners, and that malformed mixed selectors fail before
  any result. Include the triangle at and below each required ceiling.

## Adoption boundary

The selector fields change the wire contract. A client must verify support
before using them. Sending a new selector to a service that ignores it could
accidentally select every edge. Never retry by dropping the selector.
Before activation, agree on version negotiation, unbounded encoding and
the frontier proposal. Update Model, Stdlib and the affected package
declarations together, regenerate their schemas and installed descriptors,
then verify both providers against the same cases. No active input, runtime
or package pin changes in this draft.
