---
distribution: BDP Common Packages
status: draft
implementation: none
package: annotation
version: 0.1.0
extern.cli.mount: /
imports:
  model: "^0.2"
  core: "^0.2"
---

# Annotation

Install this candidate with [Issue](../../issue/rc7/issue.lumen.md).
The manifest version is a local binding placeholder.
Exclude the legacy compatibility types and overlapping Proposed commands.
Issue owns [comment](../../issue/rc7/operations.lumen.md#addcomment)
including the `comments add` spelling. Resolve installed operations by member ID.

```lumen!
using model
using core
```

## AnnotationTarget

The annotation owns one compact [relationship](../../model/model.lumen.md#relationship).
Its endpoint pair identifies the annotation and its target. Different
annotations can refer to the same bead.

```lumen!
---: A managed link from an annotation to the annotated bead.
type AnnotationTarget is Relationship {
  computed source: ref<Annotation>,
  target: ref<Bead>
}
```

## Annotation

```lumen!
---: A separately identified resource attached to a bead.
abstract type Annotation is Bead {
  ---: The local, unpinned target.
  ---extern.bdp.relationship: AnnotationTarget
  target: ref<Bead>
}
```

### Requirements

#### [annotation-live-target] Validate the endpoint on every path

The service MUST check that the target is live and accessible to the
writer when creating or retargeting a Label or Comment, including by Core
and import. Serialize validation with retirement. A failed check MUST
leave state unchanged and disclose no protected target information.

#### [annotation-retirement] Include annotations in the deletion set

For [Core delete](../../core/core.lumen.md#delete) preview and execution,
the service MUST add every live Label and Comment targeting each affected
resource, recursively. Apply Core disclosure, permission, limit and cascade
consent checks. Validate surviving managed links against that final set
and recompute at commit. Retire the entire set atomically or change
nothing. Removing an annotation alone never retires its target.

#### [annotation-rev-neutral] Keep histories separate

Each annotation MUST have its own identity and provenance. Writing one
MUST leave the target's stored state and revision unchanged. On versioned
scopes show the actual opaque revision IDs in history. Never substitute
local ordinals or invent revisions on unversioned scopes.

## Label

```lumen!
---: One application of a name to a target.
type Label is Annotation {
  ---: The exact label name.
  name: string
}
```

### Requirements

#### [label-live-key] Enforce uniqueness across all writes

The service MUST maintain at most one live Label, including refinements,
per (resolved target identity, exact name) in a scope. This resource key
excludes revision, application ID and retired rows. Enforce it across
the complete final state under write serialization, including concurrent
writers, imports, bulk operations, changes of type, name or target and
direct Core writes. A conflicting Core create or edit MUST fail atomically
even if the other Label is hidden. Never reveal a hidden match. Refuse
writes when uniqueness cannot be ensured.

#### [label-new-application] Preserve earlier applications

After retirement the service MUST allocate a fresh ID for a new application
of the same key. Existing retained versioned pins MUST continue to resolve
to the earlier application under the usual access rules.

## Comment

```lumen!
---: A distinct contribution to a target's discussion.
type Comment is Annotation {
  ---: Comment text.
  body: string,
  ---: Attribution established at creation.
  readonly author: string,
  ---: Optional ordinary reference to a comment on the same target.
  inReplyTo?: ref<Comment>
}
```

### Requirements

#### [comment-attribution] Separate authorship from authentication

The service MUST default attribution to the creating actor and accept a
different author only with authorization. Reject unauthorized attribution
before writing. Preserve the actual authenticated principal in provenance.
Neither the author nor advertised actor metadata changes authentication.
A Core body cannot set the read-only author. Edits preserve attribution.

#### [comment-order] Preserve insertion order

For each target the service MUST return visible comments in append order
on repeated timeline reads, including Issue projections. Serialize concurrent
appends and preserve input order within a batch. Equal timestamps and
identical bodies still yield separate entries. Editing or replying MUST
NOT reorder existing entries. Timestamp and arbitrary ID alone cannot
establish this order.

#### [comment-reply-shares-target] Validate threads

A reply MUST share its parent's target. Validate that constraint on writes.
Retiring a parent comment alone leaves its replies and their ordinary
`inReplyTo` references intact.

## listComments

Read the timeline for a target or all visible discussions in the addressed scope.

```lumen!
---: List visible comments in insertion order per target.
---extern.cli.name: "comments"
---bdp.path: annotation/comments
readonly operation listComments(
  ---: Restrict the timeline to this target.
  ---extern.cli.positional: 0
  ref?: ref<Bead>
)
  ---: Visible live comments.
  -> [rep<Comment>]
```

## addLabels

Apply each requested name to each target.

```lumen!
---: Apply labels to targets.
---extern.cli.name: "label add"
---bdp.path: annotation/label/add
operation addLabels(
  ---: Targets to annotate.
  ---extern.cli.positional: 0
  refs: [ref<Bead>],
  ---: Names to apply.
  ---extern.cli.positional: 1
  labels: [string]
)
  ---: The current application for each requested pair.
  -> [rep<Label>]
```

### Requirements

#### [label-key-upsert] Return the existing application

For each authorized pair the service MUST atomically return the existing
live Label without writing a revision or create and return one if absent.
Concurrent adds for the same pair converge on one identity. Check access
even on repeats. A direct Core create never acquires this no-op behavior.

## removeLabels

Remove the named applications or match a prefix.

```lumen!
---: Retire matching labels.
---extern.cli.name: "label remove"
---bdp.path: annotation/label/remove
operation removeLabels(
  ---: Targets to inspect.
  ---extern.cli.positional: 0
  refs: [ref<Bead>],
  ---: Exact names to remove.
  ---extern.cli.positional: 1
  labels: [string],
  ---: Alternative prefix when the names array is empty.
  prefix?: string
)
  ---: Identities of applications retired by this call.
  -> [ref<Label>]
```

### Requirements

#### [label-remove-absent] Succeed on absent names

After authorization the service MUST retire matching live applications
under the same deletion checks as Core. An absent match succeeds without
writing a revision or adding a result. Reject a prefix combined with exact names.
