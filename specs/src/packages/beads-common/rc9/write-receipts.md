# Beads command write results · RC9 draft

[Decision 75](https://github.com/gastownhall/bdp/issues/813#issuecomment-8087843659)
applies to connected Beads commands claiming native output compatibility.
This is a product result contract for review, outside the RC8 manifest.
It assigns no operation IDs, changes no routing precedence and grants no
new authority. Use only a verified installed binding with the corresponding
result. Keep existing flags, aliases, argument normalization, authorization,
consent, confirmation, preview and failure behavior for each operation.

## What the write must establish

A product operation MUST capture its result from the same decision that
applies the edit or accepts a no-op. Return that value as the success of
the existing Call. Bind it to the addressed target, normalized inputs,
caller and that invocation. Materialize any promised snapshot before a
later writer can affect it. An accepted protected retry returns the saved
result under the existing replay rules. A fresh invocation with identical
arguments can have a different result.

The following names describe success **values**, not new Reply fields.
Require all listed fields unless marked optional. Preserve exact JSON
types, empty values, array order and authorized native extension fields.
The CLI projects the specified value to native JSON, without adding
receipt fields to the native output.

| Command | Product success value | Native JSON and meaning |
| --- | --- | --- |
| `bd remember TEXT --key K` | Object with string `key`, `value` and `action` | Print the object. Use the resolved key and full stored text. Action is `remembered` for a new row or `updated` when replacing an existing row, even with equal content or a prior empty string. |
| `bd label add ID NAME`, `bd label remove ID NAME` | Ordered array of objects with string `issue_id`, `label` and `status` | Print the array. Return one row per resolved pair in native report order. Add reports `added` or `unchanged`. Remove reports `removed` or `unchanged`. An authorized no-op succeeds. |
| `bd tag ID NAME` | Complete authorized native Issue object at write completion | Print the whole object, including the resolved ID, title and all returned fields. First and repeat both use this shape. Neither implies that a label moved. |
| `bd comment ID TEXT`, `bd comments add ID TEXT` | Object with `comment` and optional string `targetTitle` | Print only `comment`, the stored native Comment with string `id`, `issue_id`, `author`, `text` and timestamp string `created_at`. Supply title context from this write when authorized and needed for native feedback. |

For Memory, preserve the native warning fields when established by that
backend. A stored write with a failed version commit carries
`committed: false` and `commit_error`, plus `commit_indeterminate: true` or
`dirty_config_keys` where applicable. Ordinary success omits these fields.
Never infer a local commit or revision number from a BDP revision.

For mixed label edits, establish each pair's status inside the edit.
One aggregate change bit is insufficient. This adds no batch atomicity
promise. An absent label on a live accessible target differs from a missing
or inaccessible target. Check the target and permissions even on repeats.
Capturing the effective Issue for tag does not bump the target revision
or turn a Label into a stored Issue property.

Authorize requested comment attribution before appending. A denial
MUST leave the timeline unchanged and return no successful receipt,
protected title or substituted author. Never retry without the requested
author. A returned author does not establish channel authentication.

## When the evidence is unavailable

Keep [Memory remember](../../memory/rc7/operations.lumen.md#remember)
returning MemoryView and [Annotation](../../annotation/rc7/annotation.lumen.md)
returning Label applications, retired references or a Comment as declared.
Do not change these general operations to produce Beads output. A generic
result that actually establishes all required facts can be projected
directly. HTTP success, an application ID, a prior read, a later Show,
an empty collection without target context or presentation prose cannot
supply a missing fact. Never dispatch another write to improve the answer.

When a successful result lacks a promised machine field, record a
compatibility gap. Do not fabricate a success object, turn absence of
evidence into `unchanged`, or report the write itself as failed. Use
neutral human wording such as “Label present” only when presence is
known. For example, the native tag message says “Added” even on a
repeat, but the whole Issue alone cannot substantiate that verb.
Keep refusal, unknown settlement and successful no-op distinct.

## Native source evidence and replay

The reference is [gascity/beads at c9d5848a9f844883f269ec59442bb95a0fdc5311](https://github.com/gascity/beads/tree/c9d5848a9f844883f269ec59442bb95a0fdc5311).
These are source observations. The offline vectors are synthetic.

- Memory [reads existence in the transaction](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/internal/storage/memoryops/memories.go#L78-L97),
  [selects the verb](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/memory.go#L624-L632)
  and [renders JSON and warnings](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/memory.go#L293-L332).
- Label [reports per pair](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/label.go#L247-L302).
  [Embedded tests](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/label_embedded_test.go#L530-L600)
  cover present, absent and mixed results. The [native multi-label pre-read](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/label.go#L134-L150)
  can race. Compare the output shape without copying that race.
- [Direct tag](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/tag.go#L70-L94)
  reads back and can emit nothing on a missing snapshot. [Proxied tag](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/mutate_proxied_server.go#L251-L272)
  uses the update result. Empty output cannot prove whole-Issue parity.
- [Comment](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/comment.go#L182-L199)
  and [comments add](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/cmd/bd/comments.go#L217-L271)
  print the [stored Comment](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/internal/types/types.go#L1826-L1832).
  The connected denial control comes from [Annotation attribution](../../annotation/rc7/annotation.lumen.md#comment-attribution-separate-authorship-from-authentication).

Run `python3 -B conformance/v3/product_receipts.py` from the repository root.
For future matched runs, pin both clients, service, package, store and policy.
Use equivalent fresh fixtures and the same native argv including `--json`.
Record original command exit, stdout, stderr and ordered application traffic.
Pause delivery after settlement, independently change the Issue title and
labels, then release the original response. Compare the receipt and machine
output to the original write snapshot **before** allowing any verification
GET. Record generated ID and timestamp correspondences from the writes.
A later point read may confirm the intervening edit only. Check the
timeline and effect counts separately, including zero appends on denial.

This slice leaves Issue workflow rows (#801), label listing (#817),
connected reports (#870) and forget consent (#1139) separate.
