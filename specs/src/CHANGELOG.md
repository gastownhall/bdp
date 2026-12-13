# BDP Core — Changelog

Versions of the BDP Core specification (`core/core.lumen`, the normative source,
and `bdp.md`, the narrative). This is pre-1.0 and `status: draft`: each entry
marks what moved so an implementer tracking the spec in parallel can diff against
it. Strict semver (patch = non-breaking) tightens once the draft stabilizes. The
version lives in `bdp.md` frontmatter and the `core.lumen` header; this file is
the delta log.

## 0.2.3 — unreleased

Draft changes toward the next release (pre-1.0, status: draft).

- **BREAKING — history and change mirrors, client-side backup framing (#942, #946).**
  Read history with `enumerate` on `/sys/revisions` and changes on `/sys/changes`.
  Append a canonical id for one resource. `core.enumerate.revisions` advertises history.
  The `revisions` and `export` primitives and their capability records retire.
  `bdp export` writes a framed file from scope or history pages. Where a log is
  available `ExportBegin.cut` copies the opening `Page.cut` ordinal, replacing
  `ExportBegin.cursor`. Start replay with `from=cut`.

- **BREAKING — streams, cursors and sinks replace channels (#942, #948).** A `Stream` bead
  (wire type path `"stream"`, beside `"operation"` and `"beadtype"`) replaces `Channel` (`"channel"`)
  as the descriptor of a readable sequence: `itemSchema`, `retention`, `finite?` and `delivery?`
  (`broadcast` | `single`); `direction`, `pushSchema`, `pullSchema` and `cardinality` are gone.
  `enumerate` reads the scope (`/-/enumerate`) or a Stream (`/{stream}/-/enumerate`), takes the
  selection once plus `from` on an infinite Stream, refuses `sort` on a Stream, and answers
  `Page<T> { items, next?, head? }`: `Page.cursor` and `Page.channel` become one `next`, a
  `Cursor` that is now an absolute URL the service mints. `pull` is a `GET` on that URL
  (`limit` and `transport` only; `after`, `from` and `ReadRequest` are gone), a `jsonl` read names
  the next cursor in `Link: <…>; rel="next"` instead of `BDP-Cursor`, and every `enumerate` and
  `pull` answer is `Cache-Control: no-store`. `/sys/changes` is a Stream, read with
  `GET /sys/changes/-/enumerate`. `PullCaps` keeps only `sse` and `jsonl`; the Stream selection
  flags move to `EnumerateCaps.streams` (`StreamCaps`). On the write side a factory answers a
  `Sink<T>` URL and `push` writes to it (`POST <sink>`, with `final`, `abort` and a `page` or
  `jsonl` transport); `import` becomes a sink factory answering a `PushAck` (which gains `sink`,
  `closed`, `aborted`, `report`, and a `Conflicted` result), and sheds `importId` and
  `fromOrdinal`; `ImportAck`, `ImportResult` and `ImportId` are gone. The `/{channel}/-/pull` and
  `/{channel}/-/push` routes are retired; the catalog writes `pull` at `/sys/cursors/{cursor}` and
  `push` at `/sys/sinks/{sink}` (D.1). `channel-not-pullable` and `channel-not-pushable` leave the
  Problem register (eighteen codes). `export` continues by its `rel="next"` cursor instead of
  `after`, and its cut is a cursor into `/sys/changes`; `revisions` answers a `Page` with `next`.
  stdlib `query` answers a `next` cursor, and `reflect`'s `memberType` `"channel"` becomes
  `"stream"`.

- **Core's requirements carry stable ids (#756).** Each of the 165 requirements the gate counts is
  now an `[id] Title` heading under its declaration's `Requirements` section, the form the packages
  already use (for example id `rev-opaque`, titled "A `Rev` is compared for equality only"). The id is the
  requirement's permanent name; the title is a one-line summary; the text is unchanged. Principal's
  `displayName` requirement moves from inside the type block to Principal's own `Requirements`
  section, so it can carry an id. §4's fourteen store-wide guarantees stay a numbered list. No
  obligation text changes, so no schema, OpenAPI, catalog or register change; in the extract the
  one moved line now sits on `Principal` instead of its `displayName` member.

- **A package catalog exports its bead types, with `refines`, `abstract` and their metadata.** The
  generated `*.callables.json` `types` list used to hold only records with CLI hints, so `issue`
  carried `Issue` and none of its 13 subtypes. It now also holds every bead type (a record whose
  `refines` chain reaches `Bead`), in declaration order. Each entry gains `refines` (its one parent,
  as the source spells it), `abstract: true` when the source marks it, and `metadata`: the type's
  bag as the source wrote it (for example `bdp.storageClass`), with its CLI hints under
  `extern.cli` as before. `issue` gains 13 types, `memory` 6 and `stdlib` 4. Catalog only: no
  schema, OpenAPI or Core change. Additive: a client that ignores the new keys sees what it saw.

- **BDP admits no exact-decimal type (#888, Donna 2026-12-11).** A package declaration whose type
  is, or contains, Lumen's `decimal` or `decimal128` is refused when the package is installed; an
  exact quantity travels as a string type. No package source uses either today, so no schema,
  OpenAPI or catalog changes. One new Core requirement.

- **Operations, parameters, properties and return clauses carry their description (#873).** A
  package member (operation, type or channel), a `ParameterDeclaration`, a `BeadSchema` `Record`
  property and the new `Signature.returns` each gain `about?: Markdown`; the last three also gain
  `metadata?: Metadata`, an open bag for tool namespaces (`extern.*`). The description lives only in
  `about`, never copied into `metadata.about`. A scope serves a package member's `about` and bags
  verbatim and never interprets `extern`. New core type `Markdown` (a string). Additive: every new
  member is optional. One new Core requirement.

- **`StorageClass` is spelled as it travels: `"durable" | "ephemeral" | "intrinsic"`.** The source
  named the arms `Durable` / `Ephemeral` / `Intrinsic`; the wire was already lowercase. No schema,
  OpenAPI or catalog change. The two wire examples that showed `storageClass: Durable` now show
  `"durable"`.
- **The change-event records declare their `kind` tag, and are closed (#791).** Each record
  `ChangeEvent` names as an option (`Created`, `Updated`, `Deleted`, `CallEnter`, `CallLeave`) now
  declares the tag it already carried on the wire, `kind: "created"` and so on: the option's name in
  kebab-case, required. With the tag declared, the `...: any` added to the six change-event records
  as a stopgap is removed, so they are closed as their source always meant. Schema and OpenAPI
  change: an event carrying a member Core does not declare no longer validates. The generator
  applies the same rule to any union option that names a record; today only `ChangeEvent` has any.

- **The change-event records say they are open.** `ResourceChange`, `Created`, `Updated`,
  `Deleted`, `CallEnter` and `CallLeave` are written `is` their base plus `...: any`, in place of a
  record spread. They were already open on the wire (each arm's `kind` tag rides there); the
  source now says so. No schema, OpenAPI or catalog change.

- **A revive's details are settled (#811).** A revive is a full `put`, so it may change `type` or
  `authority`. The changefeed reports it as `Created` (its `inception` is `revive`), not
  `Updated`. A `precondition` sent with it is evaluated against the tombstone: `missing` matches
  a body field, and every other arm faults `412`.
- **`import` declares `415` (#759).** An `import` body that is not `application/jsonl`, or that
  omits `Content-Type`, faults `415` (`unsupported-media-type`), present-or-fault as for a direct
  `patch`. The tier-1 surface gains one row (46 → 47).
- **Round-trip fidelity covers `metadata` too (#793).** A scope returns `metadata` values exactly
  as given, or refuses the write `400` (`validation-failed`), as it already did for `body`.
- **A filter on `authority` compares the served form (#794).** A filter value with no scope or a
  bare scope id is resolved against the scope first. An absolute URI (a URN, a `tag:` URI, any
  other scheme, or an absolute scope URL) is compared exactly as written, never resolved as a
  relative URL. One new Core requirement.
- **`isType` with no authority matches the type path under any authority (#747).** A `type`
  carrying an `authority` matches that authority only. An ad-hoc type never matches a reserved
  core type path.

- **A scope serving browser clients on another origin has a CORS binding (#603).** New Appendix
  D.10. The preflight is answered before authentication, from the route table alone, so it never
  discloses whether a resource exists. It lists the request headers to allow (the request context,
  the write guards, `Content-Type`, `Accept`) and the reply headers to expose (`ETag`, `BDP-Cursor`
  and the rest of the reply context). A scope that serves no such clients is unaffected.
- **The discovery floor answers without credentials (#603).** `GET /` and `GET /sys/capabilities`
  MUST answer an unauthenticated request; any other read MAY require authentication.
- **`Duration` is an ISO 8601 duration (#573).** For example `P30D` or `PT15M`, in RFC 3339
  Appendix A's grammar with uppercase designators; the schema gains `format: "duration"`. A
  client may accept friendlier input and lower it. One new Core requirement.
- **A deleted resource can come back, by `put` with `revive` (#811).** `put` gains `revive?: bool`
  (`?revive=true`, CLI `--revive`). On a deleted id it mints a new live revision continuing the
  same history, with the tombstone's revision as its `previousRevision` and `inception: revive`.
  Without the flag a `put` on a deleted id still faults `410`. On a live or never-used id `revive`
  is an ordinary `put`, so adding is one request in every case. `patch` cannot revive, and
  `create` at a deleted id still faults `identity-taken`. `permanent` now promises that an id is
  never reused for a different resource; an unpinned reference faults `410` while the resource is
  deleted and resolves again once it is revived. Wire change: the `revive` query parameter on
  `put`, `Provenance.inception` gains `revive`, and `PutCaps` gains a required `revive: bool`. The
  provider kit and its fixtures follow. One new Core requirement; §4 guarantee 1 is reworded.
- **`import` accepts a filtered export and refuses only a projected one (#814).**
  `ExportBegin.partial` is replaced by two labels: `filtered` (`where` applied: whole resources, a
  subset) and `projected` (`select` applied: cut-down resources). Both omitted means a complete,
  unprojected export, byte-identical to today's unlabelled stream. `import` accepts a `filtered`
  stream and refuses (`400`) a `projected` one, read off the first record. `import` now says it
  never deletes a resource absent from the stream. So `export` with `where`, then `import`, round
  trips. Wire change: `ExportBegin` loses `partial` and gains `filtered` and `projected`. The
  provider kit and its fixture follow. One new Core requirement.
- **The filter gains a `not` condition (#800).** `listCondition` gains `not { condition:
  listCondition }`, wire `kind` `"not"`, and `ConditionKind` gains `"not"`. It matches exactly when
  its inner condition does not, so `not` over a condition on an absent member matches: "`pinned`
  is false or not there" is one condition. It applies to `enumerate`'s and `export`'s `where` and
  to a write's `precondition`, and a scope advertises it in `EnumerateCaps.conditions`. Wire
  change: a new arm in the `listCondition` union and a new `ConditionKind` member. The provider
  kit validates and evaluates `not` and probes it when a scope advertises it. One new Core
  requirement.
- **A scope may advertise which `matches` modes it takes (#818).** New optional
  `EnumerateCaps.matchModes?: [ "substring" | "glob" | "regex" ]`. Present, it lists exactly the
  modes the scope honours, and a `matches` in an unlisted mode faults `400`
  (`invalid-parameter`); absent, a client knows nothing beyond `conditions`, as before. A write's
  `precondition` takes the same modes. D.8's `400` row names it as the one sub-option a scope may
  advertise. Wire change: one optional capability member. The provider kit accepts it, skips row
  probes in an unlisted mode, and checks that one unlisted mode is declined.
- **`temporarily-unavailable` joins `ProblemCode` (#615).** D.8 named it as the shape for a
  deliberate backpressure 503, but the closed `ProblemCode` list did not hold it, so no 5xx body
  validated as a `Problem`. It is now a Core code with its own D.8 `503` row, still off-surface
  like the rest of the 5xx band. D.8 also says a 5xx answered by something other than the service
  (a proxy, gateway or load balancer) need not be a Core `Problem`, and a client must not treat a
  schema mismatch on a 5xx as a protocol fault. Wire change: `ProblemCode` gains one member (19 to
  20).
- **`patch`'s `415` has a code: `unsupported-media-type` (#759).** `ProblemCode` gains a
  nineteenth member, and D.8's `415` row names it: a direct `patch` body whose media type is not
  `application/json-patch+json`, or that omits `Content-Type`. Wire change: the `ProblemCode` enum
  in the generated schema gains the member. Before this, three implementations sent three
  different codes for the same refusal.
- **An Intrinsic resource is never pinned, and its validator is stated (#695).** A `show` pinned
  to a `rev`, or `revisions`, of an Intrinsic resource faults `400` (`invalid-parameter`), at any
  `rev`. A reference to an Intrinsic never carries `rev`: its `rev` is a content-derived validator
  for conditional reads, not a revision. A `show` with `If-None-Match: "<rev>"` answers `304` when
  the validator is unchanged (stated in `StorageClass` and in D.3). The validator `rev` is present
  even on an `unversioned` scope, as the one stated exception to `rev` being absent there;
  `RevisionModel` and §4 guarantee 5 say so. One new Core requirement.
- **A `unique` relationship is keyed by the type that declares `unique` (#776).** The natural key
  of a `unique` relationship is (the declaring type, `source`, `target`). A subtype inherits the
  declaring type's key, so a `Dependency` declared `unique` on its abstract parent admits one edge
  per pair whatever its subtype; a concrete type that declares `unique` itself keys per type. This
  removes the `rel` text that gave the key two ways (the pair alone, and the concrete type plus
  the pair), and `RelationshipType.unique` follows.
- **`unpinned<T>` structurally forbids `rev` (#639).** `type unpinned<T> is ref<T> { rev?: null }`:
  the optional `null` narrows the base `Rev`, nothing satisfies both, so `rev` can only be absent.
  `rev: null` is refused too. A `rev` where an unpinned reference is expected faults `400`
  (`invalid-parameter`), never ignored; `put`'s `resource` no longer says "`rev` ignored". One new
  requirement names every unpinned position. Over HTTP the core primitives take the resource from
  the path, so the refusal reaches only a reference sent in a body (`call`, the CLI, the stdlib
  `deleteMany`'s `refs`). Wire: no message shape changes; only `$defs/unpinned` tightens. One new
  Core requirement.
- **An ordering comparison matches only a value of its operand's JSON type (#766).** `lt`, `le`,
  `gt` and `ge` compare a number only with numbers, a string only with strings and a boolean only
  with booleans; a field value of any other JSON type is a no-match. Before this, the one total
  order meant `published lt "2020"` also selected every `null`, boolean and number. `sort` keeps the
  total order, since it must place every resource, and `eq`, `ne` and `in` are unchanged. The same
  holds for `enumerate`'s `where`, a write `precondition` and the stdlib `query`.
- **The core authority has a stated value (#768).** It is a pinned reference to the core
  specification: `{ "scope": "uri", "id":
  "https://github.com/gastownhall/bdp/blob/main/specs/generated/core.md", "rev": <the spec
  revision> }`, where `rev` is the revision the scope reports in `ServiceDescriptor.revision`. The
  `id` names the generated document, not a source file, so a source move cannot break it again.
  A scope writes this value wherever it serves a Core type absolutely. One new Core requirement.
- **`/sys/capabilities` answers the resource envelope (#764).** `GET /sys/capabilities` is a
  `show` of the `/sys/capabilities` resource and answers its `rep<Capabilities>` envelope; the
  `Capabilities` document (`core`, `scope`, and any package members) is its `body`. The gate, the
  provider kit and the OpenAPI already required this shape; Core now says it in a requirement, and
  the discovery list describes the body rather than showing it as the response. One new Core
  requirement.
- **A filter or sort may name a `computed` member (#743).** `enumerate`'s `where` and `sort`, and
  `export`'s `where`, may name any member of the resource as it is read, computed members
  included, matched and ordered on the current derived value. A scope that cannot evaluate one
  declines `400` (`invalid-parameter`) and never ignores the condition. `show` and `enumerate` now
  each say that a `select` on a scope advertising `selector: false` faults `400`
  (`invalid-parameter`), as `export` already did. Three new Core requirements.
- **An ad-hoc type is never a subtype of a Core type (#795).** A client may write a bare
  `channel/custom` with no authority; an `is-a` over `channel` no longer matches it. A type is a
  Core type's subtype only through a declared `refines`, never by path prefix alone, and the
  prefix reading holds only within one authority. The reservation's promise that an `isType` over
  a Core type never mixes in client data is stated for a `type` that carries the core authority
  (#768). One new Core requirement.
- **An unknown `expand` name is judged against the scope (#767).** A name is known when some
  type the scope hosts declares a member of that name as a reference (at any depth of its
  `bodySchema`), or it names `authority`, a relationship's `source`/`target` or an alias's
  `target`. An unknown name faults `400` (`invalid-parameter`) on `show`, `enumerate` and
  `revisions` whatever the read returns; a known name a resource lacks contributes nothing. So the
  same request no longer succeeds or fails by which resources a page holds. Until `ShowCaps`
  advertises the set (0.2.4), a client derives it from `reflect`. One new Core requirement.
- **"Unchanged" means equal as a JSON value (#816).** A write that leaves a resource's state
  unchanged mints no revision and no event; `Rev` now says how that is decided. The representation
  (`type`, `authority`, `body`, `metadata`) is compared as a JSON value: member order and
  insignificant whitespace do not count, numbers compare by value and strings by their characters.
  Service-set envelope members and `computed`/`readonly` members are left out. Stored bytes never
  decide it, so re-serializing a resource mints nothing. `put` and `patch` point to the rule. One
  new Core requirement.
- **Scope relocation is recorded as open (#62).** Core §0's open / parked list gains scope
  relocation: a bead's identity is the scope URL plus the id, so it does not yet survive the scope
  moving to a new URL. Deferred past 0.2.3, not designed. No wire change; no requirement change.
- **A resource's own `authority` is served absolute (#794).** The rule that every served
  `TypeRef` carries an absolute authority now names the resource envelope's `authority` too: every
  read (`show`, `enumerate`, `revisions`, `export`) and every change event serves it absolute. A
  scope may still store it absolute or as given. Before this, a read could show a relative
  authority while the resource's `Created` event showed the absolute one. The `Authority` text
  notes that a relative authority is a convenience for rapid iteration.
- **A body number a scope cannot store exactly faults `validation-failed` (#793).** The
  round-trip fidelity rule on `rep` named `invalid-parameter`, while D.8 gives a bad value inside a
  body `validation-failed`. The rule now names `validation-failed` (`400`), and D.8's
  validation-failure line covers a limit of the scope itself as well as a declared constraint. The
  status stays `400`; only the code a scope sends for this case changes.
- **A write's `BDP-Provenance` header is a closed `CallerProvenance` (#641).** The header on
  `create`, `put`, `patch` and `delete` carries the same shape `call` takes: attested principals,
  a message and metadata. Any other member, including a service-only field or a principal's
  `basis`, is refused `400` (`invalid-parameter`). No fault surface moves; every write already
  declares `400`.
- **The read parameter `format` is renamed `transport`, and only `pull` takes it.** It takes a
  `Transport` (`page`, `jsonl` or `sse`), so the parameter now has its type's name. Wire change:
  the request header is `transport`, the optional query form is `?transport=`, the `ReadRequest`
  member is `transport`, `pull`'s `Vary` names `transport`, and the CLI arm is `--transport`.
  `enumerate`, `revisions` and `export` each have one pattern (a `Page`, a `Page`, `jsonl`) and
  no longer take the parameter, so they no longer refuse a non-matching value with `400`: a
  `transport` sent to them is not read. Entries below that describe those refusals are
  superseded by this one.
- **An omitted `transport` means `page` (#815).** A `pull` with no `transport` is answered as a
  `Page`, and the default is applied before any capability check, so a pull that names no
  transport never faults on transport. One new Core requirement.
- **Filter absence is operator-keyed (#594).** An absent field is never a fault. `missing`
  matches it; every other field-bearing condition (`has`, `compare` with any `op`, `matches`,
  `contains`, `containsAny`, `excludes`) does not. A field present with the value `null` is
  present. The same table governs `enumerate`'s and `export`'s `where` and a write's
  `precondition`.
- **The service descriptor says which BDP versions a service speaks (#720).** New
  optional `ServiceDescriptor.supportedVersions?: [ SupportedVersion ]` lists every BDP
  version the service can speak; each `SupportedVersion` carries the `version` (SemVer)
  and a `spec` link to where that version's text is published, which may name a commit or
  a release tag. Entries are objects so later fields are additive. `version` is the full
  SemVer this response speaks, a pre-release suffix included; `revision` is the spec
  commit behind it, the per-commit axis that tells apart commits sharing one `version`.
  Additive only: no field becomes required, and a descriptor without `supportedVersions`
  is unchanged. How a client asks for a version is left open here.
- **`list` becomes `enumerate`, a channel factory at the scope root.** `GET /-/enumerate?where=…&sort=…&select=…`
  (with `POST` to the same address when the parameters outgrow the URL) answers with a
  `Page`: the first matching resources in `items` and, when more remain, a finite,
  ephemeral `channel` holding the rest, read with `pull` at `/{id}/-/pull`. The selection travels
  once; a `pull` carries only a position. The answer carries `Cache-Control: no-store`. Beside
  `GET /` (discovery), `GET /-/enumerate` is the scope's bootstrap read. `ListCaps` is now
  `EnumerateCaps`, advertised as `Capabilities.core.enumerate`. A scope offering `enumerate` offers
  `pull` on the channels it opens.
  - **`revisions` is a channel factory too**: `GET /{id}/-/revisions` answers with the first
    revisions and a channel holding them all; it no longer takes `after`.
  - **The cursor-carries-selection rule now covers `export` alone**; `enumerate` and `revisions`
    need no such rule.
  - **stdlib `query` answers in the same shape** (`ResourcePage`; `items` replaces
    `initial`). stdlib `reflect` is unchanged.
  - **One answer shape, `Page`.** `Page` gains `channel?`. No separate `Enumeration` type. A first
    answer that opens a channel carries `channel`, which holds the whole sequence from its first
    value, and `cursor`, where `items` stops; the next request is `pull` with `after`, like every
    later one, and a `pull` with no `after` starts at the beginning, so the bare channel can be
    handed to other code. `limit: 0` sends no values and always opens the channel.
  - **A hard cutover, as `get`→`show` was:** `/-/list` and `Capabilities.core.list` are removed,
    not aliased.
- **The `get` primitive is renamed `show`.** "BDP get" and HTTP `GET` were hard to tell apart in
  speech and prose. The primitive is still read by `GET /{id}`; only its name moves. On the wire:
  - the discovery member `Capabilities.core.get` is now `core.show` (its type `GetCaps` is now
    `ShowCaps`, same members);
  - the OpenAPI `operationId` is `show`;
  - the optional body-form read is `POST /{id}/-/show`.

  A service advertises `show`, and a client reads `core.show`. stdlib `getMany` follows: it is
  now `showMany`, with CLI name `show` (see the stdlib changelog). Other names that contain `get`
  (`ops/config/get`, `bd kv get`) are unchanged.
- **Paging without re-sending the query.** Before this change every next-page request re-sent the
  filter, order and projection, and nothing said what a service did with them; two services
  disagreed (one refused a changed filter, one silently served it). Three parts:
  - **A cursor carries its selection** on `list`, `revisions` and `export`. A request that resumes
    with `after` need not repeat `where`, `sort` or the projection (or `export`'s `revisions`), so
    `GET /-/list?after=<cursor>` is a whole next-page request. One that repeats them must repeat
    them unchanged (equal as decoded JSON values), or it faults `400` (`invalid-parameter`). `limit` and `transport` may change between pages. `list` stays a
    primitive, readable by `GET` from a browser.
  - **A channel can end, and an operation can return one.** `Channel` gains an optional `finite`
    flag (absent or false: live). A read that delivers the last event of a finite channel says
    so: on `page` the `Page` has no `cursor`; on `jsonl` the response has no `BDP-Cursor`; on `sse`
    a final event named `end` precedes the close. `BDP-Cursor` is now stated for a jsonl `pull` as
    well as `export`. An operation whose result is a sequence may deliver it through a finite,
    ephemeral channel it creates for the call; a position it has delivered is fixed. An ended
    channel stays readable (empty, no cursor) until the service retires it; a retired one faults
    `410`.
  - **stdlib `query` returns its first matches and a channel for the rest** (`QueryResult`:
    `initial`, and `channel` only when more remain). The query travels once, in the call; later
    pages are `pull` reads of the channel. `query` takes a `limit` and no longer takes a
    `ReadRequest`.
  Five new Core requirements (133 → 138).
- **Asynchronous invocation and `cancel` are removed.** `call` is synchronous only: the
  `?mode=async` parameter, the `202` + `Location` reply, the `AsyncResult` type, the `cancel`
  primitive and its route `POST /{asyncResultId}/-/cancel`, `CancelCaps`, and the `async`
  members of `Operation`, `Request` and `CallCaps` are gone. Core has twelve primitives, not
  thirteen. Nothing in the four packages used asynchronous invocation, the scheduler it was
  designed to serve is not in this specification, and `replyChannel` named a channel nothing
  defined. It returns when there is a design for long-running work to hang it on. The
  `canceled` arm of `Outcome` stays: a service may still stop an operation it is running. One
  requirement line leaves with `cancel` (134 → 133); five are reworded to drop the async case.
- **Aliases are stored data; one answer for a `put` at an alias name; writes under a
  reserved root are refused by default (#589, #504, #635).** Three statements about an
  alias could not all hold: the `Alias` section called it an ordinary bead that a client
  binds with `put` and that carries its own history, while `StorageClass` and the fixed
  type paths listed `sys/aliases/*` as `Intrinsic` (computed, no history, never exported)
  and refused any client `put` of the reserved type `alias`. Now: an alias is STORED
  client data — exported, on the changefeed, versioned like any bead — and `alias` is the
  one reserved type a client writes, only at `sys/aliases/{name}` on a scope advertising
  `aliases`. A `put` at a live alias NAME had two conforming answers (write the target, or
  `identity-taken`); the guard now decides, as it already does for a retired id: a bare
  `put` resolves through the alias and writes the target, a `put` under
  `If-None-Match: *` asserts the name is free and faults `identity-taken`, and `If-Match`
  / `?precondition=` are judged against the target. New rule on `PathString`: a `create`,
  `put`, `patch` or `delete` under a reserved first segment (`sys`, `bdp`) is refused
  `invalid-parameter` (400) unless the owning resource sanctions the verb; the alias
  sanctions `create` (exact `requestedId` only), `put`, `patch` and `delete` at
  `sys/aliases/{name}`; nothing is sanctioned under `/sys/packages/` (Core defines no
  install write). An alias NAME is an id and may contain `/` (`sys/aliases/foo/bar` binds
  the name `foo/bar`); resolution matches the whole id, never a prefix. Because aliases
  are now exported, `import` into a scope that does not advertise `aliases` rejects each
  alias record as `Conflicted` and continues — the names are not restored there.
  Wire-behavioral: a scope that accepted writes under `sys/` (or
  answered `identity-taken` to a bare `put` at an alias name) changes its answer. No
  shape, schema or status-set change. Guarantee 1 (§4 Conformance) gains a sentence: the id
  is the scope's public name; how a store locates a resource — any internal key, and any
  change to it — is not part of the protocol, is never written in place of the id, and
  changing it is not a change to the resource. The guarantee count stays 14; no case
  covers the new sentence (a store's internal key is not observable on the wire).

- **Changefeed floor conditioned on `pull`, and Appendix E's observability
  reclassified (#618, #583).** Appendix E stated the `/sys/changes` changefeed as an
  unconditional floor guarantee while `pull` is optional, so a `get`-only scope could
  not satisfy it. Now: recording each commit durably stays a FLOOR obligation (read back
  through the resource's own provenance and through `export` where offered), but the
  **changefeed stream** that carries those events is offered only with `pull` — where
  `pull` is offered every commit (replicated included) MUST appear on the feed; where it
  is not, there is no changefeed to stream from (`ChangeEvent` normative; Appendix E
  guarantee 11, now one of six conditional). Appendix E also gains a **black-box
  observability** axis distinct from conditionality — structural / wire-behavioral /
  capability-gated / crash-test — documenting which assertions a portable suite can
  establish from the offered wire surface and which (e.g. `Rev` "never inspected",
  "provenance never invented") it records as coverage limits rather than counting a
  citation as a test. Relaxation only (conditions an obligation); no wire change. The
  per-clause splitting of compound normatives stays tracked in #700.

- **Discovered type references normalise to absolute authority — `TypeRef` at the
  discovery boundary (#596).** The old text equated authority-present with absolute
  form, but an `authority` whose scope is a bare, receiving-scope-relative id (e.g.
  `{ authority: { id: "definitions" }, type: "issue" }`) is still relative: moving a
  discovered definition between scopes could change its nominal identity or resolve its
  property types against the wrong document. Now: a `TypeRef` is absolute only when its
  `authority` names its scope absolutely (an absolute BDP scope URL, or `scope: "uri"` +
  an absolute URI); a scope MUST normalise every TypeRef it DISCOVERS or SERVES to that
  absolute form at the discovery boundary; and a nested relative TypeRef inside a served
  descriptor (a `refines` chain, a property's `Ref { to }`) inherits the enclosing
  descriptor's absolute authority as its resolution context. Framed as "discovered refs
  normalise," not the full identity model. No wire change — existing fields suffice;
  tightens a normative obligation on what a scope serves.

- **Reflection V1 — the type-system surface a client reads back: `JsonType` /
  `JsonSchemaSource`, JSON-Schema-exact constraint facets, `isType`, and
  cross-authority `TypeRef` (#653).** Core gains the shapes that let a client
  discover and reason about a scope's types; the `reflect` surface itself rides
  the ordinary primitives (a `list` over `PackageMember` filtered by `isType`,
  plus typed discovery), so no new primitive is added. The core-visible changes:
  - **`BeadSchema`'s opaque arm is now `JsonType { jsonSchema: JsonSchemaSource,
    id? }`** (was `JsonSchema { text }`). The new `JsonSchemaSource = Inline { text }
    | Url { url }` carries a JSON Schema document either by value or by a named URL.
    `id` is a JSON Pointer in URI-fragment form (RFC 6901 §6, e.g. `#/$defs/ChangeEvent`)
    naming a node in the resolved document; `#`/omitted ⇒ the whole document, and an
    `id` that does not resolve leaves the `JsonType` an opaque pass-through rather than
    a rejection. The union stays CLOSED and internally-tagged; `JsonType` is its one
    advertised escape.
  - **Constraint facets respelled to the JSON Schema validation keywords** — `min`/`max`
    → `minimum`/`maximum`, adding `exclusiveMinimum`/`exclusiveMaximum`/`multipleOf` on
    `Scalar` and `uniqueItems` on `Array`; `Scalar.of` gains `integer`. This makes the
    structural subset project to JSON Schema 1:1. The projection claim is scoped
    accordingly: the external BeadSchema→JSON-Schema projection is DETERMINISTIC over
    that defined structural subset only — a schema with features outside it (a
    `description`, `Set.on`) rides the `JsonType` escape verbatim and lossless, and NO
    byte-identity is claimed beyond the subset. The v0.2.0 freeze is not reopened.
  - **Security: schema-reference resolution is pinned-and-trusted, never a blind
    fetch.** A `$ref` / `$dynamicRef` / `$schema` (or a redirect) met while processing
    an `Inline` body OR a resolved `Url` document is followed ONLY to known, vetted,
    already-local documents; a reference to an unapproved target is not fetched, and no
    value that arrived on the wire steers an outbound network read. A scope that cannot
    (or will not) resolve a source treats the carrying `JsonType` as opaque pass-through:
    it validates nothing, must not claim it validated, and never rejects the resource for
    it. Support is capability-advertised; the `Url` arm is in the type from day one, so
    lighting up URL resolution later is not a wire change.
  - **`isType { type: TypeRef, match: "exact" | "is-a" = "is-a" }`** — a `list` filter
    condition (wire `kind` `is-type`) testing a resource's type by exact equality or by
    refinement membership. `is-a` reads the resource type's own frozen `supertypes`
    locally — `is-a T` ⇔ `T` is the leaf type or is in `supertypes`, reflexive — never
    re-resolving cross-authority at query time. `TypeRef` is a type reference that MAY be
    cross-authority (carrying another package's `authority`).
  - **`BeadType.refines: TypeRef`; `supertypes` is a non-settable computed member** — a
    caller-supplied value is refused on `create` (`400`) and ignored on `put`, present on
    read. `rel` is reflexive (`rel` is the type itself or is in its `supertypes`).
  - **Reserved core system-type identities** — only the core authority's own
    `(authority, type)` identities (and their `/sys/` instances) are reserved; a client
    defining its own types/operations/channels under its own authority is unaffected.

- **`bdp.md` §2 bead definition reframed to the canonical Resource/Bead contrast
  (editorial; follows #525).** Narrative-only; no wire change, and no §2 claim
  changed. §2 now leads with the model's own framing — a resource body is
  **opaque** (interpretation aided only by the Content-Type), and a *bead* is a
  resource whose body is **nominally typed**: it defines schematized properties
  and so supports uniform mechanisms to read, filter, and update the *individual*
  properties of the body (the §3 selector and the §8 `patch`), where a piece of
  content can only be fetched or replaced whole. This is the Resource/Bead
  definition from the repository `README`, used consistently. Drops the authoring-
  syntax demo (`type X is Bead { fields }`) and the "vacuous marker / no firewall
  rule / no envelope magic" phrasing, stating the same facts positively; adds the
  `patch` cross-link.

- **`bdp.md` narrative reconciled with `core.lumen` — the `rep<T>` envelope, the
  relationship key, id reuse, snapshot formats, and two broken cross-refs (#525).**
  Narrative-only; no wire change. §2/§3 predated the `rep<T>` representation envelope:
  a bead type is now written as the body alone tagged `is Bead` (not `is Resource`),
  there is no firewall rule, and `get` resolves `ref<T>` to a `rep<T>` (not a bare `T`).
  §4 now states the relationship natural key as (concrete `type`, `source`, `target`)
  per `core.lumen`, not `source`/`target` alone. §8/§12 no longer state "the id is never
  reused" as universal — id permanence is the scope's declared `IdModel` (`permanent`
  vs `reusable`), consistent with §1. §6 no longer says a snapshot offers JSON and JSONL
  uniformly: `list`/`revisions` are JSON-page only (JSONL faults `400`) while `export`
  is JSONL. Fixed the conformance-section anchor (§11 → §12) and the call/cause/
  transaction cross-ref (§6 → §7). The `Reply`/`Outcome`/`Result` triad is named
  explicitly. §2 no longer restates the `Resource` envelope fields (AGENTS.md).

- **Projected reads get a schema that admits an omitted payload — `ProjectedResource`
  (#588).** `get` declared `Resource` and `list`/`revisions` items were `[Resource]`,
  but `body` is required on `Resource` while a `selector` projection (ids-only or
  metadata-only — expressly contemplated by `revisions`) omits it, so a valid projected
  response failed its own declared schema. New `ProjectedResource` keeps `id`/`type`
  unconditional (a selector never drops them) and makes `body` + the rest optional;
  `get`'s success schema and `ResourcePage.items` now use it. A full (unprojected) read
  still carries `body` and validates as a `ProjectedResource`. (Design note for review:
  this WIDENS the static success schema of `get`/`list`/`revisions` — body-present is no
  longer asserted by the schema alone; it is governed by the request's `selector`.)

- **`call`'s caller-supplied provenance gets its own input shapes — `CallerProvenance`
  / `CallerPrincipal` (#585).** `Request.provenance` was typed as the service-produced
  `Provenance`, which requires `inception`, `committedAt` and `principals[].basis` — all
  server-supplied and caller-forbidden — so the advertised caller-provenance input was
  unusable. `Request.provenance` is now `CallerProvenance` (attested `principals`,
  `message`, `metadata`; a closed input), whose principals are `CallerPrincipal`
  (`id`/`displayName`/`roles`, no `basis` or channel `authority`). The service composes
  the stored `Provenance` from this plus what it establishes. The service-produced
  `Provenance`/`Principal` are unchanged for representations.

- **`ConditionKind` discovery enum corrected to the wire kebab spelling (#606).**
  `ListCaps.conditions` advertised camelCase (`containsAny`, `isType`) while the
  wire `kind` discriminator is the kebab-cased arm name (`contains-any`,
  `is-type`), so a client sending the advertised spelling got `400`. The
  advertised enum now matches the wire; the `listCondition` encoding itself is
  unchanged. (Also #604, comment-only: the D.2 signpost comment listed `bdp`
  where `ServiceDescriptor` declares `version`.)

- **Typed discovery (`/sys/types`, `/sys/operations`, `/sys/channels`) and the
  `TypeBead` leave Core (RC3 wire change).** Core no longer defines the three
  read-only enumeration roots or the type-definition bead (`TypeDef` +
  `PropertyDeclaration`); a typed catalog of the types, operations and channels a
  scope installs — and the grammar for writing a type down as a published
  definition — is deferred to a stdlib profile in a later RC. Core keeps what the
  wire needs: the `{authority, type}` type-path identity on every resource,
  `TypeRef`, `BeadSchema` (the operation/channel value-schema), `Operation` and
  `Channel` (resolved by `call`/`pull`/`push`), and `/sys/changes` +
  `/sys/capabilities` + `/sys/aliases/*`. The `computed`/`readonly` write
  semantics stay in Core (§1.8, `put`/`patch`); only the property-declaration
  grammar moves. Resolves #580 by deletion rather than specification.

- **Deletion is terminal — no resurrection.** A deleted id is never reused and never
  revived: `create`/`put` over a retired id fault `identity-taken`, and an unpinned
  read or `update` of a tombstone faults `410 Gone` (distinct from a missing
  target's `404`). Dropped the resurrection vestige — `Provenance.inception` no
  longer offers a `"revive"` basis, and `delete-and-bring-back` leaves the parked
  list — and reversed the CLI's create-family resurrection design (`bdp-cli.md`
  §452) to match. `--from-revision` recovers *content* from a live resource's
  history only; it does not revive a deleted identity.

- **`delete` gains referential integrity — `cascade` / `dryRun` and a `DeleteResult`
  body (focused RC3 wire change, folding the facade knobs back onto the primitive).**
  The wire `delete` was deliberately minimal (a bare `Rev`, with cascade/dry-run punted
  to the stdlib `deleteMany` facade); this puts both knobs on the primitive. `delete`
  takes `?cascade=` and `?dryRun=` and returns `DeleteResult` (`{ rev?, cascaded, dryRun }`,
  a superset of `RevResult`). Referential integrity is now a **declared disposition** on a
  relationship type — `/// referential-integrity: cascade | dangle` (default `dangle`; a
  metadata attribute, no new grammar) — governing its `source`/`target`. A `cascade`-typed
  dependent may not dangle: a `delete` without `cascade` RESTRICTS and faults the new
  `referential-integrity` (409, added to `ProblemCode`); `cascade=true` reaps it
  transitively (reported in `DeleteResult.cascaded`). A `dangle`-typed reference — and every
  soft `ref<T>` body property in 0.2.3 — tolerates the tombstone; a per-property soft-ref
  opt-in is a later profile. `delete`'s problem surface moves `[400,404,412]` →
  `[400,404,409,412]`; `DeleteCaps` gains `referentialIntegrity?` / `cascade?` / `dryRun?`.
  The stdlib `deleteMany` facade simplifies to multi-id + `cascade` + `dryRun` (its
  soft-ref `onIncident` dispositions and the `OnIncident` type are dropped). Reconciles the
  #499 / #500 overclaim: bdp.md's "a relationship never outlives a structural endpoint" is
  replaced by the declared-disposition model.

- **`rep<T>` and the `Bead` / `Content` markers — the canonical resource/bead form**
  (reintroduces `rep<T>`, dropped in 0.2.2, with a cleaner motivation). A resource
  splits into a uniform envelope and a typed body: a domain type is written as the
  body ALONE and tagged (`type Issue is Bead { title, status }`), and `rep<T>` — the
  envelope around `body: T` — is applied at use (`get(ref<T>) -> rep<T>`). `Resource`
  is `rep<any>`. `Bead` / `Content` are vacuous kind markers (intention + static
  enforcement; the kind-path root). No firewall rule and no envelope-field magic —
  the wire is root-addressed (`/body/…`, `/type`, `/metadata/…`) with no remapping;
  the CLI MAY sugar the `/body` prefix. The `…Bead` wrapper types collapse
  (`type TypeDef is Bead`, its resource `rep<TypeDef>`), and `rel<F, T>` is a `Bead`
  body type.
- **`patch` is root-addressed** over the representation (`/body`, `/metadata`,
  `/type`, `/authority`; the immutable envelope and computed properties are
  read-only). This is how `type` / `authority` are mutated — no distinct arguments.
- **Operation result model.** A primitive returns its value or faults with a
  `Problem` (no declared `E`, not cancellable); an operation (`call` callable)
  settles as `Outcome<T, E> = Result<T, E> | fault | canceled`, so a command with a
  domain refusal declares `Result<T, E>` (`E` = business refusals; not-found /
  malformed stay Problems). Documented the `call` dispatch rule: a pre-dispatch
  failure is a bare `Problem` (no `Outcome`); a post-dispatch failure rides the
  `Outcome`.
- **Smaller core edits.** `ListFilter` → `Filter`; `BeadSchema`'s `Opaque` arm →
  an inline `JsonSchema { text }` (dropped the redundant standalone type); `create`
  / `put` body is `any` (the typed `body: T` is the pack-level view).
- **Tombstone is a revision — `retired?` + `body: null`.** `delete` mints a final
  revision carrying `retired: true` and `body: null` (new `retired?: bool` envelope
  member on `rep`). The tombstone appears in `revisions`, resolves through a pinned
  ref (a pinned `get<T>` of a tombstone yields `rep<any>`, not `rep<T>`), and an
  unpinned read faults `410 Gone`. `retired` is service-managed — minted only by
  `delete`, refused on `create`, ignored on `put`, read-only to `patch` — and
  `delete` returns the bare tombstone `Rev`. Sharpens the deletion-terminal model
  above into an observable log event.
- **`import` is caller-driven and resumable.** Records arrive in the request
  (`records: [ExportRecord]`, was `source: snapshot<ExportRecord>`) — no
  service-initiated pull; mirrors `push`. Resume keys are absolute: `importId?:
  ImportId` keys the accepted high-water mark and `fromOrdinal?: Ordinal` positions
  `records[0]`. Chunk framing: `ExportBegin` only in the first batch, `ExportEnd`
  only in the final. A tombstone record is applied by minting the tombstone.
- **`export` surfaces `request: ReadRequest`.** The stream is `jsonl`-native
  (self-framed by `ExportBegin` / `ExportEnd`, never a `Page`); a non-`jsonl`
  `transport` faults `400`. Honors only `after` / `limit` / `transport`; `filter` /
  `select` / `from` are rejected `400` (projection is the op's own `where` /
  `select`).
- **`Page<T>` / `PushEvent<T>` parameterized** (were `Page { items: [any] }` /
  `PushEvent { body: {…: any} }`). Authoring-surface generics; the
  `PushEvent<T>.body` widening (record → any) is intentional.
- **Reads are page-framed; `export` is the one bulk stream.** `list` and `revisions`
  are page-only (`Page<T>`) — the `jsonl` / `sse` transports and their cursor headers
  were dropped (a snapshot is windowed, not a live feed), so a non-`page` `transport`
  faults `400`. `export` is the inverse, `jsonl`-native (above). `pull` keeps all
  three transports (`page` windowed / `jsonl` bulk / `sse` live), one Cursor spanning
  them — it is the one live-feed read.
- **`pull` advertises the operation, not a channel inventory.** Offering `pull` says
  the scope reads channels; which channels exist is discovered per-channel. A `pull`
  of an absent channel faults `404` (`resource-not-found`), a retired channel `410`
  (`resource-erased`); both distinct from `cursor-expired` (below the retention
  floor). Wrong-direction pull/push fault `channel-not-pullable` /
  `channel-not-pushable`.
- **`export` projection and `partial` labelling.** `where` / `select` project a
  current-state export and set its `ExportBegin` `partial: true` (an unprojected or
  `--revisions` export omits it, so an unlabelled stream is byte-identical to a
  faithful backup); a `--revisions` backup refuses `where` / `select` (`400`).
  `select` is honored iff the scope advertises it (new `ExportCaps.selector`, per-op
  as `get` / `list` / `pull` advertise their own); a scope advertising
  `selector: false` faults a `select` request `400`. `import` refuses a `partial`
  source (`400`) — a projection cannot faithfully seed a scope — and keys its
  conflicts on the stream `ordinal` (always present, always unique; `id` / `revision`
  ride as optional context, absent when a record is malformed before its id is read).
- **Fault vocabulary tightened.** `capability-not-supported` (`405`) is scoped to an
  un-offered **primitive**, never `501`; an advertised-false option (a `select` under
  `selector: false`, an unadvertised condition kind) is declined `400`
  (`invalid-parameter`), not `422`. `422 limit-exceeded` now carries an explicit
  membership test — a fault belongs at `422` iff *shrinking the request* fixes it (a
  batch over `maxBatch`), otherwise `400`. Registered the channel-direction codes
  (`channel-not-pullable` / `channel-not-pushable`); retired the ungrounded
  `resource-pruned` (a retired channel's `410` is `resource-erased`, its only
  grounded `410`).

## 0.2.2 — 2026-11-18

Breaking draft changes to the core model (pre-1.0, status: draft).

- **Core-model simplification** — dropped `rep<T>` (a read yields the type itself;
  `get(ref<T>) -> T`), the `Bead<T>` constructor (a bead is now `type X is Resource
  { fields }` — the firewall is the default — whose authority is a package), and the
  nominal `Relationship` base (`rel<F, T>` is the sole relationship construct).
  `namedDeclarations` splits into `PropertyDeclaration` (`{ name, type, computed? }`
  plus the sibling access modes) on `TypeDef.properties` and `ParameterDeclaration`
  (`{ name, type, required? }`) on `Signature.parameters`. Renamed `ElementRef` →
  `PackageElementRef`.
- **Relationships are resources** — a relationship is a resource, declared
  with the `rel<F, T>` form (`type X is <modifiers> rel<F, T> { <edge-fields> }`,
  refined with `is`) and refining it into a bead whose body implicitly carries
  `source` / `target` plus its own properties — identity, revision history and
  provenance like any resource; no separate edge or link type, and `ref<T>` stays
  single-parameter. Uniqueness is an optional `unique` modifier (natural key over
  the endpoints → a deterministic id; otherwise a surrogate, admitting many; the
  relationship `type` is not part of the key); graph modifiers (`acyclic`,
  `symmetric`, `reflexive`) constrain the relation. Referential integrity follows
  the reference KIND (structural `source`/`target` bind the relationship to its
  ends; soft references tolerate a dangling target). Creating or deleting a
  relationship does not touch its endpoints' revisions. A relationship is a valid
  reference target, and its endpoints may themselves be relationships. Supersedes
  the 0.2.0 "no links" baseline.
- **Computed properties** — `computed` is a body-property modifier (with the
  access-mode modifiers), not a type: a field marked `computed` is derived and
  revision-transparent — a change in its value alone mints no revision, emits no
  change event, and it never enters a content hash. Its storage is unspecified
  (recompute or cache); the derivation formula is supplied by a pack, not Core.
- **Change-event correlation** — rename `Frame` → `CallId` (and the `frame`
  fields → `callId`); `calledBy` stays the parent-call pointer. A call's
  correlation token now reads as what it is — a node in the call tree — distinct
  from `cause` (correlation to an initiation) and `transaction` (the atomic
  commit).
- **Call / cause / transaction model** (`bdp.md` §6, §8) — three orthogonal axes
  with their propagation rules: cause propagates unconditionally; transaction
  propagates by enlistment (Required / RequiresNew / detach); crossing a scope
  forces a transaction boundary but carries the cause.
- **Operation-frame events** — `CallEnter` / `CallLeave` arms on `ChangeEvent`
  bracket an operation's effects (enter names the operation, leave carries the
  outcome), emitted for unsafe operations only; a safe op leaves no frame. The
  envelope splits: `ChangeEnvelope` (common, no subject) + `ResourceChange` (adds
  the subject) for the Created / Updated / Deleted arms; the frame arms carry no
  subject. `transaction` is now required — a read carries the OCC snapshot it saw.

## 0.2.1 — 2026-11-17

Corrections — propagate the `(authority, type)` model to the last two spots the
migration missed:

- **ChangeEnvelope** — `subjectKind: PathString` + `subjectType: ref<TypeBead>`
  → `subjectType: PathString` + `subjectAuthority?: Authority`. The subject's
  denormalized type now mirrors `Resource.{type, authority}`; the stale `kind`
  field name and the lone `ref<TypeBead>` are gone.
- **list filter** — `isKind { kind: RelativeId }` → `isType { type: RelativeId }`,
  reconciling the filter condition with the advertised `ConditionKind.isType`.

## 0.2.0 — 2026-11-17

First complete working draft, released for implementation. Baseline:

- **Resource model** (no links) — `Resource` / `ref<T>` / `rep<T>` / `get`;
  `Bead<T>`; `kind` is the derived `type.id`; a type is `(authority, type-path)`.
- **Primitive set** — get, list, pull, push, create, put, patch, delete,
  revisions, call, cancel, export, import.
- **push** — accept-events, pusher-owned pump, credit/watermark backpressure,
  `(channel, ordinal)` first-write-wins idempotency.
- **Capabilities / discovery** — à-la-carte; `get` + `/sys/capabilities` as the
  mandatory floor; scope-wide `revisionModel` (`versioned` | `unversioned`).
- **Change events** — the changefeed, plus export / import.
- **Editorial** — the Scope decoder-ring (`null` arm) leads §1.1; §1.4/§1.5
  reorder (Resource shape before the authority/type pair); `TypeDef.bodySchema`;
  the fault-model normative on `Problem`.
