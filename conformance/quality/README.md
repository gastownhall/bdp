# Revision target evidence pilot

This read-only report follows [#1329](https://github.com/gastownhall/bdp/issues/1329)
through [unpinned references](../../specs/src/packages/core/wire.lumen.md#unpinned)
and [Core writes](../../specs/src/packages/core/core.lumen.md#write-atomic).
It reads the actual Show, Update and Delete argument schemas in both
checked-in profiles. It never invokes a product or contacts a provider.

From a clean checkout with Python 3.11 and the pinned
[client dependencies](../v3/client/requirements.txt), save the report
outside the input directories. Use the same checkout and interpreter
to verify it.

```sh
python3.11 -B conformance/quality/revisions.py > revisions.json
python3.11 -B conformance/quality/revisions.py --verify revisions.json
python3.11 -B conformance/quality/controls.py
```

The pull request job uses the exact head, read-only repository permissions
and no persisted checkout credential. It posts a summary and saves the
JSON as the revision-evidence artifact. It is independent of required CI.
A green workflow, a missing artifact or a failed setup cannot count as
proof. Inspect the actual rows and the control step.

## Reading the report

Each array element has a stable id, issue, clause paths, layer,
requiredCapabilities, owner, command, expected observation and evidence.
The evidence includes the verdict, observed result, references and the
exact inputs. Resolve paths against the recorded commit. A null command
means no eligible public run is attached. The compiler pin is the declared
producer. This check consumes its outputs. Generation reproducibility
and signature fidelity need their own checks.

Each profile has 28 cases and one shared assertion from
[public_set1](../v3/public_set1.py). Show allows an omitted revision or
a string pin. Update, Delete preview and Delete commit require omission
with and without a separate guard. Null and false never substitute for
omission. An otherwise correct rejection is blocked if the corresponding
omission control fails. The CLI exits nonzero on incomplete or failing
schema checks. Verification recomputes all rows and compares typed JSON
including identity and case coverage. It never runs a command taken
from a supplied file.

| Verdict | Meaning |
|---|---|
| passed | The named layer met its expectations on the recorded inputs. |
| failed | A check or its integrity condition failed. |
| blocked | A prerequisite or independently attributable observation is missing. |
| unsupported | Reserved for a demonstrated lack of an optional capability. |
| out-of-scope | Reserved for work outside the declared claim. |

Only the first three verdicts can arise in this pilot. A schema pass cannot
substitute for a live descriptor, an HTTP request, unchanged durable state,
an implementation or a matched client and service run. The last six rows
remain blocked. They require separately identified builds, profiles,
capabilities and observations. Synthetic state mutations can test an
observer without proving any service performed the expected writes.

The controls remove a row, duplicate one, substitute a stale commit,
confuse 1 with true, transfer a schema observation to a provider,
supply a wrong manifest pin and try a validator that rejects every update.

## Contributing evidence

Link the issue and clause in the PR. For each claim give the input commit,
profile and manifest, required capabilities, command, positive control,
destructive contrast, expected observation and actual result. Link the
artifact for that run. Record missing observations as blocked. Distinguish
a failure already present on the base from a change introduced by the PR.

Use the four files in the advisory artifact independently. Check the
outcome of each step before relying on its output. A failed process can
leave a partial file. The JSON report retains the six blocked rows even
when every offline example passes.

| File | Reproduce from the repository root | What it can demonstrate |
|---|---|---|
| revisions.json | Run the report and verification commands above | Actual schema acceptance on both profiles |
| fidelity.txt | `python3.11 -B conformance/v3/revision_fidelity.py` | Inherited revision restrictions and pinned Show survive the compiler checks. Live reflection requires separate trusted descriptors. |
| effects.txt | `python3.11 -B conformance/v3/revision_effects.py` | Synthetic state comparisons detect missing or unexpected writes. Supply receipt and bystander observations in both snapshots. |
| wire.jsonl | `node conformance/rc8-client/revision-wire.mjs` with Node 24 | [Synthetic route contrasts](../rc8-client/revision-wire.md). The source pin identifies the fixture contract. Use the job head for the runner. |

A real implementation claim needs identified client and service builds,
the mount and capability snapshot, raw application attempts and outcomes,
and independent before/after observations for effects. Label whether
dispatch was directly observed. A 400 alone cannot prove when a request
stopped. Never transfer a synthetic pass to a live row.

## Rechecking issue closures

Review the PR description, destination and GitHub's closing references on
opening, after edits or retargeting, and again immediately before landing.
The advisory job refreshes the snapshot on PR edits even at an unchanged
head. Recheck manually if it is missing, incomplete or stale.

```sh
gh pr view "$PR" --json headRefOid,baseRefName,baseRefOid,body,closingIssuesReferences
```

Read each issue's acceptance criteria and compare them with the evidence
for the actual integrated tree. Inspect closing keywords in the description
and commit messages even when the list is empty. A change from a stacked
base to the default branch can activate them. For partial coverage use
a related issue link and name the remaining work. After landing, verify the
resulting tree and its checks before crediting the issue. The advisory jobs
cannot edit or close issues.
