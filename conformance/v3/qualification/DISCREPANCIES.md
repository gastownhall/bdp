# RC7 discrepancy register

Keep each ID stable. Retain the old verdict when a new build changes it.
Use the [pins and acceptance checklist](README.md) and [case index](results.json).
Do not resolve a disagreement by changing an expected answer to the observed
one. Reconcile open questions with the specification owners after the pass.

## Live Issue and Core cases

Every failed or inconclusive case in the index names one primary finding.
An implementation gap here is relative to the target source. It may result
from running an older installation. Retest on matching packages.

| ID | Class and owner | Reproduction and closure test |
| --- | --- | --- |
| B1 | Implementation, Beads | Basic types, fields and edits fault 400. Use the named positive setup and check create, edit and GET independently before scoring dependent probes. |
| B2 | Implementation, Beads | Filtering by updatedAt after 2000 loses rows. Compare returned IDs with independent reads of all three seeded Issues. |
| B3 | Implementation, Beads | Title length 256 gives 503. Require domain validation and absent GET, keeping the 255 control. |
| B4 | Inconclusive due to B1, Beads | Restore passing owner boundary and zero estimate controls, then replay the invalid inputs. |
| P1 | Implementation, Rust | A generic close succeeds despite direct blockers, open children or another holder. Assignment and defer edits also bypass another holder. Require refusal and unchanged whole GET including revision. |
| P2 | Implementation, Rust | Typed cycle, conflict, self, parent, heartbeat and none-ready errors arrive as bare 400. Require the specified failure arm and status. The race produced 200 and 400, not two committed adds. Recheck one winner and each stored owner. |
| P3 | Implementation, Rust | Parent and target traversals lose nodes. Compare both directions and exact occurrence pointers at depth one. |
| P4 | Implementation, Rust | Deferral leaves heartbeat. Require atomic release of all lease fields and a fresh read. |
| P5 | Implementation, Rust | Linked preview and commit report invalid-parameter. Require referential-integrity, unchanged endpoints, then successful retirement after unlink. |
| P6 | Implementation, Rust | The installed update signature lacks ifAbsent. Require a successful fresh allocation and live 412 before credit for incompatible flag refusals. |

## Storage and Model

Use a fresh store for each run. Core operations use named arguments over
POST at the installed operation followed by /-/call. Read stored state with
independent GETs. Keep SQL and native CLI observations outside protocol grades.

- **M1 · implementation, Rust.** GET /-/types reported memory/Policy,
  memory/Constraint and memory/Memory with legacy object authorities. Create
  memory/policy at declared, then use each advertised TypeRef in an is-type
  condition with match is-a. Compare Core list, Stdlib query and count and a
  guarded update. The first three missed it and the write gave 412. Lowercase
  controls matched. Creating by descriptor ID stored an informal name.
  Require exact declared names and defining URIs, both descriptor spellings,
  wrong-authority refusal and unchanged reads.
- **M2 · implementation, Beads.** GET /-/types was empty and point reads of
  sys/packages/memory/Memory, Policy and Constraint gave 404. Creating by the
  Memory member ID resolved a declared type. Verify installation visibility,
  capability declaration, inventory and descriptor GETs together. Query and
  count were unavailable on this profile. Do not infer those results from list.
- **M3 · implementation, both.** Create policy/build with title Migration policy,
  body containing one Markdown line and status ratified. GET with Accept
  text/markdown emits a heading but no title field in front matter. Require
  the visible title once in front matter, escaped heading and verbatim body.
  Check hidden selectors separately.
- **M4 · implementation, both.** A Memory references element with scope
  https://example.invalid/s/, ID target and revision r3 gave 405 on Beads
  and 400 on PostgreSQL. Retest ordinary ResourceRef preservation separately
  from managed local relationship targets. Neither response proves storage.
- **M5 · spec interpretation, Model and Memory owners.** GET at the original
  revision after a body edit and independent metadata edit preserved stored
  content on PostgreSQL but omitted current, isSuperseded and supersedes.
  Resolve the historical computed-field obligation before awarding a pass.
  Beads is unversioned here. A current GET cannot substitute for a pinned one.
- **M6 · implementation boundary, Beads.** A pre-existing task prevents
  provisioning. In the reserved workspace native list, ready, count and
  private-key removal were fenced. A Core-created task remained unchanged
  across Memory edits. Named remote recall, show, list and dep count worked.
  Test native workflows and protected writes in an approved coexistence
  configuration before claiming that gate.
- **T1 · test defect, V3, corrected.** The initial exploratory probe used
  an absent authority when Beads returned an empty type inventory. Replayed
  with the installed Memory operation's packageAuthority and verified the
  explicit pair and descriptor ID. This diagnostic does not replace a trusted
  manifest for release. Keep the M2 finding independent.
- **T2 · test defect, V3.** Early runner startup could leave a detached
  PostgreSQL process or connect to another listener. See [#1050](https://github.com/gastownhall/bdp/pull/1050).
  Require child ownership, cancellation and repeated disposable runs.

### Storage controls

On Beads, read only the disposable issues table. Inspect the native key,
issue_type, title, description, status and metadata. Require the private
$bdp map to carry policy/build, Memory and the exact authority. Confirm
column, missing and overflow title states using a normal title, an omitted
title and 65,536 ASCII characters. Compare title and Markdown body by GET.
Both providers preserved an empty body and the integer 9007199254740993
in public metadata across edits. Neither accepted null title, null body
or empty title. A nullable declared property still needs a separate fixture.
Neither public JSON nor the Markdown or named remote results inspected
exposed $bdp. This is a bounded observation.

### Retest log

- **M1, partial.** On a separate 690fc1c5 build with only the Memory patch
  (SHA-256 `1cf4d1b14a34719e6c500977dced664d1045f930f3681c1ce371a1ceeb18de94`),
  the same fixture yielded identical list and query ID sets and counts of
  1 Policy, 1 Constraint and 7 Memories. All three positive updates succeeded.
  Both descriptor spellings resolved to memory/Memory. Wrong-authority delete
  preview and commit each returned 412 with unchanged GET. The old authority
  encoding and M4 remained. This does not overwrite the main-build verdict.
