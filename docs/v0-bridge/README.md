# The v0 bridge — speaking BDP over the beads v0 HTTP protocol

**Status:** working spec, under review. **Scope:** how a BDP client and a beads workspace
reach each other over the open-source beads **v0 HTTP protocol**, what has to change to make
that faithful, and the Lumen decls that describe the surface as built versus as we want it.

> This document names only the open-source beads implementation and the BDP specification. It
> describes the v0 HTTP protocol as published and the BDP projection over it. It is not tied to
> any particular backend: where a capability depends on the server behind the bridge, that is
> stated as a **live-advertised capability**, not a named product.

## 1. The shape of the bridge

The bridge connects a BDP client to a beads workspace (and the reverse) over v0 HTTP. It is a
**transport**, not a second implementation: it carries BDP operations to the backend and
carries answers back. What a given deployment can actually do is decided **live** by the
backend's advertised capabilities, intersected with what the bridge can faithfully carry — it
is never hard-coded.

The design goal is **one-and-done**: after a small, bounded set of moves, the v0 wire does not
change again unless BDP **core** changes.

### The moves

1. **Add BDP `call` to v0 (the tunnel).** A new, dedicated v0 entry point that is BDP core's
   `call` cribbed exactly. Every *new* operation rides it, so the frozen v0 Issue protocol is
   never touched again. Forwarding is near-identity (a v0 `:call` in, a BDP `call` out), so the
   bridge shrinks to transport plus scope/auth header mapping. **This is the one real v0 move.**
2. **Reflection via the discovery document.** The discovery document gains a way to indicate
   that `/sys/types`, `/sys/operations`, `/sys/channels` are implemented, and the bridge serves
   them as a pure passthrough. This rides the reflection-op work on the BDP core docket; it is
   not extra v0 surgery.
3. **`pull` (`bd changes`) is a channel passthrough, not surgery.** `bd changes` is a
   subscription to a **well-known channel** (v0: `GET /v0/beads/events:watch`; BDP:
   `/sys/changes`). It is stateless and cursor-based — a fixed channel path plus an integer
   journal-sequence cursor (`since` / `Last-Event-ID`), with **no resource ids in the
   addressing**. So the bridge recognizes the channel path and **proxies the SSE stream
   straight through**, bypassing the operation pipeline. The only requirement is that the
   bridge be a **non-buffering, flushing** proxy — which the stream is already designed for
   (`X-Accel-Buffering: no`, periodic heartbeats for intermediaries).
4. **Authority and type** on bead representations — the coining convention for names across
   the pack-partitioned namespace. Design in progress; tracked below.

Plus the cross-cutting basics — id/revision parsing and transfer, provenance — which are
scoped, not new design (see the table).

### Addressing, in one paragraph

A BDP resource id is path-structured; it becomes the URL path segment where v0's `{id}` sits
today. **Dispatch is type-agnostic** — the kind of bead does not change how ids work, and
there is no notion of a "family" at the wire. A relationship is itself a **relationship bead**
(`rel<Source,Target>`), so its source and target are ordinary id-valued fields in its
representation; it needs no special edge wire and tunnels through `call` like any other bead.
Operation target paths follow the pack partitioning by convention — `memory/recall`,
`memory/supersede`, `issue/claim`, `stdlib/query` — matching BDP's existing op-id convention.

## 2. Cross-impact table

Rows are the issues we must address *somewhere*; columns are the impacted areas. `✓` = needs a
change here; `–` = not impacted; `·` = carries through unchanged.

| # | Issue | `bd` CLI | v0 wire | bdp core.lumen | pack `.lumen` | the bridge | backend store | Status |
|---|---|:--:|:--:|:--:|:--:|:--:|:--:|---|
| 1 | **id / revision parse + transfer** (path-id ⇄ v0 `{id}` segment; `@`/`@#` CLI sugar → `?revision=`) | ✓ | · | · | – | ✓ | – | Grounded; scoped. v0 segment already type-agnostic. |
| 2 | **`call` support in the CLI** (a `bd call <opPath>` and/or CLI projections over `call`) | ✓ | – | · | – | ✓ | – | Design. Model-as-op. |
| 3 | **additive relationship-bead CLI verbs** (`bd memory references`, supersede, requires…) | ✓ | – | ✓ | ✓ | ✓ | ✓ | Design. Ride `call`; additive only. |
| 4 | **add BDP `call` to v0** (crib core `call`; new entry point) | – | ✓ | · | – | ✓ | – | **Move 1 — now.** The one real v0 change. |
| 5 | **reflection via discovery doc** (`/sys/{types,operations,channels}` passthrough) | – | ✓ | ✓ | – | ✓ | – | **Move 2** — rides core reflection docket. |
| 6 | **provenance** on bead reps (who/when) | · | ✓ | ✓ | ✓ | ✓ | ✓ | Cross-cut. |
| 7 | **authority + type** on bead reps (coining convention) | – | ✓ | ✓ | ✓ | ✓ | ✓ | **Move 4** — design in progress. |
| 8 | **revision carrier** (opaque `Rev`; recall `?revision=`; a `:history` listing) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | Memory surgery #2/#3. `:history` spelling TBD. |
| 9 | **memory as a bead** (not flat KV; un-keyed `remember` allocates a bead id) | · | ✓ | · | ✓ | ✓ | ✓ | Shape C. One visible behavior change (un-keyed id). |
| 10 | **relationship beads** `rel<Source,Target>` (tunnel via `call`; endpoints = id fields; capability-gated) | ✓ | – | ✓ | ✓ | ✓ | ✓ | Tunnel; heterogeneous endpoints (one end may be an Issue). |
| 11 | **`pull` / `bd changes`** (well-known channel SSE) | · | · | · | – | ✓ | – | **Passthrough, free.** Bridge proxy rule; no surgery. |
| 12 | **`push` / import** | ? | ✗ | ✓ | – | ? | ? | **Open.** v0 has **no** import/export route today; core fences `push` on `/-/` (#637). Rides `call` iff we want remote import. |
| 13 | **capability derivation** (advertise live from `getContext` ∧ bridge faithfulness; declined → conformance **skips**, counted) | – | ✓ | ✓ | – | ✓ | – | Design. Skips are counted, not swallowed. |

Legend for Status: **Move N** are the one-and-done moves; *Cross-cut* is scoped-not-new;
*Open* needs a decision.

## 3. The induced → enhanced → idealized method

We track three versions of the pack Lumen files (`issue`, `memory`, `stdlib`, `ops`) and move
between them deliberately:

- **Induced (as-built).** The Lumen decls that mirror the v0 surface exactly as it exists
  today, induced from the published v0 protocol. These live in [`induced/`](induced/) and are
  iterated here first.
- **Enhanced.** Induced plus what the table's rows 1–13 require — the `call` tunnel, the
  revision carrier, memory-as-bead, relationship beads, provenance, authority/type.
- **Idealized.** The current versions in [`specs/src/packs`](../../specs/src/packs) — the
  shape we designed independent of v0.

**The plan (next 48h):** build the induced set → derive the enhanced set → diff enhanced
against idealized → decide, per difference, what to do and where each file ultimately lives
(and what happens to the current ones).

## 4. Open items

- **`push` / import** (row 12): confirm whether remote import is needed at all; if so it rides
  `call`. v0 exposes no import/export route today.
- **authority + type coining** (row 7, Move 4): the naming convention across the
  pack-partitioned namespace. One axis to settle: authored (read off each pack's declarations)
  versus derived (a mechanical rule).
- **`:history` listing spelling** (row 8): pin against the live wire.
- **BDP `/sys/changes` channel spelling** (row 11): confirm against the live `/bdp` openapi.
