---
package: model
version: 0.2.3
authority:
  scope: uri
  id: https://pkg.gastownhall.dev/model
  rev: 3cba332cfb16603cc965bd49fcd5eb4846c8948c
beadSchemas:
  LocalName:
    $metadata:
      jsonschema:
        pattern: ^[A-Za-z][A-Za-z0-9_-]*$
    pattern: ^[A-Za-z][A-Za-z0-9_-]*$
    type: string
  TypeRef:
    properties:
      authority:
        type: Authority
        optional: true
      type:
        type: PathString
  Markdown:
    type: string
  Content:
    properties: {}
  BeadSchema:
    arms:
      scalar:
        properties:
          of:
            anyOf:
            - const: string
            - const: number
            - const: integer
            - const: bool
            - const: bytes
          constraints:
            properties:
              minimum:
                type: number
                optional: true
              maximum:
                type: number
                optional: true
              exclusiveMinimum:
                type: number
                optional: true
              exclusiveMaximum:
                type: number
                optional: true
              multipleOf:
                type: number
                optional: true
              minLength:
                type: integer
                optional: true
              maxLength:
                type: integer
                optional: true
              pattern:
                type: string
                optional: true
              format:
                type: string
                optional: true
            optional: true
      any:
        properties: {}
      literal:
        properties:
          value:
            type: any
      record:
        properties:
          properties:
            type: array
            items:
              properties:
                name:
                  type: string
                type:
                  type: BeadSchema
                required:
                  type: bool
                access:
                  anyOf:
                  - const: computed
                  - const: readonly
                  optional: true
                about:
                  type: Markdown
                  optional: true
                metadata:
                  type: Metadata
                  optional: true
          open:
            type: bool
      d-u:
        properties:
          arms:
            type: array
            items:
              properties:
                tag:
                  type: string
                payload:
                  type: BeadSchema
                  optional: true
      union:
        properties:
          options:
            type: array
            items:
              type: BeadSchema
      array:
        properties:
          element:
            type: BeadSchema
          constraints:
            properties:
              minItems:
                type: integer
                optional: true
              maxItems:
                type: integer
                optional: true
              uniqueItems:
                type: bool
                optional: true
            optional: true
      set:
        properties:
          element:
            type: BeadSchema
          'on':
            type: array
            items:
              type: LocalName
            optional: true
      ref:
        properties:
          to:
            type: TypeRef
            optional: true
      json-type:
        properties:
          jsonSchema:
            type: JsonSchemaSource
          id:
            type: string
            optional: true
  JsonSchemaSource:
    arms:
      inline:
        properties:
          text:
            type: string
      url:
        properties:
          url:
            type: string
  Signature:
    properties:
      parameters:
        type: array
        items:
          type: ParameterDeclaration
        optional: true
      success:
        type: BeadSchema
        optional: true
      failure:
        type: BeadSchema
        optional: true
      returns:
        properties:
          about:
            type: Markdown
            optional: true
          metadata:
            type: Metadata
            optional: true
        optional: true
      creates:
        type: bool
        optional: true
  ParameterDeclaration:
    properties:
      name:
        type: string
      type:
        type: BeadSchema
      required:
        type: bool
        optional: true
      about:
        type: Markdown
        optional: true
      metadata:
        type: Metadata
        optional: true
  AbsoluteUri:
    $metadata:
      jsonschema:
        format: uri
    format: uri
    type: string
  BdpScope:
    type: AbsoluteUri
  Scope:
    $metadata:
      description: The decoder ring for every id — the namespace an `id` resolves in, and so how to read
        the `id`.
    anyOf:
    - type: 'null'
    - type: BdpScope
    - const: uri
  ResourceId:
    properties:
      scope:
        type: Scope
        optional: true
      id:
        type: string
      rev:
        type: Rev
        optional: true
  ResourceRef:
    type: ResourceId
  Rev:
    type: string
  Metadata:
    properties: {}
    additionalProperties:
      type: any
  Authority:
    type: ResourceRef
  integer:
    $metadata:
      jsonschema:
        type: integer
    multipleOf: 1
    type: number
  PathString:
    type: string
  SemVer:
    type: string
  Duration:
    $metadata:
      description: A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.
      jsonschema:
        format: duration
    format: duration
    type: string
  TransferFormat:
    anyOf:
    - const: json
    - const: jsonl
    - const: sse
  LocalNode:
    typeParameters:
      E: {}
    arms:
      literal:
        properties:
          value:
            type: any
      field:
        properties:
          path:
            type: array
            items:
              type: string
      has:
        properties:
          path:
            type: array
            items:
              type: string
      isType:
        properties:
          type:
            type: TypeRef
          match:
            anyOf:
            - const: exact
            - const: is-a
      compare:
        properties:
          op:
            anyOf:
            - const: eq
            - const: ne
            - const: lt
            - const: le
            - const: gt
            - const: ge
          left:
            type: E
          right:
            type: E
      all:
        properties:
          of:
            type: array
            items:
              type: E
      any:
        properties:
          of:
            type: array
            items:
              type: E
      not:
        properties:
          expr:
            type: E
  BeadExpression:
    type: LocalNode
    arguments:
    - type: BeadExpression
  Traversal:
    typeParameters:
      E: {}
    arms:
      via:
        properties:
          edge:
            type: TypeRef
          direction:
            anyOf:
            - const: out
            - const: in
          where:
            type: E
            optional: true
  GraphExpression:
    anyOf:
    - type: LocalNode
      arguments:
      - type: GraphExpression
    - type: Traversal
      arguments:
      - type: GraphExpression
beadTypes:
  Bead:
    properties: {}
  BeadType:
    refines: PackageMember
    properties:
      refines:
        type: TypeRef
        optional: true
      abstract:
        type: bool
        optional: true
      bodySchema:
        type: BeadSchema
      titleProperty:
        type: LocalName
        optional: true
      bodyProperty:
        type: LocalName
        optional: true
      supertypes:
        type: array
        items:
          type: TypeRef
        access: computed
  PackageMember:
    refines: Bead
    properties:
      packageAuthority:
        type: Authority
        optional: true
      memberName:
        type: PathString
      about:
        type: Markdown
        optional: true
  Operation:
    refines: PackageMember
    properties:
      signature:
        type: Signature
      responseFormat:
        type: array
        items:
          type: TransferFormat
        optional: true
        $metadata:
          description: Success encodings in preference order. Defaults to JSON.
          jsonschema:
            minItems: 1
            uniqueItems: true
        minItems: 1
        uniqueItems: true
      limitsFor:
        type: SemVer
        optional: true
      limits:
        anyOf:
        - properties: {}
          additionalProperties:
            type: any
        - type: 'null'
        optional: true
      pure:
        type: bool
        optional: true
      safe:
        type: bool
        optional: true
      idempotent:
        type: bool
        optional: true
      idempotency:
        type: bool
        optional: true
      atomic:
        type: bool
        optional: true
  Package:
    refines: Bead
    properties:
      name:
        type: LocalName
      version:
        type: SemVer
      packageAuthority:
        type: Authority
      imports:
        properties: {}
        additionalProperties:
          type: ResourceRef
      members:
        properties: {}
        additionalProperties:
          properties:
            id:
              type: string
---

# Model

[Shared values](#shared-values) · [Expressions](#expressions-over-beads-and-graphs) · [Distribution](#publishing-a-package)

Model defines beads, types, operation signatures and installed packages. It includes
shared values and expression trees in the root namespace. A published
package can be read without a Lumen implementation. Start with the
[distribution example](#publishing-a-package) to see what a publisher sends.

The declaration of a type, operation or installed member can be read
without the application data operations.

A type describes a resource body. An operation describes an invocation.
For a service supporting this model the two discovery reads specialize
their bodies to BeadType and Operation respectively. Neither changes the
HTTP envelope.

## Identity

Names are resolved relative to the installed authority.

### LocalName

A single name segment matching `^[A-Za-z][A-Za-z0-9_-]*$`.

```lumen
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

### TypeRef

A type path resolved relative to its defining authority.

```lumen
type TypeRef {
  authority?: Authority
  type:       PathString
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `authority` | [`Authority`](#authority) | Optional |
| `type` | [`PathString`](#pathstring) | Required |

### Markdown

A string containing Markdown prose.

```lumen
type Markdown is string
```

### Requirements

#### [type-identity] Use the authority and path together

A reader MUST NOT infer type equality from matching unqualified names in different authorities. A reference to a type retains its authority when the enclosing declaration moves.

## Type descriptions

A Bead has an open record body. Its descriptor is itself a Bead. BeadType describes these records.

### Bead

The root of the bead type hierarchy.

```lumen
type Bead {}
```

### Content

The base description for content resources.

```lumen
type Content {}
```

### BeadType

A descriptor for a bead body, its ancestry and its presentation.

```lumen
type BeadType is PackageMember {
  refines?:       TypeRef
  abstract?:      bool
  bodySchema:     BeadSchema
  titleProperty?: LocalName
  bodyProperty?:  LocalName
  computed supertypes: [ TypeRef ]
}
```

**Fields**

| Name | Type | Presence | Access |
| --- | --- | --- | --- |
| `refines` | [`TypeRef`](#typeref) | Optional | — |
| `abstract` | `bool` | Optional | — |
| `bodySchema` | [`BeadSchema`](#beadschema) | Required | — |
| `titleProperty` | [`LocalName`](#localname) | Optional | — |
| `bodyProperty` | [`LocalName`](#localname) | Optional | — |
| `supertypes` | `[TypeRef]` ([TypeRef](#typeref)) | Required | computed |

### BeadSchema

The recursive language of value descriptions.

```lumen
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
                              about?: Markdown, metadata?: Metadata } ], open: bool }
    DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
    Union   { options: [ BeadSchema ] }
    Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
    Set     { element: BeadSchema, on?: [ LocalName ] }
    Ref     { to?: TypeRef }
    JsonType { jsonSchema: JsonSchemaSource, id?: string }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `scalar` | `{ of: "string" \| "number" \| "integer" \| "bool" \| "bytes", constraints?: { minimum?: number, maximum?: number, exclusiveMinimum?: number, exclusiveMaximum?: number, multipleOf?: number, minLength?: integer, maxLength?: integer, pattern?: string, format?: string } }` ([integer](#integer)) |
| `any` | `{}` |
| `literal` | `{ value: any }` |
| `record` | `{ properties: [{ name: string, type: BeadSchema, required: bool, access?: "computed" \| "readonly", about?: Markdown, metadata?: Metadata }], open: bool }` ([BeadSchema](#beadschema), [Markdown](#markdown), [Metadata](#metadata)) |
| `d-u` | `{ arms: [{ tag: string, payload?: BeadSchema }] }` ([BeadSchema](#beadschema)) |
| `union` | `{ options: [BeadSchema] }` ([BeadSchema](#beadschema)) |
| `array` | `{ element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }` ([BeadSchema](#beadschema), [integer](#integer)) |
| `set` | `{ element: BeadSchema, on?: [LocalName] }` ([BeadSchema](#beadschema), [LocalName](#localname)) |
| `ref` | `{ to?: TypeRef }` ([TypeRef](#typeref)) |
| `json-type` | `{ jsonSchema: JsonSchemaSource, id?: string }` ([JsonSchemaSource](#jsonschemasource)) |

### JsonSchemaSource

An inline schema or a URL identifying one.

```lumen
type JsonSchemaSource is union {
    Inline { text: string }
    Url    { url: string }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `inline` | `{ text: string }` ([text](stdlib.package.md#text)) |
| `url` | `{ url: string }` |

### Requirements

#### [type-ancestry] Report the declared ancestry

A service MUST resolve the parent at definition time, reject cycles and report the ancestor chain in `supertypes`. Membership follows these references, never a path-prefix test.

#### [bead-schema-wire-form] Preserve schema structure

A descriptor MUST carry the declared BeadSchema arm, including constraints, element schemas, property access and requiredness. A `Ref` without `to` requires only reference shape. A source `ref<T>` documents intent. Only an explicit target constraint may populate `Ref.to`. The JSON Schema projection is a separate artifact.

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
| `set` | An array with distinct elements, or distinct tuples of the named required element properties when `on` is supplied |
| `ref` | A ResourceRef. A target constrains the referenced resource's type. Checking its identity shape alone cannot establish membership. |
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
supertypes nearest parent first, excluding self. A relationship specializes
this same descriptor with the [Core endpoint rules](core.package.md).

#### [type-presentation] Identify the title and primary text

The optional title and body selectors name distinct, direct textual
properties of the effective record. Inherit each omitted selector from
the parent. Reject an invalid selection at installation. A client can use
the title in a list and the body in a detail view. An absent selected
value contributes no text. These hints neither grant access nor remove
any property from the JSON representation.

## Installed members

Installation binds a member to a local address. A callable advertises its signature and supported result formats.

### PackageMember

The identity and documentation common to installed members.

```lumen
type PackageMember is Bead {
  packageAuthority?: Authority
  memberName:        PathString
  about?:            Markdown
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `packageAuthority` | [`Authority`](#authority) | Optional |
| `memberName` | [`PathString`](#pathstring) | Required |
| `about` | [`Markdown`](#markdown) | Optional |

### Operation

The signature and guarantees of a callable resource.

```lumen
type Operation is PackageMember {
  signature:       Signature
  ---jsonschema: { minItems: 1, uniqueItems: true }
  ---: Success encodings in preference order. Defaults to JSON.
  responseFormat?: [TransferFormat]
  limitsFor?:      SemVer
  limits?:         { ...: any } | null
  pure?:           bool
  safe?:           bool
  idempotent?:     bool
  idempotency?:    bool
  atomic?:         bool
}
```

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `signature` | [`Signature`](#signature) | Required | — |
| `responseFormat` | `[TransferFormat]` ([TransferFormat](#transferformat)) | Optional | Success encodings in preference order. Defaults to JSON. |
| `limitsFor` | [`SemVer`](#semver) | Optional | — |
| `limits` | `{ ...: any } \| null` | Optional | — |
| `pure` | `bool` | Optional | — |
| `safe` | `bool` | Optional | — |
| `idempotent` | `bool` | Optional | — |
| `idempotency` | `bool` | Optional | — |
| `atomic` | `bool` | Optional | — |

### Signature

The input declarations, possible results and return annotations.

```lumen
type Signature {
  parameters?: [ ParameterDeclaration ]
  success?:    BeadSchema
  failure?:    BeadSchema
  returns?:    { about?: Markdown, metadata?: Metadata }
  creates?:    bool
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `parameters` | `[ParameterDeclaration]` ([ParameterDeclaration](#parameterdeclaration)) | Optional |
| `success` | [`BeadSchema`](#beadschema) | Optional |
| `failure` | [`BeadSchema`](#beadschema) | Optional |
| `returns` | `{ about?: Markdown, metadata?: Metadata }` ([Markdown](#markdown), [Metadata](#metadata)) | Optional |
| `creates` | `bool` | Optional |

### ParameterDeclaration

One named input, including its schema and presence rule.

```lumen
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  required?: bool,
  about?:    Markdown,
  metadata?: Metadata
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `name` | `string` | Required |
| `type` | [`BeadSchema`](#beadschema) | Required |
| `required` | `bool` | Optional |
| `about` | [`Markdown`](#markdown) | Optional |
| `metadata` | [`Metadata`](#metadata) | Optional |

### Requirements

#### [member-address] Preserve installed identity

Every served installed descriptor MUST include the effective
`body.packageAuthority` and `body.memberName` on both point reads and
discovery. If the author omitted the authority, supply it from the defining
installation. A local binding can change the address without renaming the member.
A package can use a hierarchical path such as `issue/bug`. Only the
explicit parent establishes refinement.

#### [operation-is-resource] Expose each callable signature

Every callable, including a transient operation, MUST have a readable `rep<Operation>` at its own ID while callable. A client may invoke a known address directly.

#### [operation-effect-markers] Declare guarantees explicitly

An operation marked `idempotent` has the same intended effect if repeated.
The independent `idempotency` field on the served Operation declares support
for [keyed retries](protocol.lumen.md#s5-8). True covers every valid
invocation of that binding, across all dispatched types. False declares
that keys are unsupported. Absence means unknown. A client requiring
protection must never fall back to an unkeyed Call. This applies equally
to transient operations and operations without a limits declaration.

An absent effect marker means unknown. Pure implies safe. Reject contradictory declarations. Parameter names MUST be distinct. An operation with a declared domain error reports it separately from its success schema.

#### [signature-binding] Bind a call by name

An omitted parameter list is empty. A parameter is optional unless
`required` is true. Bind the exact names in the Protocol arguments object,
including when the object is empty. Optionality allows omission. Only
the schema can admit an explicit null. Reject duplicate names, unknown
arguments and missing required inputs as specified by
[Protocol §5](protocol.lumen.md#s5-3).

An absent success schema describes a void result. An absent failure
schema declares no domain failure. Neither excludes execution faults.
Preserve the return clause's own description and metadata independently
of success and failure. The informational `creates` flag changes no
HTTP status. A declared `responseFormat` list MUST be nonempty and duplicate
free. Only an array success permits JSONL or SSE. Its element schema
describes one item even when that item is itself an array.

In Lumen, `---extern.bdp.responseFormat: [json, jsonl]` declares the ordered
formats on an operation. Preserve the order in distribution and reflection.
Omission means `[json]`.

## Operation limits

A package describes what an operation can do. An installation can restrict
that behavior only where the package explicitly permits it. The package
declares the schema once. The installed Operation supplies the effective
values. Neither changes the Signature.

### Requirements

#### [operation-limits-install] Bind restrictions to the defining contract

Resolve the [limits declaration](#package-operation-limits-operation-limits-declaration)
against the defining package at installation and replacement. If declared,
the installer MUST set `body.limitsFor` to that package's exact version,
including any prerelease and build identifiers. This field asserts that the
service implements the limits rules for this member. A service that cannot
honor them MUST refuse the installation. If undeclared, or for a transient
operation without an installation, omit both `limitsFor` and `limits`.

An installation MUST bind its effective `packageAuthority`, including scope
and any pin, exact version and relative `memberName` to one immutable resolved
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

Return the same whole representation on point GET/show, in operations
discovery when offered, and through reflection for the same scope, caller
and installed revision. Preserve omission versus null. No separate
operation limits catalog is required in `sys/capabilities`.

A client can rely on the assertion only from a successful, current,
unprojected whole read from the addressed service. Verify the defining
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
Only advertise limits
that can be checked before dispatch. Execution faults, live quotas and
dynamic resource exhaustion follow Protocol independently. Never relax a
guard, retry through a fallback or change an existing replay outcome.

### Conformance cases

Use an operation with one optional restriction and two services that assign
it the same local ID. Run each whole-read case through point GET and through
discovery when offered. Compare the same revision and caller context.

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

### Package

The installed bindings for one package version.

```lumen
type Package is Bead {
  name: LocalName
  version: SemVer
  packageAuthority: Authority
  imports: { ...: ResourceRef }
  members: { ...: { id: string } }
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `name` | [`LocalName`](#localname) | Required |
| `version` | [`SemVer`](#semver) | Required |
| `packageAuthority` | [`Authority`](#authority) | Required |
| `imports` | `{ ...: ResourceRef }` ([ResourceRef](#resourceref)) | Required |
| `members` | `{ ...: { id: string } }` | Required |

### Requirements

#### [package-install] Resolve before publishing

1. Read the [distribution](#publishing-a-package) and establish the
   package authority. Reject conflicting explicit authorities. Bind each
   import alias to one specific Package resource satisfying its declared
   requirement. Preserve the selected revision when available.
2. Index all member names before resolving references. Reject a duplicate
   across member kinds, a missing import or an ambiguous or unknown target.
   Resolve relative names in their defining package. Resolve value schemas,
   check refinements and validate each signature before exposing a member.
3. Allocate an installed resource ID per member. Publish the Package and
   its complete set of bindings together. An unsuccessful installation
   MUST leave the previous installation visible and unchanged.

The keys of `imports` are local aliases. A pinned import selects the
Package revision used to resolve declarations. Imported members remain
in their own package. A pin never selects executable code for a call.

The keys of `members` are exact member names, including any slash.
Each value MUST contain only the full local `id` in the installing scope.
Reject `scope` and `rev`, even when they describe the current installation.
Reading an older Package revision recovers the addresses recorded then.
It neither pins the referenced descriptors nor restores past behavior.
[Call](protocol.lumen.md#s5-2) always targets the current operation
at the supplied local ID. A retired permanent ID stays retired.

## Reflection

### Requirements

#### [package-visibility] Protect the complete binding map

Installation grants no read or invocation rights. Before returning any
Package revision, check whether the caller may see every binding in it,
including import and member identities. If any binding is hidden, the
service MUST withhold the whole Package from that caller. Apply
[Protocol authorization](protocol.lumen.md#s3-8) to point reads
and omit the Package from enumeration. Never remove entries from the
stored map or return a partial map. Independently visible members remain
readable and discoverable where offered.

#### [package-reflection] Read the whole member

Use the installed member ID for a point read. Where offered,
[types](protocol.lumen.md#s4-6) includes relationship descriptors
and [operations](protocol.lumen.md#s4-7) includes installed
callables. Apply visibility before enumeration. Include each visible
installed ID once in its collection. Transient operations remain
individually readable while callable and stay out of both collections.

Return the whole representation. Preserve the effective member identity,
body, descriptions, property and parameter order, return metadata,
unknown tool annotations and the representation's own metadata separately.
The package authority identifies the defining package. The envelope
authority describes the descriptor's own type. Neither is the call target.
Use the operation's installed ID for invocation.

### Acceptance examples

- Install `ticket` and `rename` at unrelated IDs. Reading the binding
  for `rename` and finding it by operation discovery yield the same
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
[Core write signatures](core.package.md#writes) for every bead type.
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
Core operation by parameter name, requiredness, schema, success and
failure schemas and effective ordered result formats. Resolve aliases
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
| Clear qualification | Send explicit `authority: null`. A supplied authority reference may carry a revision. A missing flag must never synthesize null. |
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

Scope defaults and limits remain open with [Core](core.package.md).
This draft adds no installation route.

# Shared values

These declarations enter the root namespace through the manifest.
Installed descriptions use authorities, identities and metadata. They
also name reply formats and versions. These values can be defined before
any operations for managing resources are available.

## Scopes and identifiers

### AbsoluteUri

A URI with a scheme.

```lumen
---jsonschema: { format: "uri" }
type AbsoluteUri is string
```

### BdpScope

An absolute URI identifying a BDP scope.

```lumen
type BdpScope is AbsoluteUri
```

### Scope

The context that determines how to interpret an ID.

```lumen
---
about: The decoder ring for every id — the namespace an `id` resolves in, and so how to read the `id`.
---
type Scope is
    null
  | BdpScope
  | "uri"
```

**Alternatives**

| Value |
| --- |
| `null` |
| [`BdpScope`](#bdpscope) |
| `"uri"` |

### ResourceId

A resource identifier with optional scope and revision.

```lumen
type ResourceId {
  scope?: Scope
  id:     string
  rev?:   Rev
}
```

**Fields**

| Name | Type | Presence |
| --- | --- | --- |
| `scope` | [`Scope`](#scope) | Optional |
| `id` | `string` | Required |
| `rev` | [`Rev`](#rev) | Optional |

## References and representations

### ResourceRef

A reference expressed as a ResourceId.

```lumen
type ResourceRef is ResourceId
```

## State and revisions

### Rev

An opaque revision string.

```lumen
type Rev is string
```

## Tool annotations

### Metadata

An open record of annotations with JSON values.

```lumen
type Metadata { ...: any }
```

## Authorities and numbers

### Authority

A resource reference identifying a defining authority.

```lumen
type Authority is ResourceRef
```

### integer

A number with no fractional part.

```lumen
---jsonschema: { type: "integer" }
type integer is number
```

## Paths

### PathString

A string representing a path.

```lumen
type PathString is string
```

## Versions

### SemVer

A semantic version string.

```lumen
type SemVer is string
```

## Time spans

Use a duration for a gate timeout or a purge age. A client MAY accept
a spelling such as `--days 30`. Send only ISO 8601 text on the wire.

### Duration

An ISO 8601 duration with uppercase designators, such as `PT15M`.

```lumen
---: A time span as an ISO 8601 duration, such as `P30D` or `PT15M`.
---jsonschema: { format: "duration" }
type Duration is string
```

### Requirements

#### [duration-iso8601] A `Duration` is ISO 8601 with uppercase designators

A `Duration` is an ISO 8601 duration in the grammar of RFC 3339 Appendix A, with uppercase
designators (`P30D`, `PT15M`, `P1DT12H`).

## Reply formats

### TransferFormat

One of `json`, `jsonl` or `sse`.

```lumen
type TransferFormat is "json" | "jsonl" | "sse"
```

**Alternatives**

| Value |
| --- |
| `"json"` |
| `"jsonl"` |
| `"sse"` |

# Expressions over beads and graphs

A check on one bead can travel with its schema and run offline. A check
that follows an edge needs a graph and a visibility context. The distinction
is present in the type of the tree, even underneath a negation.

This is a proposed lowering target. The nodes are ordinary data. No
Lumen syntax, source spans, executable functions or source parser are
required at the receiver. The existing Core filter and stdlib query
encodings retain their own contracts.

## One vocabulary, two recursion boundaries

The parameter names the expression family allowed in **every** child
position. A field path is a nonempty list of exact property names relative
to the current bead body. A literal wraps a JSON value so an object with a
`kind` property cannot accidentally be executed.

### LocalNode

The operators available without traversing an edge.

```lumen
type LocalNode<E> is union {
  literal { value: any }
  field { path: [string] }
  has { path: [string] }
  isType { type: TypeRef, match: "exact" | "is-a" }
  compare { op: "eq" | "ne" | "lt" | "le" | "gt" | "ge", left: E, right: E }
  all { of: [E] }
  any { of: [E] }
  not { expr: E }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `literal` | `{ value: any }` |
| `field` | `{ path: [string] }` |
| `has` | `{ path: [string] }` |
| `isType` | `{ type: TypeRef, match: "exact" \| "is-a" }` ([TypeRef](#typeref)) |
| `compare` | `{ op: "eq" \| "ne" \| "lt" \| "le" \| "gt" \| "ge", left: E, right: E }` |
| `all` | `{ of: [E] }` |
| `any` | `{ of: [E] }` |
| `not` | `{ expr: E }` |

### BeadExpression

An expression restricted to one bead.

```lumen
type BeadExpression is LocalNode<BeadExpression>
```

A graph predicate can mix local tests with traversal at any depth.
The alternatives share a single internal `kind` tag. There is no
additional wrapper around a local node in a graph.

### Traversal

A step to a neighbor along a relationship.

```lumen
type Traversal<E> is union {
  via { edge: TypeRef, direction: "out" | "in", where?: E }
}
```

**Alternatives**

| Kind | Payload |
| --- | --- |
| `via` | `{ edge: TypeRef, direction: "out" \| "in", where?: E }` ([TypeRef](#typeref)) |

### GraphExpression

An expression that permits traversal in child positions.

```lumen
type GraphExpression is LocalNode<GraphExpression> | Traversal<GraphExpression>
```

**Alternatives**

| Value |
| --- |
| `LocalNode<GraphExpression>` ([LocalNode](#localnode), [GraphExpression](#graphexpression)) |
| `Traversal<GraphExpression>` ([Traversal](#traversal), [GraphExpression](#graphexpression)) |

## Evaluation

### Requirements

#### [expression-check] Check before evaluating

Check every branch, including unreachable branches, against the root
body schema. Reject an unknown node, invalid path, incompatible operands
or a nonboolean predicate root. A path through an optional property is
legal. A type guard may narrow the input to later conjuncts. Resolve type
tests against declared ancestry. Equality uses JSON value equality.
Ordering accepts numbers with numbers or strings with strings in Unicode
scalar order. Never coerce values to the host's truth or numeric conventions.

#### [expression-presence] Preserve missing values

A missing path yields absence, distinct from JSON null. A present null
passes `has`. A comparison with either operand absent yields false,
including `ne`. Negation complements the resulting boolean. This draft
extends the keyed query rule to two field operands for review.

| Body | has owner | owner ne "a" | not (owner eq "a") |
| --- | --- | --- | --- |
| `{}` | false | false | true |
| `{"owner":null}` | true | true | true |
| `{"owner":"b"}` | true | true | true |

Evaluate `all` and `any` left to right, stopping on the first decisive
answer. Empty `all` is true and empty `any` is false. Reject unsupported
lowerings rather than replacing a condition with a weaker one.

#### [expression-traversal] Change the current bead for one step

Resolve the relationship type before evaluating. Outgoing traversal starts
at the source and incoming traversal at the target. Check `where` against
the far endpoint type. A traversal holds if at least one visible edge
reaches a visible bead that satisfies the predicate, which defaults to
true. Evaluate against one read snapshot. No visible neighbor means false.
An evaluation failure or exhausted budget MUST NOT become a negative match.

## Lowering witnesses

For `priority < limit` both operands are expressions. A producer can
emit this same JSON tree in either family.

```json
{"kind":"compare","op":"lt","left":{"kind":"field","path":["priority"]},"right":{"kind":"field","path":["limit"]}}
```

A bead with no outgoing blocker whose owner is present satisfies the
following graph predicate. Reject this tree as a BeadExpression even
though the root is a local operator.

```json
{"kind":"not","expr":{"kind":"via","edge":{"type":"blocks"},"direction":"out","where":{"kind":"has","path":["owner"]}}}
```

A legacy query adapter must account for the old root-relative paths and
the `cond` wrapper. Field-to-field comparison has no general equivalent
in the old field-to-literal leaf. Pattern matching, collection operations
and the complete set of lowering rules remain open.

# Publishing a package

A reader starts at the package authority's Markdown document. A human
can keep reading for examples and rationale. An installer needs only the
initial YAML front matter and any explicitly referenced declarations.
The [Lumen manifest](#model) assembles the specification itself.
A package consumer needs no Lumen compiler.

## Publication layout

The package authority points to the root Markdown document. A small
package can put all declarations and prose there. For example, the
[Model vocabulary](#model) has only the unnamed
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
authority: {scope: uri, id: "urn:example:tickets"}
beadSchemas:
  Title:
    type: string
    minLength: 1
beadTypes:
  ticket:
    properties:
      title:
        type: Title
relationshipTypes:
  blocks:
    source: ticket
    target: ticket
operations:
  rename:
    about: Change the title and return its new value.
    $metadata:
      extern.cli: {command: rename}
    parameters:
      ticket:
        type: ref
        arguments: [{type: ticket}]
      title:
        type: Title
        $metadata:
          extern.cli: {positional: 1}
    success:
      type: Title
---
# Tickets

A ticket can block another ticket. Renaming either preserves the edge.
````

## Reading a package

### Requirements

#### [package-document] Read declarations once

Read the initial mapping between unindented `---` lines. Use string
keys and JSON values. Reject duplicate keys. No heading, link, example,
embedded fence or transclusion in the prose contributes a declaration.
The root is an unnamed module. Each module can declare the four mappings
below and a `modules` mapping of child names to modules. Any may be
omitted. Supply at least one declaration anywhere in the assembled tree.
The key names the declaration. Preserve declaration order for presentation
and bind by exact name.

| Mapping | Entry | Installation |
| --- | --- | --- |
| `beadSchemas` | Value schema | Resolve by name |
| `beadTypes` | BeadType declaration | One type descriptor |
| `relationshipTypes` | BeadType with Core endpoint and integrity declarations | One specialized type descriptor |
| `operations` | Operation including its Signature | One callable descriptor |

Use `package` and `version` as the installed name and version.
Bind `authority` at installation if the document omits it. Derive computed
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

Use mappings for `properties`, `parameters`, `typeParameters` and tagged
union `arms`. Use ordered arrays for positional type arguments and
anonymous alternatives. A property or parameter is required unless
`optional: true`. When constructing the installed descriptors, materialize
each key as the corresponding property name, parameter name or arm tag.
In particular, the distribution's `operations.rename.parameters.title`
becomes a parameter named `title` in the installed Signature. Its metadata
stays on that parameter. The installed Signature still uses an ordered
array of declarations.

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

For this example the full contract admits 1 through 100 hits. A present
`maxHits` must be less than 100. A verified installation reporting
`limitsFor: 1.2.0` and `limits: {maxHits: 25}` for package version 1.2.0
accepts 25 and rejects 26. A value of 101 fits the field schema but
violates the contract. See [Operation limits](#operation-limits).

#### [package-composition] Keep includes in the same namespace

For this draft, `includes` is an ordered list of relative document URLs.
Resolve against the containing document, read child Markdown front matter
by the same rule and merge declarations in depth-first order after the
containing document's entries. A fragment may contain module contents
and further includes only. Reject repeated documents, cycles and
unresolved includes. Merge reopened modules by name and reject duplicate
declarations across the assembled package.

An import introduces a separate package. The proposed `imports` mapping
binds a local alias to an authority and exact version. Resolve names in
the current module and then enclosing modules. A qualified name such as
`issue.Issue` selects a declaration within a module or imported package.
Reject ambiguous qualifiers. The installed path spelling of nested members
remains open.

#### [package-value-reference] Distinguish reuse from identity

Resolve `type: Title` to the local string schema in the example. Both title
positions must enforce its minimum length. The ticket parameter stays a
resource reference even though the ticket body has a known record schema.
Its type argument documents intent. Do not synthesize a `Ref.to` constraint
from that argument. A separately declared enforced target requires a
membership check.
Never interpret a type-shaped object inside metadata or a literal.

The Model vocabulary itself requires recursion. A record property in
BeadSchema can contain another BeadSchema. Retain the named reference and
check each finite child value. Blind expansion would never terminate.
Reject alias cycles that consume no input, such as A naming B and B naming
A. The installed representation of recursive definitions and the generic
specialization rules remain open.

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

#### [rename-preserves-edges] Preserve relationships

Renaming a ticket MUST preserve all its incident relationships.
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
The [example](#model) therefore declares Operation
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
| `refines` | Parent bead type |
| `typeParameters` and `arguments` | Named formal parameters and ordered actual schema arguments |

The draft example retains source annotations in `$metadata`. Its validator
facets also appear directly on the affected schemas. For instance, the
local integer alias constrains a number to multiples of one. Tools can
check that constraint without understanding the source annotation.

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
