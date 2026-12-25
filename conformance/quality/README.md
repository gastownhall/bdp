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
