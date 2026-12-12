# Primitives, core operations and sequences — the 0.2.4 shape

Lydia, 2026-12-10. A record of a design conversation with Donna on that date. Non-normative: where
this note and the specification disagree, the specification governs.

Each item is marked:

- **RULED** — Donna decided it. Her words are quoted.
- **DONNA** — Donna said it as an option or an argument, not as a decision. Her words are quoted.
- **PROPOSED** — Lydia's reading or recommendation. Not ruled.
- **OPEN** — raised and not settled.

§1 to §5 record the first part of the conversation. §6 records what Donna then decided to do now.

---

## 1. The test for a primitive

**DONNA.** "I think the REAL test might be 'a primitive is a standard operation one does on a
resource that has rich and reusable HTTP semantics'."

Everything else would be an operation, invoked through `call`.

**DONNA.** "We also could put operations in core.lumen." A mandatory operation would live in Core
itself, and the stdlib would stay optional above Core's floor.

**DONNA.** "We also COULD put the alias group there as well."

Core would then have two kinds of member: primitives, each with its own HTTP route, and core operations,
each invoked through `call` and as mandatory as the rest of Core.

## 2. How the 13 primitives map

**PROPOSED**, except where §3 and §4 record Donna's words. Donna on the table as a whole: "This all
looks right except for revisions."

| Primitive | Route today | HTTP semantics it uses | Under the test |
|---|---|---|---|
| `get` | `GET /{id}` | `ETag`, conditional reads, caching, `Vary`, content negotiation | primitive |
| `put` | `PUT /{id}` | `If-Match`, `If-None-Match: *`, idempotent method | primitive |
| `patch` | `PATCH /{id}` | JSON Patch media type, `If-Match`, `415` | primitive |
| `delete` | `DELETE /{id}` | `If-Match`, idempotent method | primitive |
| `create` | `POST /-/create` | `201` + `Location`, `Idempotency-Key` | primitive |
| `pull` | `GET /{channel}/-/pull` | three media types by negotiation, SSE resume, cursor | primitive |
| `push` | `POST /{channel}/-/push` | a line-stream body | primitive |
| `call` | `POST /{opPath}/-/call` | `200` / `409`, `202` + `Location` | primitive |
| `list` | `GET /-/list` | paged GET | core operation, returns a channel |
| `revisions` | `GET /{id}/-/revisions` | paged GET | see §4 |
| `export` | `GET /-/export` | line stream, cursor header | core operation, returns a channel |
| `import` | `POST /-/import` | line-stream body | core operation, returns a channel to `push` to |
| `cancel` | `POST /{asyncResultId}/-/cancel` | none of its own | core operation |

Notes:

- `push` passes on shape more than on richness: its body is a line stream, which `call`'s single
  JSON envelope cannot carry, and it is the write half of `pull` on the same resource.
- `export` and `import` become mirror images. `export` returns a channel to `pull`; read as lines,
  that is today's export body. `import` returns a channel to `push` to; that channel is the upload
  session, which today is only a caller-chosen id.
- `import` needs real design. Its acknowledgement reports conflicts and totals, which `push`'s does
  not.

What leaves Core if this is done: the read-side body-form fallback for long filters and its
capability flag; the cursor header special case for `export`; the paged-read routes that duplicate
`pull`; and the separate rules for "snapshot reads".

## 3. A sequence is a channel, read with `pull`

**RULED.** An operation that returns a sequence returns a channel, and the caller reads it with
`pull`. Donna: "I love it. Yes. This is the way."

**RULED.** "Core should have said that a channel can end. That was always the design in my mind
(and in Lumen)."

**RULED.** A boolean on `Channel` to say finite or not is acceptable: "if needed, we could add a
boolean property on Channel to indicate finite vs infinite."

**DONNA.** The run-time cost of a channel is, in her view, negligible. So a result may be required
to hold still.

How it reads on the wire, using the stdlib `query` as the example:

```http
POST /sys/packages/stdlib/query/-/call  →  a reference to a channel
GET  /{channel}/-/pull?limit=50  →  first page
GET  /{channel}/-/pull?after=…   →  next page
```

What comes with `pull`: the page requests are GETs; line streams and SSE through `format`; and a
position number (`from`), which gives numbered pages.

**RULED.** Two requests are accepted: "I'd swallow the 2nd request."

**RULED** (later, on Brianna's review). The reply carries the first part of the sequence, and a
channel only when more remain: "So the result is effectively { initial: [T], ..., channel?:
Channel<T> }". A result that fits takes one request and makes no channel, which keeps Donna's rule
of 2026-12-09 that one `bd` command is one request.

**DONNA.** `list` as an operation like `query`: "This argues, however, that we define list as an
operation just like spiritual sibling query."

**PROPOSED.** The item type. `ref<Channel>` does not say what the channel carries; the channel's own
`pullSchema` does at run time. Rachel recommends `ref<Channel<T>>`, with `Channel` generic over its
event type. It lowers exactly as `ref<Channel>` does, so it can arrive later without a wire change.

**PROPOSED.** How still a `list` result must hold. `query` in draft #798 holds its matches as of the
call. For `list`, require only that what has been delivered does not change, so a service can fill
the channel lazily from its backend.

## 4. `revisions`

A resource's history differs from a `list` or a `query` result: it already has an identity (the
resource) and it already holds still (revisions are immutable, ordered and append-only). So it does
not need a channel made per call.

Three ways to reach it were discussed. Donna: "I can see either one working. Both require a tad bit
of spec-ese."

| | How you reach the history | Cost |
|---|---|---|
| A function | `fn revisions(resource) -> ref<Channel>` | no new mechanism; two requests |
| The fence | `GET /{id}/-/revisions` is `pull` on the history | the history is not an id, so nothing can hold a reference to it |
| A system path | `GET /sys/revisions/{id}/-/pull` | a second tree that mirrors every id |

**DONNA.** The function is "the 'punt until later' plan and requires zero primitive mechanism". It
hands the caller the channel and leaves the address unsaid, so either address rule can be added
afterwards without breaking it.

**PROPOSED.** The function's contract should say that it may return the same channel on every call,
and that the channel is live: a new revision is a new event.

**OPEN.** `revisions` takes a projection (`select`) today and `pull` does not carry one on the wire.

## 5. Choosing the HTTP method

**DONNA.** "If we added a metadata attribute to operation to select the HTTP method (or inferred it
from safe and maybe cacheable), we could just solve this."

**PROPOSED.** Infer it: a read-only operation binds to GET with its arguments in the query string.
A primitive and a core operation then share one wire.

Related facts:

- Lumen has `cacheable` as an operation modifier (`cacheable` implies read-only, which implies
  idempotent). Its cache key is not yet defined (lumen#49, item B11).
- BDP's sources write `fn` and `command`. Donna: "We can use fn for now."
- The operation catalog marked every read `idempotent: false`; PR #799 corrects that.

## 6. What is being done now

Later in the same conversation Donna asked why the move should wait, and then decided.

**RULED.** "query is the smoking gun that says we have to make this work."

**RULED.** The three reads become operations now, beside the primitives: "I would argue we build
list/export/revisions as operations now but leave the primitives for a few days. Very little cost.
Mark the operation-based versions as optional - I'd park them in stdlib for now just to keep the
core churn low."

**RULED.** `list` first, and experimental: "I would put the spec prose for the LIST operation in
stdlib NOW and scramble the troops (shelly, brianna) to go and implement it to get a feel for it.
Mark it experimental."

**RULED.** "Kill cancel as a primitive."

**RULED.** Async results go whole, with `cancel`: "(or maybe even kill async until we have
formulas). This one I'm feeling stronger about given tonight's discussion. It feels like speculative
design." And then: "Agreed on async all up. Please draft the PR."

Donna's answers to Brianna's review of this note (Brianna's four points, in her order):

| Brianna asked | Donna |
|---|---|
| The call should return the first page, and a channel only when more remain | **RULED.** "So the result is effectively { initial: [T], ..., channel?: Channel<T> }" |
| Keep the limits for `list` in capabilities; give a mandatory operation a fixed address | **RULED.** "Sure" |
| Every operation should still accept the POST form; GET is an extra for read-only ones | **RULED**, differently: "in this world, list would ONLY have a post form." |
| One filter shape for `list` and `query`, the floor set by the limits record | **RULED.** "ACK although I thought we restricted graph operators from list" |

Where each piece is:

| Piece | Where | State |
|---|---|---|
| Experimental `stdlib/list`: first resources in the reply, a channel for the rest | #804 | stdlib only; no core text moves |
| `query` returns a channel; `revisions` and `export` as optional operations | #798 | draft |
| A channel can end; an operation can return one (core) | #802 | draft; wire meaning |
| Removing async results and `cancel` (core) | #805 | draft; wire change |

#804 states how its channel ends on a `page` read (the last `Page` has no `cursor`), because core
does not say so until #802 lands. Shelly (service side) and Brianna (`bd` side) were asked on
2026-12-10 to implement it and report what it cost.

Draft #797 (the sequence-type vocabulary: `feed<T>`, `snapshot<T>`, `page<T>`, `jsonl<T>`,
`sse<T>`) predates §3 and is probably superseded in part: live or finite becomes a property of the
channel, and page, lines and SSE remain as the ways `pull` reads one.

### What async results and `cancel` occupy today

Measured on main `6344d67d`:

- **Core declarations:** the `AsyncResult` type, the `cancel` primitive, `CancelCaps`,
  `Operation.async` (`"no" | "optional" | "required"`), `Request.async`, `CallCaps.async`, and the
  `202` + `Location` reply of `call` under `?mode=async`.
- **Requirement lines:** 3 of 134 name `cancel`; 3 more mention async results and would be trimmed,
  not removed.
- **Gate:** 6 test functions (1 that starts an async call, 5 for `cancel`).
- **Packages:** no operation in the issue, memory, ops or stdlib package uses async.
- **Reference service:** 6 source files. Its `replyChannel` reference does not resolve.
- **Not measured:** bdp-rs, `bd`, and the bridge.

Shelly and Brianna, asked the same day: `bd` uses neither; in bdp-rs `cancel` is not offered and
the stores carry no async logic.

## 6a. `list` stays a primitive

Later the same day Donna reversed §6 for `list`, for a reason none of the earlier discussion had
weighed.

**RULED.** "In thinking about it, I would leave it as is for now, for a very different reason: Web
discoverability. The two main things one wants when spelunking a BDP service from the browser is
list and get. We don't have a way to author operations via get, so it needs to be either a FULL
BLOWN primitive or a channel at a well-known location (sys/resources). We can't do it as an
operation."

So the experimental `stdlib/list` (#804) does not land as written; it is a draft again. The
measurements it produced stand (Brianna, on #804): first resources in the reply cost nothing
measurable over the primitive, and a channel was made and abandoned on four of ten commands.

**DONNA.** The open question moves to `query`, which has no history to protect: "If you keep
resending the query AST on every 'fetch' request, do we expect the service to re-evaluate? If it
just needs a key, there's got to be a better way."

A fact for that question: the reference service in this repository re-evaluates the whole selection
on every `list` request (filter over the current resources, then sort, then the cursor as a
position). Nothing in Core says whether a service must.

## 6b. The paging design

**RULED.** Donna, on the two proposals: "Yes on query. And yes on the tweak to list. prep them
tonight and merge tomorrow?"

- **`list` (and `revisions`): a cursor carries its selection.** Page 2 is `GET /-/list?after=<cursor>`.
  A request that repeats the selection must repeat it unchanged, or it faults `400`.
- **stdlib `query`** returns `{ initial, channel? }`: the first matches in the reply, a channel for
  the rest. The query travels once.

Evidence behind the `list` rule (Brianna, 2026-12-10, playtest builds, not pinned): of two services,
one bound its cursor to a hash of the query and refused a changed filter; the other kept only the
last id and served the changed filter's rows with no error.

All in #806, which replaces #804, #798 and #802. Implementers review it first; Donna: "solicit their
feedback and incorporate it before they head off to implement."

## 7. Open items

1. When the `list`, `revisions` and `export` primitives are removed. Donna: they stay "for a few
   days" beside the operations.
2. (Settled: the reply carries the first resources; see §3.)
3. Where a core operation is addressed. Stdlib operations sit at `stdlib/{name}`; Donna earlier
   suggested `/sys/packages/core`.
4. The limits record for `list` (filter kinds, sort support, page ceiling), which is a primitive
   capability today.
5. The alias verbs: in `core.lumen`, or in the stdlib where they are about to be re-landed.
6. Who may read a result channel. The matches were selected under the visibility of whoever made
   the call.
7. How a run-time channel is named. `Channel` is a package member with a required `memberName`.
8. How an SSE read of a finite channel ends: a named `end` event (draft #802) or a `204` on
   reconnect.
9. `import` as an operation: where its conflict report and totals go.
10. Gate cases: none exists for an operation returning a channel, or for a channel's end.
11. The build: operation catalogs are generated only for the four packages. A catalog for Core
    needs the generator to read Core and skip the primitives.
