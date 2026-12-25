# RC7 storage comparison

This is partial engineering evidence for [#997](https://github.com/gastownhall/bdp/issues/997)
and [#991](https://github.com/gastownhall/bdp/issues/991). The
[Beads design](https://github.com/donnabox/beads/blob/3b162687f46e08c31baa61bd1b9bf2a6fdf747a0/engdocs/design/bdp-rc7-storage.md)
proposes a different physical layout for 2.0. The observations below use
the current stores. They do not authorize a migration or mixed native writes.

## Inputs

All tests used dedicated disposable stores and loopback HTTP. The shared
domain manifest SHA-256 was
`ffd5072a8279d30cd1633c50ce87f369b6891227b2715b9b16a0f3ab068153ab`.
The binaries were isolated engineering builds. Their SHA-256 values identify
the observations, without assuming public artifacts or a released profile.

| Provider | SHA-256 |
| --- | --- |
| Beads 67597b03, Dolt | `b08cb17c9ee97b155b6999296ef94205c3cd81d33fcf7467eb091c1e80d338b3` |
| Beads 35bcddd6, Dolt | `a0941b8f53a3ada6e05189029de777879a3ff081b6643007e595fe3534d3cfc5` |
| Rust comments1, PostgreSQL | `d9629977558c8ae8b1f7dcfbacb7bc0d18b13c6de64eebfe02ef3f9c2443ade7` |
| Rust lookup1, PostgreSQL | `5056de08d550bfceb46d5028fe2e6bdad061e81c790b8232f110825e915e9cb3` |

## Round trip and projection

Create four Memory resources with distinct exact IDs, a body string and
public metadata containing both null and the integer `9007199254740993`.
Omit the first title. Give the others an ordinary title, `語🙂λ`, and
that sequence repeated 4,096 times. Request whole JSON and Markdown,
merge a replacement body string without editing metadata, then restart
the provider against the same store.

- Both stores preserved the public paths, authority, type, body, title
  presence and metadata. Markdown included the body and the entire
  designated title when supplied. Dolt used `issue_type = 'bdp'` and
  `metadata.$bdp.id`. Its native long-title projection was 37 characters
  while the public title retained all 12,288. No private key appeared in
  the sampled public representations.
- Separate attempts with a null title, empty title or null body returned
  400 followed by a 404 for the requested ID on both stores.
- Compare each create and update result to its immediate whole GET.
  Beads 67597b03 omitted `current`, `isSuperseded` and `supersedes` in all
  eight results. Beads 35bcddd6 and PostgreSQL each matched eight of eight.
  This check excludes intervening edits and idempotent replay.
- PostgreSQL returned all four pre-edit representations by revision.
  The Beads store was unversioned. Current reads after restart establish
  persistence only.

## Type resolution and guards

Using both Beads builds and comments1, create one Policy by each of four spellings
with separate IDs. Use the Memory authority plus `Policy`, then
`memory/Policy`, `sys/packages/memory/Policy` and bare `Policy` without
an authority. Add one direct Memory. Each spelling returned the same
declared Policy identity. Compare the IDs and whole representations from
Core list against point GETs.

| Resolved type | is-a | exact |
| --- | ---: | ---: |
| Policy | 4 | 4 |
| Constraint | 4 | 0 |
| Memory | 5 | 1 |
| Issue package Task | 0 | untested |

Both providers matched the table. PostgreSQL query and count agreed.
The Beads fixture returned 404 for those Stdlib operations.

On the first Policy use each of two false guards, exact Memory and
is-a Task. For each guard try update, delete preview and committed delete.
All six returned 412 per provider and left the whole GET unchanged.
An is-a Constraint guard allowed an edit and a delete preview. All five
current reads agreed after restart. PostgreSQL also retained the prior pin.

A separate case used the Issue authority with the nonexistent member Policy.
Beads 67597b03 refused the list and guards with 400. PostgreSQL returned an empty
selection and 412 on the guards. On a fresh replay, lookup1 returned 400 on list,
query, count, update and both delete modes. The whole GET stayed unchanged.
The exact Memory guard on a Policy still returned 412 on all three writes.
Model `type-lookup` requires one visible match. An unresolved member is distinct from a resolved Task that
does not match a Policy.

## Write contention and read cost

On both Beads builds and comments1 create one titleless Policy and 47 titleless
Memory resources. For ten different targets synchronize two clients
immediately before sending different title merges guarded by
`missing(["body", "title"])`. On each server all ten pairs had one
200 and one 412 precondition failure. The winning title matched GET and
the entire winning read survived restart. Each pair used one server
process. Independent writers bypassing that process remain untested here.

For an exploratory cost check, read the first ID and separately list
by Policy ancestry at two points during seeding. Each selector returned
one row. Values are median milliseconds over eleven fresh loopback HTTP
connections after one warmup for each cell.

| Provider | Point at 4 | Point at 48 | Filter at 4 | Filter at 48 |
| --- | ---: | ---: | ---: | ---: |
| Beads 67597b03 | 5.45 | 2.56 | 19.32 | 13.15 |
| Beads 35bcddd6 | 16.05 | 8.89 | 123.51 | 98.64 |
| PostgreSQL comments1 | 110.73 | 113.63 | 136.86 | 138.72 |

These small samples include transport, provider setup and host contention.
They cannot establish index use, scaling or a performance threshold.

## What to check before choosing a 2.0 layout

- Compare indexed `bdp_id` and `bdp_type_id` with the current lookup at
  larger cardinalities. Record query plans and rows examined. Verify the
  full authority and type even on a key match.
- Repeat the long-title and missing-field cases with `bdp_body` as the
  authoritative copy. Keep derived native columns synchronized in the
  same transaction. A body column alone cannot reconstruct a historical
  type definition or computed fields.
- Where coexistence is supported, keep a native Issue beside the Memory
  and check native queues, counts, export, sync and import. Attempt native
  replacement of the reserved metadata and retyping. Verify the original
  row after each refusal. A dedicated store cannot demonstrate this.
- Repeat the guard race across processes, verify old pins after a real
  binding change, and check two aliases of one installed definition.
  Installing a second binary with a different static catalog does not
  demonstrate atomic rebinding.

For the separate RC9 service-only acceptance criteria and offline example,
see [Beads service-only storage](RC9-SERVICE-ONLY.md).
