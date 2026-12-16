# Publishing a package

A reader starts at the package authority's Markdown document. A human
can keep reading for examples and rationale. An installer needs only the
initial YAML front matter and any explicitly referenced declarations.
The [Lumen manifest](package.lumen.md) assembles the specification itself.
A package consumer needs no Lumen compiler.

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
Never interpret a type-shaped object inside metadata or a literal.

The Package vocabulary itself requires recursion. A record property in
BeadSchema can contain another BeadSchema. Retain the named reference and
check each finite child value. Blind expansion would never terminate.
Reject alias cycles that consume no input, such as A naming B and B naming
A. The installed representation of recursive definitions and the generic
specialization rules remain open.

## Generated views

A JSON Schema emitter can reuse local definitions in its own `$defs`.
Generate required arrays from required properties, translate openness
to additionalProperties and preserve literal null using const. A named
value schema can become a schema reference. A resource reference instead
validates the ResourceRef shape and retains the target for BDP consumers.

An OpenAPI emitter derives a POST from the installed operation address
and Protocol call binding. The required ticket and title go inside the
request's `arguments` object. The constrained result goes inside a success
outcome. The generated views alone cannot recover installation identity,
tool metadata or the meaning of a resource reference. Keep the package
as the source of reflection.
