---
package: package
version: 0.2.3
files:
  - values.lumen.md
---

# Package

**Working draft** · [Shared values](values.lumen.md) · [Installed members](#installed-members) · [Installation](#installation)

This manifest includes [shared values](values.lumen.md) as root source.
The declaration of a type, operation or installed member can be read
without the application data operations.

A type describes a resource body. An operation describes an invocation.
For a service supporting this model the two discovery reads specialize
their bodies to BeadType and Operation respectively. Neither changes the
HTTP envelope.

## Identity

Names are resolved relative to the installed authority.

```lumen!
---jsonschema: { pattern: "^[A-Za-z][A-Za-z0-9_-]*$" }
type LocalName is string
```

```lumen!
type TypeRef {
  authority?: Authority
  type:       PathString
}
```

```lumen!
type Markdown is string
```

### Requirements

#### [type-identity] Use the authority and path together

A reader MUST NOT infer type equality from matching unqualified names in different authorities. A reference to a type retains its authority when the enclosing declaration moves.

## Type descriptions

A Bead has an open record body. Its descriptor is itself a Bead. BeadType describes these records.

```lumen!
type Bead {}
```

```lumen!
type Content {}
```

```lumen!
type BeadType is PackageMember {
  refines?:    TypeRef
  abstract?:   bool
  bodySchema:  BeadSchema
  computed supertypes: [ TypeRef ]
}
```

```lumen!
type BeadSchema is
    Scalar  { of: "string" | "number" | "integer" | "bool" | "bytes",
              constraints?: { minimum?: number, maximum?: number,
                              exclusiveMinimum?: number, exclusiveMaximum?: number,
                              multipleOf?: number,
                              minLength?: integer, maxLength?: integer,
                              pattern?: string, format?: string } }
  | Literal { value: any }
  | Record  { properties: [ { name: string, type: BeadSchema, required: bool,
                              access?: "computed" | "readonly",
                              about?: Markdown, metadata?: Metadata } ], open: bool }
  | DU      { arms: [ { tag: string, payload?: BeadSchema } ] }
  | Union   { options: [ BeadSchema ] }
  | Array   { element: BeadSchema, constraints?: { minItems?: integer, maxItems?: integer, uniqueItems?: bool } }
  | Set     { element: BeadSchema, on?: [ LocalName ] }
  | Ref     { to?: TypeRef }
  | JsonType { jsonSchema: JsonSchemaSource, id?: string }
```

```lumen!
type JsonSchemaSource is
    Inline { text: string }
  | Url    { url: string }
```

### Requirements

#### [type-ancestry] Report the declared ancestry

A service MUST resolve the parent at definition time, reject cycles and report the ancestor chain in `supertypes`. Membership follows these references, never a path-prefix test.

#### [bead-schema-wire-form] Preserve schema structure

A descriptor MUST carry the declared BeadSchema arm, including constraints, element schemas, property access and requiredness. A `Ref` with no target denotes `ref<any>`. The JSON Schema projection is a separate artifact.

## Installed members

Installation binds a member to a local address. A callable advertises its signature and supported result formats.

```lumen!
type PackageMember is Bead {
  packageAuthority?: Authority
  memberName:        PathString
  about?:            Markdown
}
```

```lumen!
type Operation is PackageMember {
  signature:       Signature
  ---jsonschema: { minItems: 1, uniqueItems: true }
  ---: Success encodings in preference order. Defaults to JSON.
  produces?:       [OutputFormat]
  pure?:           bool
  safe?:           bool
  idempotent?:     bool
  atomic?:         bool
}
```

```lumen!
type Signature {
  parameters?: [ ParameterDeclaration ]
  success?:    BeadSchema
  failure?:    BeadSchema
  returns?:    { about?: Markdown, metadata?: Metadata }
  creates?:    bool
}
```

```lumen!
type ParameterDeclaration {
  name:      string,
  type:      BeadSchema,
  required?: bool,
  about?:    Markdown,
  metadata?: Metadata
}
```

### Requirements

#### [member-address] Preserve installed identity

An installed member MUST expose its effective package authority and member name. The binding is local to the installation. Changing it changes the address without renaming the member.

#### [operation-is-resource] Expose each callable signature

Every callable, including a transient operation, MUST have a readable `rep<Operation>` at its own ID while callable. A client may invoke a known address directly.

#### [operation-effect-markers] Declare guarantees explicitly

An absent effect marker means unknown. Pure implies safe. Reject contradictory declarations. Parameter names MUST be distinct. An operation with a declared domain error reports it separately from its success schema.

## Installation

This proposed record captures authority and resolved bindings. Version solving and source composition belong to Lumen.

```lumen!
type Package is Bead {
  name: LocalName
  version: SemVer
  packageAuthority: Authority
  imports: { ...: ResourceRef }
}
```


## Open questions

- How should a client discover the effective create, update and delete
  registrations inherited by a type, including overrides?
- Where does a scope advertise its default type and per-operation limits?
- How should an installed binding report its authority and resolved imports?

The [Core operations](../core/core.lumen.md#the-five-verbs) consume this
information. The [Protocol](../../protocol.lumen.md) discovery reads return
whole resources independently of the declaration vocabulary.
