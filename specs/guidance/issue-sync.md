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
