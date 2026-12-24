---
distribution: BDP
status: draft
implementation: partial
package: model
version: 0.2.3
files:
  - values.lumen.md
  - expressions.lumen.md
  - distribution.lumen.md
---

# Model

[Shared values](values.lumen.md) · [Expressions](expressions.lumen.md) · [Distribution](distribution.lumen.md)

Model defines beads, types, operation signatures and installed packages. It includes
shared values and expression trees in the root namespace. A published
package can be read without a Lumen implementation. Start with the
[distribution example](distribution.lumen.md) to see what a publisher sends.

The declaration of a type, operation or installed member can be read
without the application data operations.

A type describes a resource body. An operation describes an invocation.
The types and operations indexes return whole BeadType and Operation
representations in JSON and JSONL. Their [Markdown indexes](../../protocol.lumen.md#s4-6)
link to individual installed members.

## Identity

Names are resolved relative to the installed authority.

### LocalName

A single name segment matching `^[A-Za-z][A-Za-z0-9_-]*$`.

```lumen!
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

### TypeRef

A type path resolved relative to its defining authority.

```lumen!
type TypeRef {
  authority?: Authority
  type:       PathString
}
```

### TypeTest

The operand of a type predicate. Only the test admits an explicit null
authority. Keep schema references such as `refines`, `Ref.to` and
`Link.relationship` on TypeRef.

```lumen!
type TypeTest {
  authority?: Authority | null
  type:       PathString
}
```

### Markdown

A string containing Markdown prose.

```lumen!
type Markdown is string
```

### Requirements

#### [type-identity] Use the authority and path together

Identify a declared type by its exact authority URI and package-relative
member path. Compare both strings case-sensitively without URI rewriting.
Two mounts of one definition give one type. A different URI gives a
different type even when the schemas match. Keep an ad hoc name
unqualified until explicitly adopted.

An authority MUST identify one immutable definition including its resolved
imports. Verify the closure against trusted installation inputs. Reject
conflicting definitions for one URI. Never fetch a URI merely to compare
types. A legacy ResourceRef needs an explicit mapping for its complete
identity including scope and revision. Dropping the pin is unsafe.

#### [type-lookup] Resolve shorthand once

For type arguments, take one visible installation snapshot. Resolve a
supplied authority with its exact relative name only. Resolve an installed
descriptor ID through the member map, including addresses such as
`/sys/packages/acme/review/Foo`. Never split an arbitrary ID to infer a type.
For shorthand, match complete trailing segments of relative names, so
`Foo` matches `review/Foo` and `oo` does not. Deduplicate by resolved pair.
Require exactly one match. Fail without revealing hidden alternatives.
Persist the resolved pair. A retry of a bound request MUST retain that pair.

Compile one parent per declared type across pinned imports. Reject missing
parents, conflicting parents and cycles before activating the snapshot.
Use self plus the declared ancestor chain for every `is` test, including
filters and write guards. Never infer declared ancestry from a path prefix.

#### [ad-hoc-type-test] Bind the operand once before scanning

An ad hoc bead has a name and no defining authority. Its name consists
of nonempty slash-separated segments. It has no schema, inherited members,
computed fields or type-specific handlers. A declared open record keeps
all its declared behavior even when every property is optional.

| Test authority | Meaning |
| --- | --- |
| URI | Use the exact declared pair. Never fall back to a name. |
| null | Compare only ad hoc names, even under a bound prefix. |
| omitted | Apply Core automatic name resolution once. Only an unbound name with no candidate selects the ad hoc namespace. |

Reject ambiguous shorthand and unknown members under reserved bindings.
Registry names retain their registry semantics. Never infer an ad hoc
type from a projected or hidden authority. Evaluate against stored identity.
Admission of new ad hoc writes does not control reads.

For ad hoc names, `exact` compares all segments. `is-a` matches the same
name or a descendant at a slash boundary. Compare case-sensitively.
An ad hoc `game/character/wizard` satisfies ad hoc `game/character`
under `is-a`. Neither `game/characteristic` nor an installed type with
the same spelling matches. No prefix creates a descriptor or a reference
target declaration.

## Type descriptions

A Bead has an open record body. Its descriptor is itself a Bead. BeadType describes these records.

### Bead

The root of the bead type hierarchy.

```lumen!
type Bead {}
```

### Relationship

A Relationship is a value stored inside a bead. Like Bead, it marks a
nominal hierarchy. A relationship has no independent ID, revision or
provenance. Its owner supplies all three.

```lumen!
type Relationship {}
```

### Content

The base description for content resources.

```lumen!
type Content {}
```

### BeadType

A descriptor for a bead body, its ancestry and its presentation.

```lumen!
type BeadType is PackageMember {
  refines?:       TypeRef
  abstract?:      bool
  bodySchema:     BeadSchema
  computed supertypes: [ TypeRef ]
}
```

### BeadSchema

The recursive language of value descriptions.

```lumen!
type BeadSchema is union {
    Scalar  { of: "string" | "number" | "integer" | "bool" | "bytes",
              constraints?: { minimum?: number, maximum?: number,
                              exclusiveMinimum?: number, exclusiveMaximum?: number,
                              multipleOf?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
    Any {}
    Literal { value: any }
    Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly",
                              about?: Markdown, metadata?: Metadata } ], open: bool,
              title?: LocalName, body?: LocalName, show?: [LocalName], list?: [LocalName] }
    DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
    Union   { options: [ BeadSchema ] }
    Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
    Sequence { element: BeadSchema }
    Stream   { element: BeadSchema }
    Set     { element: BeadSchema, on?: [ LocalName ] }
    Ref     { to?: TypeRef }
    Link    { relationship: TypeRef, compact: bool }
    JsonType { jsonSchema: JsonSchemaSource, id?: string }
}
```

### JsonSchemaSource

An inline schema or a URL identifying one.

```lumen!
type JsonSchemaSource is union {
    Inline { text: string }
    Url    { url: string }
}
```

### Requirements

#### [type-ancestry] Report the declared ancestry

A service MUST resolve the parent at definition time, reject cycles and report the ancestor chain in `supertypes`. Membership follows these references, never a path-prefix test.

#### [bead-schema-wire-form] Preserve schema structure

A descriptor MUST carry the declared BeadSchema arm, including constraints, element schemas, property access and requiredness. A `Ref` without `to` requires only reference shape. Outside relationship endpoint declarations, a source `ref<T>` documents intent. Only an explicit target constraint may populate `Ref.to`. The JSON Schema projection is a separate artifact.

#### [bead-schema-native] Prefer native schema arms

Authors and generators SHOULD NOT use the `JsonType` arm unless the type
cannot be faithfully represented by the other arms of `BeadSchema`. Use
`JsonType` at the smallest boundary that needs it. Preserve constraints,
declaration order, requiredness, access and descriptions. Do not widen
an unrepresentable type to `Any`. Reflection preserves the declared arm
even when another representation would have been possible.

For example, generate this closed record for a required string title and
an optional integer priority. A client reading the reflected `bodySchema`
can discover both properties directly.

```json
{
  "kind": "record",
  "open": false,
  "properties": [
    {"name": "title", "type": {"kind": "scalar", "of": "string"}, "required": true},
    {"name": "priority", "type": {"kind": "scalar", "of": "integer"}, "required": false}
  ]
}
```

Now add an optional read-only dictionary of localized titles. Each
arbitrary key must have a string value. An open record alone cannot
enforce that constraint. Keep both earlier properties and append this
property to the same reflected record.

```json
{
  "name": "translations",
  "required": false,
  "access": "readonly",
  "about": "Localized titles.",
  "type": {
    "kind": "json-type",
    "jsonSchema": {
      "kind": "inline",
      "text": "{\"type\":\"object\",\"additionalProperties\":{\"type\":\"string\"}}"
    }
  }
}
```

#### [relationship-definition] Bind a relationship by name

A descendant of `model.Relationship` is a named value schema in
`beadSchemas`. Use ordinary single inheritance. The sentinel itself
cannot be instantiated. Resolve the `Link.relationship` TypeRef to that
schema in the installed package closure. Preserve its parent, properties
and type metadata. A BeadType uses Link at the occurrence in its body
schema, including inside a set or nested record. Reject an unresolved
family or a schema that only happens to have the same fields.

Require exactly one inherited or declared `computed source: ref<S>` and
one required stored `target: ref<T>`. These two positions explicitly
constrain membership. Lower both to Ref with a resolved `to`. Require
the enclosing bead to be an S and the live target to be a T, including
declared refinements. Reject incompatible overrides. The owner is the
outer bead even inside a collection. In this profile managed targets are
local and unpinned. Refuse unsupported endpoints without dropping any
scope or revision.

With `compact: false` store the record including its target and payload.
Never accept or store source. On reads derive it from the owning ID and
observed revision, omitting the revision in unversioned scopes. A
detached value without an owner cannot supply that computation.
With `compact: true` the stored and returned value is just the target
reference. Use `extern.bdp.relationship` on a stored reference property
to name the family for that reference or each element of a reference
set. Resolve the name like a package type. Reject a target mismatch or
a compact binding that would discard required payload. A package may
specify a fixed reconstruction for omitted payload, as Issue does for
parent. No wrapper is added to the JSON.

#### [relationship-occurrence] Traverse stored references once

Index or scan each declared stored reference at its occurrence in the
owner body. Preserve scope, ID and pin. Both ordinary and managed
references participate in outbound and inbound traversal. A computed
source or inverse adds no occurrence. For a record link count the target
once, at its actual pointer, and inspect any other declared payload
references separately. A reverse walk preserves stored orientation.
A reference-shaped literal inside arbitrary JSON contributes nothing.

An ordinary reference carries no implicit liveness, cycle or deletion
rule. It can dangle. Its target type alone never selects a relationship.
An explicit target constraint still applies. Deleting an owner removes
its outgoing occurrences. Restrict target deletion only for surviving
managed occurrences or an independent package deletion policy.

#### [relationship-policy] Validate each declaring family atomically

| Type metadata | Default | Rule when enabled |
|---|---|---|
| `extern.bdp.unique` | false | One occurrence per ordered pair |
| `extern.bdp.reflexive` | false | Permit equal endpoints |
| `extern.bdp.acyclic` | false | Forbid directed cycles, including self-links |
| `extern.bdp.onDelete` | restrict | Refuse retirement of a target with surviving incoming links |

Apply defaults at the first descendant of the sentinel. Omission below
that inherits. Require Boolean flags and only the string `restrict` for
onDelete. Reject a weakening override. For each declaring type check
the union of its own occurrences and all descendants across all fields
in the scope. Key the family by resolved authority and type name and
the ordered endpoints by local resource identity. Revisions and payload
do not distinguish pairs. Siblings share ancestor constraints. Unrelated
families do not. No endpoint degree bound follows from uniqueness.

Validate the complete final graph under the write serialization boundary,
including generic edits, type changes and concurrent writes. Fail closed
when validation is incomplete. A refusal leaves every owner unchanged.
A restricted target fails both preview and commit with
`referential-integrity`, even with cascade consent. Recheck at commit.

#### [schema-values] Check the declared value

Use an internal `kind` tag. JsonSchemaSource uses `inline` and `url`. The tags below are the wire spellings.
Schema evaluation never coerces a string to a number or inserts a missing
property. Absence belongs to a record or parameter list. Null is a value.

| Tag | Values admitted |
| --- | --- |
| `any` | Every JSON value, including null |
| `scalar` | The specified scalar with all its constraints. An integer has no fractional part. Bytes use a base64 string. |
| `literal` | Exactly the given JSON value, with object order immaterial and array order significant |
| `record` | An object with all required properties and conforming present values. Only open records admit additional keys. |
| `d-u` | An object with a matching string `kind`. Check the remaining fields against the arm's record payload. A tag alone suffices for a payloadless arm. |
| `union` | A value satisfying at least one option, with no added wrapper |
| `array` | An ordered array of conforming elements |
| `sequence` | An ordered, guaranteed finite succession of elements. Valid only in the signature positions below. |
| `stream` | An ordered, potentially infinite succession of elements. Valid only in the signature positions below. |
| `set` | An array with distinct elements, or distinct tuples of the named required element properties when `on` is supplied |
| `ref` | A ResourceRef. A target constrains the referenced resource's type. Checking its identity shape alone cannot establish membership. |
| `link` | A value of the named relationship schema. Compact links encode only the target reference. |
| `json-type` | A value satisfying the explicit JSON Schema, supplied as inline JSON text or by URL |

Reject duplicate property names, empty unions, empty DUs, duplicate or missing DU tags,
payloads that redeclare the discriminator and invalid set keys. Numeric,
string and array constraints use the corresponding JSON Schema 2020-12
assertions, with format treated as an annotation. Reject inapplicable
constraints, negative lengths, nonpositive multiples and inverted bounds.
A consumer unable to resolve or evaluate an opaque schema MUST report
that limitation. It MUST NOT silently substitute `any`.

#### [type-refinement] Resolve the effective record

A concrete bead body MUST be a record. An open parent admits additional
properties. A refinement may narrow accepted values and make optional
properties required. It MUST preserve every inherited requirement and
access restriction. Reject instantiation of an abstract type. Report
supertypes nearest parent first, excluding self.

## Markdown Projection

Any record can describe its document and list views. A search hit, for
example, has no resource identity of its own.

```lumen
---
extern.bdp.title: title
extern.bdp.body: description
extern.bdp.show: [status, priority]
extern.bdp.list: [title, status]
---
type RankedHit {
  title: string,
  description: Markdown,
  status: string,
  priority: integer,
  score: number
}
```

For a single hit the designated body is the document text. Front matter
retains the score even though the presentation omits it.

```markdown
---
$bdp:
  bodyProperty: description
title: Migration policy
status: ratified
priority: 1
score: 0.9
---
Keep the original.
```

The same projection works for a Show response. Here the Markdown text
supplies the Task's description. The author is still a structured reference.

```markdown
---
type: Task
title: Fix login
author: {id: people/7}
priority: 0
blocked: false
$bdp:
  id: {id: issues/42, rev: r7}
  authority: "urn:example:tasks"
  bodyProperty: description
---
The login dialog fails when using a **passkey**.
```

Here is the JSON spelling of front matter for an ad hoc note. The
property `id` belongs to the note. Its resource ID is in `$bdp.id`.
No presentation selector is inferred.

```markdown
---
{
  "type": "note",
  "color": "red",
  "id": 42,
  "$bdp": {"id": {"id": "notes/7"}}
}
---
```

The retirement revision of a Task retains its last type and authority.
It carries a null body and has no rendered summary.

```markdown
---
type: Task
$bdp:
  id: {id: issues/42, rev: r8}
  authority: "urn:example:tasks"
  retired: true
  body: null
---
```

For a list, the rendered section below the structured front matter
can summarize the same hits.

```markdown
- Migration policy · status: ratified
- Retention policy · status: proposed
```

### Requirements

#### [type-presentation] Bind selectors at installation

Lower the four type annotations to the corresponding fields on the
`record` arm of BeadSchema, including a bead's body schema. Each subtype
inherits each omitted selector independently. An explicit selector
replaces the whole inherited value. Bind against the effective record
after inheritance and specialization. Never infer a role from a name.

- `title` and `body` each name one direct stored string property.
  Optional and nullable strings and string refinements qualify. The
  two roles MUST be distinct.
- `show` and `list` each name an ordered list of distinct direct
  properties. Reject unknown names, duplicates and invalid selectors.
  An explicit empty list suppresses the corresponding default.
- `show` defaults to all declared properties in declaration order,
  followed by any open properties in ascending Unicode code point order.
  In the summary exclude the body and include the title once, first.
- `list` defaults to just the designated title. Without a title it
  defaults to all properties except the body in the same stable order.
  Explicit `list` is independent of `show` and may include the body.

#### [markdown-projection] Render the visible body

Apply the schema for the requested revision. Authorize and select
properties before rendering. Omit absent or hidden fields throughout,
including headings, labels and links. Selectors never grant access.
Do not fetch missing fields. Projection never changes the typed value.

For HTTP Markdown preserve the entire authorized, selected JSON value.
Use front matter between two lines consisting of `---`. The closing
delimiter ends in LF. Readers MUST accept JSON and JSON-compatible
block YAML. Writers MUST support at least one form and SHOULD support
block YAML.
Writers MUST use line breaks for readability. Place each top-level
mapping entry on its own line and put the outer braces of a nonempty
JSON object on separate lines. Readers MUST also accept compact input.
Preserve structure, references, array order, empty containers, scalar
types, nulls and exact numbers. Quote ambiguous strings and keys.
Reject tags, anchors, aliases and duplicate keys.

For discovery, indexes, Pages and collections keep the JSON value inline,
including all nested strings and envelopes. For a successful Call project
its value. Use the declared result shape to distinguish a single resource
representation from a single ordinary record. Never guess from property
names. Keep other values inline.

**Single resource.** Apply the same mapping to installed and ad hoc
beads, including selected and pinned reads. Read a nested `$bdp` mapping
as envelope information and projection controls. Only `type` and `$bdp`
are reserved at the top level.

- Keep the selected resource type in `type`. Put every other selected
  envelope field except `body` under `$bdp` using its original name.
  Preserve `$bdp.id` as a complete ResourceId, including any scope and
  revision. Keep provenance and metadata structured when present.
- Lift direct properties of an object body into front matter. A top-level
  `metadata`, `id` or `provenance` is therefore body data. Put body keys
  named `type` or `$bdp` verbatim in `$bdp.fields`. Reject other entries in
  that escape mapping. For instance, a body containing `{"type":"bug"}`
  contributes `fields: {type: bug}` inside `$bdp`.
- For a non-object body use `$bdp.body` with the literal value, including
  null. For a body excluded by selection use `$bdp.bodyOmitted: true`.
  Without either, reconstruct an object, even when empty. Reject
  contradictory forms, including object properties alongside either
  control. A tombstone has no extraction or rendered summary.
- For an ad hoc bead keep all selected data inline. Never infer a title
  or body selector. With no presentation metadata the front matter
  alone suffices.

**Single ordinary record.** Keep its properties at the top level.
Apply the same two-key escape through `$bdp.fields` and the same
extraction rule. Omit an empty control mapping. A projection is a
read view and grants no authority to write fields or assert provenance.

#### [markdown-body-property] Extract one verbatim body

For a single record or bead with a designated visible string body,
move that string out of the structured data. Put its original direct
property name in `$bdp.bodyProperty`. Treat it as one literal key,
including any slashes or tildes. Keep the title inline. Write the string
verbatim immediately after the closing delimiter's LF. Preserve leading
and trailing whitespace, line endings and later delimiters. Add no
heading, link or trailing LF. Extract even an empty string. Omit the
marker for a missing, excluded or null property. Preserve selected nulls.

On read restore the entire remaining document text at that key in
the reconstructed record or object body. Reject non-string markers,
duplicate destinations (including escaped properties) and overwrites.
Without this marker all data is in front matter. Never infer data from
the rendered section.

**Extension point.** Reserve `$bdp.projection` for additional projections
which MAY be specified independently of a BDP version change. Baseline
writers MUST omit it. Each future projection must define a distinct
identifier in `$bdp.projection` and explicit selection. A service MUST retain the baseline
offer and MUST NOT select an extension without explicit opt-in.
Absent `Accept`, wildcards, ordinary `text/markdown` and
`format=markdown` alone never opt in. Readers MAY display an unknown
projection as text but MUST NOT decode or import it as a baseline value.
No additional projection is defined here.

For a record with presentation metadata and no extracted body,
unless it is a tombstone, render a useful summary using
the visible title and `show` fields. Escape inline punctuation and
collapse line breaks in headings. Presentation choices never discard
selected data from the structured value.

> **Open** — For an ad hoc object, return the complete authorized,
> selected envelope in front matter with no heading or summary. Never
> infer a title or body selector from the keys. Honor explicit Accept.
> See [#1169](https://github.com/gastownhall/bdp/issues/1169).

For an array or finite sequence, emit one Markdown bullet per item in
order, preserving duplicates. An empty collection yields no bullets.
Render a record's selected `list` fields in order, separated by ` · `.
Render its title as plain inline text, linked to the mounted resource
when the item has representation identity. Other fields use `name: value`.
A plain record has no implicit link. Use `{}` for an empty visible row.
Use the same compact list view recursively for nested inline records.
In the rendered section a scalar uses its JSON spelling
except that strings render as escaped text.

Render visible typed `ref<T>` values in generated prose as Markdown links,
including in nested collections. Leave verbatim bodies untouched. Use the
visible ID as label and the Protocol read address as destination, preserving
scope, mount and revision. Encode URL components and escape link labels.
Use a web URI directly only for safe HTTP(S) destinations. Render unsafe
destinations as literal text. The default renderer
MUST NOT dereference a link to discover a title. A service may supplement
the label only under the [Protocol presentation rule](../../protocol.lumen.md#service-ref-title).

[Protocol Show](../../protocol.lumen.md#s4-2) defaults to Markdown for
bead reads without `Accept`. For a whole envelope request JSON without
`select`. Markdown is a read-only presentation.

## Installed members

Installation binds a member to a local address. A callable advertises its signature. The signature determines the available formats.

### PackageMember

The identity and documentation common to installed members.

```lumen!
type PackageMember is Bead {
  definition?:       ResourceRef
  packageAuthority?: Authority
  memberName:        PathString
  about?:            Markdown
}
```

### Operation

The signature and guarantees of a callable resource.

```lumen!
type Operation is PackageMember {
  signature:       Signature
  limitsFor?:      SemVer
  limits?:         { ...: any } | null
  pure?:           bool
  safe?:           bool
  idempotent?:     bool
  idempotency?:    bool
  atomic?:         bool
}
```

### Signature

The input declarations, possible results and return annotations.

```lumen!
type Signature {
  parameters?: [ ParameterDeclaration ]
  success?:    BeadSchema
  failure?:    BeadSchema
  returns?:    { about?: Markdown, metadata?: Metadata }
  creates?:    bool
}
```

### ParameterDeclaration

A named value with a schema, presence rule and optional description.
Core also uses these declarations for [service metadata](../core/wire.lumen.md#capabilities).

```lumen!
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  default?:  any,
  required?: bool,
  about?:    Markdown,
  metadata?: Metadata
}
```

### Requirements

#### [member-address] Preserve installed identity

Every whole installed descriptor MUST include the effective
`body.packageAuthority` and `body.memberName` on both JSON point reads and
discovery. If the author omitted the authority, supply it from the defining
installation. A local binding can change the address without renaming the member.
A package can use a hierarchical path such as `issue/bug`. Only the
explicit parent establishes refinement.

#### [operation-is-resource] Expose each callable signature

Every callable, including a transient operation, MUST have a readable `rep<Operation>` at its own ID while callable. A client may invoke a known address directly.

#### [operation-effect-markers] Declare guarantees explicitly

An operation marked `idempotent` has the same intended effect if repeated.
The independent `idempotency` field on the served Operation declares support
for [keyed retries](../../protocol.lumen.md#s5-8). True covers every valid
invocation of that binding, across all dispatched types. False declares
that keys are unsupported. Absence means unknown. A client requiring
protection must never fall back to an unkeyed Call. This applies equally
to transient operations and operations without a limits declaration.

An absent effect marker means unknown. Pure implies safe. Reject contradictory declarations. Parameter names MUST be distinct. An operation with a declared domain error reports it separately from its success schema.

#### [parameter-default] Apply literal defaults at the service

A parameter may declare a `default` containing any JSON value that satisfies
its schema, including a structured literal. Reject an invalid default when
installing the declaration. Presence of the key matters, including when
its value is null. Defaults are data and never evaluate as expressions.

On a new invocation the service supplies the default for an omitted input
before checking requiredness. A caller can omit a required input with a
default. Preserve every explicit value, including false, zero, the empty
string and schema-permitted null. Clients MAY display defaults in help
and MUST leave unsupplied inputs absent on the wire. See the
[retry rules](../../protocol.lumen.md#s5-8) for repeated invocations.

#### [signature-binding] Bind a call by name

An omitted parameter list is empty. A parameter is optional unless
`required` is true. Bind the exact names in the Protocol arguments object,
including when the object is empty. Optionality allows omission. Only
the schema can admit an explicit null. Reject duplicate names, unknown
arguments and required inputs still absent after defaulting as specified by
[Protocol §5](../../protocol.lumen.md#s5-3).

An absent success schema describes a void result. An absent failure
schema declares no domain failure. Neither excludes execution faults.
Preserve the return clause's own description and metadata independently
of success and failure. The informational `creates` flag changes no
HTTP status.

#### [signature-sequences] Bind one sequence per direction

`seq<T>` is an ordered, guaranteed finite sequence. `stream<T>` is
ordered and may run indefinitely or end normally. Reflect them as
`sequence` and `stream` with an `element` schema. An array `[T]` is one
JSON value. A sequence of arrays delivers each array intact.
Both sequence forms occupy invocation slots. Neither may appear in
stored data or metadata. These restrictions apply to BDP signatures,
independently of local Lumen expression evaluation.

After resolving aliases and applying type arguments, accept independently

- At most one direct `seq<T>` or `stream<T>` parameter, anywhere in the parameter list.
- Either form as the entire success. For `Result<S,E>` apply this rule to S alone.

A sequence slot is required and has no default. Use an empty sequence
for zero items. Other parameters retain their
normal schemas and presence rules. Reject multiple slots per direction,
nested sequences, sequences inside item schemas, union alternatives or
errors, and any other use at installation. The stream name is determined
by the signature, never inferred from the values.

#### [signature-transfer] Negotiate each direction independently

Derive the ordered Call offers from the resolved slot in each direction.
For [paged delivery](../../protocol.lumen.md#pages) either sequence form offers JSON and Markdown. The following table covers unpaged delivery. Determine the offers
before execution, even for an empty or already completed stream.

| Slot | Request | Successful response |
|---|---|---|
| None, including `[T]` | JSON | JSON, Markdown |
| `seq<T>` | JSON, JSONL | JSON, Markdown, JSONL, SSE |
| `stream<T>` | JSONL | JSONL, SSE |

An Operation MUST NOT declare `requestFormat` or `responseFormat`.
All listed offers are required. Formats follow the signature even when
a client only wants a prefix. A bounded operation can expose a finite
sequence explicitly. Transport does not introduce a bound. Intrinsic
routes retain their own offers. See [Protocol §5](../../protocol.lumen.md#s5-3).

## Operation limits

A package describes what an operation can do. An installation can restrict
that behavior only where the package explicitly permits it. The package
declares the schema once. The installed Operation supplies the effective
values. Neither changes the Signature.

### Requirements

#### [operation-limits-install] Bind restrictions to the defining contract

Resolve the [limits declaration](distribution.lumen.md#package-operation-limits-operation-limits-declaration)
against the defining package at installation and replacement. If declared,
the installer MUST set `body.limitsFor` to that package's exact version,
including any prerelease and build identifiers. This field asserts that the
service implements the limits rules for this member. A service that cannot
honor them MUST refuse the installation. If undeclared, or for a transient
operation without an installation, omit both `limitsFor` and `limits`.

An installation MUST bind its effective `packageAuthority`, exact version and relative `memberName` to one immutable resolved
contract. This includes the root, included documents, pinned imports and
normative requirements. Verify immutable revisions or a trusted content
manifest covering that closure. Reject mutable, ambiguous or conflicting
bindings. A matching Signature or version string alone is insufficient.
The installed ID comes from the binding map. It need not resemble the name.

The installer MUST understand every declared restriction and validate the
effective record against the declaration and its requirements. Reject
unknown keys, invalid types, unsupported rules, contradictions and widening.
Publish every applicable restriction. Missing `limits`, explicit null and
an empty object express full support for this contract. Inside a record,
an omitted key imposes no restriction for that feature. Preserve explicit
false, zero and empty arrays. Null inside a record needs explicit schema
permission and its own defined meaning.

Only the installation mechanism may change these assertions or their
identity binding. Reject attempts through ordinary writes, including
patches that remove a restriction. Publish the descriptor, enforcement
rules and freshness indicators atomically. Revalidate affected bindings
when dependencies change. A failed replacement leaves the previous state
intact. A concurrent invocation MUST use one consistent state.

#### [operation-limits-read] Verify before inferring support

For the same scope, caller and installed revision, a JSON GET without
`select`, JSON or JSONL operations discovery when offered, and reflection MUST return
the same whole representation. Preserve omission versus null. No separate
operation limits catalog is required in `-/capabilities`.

A client can rely on the assertion only from a successful, current,
unprojected whole read from the addressed service. Rendered prose alone
cannot establish limits support. Validate the complete structured value. Verify the defining
identity above, the matching declaration and signature, and the effective
values. A trusted offline copy suffices. Clients need not read a hidden
membership map or follow untrusted authority URLs. Reuse verified immutable
definitions across installations, keeping effective values distinct.

| Evidence | Meaning |
| --- | --- |
| Verified assertion and absent, null or empty limits | Full support at that contract version |
| Verified assertion and valid restrictions | Full support subject to those restrictions |
| Legacy omission or null without assertion, partial, stale or unresolvable evidence | Unknown |
| Record without assertion, invalid record, inconsistent identity or conflicting whole reads at one revision | Invalid descriptor |

A projection or redaction MUST omit the assertion or explicitly mark the
result incomplete outside the projected body. A partial cache must retain
that distinction. Withhold a whole descriptor if access rules prevent
returning it intact. Neither a failed lookup nor the BDP protocol version
can establish full support.

Key a cache by service, scope, caller context and installed ID. Revalidate
before reliance using the current representation validator where available,
otherwise obtain a fresh whole read. A historical revision alone cannot
prove freshness. Change each applicable revision and validator when
effective limits or bindings change. Invalidate on replacement, identity
change or conflicting evidence. Check each target independently.

#### [operation-limits-call] Enforce the effective contract

An operation inherits no restriction merely because it uses an intrinsic.
Only an explicit rule equating constraints with identical meaning and units
may reuse one. The installer materializes the result. A page ceiling does
not imply a total result ceiling. Intrinsic discovery remains authoritative
for the intrinsic itself.

A client may refuse a known violation locally. With unknown support it may
send the declared request unchanged where otherwise permitted. Never
silently remove a filter, clamp input or substitute another operation.
An invalid descriptor cannot justify a capability-dependent projection.

The service MUST enforce the current restrictions on direct and mediated
Calls even if no discovery read occurred. They do not grant authorization.
After the applicable access checks, reject violating arguments before
dispatch with a bare `400 invalid-parameter` Problem unless Protocol
specifies a different refusal, such as 501 for an unsupported write guard.
Only advertise argument restrictions that can be checked before dispatch.
An operation may also declare a fixed result ceiling with an explicit
execution fault. Enforce that ceiling on the visible result before returning
success. It does not make a valid argument invalid. Execution faults, live quotas and
dynamic resource exhaustion follow Protocol independently. Never relax a
guard, retry through a fallback or change an existing replay outcome.

### Conformance cases

Use an operation with one optional restriction and two services that assign
it the same local ID. For each whole read, send a point GET with
`Accept: application/json` and no `select`. Compare discovery when offered
at the same revision and caller context. Repeat without `Accept` and verify
that structured Markdown and JSON agree. Prose alone leaves support unknown.

| Probe | Expected result |
| --- | --- |
| Omit limits, then send null, with verified `limitsFor` | Full support in each case. Preserve the two encodings. |
| Repeat on a legacy descriptor without the assertion | Unknown in both cases. An explicit legacy null conveys no positive evidence. |
| Redact just the restriction or reuse a projected cache | No inference of full support, even if the version is visible. |
| Same name, version and signature but different defining content | Reject the conflicting binding. Do not reuse the other service's verification. |
| Unsupported rule, widening or contradictory limits during replacement | Reject atomically. Calls still obey the previous limits. |
| Patch away the limits, then invoke directly beyond the limit | Refuse both attempts without effects. |
| Change limits concurrently with a Call | Observe one coherent contract per Call. Refresh stale descriptors. |
| Denied point read, incomplete evidence or failed refresh | Mark dependent probes as not run. Invalid whole descriptors fail conformance. |

## Nested member addresses

This Set 1 Model rule resolves the open nested path question in
`package-composition`. It extends `member-address` and `package-install`.
It applies equally to authored and generated packages.

### Requirements

#### [member-path] Derive the relative member name

After assembling includes and reopening modules, take the ordered module
names from the unnamed root to the declaration, followed by its local
name. Each segment MUST match `LocalName` exactly. Join segments with one
literal slash. Compare case sensitively. Do not decode, normalize, split
an authored segment or prepend the package name, import alias, local
binding, CLI mount or command spelling. Reject invalid segments, ambiguous
qualifiers and duplicate paths across declaration kinds before installation.
A module and a declaration cannot occupy the same local name. A reopened
module contributes to the same namespace.

Use the resulting string unchanged as the installed descriptor's
`memberName` and the corresponding key of `Package.members`. A module
introduces a namespace only. Type references retain their language's
qualified spelling. A producer carrying a legacy package-qualified
`bdp.path` MUST check it equals the package name, a slash and this relative
name. It cannot rename the member.

#### [member-target] Resolve the installed address

Read the exact key from the selected installation's complete binding map.
Use the mapped local ID. Never derive an ID by joining a mount and a name.
Reject duplicate target IDs for distinct members of the same installation.
A missing or hidden binding gives no authority to guess an address.
Check the descriptor's effective package authority and relative name.
Keep import revisions separate from the current local invocation target.

For example, a package may declare both `read` and `archive/read`.
The module's operation has the relative name `archive/read`.
A binding named `tools` may map the member to `actions/42`.

In a JSON Pointer, escape each token independently, replacing `~` with
`~0` and then `/` with `~1`. In an installed Package representation
`/body/members/archive~1read/id` selects the ID. In the distribution
`/modules/archive/operations/read` walks separate objects. The
slash in the stored key remains literal.

## Installation

An installation answers two different questions. Which authority defined
this member? Which local ID can I use to read or call it here? Two scopes
can install the same definition at different IDs.

### PackageDefinition

The complete immutable [package document](distribution.lumen.md#package-document-read-declarations-once)
is a durable bead. Its local ID addresses this copy. Its package authority
identifies the definition independently of the ID and of the publisher's
location.

```lumen!
type PackageDefinition is Bead {
  packageAuthority: Authority
  document: Markdown
}
```

Preserve the assembled Markdown with its complete declaration mapping,
module structure, metadata, import requirements and prose. Resolve includes
as for the [assembled contract](distribution.lumen.md#package-bundle-preserve-the-assembled-contract)
and retain the included normative sections in their declaration contexts.
Do not inline imports or replace the document with only the YAML bundle.
An explicit authority in the document MUST match the bead's package
authority. An omitted one is supplied by the installing scope under the
existing distribution rule. Never change the definition for an established
authority.

### Package

The installed bindings for one package version.

```lumen!
type Package is Bead {
  definition: ResourceRef
  name: LocalName
  version: SemVer
  packageAuthority: Authority
  imports: { ...: ResourceRef }
  members: { ...: { id: string } }
}
```

### Requirements

#### [package-install] Resolve before publishing

1. Read the [distribution](distribution.lumen.md) and establish the
   package authority. Reject conflicting explicit authorities. Bind each
   import alias to one specific Package resource satisfying its declared
   requirement. Preserve the selected revision when available.
2. Index all member names before resolving references. Reject a duplicate
   across member kinds, a missing import or an ambiguous or unknown target.
   Resolve relative names in their defining package. Resolve value schemas,
   check refinements and validate each signature before exposing a member.
3. Allocate an installed resource ID per member. Publish the Package,
   its complete set of bindings and the referenced PackageDefinition
   together. An existing identical definition MAY be reused.
   An unsuccessful installation MUST leave the previous installation visible and unchanged.

The installed Package and each whole installed PackageMember MUST
supply `definition` on point reads and discovery. An uninstalled declaration can omit it.
This requirement does not turn a transient operation into an installed member. Use a
local ResourceRef with no scope. Pin the observed definition revision
when versioned. On unversioned stores omit the pin and keep that ID
bound to the same immutable document. A retained reference MUST NOT
silently resolve to a different document. Reject inconsistent authority,
package name, version or member path before publication.

Record the local installation on the Package bead under
[Protocol provenance](../../protocol.lumen.md#s2-4). For a new installation
with provenance enabled, preserve the installing principals in
`provenance.creation.principals` across later edits in that period of
existence. Keep each principal's basis. A writer-supplied claim supplies
no channel authentication. The latest principals describe the latest
write. Reuse of a PackageDefinition does not transfer installer evidence
between installations. A failed install establishes no new evidence.

When evidence is unsupported, unavailable or withheld, report no inferred
installer. An empty authorized principals list supplies no attribution.
Never substitute the definition's author, authority URI, import actor
or a subsequent editor. Apply ordinary authorization to the Package
read and preserve the Protocol rules for restore and revival.

The keys of `imports` are local aliases. A pinned import selects the
Package revision used to resolve declarations. Imported members remain
in their own package. A pin never selects executable code for a call.

The keys of `members` are exact member names, including any slash.
Each value MUST contain only the full local `id` in the installing scope.
Reject `scope` and `rev`, even when they describe the current installation.
Reading an older Package revision recovers the addresses recorded then.
It neither pins the referenced descriptors nor restores past behavior.
[Call](../../protocol.lumen.md#s5-2) always targets the current operation
at the supplied local ID. A retired permanent ID stays retired.

## Reflection

### Requirements

#### [package-visibility] Protect the complete binding map

Installation grants no read or invocation rights. Before returning any
Package revision, check whether the caller may see every binding in it,
including import and member identities. If any binding is hidden, the
service MUST withhold the whole Package from that caller. Apply
[Protocol authorization](../../protocol.lumen.md#s3-8) to point reads
and omit the Package from enumeration. Never remove entries from the
stored map or return a partial map. Independently visible members remain
readable and discoverable where offered.

Check access to the PackageDefinition separately from access to the
local binding map. Use ordinary authorized bead reads, revision semantics
and visibility rules for the definition. Reading a definition grants
no access to local bindings, installer evidence, instances or execution.
A denied or unavailable read gives no license to use a namesake or an
unverified copy.

#### [package-reflection] Read the whole member

Use the installed member ID for a point read. Where offered,
[types](../../protocol.lumen.md#s4-6) includes installed BeadType descriptors
and [operations](../../protocol.lumen.md#s4-7) includes installed
callables. Apply visibility before enumeration. Include each visible
installed ID once in its collection. Transient operations remain
individually readable while callable and stay out of both collections.

Discovery in JSON or JSONL and point GETs with `Accept: application/json`
and no `select` MUST return the whole representation. Preserve the effective member identity,
body, descriptions, property and parameter order, return metadata,
unknown tool annotations and the representation's own metadata separately.
The package authority identifies the defining package. The envelope
authority describes the descriptor's own type. Neither is the call target.
Use the operation's installed ID for invocation.

Follow the member's `definition` reference with ordinary Show, honoring
the pin. Verify the returned PackageDefinition and matching package
authority. Resolve `memberName` by its exact module segments in the
document. Resolve named value schemas there, without assigning each
one a resource address. Follow references into other packages only
under the verified import closure. Never derive an address from the
authority, member path or CLI command.

For example, `tools/rename` can be served at `actions/42`. Its definition
reference can be `{"id":"docs/7","rev":"r2"}`. Read that revision and find
`modules.tools.operations.rename` in its document. The binding map can
remain hidden. An unrelated local installation can use another document
ID and another installer for the same authority.

### Acceptance examples

- Install `ticket` and `rename` at unrelated IDs. Reading the bound
  `rename` descriptor as JSON and finding it by JSON operation discovery yield the same
  signature and metadata at the same revision. Omit the member authority
  in the source and verify both responses carry the package authority.
- Reject member addresses with a foreign scope or revision. Accept a
  revision on an import pointing to a readable Package revision.
- On a versioned scope, upgrade `rename` in place at `ops/r` from v1 to
  v2. Read the v1 Package revision directly and through a pinned import.
  Both maps give `{"id":"ops/r"}`. A fresh call to `/ops/r/-/call`
  executes v2. After retiring that permanent ID and installing a replacement
  elsewhere, a fresh call to the old path returns 410.
- Give one caller Package read access and visibility of `ticket` but
  hide `rename`. For that caller the Package and hidden operation point
  reads return 403 or concealed 404, including historical reads. List
  omits both. Type discovery includes `ticket` and operation discovery
  omits `rename`. A fully authorized caller still reads both bindings.
- Replace `rename` with a duplicate `ticket`. Installation fails and
  the original `rename` remains callable under the previous binding.
- A parameter with an optional string schema accepts omission and
  rejects null. A required union of string and literal null does the reverse
  for those two inputs.

## Core write bindings

A generic CLI can offer a typed command while retaining the same
[Core write signatures](../core/core.lumen.md#writes) for every bead type.
The caller needs the operation ID and the type's writable properties.
The service chooses the implementation.

### Requirements

#### [package-write-registration] Resolve effective registrations

For each supported registration, resolve the nearest declared implementation
through the defining package's bindings. On the served BeadType representation,
publish the effective `bdp.create`, `bdp.update` or `bdp.delete` metadata
entry as an unpinned local operation reference containing only `id`.
Keep these entries separate from the descriptor body and CLI hints.
Absence of a registration selects the generic Core behavior. A broken
registration MUST fail closed.

At installation and replacement compare each implementation with its
Core operation by parameter name, requiredness, default presence and value, schema, success and
failure schemas and effective ordered request and result formats. Resolve aliases
before comparison. Preserve the Core atomic guarantee. Flag names and
help text do not participate in signature equality. A command with extra
parameters such as `claim` needs its own operation. Reject it as a Core
implementation even when those parameters are optional.

Resolve an automatic type name through the installed root prefix and
the entire remaining member name. Store the defining descriptor body's
`packageAuthority` and `memberName`. Never substitute the operation ID,
descriptor ID or descriptor envelope authority.

### CLI examples

The table illustrates lowering after parsing flags and resolving the
operation ID. Put the named inputs in Request.arguments. Supply an optional
idempotency key on the Request when retry protection is needed. Preserve resource metadata inside the
arguments independently of request metadata.

| Command intent | Single-target Core arguments |
| --- | --- |
| Create a task with a title | Supply scope (null for the current scope), concrete type and `body: {title: ...}`. Use `requestedId: {kind: exact, value: ...}` for an explicit ID. |
| Keep the current type | Omit both type and authority. Repeating a local alias can resolve to a new definition after rebinding. |
| Clear qualification | Send explicit `authority: null`. A missing flag must never synthesize null. |
| Change priority and replace metadata | Send a body merge and a separate metadata replacement. Preserve false, zero and null property values. |
| Assign and remove properties together | Use one ordered JSON Patch relative to the body. Escape each pointer segment. Apply the same rule independently to metadata. |
| Guard a change | Put the literal revision token in `ifRevision`. Use `precondition` only for predicates with equivalent semantics. |
| Delete without confirmation or with explicit preview | Send `dryRun: true`, even if force accompanies the preview. |
| Confirm a delete without cascade | Send `dryRun: false` and `cascade: false`. Force never supplies cascade consent. |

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

Scope defaults and limits remain open with [Core](../core/core.lumen.md).
This draft adds no installation route.
