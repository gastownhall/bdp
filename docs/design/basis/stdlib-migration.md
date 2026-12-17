# Moving Beads commands out of proposed

Working plan for the native and projected clients. The proposed catalog remains a
compatibility fixture. A command graduates when both clients use its installed
contract against a real provider with proposed absent, and CI verifies the
requests, results and effects. Existing compatibility tests also stay green.
Track server implementation, CLI coverage and removal of draft declarations
separately.

## First complete the Core reads

- **Show.** Identify Core by authority and member name. GET each target in its
  own scope with its exact revision and optional selection. Test a rebound
  package, conditional reads, duplicate positions, aliases, individual 404 and
  410 results and input order across services. Never retry a missing revision
  against current. Refuse Call for Core show. An unrelated operation named
  show keeps its own binding. No common snapshot is implied.
- **List.** Verify the installed operation's own restrictions. Test a mixed
  inventory and an issue-only view. Bare list can use a service's default
  inventory. Preserve explicit filters, sorting, selection and limits or
  explain the unsupported request. Never derive Call limits from enumerate.
  Exercise zero, omitted and excessive limits and check for truncation.

## Subsequent tranches in order

| Tranche | Acceptance cases |
| --- | --- |
| Revisions, history, versions | Compare revision IDs and order across continuation boundaries. Read an earlier revision after a later edit. Exercise retired resources and unversioned scopes. |
| Import and export | Keep legacy Beads formats readable and writable by the native CLI. Use explicit formats for ambiguous input. Round-trip legacy and new fixtures through disposable stores. Distinguish whole-store backup and restore from selected rows. Reject lossy conversion before writing. |
| bd alias | Exercise creation, lookup, retargeting and removal. Distinguish the stored alias from its target. Reject alias chains and foreign targets. |
| Count | Compare to the complete corresponding filtered list, including zero and multiple pages. |
| Search | Verify advertised modes, ranking, limits and refusal of unsupported modes. |
| Query | Preserve boolean grouping and traversal semantics. Reject unsupported predicates without broadening the result. |
| Graph | Verify direction, relationship type, depth, shared nodes and cycles. Distinguish truncated traversal from a complete graph. |

## Generic relationships under bd link

Proposed command mapping. Keep the existing positional order. In the default
Beads case, `bd link A B` means B blocks A.

| Command | Installed member | Behavior |
| --- | --- | --- |
| `bd link SOURCE TARGET` | `stdlib/relationships/add` | Same invocation as explicit add. Preserve the existing default and --type behavior. |
| `bd link add SOURCE TARGET` | `stdlib/relationships/add` | Bind both positional refs and pass the remaining applicable Core create inputs. |
| `bd link update RELATIONSHIP` | `stdlib/relationships/update` | Address the relationship itself. Check guards and ownership. Preview changes to deletion behavior before committing. |
| `bd link remove RELATIONSHIP` | `stdlib/relationships/remove` | Remove the edge by reference. Preview by default. Keep confirmation separate from cascade consent. |

Removing an edge must never imply deleting either endpoint. Show the affected
closure and blocking references before destructive changes. Recheck guards at
commit. Test shared descendants, stale previews and endpoint survival.

Keep `bd dep` (including relate, unrelate, tree and cycles) and `bd children`
in Issue. Those commands know about blocking and parent-child semantics.
Start with one generic graph traversal. Evaluate `bd link graph`, `tree` and
`cycles` as views over it. Add a dedicated operation only if the view needs
server guarantees the traversal cannot supply, such as a complete cycle
check on a graph larger than the traversal bound.
