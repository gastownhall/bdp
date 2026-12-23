# Keeping beads readable across upgrades

**Design note for review.** The examples use a fictional Cloud package and synthetic data. See the proposed [Protocol index](../../specs/src/protocol.lumen.md#s4-9), [Model registration](../../specs/src/packages/model/model.lumen.md#installation), [Core read contract](../../specs/src/packages/core/core.lumen.md#show-lenses), [administration Calls](../../specs/src/packages/registration/registration.lumen.md) and [portable implementation](../../specs/src/packages/operation/operation.lumen.md#published-implementations). The current generated bundles predate these changes.

When a service learns a new schema, it should still be able to show an old comment, credit its original author and find it under the right issue. It should be possible to prove all three before allowing the first write under the new rules.

## 1. Start with the missing comments

Consider an upgrade where every dependency survives, but labels and comments disappear from issue timelines. The stored records still identify their issue through `body.issue.id`. The new reader finds annotations through `body.target.id`. The database can open successfully and the new reader can still return an empty timeline.

**Proposed first repair.** Trace one original comment from the journal through its point read, the target index, the gateway and the client. Keep its ID, revision and original attribution. Give the new reader a named way to see the old record in the new shape. Rebuild the index from that same interpretation. Compare a scan with the indexed answer before switching traffic.

### Three mechanisms

| Mechanism | What it lets us do |
|---|---|
| Immutable package identity | Recognize the declaration that governed a stored value, even after the local name moves. |
| Durable package registration | Keep releases side by side, record actual imports and carry the definitions through backup and restore. |
| Show lens | Read one existing bead as another declared type while preserving the original record and identity. |

### Where responsibility sits

BDP defines identity, discovery, reads and atomic namespace changes. Providers enforce the contract. Cloud can reuse a portable lens to build indexes. Cloud chooses readers, verifies indexes, admits writers and owns recovery.

**Review scope.** This draft proposes changes to BDP. Sections 2–7 describe the design and its proposed checks. Sections 8–10 apply it to cutover and restore. Section 11 lists readiness tests and review questions.

## 2. Identify the release, then resolve its imports

Imagine that Cloud publishes a type called `CloudTask`. It extends the `Task` type in the Issue package with a customer ticket number. When Cloud ships its first release, the publisher knows which versions of Issue it can work with. It may have no idea which of those versions a particular customer has installed.

A **package definition** is the published document. It declares a package’s name, exact version, authority, imports and members. Its text is immutable. Changing the declaration, even just the range of supported Issue versions, requires another release.

A **package reference** names a dependency. In the Cloud definition the local key `issue` refers to the Issue package and accepts versions matching `^0.2.0`. The author can use that key to refer to `issue.Task`. The reference constrains the choice. It does not install a package or select a particular customer’s copy.

A **package binding** records what a scope actually chose. It gives the Cloud release a local name and records the exact Issue registration used to interpret `CloudTask`. Two scopes can install identical Cloud text and make different valid selections.

### Which identity survives a rename?

Each publisher assigns one canonical authority URI to each package name and exact semantic version. A URI identifies just that release. A mirror preserves it. Clients compare the URI strings exactly. No lookup or URL parsing is needed to identify the release.

| Fact | Example | Who can change it? |
|---|---|---|
| Package release | `cloud` at `1.0.0` | The publisher issues a new release. |
| Package authority | `https://cloud.example/p/cloud/1.0.0` | Fixed for that release. |
| Member name | `CloudTask` | Fixed by its definition, including case. |
| Binding name | `cloud` | A scope administrator may rename it. |
| Resolved import | `issue` selects Issue `0.2.5` | An administrator may explicitly reselect it after validation. |

A stored bead identifies its type by package authority and exact relative member name. If the administrator renames `cloud` to `cloud-old`, the address of the descriptor changes. The stored `CloudTask` still has the same type. The next section shows where the service keeps the two kinds of information.

## 3. Store the registration and its definition

A `PackageBinding` is an ordinary durable bead. Its resource ID belongs to the scope. Its body holds the immutable definition and the local decisions needed to use it. The proposed Lumen declarations use Model’s authority, version and reference types.

```lumen
type ResolvedImport {
  packageAuthority: Authority
  version: SemVer
  binding: ResourceRef
}

type PackageBinding is Bead {
  packageName: LocalName
  version: SemVer
  packageAuthority: Authority
  bindingName: LocalName
  state: "active" | "inactive"
  imports: { ...: ResolvedImport }
  definition: string
}
```

### A Cloud installation

Here is the body of `sys/packageBindings/pb-23`. The indented text under `definition` is the publisher’s Markdown document. Everything around it belongs to the local registration. The package names and release numbers throughout this example are illustrative.

````yaml
packageName: cloud
version: 1.0.0
packageAuthority: https://cloud.example/p/cloud/1.0.0
bindingName: cloud
state: active
imports:
  issue:
    packageAuthority: https://bdp.example/p/issue/0.2.5
    version: 0.2.5
    binding: {id: sys/packageBindings/pb-17, rev: r7}
definition: |
  ---
  package: cloud
  version: 1.0.0
  authority: https://cloud.example/p/cloud/1.0.0
  imports:
    issue: {package: issue, version: "^0.2.0"}
  beadTypes:
    CloudTask:
      refines: issue.Task
      properties:
        ticketNumber: {type: string}
  ---
  # Cloud
  ```lumen
  type CloudTask is issue.Task {
    ticketNumber: string
  }
  ```
````

### Follow CloudTask from the catalog to a bead

Start at `GET /-/packages` to find the stored package definitions visible to you. This is a discovery request. Each result is a whole `PackageBinding` representation, so you get both the publisher’s text in `body.definition` and the exact local selections alongside it. There is no second bead for the definition itself.

Find Cloud 1.0.0 and follow its returned ID. You can now read that one durable registration directly. Its `imports.issue` points to a different registration, `pb-17`. That is where you would look for the definition of the Task that CloudTask extends.

| Read | What the caller learns |
|---|---|
| `GET /-/packages` | The authorized catalog, including inactive bindings, as `seq<rep<PackageBinding>>`. Standard paging applies. |
| `GET /sys/packageBindings/pb-23` | The durable Cloud registration. Its ID survives renaming. A Markdown rendering can show the definition as the document body. |
| `GET /sys/packageBindings/pb-17` | The current Issue registration. Use the recorded revision `r7` to inspect the selection as it was made, where retained. |
| `GET /sys/packages/cloud/CloudTask` | The intrinsic descriptor of the installed type, including its defining authority and member name. |
| `GET /work/42` | An application bead whose declared type is CloudTask. Its body can include `ticketNumber: C-42` alongside inherited Task properties. |

The paths serve different purposes. The service assigns the durable registration an opaque ID under `sys/packageBindings/`. It derives member addresses under `sys/packages/` from the binding name and exact relative member name. Renaming the binding to `cloud-old` moves the type to `sys/packages/cloud-old/CloudTask`. Both `pb-23` and `work/42` stay put.

The service also lists authorized intrinsic descriptors through `/-/types` and `/-/operations`. A caller allowed to use CloudTask may lack access to the source document or its dependency graph. Withhold a binding as a whole when it would disclose hidden information. The caller can still use independently visible descriptors.

### How to tell which thing you are reading

Read the CloudTask descriptor to learn that a ticket number is a string. Read `work/42` to learn that this particular ticket is C-42. Read `pb-23` to learn why CloudTask has all the properties of a particular release of Task. Saving just the descriptor would lose the publisher’s stated range of compatible versions. Saving just the definition would lose the administrator’s choice within that range.

### One declaration, two valid installations

Compare the two import entries for `issue` in the example. The inner reference says “any compatible 0.2 release.” The outer record says “we chose 0.2.5 from this registration.” Scope A might choose 0.2.3 instead. The publisher promises that both choices work with Cloud 1.0.0. The identity of CloudTask is the same in both scopes.

That promise does not guarantee that every value can travel both ways. Suppose the newer Issue release adds an optional property and a writer supplies it. A destination using the older closed schema may reject that value. Show the incompatible field and preserve the input for review. Silently dropping the property would make a later export lossy. A faithful restore must recover the original dependency selections.

### What belongs in the stored text?

If the publisher split Cloud across several files, the registrar resolves includes relative to their documents and assembles one Markdown document. Merge in depth-first order, retain module nesting and normative prose, and keep one front matter block. Reject missing fragments, cycles, repeated includes and duplicate declarations. The result must be readable with the publisher’s registry offline.

Issue remains a separate document. Inlining its selected contents into Cloud would make Cloud’s definition vary between customers. Preserve the published import constraint in the text and record the exact selection beside it. Check the wrapper’s package name, version and authority against the document on registration and restore. Reject any disagreement.

### Can the selected Issue version change?

Yes, through an explicit change to the registration. If the local name `issue` later points to another release, `pb-23` still refers to `pb-17`. To change that selection, the administrator must identify the replacement and show that Cloud and its dependents will still work. Keep enough of the previous resolution to interpret retained revisions. A historical binding pin records the choice that was made. It cannot bring back a retired executable.

### Why limit a scope to one binding per release?

Suppose a scope installed Cloud 1.0.0 twice with different versions of Issue. A reader handed `work/42` would know Cloud’s authority and member name. It would have no evidence of which inheritance chain to use. Choosing the first registration would make interpretation depend on catalog order.

**Provisional simplification.** Allow one non-retired binding per authority per scope, counting inactive bindings too. Install different releases side by side. Use a disposable scope to test another resolution of the same release. An explicit change to a recorded selection must revalidate dependents and retain the previous selection for any promised historical reads.

## 4. Change registrations through three operations

A service with a fixed catalog can offer discovery alone. A service that lets customers manage packages can expose three ordinary Calls through an optional administration package. The example below uses the proposed [registration package](../../specs/src/packages/registration/registration.lumen.md). A deployment can restrict direct Core writes to bindings. Every admitted path, including privileged import, must enforce the same checks.

| Call | What the administrator supplies and receives |
|---|---|
| `registerPackage` | Supply the exact release authority, requested name, initial state and any explicit import choices. The service validates the trusted document, allocates a stable ID and returns the binding with all selections filled in. |
| `configureBindings` | Supply guarded changes to one or more binding IDs. Change names, activity or specific import selections in one transaction. Return the resulting bindings in request order. |
| `deregisterPackage` | Supply an inactive binding ID and its expected state. If nothing still needs it, retire the binding and report its identity. Leave application data alone. |

### How a dependency is selected

Suppose the administrator registers Cloud while both Issue 0.2.3 and 0.2.5 are installed and eligible. Each satisfies the published constraint. The service must refuse the ambiguous request. The administrator can choose `pb-17` explicitly for the import key `issue`. A deployment tool may help choose, but its answer goes through the same checks.

When exactly one eligible registration exists the service can select it. When none exists, report the unmet requirement. Never choose the latest version by default, install software as a side effect or disclose hidden candidates. Verify the package identity, version, authority and required dependencies for every selection. Reject unknown import keys and cycles.

### What a binding change commits

Check guards against one starting state. Use binding revisions where available. Otherwise check the expected registration facts in the transaction. Validate the proposed final names, member paths, dependencies and required handlers together. A second reference to the same binding in one change set is an error. Publish the bindings and discovery results together or leave everything as it was.

One change produces one resource event per changed binding where Changes is offered. Intrinsic descriptors are derived from the registrations. They contribute no separate durable events or backup rows. A no-op produces no changes.

### What happens to the old beads?

Installing Issue v2 leaves Issue v1 and all of its instances alone. Both releases can be active at the same time under different binding names. Applications can continue to create and use v1 Tasks while a second reader starts working with v2. Choosing when to stop creating v1 data is a separate administrative decision.

| State of the old binding | What remains available |
|---|---|
| Active | Authorized clients can discover its types, call its operations and create, read, edit or delete instances under the ordinary rules. This remains true when another release is active. |
| Inactive | Keep type descriptors discoverable and existing values readable. Ordinary guarded edits and deletes still apply. Withdraw public operations. Refuse creation, creation by upsert, revival and retyping into the inactive release. |
| Retired | The binding leaves the current catalog. Reach this state only after proving that dependents, retained values, restores and retries no longer rely on it. Retirement never converts or deletes a customer’s data. |

Deactivation frees the former binding name. Give the inactive registration a different, available name in the same change. This keeps its types addressable. Reserve each name once across both active and inactive registrations. Reactivation requires an explicit, validated change.

A service may need an old write handler internally even after it stops accepting public Calls to that handler. If it cannot enforce that behavior for existing instances, refuse deactivation. A dependent that only needs an old type can keep using the registration. If the dependent still calls a withdrawn operation, keep that operation available through a compatible active installation or block the switch.

For example, a customer may still need to correct the title of an existing v1 Task after the cutover. An ordinary authorized edit can do that. An upsert against an absent ID would introduce a new v1 instance and must fail. Retrying that request through a generic write path must yield the same refusal.

### Where registration stops

Imagine a stored comment written under the earlier Issue contract. At the moment the new reader goes live, its bytes still contain `body.issue`. The reader expects `body.target`. Moving a binding has changed which operations a new request can reach. It has done nothing to translate that comment. An ordinary read still yields its stored type, and a type filter for the new kind alone can still miss it.

We need a way to ask for the new representation without first rewriting the historical record. That is the job of a Show lens.

## 5. Read an old bead through a Show lens

Suppose a reader already knows the ID of the comment. It needs to display it alongside comments authored yesterday. The old and new records mean the same thing to the reader, but each has a different type and a different way to identify the issue it belongs to.

A **Show lens** is a named, readonly operation that accepts a reference to one existing bead and returns a representation of that same bead in a declared target type. The provider can supply native code or use the portable definition in §6. The package author marks an ordinary operation with metadata. The Lumen spelling here is illustrative.

```lumen
---bdp.lens.name: legacyComment
---bdp.lens.from: legacy.IssueComment
---bdp.lens.to: annotation.Comment
---bdp.lens.operation: show
readonly operation showLegacyComment(target: ref<legacy.IssueComment>)
  -> rep<annotation.Comment>
```

### How a reader chooses a lens

Resolve `legacy.IssueComment` and `annotation.Comment` using the defining package’s recorded imports. Check the exact authority and member at both ends. Check that the operation is readonly and that its signature agrees with the declared roles. Reflect the resolved attributes in operation metadata so a reader can discover the operation and invoke it by its installed ID.

Two implementations might understand the same legacy shape. One could require a verified original author while another could be intended only for records that passed an earlier reconciliation. The endpoints alone cannot tell Cloud which contract to use. Identify the lens by its defining package authority and declared lens name. Reject duplicate Show roles for one such identity. Allow different named lenses for the same pair.

Cloud chooses a lens as part of its reader configuration. Record the selected identity, resolved imports and implementation build with each materialization. A new lens appearing in discovery must never silently change a running reader. A client that already knows the operation can issue a normal Call. A service can adopt this design without adding a universal CLI selector.

### What does the reader get back?

Take `comment-9` at revision `c1`. The old body points to `task-42` through `issue`. The lens returns the same scope, ID and revision, with the target type and authority and a body pointing to `task-42` through `target`. Keep original authorship separate from the identity of the copier. If evidence is missing, flag the record for review.

### What does a revision pin freeze?

A pin fixes the version of the stored source. The service must read exactly that version or fail. It evaluates the currently selected implementation under the caller’s current permissions. A pin on a related reference fixes that reference too. An unpinned reference resolves when the reader asks, just as it does for computed properties.

Imagine a second lens that presents a Task together with its visible annotations. Editing the Task changes its revision. Adding a related comment can change the answer without changing the Task’s own revision.

| When | Observation |
|---|---|
| T1 | Task r1 has the title “Fix login”. |
| T2–T4 | A label is added. The title becomes “Fix authentication” at r2. A comment is added. |
| T5 | A lens that includes related annotations reads r1. It returns “Fix login” and the currently visible label and comment. The revision remains r1. |

At T5 the reader can still ask for a normal read of the old Task. Neither reading through a lens nor changing which lens the application selects converts its stored type. An application that needs a durable conversion must plan and authorize a separate write.

### Why the revision and the validator differ

The stored revision answers “Which version of the Task did I read?” An HTTP validator answers “Can I reuse the representation I cached?” If the caller loses permission to see the comment, the second answer must take that into account, even when the Task is still at the same revision.

A response validator covers the returned representation. The same pin can yield a different response later. A lens read creates no revision or change event. Reproducible replay requires Cloud to freeze related inputs, interpretation and implementation at a consistent source snapshot.

The first repair can be small. Cloud can implement the named operation and use the same conversion in its index builder. Other services can implement the same contract independently. The next section explores how they could share the transformation itself.

**First scope.** Show only. No generic type override, write-through lens, lens-aware query, automatic composition or historical scope selector is defined in this specification.

## 6. Give an operation a portable implementation

A Cloud materializer should be able to read the same rule that a service uses to present an old comment. **The Operation package defines how to express that rule.** The lens requires no expression language or interpreter in Model.

| Layer | Responsibility |
|---|---|
| Model | Describe the operation’s identity, signature and guarantees. A client can discover and call it without understanding the implementation. |
| Operation package | Import Model and Core. Define optional implementation metadata using the existing Expression and Block forms. |
| Lens declaration | Identify the source, target and Show role. Bind the transformation to the named operation and its resolved imports. |

### A portable version of showLegacyComment

This proposed metadata travels with the declaration in the package definition. Model’s Operation record stays unchanged. For this Show convention the host supplies `src` and the expression produces the target body.

```text
operation.implementation:
  kind: expression
  expr:
    kind: record
    fields:
      target: {kind: bindingRef, name: src, path: [body, issue]}
      author: {kind: bindingRef, name: src, path: [body, author]}
      body:   {kind: bindingRef, name: src, path: [body, body]}
```

1. The caller supplies the reference declared in §5. The host resolves the requested revision, checks access and verifies the source authority and member. Only the host can bind the authorized representation to `src`.
2. Evaluate the expression once. Preserve the comment text and original author. The issue reference becomes the target. A missing author fails the path lookup. Explicit null reaches target validation, which rejects it where a string is required.
3. The host preserves the authorized envelope, including identity and revision, supplies the declared target type and authority, and validates the complete result. The transformation cannot manufacture a new ID or claim that the copier wrote the comment.

### The same boundary for computed properties

Model declares a property computed. An optional layer above Model can supply its computation. Core filters and Stdlib queries keep their existing contracts. Any translation to Operation expressions belongs in that higher layer.

## 7. Run the same rule inside or outside the service

For a record already in hand, the common case is a local evaluation. A conformance runner or materializer can interpret the package definition outside the service. A provider can interpret it, compile it ahead of time or translate a supported subset into a store query. None of these choices requires a public `eval` endpoint.

### What the host must establish

A materializer may reuse a source record only when it can establish the same authority, revision, visibility and read shape. Pin the definition, resolved imports, transformation, evaluator build and input snapshot. For reproducible replay, freeze related inputs too. Live reads still follow §5. Stop if a required input is unavailable.

A compiler translating the rule to the store must preserve values, missing versus null, ordering, authorization, limits and failures. Compare it with an independent interpreter before using it to build an index. A binding change invalidates plans that depend on the old resolution.

### Why unrestricted blocks need a separate check

A Show lens reads state. Its inner expression can be pure. When more reads are needed, an Operation `Block` can bind a Core Show result to `src` and return a record through `Block.result`. A pure `eval` cannot itself perform that read.

General `exec` permits writes. A nested branch could change an unrelated bead and still return the expected comment. **Checking the result alone misses that write.** Start with call-free expressions and trusted native implementations. Admit blocks only with verified readonly behavior across every branch and callee, plus runtime enforcement.

### How to test a store translation

Use the same synthetic label and comment inputs in an independent interpreter and the proposed store implementation. Compare decoded values, including nested metadata and attribution. Exercise an absent author separately from an explicit null. A database path lookup can turn an absent key into a null value while building the target record. Check path presence before constructing the result or the two implementations can disagree on which records to accept.

Include a branch that attempts to write an unrelated record and returns the expected comment. Require refusal before effects and verify the unrelated record is unchanged. Run positive controls under each authorized caller and check a second caller with restricted visibility.

## 8. Switch a namespace without rewriting data

Each registration owns the member namespace `sys/packages/{bindingName}/{memberName}`. The relative member path keeps its exact spelling and any nested segments. Changing the binding moves all member addresses together. The durable ID stays fixed. No stored member address map or Alias bead is needed.

### An upgrade from Issue v1 to v2

Here v1 and v2 are illustrative package releases. The old registration ends in `pb-17` and the new one in `pb-42`. Both packages declare Task and close.

| Step | pb-17 · Issue v1 | pb-42 · Issue v2 |
|---|---|---|
| Start | issue · active | Absent |
| Stage and inspect | issue · active | issue-next · inactive |
| Switch in one Call | issue-v1 · inactive | issue · active |
| Reverse if needed | issue · active | issue-next · inactive |

The switch uses the binding revisions observed during staging. Cloud’s recorded import still selects `pb-17`. Reselecting that import would require its own explicit change and validation.

```yaml
changes:
  - binding: {id: sys/packageBindings/pb-17, rev: r7}
    bindingName: issue-v1
    state: inactive
  - binding: {id: sys/packageBindings/pb-42, rev: r2}
    bindingName: issue
    state: active
```

After the switch, `sys/packages/issue/Task` describes v2. The old type remains at `sys/packages/issue-v1/Task`. A fresh Call to `sys/packages/issue/close` reaches v2. A retry with an accepted v1 key must use its recorded contract and settlement. Never dispatch that retry to v2. A first attempt by an old, unguarded client has no such protection.

### What can block the switch?

A consumer pinned to v1 can keep using its declarations. If it still calls a withdrawn operation, retain an active v1 surface at a compatible route or block the switch. Test actual old clients, including legacy RPC routes and their original contracts. A new address alone cannot rescue a client that calls a fixed old URL.

Reverse the switch with fresh guards. Keep any v2 writes readable and preserve outstanding receipts. Once v2 writes exist, switching the name back is insufficient for writer rollback. Keep incompatible writers fenced until a compatible reader and writer pair has been verified.

## 9. Verify the new reader before cutover

A Show lens can make a point read correct while a list still misses the same record. The lens takes one reference. A scope query must first decide which records to consider. Cloud must select the interpretation for the new reader and use it consistently when scanning records, building indexes and serving requests.

### One record through both paths

The sample shows a legacy comment copied into a journal. These are selected fields from a synthetic fixture. The migration account wrote the copy. The comment credits `writer-1`.

```yaml
stored:
  id: {id: comment-9, rev: c1}
  body: {issue: {id: task-42}, author: writer-1, body: "Ship Friday"}
served:
  id: {id: comment-9, rev: c1}
  body: {target: {id: task-42}, author: writer-1, body: "Ship Friday"}
```

Require the same comment exactly once in a scan and in the target index for task-42. Keep two different IDs with identical text. Preserve append order. Compare an authorized reader with a reader who cannot see the comment. Recompute derived lists from visible records. Do not promote a stale stored summary or substitute the copier's identity.

### How a correct point read can still hide a comment

Suppose the service starts by asking the new index for all records with `body.target.id` equal to `task-42`. The old comment is never selected, so the lens never runs. The UI can display `comment-9` when addressed directly and still show an empty timeline for the task.

Build the comparison scan from every eligible stored kind. Admit old records by their verified source identity, apply the chosen lens, and test membership on the result. For native target records use their existing representation. An optimized index may read `body.issue.id` directly for a verified old shape if its answers match the scan. Count and report any record with no verified interpretation.

### How to tell where a comment disappeared

| First discrepancy | What to check next |
|---|---|
| Journal has the ID, direct read misses it | Check the source authority, selected revision, reader and caller visibility. |
| Direct read succeeds, scan misses it | Check which stored types enter the scan and whether filtering runs before translation. |
| Scan succeeds, index misses it | Inspect the derived target key and the last commit the builder processed. |
| Index contains it, client omits it | Compare the gateway response with what the client decoded and displayed. |

### A safe sequence for the first rollout

The index builder needs to prove two different things. First, the new reader answers correctly for a fixed source snapshot. Second, no write accepted while the index is being built will escape that check. The reader switch and the decision to allow new writes can happen at different times.

1. Inventory the stored kinds and writer versions, including retained history. For each, name the admitting reader and the evidence used to identify it. Block on an unknown shape. Pin the package resolutions, lens definition, evaluator build, index rules and source commit.
2. Build the new index alongside the serving index. Catch up in commit order. Compare the full set of IDs, values, memberships and ordering at the same commit. Keep the old reader available. A mismatch stops promotion.
3. At the final handoff, pause or fence every writer, including legacy and direct store paths. Reconcile through the final head. Switch readers only if that head and the previous serving generation still match the plan. Let in-flight reads finish on their original generation or fail explicitly.
4. Authorize the new write policy separately. Check it at commit time. Restart between steps and prove that an old writer still cannot commit. After a v2 write, require verified backward readability or a rehearsed recovery path before reopening v1 writes.

### Rehearse a failure at the boundary

Suppose the index has caught up through commit 218. A legacy gateway accepts one more comment at 219 just before the fence closes. A count taken at 218 can be perfectly accurate and already obsolete. Record the final committed head after fencing the gateway. Require both the comparison scan and the candidate index to include 219 exactly once before permitting the switch.

Repeat the exercise with a crash between committing the change and saving the builder’s checkpoint. After restart, replay may encounter the same commit again. The result must contain one occurrence of its comment. A different comment with identical text must survive as a distinct occurrence. Use the source identity and commit evidence to distinguish the two cases.

### What to retain for rollback

Keep the last verified reader and its index together with the exact source commit each one covered. Record the first commit that admitted a v2 write. If the earlier reader cannot interpret that write, restoring its old index alone would hide committed work. Reconcile from the retained source through a compatible reader before serving that range again.

**If the check fails**, keep the journal intact. Before activation, continue serving the verified generation. After activation, hold incompatible writes and reconcile the actual committed head before deciding which generation can safely serve it.

## 10. Restore the definitions with the data

Under this proposal, ordinary export carries durable registrations. Each one supplies its package text and exact dependency selections. This lets an authorized recipient reconstruct what a declaration meant with the registry offline. Verify each required handler or portable implementation before activation. Import alone never authorizes execution. A transient lambda ID cannot stand in for a published definition.

### A restore rehearsal

1. Capture a consistent export. Preserve the original bytes, scope, history range and source snapshot. Identify records written before PackageBinding existed using verified release evidence. Never guess from today's namespace.
2. Stage registrations by stable identity before resolving imports. A consumer may precede its dependencies in a current-state backup. For history, preserve transaction boundaries and the selection that applied when each value was written.
3. Check the trusted publication, version, import constraints and exact selections. Reject a conflicting declaration, missing dependency or unresolved include. A newer satisfying release cannot substitute for a recorded selection.
4. Rebuild intrinsic descriptors and indexes. Verify IDs, stored properties, references, label membership, comment order, attribution and earlier pins against independent source observations. Check current computed fields separately.
5. Interrupt and resume from a recorded checkpoint. Replaying the same input must preserve the verified result without duplicate writes. Expose the restored scope only after the required checks pass.

### When is it safe to deregister?

A current export omits retired registrations. A historical export can include a tombstone without the older document needed to interpret a value. Keep the old registration inactive when it holds the last recoverable copy. Before retirement, demonstrate that remaining imports, promised reads, backup restores and pending retries still work. Repeat the offline restore test after history compaction.

### What the Cloud archive still needs

Empty backups from different format revisions can have identical boundaries. Record the stream format, producer, snapshot, digest and covered history in the Cloud transfer manifest. Optional BDP header or trailer metadata cannot select a decoder because importers must ignore it for processing.

Keep the native archive until the promised recovery path has been demonstrated. Specify which branches, merge parents and commits will be queryable online. A first-parent export alone cannot establish complete graph recovery. Preserve the original data separately from any export translated for a new reader.

## 11. What would establish readiness?

Start with disposable fixtures. Compare the journal, a direct read, a scan, the rebuilt index and the client output against independently established expectations. These are proposed acceptance tests. None constitutes a production qualification result.

| Exercise | Evidence required before proceeding |
|---|---|
| Recover old annotations | Follow one label and one comment end to end. Reconcile the full visible population, order, authors and links. Verify the original dependency set. Detect duplicate edges without silently collapsing them in an index. |
| Check a pinned lens | Change the head, add related data and vary permissions. Verify the old stored title, current authorized annotations and unchanged source. Refuse an unavailable revision. |
| Rebind under load | Race two guarded changes. One wins. Check both inventories and the change log. Retry a previously accepted Call after the switch. Verify zero effects on the replacement handler. |
| Restore offline | Include a nested fragment and a separate package. Reopen the original selections with the registry unavailable. Repeat after interruption. Withhold one definition and verify explicit refusal. |
| Reverse after a write | Make a v2 write, interrupt the rollout and restart. Demonstrate that a stale v1 writer cannot commit and that both generations of data remain readable. |

### Questions for implementers

1. Which original IDs, historical pins and old client routes must remain usable? Could an existing v0 caller reach a new handler without discovering the change?
2. Can the first cutover pause writes? What is the maximum tolerable pause? If writes must continue, which component can reject stale writers at commit time?
3. Is one registration per release per scope enough? Is there a real need to stage the same release twice with different imports against one live store?
4. Which history must be queryable online, and which can be recovered from a verified native archive? Who can approve an explicit loss or unresolved attribution?
