# Reproduce the four Issue sync operations

This exercise pairs an independent [adapter](adapter.py) with a
[provider](provider.py) through the experimental
[Issue sync module](../../../specs/src/packages/issue/modules/sync.lumen.md).
It starts from the four recorded successes and a synthetic RC8 catalog.
The [legacy recording](legacy-discovery.json) is a negative control.
The RC8 fixture keeps the same scope, operation addresses, module identity
and signatures. It removes the historical service link and specification
revision, supplies a local definition reference and uses fresh descriptor
revisions. This exercises the wire shape only. It does not prove that
a service stores or exposes that definition. The program never opens a socket. No credentials,
live tracker, product checkout or running database is needed.

The first scope uses the recorded discovery and issue inventory. A second
scope gets a distinct test identity and installed addresses. It starts
empty. The same adapter uses the second scope's create receipts to map
the three original issues to different local issue numbers. The test
driver coordinates the two sides explicitly and serializes all writes.

## Run from the repository root

Python 3.11 or newer with SQLite suffices to run the scenarios. Use a new
output directory each time. Keep Python assertions enabled.

```sh
out=$(mktemp -d)
python3 -B conformance/v3/issue-sync/exercise.py "$out/fresh"
```

To check all captures against the literate contract, use the repository's
[usual generation dependencies](../../../specs/guidance/issue-sync.md#reproduce-the-contract-checks).
After the frozen dependency installation the checks run offline.

```sh
pnpm install --frozen-lockfile
node scripts/set1/check-writes.cjs --emit "$out/split"
node scripts/check-issue-sync.cjs "$out/split/split.schema.json" \
  conformance/v3/issue-sync urn:bdp:issue-sync:fixture:5f099ada 0.2.3
for folder in "$out/fresh" "$out/fresh/second"; do
  node scripts/check-issue-sync.cjs "$out/split/split.schema.json" \
    "$folder" urn:bdp:issue-sync:fixture:5f099ada 0.2.3 "$folder/all.json"
done
```

CI checks the recorded exchanges against this catalog separately, then checks every generated
successful exchange against the installed ID, argument and result schemas,
retry declaration and GitHub profile. The primary directory includes the
independent primary scenarios, each starting with fresh stores, plus the
first side of the two-scope scenario. The second directory includes only
the other side. Expect 111 and 22 successful exchanges respectively.
The synthetic authority and version identify the module under test.
They do not designate an Issue release.

## What the scenarios measure

The first four regenerated outcomes match the corresponding recorded
samples. Their call IDs are new. The provider simulates a native description
clear between the original inventory and the requested title edit.
The assertions in [exercise.py](exercise.py) check the following behaviors
separately from the successful exchange checker.

| Review case | Evidence |
| --- | --- |
| Stale inventory | Three tied timestamps, a same-second edit and a stale list after a confirmed write. Divergent rows trigger point reads. A one-second overlap cannot recover an older insert. A full walk does. |
| Lost replies | The adapter retires an original confirmed refusal. A 400 on retry leaves the intent pending. Five lost replies after create, field edit, alternate binding edit, link and unlink recover the exact original receipts. A loss between native commit and receipt leaves the intent unresolved after two 503s and one native attempt. |
| Binding isolation | Reopening both databases preserves the alternate binding's pending edit without replacing the primary observation. Unknown journal continuity, absent or false keyed support, or revoked rights prevent unsafe replay. |
| Missing versus null | Missing description fails the walk before local writes. An explicit null clears the stored value. |
| Dependency identity | A changed peer identifier or reassigned local peer refuses work. Outgoing Blocks means the source depends on the target. ParentChild stores child to parent locally. Explicit unlink removes only Blocks. A missing remote edge alone does not unlink. An interrupted local apply finishes from its saved receipt. |
| Partial fields | An injected omitted manual flag preserves both the local choice and the last confirmed value. The adapter keeps unrelated labels. Default conflicts and tied, missing or incomparable clocks produce no write. Explicit preferences and strictly newer comparable edits choose the requested side. |
| Incomplete walk | One synthetic upstream row per page. A later page or relationship failure leaves the checkpoint untouched. A local interruption rolls back application. The first three visible issues require twelve simulated relationship checks. |

The paired scenario also closes and reopens an issue without losing its
edited fields, adds and explicitly removes a blocker, and preserves the
parent in both scopes. Independent read-only SQLite queries count native
attempts. After reopening, an inclusive walk and a full repair must produce
zero local writes including bookkeeping, and zero new native mutations.

## Boundaries

This small reference implementation exchanges decoded values in one
process. It uses separate SQLite databases for the adapter and the provider.
Reopen tests rebuild both objects and connections. Errors, visibility,
timing and rights are controlled inputs. The provider models four serial
relationship checks per visible issue. This is a cost model, with no
network latency or concurrency measurement. Unsupported guards, unsupported
fields and mixed edits are refused without fallback. Manual blocking and
dependency-derived blocking are independent.

The exercised profile supports open and closed states, with open-only
creation. No mapping for priority, type or cross-service assignee identities
is inferred. Tests explicitly supply the single-writer decision and a trusted
journal identity. A retained intent requires explicit reconciliation.
The scenarios establish neither seven-day retention nor concurrent-writer
safety, deployment authentication, process crash recovery or compatibility
with a production installation. The earlier
[recorded experiment](../../../specs/guidance/issue-sync.md#replay-the-four-captured-exchanges)
is separate evidence. This example does not reproduce product binaries.
