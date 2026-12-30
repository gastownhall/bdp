---
distribution: BDP
status: candidate
implementation: partial
package: core
version: 0.2.3
imports:
  model: "^0.2"
files:
  - wire.lumen.md
---

# Core

[show](#show) · [list](#list) · [create](#create) · [update](#update) · [delete](#delete) · [types](#types) · [operations](#operations) · [revisions](#revisions) · [changes](#changes) · [invoke](#invoke) · [export](#export) · [import](#import) · [Wire formats](wire.lumen.md)

Core defines application data behavior. It imports the
[type vocabulary](../model/model.lumen.md) and supplies the exact
[wire formats](wire.lumen.md) for [Protocol](../../protocol.lumen.md).

```lumen!
using model
```

## Sequence transfer

A Call can take one `seq<T>` or `stream<T>` parameter and return a
sequence as its entire success. The directions are independent. See the
[signature rules](../model/model.lumen.md#signature),
[import example](wire.lumen.md#request) and
[Call framing](../../protocol.lumen.md#s5-5).

```lumen
readonly operation matches(prefix: string)
    -> seq<integer>
```

A finite `seq<T>` supports a complete JSON or Markdown result. A
`stream<T>` may stay open. Use JSONL or SSE for continuous output. See [pages](../../protocol.lumen.md#pages)
for mandatory finite reads and optional stream support. For example, the following Call has JSONL input
and JSONL or SSE output. Its arguments and results need no annotations.

```lumen
readonly operation follow(prefix: string, events: stream<string>)
    -> stream<string>
```

These rules apply to Call. Intrinsic GET collection formats and the
backup file keep their own framing. An ordinary `[T]` remains one value.

## Names

Aliases provide alternate names within a scope.

### Alias

An alias gives another resource a local name.

```lumen!
type Alias is Bead {
  target: ref<any>
}
```

#### Requirements

##### [alias-single-hop] Resolve an alias once

Without `aliases` in [ScopeCapabilities](wire.lumen.md#scopecapabilities),
refuse creation of a Core Alias with 501 `capability-not-supported`.
Determine this by resolved type identity. An unrelated type named Alias
does not require this capability. Disabling support does not hide an
existing Alias from authorized ordinary reads.

When assigned or resolved, an alias MUST identify a non-alias target in
the same scope. A create, retarget, revival or type change MUST NOT
introduce a foreign target, a chain or a cycle, including by turning
the current target of an unpinned alias into another Alias. Check the
resulting state atomically. A refused write leaves every affected
resource and its revision unchanged.

An Alias alone does not restrict target retirement. Retirement leaves
the Alias and its revision intact. Unpinned resolution of the retired
target fails. Revival as a valid non-alias restores current resolution.
An authorized pin to a retained live target revision keeps resolving
to that exact revision through retirement and revival. A tombstone
is never a successful resolution.

Ordinary Show of an Alias returns the Alias bead at its own identity.
Its target is reference data. Reading or writing the alias by ID MUST
NOT implicitly redirect the operation to the target.

When a caller explicitly resolves a name, read the addressed resource
in the selected scope under the caller's authority. A non-alias already
names itself. For an Alias, follow exactly one target in that same
scope. Honor the revision on the alias read independently of any pin
on its target. Authorize the target read separately. Return the target's
own identity, including its observed revision when versioned.

Refuse resolution if the target is another Alias, even in a cycle.
Never switch scopes, fall back from an unavailable pin to current,
create a dangling target or turn a failed lookup into a write.
If a caller uses the result for a later operation, address the resolved
resource and apply that operation's authorization, pin and guard rules.
Resolution grants no write access. It does not introduce a new Show
parameter or require a separate wire operation.

For example, reading alias `today` at revision `a1` can yield
`{"target":{"id":"posts/8","rev":"p3"}}`. Resolving that alias reads
`posts/8` at `p3`, even if the current alias names a different post.

### AliasCaps

The presence of this record advertises alias support.

```lumen!
type AliasCaps {}
```

## Computed properties

Storage and computation affect how a property participates in revision history.

### Requirements

#### [core-computed-properties] Separate computed values from stored state

A read-only property can be stored. A computed property derives its value at
read time. Both appear in representations except for the computed
[source of a managed link](../model/model.lumen.md#relationship-definition-bind-a-relationship-by-name),
which belongs to its occurrence. Exclude computed values from
stored revision identity. A change in a computed value alone creates no
history entry or resource change event. The response validator accounts
for the value returned. Evaluate list, query, count and write predicates
against the same visible whole resource as a point read, including its
computed values, before selection or limiting. For a guard compute that
view inside the transaction that checks and applies the write.

For a pinned read, take stored properties from the requested revision.
Compute the visible properties of that revision at read time under the
caller's current permissions. For example, adding a visible comment can
change the comments returned for a pinned Issue without changing its
stored title or revision. Report the stored change on the Comment alone.
A pin does not select a historical snapshot of the surrounding store.

## show

Read a resource at its current or pinned revision. Supply a [selector](#selector) to retrieve a projection.

```lumen!
---: Show one bead or a saved version of it.
---extern.cli.longHelp: Without a revision you get the current bead. For example, bdp show notes/42@r1 reads the version named r1.
---bdp.path: core/show
readonly operation show(
    ---: Give the ID of the bead to read.
    ---extern.cli.positional: 0
    ---extern.cli.flag: target
    target: ref<any>,
    ---: Choose which fields to return for each matching bead.
    select?: selector) -> ProjectedResource
```

### selector

Choose which locations to include or omit and which references to expand.

```lumen!
type selector {
  include?: [ JsonPointer ],
  omit?:    [ JsonPointer ],
  expand?:  [ LocalName ]
}
```

### JsonPointer

A JSON Pointer identifies a location within the representation.

```lumen!
type JsonPointer is string
```

### ProjectedResource

The result retains the resource identity and type. A projection can omit the body or individual fields.
Even without a selector, Show and List exclude the backup envelope
fields [current and transaction](wire.lumen.md#resource).
Selecting `/body/current` still addresses the user's property.

```lumen!
---jsonschema: { projected: true }
type ProjectedResource {
  id:            ResourceId,
  authority?:    Authority,
  type:          PathString,
  body?:         any,
  metadata?:     Metadata,
  provenance?:   Provenance,
  createdAt?:    Timestamp,
  storageClass?: StorageClass,
  retired?:      bool
}
```

### Requirements

#### [core-show-get] Read one resource by GET

Core’s `show` is the signature of [Protocol Show](../../protocol.lumen.md#s4-2).
Identify it by Core authority and member name, even under a different
installation path. An unrelated operation named `show` keeps its own binding.
Prefer direct resource GET only when known to preserve the requested semantics,
access checks and binding permissions. Respect an explicit route and
never switch on refusal. For this direct binding, apply the following rules.
To obtain the declared result, clients MUST send `Accept: application/json`.
An HTTP reader can instead request the [Markdown projection](../../protocol.lumen.md#s4-2)
directly from the same URL. This includes ad hoc beads and exact
tombstone pins. Apply selectors to the JSON envelope before lifting
properties into front matter. For example, `/body/color` still addresses
the body property rendered as `color`. The Markdown layout never changes
selector paths, the JSON result or the authority of a write.

Resolve the target scope at the client. Use `target.id` as the resource
path and, when pinned, send `target.rev` as `revision`. For example,
`{"id":"issues/42","rev":"r7"}` reads `GET /issues/42?revision=r7`.
When supplied, encode `select` once as a UTF-8 JSON query value on that
same GET. Without `select`, the JSON response is the whole resource.
[Conditional reads](../../protocol.lumen.md#s3-7) apply to the selected
representation. A 304 reuses the matching cached result.

Installed safe Show also supports ordinary [Call](../../protocol.lumen.md#s5-2).
For example, with Show installed at `actions/s`, use
`GET /actions/s/-/call?target=issues%2F42%40r7` for the pin above.
Send a structured selector together with its structured target in
POST arguments or in the single GET Call `bdp-args` object when eligible.
Apply the same pin, visibility and selection rules. Whole JSON here
returns a GET Outcome or a POST Reply. Only the direct resource URL
returns the bare representation and accepts the special `select` query.
The catalog's GET entry describes that preferred direct binding.

Check permission to invoke the installed operation on Call. Resolve
the requested target and enforce read access before dispatch. As on
direct Show use a bare Problem for a missing or concealed target or
unavailable pin (404), disclosed denial (403), current retired permanent
ID (410) or pin on an unversioned service (400). Preserve readable
historical revisions, including exact tombstone pins. Never drop a pin
or substitute current state. A fault after dispatch uses Call settlement.

For Show and each installed Core List result, start with the whole
authorized representation. Apply `expand`, then `include`, then `omit`.
These steps describe the result. A service need not fetch values the
caller will never see.

Each `expand` name selects one direct body property. Use its declaration
in the effective schema for the resource being read. Expand a reference
or each reference in a collection one hop, inline at its original
position. Preserve order and duplicates. Never infer a reference from
an object with an `id`, walk arbitrary nested paths or follow inverses.
Only local references are eligible.

For a [relationship](../model/model.lumen.md#relationship-definition-bind-a-relationship-by-name),
follow only the declared target. For a compact link, replace the reference
itself. For a record link, replace only `target`, keeping the discriminator
and payload intact. Never add `source` or expand other references in the
payload.

For each eligible occurrence substitute the whole target representation
authorized for this caller, respecting the exact pin if present. Do not
expand references inside that representation, even on a self-reference.
If a target cannot be resolved or read, keep the original authorized
reference at that position. Never substitute a current target for an
unavailable pin. Apply inclusion and omission normally in either case.
Expansion produces no side collection and changes neither stored
references nor revisions.

Resolve every `include` and `omit` JSON Pointer against that same expanded
representation. With `include` absent, start with every location.
Otherwise mark just the requested locations and their contents. Then
subtract omissions. Repeated pointers have no additional effect.
Ignore absent locations. Always preserve the result's own `id` and
`type`. Thus `{}` returns the whole authorized representation,
`{"include":[]}` returns only identity and type, and `{"omit":["/body"]}`
excludes the body while retaining other authorized fields.

A selected container survives removal of its last child as `{}` or
`[]` unless the container itself was omitted. This includes containers
selected by the whole representation or a selected ancestor. Do not
synthesize ancestors for paths with no surviving selection. Including
only `/body/tags/0` and omitting it leaves identity and type alone.
Including `/body/tags` instead retains an empty array for a one-item list.

At every array depth use the original indices for both steps. Compact
once in original order after subtraction. A renderer MUST NOT expand
references or apply the selector again. For example, with
`{"expand":["owner"],"include":["/body/owner/body/name"]}`, an accessible
owner contributes just its name under `body.owner.body`. If the owner
remains a reference, that pointer is absent.

For example, suppose `metadata.bag` contains `[0,1,2,3,4]`. Including
`/metadata/bag/4`, `/metadata/bag/1` and `/metadata/bag/3`, then omitting
`/metadata/bag/1`, yields `[3,4]`. Omitting `/metadata/bag/0` instead
yields `[1,3,4]`.

Distinguish unsupported expansion from an individual target that cannot
be read. Reject an unsupported option even if `include` is empty. For
Show use the [Protocol selector rules](../../protocol.lumen.md#s4-2).
Installed List enforces its own [limits](#core-list-limits-enforce-the-installed-restrictions).
A projected result may be incomplete and cannot establish the full
replacement state.

A client offering multi-ID show issues one GET per input against the
appropriate service. Preserve input order, duplicate positions, pins
and each individual miss, including the distinction between 404 and 410.
The reads share no snapshot guarantee.

## list

Call the installed Core list operation to filter or order resources. Use the same [selector](#selector) as [show](#show) to project the results.
[Protocol List](../../protocol.lumen.md#s4-3) is the mandatory subset.
Identify Core by authority and member. Keep GET Call for compatible
arguments including `where`, `sort` and `select` via
[structured GET Call](../../protocol.lumen.md#s5-2). Keep POST Call for the whole signature.
Lower to the intrinsic only under Protocol's equivalence rule.

All five List inputs (`where`, `sort`, `limit`, `select` and `includeSystem`)
are optional. The installed Signature MUST declare `required: false` on
each. Only `includeSystem` has a default, the Boolean `false`. Its Lumen
initializer makes it optional. A required parameter with the same default
would be a different Signature. When the caller omits `includeSystem`,
leave it absent on the wire. The service applies the default. Explicit
`null` is invalid.

```lumen!
---extern.bdp.limits: ListLimits
---: List the beads you can see.
---extern.cli.longHelp: System beads stay hidden by default. Try bdp list --limit 5 to see the first five matches.
---bdp.path: core/list
readonly operation list(
    ---: Keep beads that match all supplied conditions.
    where?: Filter,
    ---: Choose which fields determine the order of matching beads.
    sort?: [SortKey],
    ---: Return the first matching beads in order. Zero or omission requests all matches.
    limit?: integer,
    ---: Choose which fields to return for each matching bead.
    select?: selector,
    ---: Include visible system beads alongside ordinary beads.
    ---extern.cli.flag: include-system
    includeSystem: bool = false) -> seq<ProjectedResource>
```

### Filter

All conditions in the array must match. The same predicate language applies to write guards.

```lumen!
type Filter is [ listCondition ]
```

### listCondition

Apply the [Core union tags](wire.lumen.md#core-union-tags) to every
condition, including inside `not`. List predicates, Update and Delete
guards and the advertised [ConditionKind](#conditionkind) use
`contains-any` and `is-type` for `containsAny` and `isType` respectively.

A single predicate tests a field, checks the type or negates a condition.

```lumen!
type listCondition is union {
  compare     { field: FieldPath, op: "eq"|"ne"|"lt"|"le"|"gt"|"ge"|"in", value: any }
  matches     { field: FieldPath, pattern: string, using: "substring"|"glob"|"regex" }
  has         { field: FieldPath }
  missing     { field: FieldPath }
  contains    { field: FieldPath, value: any }
  containsAny { field: FieldPath, values: [ any ] }
  excludes    { field: FieldPath, value: any }
  isType      { type: TypeTest, match: "exact" | "is-a" = "is-a" }
  not         { condition: listCondition }
}
```

### FieldPath

Each segment names a field, starting at the resource envelope.

```lumen!
type FieldPath is [ string ]
```

### SortKey

A sort key selects a field and an optional direction.

```lumen!
type SortKey {
  field:      FieldPath,
  direction?: "asc" | "desc"
}
```

### ListLimits

The installed operation can restrict predicates, sorting, projection and logical result size.

```lumen!
type ListLimits {
  ---jsonschema: { uniqueItems: true }
  filterFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  sortFields?: [FieldPath],
  ---jsonschema: { uniqueItems: true }
  conditions?: [ConditionKind],
  sort?: bool,
  selector?: bool,
  ---jsonschema: { minimum: 1 }
  maxResultSize?: integer
}
```

### ConditionKind

These names identify the wire forms of conditions in the installed limits.

```lumen!
type ConditionKind is "compare" | "matches" | "has" | "missing" | "contains" | "contains-any" | "excludes" | "is-type" | "not"
```

### Requirements

#### [core-list-selection] Select before limiting

Check enumeration permission and select the same population as
[Protocol List](../../protocol.lumen.md#s4-3). Omission or false excludes
decoded scope-relative IDs starting with `sys/`. True includes visible
system and ordinary resources in one sequence. A type condition does
not opt in. Evaluate `where` and sort keys against the original
whole authorized representation, before expansion or projection.
An absent or empty filter matches every candidate. Field paths start at
the envelope, for example `["body","status"]`. The same conditions apply
to write guards. An absent field satisfies `missing` and fails other
field tests. Evaluate `not` by negating its nested condition.

Order all matches using [Model's explicit key order](../model/values.lumen.md#sort-key-order-compare-keys-in-sequence),
including its rules for default direction and deterministic ties.
Preserve the same default order across bindings. Apply a positive `limit` to
the ordered sequence and only then apply `select`, including expansion,
as for [Show](#show). Omitted or zero `limit` requests all
matches. Return a finite sequence. JSON materializes it as an array. An empty success has zero JSONL or SSE items. Page links resume delivery within the selected result only.

For example, given List installed at `actions/42` under `/blog/`,
`GET /blog/actions/42/-/call?includeSystem=true&limit=2` selects the
same first two matches as `POST /blog/actions/42/-/call` with this JSON
Request.

```json
{"arguments":{"includeSystem":true,"limit":2}}
```

Use one lowercase Boolean in ordinary GET parameters and a JSON
Boolean in `bdp-args` or POST arguments.
Reject malformed values and duplicate names before dispatch under the
[Call rules](../../protocol.lumen.md#s5-2). A POST query cannot supply
an argument.

**Independent ID windows.** Suppose discovery resolves installed Core
List to `actions/42` at both the root and the `/blog/` mount. Verify
`compare`, sort and a logical limit of two are supported. Check field
cost for both uses. Require authorization and the complete request on
each read. If unavailable, stop without a broader read or fallback.
For an explicit intrinsic request use [Protocol ID windows](../../protocol.lumen.md#s4-3).
Both bindings reject `after`.

Start strictly above the decoded local string `notes/0`. Use
`["id","id"]` for both comparison and ascending order. The outer `id`
is a ResourceId record. Compare its inner string, without the scope,
revision or URL escaping. Do not assume a default ID order. Filter the
authorized population before sorting and limiting. Request whole JSON
for each window. Each decoded object below is also the exact value of
`arguments` for a POST to the same path with `Accept: application/json`.
Compare the GET Outcome with the POST Reply’s outcome under unchanged
conditions.

```json
{"where":[{"kind":"compare","field":["id","id"],"op":"gt","value":"notes/0"}],"sort":[{"field":["id","id"],"direction":"asc"}],"limit":2}
```

```http
GET /actions/42/-/call?bdp-args=%7B%22where%22%3A%5B%7B%22kind%22%3A%22compare%22%2C%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22op%22%3A%22gt%22%2C%22value%22%3A%22notes%2F0%22%7D%5D%2C%22sort%22%3A%5B%7B%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22direction%22%3A%22asc%22%7D%5D%2C%22limit%22%3A2%7D&bdp-format=json HTTP/1.1
Host: example.org

GET /blog/actions/42/-/call?bdp-args=%7B%22where%22%3A%5B%7B%22kind%22%3A%22compare%22%2C%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22op%22%3A%22gt%22%2C%22value%22%3A%22notes%2F0%22%7D%5D%2C%22sort%22%3A%5B%7B%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22direction%22%3A%22asc%22%7D%5D%2C%22limit%22%3A2%7D&bdp-format=json HTTP/1.1
Host: example.org
```

With visible IDs `notes/0` through `notes/4`, the first window returns
`notes/1` and `notes/2`. Save the last returned local string per scope.
Even if `notes/2` is now deleted, resume strictly above that value:

```json
{"where":[{"kind":"compare","field":["id","id"],"op":"gt","value":"notes/2"}],"sort":[{"field":["id","id"],"direction":"asc"}],"limit":2}
```

```http
GET /actions/42/-/call?bdp-args=%7B%22where%22%3A%5B%7B%22kind%22%3A%22compare%22%2C%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22op%22%3A%22gt%22%2C%22value%22%3A%22notes%2F2%22%7D%5D%2C%22sort%22%3A%5B%7B%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22direction%22%3A%22asc%22%7D%5D%2C%22limit%22%3A2%7D&bdp-format=json HTTP/1.1
Host: example.org

GET /blog/actions/42/-/call?bdp-args=%7B%22where%22%3A%5B%7B%22kind%22%3A%22compare%22%2C%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22op%22%3A%22gt%22%2C%22value%22%3A%22notes%2F2%22%7D%5D%2C%22sort%22%3A%5B%7B%22field%22%3A%5B%22id%22%2C%22id%22%5D%2C%22direction%22%3A%22asc%22%7D%5D%2C%22limit%22%3A2%7D&bdp-format=json HTTP/1.1
Host: example.org
```

The second window returns `notes/3` and `notes/4` if nothing else
changes. These are independent authorized evaluations. Inserts behind
the boundary can be missed and later membership can change. There is
no snapshot or completeness guarantee across windows. Where supported,
save a [Changes](../../protocol.lumen.md#s4-5) checkpoint (epoch and
ordinal) for the same scope and authorized view before scanning.
Reconcile subsequent changes including deletions. Establish a new
baseline if continuity is lost.

Apply [ordinary GET reuse rules](../../protocol.lumen.md#s3-7) subject
to policy. Shared caching is optional. For protected reads the service
can send `Cache-Control: private, no-store`. In contrast, every
[Page](../../protocol.lumen.md#pages) is `no-store`. Follow its supplied
`next` unchanged within the same result. Reauthorize each read, respect
the advertised minimum lifetime and retry the same URL without advancing.

#### [core-dynamic-filter] Check the whole predicate before matching rows

A resource `FieldPath` MUST have at least one segment. The first MUST
name a declared field of the [Resource envelope](wire.lumen.md#resource).
Validate every such path before scanning, sorting, grouping or evaluating
a guard. Check unused predicate branches, nested negations and secondary
sort keys even on an empty collection. Reject an empty path or unknown
root with `invalid-parameter` before dispatch. A malformed guard never
authorizes a write. This rule applies to resource paths reused by other
packages, including grouping keys. It does not change JSON Pointers or
relative traversal paths.

For example, `["title"]` is invalid. The path `["body","title"]` is
valid even if a particular body has no title. A declared optional
envelope field can also be absent. Apply the operation's rules for
absence and null only after validating the path.

Use Model [TypeTest](../model/model.lumen.md#typetest) for `is-type` and
[dynamic field tests](../model/expressions.lumen.md#evaluation) for
schema-free values. A present null satisfies `has`. A missing field fails
even `ne` and `excludes`. A present value of the wrong kind for a pattern
or collection test fails that test, including `excludes`. Never stringify
an object to search it. Reject unsupported tests before matching any rows.

#### [core-patterns] Match text consistently

Apply these rules to `matches` in List and in Update and Delete guards.
Packages reusing the condition use the same semantics within their
advertised limits. Match the decoded strings case-sensitively, by
Unicode scalar value, without normalization. A missing or non-string
field fails the condition even for an empty pattern.

- `substring` searches for a literal contiguous sequence. The empty
  pattern occurs in every string. There are no metacharacters.
- `glob` matches the entire string. `?` consumes one scalar and `*`
  consumes zero or more, including slashes and line breaks. A backslash
  quotes the next scalar. A trailing unpaired backslash is invalid.
  All remaining characters, including brackets, are literal.
- `regex` matches the entire string as an [I-Regexp](https://www.rfc-editor.org/rfc/rfc9485.html)
  using the matching rule of [RFC 9535 §2.4.6](https://www.rfc-editor.org/rfc/rfc9535.html#section-2.4.6)
  for valid inputs. In particular, `^` and `$` outside character classes
  are literals. Do not accept engine extensions.

For example, `cat` as a substring matches `catalog`. As a regex it
matches only `cat`. The glob `a/*` matches `a/b/c`, and the JSON
pattern string `"a/\\*"` matches only the three characters `a/*`.

Validate every pattern before dispatch, including inside `not`, even
if there are no candidates or an earlier condition would fail.
Reject invalid syntax with a bare 400 `invalid-parameter` Problem
before scanning or evaluating guards. Never treat malformed input as
a failed match that negation could turn into permission to write.

#### [core-list-field-cost] Advertise cheap fields per operation

On the installed operation, `filterFields` lists cheap predicate paths and
`sortFields` lists cheap explicit sort paths. Compare whole segment arrays
exactly, without prefix matching. Check every field condition, including
under `not`, and every explicit sort key. A fieldless test such as `isType`
needs no entry. These sets do not restrict projection or write guards.

For each use independently, omission promises support without a field
cost restriction. An empty set promises no cheap paths. Only when a
requested path falls outside a present set MAY the service refuse an
otherwise supported read on field cost grounds with `limit-exceeded`.
It MAY instead execute the full request. Never refuse an in-set path on
cost grounds. Apply argument and capability checks first. Listing a field
neither enables a disabled feature nor grants access.

#### [core-list-computed-order] Use the point-read view

Computed fields participate in filtering and ordering like stored fields,
subject to the same installed limits. Use the caller's visible point-read
values before projection and limiting, even for keys absent from the result.

Compare strings, including timestamps, in Unicode code point order
in filters and sort keys. Do not implicitly parse dates, convert offsets or pad
fractional seconds. Equal instants with distinct string spellings still
compare unequal.

For example, a provider can preserve the written offset in `published`
and expose a computed `publishedUtc` for chronological comparisons.
Use `["body","publishedUtc"]` to address the key. Choose
fixed-width UTC strings with the same precision for the key and the
comparison operand. These example values have millisecond precision.

| Post | published | publishedUtc |
| --- | --- | --- |
| A | 2026-12-21T08:30:00.000-08:00 | 2026-12-21T16:30:00.000Z |
| B | 2026-12-21T10:00:00.000+01:00 | 2026-12-21T09:00:00.000Z |

With a cutoff of `2026-12-21T09:30:00.000Z`, `le` on `published`
selects A and ascending sort puts A first. Both results are wrong for
a publication schedule. On `publishedUtc`, the same filter selects B
and ascending sort puts B first.

#### [core-list-limits] Enforce the installed restrictions

Use the installed operation’s `ListLimits` under the Package rules.
The limits on Protocol List do not apply. When present, `conditions`
lists the allowed wire kinds, including those nested under `not`.
An empty array allows no conditions. False `sort` or `selector`
disables the corresponding argument. Reject unsupported arguments,
negative limits and positive requests above the optional positive
`maxResultSize` with 400 `invalid-parameter`, even on an empty collection.

When zero or omission requests all matches and their count exceeds
`maxResultSize`, return 422 `limit-exceeded` before delivering any item
or Page. Use `bdp-page-size` for bounded delivery of the same stable result.
Follow only Page `next` links. Refuse `after` as an unknown argument.
Never silently drop a condition, change the requested order or truncate
a successful result to a service ceiling.

## types

Read visible installed graph type descriptions.

```lumen!
---: List the bead and relationship types you can see.
---extern.cli.longHelp: Use bdp types to find a type before creating a bead.
---bdp.path: core/types
readonly operation types() -> seq<rep<GraphType>>
```

Use [GET /-/types](../../protocol.lumen.md#s4-6). Include each visible
installed BeadType and RelationshipType once, including abstract types.

## operations

Read visible installed operation descriptions.

```lumen!
---: List the actions you can discover.
---extern.cli.longHelp: Use bdp operations to find an action and inspect its inputs before calling it.
---bdp.path: core/operations
readonly operation operations() -> seq<rep<Operation>>
```

Use [GET /-/operations](../../protocol.lumen.md#s4-7). Include specialized
members even when their Call suffix admits no methods. Exclude transient
operations. Both indexes use whole representations for machine data,
linked summaries for Markdown and the supplied next URL for paging.
Keep page size and format in delivery controls.

## revisions

Read retained states of one local resource, including tombstones.

```lumen!
---: Show the saved history of a bead, including when it was deleted.
---extern.cli.longHelp: For example, bdp revisions --target notes/42 lists retained versions in commit order.
---bdp.path: core/revisions
readonly operation revisions(
    ---: Give the bead ID without a revision to see its history.
    target: unpinned<any>,
    ---: Continue after the position returned by an earlier read.
    after?: Cursor,
    ---: Limit how many results to return.
    limit?: integer) -> seq<Resource>
```

Use [GET /{id}/-/revisions](../../protocol.lumen.md#s4-4). Encode the
unpinned local ID by segment. Pass the opaque cursor and positive window
limit in the query when supplied. Follow the next Link for the opening
snapshot. Preserve commit order and tombstones even for a deleted ID.

## changes

Catch up with the scope log or follow it.

```lumen!
---: List recent changes to beads or watch for new ones.
---extern.cli.longHelp: By default read through the captured head. Try bdp changes --limit 10 to bound the result.
---bdp.path: core/changes
readonly operation changes(
    ---: Identify the change log that supplied the position.
    epoch?: Epoch,
    ---: Continue after the position returned by an earlier read.
    after?: Ordinal,
    ---: Limit how many results to return.
    limit?: integer) -> stream<ChangeEvent>
```

Use [GET /-/changes](../../protocol.lumen.md#s4-5). Preserve omission of
`after` separately from zero. Require the epoch for a positive position.
Deliver finite JSONL through the captured head or follow by SSE only
when advertised. Honor the limit, epoch header, Last-Event-ID precedence
and transaction boundaries in either applicable mode. Neither mode
adds a terminal Reply.

## invoke

Describe one invocation of the addressed operation.

```lumen!
---: Run an action at its installed address.
---extern.cli.longHelp: Use bdp call actions/new --arg type=Note to request a new note if that action is installed there.
---bdp.path: core/invoke
operation invoke(
    ---: Give the installed ID of the action to run.
    target: unpinned<Operation>,
    ---: Supply the arguments and controls for the addressed action.
    request: Request) -> Reply
```

### Requirements

#### [core-invoke-binding] Use the addressed operation directly

Bind `core/invoke` to [Call](../../protocol.lumen.md#s5-2). The target
identifies a local operation by its actual unpinned ID. The logical
Request and Reply describe whole JSON POST. Put the target in the URL
and send the Request itself. Never serialize a pair of `target` and
`request` around the target's arguments. For GET bind the target's own
query arguments. Retain its native streaming, Page, outcome, error and
correlation formats without wrapping them in a Reply.

Use exactly the target's authorization and execution contract. Add no
second invocation, cause, trace, retry, receipt or transaction. Neither
a specialized member nor Invoke itself can be a Call target. Apply the
[disclosure order](../../protocol.lumen.md#call-target-only) before
reporting refusal. An operation outside Core named `invoke` does not
acquire this binding.

## export

Read a whole-scope backup or partial current data transfer as one finite sequence of [ExportRecord](wire.lumen.md#exportrecord) values.

```lumen!
---: Save a backup of the current state of the store.
---extern.cli.longHelp: Use bdp export --history=true > backup.jsonl to include saved versions and deletions on a supporting service. Use bdp export --data-only > data.jsonl for current data without packages. This partial file requires matching installations for declared types. Do not combine with history.
---bdp.path: core/export
readonly operation export(
    ---: Include retained versions and deletions in the backup.
    history?: bool,
    ---: Transfer current data without package definitions, installations or derived bindings and descriptors.
    ---extern.cli.flag: data-only
    dataOnly?: bool) -> seq<ExportRecord>
```

### Requirements

#### [core-export-binding] Preserve the backup file

Bind the installed Core member to [GET /-/export](../../protocol.lumen.md#s6-2).
Pass explicit `history` and `dataOnly` choices as same-named query
parameters. Reject two true values. Require the selected offer and
verify the opening kind against the request. Use
JSONL for file transfer or [pages](../../protocol.lumen.md#pages) for bounded delivery. If using continuation, keep the same snapshot and present
one logical file. Verify its closing record and clean end before reporting
success. Do not add a Call opening or terminal Reply.

## import

Apply a [backup](../../protocol.lumen.md#s6-1) to this scope and return an
[ImportReport](wire.lumen.md#importreport).

```lumen!
---: Restore beads from a backup.
---extern.cli.longHelp: By default import applies changes. Review the import report. Try bdp import --dry-run=true < backup.jsonl to check for conflicts without making changes. A data-only file selects its own mode. Check package requirements and ad hoc admission before restoring.
---bdp.path: core/import
operation import(
    ---: Supply the backup records in their original order.
    records: seq<ExportRecord>,
    ---: Set true to check the backup without applying it.
    dryRun?: bool,
    ---: Choose how to handle different values already in the store.
    conflict?: ImportPolicy) -> ImportReport
```

### Requirements

#### [core-import-binding] Preserve import controls

Bind the installed Core member to [POST /-/import](../../protocol.lumen.md#s6-3).
Recognize [DataExportBegin](wire.lumen.md#dataexportbegin) from the file.
Require data-only import support. Apply [Protocol §6.3](../../protocol.lumen.md#s6-3)
whole-file preflight before any writes, then ordinary import atomicity.
Send the original JSONL backup with supplied `dryRun` and `conflict`
as query parameters on the initial request. For an advertised
[segmented import](../../protocol.lumen.md#segmented-import), follow
the returned upload URLs. On interrupted receipt retry the complete
segment at its original position. Preserve earlier committed work.
Treat each ImportProgress as transfer state. Only the final ImportReport
is the operation result. Never retry an interrupted upload as a new
import without reconciling accepted records. Both backup bindings
follow Protocol availability and refusal rules. Neither uses Call framing
or changes the binding of a same-named operation from another package.

For a current-state backup follow the [restore rules](../../protocol.lumen.md#s6-3)
on the effective schema. Apply `conflict` to a different live value or a
retired ID. Only `replace` requests an update or revival, subject to
destination rules. Identical stored state is unchanged under every
policy. For example, a supplied inverse declared as
computed on a supertype is ignored and computed again. A stored property
of the same name on an unrelated type still participates in validation
and comparison. Import permission does not relax the restrictions on
setting computed or read-only fields through ordinary Core writes.

Keep an existing ad hoc identity ad hoc on backup restore. Never run
authoring shorthand lookup to adopt a namesake installed at the
destination. If the destination cannot preserve that identity, refuse
the restore of that record.

For current-state assignments with an explicit ordinary reference
constraint, [check membership](../model/model.lumen.md#relationship-occurrence-traverse-stored-references-once)
after conflict handling against the prospective destination, including
retained records and forward references. Stage records together when
necessary. Faithful history restore preserves the original references
under the [Protocol restore rules](../../protocol.lumen.md#s6-3).

## Writes

The following rules apply to [create](#create), [update](#update) and [delete](#delete).

### Requirements

#### [write-scope] Address one resource in the local scope

Each Core write addresses one resource through [Call](../../protocol.lumen.md#s5-2).
Create allocates in the addressed scope. Show, update and delete operate
only on targets in that scope. For example, an update can store a foreign
reference in `body` but cannot use it as `target`.

#### [write-atomic] Commit the complete operation together

The service MUST authorize the operation, check the current state and guards,
resolve the implementation and validate its effects in one atomic transaction.
Reflect these writes as atomic. A refusal leaves no partial effects.
A successful create or update returns
the resulting representation, including service-managed fields. Apply the
[revision rules](../../protocol.lumen.md#s2-1) to each affected resource.

Update and delete take an [unpinned target](wire.lumen.md#unpinned).
If `target.rev` is present, even when null, reject the arguments before
dispatch with a bare 400 `invalid-parameter` Problem. A separate
`ifRevision` guards the write without selecting a target revision.
After validation and authorization, compare guards atomically with the
write. Reject unsupported guards under [write guard limits](#write-guard-limits-advertise-each-guard-independently).
On a live target compare `ifRevision` by equality first, then require
every `precondition` clause to match. Mismatches give `revision-mismatch`
and `precondition-failed` respectively.

When either guard is supplied, return `resource-not-found` for a missing
ID and `resource-retired` for a retired ID before comparison, with one
exception. A versioned upsert with only a revision guard can compare the
current tombstone revision. A predicate always requires a live target.
The guards apply only to the requested target.

For an authorized, otherwise valid, unguarded write, use the following
result at the atomic decision point. The table assumes permanent IDs,
permitted revival and a committed delete. An ID released for reuse is
available. Never use these distinctions to reveal a concealed resource.

| Operation | Available ID | Live ID | Retired permanent ID |
|---|---|---|---|
| Create with exact ID | Create | 409 `identity-taken` | 409 `identity-taken` |
| Update without upsert | 404 `resource-not-found` | Edit | 410 `resource-retired` |
| Update with upsert | Create | Edit | Revive |
| Delete | 404 `resource-not-found` | Retire | 410 `resource-retired` |

A namespace MAY prohibit caller-selected IDs independently of occupancy.
Check this permission before disclosing availability. For an otherwise
valid authorized exact-ID Create, return the same neutral 409
`identity-taken` for visible, concealed and permanently retired occupants.
Reveal no occupant facts, including its type, revision or retirement.
This limited disclosure under [§3.8](../../protocol.lumen.md#s3-8)
does not authorize reading the occupant.

Follow [Call framing](../../protocol.lumen.md#s5-2). A refusal before
dispatch is a bare Problem. When the executing operation discovers one
of these conflicts, return a Reply with a fault carrying that Problem.
In particular, `identity-taken` is a protocol fault even though a
declared failure also uses HTTP 409.

#### [write-guard-limits] Advertise each guard independently

Update and delete each declare their own [operation limits](../model/model.lumen.md#operation-limits).
In a verified limits contract, false disables the corresponding guard.
An omitted restriction permits it. For the membership guard, also apply
the [explicit advertisement rule](#write-preview-separate-inspection-from-consent).
An unversioned installation MUST
publish `ifRevision: false`. A service unable to check a condition at
commit MUST disable that guard for the entire installed operation,
including every type-specific handler. Other guards remain independent.

Refuse a well-formed unsupported guard before dispatch with a bare 501
`capability-not-supported` Problem under the [Protocol guard rule](../../protocol.lumen.md#s5-2).
A supported guard that fails during execution returns a 412 Reply fault.
Never retry without the guard.

## Type resolution and dispatch

A type name can be convenient locally while its definition has an identity
that survives installation elsewhere. See the [ad hoc bead examples](../../../guidance/ad-hoc-beads.md). For example, a client can submit
`issue/bug` without looking up the defining authority.

### Requirements

#### [write-type-resolution] Resolve names when writing

| Input | Effect |
|---|---|
| Create, including creation or revival by upsert | Require a type name. Resolve an omitted authority. |
| Live update with type omitted or unchanged | Retain the current authority unless explicitly supplied. |
| Live update with a different name | Resolve an omitted authority against the new name. |
| Explicit authority | Use that authority with the supplied or retained name. |
| Explicit null authority | Clear qualification. The resulting type is ad hoc. |
| Explicit null type | Clear the name. Validation fails because a live representation requires a name. |

Each scope binds a root prefix to at most one installed Package at a time.
Use the [Model lookup order](../model/model.lumen.md#type-lookup-resolve-shorthand-once)
on a single snapshot of all installed declarations. An exact installed
type address precedes automatic prefix lookup. Under a bound prefix use
the entire remaining path as the exact member key. Reject a missing
member or a member other than a BeadType. Read the descriptor at its
mapped local ID. Outside reserved namespaces preserve registry types
such as IANA `image/png`.

For shorthand, retain an unbound name as ad hoc only when no installed
candidate exists and ad hoc creation is allowed. Count distinct authority
and member pairs before authorization. A hidden candidate still counts.
Reject ambiguity without disclosing alternatives. Authorize the selected
identity before use and store the descriptor's `memberName` and
`packageAuthority`. Never replace a denied or explicitly qualified type
with a namesake or silently admit it as ad hoc.

When importing a new bead from Markdown, preserve the distinction between
an omitted authority and explicit null. A bound prefix wins over an
ad hoc interpretation when authority is absent. Never reinterpret a
failed declared write as an ad hoc one.

Compare an update name literally with the stored `type` before lookup.
If `issue/bug` resolved to member `bug` under authority A, resubmitting
`bug` preserves A. Resubmitting `issue/bug` requests resolution again.
If the prefix now binds B, authorize the transition to B before dispatch.
To keep A across binding changes, omit the name or use the stored pair.

Store the resolved pair with the revision. Reads MUST preserve it even if a
binding changes. Installing a package over ad hoc resources leaves them
ad hoc. Adoption requires an explicit mutation. A resource whose defining
package is removed remains readable and deletable through generic Core.
Never substitute a same-named type for a missing definition.
Refuse ordinary edits under a missing definition. An inactive binding
can still have a retained definition. To retype a declared resource,
generic Core MUST have its original effective schema, including inherited
access restrictions, and MUST refuse the change without effects if that
schema is unavailable. When retained, use it to check the source even
if the binding is inactive. A known external registry and an ad hoc
type do not require installed package code.

#### [ad-hoc-write] Preserve ad hoc identity across edits

A scope MAY admit ad hoc beads. Only [`scope.adHoc`](../../protocol.lumen.md#s7-2)
set to true advertises support. Use the same installed-first resolution
and admission check for Markdown authoring and direct create. Explicit
null authority requests ad hoc admission. It never bypasses reserved
namespaces or authorization. When disabled, refuse new ad hoc creation,
revival or conversion with 501 `capability-not-supported` before effects.
Disabling admission alone does not prevent reading, editing or deleting
an existing ad hoc bead. Never manufacture a declaration. Omit `authority` from the ad hoc representation.
Validate each top-level property name in the resulting ad hoc bead body
against [NameSegment](../model/model.lumen.md#namesegment) before committing
a write. Reject invalid keys atomically. Never split, URL-decode or rename
them. Nested dictionaries and opaque JSON retain arbitrary keys. This rule
does not validate an ad hoc type name as a single segment.

Store the JSON body under the ordinary Core rules. Generic authorization,
write guards and revision checks still apply. An edit that retains the
name and omits authority preserves ad hoc identity. To adopt an installed
definition, explicitly request the resolved pair and validate the entire
resulting body. Failure leaves the old revision intact.

A live bead body MUST be a JSON object, including for an ad hoc
bead. Reject an explicit null, scalar or array. The shared `body?: any`
argument also serves non-bead resources whose type permits other JSON
values. The tombstone representation is unchanged.

#### [write-dispatch] Choose behavior without changing the signature

A type can register `bdp.create`, `bdp.update` and `bdp.delete` independently.
Resolve each registration through package bindings. Reflect each effective
registration as an unpinned local Operation reference in the corresponding
`bdp.create`, `bdp.update` or `bdp.delete` metadata entry on the installed
type descriptor. At installation and on replacement apply
[Model's effective signature comparison](../model/model.lumen.md#package-write-registration-resolve-effective-registrations)
to every dependent registration. Compare default presence and value,
including false. A delete implementation that changes only the default
for `cascade` to true is incompatible. CLI defaults do not change the
Call signature. Reject incompatible registrations and never dispatch to
an incompatible current signature. Use the nearest registration in
the type's declared ancestry, falling back to generic Core when no
registration applies. The orphan deletion rule above takes
precedence over lookup. If the definition is present but its registered
operation is unavailable, fail closed. A registered operation MUST accept the
Core signature and return its result type. It implements the write and
its side effects. A refusal is final. Never retry through generic Core.
A direct call to a registered implementation must enforce the same selection
and guards. Reject a direct call to the wrong implementation. For direct
upsert without a live target, first require the named update implementation
to match the proposed type's update registration, then use the same
internal create path as Core. Internal dispatch requires no extra request.

| Action | Implementation selected by the service |
|---|---|
| Creation or revival | Resulting type's create |
| Live update, including retyping | Resulting type's update |
| Deletion, including a dependent | Current stored type's delete |

## create

Create a resource with the supplied type and initial values. The service returns the resulting representation, including assigned fields. See the [shared write rules](#writes).

```lumen!
---: Create a bead with its initial values.
---extern.cli.longHelp: For example, bdp create --type Note creates a note if that type permits an empty body. Read the assigned ID from the returned bead.
---bdp.path: core/create
operation create(
    ---: Name the type of bead to create.
    type: PathString,
    ---: Identify the package that defines the type.
    authority?: Authority | null,
    ---: Supply the initial content of the bead.
    body?: any,
    ---: Supply additional information to store with the bead.
    metadata?: Metadata,
    ---: Supply an exact ID or a literal prefix for an assigned ID.
    requestedId?: RequestedId)
  -> rep<any>
```

### RequestedId

Ask the service for an exact ID or an ID with a particular prefix.

```lumen!
type RequestedId {
  kind: "exact" | "prefix",
  value: string
}
```

### Requirements

#### [write-create] Allocate the ID and validate the initial state

Omit `requestedId` to delegate allocation. An exact request requires
that ID without fallback. For a prefix request, append a nonempty suffix
to the literal nonempty decoded value to form a valid available ID.
Never insert, trim or normalize a separator. For example, `xy_`,
`parentid.`, `notes/` and `notes` can yield `xy_42`, `parentid.42`,
`notes/42` and `notes42` respectively. Create MUST fail on an occupied or retired
permanent ID. Use upsert for revival. After resolving the type, apply
its effective [stored property defaults](../model/model.lumen.md#schema-values-check-the-declared-value)
to absent properties before checking requiredness. For a record body
omitted on create, start with an empty record. Preserve every supplied
value, including null. Reject invalid supplied values. Validate and
persist the resulting state. Protected replay uses the original result
without evaluating defaults again.

## update

Update one live resource or request an upsert. The editable values are the type reference, body and metadata. See the [shared write rules](#writes) for revision and [filter](#filter) guards. Assign
the name and authority independently as described in [type resolution](#type-resolution-and-dispatch). Each supplied edit selects
one transformation of its own value. Omitted edits preserve existing values.

```lumen!
---extern.bdp.limits: UpdateLimits
---: Change a bead while keeping fields you leave alone.
---extern.cli.longHelp: Use bdp update notes/42 --if-revision r1 --set-property title=Draft to guard against intervening edits. On success inspect the updated bead.
---bdp.path: core/update
operation update(
    ---: Give the ID of the bead to change.
    ---extern.cli.positional: 0
    ---extern.cli.flag: target
    target: unpinned<any>,
    ---: Choose a new type for the bead.
    type?: PathString | null,
    ---: Identify the package defining the replacement type.
    authority?: Authority | null,
    ---: Describe the changes to the bead content.
    body?: Edit<any>,
    ---: Describe changes to the information stored with the bead.
    metadata?: Edit<Metadata>,
    ---: Proceed only if the bead still has this revision.
    ---extern.cli.flag: if-revision
    ifRevision?: Rev,
    ---: Proceed only if the bead matches every condition.
    precondition?: Filter,
    ---: Allow creation or revival if the bead is missing or deleted.
    upsert?: bool,
    ---: Proceed only if there is no live bead at this ID.
    ifAbsent?: bool)
  -> rep<any>
```

### Edit

Choose one transformation for a body or metadata value. Each edit applies to its own input.

```lumen!
---jsonschema: { open: true }
type Edit<T> is union {
  replace   { value: T }
  merge     { value: { ...: any } }
  jsonpatch { operations: JsonPatch }
}
```

### UpdateLimits

The installation describes support for revision and predicate guards independently.

```lumen!
type UpdateLimits {
  ifAbsent?: bool,
  ifRevision?: bool,
  precondition?: bool
}
```

### Requirements

#### [write-type-change] Validate the resulting state

Compute the proposed state once. A change from task to bug preserves
unmodified properties and metadata. Validate the entire result against
the destination definition. Authorize the transition from the old state
as well as the resulting state. Local policy can restrict transitions.
A type change produces one successor revision on a versioned store.

Check effective access on both sides of the transition, including
properties the caller leaves untouched. Generic Core MUST NOT promote
caller-writable data to a read-only assertion, expose a stored protected
value as writable, or discard a stored protected value that has no
destination property. Preserve compatible stored read-only values.
Recompute computed properties from authorized state. An ordinary
writable property excluded by a closed destination can be removed by
an explicit edit. Never silently prune it to make validation succeed.

A registered update implementation for the destination MAY explicitly
manage a protected transition when separately authorized to do so.
For example, when a draft's writable `approved` becomes read-only,
the implementation can initialize it from a trusted approval record.
It MUST NOT treat the draft's value as proof. Registration alone grants
no authority. Reject caller writes to protected properties even on this
path. Failure rolls back the entire transition and its side effects.

Outside [relationship endpoints](../model/model.lumen.md#relationship), the type parameter of `ref<T>` expresses intent. It creates no automatic
constraint on the referent. Do not infer an enforced schema constraint
(`Ref.to`) from that notation alone. Apply the Model
[assignment check](../model/model.lumen.md#relationship-occurrence-traverse-stored-references-once)
for an explicit target. Revalidate surviving managed links against
the resulting graph, including incoming links to a retyped target.

#### [write-edit] Apply independent edits

Apply edits to writable state. A live edit, including replacement,
retyping or upsert of a live target, never applies creation defaults.
Validate the actual result against the effective type. An omitted
required property on replacement cannot be repaired by a default.
Reject caller assignments to managed fields
on create and revival too. Replacement omits the prior writable values.
Preserve stored read-only values on a live edit except for an explicitly
managed [type change](#write-type-change-validate-the-resulting-state).
Recompute derived values separately. Replacing a containing object must
not remove a protected member. Reject direct removal or overwrite of
protected members.

- **Replace** supplies the entire value.
- **Merge** requires records. Replace each supplied top-level property
  wholesale, including arrays and nested objects. Preserve omitted
  properties. A null property stores null. An absent metadata record
  starts empty.
- **JSON Patch** applies the ordered [RFC 6902](https://www.rfc-editor.org/rfc/rfc6902)
  operations to an existing JSON value. Both `path` and `from` are relative
  to that value. Use remove to delete a property.

Reject an unsupported arm, an inapplicable edit or a write to a read-only
or computed property. Any failure MUST reject the entire update. Neither
edit can address the resource envelope. Validate the final metadata as a record.

For example, these arguments keep unrelated body properties, replace
the whole settings object and remove a metadata entry.

```json
{
  "target": {"id":"work/42"},
  "body": {"kind":"merge","value":{"settings":{"theme":"dark"}}},
  "metadata": {"kind":"jsonpatch","operations":[{"op":"remove","path":"/draft"}]}
}
```

#### [write-upsert] Distinguish a new state from a restored state

`ifAbsent` defaults to false. True requires `upsert: true` and excludes
`ifRevision` and `precondition`. Reject incompatible arguments before
dispatch with 400 `invalid-parameter`. When supported, check for a live
target after authorization in the same transaction as allocation or
revival. A live target fails with 412 `precondition-failed` before any
type-specific write. A missing ID or tombstone satisfies the guard.
Two concurrent attempts cannot both succeed without an intervening
retirement. Explicit false imposes no guard.

For guarded revival with `upsert: true`, compare `ifRevision` with the
current tombstone revision in the revival transaction. A stale value
fails with 412 `revision-mismatch` without effects, including after
another revival or retirement. Never retry without the guard. The
tombstone supplies neither a predicate input nor the new body.

`upsert` defaults to false. Choose the branch atomically with the
write. A live target always follows normal update semantics. Omitting
`type` retains the stored name under the ordinary
[authority rules](#type-resolution-and-dispatch). Never reject an upsert for an
omitted type before determining that the write needs a new live state.

Without upsert, fail on a missing or retired target. With upsert, these
two branches require an explicit type and apply creation semantics at
the requested identity. Core checks the guards, reserves the exact ID
and supplies the resolved type, authority, fresh body, metadata and
exact ID to the selected create implementation in the same scope and
transaction. Among ordinary Core writes, only this internal revival may
reuse a retired permanent ID. For revival, Core
authorizes reuse of the tombstone in an internal context confined to
that transaction. Core retains responsibility for identity, history and
revival provenance. A direct create, including a direct Call to the same
registered create implementation, has no such authorization. No public
argument enables revival.

For either fresh branch, replace supplies a value and merge starts from an
empty record. Reject JSON Patch without a live target. After these
fresh edits, apply [creation defaults](#write-create-allocate-the-id-and-validate-the-initial-state)
once for missing properties, then require a complete valid result. Revival MUST
continue the same permanent identity and history with fresh editable
state. Preserve the original `createdAt` when recorded. The new revision
has its own commit time and `inception: "revive"`. No prior properties,
metadata or type are implicitly restored.

## delete

Retire one target and handle declared dependents. Use a dry run to inspect the affected resources before deciding whether to proceed. The [shared write rules](#writes) define revision and [filter](#filter) guards.

```lumen!
---extern.bdp.limits: DeleteLimits
---: Preview which beads would be deleted.
---extern.cli.longHelp: Review bdp delete notes/42 --output-format json first. Nothing changes by default. Check affected beads and cascade requirements. On supporting services copy outcome.value.affectedToken unchanged into token and run bdp delete notes/42 --dry-run=false --if-affected "$token" on the same scope and target. This guards membership only. Preserve --if-revision separately and add --cascade only to consent to required deletions. If membership changes stop and preview again. Without protection no token is issued and membership can change. Only --dry-run=false requests deletion here. Direct Call without dryRun requests deletion.
---bdp.path: core/delete
operation delete(
    ---: Give the ID of the bead to delete.
    ---extern.cli.positional: 0
    ---extern.cli.flag: target
    target: unpinned<any>,
    ---: Proceed only if the bead still has this revision.
    ---extern.cli.flag: if-revision
    ifRevision?: Rev,
    ---: Proceed only if the bead matches every condition.
    precondition?: Filter,
    ---: Allow deletion of dependents covered by the cascade policy.
    cascade?: bool,
    ---: Require the same set of beads as the preview. Copy its affectedToken unchanged.
    ifAffected?: string,
    ---: Set false to commit a projected preview. Direct Call defaults to execution.
    ---extern.cli.default: true
    dryRun?: bool)
  -> DeleteResult
```

### DeleteLimits

The installation describes which guards can protect a deletion.

```lumen!
type DeleteLimits {
  ifAffected?: bool,
  ifRevision?: bool,
  precondition?: bool
}
```

### DeleteResult

The result lists the affected resources and records whether the request was a preview and whether a cascade requires consent.

```lumen!
type DeleteResult {
  affectedToken?: string,
  affected: [ref<any>]
  cascadeRequired: bool
  dryRun: bool
}
```

### Requirements

#### [write-delete] Apply graph policy once per resource

In a Call, omitted `cascade` and `dryRun` each default to false. The
[CLI projection](../../bdp-cli.lumen.md) supplies its own explicit preview
default for `dryRun`.

Start with the live target. A [registered delete implementation](#write-dispatch-choose-behavior-without-changing-the-signature)
may specify additional resources to retire under its package policy.
Apply the same authorization, consent and graph checks to the entire
operation. Without such a policy the target alone is affected.
Repeat until no new dependent remains, deduplicating by scope and ID.
Neither ID prefixes nor ordinary references imply dependency.
Check [managed links](../model/model.lumen.md#relationship) against
the final affected set for both preview and commit. Managed links
support only restriction. They never add dependents by themselves.
A surviving restricted link blocks the entire operation even with
cascade consent.

For an authorized target, a surviving restriction gives the same neutral
409 `referential-integrity` for visible, concealed or mixed restricting
links. Do not identify blockers or imply that any are hidden. This holds
even with consent. For a cascade, if any member cannot be disclosed or
deleted, return a generic access refusal before revealing the affected
set, its size, a consent hint or a token. Repeat both permission checks
at commit, even after a successful preview with a matching token.
Apply [§3.8](../../protocol.lumen.md#s3-8) to headers and replay as well.

For both preview and commit, `affected` MUST start with the requested
target, followed by each dependent exactly once in unspecified order.
Preview references are unpinned. For committed deletes return tombstone pins on versioned
stores and unpinned references otherwise. Set `cascadeRequired` exactly
when the set contains a resource besides the root.
A cycle or shared dependent MUST NOT run a registered delete twice.
Any refusal aborts the entire operation. Before revealing a consent
requirement or committing, check permission to disclose every result
and to perform every deletion. Refuse without disclosing hidden IDs.
If traversal or the complete result exceeds service limits, fail with
`limit-exceeded` before commit.

#### [write-preview] Separate inspection from consent

| dryRun | cascade | When dependents require consent |
|---|---|---|
| false | false | Refuse with `referential-integrity`. |
| false | true | Delete the complete authorized set atomically. |
| true | false | Report the proposed set with `cascadeRequired: true`. |
| true | true | Validate and report the proposed cascade. |

Return the effective `dryRun` value. A preview follows the same authorization,
dispatch, guards and validation as execution except for cascade consent.
It MUST NOT commit effects or allocate revisions. Refuse a preview that
would disclose an unauthorized dependency. Execution recomputes the set
and rechecks all conditions. A preview confers no rights or reservation.

An installation supporting membership guards MUST advertise
`ifAffected: true` in DeleteLimits and include an opaque `affectedToken`
in a successful preview. If unsupported, advertise `ifAffected: false`,
omit the token and refuse a supplied guard before dispatch following
[write guard limits](#write-guard-limits-advertise-each-guard-independently). Never silently drop the guard.

The token binds the scope, target and unordered set of affected resource
incarnations, including the target. Ignore changes to dry-run and consent
flags between preview and commit. An ordinary content edit leaves membership
unchanged. Each period of existence is a distinct incarnation for this
guard. Reuse or revival after retirement changes membership even when
the ID is permanent, the body is identical and the same dependents
are attached again. This does not change the resource identity or
revision history rules.
An installation that cannot detect replacement MUST decline this capability.

A caller may supply the preview token as `ifAffected` on commit. Reauthorize
and recompute membership within the commit transaction. A mismatch MUST
fail with 412 `precondition-failed` without effects. Retain the separate
consent, revision and predicate checks. Without this guard the current
authorized set governs deletion. Hold no lock or transaction across
calls and require no server-side preview session. Never automatically
retry a stale confirmation.

## Client integration notes

These examples apply to higher-level adapters that combine several single-resource writes.

- Submit one call with ordered unpinned targets. Reject pins and a shared
  `ifRevision` on multiple targets before any effects. Keep one result per
  input and preserve each successful update representation. A failed
  sibling does not undo a successful target.
- If a client combines property assignments and removals, translate both
  to one atomic edit. Reject overlapping paths. Escape JSON Pointer
  segments and handle absent removals according to the adapter contract.
- For a consented delete of [parent, child, parent] where parent cascades
  to child, simulate preview in input order across implementations. The
  later inputs are skipped for earlier cascade and earlier target,
  respectively. A blocked root claims nothing. Preserve its proposed
  affected set when consent is missing.
- The CLI sends `dryRun` explicitly, true unless the user
  supplies `--dry-run=false`. Follow the [CLI preview workflow](../../bdp-cli.lumen.md#6-typed-commands)
  before a guarded commit. Confirmation never grants cascade consent.

### CLI examples

The table illustrates lowering after parsing flags and resolving the
operation ID. Select the scope through the mounted service URL.
Omit `arguments.scope` even for the current scope. A scope inside a
declared reference retains its own meaning. Put the named inputs in
`Request.arguments`. Supply an optional
idempotency key on the Request when retry protection is needed. Preserve resource metadata inside the
arguments independently of request metadata.

| Command intent | Single-target Core arguments |
| --- | --- |
| Create a task with a title | Supply `{"type":"issue/Task","body":{"title":"Plan launch"}}` as the arguments. Use `requestedId: {kind: exact, value: ...}` for an explicit ID. |
| Keep the current type | Omit both type and authority. Repeating a local alias can resolve to a new definition after rebinding. |
| Clear qualification | Send explicit `authority: null`. A missing flag must never synthesize null. |
| Change priority and replace metadata | Send a body merge and a separate metadata replacement. Preserve false, zero and null property values. |
| Assign and remove properties together | Use one ordered JSON Patch relative to the body. Escape each pointer segment. Apply the same rule independently to metadata. |
| Guard a change | Put the literal revision token in `ifRevision`. Use `precondition` only for predicates with equivalent semantics. |
| Delete without confirmation or with explicit preview | Send `dryRun: true`. |
| Confirm a delete without cascade | Send `dryRun: false`. Omit `cascade` or send false. |

A raw patch across the envelope or an operation with product-specific
side effects may have no equivalent Core call. Reject an unsupported
translation before sending anything. Never approximate it with a sequence
of independent writes. For multiple IDs use a compatible Stdlib operation
and retain its per-input outcomes. A single Core delete returns DeleteResult,
including the affected set and whether cascade consent was required.

The following update keeps the revision token literal and changes the
two records independently. The metadata path addresses the key `a/b`.

```json
{
  "idempotencyKey": "retry-1",
  "arguments": {
    "target": {"id": "work/42"},
    "ifRevision": "007",
    "body": {"kind": "merge", "value": {"priority": 0}},
    "metadata": {"kind": "jsonpatch", "operations": [
      {"op": "remove", "path": "/a~1b"}
    ]}
  }
}
```

## Acceptance cases

1. On a versioned service with replay support, lose a create reply, edit the
   resource and retry the same keyed call. After reauthorization recover
   the original pinned result. Race two changes from one revision. Only
   one state-changing write can win.
2. Install a package over an ad hoc name. Read the old revision unchanged,
   explicitly adopt the type and verify dispatch. Remove the package.
   Retype with a retained source schema and an authorized transition.
   Without the schema refuse generic retyping and ordinary edits, then
   verify generic read and deletion.
3. Merge a nested object and patch metadata in one call. A failing patch
   leaves both unchanged. Retype with an incompatible body and verify no change.
4. Revive a tombstone by merge. Check fresh state, retained history and
   create dispatch. Match the retirement revision, then reject its reuse
   after revival and after another retirement. Reject a predicate or
   JSON Patch on a tombstone.
5. Store a reference from A to B. Preview deleting B with both cascade
   settings. Without a declared policy only B is affected.
6. Rebind a prefix from A to B. Test both name spellings above, then
   replace a registered implementation with an incompatible signature.
   Verify no write runs under the wrong authority or signature.
7. Give two scopes the same local ID. Store a reference to the second
   scope as a property in the first. Use that reference as the target
   of update and delete and require refusal, no outbound call and no
   change in either scope. Reject a top-level `scope` even when null.
