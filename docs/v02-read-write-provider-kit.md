# Core v0.2 read/write provider qualification

The read/write profile checks a scope that takes writes: a versioned scope with permanent
ids that offers `create`, `put`, `patch` and `delete`. It **writes to the scope it checks**,
so point it only at a scope you own and are willing to have changed:

```sh
pnpm install --frozen-lockfile
node scripts/current-provider-kit.mjs --spec v0.2 --profile read-write \
  --scope https://provider.example/ --allow-writes [--token-env NAME] [--subject subject.json]
node --test scripts/v02-read-write-provider-kit.node-test.mjs
```

Without `--allow-writes` the command is a usage error. The bearer credential, if writes need
one, comes only from `--token-env NAME`, as in the [read-only profile](v02-read-only-provider-kit.md);
navigation, receipts and redirects follow that profile's rules, and no reason in the report
repeats a value the provider sent. `--provider /absolute/adapter.mjs` takes the read-only
profile's adapter shape (`{scope, authorization?, cleanup?}`). `--timeout-ms` and `--max-pages`
work as there; `--allow-refusal-probes` and `--max-bytes` belong to the read-only profile.

Every obligation is written from [RC6 Core](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md) and cites the lines it checks (counted in its extract, `specs/generated/core.lumen`, after the generated header)
(`cites` in each report row). `scripts/v02-read-write-provider-kit.node-test.mjs` holds every
cited line to existing text, so a spec edit that moves them fails the test rather than leaving
stale citations.

## What it checks

Each obligation reports `pass`, `fail`, `not-applicable` (an optional capability the scope does
not advertise), `not-run` (a prerequisite did not pass) or `harness-error`. The verdict is the
read-only profile's (`scripts/v02-provider-kit/specification.mjs`), over exactly these rows.

- **Discovery:** the ServiceDescriptor, `/sys/capabilities` as a representation, closed
  capability records for the write primitives, `revisions`, `call` and `cancel`, ConditionKinds
  in their wire spelling, `versioned` with `permanent`.
- **Writes:** server-allocated and requested ids, closed `create` and `put` input,
  `Idempotency-Key` replay, `put` as wholesale replace and as create (200, not 201), a get-to-put
  round trip that changes nothing, JSON Patch with its media type and its read-only members
  (checked on the representation the patch would produce), and `createdAt` as the birth.
- **Guards and concurrency:** `If-Match`, `If-None-Match: *`, `?precondition=`, a guarded `put`
  on an absent id, a re-delete guarded at the tombstone, and concurrent writes on one revision,
  exactly one of which wins.
- **Versions and deletion:** a new revision for every change and none for a no-change write,
  revisions oldest first, chained by `previousRevision` and paged at the original URL, pinned
  reads including the tombstone, tombstones that are never reused, `dryRun` and `cascade`.
- **A revision on every resource:** on a versioned scope every resource carries `id.rev`, not
  only those the profile writes. The kit checks each `enumerate` result, `/sys/capabilities`
  and a point read of each type listed, whatever its `StorageClass`. A get
  pinned at each one's current revision resolves to it, while a revision it never had is missing
  (404 or 410). The read-only profile holds inventoried resources to the same.
- **Enumerate** returns JSON pages with `Cache-Control: no-store`. The kit repeats the original
  selection with `after`, then sends `after` alone. It also changes the page size and adds a
  matching resource between reads.
  The original snapshot must yield each match once. A changed selection or nonpositive limit
  must fail with 400.
- **The changefeed** at `GET /-/changes` delivers one event per committed write. The kit checks
  JSON Lines catch-up, exclusive `after` ordinals, `limit`, content negotiation, and live SSE
  where advertised. On reconnect, `Last-Event-ID` overrides the URL position. The kit checks
  that events echo `BDP-Cause` and the single-commit `BDP-Transaction` from the write response.
  It also resumes at `ExportBegin.changeOrdinal` to check the snapshot boundary.
- **Aliases** (where `ScopeCapabilities.aliases` is advertised): binding, resolution with
  `Content-Location`, one claimant per name, single hop, and an alias bound by the same write as
  its target sharing that write's transaction.
- **Export and import:** a revisions export and a current-state export, an import that reads
  back the same, refusal of partial, truncated and miscounted streams, a one-shot import that is
  applied whole or refused whole, and a record onto a retired id as its own `Conflicted` result.
  The chunked replay probe runs only when `ImportCaps.window` is present. A deferred
  record or exhausted credit leaves the check `not-run`.
- **Named arguments** must be a JSON object, including `{}` for a call without parameters.
  The checker sends missing, null, scalar and legacy array forms and duplicate keys,
  including names that coincide after JSON escape decoding. Each must receive a bare
  `400 malformed-request` Problem. Use a safe operation on a disposable scope because
  a nonconforming provider may dispatch a malformed request. This row checks refusals
  only. The provenance row also sends a valid named call.
- **Provenance and Problems:** server-set provenance a caller cannot forge, a closed
  `CallerProvenance` on `call`, and an RFC 9457 Problem with its registered code for each refusal.

## The subject

The kit writes resources of one type the scope admits. Without `--subject` it writes a `note`
with a `title` string, which is what the test scope admits. A scope whose types differ says
what to write:

```json
{
  "type": "note",
  "idPrefix": "provider-kit/",
  "body": { "title": "", "note": "Written by the read/write provider kit." },
  "textField": "title",
  "optionalField": "note",
  "readonlyPointers": ["/body/wordCount"],
  "computedPointers": ["/body/rendered"],
  "call": { "operation": "sys/packages/stdlib/search", "arguments": { "text": "provider-kit" } },
  "claim": { "field": "url", "prefix": "/" },
  "integerField": "count"
}
```

| Member | Meaning |
| --- | --- |
| `type`, `body` | The type written and a valid body for it (required) |
| `authority` | The type's authority, where the scope needs one on writes |
| `idPrefix` | Where requested ids go; each run adds its own run id beneath it |
| `textField` | A string body field the kit owns: unique values go here (required) |
| `optionalField` | A body field that may be omitted, to see that `put` replaces wholesale |
| `readonlyPointers`, `computedPointers` | Members the type declares `readonly` or `computed` |
| `call` | An operation the scope installs, named by its path from the scope's root, and arguments it accepts; absent, both `core.call.named-arguments` and `core.call.provenance` are inapplicable |
| `claim` | A body field whose value `prefix` + name binds `sys/aliases/<name>` in the same write; absent, `core.transaction.shared` is not applicable |
| `integerField` | A body field that may hold an integer of any magnitude, filtered with `eq` on 2^53 + 1 and on 2^53; absent, `core.filter.eq-large-integer` is not applicable |

`call` targets an operation at its own path from the root, and Core gives it no short form
(`core.lumen`, `call`, Addressing): an installed package's member is at
`sys/packages/<binding>/<memberName>`, and the binding is the scope's own. The default,
`sys/packages/stdlib/search`, is the standard library's search under its default binding, where
the read-only profile and the test scope have it; a scope that binds it elsewhere names that
path in its subject. The short `stdlib/search` is not an address (gastownhall/bdp#727).

The Rust reference uses [its own subject](../conformance/kit-subject.json) to call
`sys/packages/stdlib/reflect` with an empty argument object. The baseline tracks
individual passing checks. It does not certify the entire provider profile.

At the end of a run the kit deletes what it created and is still live. Under a permanent id
model the tombstones stay: that is the model, not residue.

## Negative controls

`scripts/test-support/v02-read-write-provider.mjs` is a small in-memory scope written from
`core.lumen`. It is a checker fixture, not a reference implementation. The conformant scope
passes all 57 obligations, as does a variation whose revisions are numbered per resource (a
`Rev` is opaque and per resource). Each of 32 broken variants switches on one defect, and the
test holds that it fails exactly the obligation that names the defect and no other, so a
control cannot pass because some other obligation happened to fail.
