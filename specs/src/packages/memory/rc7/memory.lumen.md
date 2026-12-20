---
distribution: BDP Common Packages
status: draft
implementation: partial
package: memory
version: 0.1.0-draft.1
extern.cli.mount: /memory
imports:
  model: "^0.2"
  core: "^0.2"
files:
  - operations.lumen.md
---

# Memory

A Memory owns its content and its immediate replacement, if any.
Constraints add obligations and a parent. See the [operations](operations.lumen.md)
for command names and signatures.

```lumen!
using model
using core
```

## Managed links

Keep the existing reference values in storage and on the wire. Each
annotated field binds one [compact relationship](../../model/model.lumen.md#relationship).
Succession links an older Memory to its replacement. Containment links
a narrower Constraint to its parent. Governance records direct obligations.
Requires connects peer constraints and permits mutual obligations.

```lumen!
---extern.bdp.acyclic: true
type Supersession is Relationship {
  computed source: ref<Memory>,
  target: ref<Memory>
}

---extern.bdp.acyclic: true
type Containment is Relationship {
  computed source: ref<Constraint>,
  target: ref<Constraint>
}

type Governance is Relationship {
  computed source: ref<Memory>,
  target: ref<Constraint>
}

type Requires is Relationship {
  computed source: ref<Constraint>,
  target: ref<Constraint>
}
```

## Memory

```lumen!
---: Durable Markdown content with an optional replacement.
---extern.bdp.title: title
---extern.bdp.body: body
type Memory is Bead {
  ---extern.cli.flag: title
  ---jsonschema: { minLength: 1 }
  title?: string,
  ---extern.cli.flag: body
  body: Markdown,
  ---extern.cli.flag: status
  ---jsonschema: { minLength: 1 }
  status?: string,

  ---extern.bdp.relationship: Supersession
  supersededBy?: ref<Memory>,
  computed supersedes { inverse(Memory.supersededBy) },
  computed isSuperseded { value.supersededBy != null },
  computed current: ref<Memory>,

  references?: set<ResourceRef>,
  externalSources?: set<ResourceRef>,
  ---extern.bdp.relationship: Governance
  subjectTo?: set<ref<Constraint>>
}
```

### Requirements

#### [memory-content] Keep status descriptive

Instantiate a Constraint only through a concrete subtype.
The body is required and may be empty. A title or status, when supplied,
must be nonempty. Neither label selects a successor. Remember defaults a
new omitted body to empty Markdown. Updating an existing key preserves
omitted fields. Recall reads the requested identity without redirecting
to its replacement. Forget retires the requested Memory.

#### [superseded-by-one-successor] Replace the old Memory

`supersedeMemory(old, new)` writes `old.supersededBy` and returns the
updated old Memory. Refuse a second successor even if identical. Reject
cycles, including self-replacement. Several old Memories can name the
same replacement. Its `supersedes` contains only immediate predecessors.

#### [memory-current] Return the terminal reference

Follow successors until one has none. Return that Memory's reference,
including the original when it has no successor. For A → B → C,
`A.current` and `C.current` both name C. `C.supersedes` contains B.
The successor-chain command returns B then C for A, excluding A.
A cycle, unavailable hop or exhausted budget must fail the terminal read.
Never report a partial chain's last visible node as current.

Read the owner and compute its links from the same snapshot. For
example, if A gains a successor during a read, return A and its
`current` from one side of that change. A concurrent edit cannot
justify omitting `current` or silently dropping A from a filtered list.

## Constraint

```lumen!
---: An obligation. Only concrete refinements can be instantiated.
abstract type Constraint is Memory {
  ---extern.bdp.relationship: Requires
  requirements?: set<ref<Constraint>>,
  ---extern.bdp.relationship: Containment
  subrequirementOf?: ref<Constraint>,
  computed requiredBy { inverse(Constraint.requirements) },
  computed subrequirements { inverse(Constraint.subrequirementOf) }
}

type Policy is Constraint {}
type Requirement is Constraint {}
type Scenario is Constraint {}
type Specification is Constraint {}
```

### Requirements

#### [requires-cycles] Allow mutual obligations

`createRequires(dependent, dependency)` adds the dependency to
`dependent.requirements` and returns the dependent. Missing sets read
as empty. Reject self-reference and duplicate elements in a supplied
set. Repeating a set insertion is a no-op. Distinct constraints may
require each other. `requiredBy` is the direct inverse of this set.

#### [subrequirement-one-parent] Nest by editing the child

`createSubrequirement(parent, child)` sets `child.subrequirementOf`
and returns the child. Refuse an existing parent, even the same one.
Check containment cycles independently from supersession. Ordinary
requirement cycles do not participate in either check.

#### [subrequirement-is-requires] Preserve family reads

Direct properties keep nesting separate from explicit requirements.
For each step, `listRequirements` follows the union of `requirements`
and `subrequirements`. Its reverse `listRequiredBy` combines `requiredBy`
with the optional parent. Deduplicate by identity. `getSubrequirements`
follows containment only. `getParent` returns zero or one summary.

## Ownership and visibility

### Requirements

#### [memory-reference-owner] Preserve direction for context pointers

At least one endpoint of `createReference` must be a Memory. If the
source is a Memory, insert the referent in its `references`. Otherwise
insert the source in the referent Memory's `externalSources`. Never
write both. Return the changed Memory. Reject a self-reference.
Forward and reverse reads combine both representations while preserving
the original source-to-referent direction.

Apply the same checks to Core edits. For A and B both of type Memory,
only A may store A → B, in `A.references`. Reject an edit placing A in
`B.externalSources` even when A has no stored reference to B yet.
Validate each new endpoint before committing. A foreign ID cannot
resolve to a local resource with the same name.

#### [memory-governance-owner] Require subject support

`createSubjectTo` adds a constraint to the subject's `subjectTo` and
returns the changed subject. Other bead types must explicitly support
that field and its writer or refuse with `ownership-unsupported`. Reject
self-subjection. Declaring governance neither runs an obligation nor
changes readiness. `listSubjects` reads the direct inverse.
`listConstraints` starts exclusively from the subject's `subjectTo`
set. From each obligation follow `requirements` and `subrequirements`
recursively. Do not follow another `subjectTo` during expansion.

For example, B is a subrequirement of A. If A has no direct obligation,
`listConstraints(A)` is empty. If A is subject only to C and C has no
requirements or children, the result contains only C. If a separate
subject S is subject to A, its result includes both A and B.

#### [memory-acyclic-fields] Check each declared reference graph

The `extern.bdp.acyclic` constraint belongs to Supersession and
Containment separately. Resolve each by defining authority and nominal
type. Include inherited occurrences in the same graph. Each present
field adds an arc from its owner to its target. An absent field adds none.
Reject self-links and cycles of any length. For example, a Policy and
a Scenario cannot supersede each other. A supersession from A to B and
a containment link from B to A are legal together. Keep these graphs
separate, even if their endpoint sets coincide.

A service that cannot enforce this constraint MUST refuse writes that
could violate it. Check the complete final graph inside the write's
serialization boundary, including multiple edits in one transaction.
Two concurrent writes that jointly close a cycle cannot both commit.
A visibility filter or traversal budget cannot establish acyclicity.

#### [memory-owner-atomicity] Version stored changes only

Validate the final graph atomically for operations and generic writes.
Require live local, floating references for these edits. Never discard
a pin or map a foreign ID to a local namesake. A pin on the owner
argument guards its current revision. A successful change advances
only the storing owner's revision. No-op writes, refusals and recomputed
inverses leave every revision unchanged. Reject retirement that would
break a surviving managed link. Context citations in `references` and
`externalSources` are ordinary references. Validate their endpoints on
insertion, but allow later retirement without a cascade or a rewrite.
A dangling citation does not identify a live result. Preserve access
checks on every hop.

#### [memory-traversal-depth] Bound and deduplicate expansion

Use one visible snapshot. Traverse breadth first, excluding the root and
emitting each identity once at its minimum depth. Reject negative depths. A depth of zero yields
no rows. The default maximum is 1000 hops for operations with a
`depth` parameter. Single-hop inverse reads stop at one.
`listConstraints` has no depth parameter and returns the full reachable
set. A service budget that leaves a reachable identity unseen requires
a refusal. Reaching an already visited identity at the boundary does
not by itself make the answer incomplete. Successor chains follow
chain order. Collection order otherwise carries no extra meaning.

## Read views

```lumen!
type MemorySummary { ref: ResourceRef, title?: string, status?: string }
type MemoryView { title?: string, status?: string, body: Markdown }
```
