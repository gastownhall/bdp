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
  - name: Title
    schema: {kind: scalar, of: string, constraints: {minLength: 1}}
beadTypes:
  - memberName: ticket
    bodySchema:
      kind: record
      open: false
      properties:
        - {name: title, required: true, type: {kind: named, name: Title}}
relationshipTypes:
  - memberName: blocks
    source: {type: ticket}
    target: {type: ticket}
    bodySchema: {kind: record, open: false, properties: []}
operations:
  - memberName: rename
    about: Change the title and return its new value.
    metadata: {extern.cli: {command: rename}}
    signature:
      parameters:
        - name: ticket
          type: {kind: ref, to: {type: ticket}}
          required: true
        - name: title
          type: {kind: named, name: Title}
          required: true
          metadata: {extern.cli: {positional: 1}}
      success: {kind: named, name: Title}
---
# Tickets

A ticket can block another ticket. Renaming either preserves the edge.
````

#### [package-document] Read declarations once

Read the initial mapping between unindented `---` lines. Use string
keys and JSON values. Reject duplicate keys. No heading, link, example,
embedded fence or transclusion in the prose contributes a declaration.
Supply at least one declaration array, directly or through includes.
An omitted array contributes zero entries.

| Array | Entry | Installation |
| --- | --- | --- |
| `beadSchemas` | Unique local name and schema | Expand by value |
| `beadTypes` | BeadType declaration | One type descriptor |
| `relationshipTypes` | BeadType with Core endpoint and integrity declarations | One specialized type descriptor |
| `operations` | Operation including its Signature | One callable descriptor |

Use `package` and `version` as the installed name and version.
Bind `authority` at installation if the document omits it. A member's
outer `metadata` goes on the representation. Property, parameter and
return metadata remain in their original positions. Derive computed
supertypes after binding. Do not accept an author's computed chain.

#### [package-composition] Keep includes in the same namespace

For this draft, `includes` is an ordered list of relative document URLs.
Resolve against the containing document, read child Markdown front matter
by the same rule and append each array in depth-first order after the
containing document's entries. A fragment may contain arrays and further
includes only. Reject repeated documents, cycles and unresolved includes.
Apply uniqueness checks across the assembled package.

An import introduces a separate package. The proposed `imports` mapping
binds a local alias to an authority and exact version. Resolve an explicit
TypeRef authority against the owning package or its resolved imports.
A local name in a fragment has the same meaning as in the root document.
Module qualification and generic application syntax remain open.

#### [package-value-reference] Distinguish reuse from identity

Expand `{kind: named, name: Title}` only at schema positions, including
nested ones. Reject unknown names and cyclic expansion. Leave literal
objects and metadata untouched. For the example, reflection of `rename`
must show the constrained string in both title positions. The ticket
parameter stays a resource reference even though its target has a known
record schema. A reference cycle through resources needs no expansion.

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
