# Beads OSS package review

[Read the declarations](beads-oss.lumen.md) · [Review all 212 command paths](coverage.csv)

This draft gives the provider team **119 operation contracts with 317 named
parameters**. It covers 117 commands outside the original proposed package and
two migrations from that package. No service binding, new native command or
release change is included. All new CLI routes should be projected.

## Where to start

Begin with [provenance](beads-oss.lumen.md#provenance). Bind only
`provenance/byRef` at a deliberately unrelated local ID in a disposable
service. Discover and call it with the unchanged client. Verify empty results,
ordered hits and the actual wire destination. Next add `provenance/log` and
`provenance/record`. Check partial IDs, repeated insertion, malformed inputs,
opaque payloads and replay after a lost response. Run native and projected
cases against separate stores. A refusal must never invoke local Go code.

The package builder emits **uninstalled descriptor content** in
`operation-bodies.json`. Each key is the slash-separated member name.
Values supply `body` and `metadata`, with standalone JSON Schema for every
input and return type. The sample authority under `example.invalid` uses
the declaration's SHA-256 as its revision. Use the real approved authority
before installation. The service owns the resource envelopes, revisions,
IDs, access checks, typed Go handlers and complete binding map. Do not
advertise a draft operation to a real client before it is implemented.

## Scope

The ledger starts with Cleopatra's 210 candidates at `2d5713d6f` and adds
`issue/orphans` and `issue/recomputeBlocked`. The comparison uses the
native command tree at Beads `9ac4d9609`. Each path appears once. The
three alias rows represent runnable commands that share behavior with
another command. Additional Cobra aliases live in their command's row.

| Review batch | Paths | Draft operations | Other dispositions |
|---|---:|---:|---|
| A · Provenance | 3 | 3 | |
| B · Merge slots | 4 | 4 | |
| C · Workflows | 37 | 32 | 2 aliases, 2 client, 1 mixed |
| D · Issue Synchronization | 30 | 30 | |
| E · Repository and backend | 61 | 41 | 18 host, 1 alias, 1 mixed |
| F · Existing protocol | 18 | 0 | 18 protocol |
| G · Host lifecycle | 5 | 0 | 5 host |
| H · Local tools | 29 | 0 | 29 client |
| I · Other and overlapping | 23 | 7 | 11 client, 2 host, 2 other owners, 1 mixed |
| Original proposed operations | 2 | 2 | |
| **Total** | **212** | **119** | **93** |

The draft marks 39 operations safe and 80 potentially mutating. For example,
`branch` can create a branch, and `federation status` fetches from peers.
Both require write-capable authorization. The ledger checks 525 visible
local flag occurrences across all paths. Of the 267 on draft paths, 259
are represented by parameters or input-source hints. Eight stay local or
require explicit rejection on an unsupported projected surface.

| CLI input | Boundary |
|---|---|
| `orphans --fix` | Keep preview and JSON read-only. Confirm and recheck each candidate before calling a separate close operation. |
| `migrate issues --ids-file` | Read locally and pass ordered IDs. Reject an empty file. |
| `federation add-peer --password` | Never send the password. Require provider-managed credentials or refuse. |
| `audit record --stdin` | Parse the JSON entry locally. Reject fields that cannot be represented. |
| `config set-many --force-git-tracked` | Local Git policy. Reject mixed-scope changes before writing. |
| `info --thanks`, `info --whats-new` | Local presentation. |
| `sql --csv` | Local rendering. |

## Issue Synchronization

The 30 members under `synchronization` are grouped by provider. For example,
`bd github pull` maps to `synchronization/github/pull` and `bd linear sync`
maps to `synchronization/linear/sync`. The CLI spellings stay the same.
Keeping this module together allows a later move to `beads-common`.

## Decisions before handoff

- Keep the two original proposed paths available until the new contracts
  have parity evidence. The orphan draft uses native label flags and a
  read-only result instead of accepting a generic predicate and a write
  switch. The recomputation result retains server-maintained status.
- The tracker declarations project the existing sync commands. They do
  not choose an implementation for the independent BDP tracker adapter.
- Review storage and administrative privileges separately. SQL, backups,
  multi-repository writes and replication must stay unavailable by default
  on untrusted or shared services. Client paths and arbitrary URLs are not
  service capabilities. The ledger leaves host process control outside BDP.
- Text-only commands need review of the proposed wire results. Examples
  include `gate resolve`, human responses, bond previews and Dolt transfers.
  Open output records preserve provider-specific details. Validation of
  schema shapes cannot establish native output or storage parity.
- Revisit shared ownership with Cloud before publishing names. No permanent
  rename or shared-package move is assumed.

## Reproduce

Use the BDP engineering tooling at `e8dd2af121f438f23ed740f149f8a324025c89ca`,
Lumen at `93fb35fb78d0c81f3f586ecd5761d12ded5ec7c0`, Python 3.11 with
PyYAML 6.0.5, and Ajv 2020 from the BDP workspace. Set BDP and LUMEN to
absolute paths. Set BEADS to the checkout of donnabox/beads at
`9ac4d9609a3edccc148bc585eef397ba82badbe7` for the command inventory check. From this directory run

```sh
set -eu
out=$(mktemp -d)
export PYTHONPATH="$LUMEN/python${PYTHONPATH:+:$PYTHONPATH}"
python3.11 -B compile.py "$BDP" "$out/one"
python3.11 -B compile.py "$BDP" "$out/two"
diff -ru "$out/one" "$out/two"
python3.11 -B check_inventory.py "$out/one"
NODE_PATH="$BDP/node_modules" node check.cjs "$out/one"
```

The bundle includes the package YAML, operation index, schema, operation
bodies, pinned Model validator and hash manifest. The inventory check
compares names, visibility, aliases, visible flag spellings, short forms,
types, nonzero defaults and contiguous positional indices. The schema
check compiles each standalone signature and validates descriptor bodies
against Model. Its generated examples exercise structural constraints.
Timestamp formats, cross-field semantics, authorization, transport and
effects still require live testing.
