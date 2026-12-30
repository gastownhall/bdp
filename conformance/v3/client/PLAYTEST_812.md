# RC8.1.2 CLI cases

These opt-in vectors for playtest:8.1.1-1
exercise the revised projections in #1429, #1431, #1432 and #1435.
They do not modify the frozen profile or establish any product result.

From conformance/v3/client with Python 3.11:

```sh
python3.11 -B -m unittest witness.test_playtest_812
python3.11 -B -m witness.playtest_812
```

## Evidence contract

Use one complete batch per client, service and mount. The installed predicate
fixtures select POST explicitly and lack intrinsic equivalence. Check
eligible structured GET separately with the combined gate. Use the same saved
scope throughout each workflow. Use both ordinary and explicit Core forms.
Capture every application attempt in order, including refused requests and
fallbacks. Keep discovery evidence separately. Verify the resolved binding,
origin, operation ID, method and mount before normalizing to the operation
name. Preserve exact argument keys, order within arrays and JSON types.
For direct Show decode the URL target and single select query value.
The Show fixtures offer direct GET for ordinary reads and an installed
POST binding for explicit reads. Call arguments exclude the outer envelope.

Supply the observations keyed as in cases() to check(). Keep original
streams, requests and state separately. Compare successful read output to
the server result before reducing to fixture aliases. A client that hides
rows or fields locally fails even if its final output looks correct.
Check refusal output against the actual Problem before retaining status
and the indicated kind. Diagnostics list the required conflicting options
found as distinct option names in stderr. An unsupported fixture blocks
its cases. Never populate missing observations from the expected vectors.

## Fixture profiles

* #1429 uses a fresh Note with a valid empty body. Verify availability
  and successful readback independently. Preserve the decoded prefix
  literally. A nonempty suffix is mandatory. Both notes42 and notes/42
  start with notes, but only the latter starts with notes/. No path
  normalization, slash insertion or fallback from exact to allocated.
* #1431 uses PATH OP JSON. For example,
  `bdp list --where 'count = 43'` and `bdp core list --where 'count = 43'`.
  Repeated flags and inline `and` append conditions. Preserve quoted
  strings and literal keys. Use population() with dynamic properties
  in the given fixture order. For numbers use its first three rows.
  Compare and ordered have no hints. Ordered permits selection. Hint
  declares --count as numeric body.count equality. Disabled advertises
  no conditions. No-compare offers only has. Outside-cheap executes and
  outside-refused returns 422 for the same out-of-set field. Neither
  authorizes dropping the condition. Compare-refusal returns 403.
  Nested allows not and compare. Not-only and compare-only each disable
  one required kind. Negating equality includes absent fields.
* Intrinsic provides only bootstrap List. Query entries are decoded
  name and value strings, including JSON quotes for string equality.
  A generated flag requires a trusted declaration. Never silently narrow
  is-a to exact or fall back from an explicitly bound Core command.
* #1432 uses one Note named item with title A, count 43 and extra true in
  its body. Normalize the ID envelope to its alias. Select permits both
  local expansion names, absent in this row. Check the expansion array
  on the wire, without inferring successful reference expansion.
  No-select disables List selection only. Both Show routes still accept their own selectors. Select-refusal answers 403 forbidden. Reject
  projected --select even alone. Preserve generic JSON Call arguments
  at the fixture's advertised POST paths actions/show and actions/list.
  Use the pinned CLI name=JSON form. Compare {} and {"include":[]}
  independently. For example, build an argument array in Bash.

```bash
fields=(--include /body/title --include /body/count --omit /body/count)
bdp show item "${fields[@]}"
bdp list --include /id
selector='{"include":[]}'
bdp call actions/list --arg-json "select=$selector"
```

* #1435 uses fresh equivalent branches for each commit or refusal.
  Preview with JSON output, extract outcome.value.affectedToken and pass
  that exact string to check(token=..., revision=...) with the observed
  live target revision. Replay the same token in the same scope against
  item. Membership includes one dependent child. Withhold consent in
  no-consent. In changed, change dependent membership after preview
  without changing the target revision. Require a 412 and no automatic
  retry. Review a fresh preview before another human decision.
  Unguarded advertises ifAffected false. Normalize affected references
  to IDs after checking preview references are unpinned and versioned
  commits return tombstone pins. Record effects from independent state
  before and after each command, ordering target first. Keep output
  mode fixed outside the shown argv.

Help cases require contextual human review. Supply each command's actual
argv and text to check_help() with excerpts mapping each topic to a
reviewed verbatim passage. The check verifies coverage and provenance.
It cannot judge whether a passage explains the topic accurately.

## Type fixtures for #1431

Apply check_lookup() to lookup_vectors() separately on both command forms.
Record resolution against the trusted complete registry. A miss is the lookup
stage before any unmatched-name behavior. An ambiguity must fail with no
successful application result or disclosure of hidden alternatives. Include
every retry. A service-side ambiguity can be discovered after dispatch.
A distinct client-local rejection needs no failed HTTP request.

Mount urn:example:a under n and a second prefix. Its review/Note also
has exact descriptor ID opaque/17. Include another relative name ending
in opaque/17. Exact descriptor lookup wins. Under n, list names an operation.
Two authorities declare Card visibly. Both also declare Bug, with the second
hidden. Deduplicate the two mounts of the first. Only the visible Bug has
fixture row bug. Record effective identities separately from unqualified
request operands. Do not synthesize authority from the visible inventory.

Use declared and intrinsic-declared with the same trusted rows in the
following order. Note inherits boolean active from Base. Its own scalar
fields include numeric count, priority and limit. Two keys collide at
--team-id, including the literal team-id. The explicit priority-at-least
hint means ge. The body accepts undeclared extra. Type names below denote
members of the first authority.

| ID | Member | Parent | Relevant body |
| --- | --- | --- | --- |
| note | review/Note | Base | {"count":43,"priority":2,"active":false,"team-id":3,"limit":8} |
| reply | Reply | review/Note | {"count":43,"priority":1,"active":true} |
| detail | Detail | Reply | {"count":42,"priority":1,"active":false,"extra":9} |
| unrelated | review/Note/Other | none | {"count":43} |
| text | Text | none | {"count":"43"} |

Compare-only and type-only allow just compare and is-type respectively.
The ad hoc fixture contains draft, child and drafts with types draft,
draft/sub and drafts. All have count 43. No property flags are synthesized.
The before case accepts either placement of the type condition relative
to the scalar test. Keep relative ordering of repeated filters and hints.
