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

A type describes a value. An operation describes an invocation.
The types and operations indexes return whole GraphType and Operation
representations in JSON and JSONL. Their [Markdown indexes](../../protocol.lumen.md#s4-6)
link to individual installed members.

A structural contract describes which values an operation accepts and
returns. A behavioral contract describes what the operation does. For
example, a transfer moves three units between accounts in one atomic
change. Both balances can be valid integers even if only the debit took
effect. A valid string in the account label cannot tell you whether the
transfer overwrote another writer's edit.

Test both contracts. Start with balances of ten and four. After the
transfer reads the accounts, let another writer change the first label
and commit. In this example a successful transfer leaves seven and
seven, and a refused transfer leaves ten and four. In either case the
new label survives. Check consistent snapshots during the transfer too.
A reader seeing seven and four has observed a partial transfer even if
the final balances are correct.

Write behavioral obligations under [Requirements](distribution.lumen.md#package-requirements-scope-behavioral-obligations-by-heading)
in the section they govern. Give each obligation a stable ID and use
that ID to connect its behavioral tests to the declaration.

## Identity

Names are resolved relative to the installed authority.

### LocalName

A single name segment matching `^[A-Za-z][A-Za-z0-9_-]*$`.

```lumen!
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

### NameSegment

One decoded BDP resource ID segment. Use a nonempty string without
`/` or `@`, excluding the three complete strings `.`, `..` and `-`.
Digits, embedded dots and hyphens, tilde and `--` are valid. The pattern
handles one character, two characters and longer strings separately.

```lumen!
---jsonschema: { pattern: "^([^./@-]|[^./@][^/@]|[.][^./@]|[^/@]{3,})$" }
type NameSegment is string
```

### MemberId

Every named declaration has an identity within its immutable package,
including declarations without a local resource address. Resolve authoring
names through the declaring module and its bound imports. Reflect the exact
authority and package-relative path, never an import alias or installed ID.
On an installed PackageMember these are the existing flat fields
`packageAuthority` and `memberName`.

```lumen!
type MemberId {
  authority: Authority
  memberName: PathString
}
```

### TypeTest

The operand of a type predicate. Only the test admits an explicit null
authority. Use MemberId in `Ref.to`, `Link.relationship` and the `id` of
a TypeRef, including a named parent in `refines`.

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

An installed authority MUST identify one immutable definition and its
exact resolved imports. Verify the closure against trusted installation inputs. Reject
conflicting definitions for one URI. Never fetch a URI merely to compare
types. An authority can be a URN. The service MUST make the installed
definition available to authorized readers independently of whether
the URI is retrievable. A reader MAY use a verified offline copy or
retrieve a definition from a trusted authority URL. Before use, verify
the definition and its full resolved import closure against the trusted
installation inputs. On mismatch reject the candidate and retain the
installed binding. A matching URI alone proves neither content nor trust.

A legacy ResourceRef needs an explicit mapping for its complete
identity including scope and revision. Dropping the pin is unsafe.

#### [core-recognition] Verify the selected installation before specialized dispatch

A client MAY recognize a local Core installation through a mapping trusted
independently for the addressed service. Before sending a specialized Core
invocation, the client MUST verify the exact authority, definition and
resolved import closure, package-relative operation and selected installed
binding against trusted inputs. Resolve the address through that binding's
member map and check the descriptor at the mapped ID. Verify again on
rebind. Two verified mounts may expose different IDs for the same member.
Trust in one service or mount does not transfer to another.

A name, matching schema, URL prefix or service assertion alone is
insufficient. Without an unambiguous verified match, refuse specialized
dispatch before sending the invocation. Never substitute a namesake or
treat different authorities as equal. Independently eligible intrinsic
reads remain available.

#### [type-lookup] Resolve shorthand once

For each request, resolve type operands against one snapshot of **all**
installed types in the addressed scope. Apply the same lookup to reads,
filters, write guards and writes that require resolution. Bind operands
before scanning resources or applying mutations.

1. A supplied authority URI requires its exact package-relative member
   path. Explicit null selects the ad hoc namespace only where permitted.
2. With authority omitted, look up an exact installed type descriptor ID
   through the binding map first. Never split an arbitrary ID to infer a type.
3. Under a bound package prefix, use the complete remaining path as the
   exact member key. Reject a missing member or a member of the wrong kind.
4. Outside reserved prefixes, retain registry semantics. For shorthand
   match complete trailing segments of relative names, case-sensitively.
   Thus `Foo` matches `review/Foo` and `oo` does not.

Deduplicate matches by authority and member path. Reject multiple distinct
matches even when only one is visible. Authorize the resolved identity
before use. Do not disclose hidden alternatives, retry against a visible
namesake or treat denial as absence. Discovery still lists only visible
members. For a genuine miss apply the operand's existing unmatched-name
rules. Report and store the full resolved identity for a declared type.
A retry of a bound request MUST retain that pair.

Compile one parent per declared type across pinned imports. Reject missing
parents, conflicting parents and cycles before activation. For a declared
type, `exact` compares only the concrete authority and member path.
`is-a` also accepts a match in the declared ancestor chain. Never infer
declared ancestry from a path prefix. A declared type and an ad hoc name
never match one another.

For example, mount authority A twice. A declares `Ticket`, its child
`Bug` and an unrelated `TicketNote`. Authority B declares a second
`Bug` hidden from the caller. Both mounts of A count once. Bare `Bug`
is ambiguous for every caller, including an administrator. An authorized
caller can still select A's `Bug` explicitly. The following results hold
for filters and guards on a bead of that type. The first row tests the
same ambiguous lookup before any comparison.

| Authority | Name | exact | is-a |
| --- | --- | --- | --- |
| omitted | Bug | reject | reject |
| A | Bug | true | true |
| omitted | Ticket | false | true |
| A | TicketNote | false | false |
| null | Bug | false | false |

#### [ad-hoc-type-test] Bind the operand once before scanning

An ad hoc bead has a name, a record body and no defining authority. Its name consists
of nonempty slash-separated segments. It has no schema, inherited members,
computed fields or type-specific handlers. A declared open record keeps
all its declared behavior even when every property is optional.

| Test authority | Meaning |
| --- | --- |
| URI | Use the exact declared pair. Never fall back to a name. |
| null | Compare only ad hoc names, even under a bound prefix. |
| omitted | Apply the type lookup above once. Only an unbound name with no candidate selects the ad hoc namespace. |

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

A Bead has a record body. Its descriptor is itself a Bead. BeadType
describes these records.

### Bead

The nominal root is closed and declares no properties. Its only valid
body is `{}`.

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

### Type

A named value declaration. The effective schema describes its values.
The optional refinement preserves the immediate base expression separately.
For example, `type Inches is number` refines a Scalar. A named parent
uses the TypeRef arm even when its effective schema is also scalar.

```lumen!
type Type is PackageMember {
  refines?: BeadSchema
  bodySchema: BeadSchema
}
```

### GraphType

The shared descriptor for bead and relationship declarations.

```lumen!
abstract type GraphType is Type {
    bodySchema: { kind: "record", ...: any }
  abstract?: bool
  computed supertypes: [ MemberId ]
}
```

### BeadType

A bead body descriptor includes the effective record and its presentation roles.

```lumen!
type BeadType is GraphType {}
```

### RelationshipType

A relationship descriptor describes owned values. Its own descriptor ID
never gives an occurrence independent identity, provenance or revision.

```lumen!
type RelationshipType is GraphType {}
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
    Never {}
    Literal { value: any }
    Record  { properties: [ { name: NameSegment, type: BeadSchema, required: bool,
                              default?: any, access?: "computed" | "readonly",
                              about?: Markdown, metadata?: Metadata } ],
              additionalProperties?: BeadSchema,
              title?: NameSegment, body?: NameSegment, show?: [NameSegment], list?: [NameSegment] }
    DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
    Union   { options: [ BeadSchema ] }
    Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
    Tuple   {
      ---jsonschema: { minItems: 2 }
      elements: [BeadSchema]
    }
    Sequence { element: BeadSchema }
    Stream   { element: BeadSchema }
    Set     { element: BeadSchema, on?: [ LocalName ] }
    TypeRef { id: MemberId, arguments?: [BeadSchema] }
    Rep     { body: BeadSchema }
    Ref     { to?: MemberId }
    Link    { relationship: MemberId, compact: bool }
}
```

### Requirements

#### [type-ancestry] Report the declared ancestry

For GraphType, a present `refines` MUST be a TypeRef naming a parent
in the same hierarchy. Bead and Relationship are distinct roots and
omit `refines`. Include the root in each descendant's nearest-first
`supertypes`. These identities describe declarations. They do not
introduce resource references, inverse links or deletion constraints.

A service MUST resolve the parent at definition time, reject cycles and report the ancestor chain in `supertypes`. Membership follows these references, never a path-prefix test.

#### [bead-schema-wire-form] Preserve schema structure

Use TypeRef for a named type in a schema expression. Check the member
kind and ordered argument count against the declaration. Omission means
zero arguments. Resolve each argument in its declaring context. Follow
recursive references only as the finite value requires. Reject expansion
cycles that consume no value and unbounded specialization. Preserve
`rep<T>` as Rep with the schema of T, including Any for `rep<any>`.
Never infer Rep from an ordinary record with matching fields.

A descriptor MUST carry the declared BeadSchema arm, including constraints, element schemas, property access and requiredness. A `Ref` without `to` requires only reference shape. Outside relationship endpoint declarations, a source `ref<T>` documents intent. Only an explicit target constraint may populate `Ref.to`. The JSON Schema projection is a separate artifact.

#### [bead-schema-native] Prefer native schema arms

Published schemas MUST use this vocabulary throughout. Preserve
constraints, declaration order, requiredness, access and descriptions.
Reject unsupported input at its source location before activation.
Never widen a constraint to Any or require an external schema interpreter
for discovery, CLI projection or invocation.

Record.additionalProperties applies only to keys outside the effective
property list. Omit it to close the record. Use Any to admit arbitrary
JSON or another schema to constrain each extra value. A dictionary has
an empty property list and a value schema. Dictionary keys are arbitrary
JSON strings, including empty strings and paths containing slashes.
For example, Package.imports maps names to ResourceRef values and
Package.members maps relative paths to records with an id. Those fields
retain their own semantic key restrictions.

For example, generate this closed record for a required string title and
an optional integer priority. A client reading the reflected `bodySchema`
can discover both properties directly.

```json
{
  "kind": "record",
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
    "kind": "record",
    "properties": [],
    "additionalProperties": {"kind": "scalar", "of": "string"}
  }
}
```

#### [relationship-definition] Bind a relationship by name

A descendant of `model.Relationship` is a named value schema in
`beadSchemas`. Use ordinary single inheritance. The sentinel itself
cannot be instantiated. Resolve the `Link.relationship` MemberId to that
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

The computed `source` is occurrence context. Derive it from the outer
owner's ID and observed revision, even inside a nested collection. Use
the requested revision on a pinned read and omit the revision in an
unversioned scope. Never substitute a later head or a response validator.

With `compact: false` store and return the record with its target and
payload. Reject a supplied `source` on every write, including restore.
Never store it. As an exception to ordinary computed properties, omit
it inside the link on reads, Call results and exports. Selection cannot
synthesize a nested `source`.

When returning a detached occurrence, carry the authorized source exactly
once on the enclosing entry or edge, including in a reverse traversal.
A bare link value projected without its owner carries no source. Never
infer ownership from its target.

For example, these fragments show the same occurrence in a read of A at
r7, a detached entry and an edge. They still apply to that pin after A
advances to r8.

```json
{
  "owner": {"id":{"id":"A","rev":"r7"},"body":{"links":[{"target":{"id":"B"},"weight":7}]}},
  "entry": {"source":{"id":"A","rev":"r7"},"arc":{"target":{"id":"B"},"weight":7}},
  "edge": {"source":{"id":"A","rev":"r7"},"target":{"id":"B"},"pointer":"/links/0/target","type":"links/target"}
}
```

With `compact: true` the stored, exported and unexpanded value is just
the target reference. An explicit [Core read projection](../core/core.lumen.md#selector)
can substitute the target representation inline without changing that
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
Deleting an owner removes its outgoing occurrences. Restrict target
deletion only for surviving managed occurrences or an independent
package deletion policy.

When assigning an ordinary reference with an explicit `Ref.to`, the
service MUST establish membership in the required type, including its
declared refinements. Check the exact revision when pinned and the
current target otherwise, against the prospective state of the write.
Reject the assignment if membership cannot be established. A missing
target, a tombstone or an unavailable pin cannot satisfy this check.
Never substitute a current target for a pin.

Check new and changed references and newly imposed target constraints.
An edit that carries an unchanged reference under the same constraint
does not renew the check. Retiring or retyping the target alone MUST NOT
rewrite the owner, advance its revision or fail because of this ordinary
incoming reference. Its stored value remains readable under normal
access rules even if [typed traversal](expressions.lumen.md#expression-traversal-change-the-current-bead-for-one-step)
no longer finds a matching endpoint. Managed endpoints instead obey
the final graph rules below.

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
including generic edits, type changes and concurrent writes. A full scan
is unnecessary. An incremental check MUST give the same decision as
checking the complete resulting graph. Account for removed and added
occurrences, inbound and outbound links of retyped endpoints, and every
affected ancestor family. Removing the last occurrence must clear its
contribution. Two writers cannot each rely on a snapshot that omits the
other's committed edge. Revalidate or abort on conflict. Fail closed
when validation is incomplete. A refusal leaves every owner unchanged.
A restricted target fails both preview and commit with
`referential-integrity`, even with cascade consent. Recheck at commit.

#### [relationship-union] Prove graph behavior before activation

For each stored union, including nested and imported alternatives, resolve
the effective schemas and inherited family policies before activation.
Accept disjoint alternatives. For alternatives that can accept the same
stored value, the installer MUST prove that every shared value produces
the same occurrences at the same paths, with identical endpoint checks,
direction, family identities and constraints, including retirement.
Count each occurrence once. If neither disjointness nor equivalence can
be established, refuse activation atomically and preserve the prior
installation. A first match or the strictest matching policy cannot decide
the behavior. Apply this check independently of creation defaults.

For example, an ordinary reference and a compact managed parent link
both admit `{"id":"B"}`. Reject that union in either order. Two managed
families with the same shape also conflict even if both restrict deletion.
Distinct required literal tags such as `"citation"` and `"parent"` disambiguate
the alternatives. Two aliases resolving to the same parent link with
identical occurrence semantics may overlap.

#### [schema-values] Check the declared value

Use an internal `kind` tag. The tags below are the wire spellings.
Schema evaluation never coerces a string to a number or inserts a missing
property. Absence belongs to a record or parameter list. Null is a value.

A stored record property MAY declare a literal JSON `default`. Preserve
both its presence and its value independently of `required` in the
effective descriptor. Reject a default on a computed property. At
installation check every default, including inherited literals, against
the effective property schema after refinement. Reject invalid literals
even on optional properties. Do not infer a default from a CLI hint.

Only a fresh [Core create](../core/core.lumen.md#create) or a creation or
revival through [upsert](../core/core.lumen.md#update) supplies absent
properties from these defaults before checking requiredness. Store the
result. Preserve supplied values, including null, false, zero, empty text
and empty collections. Reject an invalid supplied value instead of
substituting the default. Reads, live edits including retyping, and
protected replay never apply these creation defaults. Changing a default
does not rewrite existing data.

When applying creation defaults within a `union` value, evaluate
each option independently from the same input. Apply that option's
creation defaults and retain only complete results that validate against
it. Never carry a default from one option into another. Require exactly
one distinct completed JSON value under [JSON equality](values.lumen.md#value-equality-compare-values-in-their-declared-context).
Reject the write if no result validates or if valid results differ.
Declaration order cannot break a tie. This rule governs default
insertion only. It does not choose an option for relationship policy.

For example, given `{}` and two record options that both supply
`priority: 2`, store `{"priority":2}`. If the other option instead supplies
`priority: 3`, reject the ambiguous creation. With an explicit
`priority: null`, only options accepting null can succeed and each
must preserve that value.

| Tag | Values admitted |
| --- | --- |
| `any` | Every JSON value, including null |
| `scalar` | The specified scalar with all its constraints. An integer has no fractional part. Bytes use a base64 string. |
| `literal` | Exactly the given JSON value, with object order immaterial and array order significant |
| `record` | An object with all required properties and conforming present values. Only open records admit additional keys. |
| `d-u` | An object with a matching string `kind`. Check the remaining fields against the arm's record payload. A tag alone suffices for a payloadless arm. |
| `union` | A value satisfying at least one option, with no added wrapper |
| `array` | An ordered array of conforming elements |
| `tuple` | An array of exactly the length of `elements`. Declare at least two positions. Validate each value against the schema at the same zero-based index. Preserve order and repeated positions. A nullable position still requires a value. |
| `sequence` | An ordered, guaranteed finite succession of elements. Valid only in the signature positions below. |
| `stream` | An ordered, potentially infinite succession of elements. Valid only in the signature positions below. |
| `set` | An array with distinct elements, or distinct tuples of the named required element properties when `on` is supplied |
| `type-ref` | A value of the named type under the supplied ordered type arguments |
| `rep` | A resource representation with a body described by the nested schema, subject to the applicable selection and retirement rules |
| `ref` | A ResourceRef. An explicit target requires [membership on assignment](#relationship-occurrence-traverse-stored-references-once). Checking its identity shape alone cannot establish membership. |
| `link` | A value of the named relationship schema. Compact links encode only the target reference. |
| `never` | No value, including null. An optional property of this type can only be absent. A required one makes the record uninhabitable. |

Reject duplicate property names, empty unions, empty DUs, duplicate or missing DU tags,
payloads that redeclare the discriminator and invalid set keys. Numeric,
string and array constraints use the corresponding JSON Schema 2020-12
assertions, with format treated as an annotation. Reject inapplicable
constraints, negative lengths, nonpositive multiples and inverted bounds.

An effective intersection with no possible value MUST retain that
restriction. For example, the optional revision on Core's unpinned
write target intersects a string with null. Reflect it as
`{"kind":"never"}`. Update and Delete reject a supplied revision even
with an independent ifRevision guard. Show still permits a pinned read.

When translating legacy records, map false openness to omission and
true to Any. Translate legacy schemas only when lossless. A reader
unable to interpret a legacy schema MUST report the limitation.
Never retrieve external schema content implicitly.

#### [type-refinement] Resolve the effective record

Every GraphType descriptor, including abstract BeadType and RelationshipType
descriptors, MUST publish the Record arm of BeadSchema as its bodySchema.
The refinement selects the discriminator and preserves all inherited
constraints. The open remainder in the selector admits the other fields
of that arm only. It does not open the described body or the arm itself.
Other Type descriptors may describe non-record values.

A concrete bead body MUST be a record. Inheritance follows declared
parents. Matching a record's fields alone establishes no ancestry.
Reject instantiation of an abstract type. Report supertypes nearest
parent first, excluding self.

A subtype MAY add declared properties to an open or closed parent.
A refinement MAY narrow values or make optional properties required.
It MUST preserve inherited requirements and access restrictions.
The service MUST resolve the parent chain and publish each concrete
type's effective record, including inherited properties, constraints,
requiredness, access, defaults and presentation roles. Validate the body
against this record once. Checking it again against a closed parent
would incorrectly reject the additions.

The concrete declaration controls extra keys. Without a rest declaration
the record is closed, even below a parent that admits arbitrary extras.
An explicit `...: any` admits arbitrary extras only where inherited
constraints permit it. Preserve inherited typed restrictions or reject
the refinement if preservation cannot be established.

For example, each subtype declares only its additions.

```lumen
type Station is Bead { label: string }
type Depot is Station { aisle: string, ...: any }
```

Station admits `{"label":"A"}` and rejects an extra key. Depot requires
both `label` and `aisle` and admits extra keys. A further subtype declared
as `type Bin is Depot { slot: integer }` requires all three fields and
rejects extra keys.

A reader unfamiliar with the concrete type MUST interpret it through
the nearest recognized ancestor if one exists. When editing through
that ancestor, preserve the actual type, authority and unfamiliar
properties. For example, a Station reader changing a Depot's label
must preserve its aisle and extras. Use a preserving edit or refuse
the write if a replacement would lose information. A partial read
does not authorize removal of omitted fields.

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

Every declared record property name and every direct selector MUST be a
[NameSegment](#namesegment). Match the exact string without URL decoding,
case conversion or path traversal. For example, `a.b` selects one key
even when `a` contains a property `b`. Reject invalid declarations before
activation. Never silently rename stored keys. This restriction does not
apply to dictionary entries, opaque JSON or undeclared extra keys in
open records. Core separately checks top-level ad hoc bead properties.
Member path components and `Set.on` still use LocalName.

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

<a id="markdown-projection"></a>
<a id="markdown-body-property"></a>

[Protocol §3.2](../../protocol.lumen.md#markdown-projection) encodes
the selected value using these roles, including
[verbatim body extraction](../../protocol.lumen.md#markdown-body-property).
[Show](../../protocol.lumen.md#s4-2) defines the default representation.

## Installed members

Installation binds a member to a local address. A callable advertises its signature. For an ordinary Call the signature determines the available formats.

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

An installed Operation can describe a specialized Protocol binding.
Reflect its complete declaration in the installed index and on point
reads subject to visibility. A descriptor alone grants neither access
nor a Call method. Resolve the exact installed member and trusted Core
authority before applying [specialized bindings](../../protocol.lumen.md#call-target-only).
For Core Invoke the reflected signature describes dispatch. Resolve
all argument constraints, defaults, sensitivity, result types, limits
and effect guarantees from the addressed operation. Never substitute
Invoke's signature or combine its guarantees with those of the target.

#### [operation-effect-markers] Declare guarantees explicitly

An operation marked `idempotent` has the same intended effect if repeated.
The independent `idempotency` field on the served Operation declares support
for [keyed retries](../../protocol.lumen.md#s5-8). True covers every valid
POST invocation of that binding, across all dispatched types. False declares
that keys are unsupported. Absence means unknown. A client requiring
protection must never fall back to an unkeyed Call. This applies equally
to transient operations and operations without a limits declaration.

A `safe: true` operation obeys [Protocol safety](../../protocol.lumen.md#s5-7),
including external effects and nested work. Lumen `readonly operation`
lowers to both `safe: true` and `idempotent: true`. Only explicit safety
permits [GET Call](../../protocol.lumen.md#s5-2) for compatible inputs.
Neither idempotence, support for retry keys, atomicity nor legacy cache
annotations establish safety. HTTP cache policy is independent of these
guarantees and of journaled outcomes. Reject `pure` on an RC8 Operation.
Never infer safety from a legacy `pure` marker alone.

An absent effect marker means unknown. Reject contradictory declarations. Parameter names MUST be distinct. An operation with a declared domain error reports it separately from its success schema.

#### [parameter-sensitivity] Declare sensitive operation inputs

On an operation input, `ParameterDeclaration.metadata.sensitive` is an
optional boolean. Reject a declaration with any other value, including
null. Reflect the Lumen parameter attribute `---sensitive: true` as
`"sensitive": true` in that parameter’s `metadata`. Preserve an explicit
false. The marker applies to the entire supplied argument, including
every array element. It leaves the type, default and requiredness intact.

True excludes the argument from URLs under [GET Call](../../protocol.lumen.md#s5-2).
False or absence adds no restriction and gives no assurance that a value
is safe to disclose. Never infer sensitivity from a parameter name.
This input rule changes neither operation safety nor the rules for
service metadata. It supplies no general confidentiality guarantee.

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

An omitted parameter list is empty. In an operation Signature, a declared
parameter is required when `required` is absent or true. Only
`required: false` permits omission without a default. This rule applies
to operation inputs. It does not change Core's [service metadata
binding](../core/wire.lumen.md#capabilities) for request or reply declarations.

Interpret older Signatures under their original contract. When migrating
from optional-by-default Signatures, materialize each missing `required`
as false before conversion. Preserve explicit Booleans. Never infer the
version from a missing key or reinterpret a frozen descriptor in place.

Bind the exact names in the Protocol arguments object,
including when the object is empty. Optionality allows omission. Only
the schema can admit an explicit null. Reject duplicate names, unknown
arguments and required inputs still absent after defaulting as specified by
[Protocol §5](../../protocol.lumen.md#s5-3).

An absent success schema describes a void result. An absent failure
schema declares no domain failure. Neither excludes execution faults.
Preserve the return clause's own description and metadata independently
of success and failure. The `creates` flag is informational.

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

An Operation MUST NOT declare `requestFormat` or `responseFormat`.
The resolved input and success slots determine the available formats
independently. [Protocol §5](../../protocol.lumen.md#call-offers)
defines the offers and negotiation. Page is a delivery format and
does not change the logical success type.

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

#### [package-resolution] Preserve both publication and installed meaning

`PackageDefinition.packageAuthority` identifies the immutable document
with its authored requirements. `Package.packageAuthority` and the
`packageAuthority` of its members identify the installed meaning used
by MemberId. Bind that authority immutably to the definition and its
complete resolved imports. Different closures of the same publication
MUST have distinct installed authorities, even across scopes. An existing
authority that already identifies that exact definition and closure may
remain unchanged. A mount name or local ID cannot establish this identity.
The [publication URL rule](distribution.lumen.md#package-document-read-declarations-once)
does not require rewriting a published document for each installation.

Record each alias and its exact selected version, authority and transitive
bindings. Retain this evidence across remount, historical reads and
transfer. Replay the recorded selections. Never resolve a range again
to interpret an existing installation. Refuse an unresolved, incompatible
or conflicting selection atomically. A new compatible release alone
cannot change an installed meaning. This rule does not prescribe an
authority allocation algorithm or a serialization for resolution evidence.

#### [package-activation] Separate reading from execution

A service MAY archive or analyze a definition without activating it.
Do not advertise its operations as callable on that basis. Before activation
or replacement the service MUST establish trusted implementation support
for the exact resolved contract, including required behavior and effective
limits. Identical signatures or successful structural validation alone
are insufficient. If support cannot be established, refuse activation,
retain the previous executable binding and never dispatch to the candidate.
No particular trust mechanism is required.

Private implementation material, including the steps of a service-side
batch, is opaque by default. Discovery and invocation grant no right to
inspect it. Keep that material separate from the complete definition.
If an author publishes implementation text in the immutable document,
authorized definition reads MUST return it intact. Never silently redact
the definition to conceal implementation details.

#### [package-install] Resolve before publishing

1. Read the [distribution](distribution.lumen.md) and establish the
   publication authority. Reject conflicting explicit authorities. Bind each
   import alias to one specific Package resource satisfying its declared
   requirement. Preserve the selected revision when available. Verify
   the installed authority against the definition and resolved closure.
2. Index all member names before resolving references. Reject a duplicate
   across member kinds, a missing import or an ambiguous or unknown target.
   Resolve relative names in their defining package. Resolve value schemas,
   check refinements and validate each signature before exposing a member.
3. Check implementation support before activation as required above.
   Allocate an installed resource ID for each Operation and each GraphType,
   including abstract declarations. An ordinary Type MAY have an intrinsic
   projection. Include exactly the projected members in the binding map.
   Resolve every declaration through PackageDefinition whether projected
   or not. Synthesized projections obey the same identity and read rules
   as stored descriptors. Publish the Package,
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
and visibility rules for the definition.
A reader of any installed member MUST be able to read its complete
PackageDefinition, including the declarations of locally hidden members.

For example, a caller allowed to read A but denied the local binding of B
sees the same definition document as the administrator. Withhold the
entire Package from that caller. Neither the definition nor A discloses
B's private installed ID, handler availability or access policy. A caller
denied invocation of B still cannot invoke it.

Reading a definition grants no access to local bindings, installer
evidence, instances or execution.
A denied or unavailable read gives no license to use a namesake or an
unverified copy.

#### [package-reflection] Read the whole member

Use the installed member ID for a point read. Where offered,
[types](../../protocol.lumen.md#s4-6) includes only installed BeadType and RelationshipType descriptors
and [operations](../../protocol.lumen.md#s4-7) includes installed
operations, including those with specialized bindings. Apply visibility before enumeration. Include each visible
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
the pin. Verify the returned PackageDefinition and the association of
its publication authority and exact closure with the member's installed
authority. Use trusted evidence even when the local Package is hidden.
If evidence is missing, do not assume a match or infer equivalence from
the URI alone. Keep the independent Core recognition checks. Resolve `memberName` by its exact module segments in the
document. Resolve named value schemas there, without requiring a resource address for each one. Follow references into other packages only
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

<a id="cli-examples"></a>

See the [Core CLI examples](../core/core.lumen.md#cli-examples)
for single-target argument binding.
