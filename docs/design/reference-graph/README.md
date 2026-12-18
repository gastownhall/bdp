# Querying a graph of typed references

Design draft for Lumen and BDP. The examples are proposed language forms.
This document changes no published grammar, package schema, or RC6 behavior.

A stored `ref<T>` is a directed edge named by its owning property.
If a connection needs an ID, history, evidence or permissions of its own,
give it a bead with references to its participants. Model does not need
a special `RelationshipType`, Lumen intrinsic `rel<F,T>` or standard
`Relationship` base class in this design.

**Design decisions** include transparent member access, bag projection
with flattening, explicit `unique` and named navigation through computed
properties with inferred types. **Proposals for review** include enforcement and wire migration.

For Beads OSS, read the [storage specification](beads-oss.md) and
[implementation plan](beads-plan.md). The [initial experiment](storage.md)
records the earlier alternatives, including broader deletion policies.

Start with the [descriptor experiment](constraints.md) for the proposed
Model source changes, fixture format and reproducible build.

## A tutorial in two types

```lumen
type Person is Bead {
    name: string,
    active: bool,
    computed issues = inverse(Issue.assignee)
}

type Issue is Bead {
    title: string,
    open: bool,
    assignee: ref<Person>
}
```

Imagine one snapshot with four people and five issues. Alice, Bob and
David are active. Carol is inactive. David has no issues.

| ID | Title | Open | Assignee |
| --- | --- | --- | --- |
| i1 | Fix login | true | Alice |
| i2 | Add caching | true | Alice |
| i3 | Write tests | false | Alice |
| i4 | Release | true | Bob |
| i5 | Update docs | false | Carol |

Let `people` and `issues` be the sets of visible people and issues.
Let `login` and `alice` name i1 and Alice. Examples use display names
for people and angle brackets for unordered bags.

### Stop at a reference or follow it

```lumen
login.assignee                       // ref<Person> pointing to Alice
ref(login.assignee).id               // stored identity
login.assignee.name                  // "Alice"
issues where open and assignee.active // {i1, i2, i4}
```

A reference is opaque. A dot follows it when the next member requires the
target. The last member determines the result. For a pinned reference,
reading the name reads that exact revision.

### Count assignments and people

```lumen
issues.assignee.name                 // ⟨Alice, Alice, Alice, Bob, Carol⟩
count issues.assignee                // 5
count (unique issues.assignee)       // 3
unique (issues where open).assignee.name  // {Alice, Bob}
```

Projection preserves duplicates. Two people named Alice count separately
when you deduplicate references and once when you deduplicate names.

### Follow the inverse

```lumen
alice.issues                          // {i1, i2, i3}
alice.issues.title                    // ⟨Fix login, Add caching, Write tests⟩
people where any issues where open    // {Alice, Bob}
people where all issues where not open // {Carol, David}
issues where count (assignee.issues where open) > 1  // {i1, i2, i3}
```

Inside `where`, member names bind to the current element. Each nested
filter or quantifier introduces a new subject. David satisfies `all`
over an empty set. The final query includes the closed i3 because the
predicate tests Alice's workload.

`inverse(Issue.assignee)` uses the current Person as its target.
Each matching Issue contributes one owner reference. The checker infers
`set<ref<Issue>>`. The computed property is read-only and excluded from
the Person's stored body and revision. Reassigning an issue changes the
answer without rewriting either Person.

### Flatten as you go

```lumen
count people.issues                    // 5
count issues.assignee.issues           // 11
count (unique issues.assignee.issues)  // 5
count (unique issues.assignee).issues  // 5
```

Each of three visits to Alice contributes her three issues. Bob and
Carol contribute one each. The result has 3 × 3 + 1 + 1 occurrences.
The last two examples deduplicate at different points. Their equal counts
depend on each issue having one assignee. The final projection still
returns a bag even when every value happens to occur once.

For a set of references in a `reviewers` field, each issue contributes
all its reviewers. For an array `[ref<Person>]`, repeated positions
contribute repeated occurrences. The inverse still returns each owner once.

## Reachability

Dot answers a question about values and multiplicity. Arrows answer
which resources are reachable. The proposed spelling keeps the earlier
Lumen `#` depth ranges and reserves `*` in step position for wildcards.

```lumen
login -> assignee                     // one hop
alice <- Issue.assignee               // reverse one hop
login -> *                            // all stored outbound references
alice <- *                            // all stored inbound references
alice <-> *#1..3                      // either direction, one to three hops
```

Add an optional `parent: ref<Issue>` and a `reviewers: set<ref<Person>>`
to the example. A fixed path can cross different types.

```lumen
login.parent.assignee.name
login -> (parent / assignee)
login -> parent#2                     // exactly two hops
login -> parent#1..                   // one or more
login -> parent#0..                   // include the start at depth zero
login -> (parent | reviewers | assignee)#1..
```

For a graph with `A -parent→ B -assignee→ C`, the last expression from A
reaches B and C. The union of three separate single-name closures misses C.
Choose again at **each** hop. A Person with no applicable step ends that
branch. No shared property name is necessary.

### Proposed path rules

- A step selects a declared reference property, a navigational computed
  property or `*`. Qualify a property with its declaring type to disambiguate.
  A wildcard selects stored typed references, including nested occurrences.
  It excludes computed inverses and ordinary JSON objects shaped like refs.
- `^p` reverses one step, `/` sequences steps and `|` chooses alternatives.
  Inversion binds tighter than sequencing, which binds tighter than choice.
  Parentheses group paths. The arrow's depth suffix repeats the whole
  selected path. `<-` inverts a path by reversing step order and direction.
  `<->` chooses the path or its inverse on each repetition.
- A bare arrow takes one repetition. `#n` takes exactly n. `#m..n`
  includes both bounds. `#m..` has no upper bound. Reject negative,
  reversed and malformed ranges. A positive-length cycle may reach
  the start even when depth zero is excluded.
- Type-check alternatives against reachable types. Reject unresolvable
  property names and incompatible sequences. A resolved alternative
  inapplicable to a particular runtime type contributes no neighbors.
  Narrow a heterogeneous result with `is` before using subtype-only members.
- Return a set of reached resources, retaining distinct resolved revisions.
  A bounded walk tracks node, path position and depth. For unbounded
  walks, saturate depth at the lower bound and stop revisiting equivalent
  states. Global node-only deduplication can lose exact-length paths.
- Evaluate in one authorized snapshot. Hidden edges and endpoints cannot
  disclose neighbors. An unavailable required pin, unsupported traversal
  or exhausted budget must never turn into a successful empty answer.
  A provider makes no implicit outbound call to follow a foreign ref.
- `graph(walk)` additionally retains edge occurrences, including
  cycle-closing and parallel edges. A stored occurrence is identified by
  owner revision and JSON Pointer. Preserve connecting bead witnesses
  when a logical hop expands to multiple steps.

## Give a connection its own life

```lumen
unique(source, target)
abstract type Dependency is Bead {
    source: ref<Issue>,
    target: ref<Issue>
}

abstract type SchedulingDependency is Dependency {}
type Blocks is SchedulingDependency {}
type ConditionalBlocks is SchedulingDependency {}
type ParentChild is SchedulingDependency {}
type WaitsFor is Dependency {}
type Related is Dependency {}
```

Here `source` is the dependent issue. `target` is its prerequisite.
The following proposed members belong on Issue.

```lumen
computed blockedBy = unique inverse(Blocks.source).target
computed blocks = unique inverse(Blocks.target).source
acyclic computed prerequisites =
    unique inverse(SchedulingDependency.source).target
```

```lumen
login.blockedBy.title
login -> blockedBy#1..
login -> (^Blocks.source / Blocks.target)#1..
issues where any blockedBy where open
```

The middle two walks have the same destinations. A named computed hop
counts as one repetition. Querying the connecting bead directly retains
access to its evidence and history. A predicate on the connection and
one on its destination must use the same connecting bead.

A type can expose several computed navigations. A Delegation with
`delegator`, `delegate` and `responsibility` can yield both people and
tasks from the same starting person. Packages extending another package's
type need qualified, import-scoped member names with collision diagnostics.

### Singleton and collection inference

Infer the full public type when the body determines it. For example,
`computed foo = bar + 7` infers integer for an integer `bar` and integer
addition. Publish the resolved type and typed expression in the package.
Reject cyclic inference and recursive expansion of computed members.
Recursive data paths use bounded or closure operators.

An inverse normally returns a set. A declared single-property key on
the referencing property proves at most one owner. For an optional
singleton navigation, require that proof and lower empty to absence.
A required singleton also needs existence. Never silently pick the first
match. A multi-valued inverse followed by a dot produces a bag, so use
`unique` explicitly for a set.

## Memory as the acceptance example

```lumen
type References is Bead {
    source: ref<Bead>,
    target: ref<Bead>
}

type SupersededBy is Bead {
    source: ref<Memory>,
    target: ref<Memory>
}
```

On Memory, declare these navigations.

```lumen
computed references = unique inverse(References.source).target
computed referencedBy = unique inverse(References.target).source
acyclic computed successors =
    unique inverse(SupersededBy.source).target
```

```lumen
memories where not (any successors)
memories where any references where value is Issue
memory -> successors#1..
```

Require at least one Memory endpoint for References. Permit parallel
References and cycles, reject self-links and retain both edge identities
when destinations deduplicate. SupersededBy requires two distinct
Memories. Inserting a closing edge fails without revising either endpoint.

## Provider and package boundary

Keep local arithmetic and comparisons in the value expression layer.
A reference read, resolution, inverse, projection, flatten, deduplication
and closure have distinct typed meanings. The lowerer records those
distinctions explicitly. An expression over a captured graph is pure.
Taking a live store snapshot requires an operation.

The existing [Model graph predicate](../../../specs/src/packages/package/expressions.lumen.md)
and [Stdlib query and graph](../../../specs/src/packages/stdlib/stdlib.lumen.md)
use `via` and relationship identities. Preserve those contracts for
existing packages. A future version can lower a known `via` to an
inverse step followed by a forward step, retaining its witness and
direction. An old `GraphEdge` requires a resource ID. Direct properties
have no such ID, so a new result shape must distinguish property
occurrences from bead witnesses. Never invent a resource to satisfy
the old shape.

Require explicit support before sending new expressions. A provider
that cannot implement a traversal must reject it without dropping a
predicate. Authoritative package definitions carry type-checked
expressions and constraints independently of the Lumen source.

## Alignment with Lumen

[Lumen #111](https://github.com/donnabox/lumen/pull/111) defines the
expression choices. `value <- Issue.assignee` and `inverse(Issue.assignee)`
find current owners by scope and ID across pins. Forward reads respect
each stored pin. Projection flattens one level, preserving array order
for array receivers with scalar or array members. Other collections
produce bags. Bare `value` is the subject and `value.value` reads its field.

Still open for BDP are cross-package computed members, the complete
lowering of paths, provider capability negotiation and migration of
existing descriptors. The SchedulingDependency hierarchy above is a
teaching example. The [Issue draft](constraints.md) preserves the
existing hierarchy and selects the three participating concrete types.

Run `python3 docs/design/reference-graph/examples.py` for the worked
results and graph counterexamples. This checks the proposed semantics
independently of a Lumen parser.
