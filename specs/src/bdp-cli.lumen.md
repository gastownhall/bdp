# Beads Protocol — CLI (`bdp`)

The `bdp` CLI discovers installed types and operations at runtime.
A command can use domain vocabulary without hard-coding a package name or
an installation path. See [§7](#7-introspection) for discovery and
[§6.2](#62-names-from-a-module-to-a-command) for command names.

[Protocol](protocol.lumen.md) defines HTTP routes and status codes.
[Model](packages/model/model.lumen.md#reflection) defines installed
descriptors. [Core](packages/core/core.lumen.md) defines the data
operations and their bindings.

This document describes the CLI for [Protocol 0.2.3-rc.8.1.3](protocol.lumen.md#discovery-version), Model and Core. Product-specific commands, server administration and remote management are outside this contract.

## 1. Connecting to a scope

| Command | Effect |
|---|---|
| `bdp connect <url>` | Verify the service at the supplied root, including its mount path, then save the URL as the default. |
| `bdp connect` | Display the saved scope URL locally without contacting the service. |
| `bdp scope` | Read the service descriptor and capabilities of the saved scope (§7). Leave the default unchanged. |
| `bdp connect --clear` | Remove the saved default URL locally without contacting the service. |

A failed connection leaves the previous default intact. A command requiring a destination with no saved URL reports how to connect. Never substitute another service. `bd` uses its own saved target.

List each immediate command or tree once with a one-line description.
The ordinary `bdp` root commands are `connect`, `scope`, `create`, `show`,
`list`, `update`, `delete`, `revisions`, `changes`, `types`, `operations`,
`call` (Invoke), `export` and `import`. Give each its own help page.
Ordinary connected `--help` also lists each visible top-level command
or branch from installed bindings once, including `core` when mounted
there. Apply the same immediate-child rule at every level (§6.2).
Document exactly the three
connection forms above in `bdp connect --help`. Reject `--show` and
mixed or repeated forms before network access or saved-state changes.

Offline help explains conditional availability. Connected help uses
verified capabilities and current bindings. Distinguish unknown support
from confirmed unavailability. Keep preview defaults, history options
and binding requirements consistent across levels. Help MUST NOT
dispatch an application operation. Preserve native `bd` commands,
hierarchy, flags, defaults and routing except for agreed additions.

## 2. Universal flags

| flag | Effect |
|---|---|
| `--output-format <format>` | Select the response representation (§5.1). |
| `--request-metadata <json>` | Supply request metadata for the requested operation. |
| `--actor <name>` | Set the caller principal’s display name. |
| `--actor-id <uri>` | Set the same principal’s absolute URI. |
| `--provenance <json>` | Supply the complete caller provenance record instead of either shortcut. |

These options are client controls. None supplies an operation argument. A local command sends nothing to a service.

Accept `--request-metadata` even when the service declares no keys.
Apply [Core flag binding](packages/core/wire.lumen.md#service-metadata-cli-project-provider-flags-at-the-selected-scope)
and [Protocol §3.5](protocol.lumen.md#s3-5) on the user's requested
operation. Invalid input, including malformed JSON, duplicate keys
and conflicting metadata sources, is a usage error (§8). Exit 1
without dispatching the requested operation or emitting a Problem.
Internal bootstrap reads omit user values. An empty object adds no
request metadata headers.

### Caller attribution

Combine the two actor shortcuts into one entry in `Request.provenance.principals`.
Either field suffices. For multiple principals, roles, a message or attribution
metadata, pass the complete [CallerProvenance](packages/core/wire.lumen.md#callerprovenance)
as `--provenance`. For example, to credit two participants, use

```sh
bdp --provenance '{"principals":[{"displayName":"Alex","roles":["author"]},{"displayName":"Sam"}]}' call actions/reconcile
```

These are caller assertions. They neither authenticate the caller nor
grant authority. Only the service assigns the basis. Keep request metadata,
resource metadata and attribution separate even when their keys coincide.

Use the selected scope’s validated `scope.provenance` capability for
ordinary and projected commands and literal Calls. Versioned scopes
still require provenance. When the capability is false, omit implicit
attribution entirely, regardless of environment or Git configuration.
Reject explicit `--actor`, `--actor-id` or `--provenance` (including
`{}`) before application dispatch, even for a safe Call.

When supported and no attribution is explicit, use the Beads actor
default on writes by POST Call. Use the first nonempty name from `BEADS_ACTOR`, Git `user.name`
and `USER` as the display name. Omit attribution
when unknown. Never resolve a default for reads or supplement any explicit
input, including an ID alone or an empty record.

Preserve explicit empty values and omissions. Never merge a complete record
with defaults. Reject mixing it with either shortcut, duplicate keys,
malformed values or service-only facts as usage errors before dispatch.
Explicit attribution uses POST Call, even for a safe operation. Refuse when
that binding is unavailable. Never forward assertions on bootstrap reads,
resend after a refusal (including a stale capability), or fall back to another route. A service refusing
caller evidence MUST leave application state unchanged. Report the refusal.

Root and POST Call command help MUST show all three options, their
precedence and an example. Explain that they are assertions, independent
of service hints and authentication. On other commands mark them unavailable
or omit them. Reject them on local commands and routes without POST Call.
Do not accept `--principal`, `--principals` or `--actor-roles` as aliases.

### Flags with narrower scope

- `--include`, `--omit` and `--expand` require a selector on the selected read (§5). Returning a representation or reference alone grants no selector support.
- `--if-revision` supplies the write precondition on Core Update and Delete (§6). Use a pin on the operand for a historical read.

## 3. Route selection

Resolve the selected operation in the addressed service. Use its declared
binding. Core import and export use the specialized backup endpoints.

### Root Show and List

Root Show and List are built in. Resolve each command independently
for this caller and mount. In automatic mode, `bdp` MUST complete
[visible operation discovery](protocol.lumen.md#s4-7), including any
remaining pages, before deciding that the requested Core member is
absent. Denied, malformed or incomplete discovery stops selection.

Validate each position before comparing identities. On inventory and
point reads the returned Package, PackageDefinition, Type and Operation
representations have a [ResourceId](packages/model/values.lumen.md#resourceid) in
`id`. Resolve omitted scope, null and the exact selected mount to that
mount. Compare resolved scope, canonical ID and revision presence and
value under [reference equality](packages/model/values.lumen.md#value-equality-compare-values-in-their-declared-context).
Preserve foreign scope where permitted. A different mount on the same
host is foreign.

Follow the [installed Package rules](packages/model/model.lumen.md#package) inside the body. Omit `scope` even when local
or null in `definition`. Each `members` placement contains only `id`.
During local installation verification reject foreign identities,
unexpected fields and mismatched pins. Report the descriptor, field
path and reason before application dispatch. Do not strip fields,
retry or fall back to another route.

Count visible bindings of the requested Core authority and member name,
including a visible member of a hidden Package. An invisible member is
indistinguishable from absence. Never probe a guessed ID or infer that
a hidden installation exists.

| Visible bindings | Automatic route |
|---|---|
| None | Use the independently authorized intrinsic only if it supports the entire request. A visible List does not displace intrinsic Show, or vice versa. |
| One | Check compatibility before dispatch. For equivalent reads prefer direct [Show](protocol.lumen.md#s4-2), including pins and selectors. For List use the installed Call unless [intrinsic List](protocol.lumen.md#s4-3) preserves all semantics, permissions, limits and output features. |
| Multiple | Refuse ambiguity before dispatch, even if only one signature appears compatible. |

An incompatible binding stops selection. Preserve every requested option. An explicit package command stays bound to its requested member.

A client offering an explicit choice MUST document the spelling and
supported routes in command help. Choose before the application request.
An explicit choice either uses that route or fails. Ambiguity, denial,
unsupported options, execution errors and missing results never trigger a
second route. This includes empty results, timeouts and resource 404s.
Count application requests per operand, separately from bootstrap and
requested continuations. Never send a route choice as an argument, metadata or URL
parameter.

### Protocol routes and installed Core bindings

Paths are relative to the selected service root. The nine [Protocol intrinsics](protocol.lumen.md#s7-3) are Show, List, Types, Operations, Revisions, Changes, Call, Export and Import. The [Core catalog](../generated/set1/operations.json) identifies a package member independently of its installed ID. The Protocol also exposes direct discovery at `GET /` and `GET /-/capabilities`.

| Core member | Transport | Declared inputs | CLI behavior |
|---|---|---|---|
| `core/show` | GET | `target`, `select` | Prefer `GET /{id}` when equivalent. An installed Show Call is also possible. |
| `core/list` | Call | `where`, `sort`, `limit`, `select`, `includeSystem` | Use installed List for supported conditions, sorting or projection. Intrinsic `GET /-/list` returns whole resources. |
| `core/types` | GET | None | `GET /-/types` |
| `core/operations` | GET | None | `GET /-/operations` |
| `core/revisions` | GET | `target`, `after`, `limit` | `GET /{id}/-/revisions` |
| `core/changes` | GET | `epoch`, `after`, `limit` | `GET /-/changes` |
| `core/invoke` | Dispatch | `target`, `request` | Resolve the addressed operation and dispatch once to its own binding. |
| `core/export` | GET | `history`, `dataOnly` | `GET /-/export` |
| `core/import` | POST | `records`, `dryRun`, `conflict` | `POST /-/import` |
| `core/create` | Call | `type`, `authority`, `body`, `metadata`, `requestedId` | POST to the installed operation. |
| `core/update` | Call | `target`, `type`, `authority`, `body`, `metadata`, `ifRevision`, `precondition`, `upsert`, `ifAbsent` | POST to the installed operation. |
| `core/delete` | Call | `target`, `ifRevision`, `precondition`, `cascade`, `ifAffected`, `dryRun` | POST to the installed operation. |

Declared inputs are Core argument names. Use the selected binding to encode them. For example, Import streams `records` as JSONL and Invoke dispatches the supplied `request` to its `target`. Do not copy these names into an intrinsic query without a corresponding Protocol parameter.

Types and Operations are dedicated discovery indexes. Their installed counterparts use the same GET bindings. List has a distinct installed signature. Read the route-specific limits before choosing a route.

For Types, Operations, Revisions and Changes, preserve the selected mount and follow the
[Protocol read bindings](protocol.lumen.md#s4). Use the Revisions
response Link for history windows. For Changes preserve omitted versus
zero positions and require an SSE offer to follow. Never append
`/-/call` to a specialized member or retry a refusal by another route.

Keep `call <path>` as the generic command. The `Dispatch` catalog entry
for `core/invoke` maps to `intrinsics.call`. It defines no new command
alias, endpoint or static request or response format. Derive the command
arguments and delivery from the addressed operation alone. Send one
request to its existing Call URL without inserting an Invoke operand
or wrapping its arguments. Resolve discovery and capabilities directly
even on a service with no Core installation.

Document `bdp export --data-only` in export help as a partial transfer
requiring matching installed packages. Omission keeps whole backup.
Bind the bare flag or `--data-only=true` to `dataOnly=true` and explicit
false to `dataOnly=false`. Reject repeated flags or simultaneous true
history and data-only choices in either order as usage errors before
dispatch. For true require the export offer before requesting the file.
Check the opening kind against the request, required fields, emitted
count and clean completion before reporting success.

Import takes no mode switch. Inspect the first line before upload.
For `data-export-begin` require the data-only import offer,
including for preview and segmented upload. Refuse unknown openings,
unsupported peers and malformed framing. Explain that ad hoc types keep
their names subject to destination admission. Show reported partial
progress on failure without claiming completion. Never downgrade, strip fields,
install dependencies or retry as a whole backup. Identify partial transfers
in human summaries and keep diagnostics out of JSONL and JSON results.

The current `core/import` binding posts JSONL to
[`/-/import`](protocol.lumen.md#s6-3) and returns an
[ImportReport](packages/core/wire.lumen.md#importreport).

For Core show, update and delete, accept the target at positional slot
zero or by `--target`. Supplying both is a usage error. Update and delete
take one unpinned target each. Only show accepts multiple positional
targets. Each request still takes one target.

For a multi-ID Show, send one request per input using the selected binding. Preserve pins, order, duplicates and individual misses. Core Delete takes one target.

### Current Call binding

Lumen `readonly operation` lowers to `safe: true` and `idempotent: true` under [Model](packages/model/model.lumen.md). Only explicit safety permits GET on the ordinary Call endpoint `/{installed-id}/-/call`, subject to the invocation rules below. Idempotence alone is insufficient. Specialized bindings use their own routes.

Use POST Call for the full contract. A client MAY choose
[GET Call](protocol.lumen.md#s5-2) for a known safe operation and
query-compatible arguments, including installed Show and List. Use
POST for provenance, parent links and retry keys.

Before constructing a URL, check the resolved input declarations. Choose
POST for any supplied `metadata.sensitive: true` parameter or other input
known to be sensitive. Never infer sensitivity from names or construct a
GET URL to decide whether POST is needed. A required marked parameter
without a default excludes GET. Leave omitted optional or defaulted
parameters absent. Never switch methods on refusal.

For GET Call use ordinary form parameters (including local reference
pins) or one `bdp-args` containing the complete JSON arguments object.
Never mix the two. Choose POST before constructing a URL for oversized
arguments and for sequence or stream inputs.
Encode a literal plus as `%2B`. Both `+` and `%20` represent space.

Use GET metadata fields and `Accept` without a
Request. Validate the whole JSON Outcome with its correlation fields.
Keep `bdp-format` and `bdp-page-size` as HTTP controls, separate from
argument names, CLI flags and header names.

For POST Call, derive request and response offers from the
[signature](packages/model/model.lumen.md#signature). Express an explicit POST Call
preference in `Request.outputFormat` and mirror it in `Accept`. Keep `outputMode` out of request metadata.
For streamed responses check for a terminal error and verify clean completion.
Missing settlement leaves the outcome unknown. Never retry a write merely
because a stream ended early.

Check the addressed service's [capabilities](protocol.lumen.md#s7-1).
Discovering an operation does not grant permission to invoke it. An
unavailable optional intrinsic follows [Protocol §7.3](protocol.lumen.md#s7-3).

The generic `call <path>` operand is a literal resource ID. Split it at
slashes. Reject an invalid ID locally before sending any Call.
This includes an `@` anywhere or a segment equal to `-`.
Hyphens within names such as `a-b` or `--` are ordinary data.

Never URL-decode the operand. Encode each segment once, including
each literal `%` as `%25`. Preserve the selected mount and append the raw
`/-/call` action under the [Protocol address rules](protocol.lumen.md#s3-1).
For example, at the `/blog/` mount the following paths apply.

| Operand | POST path or local refusal |
|---|---|
| `actions/-` | Refuse locally, no POST |
| `actions/a@b` | Refuse locally, no POST |
| `actions/a%40b` | `/blog/actions/a%2540b/-/call` |
| `actions/%` | `/blog/actions/%25/-/call` |
| `actions/%2D` | `/blog/actions/%252D/-/call` |
| `actions/%2d` | `/blog/actions/%252d/-/call` |
| `actions/%61` | `/blog/actions/%2561/-/call` |
| `actions/a` | `/blog/actions/a/-/call` |
| `actions/a-b` | `/blog/actions/a-b/-/call` |
| `actions/--` | `/blog/actions/--/-/call` |

**`call`'s arguments — the flag says the type.** `bdp call <path>` sends ONE request, and each argument sets one property of `Request.arguments` by name. Reject repeated names across both flags. With no arguments send `{}` for that field.

- `--arg name=value` sends `value` as a **string**, however it looks: `--arg title=true` sends the text `"true"`.
- `--arg-json name=JSON` sends any other type, parsed as JSON: `--arg-json n=1`, `--arg-json dry=true`, `--arg-json 'tags=["a","b"]'`. A value that isn't valid JSON is a **local** refusal (§8), and nothing is sent.

### Example · Core Create

Suppose the installed Core Create operation has ID `actions/new` and a concrete type `Note` is visible. At the root mount this invocation sends one POST to `/actions/new/-/call`.

```sh
bdp call actions/new --arg type=Note --arg-json 'body={"title":"First note"}' --output-format json
```

```json
{"arguments":{"type":"Note","body":{"title":"First note"}},"outputFormat":"json"}
```

Set `Accept: application/json`. The operation ID comes from the verified installation. The CLI does not infer it from the name `create`.

## 4. Resource references

### [cli-reference-input] Convert declared references at the CLI boundary

For a local reference accept `id` and, where a revision is allowed, `id@rev`. Preserve embedded slashes. Split at the first `@` and preserve the remaining revision exactly. Apply the conversion to each declared reference independently after parsing arrays. For example, `bdp show A@r1 B@r2 C` reads two pinned states and one current state in order. Reject pins on unpinned targets before dispatch. Never drop a pin on failure.

For an array of references, `--related notes/42@r1,local --related notes/42@r1` preserves order and duplicates.

```json
[{"id":"notes/42","rev":"r1"},{"id":"local"},{"id":"notes/42","rev":"r1"}]
```

Use the declared type to identify a reference. Leave ordinary strings and explicit wire JSON alone. A reference passed as data cannot redirect the operation. Enforce restrictions on scope and revision. Named remote shorthand is deferred pending the remote management specification.

## 5. Projection — read-shaping

Choose the route before selecting properties. A selector changes the
returned value. A terminal layout only presents the authorized result.
Neither operation grants access to other data.

### Requirements

#### [cli-read-projection] Bind selection to the chosen read

Use the [Core selector](packages/core/core.lumen.md#selector).
Repeated `--include` and `--omit` supply JSON Pointers into the resource
envelope. Repeated `--expand` supplies local names. Each occurrence takes one
literal argument, even when it contains a comma. Append to the corresponding
array in input order and omit unused keys. With no selection, omit the
selector for the whole result. Reject `--select` on projected commands
before application dispatch, alone or combined. Apply this equally to
ordinary commands and explicit Core bindings.

Show and List help MUST distinguish choosing fields from matching rows.
Explain authorized expansion before inclusion before omission, retention
of id and type even on overlap, and the whole-result default. Show how to
repeat all three options on supported routes. For example, in Bash:

```bash
fields=(--expand owner --expand author --include /body/title --include /body/count)
fields+=(--omit /body/count --omit /body/private)
bdp show item "${fields[@]}"
bdp core list "${fields[@]}"
bdp list --include /id
```

The last selection retains identity and type just like an empty inclusion
array. For exact structured input, use generic Call where available.
For example, with List installed at actions/list:

```bash
selector='{"include":[]}'
bdp call actions/list --arg-json "select=$selector"
```

Preserve explicit empty arrays. An empty selector object requests the whole result.

| Read | Where the selector goes |
|---|---|
| [Direct Show](protocol.lumen.md#s4-2) | Encode the selector once as the UTF-8 JSON value of the `select` query parameter. Use one GET per operand in order, preserving the mount and any pin. |
| [Installed Core Show](packages/core/core.lumen.md#show) by Call | Bind the selector as `select` alongside `target` in the one Call per operand. On POST these are `arguments.select` and `arguments.target`. |
| [Intrinsic List](protocol.lumen.md#s4-3) | Return whole visible resources. Reject projection flags locally before the application request. Never add `select`, change to a Call or start paging to obtain another presentation. |
| [Installed Core List](packages/core/core.lumen.md#list) | When its signature and effective limits permit selection, send `arguments.select` in the one Call to the resolved operation. A false `ListLimits.selector` disables selection. An omitted restriction adds no prohibition. |
| Other reads | Require support on the addressed route or in its own installed signature and limits. Never infer it from another operation. |

Apply the [Show rules](packages/core/core.lumen.md#show) on the service.
Expand first, then include, then omit. Preserve `id` and `type` and expand only
authorized local references. Reject known unsupported flags before
dispatch. Propagate refusal without retrying the unselected read.
Never emulate selection by fetching the whole resource and hiding
parts of it. Never fetch a reference for decoration.

For example, requesting priority and status sends one selector.

```json
{"include":["/body/priority","/body/status"]}
```

If the returned priority is zero, show zero. If the caller also omits
status, leave it absent. A missing title or description stays absent
even when the client has a more complete copy in its cache.

### List population

On intrinsic List and installed Core List, including the corresponding
root command, offer the positive switch `--include-system`. Without it,
omit `includeSystem` for the default ordinary population. With it, send
`includeSystem=true` on GET or `"includeSystem":true` inside POST
`arguments`. For example, `bdp list --include-system --limit 2` requests
the first two matches across both populations. Keep `--include` for
projection. Reject repeated switches before dispatch.

Check the installed Boolean parameter and its false default during route
selection. Preserve the choice across type filters, output formats,
terminal layouts and any equivalent lowering. Follow the supplied Page
URL unchanged. Never filter a delivered page locally or retry without the option.

### List predicates

Use `--where` to choose which beads match. Use `--include` and `--omit`
to choose which fields appear. Show both purposes in List help, with
examples for the addressed binding. With Core mounted as core:

```sh
bdp list --where 'count = 43'
bdp core list --where 'count = 43'
bdp list --where 'count >= 43 and metadata.team = "export"' --where 'not active = false'
bdp list --type Note --count 43
bdp core list --exact-type Note --where 'body["Case.Key"] = true'
```

Both of the first two commands bind this [Core Filter](packages/core/core.lumen.md#filter)
on installed List, without requiring package hints:

```json
{"where":[{"kind":"compare","field":["body","count"],"op":"eq","value":43}]}
```

Parse each occurrence as one or more `[not] PATH OP JSON` tests separated
by lowercase `and`. Separate tokens with whitespace. Read a complete JSON
value before recognizing a separator. Preserve JSON types and case.
Use dotted names and bracketed JSON strings for literal segments.
Start at body unless explicitly qualified at the envelope (for example
`body.count` or `metadata.team`). A bracketed first key addresses a body
property literally. Map `=`, `!=`, `<`, `<=`, `>`, `>=` and `in` to
`eq`, `ne`, `lt`, `le`, `gt`, `ge` and `in` respectively. Require an
array for `in`. Wrap a negated comparison in `{"kind":"not","condition":…}`.
Reject malformed input, groups, OR, traversal and trailing text before
dispatch. Append inline tests, repeated flags and property predicates in
argument order, including repeats on one field. AND all conditions before
sorting, limiting or projecting. Leave the default population unchanged.

Use `--type Note` for Note and its refinements or `--exact-type Note`
for Note alone. Lower to `{"kind":"is-type","type":{"type":"Note"},"match":"is-a"}`
or the same condition with `"match":"exact"`. Apply §6 type lookup once,
respecting exact installed IDs and bound prefixes before case-sensitive
suffix matching. Preserve explicit authority in the type test. Compare
resolved identities. Follow declared parents transitively even when names
differ. Only ad hoc descendants use slash boundaries.

Resolve the selected declared type before binding property flags, even
when they precede it. Show every available spelling in type-specific help.
Preserve explicit filter hints and reserved options. Generate dashed
equality flags for every unambiguous effective scalar property including
inherited ones. Bind the exact body key and parse by declaration (43 for
a number, "43" for text, true or false for a Boolean). Suppress colliding
generated names regardless of declaration order. Keep reserved meanings.
For collisions, ad hoc types and undeclared keys direct users to
`--where` with the exact path. Never infer flags from observed rows.

In List help, show how to inspect the installed operation’s limits and
explain how inline `and`, repeated `--where` and property flags combine.
Distinguish whole intrinsic results from installed selector support. Reject known disabled
condition kinds before dispatch, checking both `not` and its operand.
An empty conditions array disables all predicates. Leave out-of-set field
cost decisions to the service. Send the complete filter by POST Call
or, when eligible, GET Call with `bdp-args`.
Intrinsic List can express only equivalent exact type and direct scalar
body equality predicates under [Protocol](protocol.lumen.md#list-predicates).
Require installed List otherwise. Never narrow inclusive matching, filter
locally, retry without a predicate or switch to Stdlib. Keep explicit
Core commands on their binding.

### Collection bounds and ordering

Check the selected binding's `maxResultSize` independently of page size.
Reject a known excessive positive `--limit` before dispatch. Omission and
zero request all matches. Surface `limit-exceeded` without truncating,
retrying with a smaller limit or changing routes.

For example, `bdp list --scan --limit 2` requests ascending local
ID order. Finish all Pages using their supplied links. To start a fresh
window above the last ID use `bdp list --scan --after-id notes/2 --limit 2`.
Reject repeated controls, any explicit sort with `--scan` or a boundary without
`--scan`. On intrinsic List send `orderById=true` and, when supplied,
`afterId` encoded once. On installed Core List use ascending
`["id","id"]` sort and, for a boundary, conjoin the strict `gt` comparison
as in [Core List](packages/core/core.lumen.md#list). Check installed
restrictions first. Never send a general sort on intrinsic List or
sort individual pages locally. Ask explicitly for JSON for a whole array.

### 5.1 Human output

#### Requirements

##### [cli-human-output] Choose the representation before dispatch

Only `--output-format` selects an explicit output representation. It MUST take precedence over terminal detection.
Both `bd` and `bdp` MUST accept global `--output-format` before the
command and after its command path. Reject the retired `--output-mode`
as a usage error before application traffic. Never accept it as an
alias or assign it to a projected option. On BDP, send the corresponding
`Accept` on the addressed request. For a POST Call also set
`Request.outputFormat`. GET has no Request body. Keep internal
discovery in JSON. Do not add a query parameter, request metadata or
an operation argument. A local layout never becomes a media type.
Local-only commands send no request.

Follow the [route offers](protocol.lumen.md#s3-2) or the installed
signature. Choose once before sending.

| Choice | Successful output |
|---|---|
| Default terminal | Prefer Markdown when offered. When JSON is the available response, render the returned structured value locally. For unpaged intrinsic List, request JSON and render a compact table. |
| Default pipe or file | Prefer JSON when offered. Preserve the machine result without decoration or terminal escapes. |
| Explicit JSON | Request only JSON. Preserve machine output even on a terminal. |
| Explicit Page | Send `application/json;bdp=page`. Preserve the Page object and its continuation as machine output. |
| Explicit Markdown | Request only Markdown. Render safely on a capable terminal. When redirected, preserve the source bytes, including front matter. Honor 406. |

These defaults cover ordinary results and finite sequences. Preserve
the route default when neither preferred format is offered. Keep
the unpaged stream default and explicit streaming choices. Follow
[continuations](protocol.lumen.md#pages) by GET without repeating a Call.

Preserve the server's status, outcome, Problem and applicable exit.
A denial or rendering failure MUST NOT look like a successful empty
result. Never retry to change format, recover missing fields or repair
rendering. A lost settlement remains unknown.

##### [cli-terminal-presentation] Present only returned information

For structured Markdown use the [Protocol projection](protocol.lumen.md#markdown-projection).
On a Page read `items` and optional `next` from front matter. Never
scrape the summary for data. Preserve the continuation even on an
empty intermediate page. Reserve an empty-result message for successful
completion with no results.

Use only the exact authorized type information available for this
representation, including its authority and revision context. Do not
guess a presentation role from a property name or fetch more data to
format output. Keep explicit null, false, zero, empty strings and empty
collections distinguishable from absence. Omitted or hidden properties
stay absent, including their labels and links.

For a singleton, prefer a property sheet bounded above and below by
a rule. Lead with ID, Type and the designated title, where present.
Keep the title in the sheet once. Show the remaining visible properties
once, followed by the designated Markdown body when present. Without
roles, present the returned properties generically.

For a collection, retain row order and distinguish duplicate titles
with complete IDs where available. Show ID and Type where present.
An explicit include takes precedence over list defaults for user
fields. Display the surviving selection, including requested nested
values and expansions. Otherwise use the effective Model `list` in
declared order. Honor an explicit empty list. Its default is the
designated title or, without a title role, the non-body properties in
Model order. Without the matching descriptor keep available identity
columns and use labeled values without guessing roles.

For mixed types keep common columns in a fixed order and label differing
fields inline. Wrap long values on narrow terminals without losing
identity, requested fields or link destinations. Keep hierarchy only
where explicit relationships and result order allow it. Render
untrusted controls as inert text. Support plain output without relying
on color. Typography and themes are local choices.

## 6. Typed commands

Apply the same Core write modifiers when `bdp` or `bd` projects these operations. The commands below do not define any domain-specific CLI.

### Generic typed commands

**Create.** Bind a typed flag to its declared key. Honor explicit property hints and positional slots. Require a concrete type when creating a typed bead. Preserve explicit authority and metadata.

On both ordinary and explicitly bound Core Create, offer `--id notes/42`
for exactly that ID and `--id-prefix xy_` for allocation with a literal
prefix. Bind one `requestedId` as `{"kind":"exact","value":"notes/42"}`
or `{"kind":"prefix","value":"xy_"}` respectively. Omit it when neither
is given. Preserve decoded text including any trailing slash. Explain
these alternatives in Create help. Reject missing, empty, repeated or
conflicting options before dispatch. Name both options on conflict.
Neither `--id-root` nor a derived `--requested-id` is a projected option.

**Type and authority.** On current Core commands, `--authority` supplies
the exact authority URI. For example, the flags
`--authority urn:example:notes:1 --type Note` use the relative member
name `Note` with that authority.
Do not send a Package bead ID or a reference object. Preserve omission.
Only an explicit ad hoc choice may produce `authority: null`.

A type argument can be a leaf such as `Note` or a longer path. Apply
[Model lookup](packages/model/model.lumen.md#type-lookup-resolve-shorthand-once).
A shorthand matches whole trailing segments. Two mounts of the same
authority and member count once. A client can report visible candidates
to help disambiguate a name. It MUST NOT disclose hidden alternatives.
Never silently qualify a shorthand from a partial inventory. The
service may still find an ambiguity. Preserve an explicit qualification through dispatch.
The subtype selector is `--type`. There is no top-level `--kind`.

**Write modifiers.** Create takes initializers. Update supports all five forms for each document.

| property flag | metadata flag | effect |
|---|---|---|
| `--properties <json>` | `--metadata <json>` | shallow-**merge** the object in |
| `--replace-properties <json>` | `--replace-metadata <json>` | **replace** the whole sub-tree |
| `--set-property K=V` | `--set-metadata K=V` | set one key (repeatable) |
| `--unset-property K` | `--unset-metadata K` | remove one key (repeatable) |
| `--patch-properties <jsonpatch>` | `--patch-metadata <jsonpatch>` | apply an RFC-6902 patch |

The **typed per-property `--<prop>` flags** (from the type's cli hints) are sugar over
`--set-property` on `/body`.

**Current Core lowering.** Bind the initial body and metadata on create.
For update, produce one atomic Call with separate `body` and `metadata`
edits as needed. JSON Patch pointers in an edit, including `from`, start
at that edit's document. For example, removing metadata key `a/b` uses
`/a~1b`. Never send `/metadata/a~1b` in the metadata edit. See
[Core examples](packages/core/core.lumen.md#cli-examples). If a requested
combination cannot be represented atomically, refuse before dispatch.

Per document, combine disjoint keyed edits. Reject a repeated key across sources. Replacement and patch are each exclusive of other edits to that document. Body and metadata edits are independent.

**create vs update.** On `create` (no prior state) only the **initializers** apply —
`--properties` / `--set-property` / typed `--<prop>` (+ the `/metadata` mirror), plus `--type`. Replacement, removal and patch require an existing state and are Update-only.

For projected Core create, `--properties <json-object>` is the canonical
initializer for a bead. The alternative `--body <json-value>` supplies
the entire body. It MUST be an object for declared and ad hoc beads.
A non-bead resource may accept another JSON value under its contract.
Both spellings supply `arguments.body` directly, preserving nested values
including null, false and zero. Neither wraps the value in another
property. Refuse both spellings together in either order before dispatch,
even for equal values. A whole body excludes other body initializers.
Omitting all body initializers omits the argument.

**Core revision guards.** On Core update and delete, send `--if-revision <rev>`
once as `arguments.ifRevision` in the Call request. Omit the argument
when the flag is absent. Repeating `--if-revision` is a usage error
even when the revisions are identical. This leaves repeatable flags,
including array inputs, unchanged. Do not send an `If-Match` header for this guard.
See [Core writes](packages/core/core.lumen.md#writes).

**Core delete preview.** The projected command MUST explicitly send
`arguments.dryRun` as `true` when the user omits `--dry-run` or supplies
`--dry-run=true`. Only `--dry-run=false` requests a commit, subject to
authorization, guards and cascade consent. A direct Call omitting
`dryRun` still requests execution under the [Core rule](packages/core/core.lumen.md#write-delete-apply-graph-policy-once-per-resource).

For ordinary and explicit Core Delete, explain preview and guarded commit
in help. Every successful human preview MUST show what would be deleted,
say nothing changed and tell the user to stay on the same scope. Display
a complete command to commit that reviewed deletion using the invoked
binding, original target, prior revision and other applicable guards.
Include `--dry-run=false` and add `--cascade` only when the reviewed set
requires consent. With protection, pass the actual returned
`affectedToken` unchanged as `--if-affected`. For example:

```sh
bdp delete notes/42 --dry-run=false --cascade --if-affected='pv_7c9'
```

Construct literal arguments safely quoted for the indicated shell.
Never echo credentials, execute service text, substitute placeholders,
require token lookup or JSON extraction, commit automatically or retry.
Membership protection covers the reviewed incarnations independently
of revision checks and cascade consent. On stale membership (412),
require a fresh preview. Without support reject `--if-affected` locally,
omit it from the command and warn explicitly that no token is available
and membership may change. Preserve machine results unchanged.

### 6.1 The `extern.cli` hint vocabulary

These are the CLI hints a package may write, and where each one goes. They customize automatic command projection. `lumen-to-callables` checks every `extern.cli` key against these types: an unknown key, or a value of the wrong type, fails the build.

Packages can declare hints in the following places.
- the package's own front matter
- an operation's bead `metadata`
- each parameter's own `metadata`
- each record property's own `metadata`
- a type's bead `metadata`.

Authored CLI hints sit under `extern.cli`. Preserve them verbatim. The CLI projection uses them for placement and argument binding. Operation execution does not interpret them as domain semantics.

For publication, give every listed operation a concise one-line `about`
and distinct `extern.cli.longHelp` explaining defaults, consequences,
results and an example. Each parameter’s `about` tells users what to
supply. Command help MUST show the same short line first, then extended
guidance, usage and applicable flags. Resolve examples and features
against the actual binding. For instance, when Delete lacks affected-set
protection, explain that membership may change and no token is issued.
Omit the guarded example and flag there. Never discard a supplied guard.

Read help from the verified [Operation](packages/model/model.lumen.md#operation)
representation. Use `body.about`, the `longHelp` field of the bead’s
`metadata["extern.cli"]`, and `about` on each
`body.signature.parameters` entry. In the compiled Core package
(`core.yaml`), these come from the operation’s `about`,
`$metadata["extern.cli"].longHelp` and each parameter’s
`$metadata.description`. The transport catalog alone lacks this text.

These are publication checks. Continue to accept older installations
without extended help and use the first sentence of longer legacy
descriptions for listings.

```lumen!
---: A long flag name, written without the dashes in front.
---jsonschema: { pattern: "^[a-z0-9][a-z0-9-]*$" }
type CliFlagName is string

---: A one-letter short flag, written without the dash.
---jsonschema: { pattern: "^[A-Za-z]$" }
type CliShortName is string

---: The package's hints, in its front matter.
type CliPackageHints {
  ---: The package's command subtree. Omission uses the local binding name. An explicit `/` requests the global root.
  mount?: PathString
}

---: An operation's hints, under its bead's `metadata.extern.cli`.
type CliOperationHints {
  ---: Extended command guidance following the listing description.
  longHelp?: string,
  ---: The command's words under the package mount. Absent means the words derived from the path (§6.2).
  name?:    string,
  ---: Additional command paths, relative to the package root (`save`) or absolute (`/remember`).
  aliases?: [ PathString ],
  ---: Left out of help listings. The command still runs.
  hidden?:  bool,
  ---: |
    This operation is reached as a flag on another operation's command (G1). A bootstrap: the
    target is that the other operation takes the mode as a parameter.
  modeOf?:  CliMode
}

---: One operation reached as a flag on another operation's command.
type CliMode {
  ---: The operation whose command carries the flag, by its package path, such as `notes/archive`.
  of:   PathString,
  ---: The flag that selects this operation.
  flag: CliFlagName
}

---: A parameter's hints, under the parameter's own `metadata.extern.cli`.
type CliParameterHints {
  ---: Read from this positional slot, counted from 0. An explicit flag hint also permits flag input.
  positional?: integer,
  ---: The long flag. Derive a name only as specified by cli-own-flags.
  flag?:       CliFlagName,
  ---: More long flags for the same value, such as `--body` for `--description`.
  aliases?:    [ CliFlagName ],
  ---: The short flag.
  short?:      CliShortName,
  ---: The value used when the flag is absent, as a JSON value of the parameter's own type.
  default?:    any,
  ---: Left out of help. The flag still works.
  hidden?:     bool,
  ---: Where else the value may come from (G4).
  source?:     CliSource,
  ---: On a `where` parameter, take the filter flags its type declares (G2).
  filters?:    CliFiltersFrom
}

---: More places a parameter's value may come from.
type CliSource {
  ---: A flag that reads the value from the file at the path it names.
  file?:  CliFlagName,
  ---: The value may be read from standard input. At most one parameter per operation sets this.
  stdin?: bool
}

---: Where a `where` parameter gets its filter flags.
type CliFiltersFrom {
  ---: The type whose properties declare them, by its package path, such as `notes/Note`.
  from: PathString
}

---: A record property's hints, under the property's own `metadata.extern.cli`.
type CliPropertyHints {
  ---: Set from this positional slot on a create, instead of a flag.
  positional?: integer,
  ---: The long flag that sets the property on a create or update.
  flag?:       CliFlagName,
  ---: More long flags for the same property.
  aliases?:    [ CliFlagName ],
  ---: The short flag.
  short?:      CliShortName,
  ---: The value a create uses when the flag is absent, as a JSON value of the property's own type.
  default?:    any,
  ---: Left out of help.
  hidden?:     bool,
  ---: The filter flags that test this property (G2).
  filters?:    [ CliFilter ]
}

---: One filter flag, which adds one condition on its property to the `where` it joins.
type CliFilter {
  ---: The flag.
  flag:   CliFlagName,
  ---: The short flag.
  short?: CliShortName,
  ---: The arm of Core's `listCondition` the flag makes, by its wire name.
  arm:    ConditionKind,
  ---: For the `compare` arm, its operator.
  op?:    "eq" | "ne" | "lt" | "le" | "gt" | "ge" | "in"
}

---: A type's hints, under its bead's `metadata.extern.cli`.
type CliTypeHints {
  ---: Flags that ask the service for a selector on this type, its pages and its feeds (G3).
  selectors?: [ CliSelector ]
}

---: A flag that sends one of Core's selectors.
type CliSelector {
  ---: The flag.
  flag:     CliFlagName,
  ---: The selector the flag sends, verbatim, in Core's own shape.
  selector: selector
}
```

#### Installed command paths

Clients MUST automatically mount each visible package binding as a
top-level command tree. No CLI declaration or service-generated command
paths are required. Use the local Package's `body.name` as the default
prefix. An explicit package `mount` replaces that prefix. Only `/`
selects the global root. An operation with `modeOf` stays on its host.

When the Operation has no `metadata["bdp.cli.paths"]`, both `bdp` and
`bd` MUST derive placement for help and invocation as follows.

1. Read the caller's visible [Operations](protocol.lumen.md#s4-7) and
   [Packages](packages/model/model.lumen.md#package-visibility-protect-the-complete-binding-map) at the
   selected mount. Use ordinary `GET /-/list?includeSystem=true&type=Package`
   with JSON for the bindings. Complete both inventories, following
   continuations when paged. This internal read does not change the
   user's List defaults.
2. Match the Operation's whole `body.memberName` as one literal key in
   `Package.body.members`. Its mapped `id` must equal the Operation's
   `id.id`. Require the same `body.packageAuthority` and the same pinned
   `body.definition` (both ID and revision) on both descriptors. Require
   one unambiguous match. Never substitute the envelope authority.
3. Apply the binding prefix, module and operation words (§6.2) and any
   authored hints below. Retain the Operation's installed ID as the
   dispatch target. Recompute placement and collisions on rebinding.

For example, a binding named `corpus` can map `notes/audit/asOf` to
`actions/42`. With no hints or resolved paths, the command is
`bdp corpus notes audit as-of`. Renaming the binding to `archive`
changes the first command word, even if the target stays `actions/42`.

Suppose a package bound as `archive` omits `mount` and declares these
hints on an operation.

```lumen
---extern.cli.name: store
---extern.cli.aliases: [save, /store]
```

The service may supply the resolved paths on the visible Operation:

```json
{
  "bdp.cli.paths": [
    {"words": ["archive", "store"], "outside": false},
    {"words": ["archive", "save"], "outside": false},
    {"words": ["store"], "outside": true}
  ]
}
```

When present, the literal Operation metadata key `bdp.cli.paths`
supplies the complete placement, including when the Package is hidden.
Use these resolved paths without requiring a Package read. Only the
service may emit this key. Reject authored copies and client overrides.
Preserve authored hints. The Operations index and whole reads of the
same revision MUST agree on the presence and value of this key.

Start with the binding name as one word unless the package specifies
an absolute mount. Split the mount after its leading slash into words
(`/` gives no words). Append the derived words from §6.2 or replace
those relative words with the operation's space-separated `name`.
For each alias, split on slashes. A leading slash starts again at the
global root. Otherwise append the alias words to the package root.
An alias adds a spelling and never replaces the primary command. A
mode selected by a flag remains on its host command.

Emit the primary spelling first, followed by aliases in declaration
order. Each entry has a nonempty array of command words and a Boolean
`outside`. Words exclude whitespace, slashes, empty segments and the
reserved `-` segment. Set `outside` exactly when the package root is
not a prefix of the spelling, comparing whole words. For example,
`/archive/save` stays inside `archive`, and `/archives/save` is outside.
The array contains neither the executable name nor any flags.

Only absence permits derivation. A present but empty, malformed or
contradictory path list cannot be repaired by inference. If placement
cannot be resolved, omit the affected command from listings and refuse
its projection before dispatch. Never guess from an installed ID, a
catalog, authored hints alone or a previous binding. Keep independently
resolved commands available. Explicit generic Call by ID is unaffected.

##### Requirements

- [cli-hint-closed] An `extern.cli` key that none of these types declares fails the build, and so does a value of the wrong type.
- [cli-filter-arm] A `CliFilter` with `arm: "compare"` names an `op`. On any other arm, `op` is absent. A filter on an arm that takes no value (`has`, `missing`) is a bool flag.
- [cli-flag-clash] On one command, no flag comes from two places: a parameter (its flag, an alias or a `source.file`), a mode, a filter or a selector. This holds for short flags as well as long ones: a parameter's `short` and a filter's `short` are both the same `-x`. A clash fails the build.

For property flags, check the final spellings before dispatch, including
explicit hints and aliases. If `favoriteColor` and `favorite-color` would
both produce `--favorite-color`, reject that flag projection in either
declaration order. An explicit `extern.cli` flag of `preferred-color` on
`favoriteColor` disambiguates the two. Bind through the verified map to
the exact declared key. Never reverse a lossy transformation. Structured
JSON input retains both keys unchanged.

- [cli-universal-bind] Reserve all five universal flags on every command. Reject collisions with applicable built-in options. On projected reads reserve `--select` against reuse. Bind the supported selector through §5 even on older installations carrying `flag: select`. Preserve Core precedence for built-in, operation and service flags.

- [cli-mode-unique] No two operations claim the same `modeOf` flag on the same operation.
- [cli-stdin-once] At most one parameter of an operation sets `source.stdin`.
- [cli-selector-checked] Every `CliSelector.selector` is a valid Core `selector`, and its `include` and `omit` pointers name properties the type declares.
- [cli-printing-not-here] A flag that only changes how a client prints is not a hint. It stays in that client (G3).

### 6.2 Names from a module to a command

The local package binding, relative member name, command words and installed resource ID are separate.

| Item | Example |
|---|---|
| Local binding | `work` |
| Nested modules and operation | `issue.gate.addWaiter` |
| Relative member key | `issue/gate/addWaiter` |
| Default command without a placement override | `bdp work issue gate add-waiter` |
| One possible installed ID | `sys/packages/work/issue/gate/addWaiter` |
| Call at the root mount for that ID | `POST /sys/packages/work/issue/gate/addWaiter/-/call` |

Here `issue` is a module. Preserve every module segment in the relative name. Lower camelCase segments to dashed words. A relative `name` replaces those words. For example, `name: gate add-waiter` with an explicit global mount `/` gives `bdp gate add-waiter`.

Use the paths resolved under §6.1. A binding can instead map this member to `actions/42`. Dispatch at that ID under the selected mount. Never compute an endpoint from the binding or command spelling. See [Model member resolution](packages/model/model.lumen.md#member-target-resolve-the-installed-address).

Apply built-in precedence first. When independently installed packages claim an unresolved spelling, omit that spelling from ordinary help and refuse it before dispatch. Keep unambiguous qualified commands. Never resolve a collision by discovery order.

#### Connected command help

With a saved connection, `bdp` and `bd` MUST use the selected mount’s
current visible Operations (§7) to resolve reflected
help, even for an unfamiliar first word. Complete discovery across
pages before deciding a spelling is unknown or unique. A fresh client
must be able to start with `--help` or any subtree’s help without a
prior inventory command. Preserve native command precedence (§1).

For each listed path, include its first word at the root. At each
proper prefix, `--help` MUST list each distinct next word once with
a short description. Include aliases at their resolved positions.
Exclude hidden commands from listings and omit branches with no
listed descendants. At a command, show its own help and parameter
descriptions (§6.1). Help performs no application request.

For example, with binding `corpus` and no hints, members `duplicates`
and `notes/audit/asOf` give one root entry `corpus`. Running
`bdp corpus --help` lists `duplicates` and `notes`. Only under
`corpus notes` does `audit` appear, and `corpus notes audit --help`
lists `as-of`. Changing the default binding prefix changes this tree
even if the IDs stay the same.

#### Requirements

- [cli-path-from-modules] Preserve module nesting in the package-relative member key. A top-level operation without a module may be a direct package member.
- [cli-identifier-round-trip] Lower a member segment such as `getUrl` to `get-url`.
- [cli-command-derived] Derive the relative words from the full member key unless an explicit name replaces them. Check complete spellings after placement.

- [cli-mode-no-command] An operation with `modeOf` has no command of its own. It is reached only through its flag, and giving it a `name` as well fails the build.
- [cli-positional-rest] An array parameter in the last positional slot takes the rest of the positional arguments: `inspect a b c` sends `refs: ["a", "b", "c"]`. Positional slots are contiguous from 0.
- [cli-array-spelling] For an array parameter or property, read each flag occurrence as a CSV record and append its elements in occurrence order. For example, `--labels a --labels b,c` supplies `["a","b","c"]`. Use CSV double quotes around an element containing a comma, as in `--labels '"a,b",c'`. Each positional argument supplies one whole element, including any commas. This rule applies to package arguments and properties. Core's duplicate-key rule still applies to service request metadata.
- [cli-own-flags] An operation's own flags come from its parameters, except a filter `where`, a projected selector and Core Create’s `requestedId`. Core List provides the built-in predicate flags in §5. An explicit binding to an applicable built-in option under `cli-universal-bind` supplies the argument without creating another flag. Otherwise a non-positional parameter without a `source` has a flag, spelled by its `flag` hint or its dashed name. A positional parameter, or one with a `source`, has a flag only when its `flag` hint names one: `create --title` beside the title positional, `--description` beside `--body-file`. Each alias and each `source.file` adds one more. `cli-flag-clash` is checked against these, plus the operation's filter and selector flags, plus the flags of the modes that target it.

## 7. Introspection

### Requirements

#### [cli-scope-discovery] Inspect the addressed scope

For `bdp scope`, render both discovery results. Read the public root
and resolve `-/capabilities` under the trusted mount. Request JSON
explicitly for machine discovery. The root is a ServiceDescriptor.
The capabilities response is the direct Core Capabilities record.
Confirm [the selected version](protocol.lumen.md#discovery-version) in the root header and descriptor. If the default differs, first verify that the service advertises the requested version. Then request it explicitly on a new root GET. Send `BDP-Version: 0.2.3-rc.8.1.3` on subsequent requests and verify confirmation before using a result. Preserve the mount path. A challenge on the second read
does not mean the service has no capabilities.

#### [cli-member-discovery] Read the two inventories

Use [GET /-/types](protocol.lumen.md#s4-6) for visible BeadType and RelationshipType resources
and [GET /-/operations](protocol.lumen.md#s4-7) for visible Operation
resources. Request JSON for arrays of complete representations. Accept
`[]` as a successful empty index. A failed read is not an empty result.
Apply the Protocol bootstrap rules to internal reads. Discovery requires
neither a reflection Call nor an installed domain package.

Narrow type operands by their declared use. Creation takes concrete
BeadTypes. Bead filters can name abstract BeadType ancestors. A relationship
creation operand takes an applicable concrete RelationshipType. Never
offer ordinary value types from the package document in this inventory.

`bdp types` and `bdp operations` list visible descriptors. Use `bdp show <id>` to read a descriptor by its installed ID.

#### [cli-member-address] Preserve installation identity

Take the target from the selected descriptor's `id.id`. When a Package
is visible, its `members` map supplies exact relative member names and
local IDs. A slash in a member name belongs to the key. A hidden Package
can still have visible members. Do not reconstruct its full binding map
from those members or infer CLI mounts from their resource paths.

Package lifecycle commands remain open. See §6.1 for effective command
paths. Member discovery is independent of Package visibility. Deriving
command words for an Operation without resolved paths requires its
visible Package binding.

#### [cli-command-round-trips] Dispatch a projected command once

Once discovery has supplied the binding, signature and capabilities, a
command projecting one operation sends one application request on its
successful first attempt. Use the installed Call address or the operation's
specialized binding, including POST Import. Do not fetch context, read the target before a
write, or hydrate the result with extra requests. The service performs
the guard and lifecycle checks as part of the write.

Count bootstrap separately. For [Core show](packages/core/core.lumen.md),
send one application request per input, even with a selection. Use one
GET for a direct resource read. If [§3](#3-route-selection) selects the
installed Call, use its declared binding. Preserve input order and individual misses.

## 8. Errors, exit status, Outcome rendering

- A primitive returns its value or **faults** with an RFC 9457 `Problem` (the non-2xx body).
- A `call` returns an `Outcome`, internally `kind`-tagged: `success` (200) · `failure` (409,
  a declared domain `E`) · `fault` (the Problem's status) · `canceled` (HTTP 200
  for a settled JSON Outcome, with or without a reason). Preserve the canceled
  Outcome. [Protocol §5.5](protocol.lumen.md) separately covers cancellation
  during stream delivery.
- Exit status: `0` ok · `3` capability-not-supported (501) · `4` a 4xx (not-found, conflict,
  domain failure) · `5` other. The Problem/Outcome body is always emitted.
- When `--conflict=skip` completes with HTTP 200 and a valid `ImportReport`,
  exit `0` even if the service skipped records. Preserve the skipped count
  and conflict details in the report. Do not print usage. For example,
  five unchanged records and one skipped conflict at ordinal 3 are a
  successful evaluation of the requested policy. An HTTP 409 still exits `4`.
- **Outcome exit codes.**
  `success` → `0` · `failure` → `4` ·
  `fault` → the Problem's own status, by the same mapping a pre-dispatch Problem takes, so one
  Problem gets one exit status whichever side of dispatch raised it · `canceled` → `0`. Preserve
  the canceled outcome so callers can distinguish it from success.
  A disconnect alone cannot establish cancellation or rollback.
- A **usage error** exits `1`. This includes an unknown command or flag, a missing required
  argument, an extra argument, or an invalid flag value (such as a malformed `--arg` or an
  unknown `--output-format` value). The same rule applies whether the parser or the command rejects the
  invocation. The command does not dispatch the requested operation or emit a Problem.
- When a built-in, projected or service flag requires a value, a separate
  token recognized as an option leaves the value missing. Treat this as
  a usage error. For example, `--type --include` lacks a type.
  Use `--type=--include` to supply the literal string `--include`.
  Apply the usual value rules, including CSV parsing for array flags.
- Other local failures, such as an unterminated import stream, and transport failures, such
  as an unreachable server, exit `5`.
