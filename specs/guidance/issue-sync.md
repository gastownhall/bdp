# Exercising Issue sync

Use the [four-member contract](../src/packages/issue/modules/sync.lumen.md)
and the [Protocol experiment](sync-endpoints.md) with two disposable trackers.
The experiment builds the Issue module separately while the published Issue
package remains unchanged.

1. Verify both scope identities and resolve all four members by authority.
   Use different installed IDs and different native IDs on each side.
2. Create A, B and C. Preserve the create receipts. Repeat a creation
   with its original key after restart. Require one native issue.
3. Update A's title and description and close it. Propagate the edit.
   Reopen from the other end. Check both point reads and collection results.
4. Set A manually blocked. Add A depending on B in another request.
   Clear the manual flag and verify that A still depends on B. Link C
   as A's parent. Explicitly remove the blocker and preserve the parent.
   Repeat after restart and check for zero writes. Never copy fixture
   IDs or credentials between provider configurations.
5. Require refusal of a revision guard on an unguarded provider, no
   weaker retry and no mutation. Check unsupported fields, conflicting
   keys, incomplete walks and revocation before replay. Simulate lost
   replies and unknown journal generations separately.
6. Pull two issues with the same modification second. Edit one within that
   second and repeat the inclusive pull. Verify the edit reaches the store.
   Fail a later page and interrupt local apply separately. In both cases
   keep the old checkpoint. Recover an older newly visible issue and a
   link-only change on a full walk.
7. Diverge both copies. Check each explicit preference. With a tie or a
   missing time, preferring newer must preserve the conflict without a
   write. With comparable distinct times, verify the later edit wins.
   Never bypass the single-writer requirement.

8. Simulate a lagging list immediately after a confirmed update. Require a
   point read before a divergent observation can reverse the local edit.
   Exercise a rejected original request and a refused retry of an unresolved
   write separately. Only the former establishes that no effect occurred.

Record the provider and adapter revisions, field coverage, exact installed
member names and changes to each store. Distinguish live tests from doubles.

## Reproduce the paired run offline

Run the [two-store exercise](../../conformance/v3/issue-sync/README.md)
to generate fresh exchanges and check them against the same contract.
The adapter discovers each binding separately. The test driver pairs
issues using create receipts and serializes writes. Reopening SQLite
connections exercises persisted state without simulating a process crash.

| Native observation in the GitHub profile | Normalized value |
| --- | --- |
| Issue state | `open` or `closed`. Create open, then close by update. |
| Reserved `status::blocked` label | Manual `blocked` flag, separate from ordinary labels and dependency edges |
| Issue text | Preserve explicit null descriptions. An omitted upstream body fails the read. |
| Unsupported type or priority | Leave unobserved. Refuse unsupported edits without substituting defaults. |

The exercise models four relationship checks per visible issue. A full
walk over 101 issues therefore needs 404 such checks in addition to the
inventory pages. Limiting concurrency can shorten the walk but does not
reduce that request count. A failed page or relationship read leaves the
checkpoint unchanged.

## Reproduce the contract checks

From the repository root with the usual generation dependencies installed,
run the isolated build in an empty temporary directory.

```sh
out=$(mktemp -d)
node scripts/set1/check-writes.cjs --emit "$out/split"
node scripts/check-issue-sync.cjs "$out/split/split.schema.json"
```

The checker compiles the four members from the literate module and tests
portable records and GitHub limits. For successful Calls, pass the private capture directory as the second argument
and the expected immutable Issue URI from the installation lock as the third,
followed by the pinned Issue version.
Do not obtain that URI from the provider under test. Supply `discovery.json`
with `descriptor` and `operations`, and one file per member such as
`fetchIssue.json` containing `request` and `reply`. Capture no HTTP headers
or credentials. Use synthetic records only. The checker tests one successful
exchange per operation, not authentication, crash recovery or actual side
effects. Verify those against the backing stores separately.

For the historical ResourceRef profile at `073befc5`, use the checker and
wire inputs from `c2fd5193`. Never relabel historical results as URI evidence.
For the older incremental captures from authority `7d581486`, use the
checker and sources at `73a11630`. Those captures predate explicit
keyed-retry discovery. Keep their original identity when replaying them.

## Replay the four captured exchanges

With the same isolated output directory, run this offline check.

```sh
node scripts/check-issue-sync.cjs "$out/split/split.schema.json" \
  conformance/v3/issue-sync urn:bdp:issue-sync:fixture:5f099ada 0.2.3
```

The [fixture](../../conformance/v3/issue-sync/) contains the discovery
descriptor, the four installed IDs and operation bodies, and one successful
request and reply per operation. Unrelated operations, outer operation
envelopes and HTTP headers are excluded. The catalog is a synthetic RC8 adaptation.
The [earlier catalog](../../conformance/v3/issue-sync/legacy-discovery.json)
is retained for negative tests. Its recorded URL is inert. The checker
verifies consistent local definition references but never follows them. The fixture URI and version select the
experimental contract at `5f099ada` and carry no release designation.

A Go adapter and a Rust provider using a simulated GitHub repository
exercised this contract through a disposable Dolt store. The writer ran
serially. Two local binding views shared one upstream repository. The
harness exercised stale lists, preserved manual blocking and binding
identity, refused reassigned peers and replayed lost replies. Explicitly
removing a blocking edge preserved the parent. A lost upstream response
left an unresolved intent after one upstream effect. These observations
require independent store and dispatch counters to reproduce. Payload
replay alone checks only the four successful exchanges.

Earlier live GitHub tests used a different contract revision. The
recordings here do not establish live authentication, a production
installation, independent remote convergence or multi-writer safety.
