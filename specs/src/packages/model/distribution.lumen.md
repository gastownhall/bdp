---
distribution: BDP
status: draft
implementation: partial
---

# Publishing a package

A reader starts at the publication authority's Markdown document. A human
can keep reading for examples and rationale. A reader can extract declarations from the initial YAML front matter
and explicitly referenced fragments. Activation also requires trusted
support for the normative behavior.
The [Lumen manifest](model.lumen.md) assembles the specification itself.
A package consumer needs no Lumen compiler.

## Publication layout

The publication authority points to the root Markdown document. A small
package can put all declarations and prose there. For example, the
[Model vocabulary](model.lumen.md) has only the unnamed
root module. For a larger package, publish one document per module.
A team may author one long literate source, aggregate many short sources
or generate the declarations from another language. Source boundaries
do not create namespaces.

| Published file | Contents |
| --- | --- |
| `tracking.package.md` | Package identity, imports, root declarations, includes and overview |
| `issue.md` | The `issue` module and its prose |
| `issue/dependency.md` | The nested `issue.dependency` module and its prose |
| `tracking.yaml` | Optional assembled contract for one-fetch readers |

For example, the following front matter belongs to the root document.

```yaml
package: tracking
version: 1.0.0
includes: [issue.md]
beadSchemas:
  Title: {type: string, minLength: 1}
```

The front matter in `issue.md` contributes to that same package.

```yaml
includes: [issue/dependency.md]
modules:
  issue:
    beadTypes:
      Issue:
        properties:
          title: {type: Title}
```

The nested file reopens the enclosing module explicitly. Its name alone
has no effect on binding.

```yaml
modules:
  issue:
    modules:
      dependency:
        operations:
          add:
            parameters:
              source: {type: ref, arguments: [{type: Issue}]}
              target: {type: ref, arguments: [{type: Issue}]}
```

A package may instead place structured declarations in a separate
`declarations.md` fragment and keep the overview in the root document.
File-per-declaration authoring does not require one fetch per declaration.

## A complete document

````markdown
---
package: tickets
version: 1.0.0
authority: "urn:example:tickets:1.0.0"
beadSchemas:
  Title:
    type: string
    minLength: 1
beadTypes:
  ticket:
    title: title
    properties:
      title:
        type: Title
      blocks:
        type: ref
        arguments: [{type: ticket}]
        optional: true
operations:
  rename:
    about: Change the title and return its new value.
    $metadata:
      extern.cli: {name: rename}
    parameters:
      ticket:
        type: ref
        arguments: [{type: ticket}]
      title:
        type: Title
        $metadata:
          extern.cli: {positional: 0}
    success:
      type: Title
---
# Tickets

A ticket can reference another ticket through `blocks`. Changing either title preserves the reference.
````

## Reading a package

### Requirements

#### [package-yaml] Preserve JSON values in YAML

Apply this profile to package Markdown front matter, included fragments,
assembled YAML and [Protocol Markdown](../../protocol.lumen.md#markdown-projection).
Readers MUST accept block and flow collections. Resolve implicit scalars
using YAML 1.2 Core, restricted to losslessly representable JSON values.
Preserve exact numbers, including integers beyond binary64 precision.
Reject lossy conversions and nonfinite numbers. Do not infer dates.
Reject explicit tags, anchors and aliases. At every depth require string
mapping keys and reject duplicate decoded keys before constructing a map.
For example, `a` and `"\u0061"` collide in one mapping. Collection
style never changes these rules.

Writers MUST quote strings and keys whose type or value would otherwise
change, including `"007"`, `"1.10"` and `"null"`. Also quote ambiguous
spellings such as `"no"` for interoperability with older readers.
Plain `color: red` is fine. On input, plain `no` is text, `007` is the
integer seven and `null` is distinct from the string `"null"`.
A reader with different implicit defaults MUST use the specified resolution.

#### [package-document] Read declarations once

Read the initial mapping between unindented `---` lines. Use string
keys and JSON values. Reject duplicate keys. No heading, link, example,
embedded fence or transclusion in the prose contributes a declaration.
The root is an unnamed module. Each module can declare the three mappings
below and a `modules` mapping of child names to modules. Any may be
omitted. Supply at least one declaration anywhere in the assembled tree.
The key names the declaration. Preserve declaration order for presentation
and bind by exact name.

| Mapping | Entry | Installation |
| --- | --- | --- |
| `beadSchemas` | Value schema | One RelationshipType descriptor per Relationship descendant, optional Type projection otherwise |
| `beadTypes` | BeadType declaration | One type descriptor |
| `operations` | Operation including its Signature | One callable descriptor |

Use `package` and `version` as the installed name and version.
Bind an immutable authority URI at installation if the document omits it.
A portable publication MUST supply its immutable authority explicitly.
Preserve an assigned authority when exporting the installed definition.
Identical source documents assigned different authorities remain distinct.

For new BDP-defined packages, the publication authority MUST be an
immutable URL under `https://github.com/gastownhall/bdp/` pointing to
the generated Markdown specification for that exact package version.
Verify the document, version and resolved closure before publishing.
A moving branch, repository root or authored Lumen input cannot identify
the publication. Preserve historical identities. This naming convention
grants no trust for [Core dispatch](model.lumen.md#core-recognition-verify-the-selected-installation-before-specialized-dispatch).

On any record, including bead bodies, write `title`, `body`, `show` and
`list` alongside `properties`. The first two contain property names and
the other two contain ordered name arrays. These keys never occupy the
property namespace. Preserve the distinction between omission and `[]`.
Apply [Markdown Projection](../../protocol.lumen.md#markdown-projection) to these selectors. Derive computed
supertypes after binding. Do not accept an author's computed chain.

#### [package-metadata] Keep annotations with their declaration

Use `$metadata` for an open mapping of annotations. Reserve that key at
declaration boundaries. A reader MUST preserve unknown annotations, including
nested arrays, objects and null values. Treat the contents as data.

- A member's `$metadata` becomes the representation's `metadata`.
- On a property, parameter or return clause, it becomes that descriptor's
  inline `metadata`. Keep `returns.$metadata` distinct from the success schema.
- On a reusable schema, retain it with the definition. References do not
  copy annotations into the referring declaration's own metadata.

Reserve `bdp.*` and `extern.bdp.*` for BDP and the exact key
`extern.cli` for the CLI hint mapping. Dots here belong to literal keys.
Before activation reject malformed or misplaced known annotations and
attempts to supply service-only values. Preserve unrecognized data without
granting it behavior. Never activate a contract whose required semantics
cannot be enforced. Other vendors may use independent keys, including
under `extern.`. These rules govern declaration annotations, not ordinary
body properties or keys nested in opaque vendor values.

| Key | Owner and validation |
| --- | --- |
| `bdp.create`, `bdp.update`, `bdp.delete` | Model resolves BeadType registrations and checks signature compatibility. Only the service publishes the effective local references under [write registration](model.lumen.md#package-write-registration-resolve-effective-registrations). |
| `extern.bdp.unique` | Model checks a Boolean on relationship declarations and applies [inherited policy](model.lumen.md#relationship-policy-validate-each-declaring-family-atomically). |
| `extern.cli` | Validate authored hints at their declaration sites against BDP CLI §6.1. Preserve that vocabulary and its precedence. |
| `bdp.cli.paths` | Only the service computes these paths on installed Operations under BDP CLI §6. Reject authored copies. They never change dispatch identity. |

An authoring tool that folds attributes such as `extern.cli.flag` into
`extern.cli` MUST detect competing assignments before folding. Reject a
collision in either order. Never merge annotations across declaration sites.

For example, this parameter is named `metadata` and carries an annotation
of its own. The caller supplies `arguments.metadata`. The CLI hint belongs
to the parameter descriptor and never becomes an argument.

```yaml
parameters:
  metadata:
    type: Metadata
    optional: true
    $metadata:
      extern.cli: {flag: meta}
```

#### [package-named-collections] Bind keys to declarations

Require each declared key in `properties` and each presentation selector
to satisfy [NameSegment](model.lumen.md#namesegment). Keep dictionary
keys literal, including keys containing slashes.

Use mappings for `properties`, `parameters`, `typeParameters` and tagged
union `arms`. Use ordered arrays for positional type arguments and
anonymous alternatives. A property or parameter is required unless
`optional: true`. When constructing the installed descriptors, materialize
each key as the corresponding property name, parameter name or arm tag.
In particular, the distribution's `operations.rename.parameters.title`
becomes a parameter named `title` in the installed Signature. Its metadata
stays on that parameter. Preserve a parameter’s `default` verbatim, including
explicit null, independently of `optional`. Apply the [default rule](model.lumen.md#parameterdeclaration)
when binding an invocation. The installed Signature still uses an ordered
array of declarations.

For each operation parameter, generators MUST emit an explicit
`required` Boolean in the Signature. Emit false for `optional: true`
and true for omitted or false `optional`. In reverse, emit `optional: true`
for `required: false` and omit `optional` for a required parameter. Resolve
omitted `required` under the [source Signature's contract](model.lumen.md#signature)
before converting. Neither a default nor a nullable type changes this mapping.

On a stored property, carry `default` verbatim into the corresponding
[record property](model.lumen.md#schema-values-check-the-declared-value).
An absent key declares no default. A present null is a literal. Keep
`optional` independent of this key. For example, this record requires
a stored integer priority even when creation omits it.

```yaml
properties:
  priority: {type: integer, default: 2}
  note: {type: any, optional: true, default: null}
  comment: {type: any, optional: true}
```

Its reflected record has the following shape.

```json
{
  "kind": "record",
  "properties": [
    {"name":"priority","type":{"kind":"scalar","of":"integer"},"required":true,"default":2},
    {"name":"note","type":{"kind":"any"},"required":false,"default":null},
    {"name":"comment","type":{"kind":"any"},"required":false}
  ]
}
```

#### [package-operation-limits] Operation limits declaration

An operation may declare one `limits` schema alongside `parameters` and
`success`. It describes allowed deployment restrictions, never their
installed values. Resolve an inline record or named schema using the same
module and import rules as other operation schemas. Require a closed
record with optional fields. Reject duplicate keys and unresolved names.
An author MUST NOT supply the installed `limitsFor` assertion.

In Lumen, place `---extern.bdp.limits: SearchLimits` on the operation.
Resolve that attribute's value as a type name at the declaration site and
lower it to `limits: {type: SearchLimits}`. This is a defined mapping for
that attribute only. Do not interpret arbitrary metadata as schema syntax.
The schema remains in the distribution. Do not copy it into Signature or
the installed descriptor.

For example, a hypothetical search operation permits a service to limit
the number of requested hits. The following is a distribution fragment.

```yaml
beadSchemas:
  SearchLimits:
    properties:
      maxHits: {type: integer, minimum: 1, optional: true}
operations:
  search:
    limits: {type: SearchLimits}
    parameters:
      hits: {type: integer, minimum: 1, maximum: 100}
    success: {type: array, items: {type: string}}
```

The operation's Requirements MUST define each field's units, allowed
restriction, behavior on omission and test against a bound request.
Restrictions apply together. They may narrow only explicitly variable
features and cannot change defaults, types, effects or mandatory guarantees.
Schema validation alone does not establish these rules.

For this example the full contract admits 1 through 100 hits inclusive.
On a verified installation, omitting `maxHits` or setting it to 100
leaves that range intact. A maximum of 99 admits 99 and refuses 100.
No setting lowers the minimum or cancels another restriction. Without
verified support, omission establishes nothing. A verified installation reporting
`limitsFor: 1.2.0` and `limits: {maxHits: 25}` for package version 1.2.0
accepts 25 and rejects 26. A value of 101 fits the field schema but
violates the contract. See [Operation limits](model.lumen.md#operation-limits).

#### [package-composition] Keep includes in the same namespace

For this draft, `includes` is an ordered list of relative document URLs.
Resolve against the containing document, read child Markdown front matter
by the same rule and merge declarations in depth-first order after the
containing document's entries. A fragment may contain module contents
and further includes only. Reject repeated documents, cycles and
unresolved includes. Merge reopened modules by name and reject duplicate
declarations across the assembled package.

An import introduces a separate package. The `imports` mapping associates
a local alias with a dependency requirement. Authors MAY specify a
compatible semantic version range or an exact version. Honor explicit
authority constraints. A range never makes two authorities interchangeable.
The installing scope resolves every requirement, including transitive
imports, to one exact selection per binding before activation. Preserve
the authored requirements in the definition and the exact selections
separately under [package installation](model.lumen.md#package-install-resolve-before-publishing).
No range syntax or additional transfer format is specified here.

Resolve names in
the current module and then enclosing modules. A qualified name such as
`issue.Issue` selects a declaration within a module or imported package.
Reject ambiguous qualifiers. Preserve that qualified spelling in source.
For installation, follow [member-path](model.lumen.md#member-path-derive-the-relative-member-name)
and [member-target](model.lumen.md#member-target-resolve-the-installed-address).

For example, an operation named `member` in module `module` has
`memberName` equal to `module/member`. The installed Package body may
contain the following binding fragment.

```json
{"members":{"module/member":{"id":"actions/42"}}}
```

The JSON Pointer `/members/module~1member` selects the address in this
body. Use the mapped ID `actions/42` regardless of the CLI mount.

#### [package-value-reference] Distinguish reuse from identity

Resolve `type: Title` to the local string schema in the example. Both title
positions must enforce its minimum length. The ticket parameter stays a
resource reference even though the ticket body has a known record schema.
An ordinary `core.ref` argument is advisory by default. For example,
`{type: core.ref, arguments: [{type: issue.Issue}], enforce: true}`
requires membership. Accept `enforce` only as a Boolean on an ordinary
reference. When true, resolve the single argument in its declaring context
to a BeadType before activation. Reject unresolved, non-bead or ambiguous
targets. Put its exact installed MemberId in the reflected `Ref.to`.
Reject a parallel distribution `to` field. For false or absent enforcement
omit `Ref.to` and preserve the authored argument in the definition.

Apply the [assignment check](model.lumen.md#relationship-occurrence-traverse-stored-references-once)
without adding scheduling or retirement constraints. [Relationship endpoints](model.lumen.md#relationship)
always require membership and cannot opt out. Keep the Link occurrence
distinct from its endpoint declarations.
Never interpret a type-shaped object inside metadata or a literal.

The Model vocabulary itself requires recursion. A record property in
BeadSchema can contain another BeadSchema. Retain the named reference and
check each finite child value. Blind expansion would never terminate.
Reject alias cycles that consume no input, such as A naming B and B naming
A. Reflect named applications with the [TypeRef arm](model.lumen.md#beadschema) and ordered schema arguments.

Use native schema positions throughout the package. A record without
`additionalProperties` is closed. Use `{type: any}` for arbitrary extra
values. Use a schema to constrain them, including in nested dictionaries.

```yaml
beadSchemas:
  Translations:
    properties: {}
    additionalProperties: {type: string}
```

The distribution spelling `{type: never}` accepts no value. Project
it to the JSON Schema Boolean `false`. Preserve named recursive references
instead of expanding them. Keep JSON Schema and OpenAPI as generated
artifacts. On import convert only the representable subset of Draft
2020-12, preserving sibling assertions and local reference semantics.
Reject unsupported keywords with their source paths.
Never fetch external content implicitly, embed an opaque `jsonSchema`
subtree or replace a constraint with Any. This rule concerns schema
positions. Preserve arbitrary vendor metadata and literal values.

A fixed tuple such as `[integer, bool, string]` has three required
positions. It accepts `[7, true, "x"]` and rejects `[true, 7, "x"]`.
The distribution stores the ordered schemas under `elements`.

```yaml
type: tuple
elements:
  - {type: integer}
  - {type: bool}
  - {type: string}
```

Reflect this as `kind: tuple` with an ordered array of at least two
BeadSchema values. Substitute type arguments position by position.
Project to JSON Schema 2020-12 and OpenAPI 3.1 using `type: array`,
ordered `prefixItems`, and `minItems` and `maxItems` both equal to the
position count. Import this exact form recursively. Reject unsupported
forms such as optional positions or an open tail instead of widening to
an array of alternatives. A single element type `[T]` describes a
homogeneous array. Tuple positions introduce no sequence or stream syntax.

#### [package-bundle] Preserve the assembled contract

A publisher MAY supply a YAML bundle alongside the Markdown root. Start
with the root mapping, resolve includes recursively and remove `includes`
at every step. Preserve declaration order, names, module boundaries,
metadata, constraints and imports. Do not inline imported packages.
The result MUST equal the assembled front matter. No prose, examples or
requirement headings enter the bundle. Link the bundle from the overview.

A divergent bundle is stale. Reject it as a substitute and use the
authoritative documents. A bundle alone cannot convey prose obligations.

## Writing and linking the reading edition

The recommended layout gives every published declaration an address.
For a simple alias, a heading and one sentence suffice. A constrained
scalar benefits from its bounds. A record or operation may deserve an
example, rationale and several requirements. A generator can split a
single source fence containing many declarations into separate sections.

For example, a reader can follow `[Issue](issue.md#issue)` or
`[add](issue/dependency.md#add)`. An author using wikilinks can write
`[[issue#Issue]]` or transclude `![[issue#Issue]]`. Emit ordinary relative
Markdown links for readers without a wikilink implementation.

### Requirements

#### [package-addresses] Give declarations stable headings

In the recommended layout the root document is `<package>.package.md`.
Use the module name as the file stem and enclosing modules as directories.
Give each declaration one ATX heading whose text is exactly its local
name. Put numbering, modifiers, generic parameters and explanatory text
outside the heading. Keep the document title and other headings distinct
from declaration anchors. Check anchors after the target renderer's
normalization. Report collisions before publishing instead of relying on
order-dependent numeric suffixes. File and heading conventions support
navigation and have no role in resolving types.

#### [package-requirements] Scope behavioral obligations by heading

Put behavioral requirements under a subordinate ATX heading named
`Requirements`. Give each requirement a child heading beginning with
a stable bracketed ID and a descriptive title. Preserve the ID across
title edits. Its enclosing section determines the scope, whether package,
module, conceptual group or declaration. A group's requirements apply
to all declarations in that group.

```markdown
## rename

Change the ticket title.

### Requirements

#### [rename-preserves-edges] Preserve ticket references

Changing a ticket title MUST preserve its `blocks` reference and all references to that ticket.
```

Keep structural constraints in the schema. Where supported, a `where`
constraint belongs in the structured contract as an executable expression
tree. A prose requirement may explain or supplement either. Readers
extracting only signatures and types need no prose parser. Conformance
also requires checking the applicable normative prose.

#### [package-authority] Resolve conflicts at the right boundary

Only the assembled front matter declares the machine-readable contract.
All fenced examples in the body, including YAML marked with a bang, are
informative. Removing every code fence MUST leave the contract unchanged.
This rule applies to published documents. Lumen source extraction happens
before publication.

| Conflict | Required behavior |
| --- | --- |
| Same qualified declaration name twice, even across kinds or includes | Reject the package. Never pick a winner by order. |
| Fenced illustration differs from a declaration | Use the front matter. A purported exact copy that disagrees is a documentation defect. |
| Normative prose contradicts a structured constraint | Report a specification defect. Neither silently overrides the other. |

A generator emitting exact declaration copies MUST check them against
the structured declarations before publication. Partial, simplified and
deliberately invalid examples are allowed. Hand-authored examples may be
linted separately. Example checking is never a condition of extraction.

## Reading the published Model example

The root module defines the language used to describe installed packages.
The [example](model.lumen.md) therefore declares Operation
as a bead type and defines no callable operations of its own. In particular,
`Signature.parameters` describes the ordered array a client sees at runtime.
An author declares those parameters by name.

| Example form | Meaning |
| --- | --- |
| `type` | Built-in or named type in scope |
| `properties` | Record fields, required unless marked optional |
| `additionalProperties` | Schema for additional keys in an open record |
| `items` | Schema of each array element |
| `const` and `anyOf` | A literal and a choice of alternatives, respectively |
| `arms` | Tagged union keyed by the exact wire discriminator |
| `refines` | Immediate base schema expression, a named parent for graph types |
| `typeParameters` and `arguments` | Named formal parameters and ordered actual schema arguments |

The draft example retains source annotations in `$metadata`. Its validator
facets also appear directly on the affected schemas. For instance, the
local integer alias constrains a number to multiples of one. Tools can
check that constraint without understanding the source annotation.

## Sequence signatures

Write `seq<T>` as `type: sequence` and `stream<T>` as `type: stream`.
Lower `items` to `element` on the corresponding BeadSchema arm.
Derive the media offers from the signature at binding time.
For example, a transform can stream in both directions.

```yaml
operations:
  transform:
    parameters:
      strict: {type: bool}
      rows: {type: sequence, items: {type: integer}}
    success: {type: stream, items: {type: integer}}
```

A JSON Schema for the buffered form describes an array at the sequence
position for `seq<T>`. No buffered form exists for `stream<T>`. Generate a separate item schema for incremental readers.
Check the [signature rules](model.lumen.md#signature) before projection.

## Generated views

A JSON Schema emitter can reuse local definitions in its own `$defs`.
Generate required arrays from required properties, translate openness
to additionalProperties and preserve literal null using const. A named
value schema can become a schema reference. A resource reference instead
validates the ResourceRef shape and distinguishes intended types from explicit target constraints.

An OpenAPI emitter derives a POST from the installed operation address
and Protocol call binding. The required ticket and title go inside the
request's `arguments` object. The constrained result goes inside a success
outcome. The generated views alone cannot recover installation identity,
tool metadata or the meaning of a resource reference. Keep the package
as the source of reflection.
