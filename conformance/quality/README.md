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
| effects.txt | `python3.11 -B conformance/v3/revision_effects.py` | Synthetic state comparisons detect missing or unexpected writes. The fresh unkeyed fixture requires empty receipts and a boolean bystander observation in both snapshots. |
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

## Independent advisory replay

The pilot reporter and its controls can change together. A reviewer should use
a separately reviewed, pinned copy of shadow.py from outside the candidate.
Run in an isolated environment with Python 3.11 and the trusted reviewer's
jsonschema 4.25.1 installation. Keep network access off for replay and apply
resource limits to untrusted data. The reader uses only fixed paths in the
local Git object database. It checks the full RC8 source and payload roster
for each profile. New paths require independent review of the roster. It does not check out or import candidate code.

From the repository containing the candidate objects, set REVIEW to the
absolute directory of that independent copy and HEAD_SHA to a full commit ID.

```sh
(cd "$REVIEW" && python3.11 -B shadow_controls.py)
python3.11 -I -B "$REVIEW/shadow.py" "$HEAD_SHA"
```

For the control suite, run from the trusted directory with a clean Python
environment and use `python3.11 -B shadow_controls.py` so it can import the
adjacent reader. Run the reader itself with isolated imports.

For a hosted comparison, use the GitHub Actions run from the exact PR,
repository and workflow. Check the current base, head and attempt separately.
Download its metadata and digest-identified archive from GitHub, never from a
link supplied in a report. Use a fresh private folder. Do not extract the zip.

```sh
api=repos/gastownhall/bdp/actions
gh api "$api/runs/$RUN/jobs" > "$OUT/$RUN-jobs.json"
gh api "$api/runs/$RUN/artifacts" > "$OUT/$RUN-artifacts.json"
artifact=$(jq -er '.artifacts | select(length == 1) | .[0].id' "$OUT/$RUN-artifacts.json")
gh api "$api/artifacts/$artifact/zip" > "$OUT/$RUN.zip"
python3.11 -I -B "$REVIEW/shadow.py" "$HEAD_SHA" --folder "$OUT" --run "$RUN"
```

Only credit a successful full invocation. A missing record, stale snapshot,
failed step, unsupported archive format or reader error needs investigation.
The replay independently evaluates 56 typed inputs. It checks the identities
of two additional shared rows and six blocked layers. It checks the presence
of the other three files, without attesting their contents. A matching answer
cannot prove which inputs the reporter actually ran. No reflection, HTTP,
state, client, provider or interoperability pass follows.

### Shadow measurement

Keep one record per PR, head, base, body digest, closure snapshot, policy,
exception set, run and attempt. Track integration evidence separately.
Compare with a matching baseline. Keep inherited gaps visible without treating
them as new failures. Record incomplete and skipped runs in the denominator.
A changed policy, input or base requires another review. Always check legacy
catalogs even when both current manifest digests agree.

For prospective grading, a non-author records the expected obligations and
their timestamped digest before seeing results. Separate real defects from
injected faults. Record misses, false alarms, ungraded cases, runtime and
reviewer minutes by check and change class. Unknown paths or uncertain effects
require broader review. No automatic merge, closure or policy change follows.

The reader requires distinct completed jobs, completed steps, positive integer run and attempt identifiers, consistent runtime versions and the expected blocked observations with empty references. Verify the actual attempt independently. Matching job metadata alone cannot bind a downloaded artifact to an attempt. The inventory check verifies presence of the three companion files. Review their contents separately before relying on them.

### Submitter feedback

On each push, open, reopen or edit, check the latest Revision evidence pilot
run. New or changed stale inputs and newly failing #1329 cases produce
file annotations and summary entries. Unavailable comparisons are flagged
without assigning blame. Identical failures on the event base appear as
notices. Stale locks prevent schema comparison. For a source-only change,
link the exact integrated regeneration for review. A corrected head gets
a fresh result. Old run annotations remain in history. No PR comments,
notification delivery or merge restrictions are configured here.
