# Authoring BDP specifications

Write the specification in literate Lumen under [src](src/). A reader should
be able to start at an operation, understand its contract, inspect the types
it introduces and find the requirements that a conformance test can cite.

This guide defines the source layout and the Markdown a publisher should
produce. It adds no wire fields or operations. The
[package distribution rules](src/packages/model/distribution.lumen.md)
govern machine-readable package files.

## From source to publication

In a `.lumen.md` source, put each authoritative declaration in a
`lumen!` fence. Keep its attributes with it. Use ordinary `lumen` fences
for examples. Put explanations, rationale and examples in prose. Use
`---:` for a short description on a declaration, parameter, return clause
or field. Keep each description to one sentence of at most 120 characters
so it also works in help and hover text.

Publish the prose and declarations in reading order. Display declarations
as `lumen` code and generate the tables below from the same declarations
and metadata. Authors edit the source and regenerate. Never maintain a
second copy of a signature in a hand-written table. In a distributed
package, the assembled front matter supplies the machine-readable contract.
Code fences and tables in the published body are informative.

## Operation sections

Give every operation its own ATX heading using the exact local name.
Keep numbering, modifiers and signature syntax out of the heading.
Use this order within the section.

1. Explain what the operation does, when to use it and what the caller
   observes. Link to shared concepts and previously declared types.
2. Give the Lumen declaration, including its metadata.
3. In published Markdown, insert **Parameters** and **Returns** tables
   immediately after the declaration.
4. Introduce each as-yet undeclared supporting type under its own child
   heading, in first-use order. The signature can refer forward to these
   types. Link later uses to the first declaration. Keep imported types
   with their defining package.
5. Finish with **Requirements** at the same heading level as the supporting
   types. This returns the scope to the operation after its last type.

Use `operation` for a service operation and `readonly operation` for a
service read. A read can observe changing service state. Lumen retains
`fn` for pure functions.

**RC6 compatibility.** At BDP revision `73342150` the Set 1 builder
recognizes service reads by their legacy `fn` spelling. When replaying
that revision, preserve those inputs. Migrate the spelling together with
lowering support for `readonly operation`. Check that the generated package
definitions remain byte-identical, including `safe: true` and
`idempotent: true` on every read. A bare `operation` loses those guarantees.
Preserve the existing transport, including GET for Core `show`.

## Type sections

Apply the same pattern to standalone types and supporting types. Use the
local type name as the heading, explain the value and its use, then give
its Lumen declaration. In published Markdown, follow a record declaration
with a **Fields** table. Show the alternatives of a union or enum in
declaration order. A scalar or alias needs only its declaration and prose
when it has no fields or alternatives.

Give newly introduced supporting types their own subsections and finish
with the type's own **Requirements**. For recursive types, link back to the
existing declaration. For groups that would exceed six heading levels,
move shared types to earlier standalone sections and link to them.

## Generated tables

Preserve declaration order, exact names, type expressions and descriptions.
Link named types to their definitions where available.

| Table | Rows | Information |
| --- | --- | --- |
| Parameters | One per parameter | Name, type, required or optional, declared default if any, description |
| Returns | One per declared result | Result type and return description, including any declared failure alternative |
| Fields | One per field | Name, type, required or optional, declared default and access modifier if any, description |

Keep omission distinct from acceptance of `null`. Render explicit defaults
such as `false`, `0` and `null` literally. Omit a column that has no values
for the entire table. If there are no parameters, say so under **Parameters**.
Describe a void return as such without inventing a JSON value. Keep transport
envelopes out of the logical result unless the declaration names one.

## Behavioral requirements

Close each section that imposes behavioral obligations with a child ATX
heading named exactly `Requirements`. Give each normative requirement its
own direct child heading beginning with a stable bracketed ID followed by
a descriptive title. Keep IDs unique within the specification and preserve
them across moves, renumbering and title changes. Cite the ID in tests.

State who must do what and under which conditions. Put obligations at the
narrowest applicable scope. A type requirement applies wherever the type
is used. A group requirement applies to every declaration in the group.
Keep structural constraints in the declaration. Omit an empty Requirements
section. Check rendered anchors and links after moving sections.

## Worked example

The following fictional source introduces one result type. The type and
the operation each have one independently testable obligation.

````markdown
## lookup

Read the catalog entry for a key.

```lumen!
readonly operation lookup(
  ---: Catalog key to retrieve.
  key: string
)
  ---: Entry for the requested key.
  -> Entry
```

### Entry

An entry pairs a catalog key with its display text.

```lumen!
type Entry {
  ---: Stable catalog key.
  key: string,
  ---: Text shown to readers.
  label: string
}
```

#### Requirements

##### [entry-key-stable] Preserve the key

Changing the label MUST preserve the entry's key.

### Requirements

#### [lookup-exact-key] Match the requested key

On success the service MUST return an entry whose key equals the supplied key.
````

The publisher inserts these two tables after the `lookup` declaration,
before the `Entry` heading.

**Parameters**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `key` | `string` | Required | Catalog key to retrieve. |

**Returns**

| Type | Description |
| --- | --- |
| `Entry` | Entry for the requested key. |

It inserts this table after the `Entry` declaration, before that type's
Requirements heading.

**Fields**

| Name | Type | Presence | Description |
| --- | --- | --- | --- |
| `key` | `string` | Required | Stable catalog key. |
| `label` | `string` | Required | Text shown to readers. |

## Writing about BDP

Use the same tagline in the [README](../README.md) and the
[website description](../docs/_config.yml).

> An open protocol for the work and knowledge that people, agents, and systems share.

Use **people, agents, and systems** in that order when describing who BDP
serves. Introduce HTTP, JSON, and Markdown in the explanation that follows.
On the website the theme displays the tagline above the page, so start the
page itself with what readers can do.

When describing a specific activity, name only the participants involved.
For example, people and agents can read the same Markdown document. Agents
and systems can parse its front matter. A person can review a proposed edit.

Keep the repository introduction in the root `README.md`. GitHub displays a
README in `.github/` ahead of it. Use [CI.md](../.github/CI.md) for workflow
documentation.

## Keep the introductory guides current

Review [the README](../README.md) and [Understanding BDP](../docs/understanding-bdp.md)
when changing the CLI contract or any source in the two generated package profiles.
Check the examples, package descriptions and capability claims against the change.
If the text still applies, keep it. After reviewing both documents, run
`python3 -B scripts/check-spec-editorial.py --reviewed-guides` and include
`scripts/guide-sources.json` in the same PR. Explain any unchanged guidance in
the review. CI checks the source fingerprints, links, wire version, route table
and guarded policy example. A fingerprint records review of a source revision.
It cannot establish that the prose is accurate.
