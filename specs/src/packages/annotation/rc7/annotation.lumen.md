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
Annotation owns [comment](#addcomment)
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

#### [annotation-retirement] Retire live Labels and Comments with the target

When a target is retired, the service MUST retire all its live Labels
and Comments in the same transaction. Include them in the affected set
for [Core delete](../../core/core.lumen.md#delete). Validate surviving
managed links against the final set and recheck at commit. Any refusal
leaves the entire set unchanged. Removing a Label or Comment alone never
retires its target. A reply's `inReplyTo` is distinct from its target.

> **Open** — Additional consent remains under review. This rule does
> not change Core delete controls.

#### [annotation-rev-neutral] Keep histories separate

Each annotation MUST have its own identity. When
[provenance is supported](../../../protocol.lumen.md#s2-4), each Label
and Comment MUST carry its own provenance even without revisions. A
Comment's author alone cannot supply that evidence. Writing an annotation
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
before writing. Where provenance is supported, preserve the actual
authenticated principal in it. Store the author independently even on
a scope that has opted out of provenance.
Neither the author nor advertised actor metadata changes authentication.
A Core body cannot set the read-only author. Edits preserve attribution.

On [current-state import](../../../protocol.lumen.md#s6-3), preserve
the stored author when authorized. Check permission to restore a
different attribution from the importing actor. Refuse unauthorized
attribution without rewriting it. Keep the authenticated importing
principal distinct in provenance. An edit cannot change the original
author.

#### [comment-order] Preserve insertion order

For each target the service MUST return visible comments in append order
on repeated timeline reads, including Issue projections. Serialize concurrent
appends and preserve input order within a batch. Equal timestamps and
identical bodies still yield separate entries. Editing or replying MUST
NOT reorder existing entries. Timestamp and arbitrary ID alone cannot
establish this order.

Current-state export MUST preserve relative append order per target,
including across segment and page boundaries. On import, append new
comments for each target in file order, even when validation stages
records in another order. Preserve the positions of existing comments
on edits and replays. Interleaving comments for other targets has no
effect on that order.

#### [comment-reply-shares-target] Validate threads

A reply MUST share its parent's target. Validate that constraint on writes.
Retiring a parent comment alone leaves its replies and their ordinary
`inReplyTo` references intact.

## addComment

Append to the [Annotation timeline](#comment).
The optional author is the requested attribution.

```lumen!
---: Append a comment to a bead.
---extern.cli.name: "comment"
---extern.cli.aliases: [ "/comments/add" ]
---bdp.path: annotation/comment
operation addComment(
    ---: The bead to comment on.
    ---extern.cli.positional: 0
    target: ref<Bead>,

    ---: The comment text (or read it from `-f FILE`).
    ---extern.cli.positional: 1
    body: string,

    ---: Author to attribute when authorized.
    author?: string
  )
  ---: The new comment.
  -> rep<Comment>
```

### Requirements

#### [annotation-comment-author] Apply Annotation attribution

The service MUST enforce the comment attribution rule above
and live target checks in the append transaction. Bind `--author` to
`author`. Send `--actor` only through advertised request metadata.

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

## Bulk label operations

These operations use the installed [Issue](../../issue/rc7/issue.lumen.md)
contract for issue membership and direct children. Resolve that binding
at the service. Annotation takes bead references to avoid a circular import.

### Requirements

#### [label-bulk-selection] Resolve the complete selection at the service

The service MUST resolve each selection and validate the corresponding
writes under the same serialization boundary. Enforce live keys, target
access, authorization and existing retirement rules. Refuse before writing
if the service cannot establish the complete selection, authorize the
effects or disclose the result. Never silently truncate a selection or
reveal hidden matches. A client MUST NOT emulate these calls by listing
a page and issuing individual edits.

### renameLabel

`bd label rename urgent critical` changes the spelling everywhere in the
addressed scope. Use `--dry-run` for a preview.

```lumen!
---: Rename a label across issues and wisps.
---extern.cli.name: "label rename"
---bdp.path: annotation/label/rename
operation renameLabel(
  ---: Current label name.
  ---extern.cli.positional: 0
  oldLabel: string,
  ---: Destination label name.
  ---extern.cli.positional: 1
  newLabel: string,
  ---: Preview the selection without writing.
  ---extern.cli.flag: dry-run
  dryRun?: bool = false
)
  ---: Affected targets and the subset already carrying the destination.
  -> LabelRenameResult
```

#### LabelRenameResult

```lumen!
---: Counts include each affected target once.
type LabelRenameResult {
  ---: Number carrying the source, including collisions.
  renamed: integer,
  ---: Number of those targets already carrying the destination.
  merged: integer,
  ---: Affected targets for a preview.
  issues?: [LabelRenamePreview]
}
```

##### LabelRenamePreview

```lumen!
---: One affected issue or wisp in a preview.
type LabelRenamePreview {
  ---: Target of the label application.
  issue: ref<Bead>,
  ---: Current issue title.
  title: string
}
```

#### Requirements

##### [label-rename-selection] Match the exact source everywhere

Trim both arguments and reject empty names, equal names and either name
starting with the reserved `provides:` prefix. The service MUST select
every issue and wisp carrying the exact live source name, including closed
issues. An empty selection succeeds with both counts zero. A dry run MUST return
the preview rows and estimated counts without writes. Execution MUST
select again, omit preview rows and report actual committed counts.

##### [label-rename-coalesce] Preserve the destination application

The service MUST replace the source with the destination atomically across
the selection. On each target already carrying both, retire only the source
and preserve the destination ID, revision and provenance unchanged. Count
that target once in both totals. Otherwise leave one live destination and
no live source. Leave destination-only targets untouched. Preserve retained
history and enforce `label-new-application`. A concurrent add cannot
produce duplicate live destinations. Any failure rolls back the rename.

### propagateLabel

`bd label propagate P urgent` applies the supplied name to P's immediate
children. P identifies the group and need not carry that name.

```lumen!
---: Apply one label to the direct children of an issue.
---extern.cli.name: "label propagate"
---bdp.path: annotation/label/propagate
operation propagateLabel(
  ---: Parent issue.
  ---extern.cli.positional: 0
  parent: ref<Bead>,
  ---: Name to apply.
  ---extern.cli.positional: 1
  label: string
)
  ---: One current application per direct child.
  -> [rep<Label>]
```

#### Requirements

##### [label-propagate-direct] Follow only the immediate parent relation

Trim the name and reject empty or `provides:` names. Require a live,
accessible Issue parent. The service MUST apply `label-key-upsert` to
each live direct child, preserving existing applications without revision
changes. Exclude the parent, deeper descendants and unrelated dependency
edges. Return an empty array when there are no children.

### removeLabelsByPrefix

`bd label remove A B --prefix pool:` removes each target's own matching
names. The existing `label remove` binding dispatches this flag form to
the dedicated operation. It introduces no second command. The prefix
form of `removeLabels` has the same semantics.

```lumen!
---: Retire labels matching a literal prefix on the specified targets.
---extern.cli.hidden: true
---bdp.path: annotation/label/removeByPrefix
operation removeLabelsByPrefix(
  ---: One or more targets.
  refs: [ref<Bead>],
  ---: Nonempty literal prefix.
  prefix: string
)
  ---: Identities of applications retired by this call.
  -> [ref<Label>]
```

#### Requirements

##### [label-remove-prefix] Match each target separately

With `--prefix`, every positional argument MUST resolve to a target.
Reject missing targets, an empty prefix or a combination with exact names.
The service MUST retire every live match on those targets only, once per
application. Match the start of the exact name, case sensitively, without
patterns or substring search. Apply `label-remove-absent` to unmatched
targets. When no target has a match return an empty array.
