# Beads Protocol — CLI (`bdp`)

The `bdp` CLI discovers installed types and operations at runtime.
A command can use domain vocabulary without hard-coding a package name or
an installation path. See [§7](#7-introspection) for discovery and
[§6.2](#62-names-from-a-module-to-a-command) for command names.

[Protocol](protocol.lumen.md) defines HTTP routes and status codes.
[Model](packages/model/model.lumen.md#reflection) defines installed
descriptors. [Core](packages/core/core.lumen.md) defines the data
operations and their bindings.

> **Compatibility scope.** The earlier route ledger in §3 and the
> implementation examples based on it describe the frozen OpenAPI
> catalog. For a current BDP service use the Protocol bindings and the installed
> signatures. Older examples of direct writes, enumeration, aliases and
> projection flags do not establish service support. The pre-v0.2
> [CLI design](../../docs/cli-design/legacy-beads-cli.md) is historical.
> Stdin and file input conventions and package installation remain deferred.

[core.lumen]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#PathString]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#ServiceDescriptor]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#ResourcePage]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#Capabilities]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md
[core.lumen#Alias]: https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md

---

## 1. Connecting to a scope

A `bdp` invocation targets one **scope**, named by its URI (`BdpScope` = an `AbsoluteUri`;
in v0 this is also the reachable base URL). Resolution order:

```
--scope <uri>  ›  $BDP_SCOPE  ›  the saved default (bdp connect <uri>)  ›  http://127.0.0.1:8787
```

- `bdp scope` inspects the selected service (§7). It has no `set` or `inspect` subcommand and does not change the default.
- `bdp connect <uri>` reads the scope's discovery, verifies it, and saves it as the default.
- `bdp connect` (no arg) prints the current default; `bdp connect --clear` forgets it.
- `--scope` is the only name (BDP addresses *scopes*, not transports). There is NO
  `--server`/`--service` alias — nothing has shipped, so no back-compat is carried.

> **`--store`, an implementation extension (not part of this surface).** §1 resolves a scope by
> URI, which presupposes something serving it. The Rust reference client also drives a backend
> with NO service in front of it — `inmem:`, `fs:<path>`, `pg[:<conn>]` — which is how the
> backends are exercised by hand and what the service side serves. That is outside BDP, so it
> gets a different flag name rather than overloading `--scope`, and it wins over `--scope` as the
> more specific instruction ("drive exactly this store"). `remote:<uri>` is the overlap, and
> `--scope` is the better spelling for it.

## 2. Universal flags (reserved across commands)

Reserve these spellings across generic verbs and projected commands (§6).
Each flag applies only where the selected route supports its meaning.

| flag | effect |
|---|---|
| `--scope <uri>` | the target scope (§1) |
| `--principal <id>` | the acting principal — `call` ONLY, see below |
| `--select` / `--include <ptr>` / `--omit <ptr>` / `--expand <name>` | read projection on supported routes (§5) |
| `--output-format <format>` | Select Accept and mirror the choice in Request.outputFormat for POST Calls ([Core output mode](packages/core/wire.lumen.md#service-output-mode-use-one-standard-format-preference)). |
| `--request-metadata <json>` | Supply one request metadata object ([Core service flags](packages/core/wire.lumen.md#service-metadata-cli-project-provider-flags-at-the-selected-scope)). |
| `--if-revision <rev>` | Core update and delete bind the revision guard to `arguments.ifRevision` |

> **`--principal` is a `call` flag, and this table used to claim otherwise.** It said the principal
> "rides in a write/call's `provenance`". The write half is not merely unimplemented — it is
> refused by the wire. [core.lumen] lists `provenance` among the SERVICE-SET envelope members
> (with `createdAt`, `retired`, `storageClass`): supplied on `put` it is IGNORED, and supplied on
> `create` it is refused `400` `invalid-parameter`, "because `create` is a closed input and a
> writer MUST NOT forge such a value at birth". `WriteBody` admits the member only so a
> `get` → `put` round-trip of a whole `rep` validates against the schema.
>
> Confirmed against a live scope: a `create` carrying `provenance.principals` answers `400`
> `invalid-parameter` while the identical `create` without it answers `201`.
>
> The one carrier is `Request.provenance` on POST `call`, which core declares as "the caller's part of
> provenance only (principals/message/metadata); never server fields" — so `--principal` sends
> `principals` and nothing else (a caller cannot supply `basis`). **On a write, who is acting
> reaches the service by authentication, not by a flag**, and a service "MUST NOT invent a
> principal to fill an absent role". A `--principal` on `create`/`put` is therefore a usage error
> rather than a silently dropped argument.

Accept `--request-metadata` even when the service declares no keys.
Apply [Core flag binding](packages/core/wire.lumen.md#service-metadata-cli-project-provider-flags-at-the-selected-scope)
and [Protocol §3.5](protocol.lumen.md#s3-5) on the user's requested
operation. Invalid input, including malformed JSON, duplicate keys
and conflicting metadata sources, is a usage error (§10). Exit 1
without dispatching the requested operation or emitting a Problem.
Internal bootstrap reads omit user values. An empty object adds no
request metadata headers.

## 3. Route selection

Resolve the selected operation in the addressed service. Use its declared
binding. Core import and export use the specialized backup endpoints.

### Root Show and List

Root Show and List are built in. Resolve each command independently
for this caller and mount. In automatic mode, `bdp` MUST complete
[visible operation discovery](protocol.lumen.md#s4-7), including any
remaining pages, before deciding that the requested Core member is
absent. Denied, malformed or incomplete discovery stops selection.

Count visible bindings of the requested Core authority and member name,
including a visible member of a hidden Package. An invisible member is
indistinguishable from absence. Never probe a guessed ID or infer that
a hidden installation exists.

| Visible bindings | Automatic route |
|---|---|
| None | Use the independently authorized intrinsic only if it supports the entire request. A visible List does not displace intrinsic Show, or vice versa. |
| One | Check compatibility before dispatch. For equivalent reads prefer direct [Show](protocol.lumen.md#s4-2), including pins and selectors. For List use the installed Call unless [intrinsic List](protocol.lumen.md#s4-3) preserves all semantics, permissions, limits and output features. |
| Multiple | Refuse ambiguity before dispatch, even if only one signature appears compatible. |

An incompatible binding stops selection. Never drop a projection, sort,
filter or other option, enrich a result or widen an Issue listing to
make it fit an intrinsic.

For native `bd` in automatic mode, use v0 or asbuilt where supported,
preserving Issue and Dependency arguments, flags, aliases, direction,
defaults and output. Only established absence of that native route
before dispatch permits the corresponding read through an independently
supported BDP intrinsic. An unsupported argument is not proof of absence.
Explicit package commands remain bound to their requested members.

A client offering an explicit choice MUST document the spelling and
supported routes in command help. Choose before the application request.
An explicit choice either uses that route or fails. Ambiguity, denial,
unsupported options, execution errors and missing results never trigger a
second route. This includes empty results, timeouts and resource 404s.
Count application requests per operand, separately from bootstrap and
requested continuations. Never send a route choice as an argument, metadata or URL
parameter.

### Installed operations

For `bdp scope`, read `GET /` and the advertised capabilities document
(`GET /-/capabilities`) as specified in [§7](#7-introspection).
The following table gives the [Set 1 catalog](../generated/set1/operations.json)
keys and bindings. A key identifies a package and member, never a URL.
Use [§6.2](#62-names-from-a-module-to-a-command) to resolve an installation.

| Package member | Binding |
|---|---|
| `core/create` | Call |
| `core/update` | Call |
| `core/delete` | Call |
| `core/show` | GET (preferred direct resource read) or Call |
| `core/list` | Call |
| `core/types` | GET /-/types |
| `core/operations` | GET /-/operations |
| `core/revisions` | GET /{id}/-/revisions |
| `core/changes` | GET /-/changes |
| `core/invoke` | Dispatch to the addressed operation (`call`) |
| `core/import` | POST |
| `core/export` | GET |
| `stdlib/query` | Call |
| `stdlib/search` | Call |
| `stdlib/count` | Call |
| `stdlib/groupCount` | Call |
| `stdlib/graph` | Call |

For the four fixed reads preserve the selected mount and follow the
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

The current `core/import` binding posts JSONL to
[`/-/import`](protocol.lumen.md#s6-3) and returns an
[ImportReport](packages/core/wire.lumen.md#importreport). The
`ImportAck` name below applies only to the frozen catalog.

For Core show, update and delete, accept the target at positional slot
zero or by `--target`. Supplying both is a usage error. Update and delete
take one unpinned target each. Only show accepts multiple positional
targets. Each request still takes one target.

For a [multi-ID show](packages/core/core.lumen.md#core-show-get-read-one-resource-by-get),
read each input with its own GET. Preserve pins, order, duplicates and
individual misses. Core delete takes a single target. A batch deletion
requires a separately supported operation. The number of operands alone
does not imply a second installed operation.

### Frozen route ledger

The compatibility check in `scripts/check-cli-coverage.py` compares this
table with the generated OpenAPI catalog. Use the
[Protocol route table](protocol.lumen.md) for current requests.

| command (CLI) | primitive | method · route | notes |
|---|---|---|---|
| `scope` | discovery | `GET /-/capabilities` | capabilities leg only. See §7 for both reads |
| `show <ref>` | show | `GET /{id}` | → a `rep` |
| `list` | enumerate | `GET /-/enumerate` | a page of resources, resume at this URL with `after` |
| `create …` | create | `POST /-/create` | body = the rep (`body: any`); §6 |
| `put <ref> …` | put | `PUT /{id}` | create-or-replace; `If-Match` guard; `--revive` puts over a tombstone (`?revive=true`) |
| `update <ref> …` | patch | `PATCH /{id}` | root-addressed JSON-Patch; §6 |
| `delete <ref>` | delete | `DELETE /{id}` | needs `--force`; tombstones; `?cascade`, `?dryRun` |
| `revisions <ref>` | revisions | `GET /{id}/-/revisions` | history → a `Page`. The fence, **not** a bare `/revisions` suffix — ids contain slashes |
| `call <path> …` | call | `POST /{opPath}/-/call` | one request; arguments below |
| `changes` | changes | `GET /-/changes` | JSON Lines to catch up, SSE to follow, resume after an ordinal |
| `export` | export | `GET /-/export` | JSONL snapshot under the scope action fence |
| `import` | import | `POST /-/import` | JSONL load → `ImportAck` |

### Current Call binding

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

For GET Call use form encoding, including for local reference pins.
Encode a literal plus as `%2B`. Both `+` and `%20` represent space.
Resolve client remote names locally before constructing any URL. Never send
them as HTTP scope. Use GET metadata fields and `Accept` without a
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
- `--arg-json name=JSON` sends any other type, parsed as JSON: `--arg-json n=1`, `--arg-json dry=true`, `--arg-json 'tags=["a","b"]'`. A value that isn't valid JSON is a **local** refusal (§10), and nothing is sent.

Nothing is guessed from how a value looks. A guess turned a title of `true` into a boolean (gastownhall/bdp#677). bdp-rs implements this at `ea2c6ac`.

### Batch commit message

For example, `bd batch -m "Cleaning up backlog"` supplies a comment on
the outer [Call request](packages/core/wire.lumen.md#request). Here is the
message placement for an illustrative [ordered block](packages/operation/operation.lumen.md)
with a locally resolved step. This example only shows framing. Running
`exec` alone does not guarantee rollback of earlier successful steps.

```json
{
  "arguments": {
    "body": {
      "steps": [{
        "call": {
          "op": {"id": "work/close"},
          "arguments": {"issue": {"kind": "literal", "value": {"id": "work/42"}}}
        }
      }]
    }
  },
  "provenance": {"message": "Cleaning up backlog"}
}
```

#### Requirements

##### [cli-batch-message] Bind the message once to caller provenance

When submitting a batch through Call, the CLI MUST copy the supplied
`-m` or `--message` text unchanged to the existing
[CallerProvenance](packages/core/wire.lumen.md#callerprovenance) field
`Request.provenance.message`. Preserve other caller context. Do not
duplicate the message in individual steps, operation arguments or
service-defined request metadata. The flag supplies no principal and
changes neither authentication nor the batch's execution guarantees.

## 4. Scope in a resource id

Use the [Protocol scope forms](protocol.lumen.md#s1-1). A local
reference has absent or null scope. A cross-store reference carries a
BDP scope URL. The special scope `"uri"` takes an absolute URI as its ID.
Binding names and internal store names never go on the wire as scopes.

### Requirements

#### [cli-reference-input] Convert declared references at the CLI boundary

A CLI MUST accept `id`, `id@rev`, `//remote/id` and `//remote/id@rev`
wherever the declared reference permits the corresponding scope and
revision. Keep the full ID including embedded slashes and preserve an
explicit revision exactly. Apply the same conversion to positional
operands, flag values and each typed reference element of an array
after array parsing under `cli-array-spelling`. Preserve order and duplicates.

Parse each shorthand reference separately. After any remote prefix, the
first `@` separates the BDP ID from its revision. Preserve the entire
revision suffix, including any further `@`. Never use a command-wide
revision option. For example, `show A@r1 B@r2 C` reads A at r1, B at r2
and C at its current state. A revision precondition such as
`--if-revision` guards a write and does not select a historical target.

Use the resolved parameter or element type, including `ref<T>` and
constrained references, or an explicit equivalent marker in the inline
schema. For example, a resolved schema reference to the package's
`ResourceRef` declaration identifies a reference. A parameter called
`target`, a matching object shape or a string starting with `//` alone
cannot establish that intent. Preserve explicit wire JSON, including
scope and revision. Never scan arbitrary JSON for shorthand.

The `bd remote` package manages named bindings outside this specification.
Resolve a name through a verified binding. Only an operation target may
select the destination. For instance, `show //east/issues/42@r1`
addresses the east service at the exact revision. A reference supplied
as data MUST leave the operation's destination unchanged and carry
the verified portable BDP scope URL, including the mount. Never derive
a scope URL from a nickname or substitute a discovery identity URI.

Check the declared constraints and all explicit components before
application dispatch. Refuse unknown or unverified names, conflicting
components, foreign data in a local-only parameter and pins on unpinned
parameters. For example, `delete //east/issues/42@r1` must fail even
when the east binding is available. Never fall back to a local store
or to the current revision when a requested pin cannot be read.

For example, with `east` bound to `https://example.org/blog/`, a
reference array flag `--related //east/issues/42@r1,local` followed
by `--related //east/issues/42@r1` supplies this data value.

```json
[
  {"scope":"https://example.org/blog/","id":"issues/42","rev":"r1"},
  {"id":"local"},
  {"scope":"https://example.org/blog/","id":"issues/42","rev":"r1"}
]
```

The same text in an ordinary string parameter stays literal.

## 5. Projection — read-shaping

Choose the route before selecting properties. A selector changes the
returned value. A terminal layout only presents the authorized result.
Neither operation grants access to other data.

### Requirements

#### [cli-read-projection] Bind selection to the chosen read

Use the [Core selector](packages/core/core.lumen.md#selector).
Repeated `--include` and `--omit` supply JSON Pointers into the resource
envelope. Repeated `--expand` supplies local names. `--select` supplies
the selector object. Preserve explicit empty selections.

| Read | Where the selector goes |
|---|---|
| [Direct Show](protocol.lumen.md#s4-2) | Encode the selector once as the UTF-8 JSON value of the `select` query parameter. Use one GET per operand in order, preserving the mount and any pin. |
| [Installed Core Show](packages/core/core.lumen.md#show) by Call | Bind the selector as `select` alongside `target` in the one Call per operand. On POST these are `arguments.select` and `arguments.target`. |
| [Intrinsic List](protocol.lumen.md#s4-3) | Return whole visible resources. Reject projection flags locally before the application request. Never add `select`, change to a Call or start paging to obtain another presentation. |
| [Installed Core List](packages/core/core.lumen.md#list) | When its signature and effective limits permit selection, send `arguments.select` in the one Call to the resolved operation. A false `ListLimits.selector` disables selection. An omitted restriction adds no prohibition. |
| Other reads | Require support on the addressed route or in its own installed signature and limits. Never infer it from another operation. |

Apply the [Show rules](packages/core/core.lumen.md#show) on the service.
Include first, then omit. Preserve `id` and `type` and expand only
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
URL unchanged. Never filter a delivered page locally or retry without
the option. Native Issue commands retain their own flags and defaults.

### Collection bounds and ordering

Preserve native `-n` and `--limit` on Issue commands. Respect the
logical result limit independently of delivery size. Omission and zero request
all matches on both List bindings. Explicit positive limits bound
the ordered result. Installed Core List carries `sort` when supported. Resolve the operation and check its
limits. Never add sort to intrinsic List or sort each page independently
to emulate ordering of a complete result. Follow returned Protocol Page links, never an ID cursor.
Ask explicitly for JSON when a whole array is needed.

### Compatibility paging (historical only)

The following describes the retired cursor contract only. It imposes
no defaults or continuation fields on current BDP reads.

**Legacy pages** use a [core.lumen#ResourcePage] with an `items` array and a `cursor` only
when more items remain. Each item is a full representation unless the request selects
a projection.

`--limit <n>` caps the window, `--cursor <c>` resumes after it. With no `--limit`, a read returns the whole current set in one page, bounded
by the scope's advertised `maxLimit` (a larger set returns `maxLimit` + a resume cursor).
`--limit` is ALSO spelled `-n`, matching `bd`'s `-n, --limit`, so the two CLIs can be
compared side by side without rewriting the flag.

A walk TERMINATES by the cursor going away: the terminal page omits `cursor` entirely and
sets `head: true` (bdp#492 ruled the field ABSENT on the last page, not present-and-null).
A client therefore loops while a `cursor` is present and MUST NOT treat a null or missing
`cursor` as "ask again" — that is the difference between a walk that ends and one that
spins. `head` is the same fact in positive form, for a reader that would rather test a
boolean than a field's presence.

### 5.1 Human output

#### Requirements

##### [cli-human-output] Choose the representation before dispatch

An explicit output format MUST take precedence over terminal detection.
Both `bd` and `bdp` MUST accept global `--output-format` before the
command and after its command path. Reject the retired `--output-mode`
as a usage error before application traffic. Never accept it as an
alias or assign it to a projected option. On BDP, send the corresponding
`Accept` on the addressed request. For a POST Call also set
`Request.outputFormat`. GET has no Request body. Keep internal
discovery in JSON. Do not add a query parameter, request metadata or
an operation argument. Preserve native local presentation modes and
legacy v0 command behavior. A local layout never becomes a media type.
Local-only commands send no request.
Treat `--json` where already supported as an explicit JSON choice.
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

##### [cli-product-compatibility] Preserve machine content independently of presentation

For a command replacing a native Beads command, compare the same
arguments, caller visibility and data. The JSON result MUST preserve all
information supplied by the corresponding native `--json` invocation.
Names and nesting can change and the result may carry more information.
The caller must be able to recover the original facts from this response
alone. A reference preserves an ID but cannot replace an expanded record,
a label name or a count unless the response also supplies that information.
Honor explicit selections and compare matching options, including options
that request more detail.

Default terminal output should preserve the recognizable sections, context
and relationships of the native command. Layout, typography and wording
can differ. A service can supply a different per-type
[Markdown view](protocol.lumen.md#markdown-projection).
Defaults for including, omitting or expanding content in that view apply
only to Markdown. They MUST NOT remove information from JSON or bypass
visibility checks. This rule does not add a selector to Model.

For example, consider a Task with a parent, one child, one outgoing
blocks edge, one incoming blocks edge, one incoming related edge, two
label names and two comments. The [native reader contract](https://github.com/gascity/beads/blob/c9d5848a9f844883f269ec59442bb95a0fdc5311/backend/conformance/reader_contract.go#L2188-L2209)
distinguishes detail and page counts.

| Invocation | Facts to preserve in this example |
|---|---|
| `show --json` | Both outgoing records including the blocker's description, parent ID, label names, counts 2 outgoing, 3 incoming and 2 comments, and the comment omission indicator when bodies are omitted |
| `show --json --include-dependents --include-comments` | Also the three incoming records and both comments with authors, times and text |
| `list --json` | Parent ID, label names, typed outgoing edges with their metadata, counts 1 outgoing and 1 incoming blocks edge, and 2 comments |
| Default terminal `show` | Named parent, child, blocker, dependent and related Issue grouped by role, labels and both authored comments in order |
| Default terminal `list` | Parent and child hierarchy with recognizable Issue summaries |

Count blocks edges on the page even when they no longer block readiness.
Do not substitute the number of open blockers. These examples describe
the Beads CLI compatibility target. They do not require additional
properties on every Core resource.

## 6. Typed commands — `create`, `update`, pack operations

The **type drives the shape of the command**: the CLI reads a type's property declarations +
`cli` hints and each operation's signature from discovery, and renders the verb. It ships no
pack knowledge.

**EXACT correspondence (normative).** For a pack like Issue, the rendered command shape — the
verbs, their positionals, flags, short aliases and defaults — MUST match the
pack's declaration (issue.lumen's `cli` hints + op signatures) **exactly**: no command or flag
the pack does not declare, none it declares missing. The only additions are the **universal
flags** (§2), which layer on uniformly, and (deferred) the stdin/`--file` input mechanics.

### Requirements

#### [cli-native-issue-parity] Preserve native Issue and Dependency commands

For Issues and Dependencies the package declarations and client
bindings MUST support the complete native `bd` command surface verbatim.
Replacing only the executable with `bdp` MUST preserve nested verbs,
aliases, positional order and arity, short and long flags, repeated
values, defaults, literal IDs, target selection and guard behavior.
Preserve effects, atomicity, graph direction, failures and the machine
content required by [product compatibility](#cli-product-compatibility-preserve-machine-content-independently-of-presentation).
Other types SHOULD follow the same conventions and MAY add meaningful
options or refuse inapplicable ones.

For example, `dep A --blocks B` and `dep add B A` both mean B depends
on A. Compare the stored edge and readiness of both endpoints. Verify
multiple IDs, aliases, missing values and failed guards against the
same native release and equivalent initial data. Help text alone
cannot establish compatibility.

Use declared bindings for these forms. Missing declarations or client
support are compatibility gaps. Never silently drop arguments, guess a
different operation, split an atomic mutation or bypass authorization.
A read-only client stays read-only and cannot claim full parity.

### Generic typed commands

The following generic forms do not replace the native Issue spellings
or impose generic defaults on them.

**`create`.** Each body property is a flag whose long name is the property's own name, which a
`cli.flag` hint may override (presentational only — e.g. `estimatedMinutes` renders `--estimate`;
the property is NOT renamed); a short alias is added where `cli.alias` gives one, and positionals
where `cli.positional` is set. `--type <type>` picks the concrete type (see **Type and authority** below); `--metadata <json>` sets the open metadata record. The
concrete type is required — there is no pack-shipped default (a scope `defaultType` or
`$BDP_DEFAULT_TYPE` may supply one; a pack MUST NOT).

**Type and authority.** On current Core commands, `--authority` supplies
the exact authority URI. For example, the flags
`--authority urn:example:issues:1 --type Task` use the relative member
name `Task` with that authority.
Do not send a Package bead ID or a reference object. Preserve omission.
Only an explicit ad hoc choice may produce `authority: null`.

A type argument can be a leaf such as `Task` or a longer path. Apply
[Model lookup](packages/model/model.lumen.md#type-lookup-resolve-shorthand-once).
A shorthand matches whole trailing segments. Two mounts of the same
authority and member count once. A client can report visible candidates
to help disambiguate a name. It MUST NOT disclose hidden alternatives.
Never silently qualify a shorthand from a partial inventory. The
service may still find an ambiguity. Preserve an explicit qualification through dispatch.
The subtype selector is `--type`. There is no top-level `--kind`.

**Write modifiers — the canonical 5 + 5.** `create` and `update` share ONE modifier set over
the two open sub-trees, `/body` (properties) and `/metadata` — five forms each. Lower them according to the selected route.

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

**Legacy lowering.** On the historical root-addressed `patch` route:
`--set-property k=v` → `add /body/k` · `--unset-property k` → `remove /body/k` ·
`--properties J` → one `add /body/<key>` per key (a shallow **merge-set**, NOT whole-replace) ·
`--replace-properties J` → `replace /body` · `--patch-properties A` → `A` with every path
**rebased under `/body`** (`/status` → `/body/status`). The `/metadata` five mirror this under
`/metadata`. A raw `--patch <jsonpatch>` (root-addressed — `/body/…`, `/metadata/…`, `/type`,
`/authority`) is the escape hatch for what the structured flags don't reach (e.g. `/type`).

**Exclusivity.** Per sub-tree, the **key** ops (typed `--<prop>`, `--set-property`,
`--unset-property`, `--properties`) compose — a key touched by more than one is **refused**.
The **whole-tree** ops (`--replace-properties`, `--patch-properties`) are each **exclusive**
with every other modifier on that sub-tree. `/body` and `/metadata` are independent (mix
freely across them); a raw `--patch` is exclusive with all of the above.

**create vs update.** On `create` (no prior state) only the **initializers** apply —
`--properties` / `--set-property` / typed `--<prop>` (+ the `/metadata` mirror), plus
`--type`. The **mutators** (`--replace-*` / `--unset-*` /
`--patch-*`, and raw `--patch`) presume existing state and are `update`-only.

For projected Core create, `--properties <json-object>` is the canonical
initializer for a bead. The alternative `--body <json-value>` supplies
the entire body. It MUST be an object for declared and ad hoc beads.
A non-bead resource may accept another JSON value under its contract.
Both spellings supply `arguments.body` directly, preserving nested values
including null, false and zero. Neither wraps the value in another
property. Refuse both spellings together in either order before dispatch,
even for equal values. A whole body excludes other body initializers.
Omitting all body initializers omits the argument. This create rule does
not add an Update alias or change native Issue flags.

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

The force examples in [Core client integration notes](packages/core/core.lumen.md#client-integration-notes)
describe adapters for commands that already define confirmation that way.
Never infer a projected Core flag from a product command. A preview
remains a preview and force alone never supplies cascade consent.

**Legacy patch and put.** The compatibility routes use `If-Match` for
whole-resource revision checks. The value-level CAS guards `--expect-property <field>=<value>` / `--expect-metadata
<key>=<value>` (both repeatable) are `update`-ONLY: each lowers to a JSON-Patch `test` op
prepended to the patch (`{op:test, path:/body/<field>, value}`, resp. `/metadata/<key>`), so
the write is refused — `expectation-mismatch` (422) — if the current value differs. That
mechanism fits `update`'s patch, not `put`'s whole-rep replace; for a CAS'd whole-body replace,
use `update --replace-properties {…} --expect-property …`. The guards are **prepended**, so
they compose with every modifier and are not subject to the whole-tree exclusivity.

**Dependency flags.** Native `bd` may offer create shortcuts such as
`--blocks`. The CLI hint vocabulary has no `extern.cli.edge` member.
A projected client uses the installed dependency operation and its
declared arguments. A reference field alone does not authorize an
additional Call during create.

### 6.1 The `extern.cli` hint vocabulary

These are the CLI hints a package may write, and where each one goes. A client projects its commands from them. `lumen-to-callables` checks every `extern.cli` key against these types: an unknown key, or a value of the wrong type, fails the build.

The hints ride in the metadata bags Core declares (gastownhall/bdp#873):
- the package's own front matter;
- an operation's bead `metadata`;
- each parameter's own `metadata`;
- each record property's own `metadata`;
- a type's bead `metadata`.

Authored CLI hints sit under `extern.cli`. Preserve them verbatim. The CLI projection uses them for placement and argument binding. Operation execution does not interpret them as domain semantics. Help text is not a hint: it is the declared `about` on the same declaration, and a client derives short help from its first sentence.

Rulings behind this section: gastownhall/bdp#699 (the original layout), and Donna's G1–G4 rulings of 2026-12-11, recorded in `specs/src/packages/proposed/proposed.lumen.md` on gastownhall/bdp#871.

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
  ---: The operation whose command carries the flag, by its package path, such as `issue/ready`.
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
  ---: The type whose properties declare them, by its package path, such as `issue/Issue`.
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

By default, the local binding supplies the command prefix. An explicit
package `mount` replaces that prefix. Only `/` selects the global root.

Suppose a package bound as `archive` omits `mount` and declares these
hints on an operation.

```lumen
---extern.cli.name: store
---extern.cli.aliases: [save, /store]
```

The visible installed Operation carries this metadata fragment:

```json
{
  "bdp.cli.paths": [
    {"words": ["archive", "store"], "outside": false},
    {"words": ["archive", "save"], "outside": false},
    {"words": ["store"], "outside": true}
  ]
}
```

Installation MUST resolve the complete spellings for each projected
command and expose them consistently on the installed Operation in
discovery and whole reads. Use the literal key `bdp.cli.paths` in the
Operation's bead metadata. Reserve it for the service. Reject authored
copies and client attempts to override it. Keep the original hints
intact. Recompute placement and check collisions on rebinding.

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

The Operation alone MUST suffice for placement, even with a hidden
Package. Never guess a missing placement from an installed ID, an
authored name or a compatibility catalog's `mount`. Do not project
an unresolved spelling. An explicit generic Call by ID is unaffected.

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

- [cli-universal-bind] Reserve the §2 spellings on every command. Reject collisions from derived parameter flags, property flags, aliases, file inputs, modes, filters and selectors, including short flags. A parameter with the same meaning as a universal flag can bind it once per command through an explicit `flag` hint. For example, `flag: select` binds the projection parameter to `--select`. A matching derived name never establishes a binding. The client handles `--output-format` and `--request-metadata` directly. Neither can bind an operation argument. Service hints retain Core's built-in, operation, then service precedence.
- [cli-mode-unique] No two operations claim the same `modeOf` flag on the same operation.
- [cli-stdin-once] At most one parameter of an operation sets `source.stdin`.
- [cli-selector-checked] Every `CliSelector.selector` is a valid Core `selector`, and its `include` and `omit` pointers name properties the type declares.
- [cli-printing-not-here] A flag that only changes how a client prints is not a hint. It stays in that client (G3).

### 6.2 Names: from a module to a command

A package declares OPERATIONS; a client exposes COMMANDS. One name serves both, spelled three ways, each derived from the last.

```lumen
module issue {
  module gate {
    ---: Add a waiter to a gate.
    operation addWaiter(gate: ref<Issue>, waiter: string) -> rep<Issue>
  }
}
```

| where | spelling |
|---|---|
| Lumen | `issue.gate.addWaiter` |
| the operation's path | `issue/gate/addWaiter` |
| the command | `gate add-waiter` |

- **The path comes from the module nesting.** A package source declares its operations inside Lumen `module` blocks. The top-level module is the package, and each nested module is a folder. The path is the module names and the operation's own name, joined by `/`. A `bdp.path` on the operation overrides it.
- **The package prefix qualifies.** An operation is named by its path's last segment (`issue/close`, not `issue/closeIssues`). So names need only be unique within their module: `stdlib/kv/set` and `ops/config/set` are both `set`.
- **Resolve the installed ID.** Match the intended package authority and
  member name against the visible descriptors. Use the installed resource
  ID for Call. For example, a service can install `stdlib/query` at
  `actions/42`. Under the mount `/stores/a/`, send
  `POST /stores/a/actions/42/-/call`. Never construct an endpoint by
  concatenating a binding name, CLI mount or package path. If resolution
  is ambiguous, stop before dispatch and report the candidates.

- **The command is the path without its package, each segment lowered.** A segment is camelCase. It lowers to its command word by splitting before each capital, lowercasing, and joining with `-`: `addWaiter` is `add-waiter`. Each folder is a command group. `extern.cli.name` overrides the derived words.
- **Start at the package CLI root.** Relative words resolve within that
  subtree. Never promote them to global commands when mount information
  is missing. An explicit `/` mount lets packages share the global root.
  For example, Stdlib and Issue request it, so `stdlib/dep/relate` and
  `issue/dep/add` give `dep relate` and `dep add`.
- **Keep outside placements separate.** With Memory under `memory`,
  `remember` gives `memory remember`. Its absolute alias `/remember`
  requests an additional top-level command. A client MAY decline an
  outside placement without losing the qualified command. A client
  claiming native Issue and Dependency compatibility still owes
  [the complete native surface](#cli-native-issue-parity-preserve-native-issue-and-dependency-commands).
- **Bind help and execution together.** Present only accepted, visible
  spellings in help, respecting `hidden`. When two installations or a
  built-in and a projected command compete for the same spelling, apply
  any specified route precedence. Omit an unresolved ambiguous spelling
  from ordinary help and refuse it before dispatch. Preserve all
  unambiguous spellings. Never resolve ambiguity by discovery order or
  the spelling of the installed ID.

> **Open** — Lumen's file-level module header (`module issue` with no braces) is not in the language yet. Until it is, each top-level module is one block inside one `lumen!` fence, and a block cannot span fences.

##### Requirements

- [cli-path-from-modules] An operation's path is its module nesting and its name joined by `/`, unless `bdp.path` gives one. An operation outside every module with no `bdp.path` fails the build, and so does a path two operations share.
- [cli-identifier-round-trip] An operation or module name is camelCase with acronyms written as words (`getUrl`, not `getURL`). So its command word lowers back to the same name.
- [cli-command-derived] Derive relative words from the member path without the package, lowering each segment to a dashed word, unless `extern.cli.name` gives the words. Check collisions on complete paths after placement. Two operations in the same build with the same effective command fail the build.
- [cli-mode-no-command] An operation with `modeOf` has no command of its own. It is reached only through its flag, and giving it a `name` as well fails the build.
- [cli-positional-rest] An array parameter in the last positional slot takes the rest of the positional arguments: `show a b c` sends `refs: ["a", "b", "c"]`. Positional slots are contiguous from 0.
- [cli-array-spelling] For an array parameter or property, read each flag occurrence as a CSV record and append its elements in occurrence order. For example, `--labels a --labels b,c` supplies `["a","b","c"]`. Use CSV double quotes around an element containing a comma, as in `--labels '"a,b",c'`. Each positional argument supplies one whole element, including any commas. This rule applies to package arguments and properties. Core's duplicate-key rule still applies to service request metadata.
- [cli-own-flags] An operation's own flags come from its parameters, except a filter `where`. An explicit universal binding under `cli-universal-bind` supplies the argument without creating another flag. Otherwise a non-positional parameter without a `source` has a flag, spelled by its `flag` hint or its dashed name. A positional parameter, or one with a `source`, has a flag only when its `flag` hint names one: `create --title` beside the title positional, `--description` beside `--body-file`. Each alias and each `source.file` adds one more. `cli-flag-clash` is checked against these, plus the operation's filter and selector flags, plus the flags of the modes that target it.

## 7. Introspection

### Requirements

#### [cli-scope-discovery] Inspect the addressed scope

For `bdp scope`, render both discovery results. Read the public root
and resolve `-/capabilities` under the trusted mount. Request JSON
explicitly for machine discovery. The root is a ServiceDescriptor.
The capabilities response is the direct Core Capabilities record.
Check the [wire version](protocol.lumen.md#s4-1) before using the capabilities route. Preserve the mount path. A challenge on the second read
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

`bdp type list` renders the visible type inventory. For `bdp type show`,
resolve the requested type unambiguously and read its installed ID.
Preserve the whole representation for JSON output.

#### [cli-member-address] Preserve installation identity

Take the target from the selected descriptor's `id.id`. When a Package
is visible, its `members` map supplies exact relative member names and
local IDs. A slash in a member name belongs to the key. A hidden Package
can still have visible members. Do not reconstruct its full binding map
from those members or infer CLI mounts from their resource paths.

Package lifecycle commands remain open. See §6.1 for effective command
paths. A service need not provide a package inventory to support member
discovery.

#### [cli-command-round-trips] Dispatch a projected command once

Once discovery has supplied the binding, signature and capabilities, a
command projecting one operation sends one application request on its
successful first attempt. Use the installed Call address or the operation's
specified GET binding. Do not fetch context, read the target before a
write, or hydrate the result with extra requests. The service performs
the guard and lifecycle checks as part of the write.

Count bootstrap separately. For [Core show](packages/core/core.lumen.md),
send one application request per input, even with a selection. Use one
GET for a direct resource read. If [§3](#3-route-selection) selects the
installed Call, use its declared binding. Preserve input order and
individual misses. This rule governs projected operations only. It does
not change legacy v0 routing or the recovery rules after a failed attempt.

## 8. Aliases — `alias`

A human-friendly name bound to a resource, kept in a well-known registry at
`/sys/aliases/<name>` (a system resource, like `/sys/packages`). An alias
is a **single-hop, same-scope** pointer (never an alias of an alias, never cross-scope);
resolving through it is a transparent rewrite — the reply carries `Content-Location` naming the
target's canonical id. See [core.lumen#Alias](https://github.com/gastownhall/bdp/blob/18a819a45d7d5a73072bb27a7b81c7f0684201e1/specs/src/core/core.lumen.md).

- `bdp alias <name> <target>` — bind; the shorthand for `set`. **Git-style precedence:** if the
  first argument is a known subcommand (`set`/`unset`/`show`/`list`) it dispatches there, so to
  bind an alias whose name collides with one, use the explicit `set` form.
- `bdp alias set <name> <target>` — bind or repoint (`PUT /sys/aliases/<name>`).
- `bdp alias create <name> <target>` — bind only if the name is **free**: `PUT /sys/aliases/<name>`
  under `If-None-Match: *`, which faults `identity-taken` on a live name (never an overwrite). For
  muscle-memory parity with `bd` / create-then-fail clients; a bare `set` is the upsert. Per
  [core.lumen#Alias] **Reading 1** (Donna, 2026-12-02) — `create` is NOT a reserved-root `create`
  primitive write under `sys/`; it is the standard id-rooted `put` + `ifAbsent`, so no new wire is
  involved. (`patch` on an alias stays refused — repoint is the one-field `put`.)
- `bdp alias unset <name>` — remove the binding (`DELETE /sys/aliases/<name>`); the target is untouched.
- `bdp alias show <name>` — read the alias record (`GET /sys/aliases/<name>`): its `target` and
  repoint history. Succeeds iff `<name>` is a bound alias, so it doubles as the is-an-alias
  check. (To follow the alias to its target resource, use an ordinary `bdp show <name>` — the
  overlay resolves it transparently.)
- `bdp alias list [<target>]` — the reverse lookup: with `<target>`, the names that point at it
  (`list /sys/aliases` filtered on `target`); with no argument, every alias in the scope.

> **Every one of these is GATED on the advertised `aliases` capability**, checked before anything
> is sent, and the gate is the substance of the subcommand rather than ceremony. [core.lumen] is
> explicit that aliases "are present only when the scope advertises the `aliases` capability" — and
> that "no alias-specific operation exists", which is why these are five wrappers and not a
> primitive.
>
> What the gate protects against, measured against a live `fs`-backed scope advertising no
> `aliases` **before the service-side guard below landed**: `PUT /sys/aliases/x` answered **200**
> and stored a resource with `type: "alias"` and a `target`, while `GET /x` answered **404**. The
> binding looked perfect and resolved nothing. An operator reaching for a bare `put` — the obvious
> move with no `alias` subcommand — got exactly that. A refusal is strictly better than an inert
> binding, so an ungated `alias` would be worse than none. The client gate and the service now
> agree, but they are independent: the gate still earns its place against an older service.
>
> **That `200` is now a refusal, and the rule behind it is narrower than "aliases are special".**
> Reserved first segments (`sys`, `bdp`) refuse every write by DEFAULT — Donna's ruling of
> 2026-12-01: creating a resource directly under `sys` must fail, and since an intrinsic *may*
> define writes on its own or a subordinate id but is unlikely to, refusal is the default rather
> than the exception. The check is segment-bounded, so `system/x` stays an ordinary writable id.
>
> The one carve-out is **`put` and `delete`, at a binding under `sys/aliases/`, on a scope that
> advertises `aliases`** — no other verb and no other path. That is exactly the set
> [core.lumen#Alias] sanctions: `put` binds or repoints, `delete` removes, `get` reads, `list` over
> `sys/aliases` filtered on `target` enumerates. `create` is **not** an alias verb, and `patch`
> appears only in the OVERLAY rule — a patch on an alias *name* acts on the *target*, because "the
> binding itself is addressed directly at `sys/aliases/{name}`, never through the overlay". The
> narrowing is load-bearing rather than tidy: with the verb check disabled, a `create` proposing
> `sys/aliases/byCreate` answered **201**.
>
> **This was a design gap, not a conformance defect**, and an earlier draft of this note had it
> the other way round. core.lumen is *silent* on write semantics under a reserved prefix, so there
> was no spec'd wire for an implementation to diverge from; it needed a ruling, and got one.
> (bdp#504 filed it with the class deliberately left open, which was the right call.)
>
> **Not yet implemented:** the `bdp alias <name> <target>` git-style precedence shorthand (use the
> explicit `set`), and the reverse-lookup filter's comparison, which is unsettled — core says the
> match is `target` "against the canonical id string" while the stored member is a `ref` object,
> and no scope advertising `aliases` exists to settle which. The reference client builds the
> string form and labels it unexercised.

## 9. The service-side CLI — `bdpd serve`

> **First-cut shape, for design** (replaces the ad-hoc `bdp-issue-serve`). The service side
> gets its own binary so the client (`bdp`) stays purely a client.

> **Open: the reference client currently serves too.** `bdp serve --bind <addr>` exists in the
> Rust client, because one trait behind two front ends is the claim that implementation
> demonstrates, and it is what the fleet serves with today. Whether that moves to a separate
> binary per this section, or `bdp serve` stays, is undecided — recorded as a question rather
> than settled by whichever shipped first.

A single service binary (`bdpd`, name TBD) runs a backend behind the BDP HTTP surface:

```
bdpd serve --backend <inmem|postgres|fs> [--port <p>] [--scope <name|uri>] [--default-type <path>] [--no-default-type]
```

- One uniform `serve` verb (shaped after `bd serve`); the backend is selected, not a distinct
  binary per backend (aggregator). `--scope` names/identifies the served scope; `--default-type`
  sets the deployment create-default (a scope fact, never a pack hint).
- Prints its listening address; the client points `--scope`/`bdp connect` at it.

## 10. Errors, exit status, Outcome rendering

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
- **The `Outcome` kinds mapped onto those statuses**, which the list above left implicit:
  `success` → `0` · `failure` → `4` (it IS the "domain failure" that row names) ·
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
  a usage error. For example, `--edge-types --select` lacks an edge type.
  Use `--edge-types=--select` to supply the literal string `--select`.
  Apply the usual value rules, including CSV parsing for array flags.
- Other local failures, such as an unterminated import stream, and transport failures, such
  as an unreachable server, exit `5`.

---

### Open / deferred (tracked for the review)

- The local `ids` view, the `cli.summary` table-column hint and stdin/`--file` input remain deferred.
- `pack install`/`uninstall` lifecycle capability.
- The alias registry mechanism (how names bind/resolve) — confirm in the addressing design.
- `alias` precedence sugar and the reverse-lookup filter comparison (§8).
- §9's client/service split — `bdp serve` exists today; see the note in §9.
- Package-wide CLI hint discovery remains open under [#910](https://github.com/gastownhall/bdp/issues/910).

---

## Appendix A — beads 1.3.4 v0 HTTP protocol parity

> Historical comparison only. The A-001 assessment predates the
> installed Core List sort parameter. Use §5 for current ordering
> and §6 for the required native compatibility surface.

**Why this exists.** The end goal is `bd connect` speaking BDP alongside the `bdp` client, so
**every operation in beads 1.3's v0 HTTP protocol must be expressible over BDP** without losing a
1.3.* capability. This appendix is the durable registry of that audit: the v0 operation checklist,
each operation's BDP home, and every misalignment found. New `bdp` flags MAY be added; existing
1.3.* behaviour MUST keep working.

**Pinned surfaces (audit coordinate).**
- Compatibility floor: `donnabox/beads` tag `v1.3.4` (`a60c4c3a`); v0 protocol = `internal/httpapi/routes.go` + `engdocs/design/bd-serve-v0.md` + the `cmd/bd/*_proxied_server.go` handlers.
- BDP spec: `gastownhall/bdp@6e3de3dd`, `core.lumen` blob `bde5c748` (13 primitives); stdlib `stdlib.lumen`; issue pack `issue.lumen`.
- BDP CLI impl: `bdp-cleanroom-v023@61121f9` (`crates/bdp-cli`).
- Audit order (Donna, 2026-12-02): **primitives → stdlib → issue.lumen.**

**Sidebar convention.** Where a misalignment attaches to a specific place in this doc, a
recognizable inline marker is left there: a block-quote beginning `> ⚠ PARITY[A-NNN]:` naming the
registry id below, so the collected view (this appendix) and the co-located view stay linked.

**Status legend.** `unaudited` = not yet checked · `ok` = covered, verified · `gap` = a logged
misalignment (see registry) · `watch` = suspected gap, not yet confirmed. The "BDP home" column is
a **hypothesis/roadmap until its phase audit**, not a verified claim.

**Sweep status (2026-12-01): all three phases complete — every v0 operation audited.** The beads 1.3.4
v0 HTTP surface maps onto BDP core primitives + stdlib + issue.lumen + ops.lumen with **four open gaps**,
none a hard `bd connect` blocker except where noted:
- **A-001** (degrades) — core `list` has no sort; sort via stdlib `query.sort`; the keyset ordering model
  is #498 (wire → Lydia).
- **A-002** (degrades) — `issues:delete` batch → stdlib `batch`; cascade/dryRun = #515 (I own).
- **A-006** (BLOCKS) — `closeIssue` cannot express `not_closable` (open-children refusal) + no force
  override (I own: extend issue.lumen).
- **A-007** (BLOCKS + ruling) — `addDependency` upserts a duplicate; beads refuses (`dependency_exists`)
  → needs a Donna ruling; `would-cycle` lacks structured context (I own the enrichment).

**A-003 / A-004 / A-005 resolved:** CAS conflict codes ride the issue.lumen ops' typed `Result<_,XError>`;
dependency reads + cycle detection exist (`graph`, `listDependencyCycles`, `getDependencyTree`); `getStats`
exists. issue.lumen already covers ~90% of the beads issue surface; config.* lives in ops.lumen. The only
WIRE gap for Lydia is #498 (A-001). The rest is issue.lumen/CLI work I own, plus one ruling (A-007).

### A.1 v0 operation checklist (38 operations)

| v0 operation | HTTP | cap token | BDP home (hypothesis) | phase | status |
|---|---|---|---|---|---|
| issues.get | GET /issues/{id} | issues.get | primitive `get` | primitives | ok |
| issues.list | GET /issues | issues.list | primitive `list` (no sort carrier) | primitives | **gap A-001** |
| issues.query | GET /issues:query | issues.query | stdlib `query` (bool/traversal + `sort` + select) | stdlib | ok |
| issues.count | GET /issues:count | issues.count | stdlib `count` (scalar; faceted `stats`=A-005) | stdlib | ok |
| issues.related | GET /issues/{id}/related | issues.related | issue.lumen `listRelatedIssues` (dep list) | issue | ok |
| comments.list | GET /issues/{id}/comments | — | `addComment`→`IssueComment` annotation; read via core `list`/`query` | issue | ok |
| issues.create | POST /issues | issues.create | primitive `create` (fields=issue.lumen; batch→stdlib) | primitives | ok |
| issues.update | PATCH /issues/{id} | issues.update | primitive `patch`; CAS via `precondition` (compare/has/missing) | primitives | ok (see A-003) |
| issues.delete | POST /issues:delete | issues.delete | primitive `delete`; batch→stdlib; cascade/dryRun=#515 | primitives | **note A-002** |
| issues.claim | POST /issues/{id}:claim | issues.claim | issue.lumen `claimIssue` → `ClaimError`(already-claimed\|closed) | issue | ok |
| issues.release | POST /issues/{id}:release | issues.release | issue.lumen `releaseIssue` (+`ifAssignee`) → `ReleaseError` | issue | ok |
| issues.close | POST /issues/{id}:close | issues.close | issue.lumen `closeIssue` → `CloseError` | issue | **gap A-006** |
| issues.reopen | POST /issues/{id}:reopen | issues.reopen | issue.lumen `reopenIssue` → `ReopenError`(not-closed) | issue | ok |
| issues.casMetadata | POST /issues/{id}:casMetadata | — | issue.lumen `compareAndSetMetadata` → `CasError` | issue | ok |
| issues.claimNext | POST /issues:claimNext | — | issue.lumen `claimNextIssue` → `ClaimNextError`(none-ready) | issue | ok |
| issues.sweep | POST /issues:sweep | issues.sweep | issue.lumen `sweepIssues`(tier, dryRun) | issue | ok |
| issues.batchCreate | POST /issues:batchCreate | — | stdlib `batch(atomic:false)` — best-effort matches beads | stdlib | ok |
| issues.batchApply | POST /issues:batchApply | — | stdlib `batch` of `patch` (CAS per item) | stdlib | ok |
| issues.batchClose | POST /issues:batchClose | — | stdlib `batch` (best-effort; survivors commit) | stdlib | ok |
| dependencies.list | GET /dependencies | dependencies.list | issue.lumen `listDependencies` (dep edges) | issue | ok |
| dependencies.count | GET /dependencies:count | dependencies.count | issue.lumen `countDependencyEdges` | issue | ok |
| dependencies.blocking | GET /dependencies/blocking | dependencies.blocking | issue.lumen `listBlockingAnnotations` / `graph` | issue | ok |
| dependencies.cycles | GET /dependencies/cycles | dependencies.cycles | stdlib `graph` (cycle-closing edges emitted); add-time enforce=A-004 | stdlib | ok (read) |
| dependencies.tree | GET /dependencies/tree | dependencies.tree | stdlib `graph` (roots/edgeTypes/direction/depth) | stdlib | ok |
| dependencies.add | POST /dependencies:add | dependencies.add | issue.lumen `addDependency` → `DepAddError`(would-cycle) | issue | **gap A-007** |
| dependencies.remove | POST /dependencies:remove | dependencies.remove | issue.lumen `removeDependency` (by source,target,type) | issue | ok |
| ready.list | GET /ready | ready.list | issue.lumen `listReadyWork` | issue | ok |
| ready.count | GET /ready:count | ready.count | issue.lumen `countReadyWork` | issue | ok |
| stats.get | GET /stats | stats.get | issue.lumen `getStats` → `Resource` (faceted body) | issue | ok (A-005) |
| context | GET /context | — | issue.lumen `getContext` | issue | ok |
| config.list | GET /config | config.list | ops.lumen `listConfig(prefix?)` (`config list`) | ops | ok |
| config.get | GET /config/{key} | config.get | ops.lumen `getConfig(key)` (`config get`) | ops | ok |
| config.set | PUT /config/{key} | config.set | ops.lumen `setConfig` → `config-key-protected` on reserved ns | ops | ok |
| config.unset | DELETE /config/{key} | config.unset | ops.lumen `unsetConfig(key)` → `Rev` (`config unset`) | ops | ok |
| memories.list | GET /memories | memories.list | memory.lumen: core `list` / `memories` over `Memory` | memory | ok (doc B-102) |
| memories.get | GET /memories/{key} | memories.get | memory.lumen: core `get` / `recall` / `show` over `Memory` | memory | ok (doc B-102) |
| memories.remember | POST /memories | memories.remember | memory.lumen `remember` command (upsert) | memory | ok (doc B-102) |
| memories.forget | DELETE /memories/{key} | memories.forget | memory.lumen `forget` command (= `delete`, idempotent) | memory | ok (doc B-102) |
| events.list | GET /events | events.list | primitive `changes` (JSON Lines) | primitives | direct read |
| events.watch | GET /events:watch | events.watch | primitive `changes` (SSE) | primitives | direct read |

### A.2 misalignment registry

**Resolution principle (Donna, 2026-12-02).** Issue-specific semantics that don't generalize become
**operations in issue.lumen** (invoked via the `call` primitive — a pack change, *not* a frozen-core-wire
change), which is the established pattern and the default disposition for issue-workflow gaps. The core
wire is frozen at 0.2.3-rc1; a genuine core-wire gap is rare and goes to Lydia for combined
conformance-coverage-in-one-PR. New issue.lumen operations are authored under Donna's grant and landed
through Lydia's `specs/src` combined-PR process. **`bdp-cli.md` itself is exempt from conformance
tests for now (Donna, 2026-12-02)** — we iterate freely on it to shape the spec, and the conformance
piece is built once the spec is good; only core wire + `specs/src` changes carry the coverage gate.

_One entry per confirmed misalignment, keyed `A-NNN`; `watch` rows above become entries here once a
phase audit confirms them. Severity: **blocks** (no BDP expression of a 1.3.* operation) ·
**degrades** (expressible but loses semantics/ergonomics) · **cosmetic**. Disposition: fix-in-cli ·
**new/extended issue.lumen op** (default for issue-specific) · stdlib op · wire-gap→Lydia (core, rare) ·
needs-ruling._

**A-001 — `list` has no sort / ordering carrier.** _Axis 2 (wire). Severity: degrades. Disposition:
wire-gap→Lydia (= gastownhall/bdp#498, the ordering model)._ beads 1.3.4 `GET /v0/beads/issues` pages
with an order-tagged keyset cursor and accepts `sort=created|priority` (both proven-total keys; a cursor
replayed under a different `sort` is refused `invalid_cursor`). BDP `list` is `page`-only with an opaque
`after` cursor and **no `sort` parameter on the wire** — `ListCaps.sort` is advertised but nothing carries
it (measured; #498), and `after`-continuation is defined only relative to an ordering. So `bd connect` over
BDP cannot offer sorted paging nor the keyset guarantees on `created`/`priority`. The fix is an ordering
model (cursor order-tag + the two total keys), not one flag — already filed as #498 for 0.2.4. **Not a
`bd connect` blocker** (list still works in default order; a client can sort a page), but a real capability
loss. Sidebar at §Open/deferred `ListCaps.sort`.
> _Refinement (stdlib pass, 2026-12-01):_ the sort **capability** is not wholly absent — stdlib `query`
> carries `sort?: [Sort]` (`Sort = { field: FieldPath, order: "asc"|"desc" }`), so a beads-class scope
> that offers `query` CAN order by `["createdAt"]` / `["body","priority"]`. So the residual gap narrows
> to two points, both #498's subject: (1) core `list` — the mandatory floor beads' DEFAULT list endpoint
> maps to — still has no sort, so sort requires the scope to offer the optional `query`; and (2) the
> **ordering/pagination model** is unspecified — whether `query`/`list`'s opaque `after` cursor is
> order-tagged so resume is keyset-stable and a cross-`sort` cursor replay faults (beads' `invalid_cursor`
> guarantee). Severity holds at _degrades_; the capability loss is narrower than first logged.

**A-002 — collection deletion.** The v0 `issues.delete` command accepts
multiple IDs. See [§3](#installed-operations) for the current single-target
Core contract and the separate batch requirement.

**A-003 — precondition failure is `precondition-failed` (412); beads v0 returns typed 409 conflict
codes.** _Axis 3 (CLI / error fidelity). Severity: degrades (error fidelity, not capability). Disposition:
issue.lumen compound op._ The CAS **mechanism** is present and complete: `patch` + `?precondition=<Filter>`
with the `listCondition` grammar (`compare` eq/ne/…, `has`, `missing`) over the `body`/`metadata` roots
covers every beads conditional update — `if-status` (`compare body.status eq`), `if-assignee`
(`compare body.assignee eq`), **claim-if-unassigned** (`missing body.assignee` — an explicit absence
predicate, so no absence-is-not-a-guard trap), and `casMetadata` (`compare metadata.<k> eq`). What does
**not** carry across is the fault: BDP faults a single `precondition-failed` (412), whereas beads v0's
custom methods (`:claim`, `:close`) return typed **409** conflict codes (`already_claimed`, `not_closable`,
`dependency_cycle`, …) as RFC 9457 problem+json — the codes `bd` clients match on. The issue.lumen
`claim`/`close` operations (issue phase, authored on `call`) own the translation: evaluate the
precondition, and on 412 emit the beads-specific 409 conflict code so `bd connect` surfaces what clients
expect. Not a core-wire gap. _(Revisit in the issue phase — it drives the shape of the `claim`/`close`
issue.lumen ops.)_

**A-004 — dependency-cycle ENFORCEMENT (add-time `dependency_cycle` 409) has no stdlib home; it is
issue.lumen.** _Axis 3 (semantics). Severity: ok for reads, degrades for the write guard. Disposition:
issue.lumen rel-create op._ The dependency READS all map to stdlib `graph`: `dependencies.tree` →
`graph(roots, edgeTypes, direction, depth)`; `dependencies.cycles` → `graph` emits every cycle-closing
edge (BFS visits each node once, terminates on cycles, and "a cycle-closing edge is still emitted"), so a
client detects cycles from the `Subgraph`; `blocking`/`blocked-by` → `graph` with `direction` in/out over
the blocks rel. What stdlib does NOT provide is the WRITE-TIME guard: beads rejects adding a dependency
that would create a cycle with a typed `409 dependency_cycle`. That enforcement belongs to the issue.lumen
`dependencies.add` op (a rel-create authored on `call`) — it runs the cycle check before committing the
edge and faults the beads conflict code. Not a core/stdlib gap; an issue-pack op responsibility.
_(Issue phase.)_

**A-005 — faceted `stats` has no single-call stdlib aggregate; `count` is scalar.** _Axis 3 (ergonomic).
Severity: degrades (works via N calls). Disposition: issue.lumen `stats` op (or N `count` calls)._ stdlib
`count(scope, where)` returns a single `integer` — no GROUP BY / faceting. beads `stats` (`GET /stats`)
returns grouped counts (open/closed/in-progress by status, counts by priority). Two routes: issue the
scalar `count` once per facet value (correct, but N round-trips), or author an issue.lumen `stats` op on
`call` that computes the faceted reduction service-side and returns the breakdown beads clients expect.
The latter is the clean parity path (Donna authorized authoring issue.lumen ops). Not a core-wire gap.
_(Issue phase — pairs with `ready.count` and `context`.)_
> **RESOLVED (issue pass, 2026-12-01):** issue.lumen already defines `getStats() -> Resource` — the
> faceted breakdown rides in the returned `Resource`'s body. The op exists; nothing to author. A-005 closed.
> _(A-004 likewise: issue.lumen has a dedicated `listDependencyCycles() -> [[rep<Issue>]]` returning cycle
> PATHS, plus `getDependencyTree`/`listDependencies`/`countDependencyEdges`; the cycle-enforcement home is
> `addDependency`'s `DepAddError` — see A-007 for its thin context.)_

**A-006 — `closeIssue` cannot express beads' `not_closable` (open-children / live-blocker refusal) and
has no force override.** _Axis 3 (semantics + CLI). Severity: BLOCKS (a real beads refusal `bd connect`
cannot reproduce). Disposition: extend issue.lumen `closeIssue` + `CloseError`._ beads `:close` enforces a
close policy: an issue with OPEN CHILDREN is refused with a `409 not_closable` carrying the open-children
count (`CloseOpenChildrenError{OpenChildren}` in `internal/httpapi/close.go`), overridable by a force /
cascade option (`force_close_policy`, `include_dependents`). issue.lumen's `CloseError = "already-closed"`
has only the already-closed arm — no not-closable arm, no count member — and `closeIssue(issue,
closeReason?)` has no `force`/`cascade` parameter. So `bd connect` over BDP would close an issue beads
would refuse, or could not surface WHY beads refused. **Fix (I own it — Donna authorized issue.lumen
ops):** add a `not-closable` arm to `CloseError` carrying the open-child count, and a `force?: bool`
(and/or `includeDependents?: bool`) parameter to `closeIssue`. Design in this appendix; land in issue.lumen
coordinated with Lydia (single-writer on specs/src). _(Issue phase — authored, pending.)_

**A-007 — `addDependency` UPSERTS a duplicate; beads REFUSES it (`dependency_exists`). Plus `would-cycle`
carries no structured context.** _Axis 3 (semantics). Severity: BLOCKS (behavioural divergence) — NEEDS
A RULING. Disposition: Donna ruling + extend issue.lumen `DepAddError`._ Two sub-findings:
> (a) **Re-add semantics diverge — a ruling, not just an op edit.** issue.lumen `addDependency` states a
> same-key re-add "is the upsert that `unique` already implies" → silent success. beads REFUSES a duplicate
> edge with `409 dependency_exists` (verified: "a pair carrying another type is `dependency_exists` with
> both types", `internal/httpapi/dependency_edit_test.go`). A `bd` client that relies on the refusal to
> detect "already linked" gets a false success over BDP. Which behaviour is canonical is Donna's call
> ([[fix-direction-needs-the-ruling]]); flag to Lydia → Donna. If beads wins, add a `already-exists` arm to
> `DepAddError` and drop the silent upsert.
> (b) **Thin cycle context.** beads' cycle refusal 409 carries `issue_id`, `blocker_id`,
> `blocker_is_ancestor`; `DepAddError = "would-cycle"` is a bare tag with no members. Enrich the arm to
> carry those (so `bd connect` can render the ancestor case). _Note: beads v0 REJECTS `skip_cycle_check` as
> an unknown parameter, so there is NO skip-cycle-flag gap — the check is always enforced._
_(Issue phase — (a) blocked on a ruling; (b) authored, pending.)_

### A.3 Proposed issue.lumen deltas (A-006, A-007) — design ready, landing blocked

These are the concrete changes to `specs/src/packs/issue/issue.lumen` for the two issue-phase gaps. Design
here (my file); **the landing is in Lydia's single-writer domain** — hold until she confirms she is not
mid-edit, then propose on a branch for her review. A-007(a) is additionally blocked on Donna's ruling.

**A-006 — `closeIssue` + `CloseError`.** Add the open-children refusal and a force override:
```
command closeIssue(
    issue:           ref<Issue>,
    closeReason?:    text,
    force?:          bool = false,   // override the open-children/live-blocker policy (beads force_close_policy)
    includeDependents?: bool = false // close dependents too (beads include_dependents)
  ) -> Result<rep<Issue>, CloseError>
// CloseError gains a not-closable arm that must CARRY the open-child count (see the error-model note).
```

**A-007(b) — `DepAddError`.** If A-007(a) rules "refuse", add `already-exists`; enrich `would-cycle` with
the blocker context (`blocker_is_ancestor`, the two ids) beads' 409 carries.

**Cross-cutting error-model question for Lydia (the real design point under both).** issue.lumen's typed
errors are **bare string unions** (`CloseError = "already-closed"`, `DepAddError = "would-cycle"`, …). But
beads' 409s carry **structured extension members** — the open-child COUNT on `not_closable`, both dep TYPES
and `blocker_is_ancestor` on the dependency conflicts. A bare string arm cannot carry them. Two ways to
close this, and it is a MODEL decision, not a per-op one:
- **(i) Promote the error arms to structured DUs** — e.g. `CloseError = union { alreadyClosed {}, notClosable { openChildren: integer } }` — so the context rides the typed `Result`'s `E`.
- **(ii) Keep bare-string arms and define a problem-EXTENSION convention** — the `call` fault's problem+json
  carries the members, mirroring how beads' RFC 9457 bodies do, and the string arm stays a discriminator.
(i) keeps the typing end-to-end but touches every structured error; (ii) is lighter but splits an error's
identity (the arm) from its data (the extension). This affects `ClaimError`/`ReleaseError`/`CasError` too
wherever beads attaches context. Recommend (i) for the arms beads enriches, (ii) for the rest — but it is
Lydia's model to set. _(Flagged in the sweep-complete message to Lydia; A-003's 412→409 translation rides
whichever convention wins.)_

_End of Appendix A._

---

## Appendix B — Trifecta convergence (`bd` 1.3.* ↔ `bdp-cli.md` ↔ `*.lumen`)

**Why this exists.** Appendix A audited ONE direction — can BDP *express* every beads 1.3.* v0
operation. Convergence is broader: the three surfaces that describe the same system must agree.
This appendix is the durable, complete registry of where they do and do not.

1. **`bd` 1.3.* v0 HTTP** — the compatibility floor (38 operations; Appendix A).
2. **`*.lumen`** — the normative pack specs: `core` (13 primitives) + `stdlib` + `issue` + `memory` + `ops`.
3. **`bdp-cli.md`** — this document, the CLI surface.

Three axes of coherence: **(α)** every `bd` v0 op expressible over BDP — Appendix A, *done*;
**(β)** every `*.lumen` operation *documented* in `bdp-cli.md`; **(γ)** every `bd` CLI flag
covered by a pack `cli` hint (§6 EXACT-correspondence). Appendix A settled α. **This appendix
settles β and γ** — and β is where the newly-found disconnects live. Note the surfaces are not
equal sets: `*.lumen` is a SUPERSET of `bd` v0 (BDP adds `search` / `graph` / `similar` / `lint` /
`stale` / `kv`, the alias registry, the memory relationship ops, and the admin ops), so for those
extras "coherence" means *documenting* them, not beads-parity.

**Audit coordinate.** `gastownhall/bdp@6e3de3dd`; blobs `core bde5c748` · `stdlib be52af11` ·
`issue 55517df3` · `memory 1c55d200` · `ops 1a8d7f3e`. Floor: `donnabox/beads@a60c4c3a` (v1.3.4).
`bdp-cli.md` is conformance-exempt (Donna, 2026-12-02); only core-wire + `specs/src` carry the gate.

> **Triage is deferred (Donna, 2026-12-02).** Wire-change candidates are flagged (§B.4) but NOT
> assigned to 0.2.3-vs-0.2.4 — that call waits until the whole list is in view. The core wire is
> frozen at 0.2.3-rc1; a pack op authored on the `call` primitive is NOT a wire change.

### B.1 Convergence verdict (the headline)

The three surfaces are **coherent on the core data plane** and diverge in three bounded clusters:

- **Core primitives** (`get`/`list`/`create`/`put`/`patch`/`delete`/`revisions`/`changes`/`call`/`export`/`import`)
  — fully coherent across all three. `bd`'s point / collection / event ops map 1:1 (Appendix A);
  `core.lumen` is the source; `bdp-cli.md §3` documents the route table. The only blemish is
  ordering (A-001).
- **Cluster 1 — four known product gaps** (Appendix A, unchanged): **A-001** sort/ordering (wire,
  #498, 0.2.4) · **A-002** multi-id/cascade delete (wire, #515, in-flight) · **A-006** `closeIssue`
  not-closable + force (issue.lumen pack op) · **A-007** dep re-add refuse + cycle context
  (issue.lumen pack op + one ruling).
- **Cluster 2 — three `bdp-cli.md` documentation gaps** (the β axis, NEW): the **stdlib**,
  **memory** and **ops** command surfaces exist in `*.lumen` with `cli` hints and render
  *generically* via §6's discovery-driven mechanism, but `bdp-cli.md` never *documents* them. A
  reader cannot see from this document that `bd query` / `bd memory remember` / `bd config set`
  exist, and the A/B-with-`bd` comparison (§6) cannot be drawn. **B-101 / B-102 / B-103.**
- **Cluster 3 — one error-model decision** (B-104): typed `Result<_,E>` arms are bare strings;
  beads' 409s carry structured members. A model call for Lydia (DU-vs-string).

**The load-bearing finding for triage: almost nothing here is a core-wire change.** Of every
divergence across all three surfaces, exactly **two** touch the frozen core wire — **#498**
(sort/ordering model) and **#515** (delete referential-integrity / cascade) — and both are already
filed / in-flight. Everything else is either a **pack operation** authored on the `call` primitive
(A-006, A-007, and the stdlib / memory / ops ops themselves) or a **`bdp-cli.md` documentation**
pass (B-101 / B-102 / B-103). So "make all three coherent" is overwhelmingly pack-authoring +
doc-writing, not wire surgery. (§B.4.)

### B.2 Surface convergence matrix

| capability | `bd` 1.3.* v0 | `*.lumen` home | `bdp-cli.md` | convergence |
|---|---|---|---|---|
| point read | `issues.get` | core `get` | §3 `show` ✓ | **coherent** |
| point write | `issues.create` / `.update` | core `create` / `patch`; `put` | §3 ✓ + §6 ✓ | **coherent** |
| collection read | `issues.list` | core `list` | §3 `list` ✓ | coherent **except sort** (A-001) |
| rich query | `issues.query` | stdlib `query` (+`sort`,`select`) | §5 names `query`; **no command section** | **B-101** (doc) |
| count | `issues.count` | stdlib `count` | undocumented | **B-101** (doc) |
| faceted stats | `stats.get` | issue `getStats → Resource` | §6 generic | coherent (A-005 closed) |
| text search | — (not v0 HTTP) | stdlib `search` | undocumented | **B-101** (doc; BDP-native extra) |
| dedup / lint / stale | — (bd CLI-only) | stdlib `duplicates`/`similar`/`lint`/`stale` | undocumented | **B-101** (doc; BDP-native extra) |
| kv side-store | — | stdlib `KvEntry` (generic `get`/`put`/`list`/`delete`) | undocumented | **B-101** (doc) |
| delete | `issues.delete` (batch) | `core/delete` | one target per Call | **A-002** + **B-101** |
| issue workflow | `:claim`/`:release`/`:close`/`:reopen`/`:casMetadata`/`:claimNext`/`:sweep` | issue `claimIssue`/`releaseIssue`/`closeIssue`/… | §6 generic; `bdp claim` named | coherent **except close** (A-006) |
| dependencies | `:add`/`:remove`/`.list`/`.count`/`.tree`/`.cycles`/`.blocking` | issue `addDependency`/… + stdlib `graph` | §6 native dependency shortcuts; **`graph` undocumented** | **A-007** + **B-101** |
| ready work / context | `ready.list`/`.count`, `context` | issue `listReadyWork`/`countReadyWork`/`getContext` | §6 generic | **coherent** |
| config | `config.get`/`.set`/`.list`/`.unset` | ops `getConfig`/`setConfig`/`listConfig`/`unsetConfig` | §9 is `bdpd serve` only; **client cmds undocumented** | **B-103** (doc) |
| admin | — (bd `compact`/`gc`/`purge`, non-v0) | ops `maintain`/`purge`/`recompute`/`health` | undocumented | **B-103** (doc; BDP-native extra) |
| memory | `memories.list`/`.get`/`.remember`/`.forget` | memory `memories`/`recall`/`remember`/`forget` (+ 5 rel ops) | **absent** | **B-102** (doc) |
| events / changefeed | `events.list`/`.watch` | core `changes` (JSON Lines or SSE) | §3 `changes` | direct read |
| aliases | — (not v0 HTTP) | `core.lumen#Alias` (`put`/`delete`/`get`/`list`) | §8 ✓ (+`create` now) | **coherent** (Reading 1) |

### B.3 Divergence registry (continues Appendix A's `A-NNN` with `B-NNN`)

_Cluster-1 gaps keep their `A-NNN` ids (Appendix A). The β/model gaps below are new. Disposition
vocabulary as A.2._

**B-101 — command discovery.** [§3](#installed-operations) now lists the
Core and Stdlib bindings. [§7](#7-introspection) describes how clients find
visible operations. Use the installed signature and hints to render the
command. A same-named member of another package is a different operation.

**B-102 — the memory command surface is absent from `bdp-cli.md`; and A.1 mis-marked `memories.*`
"deferred".** _Axis β (doc) + an Appendix-A correction. Severity: degrades (doc). Disposition:
fix-in-cli + A.1 corrected in this commit._ `memory.lumen` is landed with a real op surface:
`remember` (upsert), `forget` (= `delete`, idempotent), `recall` (= `get`), `memories` (= `list`),
`show` (= `get`), plus the relationship ops `createReference` / `supersedeMemory` / `createRequires`
/ `createDefines` / `createSubjectTo` and their reads. The beads v0 `memories.list`/`.get`/`.remember`/`.forget`
map onto `list`/`get`/`remember`/`forget` over the `Memory` type — **not deferred**. The A.1 rows
are corrected in this commit (phase `memory`, status `ok (doc B-102)`). `bdp-cli.md` documents none
of it. _Fix (I own): a §"Memory commands" doc section (the canonical `remember`/`forget`/`recall`/`memories`
spellings + the rel ops). (Supersedes the earlier "agent-memory plane held" belief — that hold was
lifted 2026-11-25; memory.lumen HAS ops.)_

**B-103 — the ops/admin client command surface is undocumented; §9 covers only `bdpd serve`.**
_Axis β (doc). Severity: degrades (doc). Disposition: fix-in-cli (new doc section)._ `ops.lumen`
declares the CLIENT-side ops `getConfig` / `listConfig` / `setConfig` / `unsetConfig` (the v0
`config.*` parity set, "ok" in A.1), plus `health` / `maintain` / `purge` / `recompute` (BDP-native
admin, the generalisation of `bd compact`/`gc`/`purge`). These render `bd config get/set/list/unset`,
`bd maintain`, `bd purge`, … via §6 — but `bdp-cli.md §9` only documents the SERVICE binary
(`bdpd serve`), so the client admin surface is undocumented. _Fix (I own): a §"Operational commands"
section (config CRUD + maintain/purge/recompute/health), distinct from §9's service CLI._

**B-104 — typed `Result<_,E>` arms are bare strings; beads' 409s carry structured members.**
_Axis γ + model. Severity: BLOCKS fidelity where beads attaches context. Disposition: model decision
→ Lydia._ This is the cross-cutting design point under A-003 / A-006 / A-007(b) and is restated here
as the registry's single model entry. `CloseError = "already-closed"`, `DepAddError = "would-cycle"`,
`ClaimError`, `CasError`, … are bare-string unions; beads' RFC 9457 409s carry the open-child COUNT,
the two dependency TYPES, `blocker_is_ancestor`, etc. Two closures — (i) promote the enriched arms to
structured DUs; (ii) keep bare strings + a problem-EXTENSION convention on the `call` fault.
Recommend (i) for the arms beads enriches, (ii) for the rest — **Lydia's model to set** (see A.3's
error-model note; #528 stages the issue.lumen half pending it).

**B-105 — local presentation.** A `cli.summary` table-column hint remains
deferred. See §5 for computed fields and §5.1 for Markdown.

### B.4 Wire-change candidates — 0.2.3-vs-0.2.4 triage

> **Ruled 2026-12-02 (Donna).** **#498 → accepted into 0.2.3** (take the `sort` param). **#519**
> (`rep.type` struct-vs-string, filed since this appendix) **→ flat** — `rep.type` stays a flat
> `PathString`; the fix is prose-only (correct `isType`'s §1319/§1340 wording), **no wire move**.
> **#515 (delete-RI) has since landed** on `gastownhall/bdp` main (merge `b69b5e5d`). So the RC3
> core wire = **rc1-frozen + #515 + #498(sort param)**. NOTE: the external-review wave (#520–#525,
> #504, #499) opened further `area:core` issues after this appendix; none moves the frozen wire
> beyond #498 — their wire-vs-prose split is the pending triage pass, not yet recorded here.

The two divergences below are the only ones that touch the frozen core wire. Everything else in
§B.3 and Cluster-1 is a pack op (authored on `call`) or a `bdp-cli.md` doc pass — **no core-wire
change**.

- **#498 — ordering model (A-001).** Touches core `list` (no `sort` carrier on the wire) + the
  cursor order-tag that makes `after`-resume keyset-stable. Pack `query` already carries `sort?`, so
  the residual is the MANDATORY floor + the pagination model. _**Ruled 0.2.3** (Donna, 2026-12-02):
  take the `sort` param. Core `list` gains the wire carrier (grammar keyed to `ListCaps.sort`);
  bdp-cli.md's `list` surface mirrors it once Lydia shapes it in `specs/src`._
- **#515 — delete referential integrity / cascade (A-002).** The historical
  cascade discussion concerned RC3. For current behavior see
  [Core delete](packages/core/core.lumen.md#delete).

_Not wire (listed to close the triage): A-006, A-007, B-101, B-102, B-103, B-104 — all pack-op or
doc. The alias Reading-1 (`create` = `put` + `If-None-Match:*`) is wire-NEUTRAL: it reuses the
existing `put`/`create` mechanism, no new primitive ([core.lumen#Alias])._

### B.5 Disposition — what lands when

- **Tonight (my file, conformance-exempt):** this Appendix B; the A.1 `memories.*` correction
  (B-102); the §8 `alias create → put + ifAbsent` mapping (Reading 1, unblocked).
- **Lydia (her `specs/src` domain):** `core.lumen#Alias` Reading-1 prose (confirmed; wire-neutral;
  independent of #515) · issue.lumen A-006/A-007b (#528, after #515) · the B-104 error-model
  convention.
- **Donna (rulings + triage):** A-007(a) re-add refuse-vs-upsert · #498 / #519 / #515 **ruled
  2026-12-02** (§B.4) · the remaining `area:core` backlog (#520–#525, #504, #499) wire-vs-prose
  triage is pending.
- **Next authoring pass (post-triage, I own):** the stdlib / memory / ops command sections in
  `bdp-cli.md` (B-101 / B-102 / B-103), making β coherent.

_End of Appendix B._
