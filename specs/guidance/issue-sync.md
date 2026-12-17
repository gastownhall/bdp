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

Record the provider and adapter revisions, field coverage, exact installed
member names and changes to each store. Distinguish live tests from doubles.
